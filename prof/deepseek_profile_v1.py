#!/usr/bin/env python3
"""E74 conditional requirements and numerical qualification supplement.
No GPU execution, no source download, no authority to close R02.
"""
import argparse
import copy
import csv
from decimal import Decimal, ROUND_CEILING
import hashlib
import json
from pathlib import Path
import deepseek_backend_contract as legacy
import deepseek_requirements_v02 as v02
import deepseek_system_envelope as system
import deepseek_weight_image as image
import deepseek_budget as budget
import deepseek_numeric_gates as gates
import check_deepseek_numeric_ref as nr
import deepseek_fp8_mapping as fp
import check_deepseek_fp8_mapping as fpcheck
import check_deepseek_matrix_formats as mf

ROOT=Path(__file__).resolve().parents[1]
REVISION='314113f8a7dadb388215396ba5fbee2c610a04d6'
SCHEMA='deepseek-qualification-supplement/1'
VERSION='1.0-review'

def digest(obj):return hashlib.sha256(json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def recorded_hashes():
    d=json.loads((ROOT/'prof/deepseek_source_audit_result.json').read_text())
    if d['revision']!=REVISION or len(d['files'])!=7:raise ValueError('recorded source identity')
    return {r['path']:r['sha256'] for r in d['files']}

def supplement(work):
    mf.WORK=work;libs=[mf.build('O0'),mf.build('O2')]
    fp_libs=[fp.c_load(Path(lib._name)) for lib in libs]
    inputs=fpcheck.inputs();nums=[fpcheck.numeric_checks(lib,inputs) for lib in fp_libs]
    assert nums[0]==nums[1]
    quant=[nr.quant_checks(lib) for lib in libs];assert quant[0]==quant[1]
    cases=[]
    for c,r in zip(inputs,nums[0]):
        cases.append(dict(id='fp8_'+c['id'],kind='fp8_gemm',shape=dict(m=1,n=1,k=len(c['a'])),
            inputs=dict(a_u8=c['a'],w_u8=c['w'],sa_u8=c['sa'],sw_u8=c['sw']),
            candidate_bf16=[r['bf16_output']],candidate_fp32=r['fp32_result'],
            candidate_k32_trace_sha256=r['trace_sha256'],nan_payload_unfixed=r['nan_payload_not_fixed']))
    frozen=json.loads((ROOT/'prof/deepseek_numeric_gate_cases.json').read_text())
    for c in frozen['dot']:
        out=[gates.c_dot(lib,c['a'],c['w'],c['sa'],c['sw']) for lib in libs]
        terms=[float(gates.dyadic(8,a)*gates.dyadic(4,w)) for a,w in zip(c['a'],c['w'])]
        assert out[0]==out[1]==c['candidate_bf16']==nr.bf(gates.scaled(gates.reduce_terms(terms),c['sa'][0],c['sw'][0]))
        packed=[a|(b<<4) for a,b in zip(c['w'][::2],c['w'][1::2])]
        cases.append(dict(id='fp4_'+c['id'],kind='fp4_gemm',shape=dict(m=1,n=1,k=len(c['a'])),
            inputs=dict(a_u8=c['a'],w4_packed_u8=packed,sa_u8=c['sa'],sw_u8=c['sw']),
            candidate_bf16=[out[0]],diagnostic_alternative_bf16=c['alternative_bf16'],alternative_is_gpu=False))
    for c in frozen['attention']:
        out=[gates.c_attention(lib,c['kv_bf16']) for lib in libs]
        assert out[0]==out[1]==c['candidate']
        assert gates.online(c['kv_bf16'])['output_bf16']==out[0]['output_bf16']
        cases.append(dict(id=c['id'],kind='sparse_attn',shape=dict(heads=16,rows=65,dim=512),
            inputs=dict(representation='factored_bf16',q_first_bf16=nr.bf(8.0),q_other_bf16=0,
                        kv_row_bf16=c['kv_bf16'],indices=list(range(65)),sink_fp32=[0]*16,scale='1/sqrt(512)'),
            candidate_bf16=[out[0]['output_bf16']]*(16*512),candidate_den_fp32=out[0]['den_fp32'],
            diagnostic_alternative_bf16=c['alternative']['output_bf16'],alternative_is_gpu=False))
    bundle=dict(schema=SCHEMA,revision=REVISION,source_hashes_recorded=recorded_hashes(),source_reaudited_here=False,
        candidate_source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in (
            'prof/deepseek_numeric_ref.c','prof/deepseek_fp8_ref.c','prof/deepseek_matrix_formats.c','prof/deepseek_fp8_mapping.py','prof/deepseek_numeric_gates.py')},
        supplement_to='E41 schema1 fixed37 cases, not replaced or silently extended',cases=cases,
        qualification=dict(C_O0_O2=True,independent_cpu_reference=True,quant_candidate_cases_per_build=quant[0],
            gpu_executed=False,original_backend_equivalent=False,R02_closed=False,model_accuracy_verified=False,
            note='frozen CPU candidate expectations; source hashes are historical records, not a fresh audit'))
    bundle['bundle_sha256']=digest(bundle)
    return bundle

