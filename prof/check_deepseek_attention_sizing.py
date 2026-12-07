#!/usr/bin/env python3
"""Independent accounting checks and source mutations; no RTL/model validation."""
import csv
import json
import math
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

import deepseek_attention_sizing as model
from deepseek_budget import context_budget
from deepseek_heads_budget import budget


def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]


def check(m):
    c=m.capacity(640,'packed',8)
    # Independent hand-derived totals; include scales and 8-head extra softmax state.
    assert c['selected_kv_bytes']==215040,'packed scale bytes omitted'
    assert c['sram_bytes']==115392,'SRAM live state omitted'
    assert c['kv_external_read_bytes']==3440640,'KV passes/head groups omitted'
    assert c['mac']==41943040,'QK/AV MAC count'
    assert c['av_carry_checkpoint_sram_bytes']==10223616,'AV carry traffic omitted'
    assert c['score_bytes']==20480 and c['accumulator_bytes']==16384
    assert c['qk_tile_calls']==2560 and c['av_tile_calls']==2560
    assert not c['existing_whole_vector_buffers_fit'] and c['requires_av_carry']
    # E33 allocation formula remains the anchor before explicit new softmax state.
    for s in (512,640):
        for g in (1,4,8,16,32,64):
            c=m.capacity(s,'fp32',g)
            assert c['sram_bytes']-c['softmax_state_bytes']==budget(g,s)['total_bytes']
    assert m.capacity(640,'packed',8,buffers=2)['sram_bytes']==148160
    assert m.capacity(640,'packed',4,buffers=2)['sram_bytes']==121440
    assert m.capacity(640,'packed',16)['sram_bytes']==168832
    assert m.capacity(640,'packed',16,query_bytes=2)['sram_bytes']==152448
    assert m.capacity(640,'packed',16,spill=True)['sram_bytes']==160640
    # Spill reserves one 512-element chunk and explicitly reads scores twice.
    c=m.capacity(640,'packed',8,spill=True)
    assert c['score_bytes']==16384
    assert c['score_external_write_bytes']==163840
    assert c['score_external_read_bytes']==327680,'spill pass omitted'
    assert m.capacity(512,'fp32',1)['selected_kv_bytes']==1048576
    assert m.capacity(640,'bf16',8)['selected_kv_bytes']==655360
    assert m.capacity(128,'packed',8)['selected_kv_bytes']==67584
    assert len(m.capacity_rows())==288 and len(m.latency_rows())==486
    for c in m.capacity_rows():
        parts=['control_bytes','staging_bytes','query_bytes','accumulator_bytes','score_bytes',
               'sum_bytes','softmax_state_bytes','index_bytes']
        assert sum(c[k] for k in parts)==c['sram_bytes']
        assert c['fits_128k']==(c['sram_bytes']<=131072)
        assert c['groups']*c['group']==64
        assert c['with_resident_stored_kv_sram_bytes']>131072
    t=m.token_attention('packed',8)
    ref=context_budget(1024)
    assert t['mac']==ref['attention_mac']==1610612736,'wrong layer aggregation'
    assert t['ideal_shared_kv_read_bytes']==ref['packed_selected_kv_read_bytes']==8306688
    assert t['tile_replay_kv_read_bytes']==132907008
    c=m.capacity(640,'packed',8)
    r=m.latency(c,256,16)
    assert r['mac_cycles_floor']==163840
    assert r['transfer_cycles_floor']==231440
    assert r['perfect_overlap_floor']==231440
    assert r['no_overlap_base']==395280
    assert r['double_buffer_sram_bytes']==148160
    assert m.latency(m.capacity(640,'packed',8,buffers=2),256,16)['double_buffer_sram_bytes']==148160
    assert m.latency(c,256,16,0.25)['transfer_cycles_floor']==4*r['transfer_cycles_floor']
    for args in ((0,16,1),(4,0,1),(4,16,0),(4,16,1.1)):
        try:m.latency(c,*args)
        except ValueError:pass
        else:raise AssertionError('invalid rates accepted')


def numerical_witnesses():
    # 512+128 split: independently summed partials can lose later small terms.
    x=[f32(0)]*640;x[0]=f32(1e20);x[512]=f32(-1e20);x[513]=f32(3);x[514]=f32(4)
    def acc(v):
        s=f32(0)
        for a in v:s=f32(s+a)
        return s
    sequential=acc(x);merged=f32(acc(x[:512])+acc(x[512:]))
    assert sequential==7 and merged==0,'rounding witness ineffective'
    # Scores in log2 units: local chunk normalization is not global softmax.
    denom=512+128*4
    assert 1/denom!=1/512 and 4/denom!=1/128
    print('NUMERIC WITNESSES: sequential AV=7 vs independent 512+128 partials=0; chunk-local softmax differs from global')


def main():
    check(model)
    print('ACCOUNTING PASS: 288 capacity/486 latency scenarios, E33 SRAM anchor, E29 token aggregate, spill/scale/carry/rate checks')
    numerical_witnesses()
    source=Path(model.__file__).read_text()
    faults=[('scale','512//2+512//16','512//2','packed scale bytes omitted'),
            ('passes','kv_reads = 2*groups*selected_bytes','kv_reads = groups*selected_bytes','KV passes/head groups omitted'),
            ('acc','accumulators = group*DIM*4','accumulators = group*DIM*2','SRAM live state omitted'),
            ('spill','score_reads = 2*score_writes','score_reads = score_writes','spill pass omitted'),
            ('layers',"38*a['mac']+2*w['mac']","40*a['mac']",'wrong layer aggregation')]
    for name,old,new,diagnostic in faults:
        assert source.count(old)==1,(name,'mutation site')
        with tempfile.TemporaryDirectory(prefix='deepseek-sizing-fault-') as td:
            path=Path(td)/'mutant.py';path.write_text(source.replace(old,new,1))
            code=('import importlib.util; from check_deepseek_attention_sizing import check; '
                  f's=importlib.util.spec_from_file_location("mutant",{str(path)!r}); '
                  'm=importlib.util.module_from_spec(s); s.loader.exec_module(m); check(m)')
            r=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).parent,capture_output=True,text=True)
            assert r.returncode!=0 and diagnostic in r.stderr,(name,r.stderr)
            print(f'MUTATION DETECTED: {name}: {diagnostic}')
    with tempfile.TemporaryDirectory(prefix='deepseek-sizing-cli-') as td:
        p=Path(td);(p/'summary.json').write_text('stale')
        subprocess.run([sys.executable,str(Path(model.__file__).resolve()),'--out',td],check=True,stdout=subprocess.DEVNULL)
        m=json.loads((p/'summary.json').read_text());assert m['analytical_only']
        for n,count in [('capacity',288),('latency',486)]:
            with (p/(n+'.csv')).open() as f:assert len(list(csv.DictReader(f)))==count
    print('PASS: CLI and five source faults; analytical checks only, no RTL/numerical implementation proof')


if __name__=='__main__':main()
