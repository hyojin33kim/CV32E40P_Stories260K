#!/usr/bin/env python3
"""Tier/cost/demand anchors and fault detection; no price or hardware validation."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile

import deepseek_system_envelope as m


def check(module):
    inv=module.inventory()
    assert inv['matrix_capacity']==299995619328
    assert inv['routed_capacity']==288777830400
    assert inv['dense_capacity']==11217788928
    assert inv['lookup_capacity']==204081859600
    assert inv['cold_matrix']==15729942528 and inv['routed_read']==4512153600
    assert inv['lookup_useful']==22912
    split=module.lookup_io(4096,'source_split');packed=module.lookup_io(4096,'packed_row')
    assert split['worst_fetched_bytes']==405504,'split weights/scales granules'
    assert split['mean_fetched_bytes']==405504
    assert packed['mean_fetched_bytes']==221184,'packed modular alignment'
    assert packed['worst_fetched_bytes']==405504
    assert split['engram_worst_requests_per_row']==2 and split['embedding_worst_requests']==3
    assert module.lookup_delay(200,8)['lookup_service_us']==2600,'sequential Engram sites'
    assert module.runtime_state(1048576,1)==1472806912
    for ctx in module.CONTEXTS:
        for batch in (1,4,16):
            assert module.runtime_state(ctx,batch)-512*ctx==(module.runtime_state(ctx,1)-512*ctx)*batch,'shared RoPE batch'
            for cache in (16,32,64,128):
                f0,f1,f2=module.tiers(ctx,batch,cache)
                assert f0['fast_data_bytes']==f1['fast_data_bytes']+f1['backing_data_bytes'],'capacity conservation'
                assert f0['fast_bytes_per_token']-f1['fast_bytes_per_token']==22912
                assert f1['fast_bytes_per_token']==f2['fast_bytes_per_token']+f2['routed_miss_read_bytes_per_token'],'miss bypass split'
                assert f2['backing_bytes_per_token']==f2['routed_miss_read_bytes_per_token']+405504
                assert f2['backing_data_bytes']==492859690000
                assert f0['enumeration_not_minimum'] and f1['enumeration_not_minimum']
                assert 0<=f2['uniform_routed_hit_fraction']<=1
                available=max(0,cache*(1<<30)-module.runtime_state(ctx,batch)-11217788928)
                assert f2['uniform_routed_hit_fraction']==min(1,available/288777830400),'dense pin/cache hit'
                rows=module.target_rows(ctx,10,batch,cache)
                for t in rows:
                    assert t['fast_useful_GBps']==t['fast_bytes_per_token']*batch*10/1e9
                    assert t['aggregate_tps']==10*batch
                    assert abs(t['fast_peak_if_eff80_GBps']*.8-t['fast_useful_GBps'])<1e-9,'efficiency'
                    assert not t['model_performance_verified']
    f0,f1,f2=module.tiers(1048576,1,16)
    assert f0['fast_data_bytes']==505550285840
    assert f1['fast_data_bytes']==301468426240
    assert abs(f2['routed_miss_read_bytes_per_token']-4442008704)<1e-5
    assert module.tiers(1048576,16,16)[2]['capacity_precondition_met'] is False,'cache capacity precondition'
    for ratio in (1,4,16,64):
        assert abs(module.cost_index(f0,1)-module.cost_index(f1,1))<1e-8
        if ratio>1:assert module.cost_index(f1,ratio)<module.cost_index(f0,ratio)
        assert module.cost_index(f0,ratio)==(505550285840*ratio)/(.8*(1<<30)),'capacity cost'
    for fn,args in [(module.lookup_io,(4096,'bad')),(module.lookup_delay,(0,8)),(module.cost_index,(f0,0))]:
        try:fn(*args)
        except ValueError:pass
        else:raise AssertionError('invalid axis accepted')


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);a=p.parse_args()
    metadata=m.ROOT/'prof/deepseek_system_run.json';metadata.unlink(missing_ok=True)
    for name in ('inventory','lookup_io','lookup_latency','targets','cost_index','milestones'):(m.ROOT/'prof'/('deepseek_system_'+name+'.csv')).unlink(missing_ok=True)
    check(m);print('E45 CHECK PASS capacity conservation/lookup alignment/cache pin/batch/rates/dimensionless cost',flush=True)
    src=Path(m.__file__).read_text()
    faults=[('lookup scales',"per=v+s;worst=vmax+smax", "per=v;worst=vmax"),
        ('packed alignment',"(i*stride)%granule+size","size"),
        ('Engram dependency','waves=2*math.ceil','waves=math.ceil'),
        ('shared RoPE','+512*context','+batch*512*context'),
        ('dense pin','cache-state-dense','cache-state'),
        ('expert coverage','available/inv[\'routed_capacity\']','available/inv[\'matrix_capacity\']'),
        ('capacity conservation',"fast_data_bytes=inv['matrix_capacity']+state","fast_data_bytes=inv['matrix_capacity']+inv['lookup_capacity']+state"),
        ('miss bypass',"useful-inv['lookup_useful']-miss","useful-inv['lookup_useful']"),
        ('rate batch',"t['fast_bytes_per_token']*batch*tps","t['fast_bytes_per_token']*tps"),
        ('efficiency','bps_fast/.8/1e9','bps_fast*.8/1e9'),
        ('price direction',"tier['fast_data_bytes']*fast_to_backing_price_ratio","tier['fast_data_bytes']/fast_to_backing_price_ratio"),
        ('capacity precondition',"(cache>=state+dense)","True")]
    detected=[]
    with tempfile.TemporaryDirectory(dir=m.ROOT/'.scratch',prefix='system_fault_') as temp:
        for i,(name,old,new) in enumerate(faults):
            assert old in src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'system_mutant_{i}',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            try:check(module)
            except AssertionError as e:detected.append(name);print(('MUTATION DETECTED '+name+' '+str(e)).rstrip(),flush=True)
            else:raise AssertionError('mutation escaped '+name)
    out=m.ROOT/'.scratch/deepseek_system_e45';out.mkdir(parents=True,exist_ok=True);(out/'summary.json').write_text('stale')
    try:m.generate(Path('/tmp/nonexistent-deepseek-system-e45'),out)
    except (ValueError,FileNotFoundError):pass
    else:raise AssertionError('invalid source accepted')
    assert not (out/'summary.json').exists()
    report=m.generate(a.source_dir,out);report.update(mutations_detected=detected,stale_output_removed=True,checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),artifact_sha256={})
    for f in sorted(out.glob('*.csv')):
        dst=m.ROOT/'prof'/('deepseek_system_'+f.name);shutil.copyfile(f,dst);report['artifact_sha256'][dst.name]=hashlib.sha256(dst.read_bytes()).hexdigest()
    metadata.write_text(json.dumps(report,indent=2)+'\n')
    print('COUNTS',report['counts'],flush=True)
    for r in m.target_rows(1048576,10,1,16):print('EXAMPLE',json.dumps(r,sort_keys=True),flush=True)
    print('E45 PASS decision packet only; targets/tiers/prices/runtime not approved or verified',len(detected),flush=True)

if __name__=='__main__':main()
