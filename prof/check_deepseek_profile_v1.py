#!/usr/bin/env python3
"""E74 CPU candidate replay, strict comparison and conditional-resource fault detection."""
import argparse
import copy
import csv
import hashlib
import json
import subprocess
import sys
from pathlib import Path
import types
import deepseek_profile_v1 as m
ROOT=m.ROOT
OUTPUTS=['deepseek_v1_requirements.csv','deepseek_v1_budgets.csv','deepseek_v1_case_index.csv','deepseek_v1_review.json','deepseek_v1_run.json']

def rejected(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('invalid input accepted')

def resources(mod):
    rows=mod.budgets();assert len(rows)==12
    a,b,c=rows[:3]
    assert a['conditional_named_bytes_per_token']==15876965200
    assert a['logical_mac_per_s']==17849647104
    assert a['peak_bytes_per_s_if_eff80']==19846206500
    assert b['conditional_named_bytes_per_token']==15934759760
    assert b['weight_scale_bytes_per_token']==15787737088
    assert b['local_compact_transform_bytes_per_token']==12740198400
    assert b['peak_bytes_per_s_if_eff80']==19918449700
    assert c['conditional_named_bytes_per_token']==20181492560
    assert c['full_burst_outstanding_floor']==16
    assert a['full_burst_outstanding_floor']==b['full_burst_outstanding_floor']==13
    assert b['conditional_named_bytes_per_token']-a['conditional_named_bytes_per_token']==57794560
    assert rows[9]['conditional_named_bytes_per_token']==16057869136
    assert rows[9]['logical_mac_per_s']==287464488960
    for r in rows:
        assert r['performance_measured'] is False and r['physical_traffic_bound'] is False
        assert r['nonmatrix_schedule_revalidated'] is False
    req=mod.requirements();assert len(req)==12 and {r['id'] for r in req}=={'R%02d'%n for n in range(1,13)}
    assert all(r['status']=='partial_open' and not r['product_target_approved'] and not r['resource_or_performance_qualified'] for r in req)

def compare_guards(mod,b):
    result=dict(schema=m.SCHEMA,bundle_sha256=b['bundle_sha256'],revision=m.REVISION,
        source_hashes=b['source_hashes_recorded'],provenance='synthetic',
        cases=[dict(id=c['id'],output_bf16=c['candidate_bf16'][:]) for c in b['cases']])
    report=mod.compare_supplement(b,result,synthetic=True)
    assert report['all_bit_exact'] and report['synthetic'] and not report['R02_closed'] and not report['gpu_execution_verified_here']
    rejected(lambda:mod.compare_supplement(b,result))
    # Self-reported upstream metadata exercises parser only, never attests GPU execution.
    upstream=copy.deepcopy(result);upstream.update(provenance='upstream-gpu',
        environment=dict(gpu='PARSER TEST ONLY',torch='2.10.0',tilelang='0.1.12',cuda='test',compiler='test',capability=[8,9]),
        kernel_smoke=dict(fp4_gemm=True,fp8_gemm=True,sparse_attn=True))
    parsed=mod.compare_supplement(b,upstream)
    assert parsed['all_bit_exact'] and not parsed['gpu_execution_verified_here'] and not parsed['R02_closed']
    invalid=[]
    for change in (lambda r:r.update(bundle_sha256='0'*64),lambda r:r.update(revision='bad'),
        lambda r:r.update(source_hashes={}),lambda r:r['cases'].pop(),
        lambda r:r['cases'].append(copy.deepcopy(r['cases'][0])),
        lambda r:r['cases'][0].update(output_bf16=[]),lambda r:r['cases'][0].update(output_bf16=[True]),
        lambda r:r['cases'][0].update(output_bf16=[65536]),lambda r:r['environment'].update(torch='2.9.0'),
        lambda r:r['environment'].update(tilelang='0.1.11'),lambda r:r['environment'].update(capability=[8,6]),
        lambda r:r['environment'].pop('compiler'),lambda r:r['kernel_smoke'].update(fp8_gemm=False)):
        r=copy.deepcopy(upstream);change(r);rejected(lambda:mod.compare_supplement(b,r));invalid.append(1)
    r=copy.deepcopy(result);r['cases'][0]['output_bf16'][0]^=1
    assert not mod.compare_supplement(b,r,True)['all_bit_exact']
    # Preserve NaN raw-bit disagreement explicitly; no implicit tolerance policy.
    n=next(i for i,c in enumerate(b['cases']) if any((v&0x7fff)>0x7f80 for v in c['candidate_bf16']))
    r=copy.deepcopy(result);r['cases'][n]['output_bf16'][0]^=1
    rep=mod.compare_supplement(b,r,True)
    assert not rep['all_bit_exact'] and rep['cases'][n]['both_nan_bit_mismatches']==1
    for change in (lambda b:b['qualification'].update(R02_closed=True),lambda b:b.update(source_reaudited_here=True),
                   lambda b:b.update(source_hashes_recorded={}),lambda b:b.update(candidate_source_hashes={}),
                   lambda b:b['cases'][0].update(kind='wrong')):
        bad=copy.deepcopy(b);change(bad);bad.pop('bundle_sha256');bad['bundle_sha256']=m.digest(bad)
        rejected(lambda:mod.validate_bundle(bad));invalid.append(1)
    bad=copy.deepcopy(b);bad['cases'][0]['inputs']['a_u8'][0]^=1
    rejected(lambda:mod.validate_bundle(bad));invalid.append(1)
    return len(invalid)

def mutations(bundle):
    source=(ROOT/'prof/deepseek_profile_v1.py').read_text()
    faults=[
      ('efficiency',"Decimal(useful)/Decimal('0.8')","Decimal(useful)*Decimal('0.8')"),
      ('credits_floor','useful*200+256*1000000000-1','useful*200'),
      ('double_weight','nonmatrix=baseline-inv[\'cold_matrix\']','nonmatrix=baseline'),
      ('compact_padding','payload=nonmatrix+wload','payload=nonmatrix+wload-52428800'),
      ('local_expand','sum(r[\'local_transform_bytes_per_token\'] for r in compact) if layout.startswith(\'E61_compact\') else 0','0'),
      ('false_measurement','performance_measured=False','performance_measured=True'),
      ('false_requirement',"status='partial_open'","status='complete'"),
      ('promote_R02','R02_closed=False,requires_legacy37','R02_closed=True,requires_legacy37'),
      ('promote_GPU','gpu_execution_verified_here=False','gpu_execution_verified_here=True'),
      ('ignore_bits',"mismatch=sum(a!=b for a,b in zip(values,expected))","mismatch=0"),
      ('synthetic_gate',"provenance!='upstream-gpu' and not (synthetic and provenance=='synthetic')","False"),
      ('source_gate',"result.get('source_hashes')!=bundle['source_hashes_recorded']","False"),
      ('version_gate',"not legacy.torch_version_ok(env['torch']) or env['tilelang']!='0.1.12'","False"),
      ('smoke_gate',"any(result.get('kernel_smoke',{}).get(k) is not True for k in ('fp4_gemm','fp8_gemm','sparse_attn'))","False"),
    ]
    detected=[]
    for name,old,new in faults:
        assert source.count(old)==1,(name,source.count(old))
        mod=types.ModuleType('e74_mutant');mod.__file__=str(ROOT/'prof/deepseek_profile_v1.py')
        exec(compile(source.replace(old,new),mod.__file__,'exec'),mod.__dict__)
        try:resources(mod);compare_guards(mod,bundle)
        except AssertionError:detected.append(name)
        else:raise AssertionError('undetected semantic mutation '+name)
    return detected

def cli_checks(work):
    out=work/'cli';out.mkdir(exist_ok=True)
    bundle=out/'bundle.json';review=out/'review.json';result=out/'result.json';report=out/'report.json'
    for p in (bundle,review,result,report):p.unlink(missing_ok=True)
    cmd=[sys.executable,str(ROOT/'prof/deepseek_profile_v1.py')]
    subprocess.run(cmd+['prepare','--bundle',str(bundle),'--output',str(review)],check=True,capture_output=True,text=True)
    b=json.loads(bundle.read_text());assert not json.loads(review.read_text())['release_ready']
    assert subprocess.run(cmd+['prepare','--bundle',str(bundle),'--output',str(review)],capture_output=True).returncode!=0
    r=dict(schema=m.SCHEMA,bundle_sha256=b['bundle_sha256'],revision=m.REVISION,source_hashes=b['source_hashes_recorded'],
        provenance='upstream-gpu',environment=dict(gpu='PARSER TEST ONLY',torch='2.10.0',tilelang='0.1.12',cuda='test',compiler='test',capability=[8,9]),
        kernel_smoke=dict(fp4_gemm=True,fp8_gemm=True,sparse_attn=True),
        cases=[dict(id=c['id'],output_bf16=c['candidate_bf16'][:]) for c in b['cases']])
    args=cmd+['compare','--bundle',str(bundle),'--result',str(result),'--output',str(report)]
    m.write_json(result,r);subprocess.run(args,check=True,capture_output=True)
    assert json.loads(report.read_text())['R02_closed'] is False
    r['cases'][0]['output_bf16'][0]^=1;m.write_json(result,r)
    assert subprocess.run(args,capture_output=True).returncode==1
    assert json.loads(report.read_text())['all_bit_exact'] is False
    r['cases'].pop();m.write_json(result,r)
    assert subprocess.run(args,capture_output=True).returncode!=0 and not report.exists(),'stale comparison survived invalid retry'
    return 5

def csvwrite(name,rows):
    with (ROOT/'prof'/name).open('w') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)