def validate_bundle(b):
    obj=copy.deepcopy(b);h=obj.pop('bundle_sha256',None)
    if digest(obj)!=h or b.get('schema')!=SCHEMA or b.get('revision')!=REVISION:raise ValueError('bundle identity/digest')
    ids=[r['id'] for r in b['cases']]
    expected={('fp8_'+c['id'],'fp8_gemm') for c in fpcheck.inputs()}
    frozen=json.loads((ROOT/'prof/deepseek_numeric_gate_cases.json').read_text())
    expected|={('fp4_'+c['id'],'fp4_gemm') for c in frozen['dot']}
    expected|={(c['id'],'sparse_attn') for c in frozen['attention']}
    if len(ids)!=17 or len(set(ids))!=17 or {(c['id'],c['kind']) for c in b['cases']}!=expected:raise ValueError('supplement coverage')
    hashes=b.get('candidate_source_hashes',{})
    paths=('prof/deepseek_numeric_ref.c','prof/deepseek_fp8_ref.c','prof/deepseek_matrix_formats.c','prof/deepseek_fp8_mapping.py','prof/deepseek_numeric_gates.py')
    if hashes!={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}:raise ValueError('candidate source changed')
    if b.get('source_hashes_recorded')!=recorded_hashes():raise ValueError('recorded source hash mismatch')
    q=b['qualification']
    if any(q.get(k) is not False for k in ('gpu_executed','original_backend_equivalent','R02_closed','model_accuracy_verified')) or b.get('source_reaudited_here') is not False:
        raise ValueError('CPU preparation cannot claim backend qualification')
    return h

def compare_supplement(bundle,result,synthetic=False):
    h=validate_bundle(bundle)
    if result.get('schema')!=SCHEMA or result.get('bundle_sha256')!=h or result.get('revision')!=REVISION:
        raise ValueError('result identity')
    if result.get('source_hashes')!=bundle['source_hashes_recorded']:raise ValueError('result source mismatch')
    provenance=result.get('provenance')
    if provenance!='upstream-gpu' and not (synthetic and provenance=='synthetic'):raise ValueError('result provenance')
    if provenance=='upstream-gpu':
        env=result.get('environment',{})
        if not all(isinstance(env.get(k),str) and env[k] for k in ('gpu','torch','tilelang','cuda','compiler')):
            raise ValueError('missing backend fingerprint')
        if not legacy.torch_version_ok(env['torch']) or env['tilelang']!='0.1.12':raise ValueError('unsupported backend version')
        capability=env.get('capability')
        if not isinstance(capability,list) or len(capability)!=2 or any(type(v)!=int for v in capability) or capability<[8,9]:raise ValueError('backend capability gate')
        if any(result.get('kernel_smoke',{}).get(k) is not True for k in ('fp4_gemm','fp8_gemm','sparse_attn')):
            raise ValueError('kernel compile/run smoke missing')
    got=result.get('cases',[]);ids=[r['id'] for r in got]
    if len(ids)!=len(set(ids)) or set(ids)!={c['id'] for c in bundle['cases']}:raise ValueError('result coverage')
    byid={r['id']:r for r in got};reports=[]
    for c in bundle['cases']:
        values=byid[c['id']].get('output_bf16');expected=c['candidate_bf16']
        if not isinstance(values,list) or len(values)!=len(expected) or any(type(v)!=int or not 0<=v<65536 for v in values):raise ValueError('result output shape/type')
        mismatch=sum(a!=b for a,b in zip(values,expected))
        nan_class_mismatch=sum(a!=b and (a&0x7fff)>0x7f80 and (b&0x7fff)>0x7f80 for a,b in zip(values,expected))
        reports.append(dict(id=c['id'],kind=c['kind'],elements=len(values),bit_mismatches=mismatch,both_nan_bit_mismatches=nan_class_mismatch))
    return dict(schema=SCHEMA,all_bit_exact=all(r['bit_mismatches']==0 for r in reports),cases=reports,
        provenance_self_report=provenance,synthetic=provenance=='synthetic',gpu_execution_verified_here=False,
        R02_closed=False,requires_legacy37_and_source_environment_execution_review=True,
        model_accuracy_verified=False,note='comparison is not execution attestation or numerical policy approval; mismatch needs owner decision, not automatic tolerance')

