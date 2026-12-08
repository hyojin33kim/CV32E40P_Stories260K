#!/usr/bin/env python3
"""Lifetime/alias and role-count checks with deliberate faults; not RTL tests."""
import argparse
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile

import deepseek_buffer_map as m
from deepseek_supply_cost import cost


def check(module):
    for policy in module.POLICIES:
        for group in (8,16):
            for wr,wb in module.WEIGHT_CHOICES:
                for copies in (1,2):
                    for aux in (False,True):
                        summary,slots,events=module.plan(policy,group,wr,wb,copies,aux)
                        by={s['name']:s for s in slots};assert len(events)==923
                        assert [e['event'] for e in events]==list(range(923))
                        assert by['compressor_carry']['bytes']==24576,'carry'
                        assert by['controller_guard']['bytes']==26624,'control once'
                        assert by['engine_query']['bytes']==by['engine_av']['bytes']==group*512*4,'private query/AV'
                        assert by['weight_fp4_raw']['bytes']==wb*wr*(256+16),'FP4 raw/expanded coexist'
                        assert summary['private_reserved_bytes']==2*group*512*4
                        assert summary['provisioned_combined_bytes']==summary['shared_address_span_bytes']+summary['private_reserved_bytes']
                        assert summary['provisioned_combined_bytes']>=summary['dedicated_pool_capacity_floor_bytes']
                        assert summary['dedicated_pool_capacity_floor_bytes']==max(e['live_shared_bytes'] for e in events)+summary['private_reserved_bytes']
                        assert summary['selected_live_peak_bytes']==max(e['live_total_bytes'] for e in events)
                        for layer in range(40):
                            for phase in (14,22):
                                tick=layer*23+phase
                                assert all((by[n]['mask']>>tick)&1 for n in ('hc0','hc1')),'HC post overlap'
                        assert all(not ((by[n]['mask']>>921)&1) for n in ('hc0','hc1')),'dead HC after collapse'
                        if aux:
                            assert by['hidden_snapshots_bf16']['bytes']==by['main_hidden_concat_bf16']['bytes']==30720,'aux output size'
                            assert not (by['candidate_records']['mask']&by['hidden_snapshots_bf16']['mask']),'candidate/late export lifetime'
                        else:assert 'hidden_snapshots_bf16' not in by
                        assert ('full_logits_fp32' in by)==(policy!='qo_logits_external'),'logits contract'
                        assert summary['q_o_spill_bytes_per_token']==(0 if policy=='vectors_resident' else 10485760)
                        assert summary['logits_external_write_bytes']==(517120 if policy=='qo_logits_external' else 0)
                        # E36 shared already contains query/AV. Do not blindly add private banks again.
                        names=('controller_guard','selected_ids','kv_expanded_fp32','kv_ingress','attention_scores_fp32','attention_sum','attention_continuation','engine_query','engine_av')
                        accounted=sum(by[n]['bytes'] for n in names)+sum(s['bytes'] for s in slots if s['name'] in ('shared_query_copy','shared_av_copy'))
                        old=cost(group=group,buffers=1 if group==8 else 2,budget_kib=128 if group==8 else 256,broadcast=True)
                        assert accounted==old['shared_bytes']+(copies-1)*old['engine_private_bytes'],'E36 role reconciliation'
                        if wr==16 and aux and policy!='qo_logits_external':
                            assert summary['shared_address_span_bytes']==652352,'LM resident shared anchor'
                        module.validate(slots)
    # Independent address fault witnesses, not generated expected addresses.
    a=dict(name='a',pool='shared',bytes=128,offset=0,mask=1)
    b=dict(name='b',pool='shared',bytes=128,offset=0,mask=2)
    module.validate([a,b])  # temporal reuse is permitted
    module.validate([a,dict(b,mask=1,offset=128)])  # adjacent live allocations permitted
    try:module.validate([a,dict(b,mask=1)])
    except ValueError:pass
    else:raise AssertionError('live alias accepted')


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);a=p.parse_args()
    names=('plans','slots','phases')
    for name in names:(m.ROOT/'prof'/('deepseek_buffer_'+name+'.csv')).unlink(missing_ok=True)
    metadata=m.ROOT/'prof/deepseek_buffer_run.json';metadata.unlink(missing_ok=True)
    check(m);print('E43 PLANS PASS 48; event continuity/HC overlap/output preservation/dedicated pools/E36 roles',flush=True)
    src=Path(m.__file__).read_text()
    faults=[('carry','3*2*2*HD*4','3*2*HD*4'),
        ('control','CONTROL,range(END+3)','2*CONTROL,range(END+3)'),
        ('engine query/AV',"add('engine_'+name,group*HD*4","add('engine_'+name,group*HD*2"),
        ('aux snapshots',"add('hidden_snapshots_bf16',3*D*2","add('hidden_snapshots_bf16',2*D*2"),
        ('logits contract',"if policy!='qo_logits_external':add('full_logits_fp32'","if policy=='vectors_resident':add('full_logits_fp32'"),
        ('HC post overlap',"layer,14,22,'HC residual BF16 ping-pong'","layer,15,22,'HC residual BF16 ping-pong'"),
        ('FP4 raw staging',"add('weight_fp4_raw',weight_buffers*weight_bytes(weight_rows,512,'fp4')","add('weight_fp4_raw',1"),
        ('lifetime placement',"p['mask']&s['mask']","not (p['mask']&s['mask'])"),
        ('alias validator',"if a['pool']==b['pool'] and a['mask']&b['mask']", "if False and a['pool']==b['pool'] and a['mask']&b['mask']")]
    detected=[]
    with tempfile.TemporaryDirectory(dir=m.ROOT/'.scratch',prefix='buffer_fault_') as temp:
        for i,(name,old,new) in enumerate(faults):
            assert old in src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'buffer_mutant_{i}',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            try:check(module)
            except (AssertionError,ValueError) as e:detected.append(name);print('MUTATION DETECTED',name,str(e),flush=True)
            else:raise AssertionError('mutation escaped '+name)
    out=m.ROOT/'.scratch/deepseek_buffers_e43';out.mkdir(parents=True,exist_ok=True)
    (out/'summary.json').write_text('stale')
    try:m.generate(Path('/tmp/nonexistent-source-buffer-e43'),out)
    except (ValueError,FileNotFoundError):pass
    else:raise AssertionError('invalid source accepted')
    assert not (out/'summary.json').exists(),'stale generation survived'
    report=m.generate(a.source_dir,out);report.update(mutations_detected=detected,stale_output_removed=True,checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),artifact_sha256={})
    for name in names:
        dst=m.ROOT/'prof'/('deepseek_buffer_'+name+'.csv');shutil.copyfile(out/(name+'.csv'),dst)
        report['artifact_sha256'][dst.name]=hashlib.sha256(dst.read_bytes()).hexdigest()
    metadata.write_text(json.dumps(report,indent=2)+'\n')
    for policy in m.POLICIES:
        for g in (8,16):
            summary,_,_=m.plan(policy,g,16,1,1,True)
            print('SELECTED',json.dumps(summary,sort_keys=True),flush=True)
    print('E43 PASS named-buffer proposal only; full-chip/runtime/ports/numerics/throughput unverified',len(detected),flush=True)

if __name__=='__main__':main()