def main():
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True);a=p.parse_args();a.work.mkdir(parents=True,exist_ok=True)
    for name in OUTPUTS:(ROOT/'prof'/name).unlink(missing_ok=True)
    (a.work/'bundle.json').unlink(missing_ok=True)
    paths=sorted([*ROOT.glob('prof/deepseek*.py'),*ROOT.glob('prof/check_deepseek*.py'),*ROOT.glob('prof/deepseek*.c')])
    before={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    b=m.supplement(a.work);m.validate_bundle(b);m.write_json(a.work/'bundle.json',b)
    resources(m);guards=compare_guards(m,b);detected=mutations(b);cli=cli_checks(a.work)
    plan=m.plan(b)
    assert not any(plan[k] for k in ('release_ready','product_target_approved','hardware_sizing_frozen','actual_model_trace','actual_model_performance'))
    assert [r['bytes'] for r in plan['local_memory_ledger']]==[344064,387072,325120,948]
    assert before=={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    csvwrite(OUTPUTS[0],m.requirements());csvwrite(OUTPUTS[1],m.budgets())
    csvwrite(OUTPUTS[2],[dict(id=c['id'],kind=c['kind'],shape=json.dumps(c['shape'],sort_keys=True),output_elements=len(c['candidate_bf16']),case_sha256=m.digest(c)) for c in b['cases']])
    m.write_json(ROOT/'prof'/OUTPUTS[3],plan)
    m.write_json(ROOT/'prof'/OUTPUTS[4],dict(experiment='E74',version=m.VERSION,candidate_cases=17,legacy_cases_unchanged=37,
        quant_candidate_cases_per_build=52,optimization_builds=['O0','O2'],invalid_result_or_bundle_guards=guards,
        semantic_mutations_detected=detected,cli_checks=cli,source_sha256=before,bundle_sha256=b['bundle_sha256'],
        bundle_bytes=(a.work/'bundle.json').stat().st_size,gpu_executed=False,R02_closed=False,
        production_changed=False,quick_rerun=False,prior_production_quick='E73 50/50 OK exit0 delta0; new top not production integrated'))
    print('PASS E74 CPU supplement17 O0/O2 independent references; quant52/build; legacy37 unchanged')
    print(f'PASS E74 requirements12/budgets12; invalid guards{guards}; semantic mutations{len(detected)}: '+','.join(detected))
    print(f'PASS CLI{cli}: prepare/reuse rejection/parser-only compare/raw mismatch/stale-output removal; no GPU executed')
    print('P0 compact replacement-only: 15934759760 B/token; peak19918449700 B/s at efficiency80%; fullburst credits13 at256B/200ns')
    print('OPEN R02 original GPU backend/numerical policy, runtime trace, final product targets, memory tier/cost, physical sizing. Not a v1 release.')
    print('No GPU/source download/install/RTL/production change; quick not rerun; E73 production50/50 prior evidence only.')

if __name__=='__main__':main()