def requirements():
    old=list(csv.DictReader((ROOT/'prof/deepseek_v02_requirements.csv').open()))
    additions={
      'R01':('E39 fixed source7 hash/config, historical static evidence','runtime shape/precision/alias and fresh backend source audit'),
      'R02':('E40/E52/E56/E72 CPU candidates; E74 supplement17 replay','original backend quant/FP4/FP8/attention comparison and owner numerical acceptance'),
      'R03':('E61/E71 format/scale ownership; E73 actual control/partial bit transport','matrix arithmetic RTL and policy; mock output is not arithmetic evidence'),
      'R04':('E48/E50 64bit guards/AXI; E69..E73 native endpoints','SoC physical map, CPU access, controller narrow/CDC/isolation'),
      'R05':('E44/E45 cold/cache/tier model; E61 compact placement','tier choice, actual trace/hit/traffic and measured link/latency'),
      'R06':('E39 source online64; E40/E52 CPU attention candidate/witnesses','original BF16 probability/FP32 denominator/exp/backend agreement'),
      'R07':('E44/E68 named buffer alternatives; E73 explicit control registers','reconcile lifetimes/ports/ECC/math engine/area/timing and whole-chip peak'),
      'R08':('E50 single-service transport; E73 actual control/result/fault path','throughput concurrency/overlap, real operand/result DMA and MATRIX_JOB lowering'),
      'R09':('E29/E34/E44 static sparse index/lookup costs','actual topK/tie/index trace, gather/dedup correctness and service latency'),
      'R10':('E29/E42/E44/E45 static Engram/embedding lookup rows, scales and locality sensitivity','actual lookup locality/hash/collision/alias/dedup and physical service/DMA latency'),
      'R11':('A full logits external, host sampling selected; E73 result hold transport','real logits/sampling/RNG/runtime publication and token latency'),
      'R12':('P0 first verification 4K/B1/1tps selected; E73 component proof','final product workload/tier/cost, calibration, end-to-end model acceptance'),
    }
    return [dict(id=r['id'],priority=r['priority'],requirement=r['requirement'],acceptance=r['acceptance'],
       evidence=additions[r['id']][0],open_gate=additions[r['id']][1],status='partial_open',version=VERSION,
       first_validation_context=4096,first_validation_batch=1,first_validation_tps=1,
       product_target_approved=False,resource_or_performance_qualified=False) for r in old]

