#!/usr/bin/env python3
"""Integrated arithmetic and source faults, not system performance validation."""
import csv
from pathlib import Path
import subprocess
import sys
import tempfile
import deepseek_requirements as model


def check(m):
    req=m.requirement_rows()
    assert {r['id'] for r in req}=={f'R{i:02d}' for i in range(1,13)}
    assert all(r['status']=='draft' and r['rtl_authorized'] is False for r in req)
    v=m.inventory()
    assert v['matrix_mac']==16129982464
    assert v['matrix_cold_bytes']==15729942528
    assert sum(v['weight_'+f+'_mac'] for f in ('fp4','fp8','bf16','fp32'))==v['matrix_mac']
    assert v['enumerated_parameter_bytes']==504077478928,'parameter stores mixed or omitted'
    assert v['flat_parameter_address_bits']==39
    assert v['max_matrix_inner']==20480 and v['max_matrix_rows']==129280
    assert v['logits_fp32_bytes']==517120
    b=m.envelope(1048576,'packed_candidate_g8')
    assert b['accounted_mac']==28746448896,'MAC composition double counted'
    assert b['attention_kv_read_bytes']==132907008,'head/group attention replay omitted'
    assert b['index_read_bytes']==182714368,'index candidate bytes differ'
    assert b['accounted_useful_bytes']==16045586816,'traffic composition differs'
    assert b['global_kv_capacity_bytes']==933232640
    assert b['reference_index_score_tensor_bytes']==134217728
    assert b['attention_shared_reservation_bytes']==123840
    assert b['attention_engine_private_bytes']==32768
    c=m.envelope(1048576,'packed_candidate_g16')
    assert c['attention_kv_read_bytes']==66453504
    assert c['accounted_useful_bytes']==15979133312
    assert c['accounted_mac']==b['accounted_mac']
    assert c['attention_shared_reservation_bytes']==218496
    a=m.envelope(1048576,'bf16_full_index_g8_concat')
    assert a['accounted_mac']==45657882624
    assert a['concat_read_write_bytes']==62277025792,'concat read/write omitted'
    assert a['accounted_useful_bytes']==80154474880
    assert a['global_kv_capacity_bytes']==3355443200
    r=m.target(b,10,.8)
    assert r['required_work_mac_per_s']==287464488960
    assert r['accounted_useful_bytes_per_s']==160455868160
    assert r['required_peak_link_bytes_per_s']==200569835200,'link efficiency direction wrong'
    assert sum(r[k+'_per_s'] for k in ('weight_fp4_mac','weight_fp8_mac','weight_bf16_mac','weight_fp32_mac'))+r['attention_index_mac_per_s']==r['required_work_mac_per_s']
    tiles={(r['rows'],r['inner'],r['format']):r for r in m.tile_storage()}
    assert tiles[64,512,'fp4']['raw_weight_bytes']==17408,'FP4 scale omitted'
    assert tiles[64,512,'fp32']['expanded_fp32_bytes']==131072
    assert tiles[16,512,'fp32']['expanded_fp32_bytes']==32768
    for t in m.CONTEXTS:
        for mode in m.MODES:
            e=m.envelope(t,mode)
            assert e['accounted_useful_bytes']==sum(e[k] for k in ('matrix_cold_bytes','attention_kv_read_bytes','index_read_bytes','concat_read_write_bytes','lookup_read_bytes'))
            assert e['accounted_mac']==e['matrix_mac']+e['attention_mac']+e['index_mac']
    for rate,eff in ((0,.8),(10,0),(10,1.1),(float('inf'),.8)):
        try:m.target(b,rate,eff)
        except ValueError:pass
        else:raise AssertionError('invalid scenario accepted')


def main():
    check(model)
    print('ACCOUNTING PASS: E29 MAC/dtype/bytes, E36 capacity, independent 1M anchors, address width, logits, tile scales, 12 envelopes/72 target assumptions')
    src=Path(model.__file__).read_text()
    faults=[('replay','att_bytes=2*groups*selected','att_bytes=selected','head/group attention replay omitted'),
            ('concat',"concat_bytes=0 if packed else c['reference_concat_compressed_copy_bytes']","concat_bytes=0 if packed else c['reference_concat_compressed_copy_bytes']//2",'concat read/write omitted'),
            ('work',"v['matrix_mac']+c['attention_mac']+idx_mac","v['matrix_mac']+2*c['attention_mac']+idx_mac",'MAC composition double counted'),
            ('capacity',"enumerated_parameter_bytes=s['enumerated_matrix_resident_bytes']+s['engram_table_bytes']+s['embedding_table_bytes']","enumerated_parameter_bytes=s['enumerated_matrix_resident_bytes']+s['embedding_table_bytes']",'parameter stores mixed or omitted'),
            ('efficiency',"e['accounted_useful_bytes']*tps/efficiency","e['accounted_useful_bytes']*tps*efficiency",'link efficiency direction wrong')]
    for name,old,new,diagnostic in faults:
        assert src.count(old)==1,(name,'fault site')
        with tempfile.TemporaryDirectory(prefix='deepseek-req-fault-') as td:
            p=Path(td)/'mutant.py';p.write_text(src.replace(old,new,1))
            code=('import importlib.util; from check_deepseek_requirements import check; '
                  f's=importlib.util.spec_from_file_location("bad",{str(p)!r}); '
                  'm=importlib.util.module_from_spec(s);s.loader.exec_module(m);check(m)')
            r=subprocess.run([sys.executable,'-c',code],cwd=Path(__file__).parent,capture_output=True,text=True)
            assert r.returncode and diagnostic in r.stderr,(name,r.stderr)
            print('MUTATION DETECTED: '+name+': '+diagnostic)
    with tempfile.TemporaryDirectory(prefix='deepseek-req-cli-') as td:
        subprocess.run([sys.executable,str(Path(model.__file__).resolve()),'--out',td],check=True,stdout=subprocess.DEVNULL)
        for n,count in [('envelopes',12),('targets',72),('tiles',8),('requirements',12)]:
            with (Path(td)/(n+'.csv')).open() as f:assert len(list(csv.DictReader(f)))==count
    print('PASS: five source faults, CLI; no measured system token/s or full-model proof')


if __name__=='__main__':main()
