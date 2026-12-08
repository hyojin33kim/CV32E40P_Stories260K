#!/usr/bin/env python3
"""Analytical budget checks and injected faults, never model or RTL validation."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import tempfile

import deepseek_requirements_v02 as m


def check(module):
    req=module.requirements_v02()
    assert {r['id'] for r in req}=={f'R{i:02d}' for i in range(1,13)}
    assert all(r['status']=='draft' and r['rtl_authorized'] is False for r in req)
    work={(r['operator'],r['unit']):r['count'] for r in module.extra_work(1048576)}
    assert work['RMSNorm','rsqrt']==169
    assert work['RMSNorm','square']==488960
    assert work['SwiGLU','silu']==645120,'shared expert nonlinear'
    assert work['reference online attention','exp']==1600000
    assert work['reference online attention','divide']==1310720
    assert work['activation/cache quantization','quantized_values']==5689856
    assert work['fine TopK','heap_compare_upper']==51052544
    io={r['operator']:r for r in module.nonlinear_io()}
    assert io['RMSNorm']['fused_boundary_data_bytes']==1955840
    assert io['SwiGLU']['named_unfused_data_bytes']==39260160
    assert io['RoPE']['named_unfused_data_bytes']==5*io['RoPE']['fused_boundary_data_bytes']
    p={r['operator']:r for r in module.precision_rows()}
    assert p['router']['source_input_tensor_dtype_assumption']=='fp32','router tensor dtype'
    assert p['router']['storage_weight_dtype']=='bf16'
    assert sum(r['mac_per_token'] for r in p.values())==16129982464
    sup=module.supplements(1048576)
    assert sup['router_extra_source_materialized_rw_bytes']==629145600,'router materialization'
    assert sup['rope_two_tables_complex64_bytes']==536870912
    assert sup['host_sampling_positive_peak_bytes']==2068480
    assert sup['norm_weight_bf16_bytes']==977920
    # Queue resources and codebit/granule arithmetic, independent from addresses.
    for candidate in module.CANDIDATES:
        for q,(credits,burst) in module.QUEUE_PROFILES.items():
            no=module.enriched_map(candidate,q,False);coded=module.enriched_map(candidate,q,True)
            assert no['added_router_weight_tile_bytes']==32768,'router tile'
            assert no['added_hc_post_tile_bytes']==24576
            assert no['added_dma_role_bytes']==credits*(32+burst)
            shared_round=((no['supplemented_shared_span_bytes']+16383)//16384)*16384
            private_round=2*((no['private_reserved_bytes']//2+16383)//16384)*16384
            assert no['rounded_data_bytes']==shared_round+private_round,'macro granules'
            assert coded['optional_code_storage_bytes']*8==no['rounded_data_bytes']*9,'code bit overhead'
            assert not no['whole_chip_feasible']
    assert module.enriched_map('g8_external','deep',True)['optional_code_storage_bytes']==387072
    assert module.enriched_map('g16_external','deep',True)['optional_code_storage_bytes']==460800
    assert module.enriched_map('g8_internal_logits','deep',True)['optional_code_storage_bytes']==829440
    assert module.matrix_local_traffic()['named_matrix_local_bytes']==50544837632,'local staged matrix traffic'
    assert module.traffic(1048576,'g8_external')==16057869136,'placed activation duplicate/missing'
    assert module.traffic(1048576,'g8_external')-module.traffic(1048576,'g16_external')==66453504
    assert module.traffic(1048576,'g8_external')-module.traffic(1048576,'g8_internal_logits')==517120
    for context in module.CONTEXTS:
        for candidate in module.CANDIDATES:
            one=module.demand(context,candidate,1,1,'none')
            assert one['aggregate_tps']==1
            assert not one['compute_schedule_and_capacity_verified']
            for batch in (1,4,16):
                none=module.demand(context,candidate,batch,10,'none')
                dense=module.demand(context,candidate,batch,10,'dense_only')
                same=module.demand(context,candidate,batch,10,'identical_experts')
                assert none['useful_link_bytes_per_s']==one['useful_link_bytes_per_s']*batch*10,'batch no reuse'
                assert none['logical_mac_per_s']==one['logical_mac_per_s']*batch*10,'aggregate MAC'
                assert none['aggregate_tps']==10*batch
                assert none['packed_kv_capacity_bytes']==one['packed_kv_capacity_bytes']*batch
                assert none['useful_link_bytes_per_s']>=dense['useful_link_bytes_per_s']>=same['useful_link_bytes_per_s']
    d=module.dma_need(160578691360,200)
    # Exact integer ceiling using a rational bandwidth-delay product.
    assert d['bandwidth_delay_credits']==126==(160578691360*200+256000000000-1)//256000000000,'DMA credits'
    assert d['full_inflight_payload_bytes']==32256
    for peak,compute,expected in ((32,64,'memory'),(512,64,'logical_MAC'),(512,1024,'DMA')):
        r=module.ceilings(1048576,'g8_external',peak,.8,compute)
        assert r['limiting_named_service']==expected
        assert r['named_service_ceiling_tps']==min(r['named_memory_ceiling_tps'],r['named_mac_ceiling_tps'],r['named_dma_ceiling_tps']),'resource ceiling min'
        assert not r['performance_verified']
    for fn,args in [(module.enriched_map,('bad',)),(module.demand,(4096,'g8_external',2,10,'none')),(module.dma_need,(-1,200))]:
        try:fn(*args)
        except ValueError:pass
        else:raise AssertionError('invalid scenario accepted')


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);a=p.parse_args()
    metadata=m.ROOT/'prof/deepseek_v02_run.json';metadata.unlink(missing_ok=True)
    for old in m.ROOT.glob('prof/deepseek_v02_*.csv'):old.unlink()
    check(m);print('E44 CHECK PASS source casts/residual units/role reservations/batch reuse/ports/DMA/resource ceilings',flush=True)
    src=Path(m.__file__).read_text()
    faults=[('shared nonlinear','L*(K+1)*F','L*K*F'),
        ('router precision',"tensor='fp32' if router or fmt=='fp32'", "tensor='fp32' if fmt=='fp32'"),
        ('router materialization','2*L*E*D*4','L*E*D*4'),
        ('router tile',"add('router_fp32_weight_tile',16*512*4", "add('router_fp32_weight_tile',16*512*2"),
        ('granule floor','math.ceil(shared/16384)*16384','math.floor(shared/16384)*16384'),
        ('ECC','(data//8)*9 if ecc','(data//8)*8 if ecc'),
        ('double spill',"+qospill+output+small","+2*qospill+output+small"),
        ('batch reuse',"matrix_batch=mat*batch if reuse=='none'","matrix_batch=mat if reuse=='none'"),
        ('aggregate MAC','mac*batch*tps','mac*tps'),
        ('DMA credits','(1e9*burst_bytes)','(2e9*burst_bytes)'),
        ('ceiling max','named_service_ceiling_tps=min(rates.values())','named_service_ceiling_tps=max(rates.values())'),
        ('FP4 expansion',"expanded=m*n*c if fmt=='fp4'","expanded=0 if fmt=='fp4'")]
    detected=[]
    with tempfile.TemporaryDirectory(dir=m.ROOT/'.scratch',prefix='v02_fault_') as temp:
        for i,(name,old,new) in enumerate(faults):
            assert old in src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'v02_mutant_{i}',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            try:check(module)
            except (AssertionError,ValueError) as e:detected.append(name);print('MUTATION DETECTED',name,str(e),flush=True)
            else:raise AssertionError('mutation escaped '+name)
    out=m.ROOT/'.scratch/deepseek_v02_e44';out.mkdir(parents=True,exist_ok=True);(out/'summary.json').write_text('stale')
    try:m.generate(Path('/tmp/nonexistent-deepseek-v02-e44'),out)
    except (ValueError,FileNotFoundError):pass
    else:raise AssertionError('invalid source accepted')
    assert not (out/'summary.json').exists()
    report=m.generate(a.source_dir,out);report.update(mutations_detected=detected,stale_output_removed=True,checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),artifact_sha256={})
    for f in sorted(out.glob('*.csv')):
        dst=m.ROOT/'prof'/('deepseek_v02_'+f.name);shutil.copyfile(f,dst);report['artifact_sha256'][dst.name]=hashlib.sha256(dst.read_bytes()).hexdigest()
    metadata.write_text(json.dumps(report,indent=2)+'\n')
    print('COUNTS',report['counts'],flush=True)
    print('MATRIX_LOCAL_BYTES',report['matrix_local_traffic']['named_matrix_local_bytes'],flush=True)
    for candidate in m.CANDIDATES:print('CANDIDATE',json.dumps(m.enriched_map(candidate,'deep',True),sort_keys=True),flush=True)
    print('EXAMPLE_DEMAND',json.dumps(m.demand(1048576,'g8_external',1,10,'none'),sort_keys=True),flush=True)
    print('EXAMPLE_DMA',json.dumps(m.dma_need(m.demand(1048576,'g8_external',1,10,'none')['useful_link_bytes_per_s'],200),sort_keys=True),flush=True)
    print('E44 PASS analytical requirements v0.2; full runtime/physical performance unverified',len(detected),flush=True)

if __name__=='__main__':main()
