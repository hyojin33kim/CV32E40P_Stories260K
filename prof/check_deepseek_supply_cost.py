#!/usr/bin/env python3
"""Accounting/schedule checks with source faults; no RTL timing validation."""
import csv
import importlib.util
import math
from pathlib import Path
import subprocess
import sys
import tempfile
import deepseek_supply_cost as model
from deepseek_attention_sizing import capacity


def check(m):
    # Independent closed form for identical tiles and one/two ingress slots.
    for n in (1,3,40):
        for f in (1,5,20):
            for s in (0,4):
                for b in (1,7):
                    for slots in (1,2):
                        end,events=m.pipeline([f]*n,[s]*n,[b]*n,slots)
                        want=n*(f+s+b) if slots==1 else f+s+b+(n-1)*max(f,s+b)
                        assert end==want,'buffer schedule wrong'
                        for i,e in enumerate(events):
                            assert e['fetch_end']<=e['supply_start']<=e['compute_start']<=e['finish']
                            if i:assert e['supply_start']>=events[i-1]['finish']
                            if i>=slots:assert e['fetch_start']>=events[i-slots]['finish'],'slot overwritten'
    for seqs,buffers in (([[],[],[]],3),([[1],[1,2],[1]],1),([[-1],[1],[1]],1),([[float('nan')],[1],[1]],1)):
        try:m.pipeline(*seqs,buffers)
        except ValueError:pass
        else:raise AssertionError('invalid pipeline accepted')
    c=m.cost()
    assert c['shared_bytes']==123840,'ingress storage omitted'
    assert c['fits_shared_budget'] and c['engine_private_bytes']==4096
    assert c['operand_bytes']==173342720,'operand head reads omitted'
    assert c['av_checkpoint_bytes']==10223616,'AV checkpoint omitted'
    assert c['stage_write_bytes']==20971520 and c['decode_values']==5242880
    assert c['kv_external_bytes']==3440640
    assert c['ingress_read_bytes']+c['ingress_write_bytes']==6881280
    phase,_=m.phases(capacity(640,'packed',8),256,10000,1,64,16,False)
    assert phase['qk']['fetch_service']==13440,'ingress port cap missing'
    # Hand-derived 32 global tiles + 8 window tiles per group, then eight groups.
    assert c['qk_cycles']==1937920 and c['av_cycles']==2015744,'serial phase accounting'
    assert c['softmax_cycles']==54928 and c['normalize_cycles']==16392
    assert c['io_cycles']==34848
    assert c['scenario_cycles']==4059832,'phase/launch cost missing'
    d=m.cost(16,2,256,broadcast=True)
    assert d['shared_bytes']==218496 and d['engine_private_bytes']==65536
    assert d['operand_bytes']==16056320 and d['fits_shared_budget']
    assert d['scenario_cycles']==1012916
    assert not m.cost(fmt='bf16')['fits_shared_budget']
    assert not m.cost(16,2,256,fmt='fp32')['fits_shared_budget']
    slow=m.cost(decode_rate=1);fast=m.cost(decode_rate=64)
    assert slow['scenario_cycles']>fast['scenario_cycles'],'decode rate ignored'
    assert m.cost(sram_rate=16)['scenario_cycles']>m.cost(sram_rate=256)['scenario_cycles']
    assert m.cost(16,2,256,launch=256,broadcast=True)['scenario_cycles']>m.cost(16,2,256,launch=0,broadcast=True)['scenario_cycles']
    rows=m.sweep();assert len(rows)==176
    for r in rows:
        assert r['scenario_cycles']==sum(r[k] for k in ('qk_cycles','softmax_cycles','av_cycles','normalize_cycles','io_cycles'))
        assert r['av_checkpoint_bytes']==capacity(640,r['format'],r['group'])['av_carry_checkpoint_sram_bytes']
        assert r['analytical_only']
    for args in ((0,16,0.5,64,64,False),(256,16,0.5,0,64,False),(256,16,2,64,64,False)):
        try:m.phases(capacity(640,'packed',8),*args)
        except ValueError:pass
        else:raise AssertionError('bad rate accepted')


def main():
    check(model);obs=model.observations()
    assert len(obs)==11
    for r in obs:
        assert r['measured_pack_cycles']==r['cycles_per_copied_value']*r['copied_values']
        if r['kind']=='CPU_to_SRAM':assert 48<r['cycles_per_copied_value']<49
        else:assert 71<r['cycles_per_copied_value']<72
    print('ACCOUNTING PASS: pipeline closed form 72 cases; 176 scenarios; E34 carry; E33 11 observations')
    src=Path(model.__file__).read_text()
    faults=[('ingress_port','math.ceil(n/outstanding)*row_latency,math.ceil(raw/sram_rate)','math.ceil(n/outstanding)*row_latency','ingress port cap missing'),
            ('slot','start=max(link,slot[b])','start=link','buffer schedule wrong'),
            ('ingress','shared=c[\'sram_bytes\']+ingress','shared=c[\'sram_bytes\']','ingress storage omitted'),
            ('operand','(1 if broadcast else g)','1','operand head reads omitted'),
            ('carry',"cp=(g*DIM*4 if start else 0)+(g*DIM*4 if start+n<c['positions'] else 0) if phase=='av' else 0",'cp=0','AV checkpoint omitted'),
            ('decode',"dec=0 if c['format']=='fp32' else math.ceil(values/decode_rate)",'dec=0','decode rate ignored'),
            ('barrier',"phase['qk']['cycles']+soft+phase['av']['cycles']+normalize+io", "max(phase['qk']['cycles'],soft,phase['av']['cycles'])+normalize+io",'phase/launch cost missing')]
    for name,old,new,diagnostic in faults:
        assert src.count(old)==1,(name,'fault site')
        with tempfile.TemporaryDirectory(prefix='deepseek-supply-fault-') as td:
            p=Path(td)/'mutant.py';p.write_text(src.replace(old,new,1))
            code=('import importlib.util; from check_deepseek_supply_cost import check; '
                  f's=importlib.util.spec_from_file_location("bad",{str(p)!r}); '
                  'm=importlib.util.module_from_spec(s);s.loader.exec_module(m);check(m)')
            r=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).parent,capture_output=True,text=True)
            assert r.returncode and diagnostic in r.stderr,(name,r.stderr)
            print('MUTATION DETECTED: '+name+': '+diagnostic)
    with tempfile.TemporaryDirectory(prefix='deepseek-supply-cli-') as td:
        subprocess.run([sys.executable,str(Path(model.__file__).resolve()),'--out',td],check=True,stdout=subprocess.DEVNULL)
        for n,count in [('scenarios',176),('observations',11)]:
            with (Path(td)/(n+'.csv')).open() as f:assert len(list(csv.DictReader(f)))==count
    print('PASS: seven source faults and CLI; hypothetical schedule, no hardware performance proof')


if __name__=='__main__':main()