def budgets():
    inv=system.inventory();rows=budget.matrix_rows()
    compact=[image.budget(r,image.COMPACT4 if r['reference_weight_dtype']=='fp4' else image.NATIVE) for r in rows]
    expanded=[image.budget(r,image.EXPANDED4 if r['reference_weight_dtype']=='fp4' else image.NATIVE) for r in rows]
    compact_load=sum(r['load_per_token'] for r in compact);expanded_load=sum(r['load_per_token'] for r in expanded)
    out=[]
    for context,tps,name in ((4096,1,'P0_selected_first_validation'),(32768,1,'P1_sensitivity_only'),(32768,10,'P2_sensitivity_only'),(1048576,10,'P3_sensitivity_only')):
        base=v02.demand(context,'g8_external',1,tps,'none')
        baseline=base['conditional_bytes_per_batch'];nonmatrix=baseline-inv['cold_matrix']
        for layout,wload in (('E44_named_baseline',inv['cold_matrix']),('E61_compact_weight_replacement_only',compact_load),('E61_expanded_weight_replacement_only',expanded_load)):
            payload=nonmatrix+wload;useful=payload*tps
            peak=int((Decimal(useful)/Decimal('0.8')).to_integral_value(rounding=ROUND_CEILING))
            outstanding=(useful*200+256*1000000000-1)//(256*1000000000)
            out.append(dict(workload=name,context=context,batch=1,tps=tps,layout=layout,
                conditional_named_bytes_per_token=payload,weight_scale_bytes_per_token=wload,nonmatrix_baseline_held_bytes=nonmatrix,
                useful_bytes_per_s=useful,peak_bytes_per_s_if_eff80=peak,logical_mac_per_s=base['logical_mac_per_s'],
                assumed_burst_bytes=256,assumed_latency_ns=200,full_burst_outstanding_floor=outstanding,
                local_compact_transform_bytes_per_token=sum(r['local_transform_bytes_per_token'] for r in compact) if layout.startswith('E61_compact') else 0,
                performance_measured=False,physical_traffic_bound=False,nonmatrix_schedule_revalidated=False))
    return out

def plan(bundle):
    return dict(version=VERSION,scope='P0 verification requirements review; final product targets open',
        selected=dict(candidate='A',group=8,m_tile=16,k_tile=512,local_memory_review_bytes=524288,
                      external_full_logits=True,host_sampling=True,first_context=4096,first_batch=1,first_tps=1),
        numerical_preparation=dict(supplement_sha256=bundle['bundle_sha256'],supplement_cases=17,legacy_E41_cases=37,
            source_hashes_historical_only=True,R02_closed=False,backend_execution_missing=True),
        release_ready=False,product_target_approved=False,hardware_sizing_frozen=False,
        actual_model_trace=False,actual_model_performance=False,
        open_decisions=['original backend environment/execution and numerical mismatch policy','representative runtime trace/calibration',
                        'final context/tps/batch','memory tier/bandwidth/latency/cost','whole-chip bank/port/math throughput feasibility'],
        requirement_status={r['id']:r['status'] for r in requirements()},budgets=budgets(),
        local_memory_ledger=[dict(source='E44 A balanced data',bytes=344064,kind='named role envelope, not whole-chip'),
            dict(source='E44 optional codebit equivalent',bytes=387072,kind='alternative encoding, not additive'),
            dict(source='E68 fixed banks group8',bytes=325120,kind='alternative placement, not additive'),
            dict(source='E73 control logical data roles',bytes=948,kind='role overlap/metadata/math engine not reconciled; do not add blindly')],
        tier_proposal=dict(selected=False,recommendation='F1 matrix resident plus lookup backing, not owner-approved',
            matrix_enumerated_bytes=system.inventory()['matrix_capacity'],lookup_enumerated_bytes=system.inventory()['lookup_capacity'],
            values_are_checkpoint_sizes_or_dram_minimum=False),
        note='conditional necessary budgets are not an end-to-end latency forecast; no automatic v1.0 release or R1-C1 authorization')


def write_json(path,obj):
    path.write_text(json.dumps(obj,indent=2,allow_nan=False)+'\n')

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('prepare','compare'))
    p.add_argument('--bundle',type=Path,required=True)
    p.add_argument('--result',type=Path)
    p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    inputs=[a.bundle]+([a.result] if a.result else [])
    if a.output.resolve() in [x.resolve() for x in inputs]:p.error('output must differ from inputs')
    if a.action=='prepare':
        if a.bundle.exists():p.error('prepare requires a new bundle path')
        a.output.unlink(missing_ok=True)
        a.bundle.parent.mkdir(parents=True,exist_ok=True)
        work=a.bundle.parent/'candidate_build';work.mkdir(exist_ok=True)
        b=supplement(work);validate_bundle(b);write_json(a.bundle,b);write_json(a.output,plan(b))
        return 0
    if a.result is None:p.error('compare requires --result')
    a.output.unlink(missing_ok=True)
    report=compare_supplement(json.loads(a.bundle.read_text()),json.loads(a.result.read_text()))
    write_json(a.output,report)
    return 0 if report['all_bit_exact'] else 1

if __name__=='__main__':raise SystemExit(main())
