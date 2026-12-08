#!/usr/bin/env python3
"""Integrated analytical requirements. All rates/queues/fusion are assumptions."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from deepseek_budget import D,F,L,H,HD,Q,HC,E,K,V,matrix_rows,context_budget,summary
from deepseek_requirements import CONTEXTS,requirement_rows
from deepseek_memory_accounting import combined
from deepseek_buffer_map import plan,allocate,PHASES,END
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]
CANDIDATES=('g8_external','g16_external','g8_internal_logits')
QUEUE_PROFILES={'lean':(8,256),'balanced':(32,256),'deep':(128,256)}


def extra_work(context):
    c=context_budget(context);pos=c['candidate_only_index_mac']//(32*128)
    norm_vectors=[('block norms',D,2*L),('q norm',Q,L),('window norm',HD,L),('compressed norm',HD,4),('index key norm',128,4),('final norm',D,1)]
    rows=[]
    def add(name,unit,count,evidence):rows.append(dict(operator=name,unit=unit,count=count,evidence=evidence))
    elems=sum(n*calls for _,n,calls in norm_vectors)
    quant_values=sum(r['n']*r['calls_per_decode'] for r in matrix_rows() if r['reference_weight_dtype'] in ('fp4','fp8'))
    quant_groups=sum(math.ceil(r['n']/32)*r['calls_per_decode'] for r in matrix_rows() if r['reference_weight_dtype'] in ('fp4','fp8'))
    fake_values=L*HD+4*HD+4*128+8*32*128+L*H*HD
    fake_groups=L*HD//32+4*HD//16+4*128//32+8*32*128//32+L*H*HD//32
    add('activation/cache quantization','quantized_values',quant_values+fake_values,'named source conversions; fused implementation latency unknown')
    add('activation/cache quantization','scale_groups',quant_groups+fake_groups,'per32 except compressed KV per16')
    add('RMSNorm','square',elems,'model.py:RMSNorm; BF16 data/FP32 reduction assumption')
    add('RMSNorm','reduction_add',sum((n-1)*calls for _,n,calls in norm_vectors),'named norm calls, even decode')
    add('RMSNorm','rsqrt',sum(calls for _,_,calls in norm_vectors),'one per normalized vector')
    add('RMSNorm','multiply',2*elems,'normalize and learned weight')
    add('HC statistics','square',2*L*HC*D,'hc_mixes; matrix MAC already counted')
    add('HC statistics','rsqrt',2*L,'one flattened residual statistic')
    add('HC pre','multiply',2*L*HC*D,'collapse HC streams')
    add('HC pre','reduction_add',2*L*(HC-1)*D,'collapse HC streams')
    add('HC post','multiply',2*L*(HC*HC+HC)*D,'comb residual and post input')
    add('HC post','add',2*L*(HC*(HC-1)+HC)*D,'comb sum and residual addition')
    add('HC Sinkhorn','sigmoid',2*L*2*HC,'kernel.py:hc_split_sinkhorn, pre/post')
    add('HC Sinkhorn','exp',2*L*HC*HC,'initial row softmax')
    add('HC Sinkhorn','divide',2*L*HC*HC*40,'20 row/column normalizations')
    add('SwiGLU','silu',L*(K+1)*F,'one selected/shared expert at a time')
    add('SwiGLU','multiply',L*(K+1)*F,'silu(gate)*up; silu implementation not decomposed')
    add('SwiGLU','clamp_compare',3*L*(K+1)*F,'up two sides, gate upper bound')
    add('routing weights','divide',L*K,'ModelArgs norm_topk_prob=True; six selected weights')
    add('routing','softplus_sqrt',L*E,'Gate score_func sqrtsoftplus; threshold/backend implementation unknown')
    add('routing','heap_compare_upper',L*E*(2*math.ceil(math.log2(K))+1),'proposed binary heap top6, upper budget, not torch algorithm')
    add('index non-dot','relu',32*pos,'candidate-only scan proposal; full reference executes more')
    add('index non-dot','multiply',32*pos,'head weighting')
    add('index non-dot','reduction_add',31*pos,'sum 32 heads')
    add('fine TopK','heap_compare_upper',pos*(2*9+1),'top512 proposed heap budget; not measured comparisons')
    add('candidate block max','compare',math.ceil(context/8)*7,'block8 reduction, proposal')
    add('fine id sort','sort_compare_upper',8*512*9,'512 selected ids mergesort budget; original torch sort algorithm unspecified')
    add('candidate TopK','heap_compare_upper',math.ceil(context/8)*(2*11+1),'top2048 block records at layer20, proposed heap budget')
    # Rotary tail64 =32 complex pairs, query/output64heads + window + emitting compressed + index queries/keys.
    pairs=(2*L*H+L+4+8*32+4)*32
    add('RoPE','multiply',4*pairs,'complex multiply: four scalar products per pair')
    add('RoPE','add',2*pairs,'complex multiply: two adds per pair')
    selected=18*min(512,context//2)+20*min(512,context)+40*min(128,context)
    blocks=38*10+2*2
    add('reference online attention','exp',H*selected+H*blocks+L*H,'probabilities, block rescale, sink; candidate E36 two-pass differs')
    add('reference online attention','divide',L*H*HD,'final normalization')
    add('compress pool','softmax_elements',3*2*HD,'three encoder groups, ratio2, even completion')
    add('Engram gate','weighted_dot_elements',2*HC*D,'per-HC normalized gate; parameter product and norm costs remain separate')
    add('Engram gate','sigmoid',2*HC,'one scalar gate per HC copy')
    return rows


def nonlinear_io():
    # Named array data movement, excludes separately counted parameters/scalar work.
    norm=488960
    rope_pairs=(2*L*H+L+4+8*32+4)*32
    return [dict(operator='RMSNorm',fused_boundary_data_bytes=4*norm,named_unfused_data_bytes=40*norm+169*4,
                 scope='BF16 input/output; FP32 cast/square/reduce/normalize/weight product/cast; scalar work incomplete'),
            dict(operator='RoPE',fused_boundary_data_bytes=8*rope_pairs,named_unfused_data_bytes=40*rope_pairs,
                 scope='BF16 complex-pair boundary; FP32 cast/product/copy; frequency reads counted separately'),
            dict(operator='SwiGLU',fused_boundary_data_bytes=6*L*(K+1)*F,named_unfused_data_bytes=(62*L*K+54*L)*F,
                 scope='BF16 gate/up read and hidden write; named FP32 casts/clamps/silu/products; scalar weights separate')]


def supplements(context):
    norms=(2*L+1)*D+L*Q+L*HD+4*HD+4*128
    return dict(context=context,assumed_max_seq_len=context,router_fp32_weight_elements=L*E*D,
        router_extra_source_materialized_rw_bytes=2*L*E*D*4,
        router_parameter_bf16_bytes=L*E*D*2,
        norm_weight_bf16_bytes=norms*2,norm_weight_fp32_bytes=norms*4,
        hc_base_scale_fp32_bytes=2*L*(24+3)*4,attention_sink_fp32_bytes=L*H*4,
        route_bias_fp32_bytes=L*E*4,engram_qk_weight_bf16_bytes=2*2*HC*D*2,
        rope_two_tables_complex64_bytes=2*context*32*8,
        rope_ideal_row_reads_bytes=(2*L+L+4+8+4)*32*8,
        host_sampling_positive_peak_bytes=4*V*4,
        host_sampling_exp_random_values=V,host_sampling_argmax_compares=V-1,
        host_temperature_zero_extra_arrays_bytes=0)


def enriched_map(candidate,queue='balanced',ecc=False):
    if candidate not in CANDIDATES or queue not in QUEUE_PROFILES or type(ecc)!=bool:raise ValueError('candidate/queue/ECC')
    g=16 if candidate=='g16_external' else 8
    policy='qo_external' if candidate=='g8_internal_logits' else 'qo_logits_external'
    base,slots,events=plan(policy,g,16,1,1,True)
    slots=[{k:v for k,v in s.items() if k!='offset'} for s in slots]
    def add(name,size,labels):
        mask=sum(1<<e['event'] for e in events if e['phase'] in labels)
        slots.append(dict(name=name,bytes=size,pool='shared',mask=mask,role='E44 explicit service reservation'))
    add('router_fp32_weight_tile',16*512*4,('ffn_norm_router',))
    add('hc_post_fp32_tiles',3*HC*512*4,('hc_attn_post','hc_ffn_post'))
    credits,burst=QUEUE_PROFILES[queue]
    add('dma_descriptor_records',credits*32,tuple(PHASES)+('head_collapse','lm_head','return_outputs'))
    add('dma_full_return_reservation',credits*burst,tuple(PHASES)+('head_collapse','lm_head','return_outputs'))
    packed=allocate(slots)
    shared=max(s['offset']+s['bytes'] for s in packed if s['pool']=='shared')
    private=base['private_reserved_bytes']
    # Capacity granules are assumptions, not selected SRAM macros. Each private bank rounded separately.
    shared_rounded=math.ceil(shared/16384)*16384
    private_rounded=2*math.ceil((private//2)/16384)*16384
    data=shared_rounded+private_rounded
    physical=(data//8)*9 if ecc else data
    return dict(candidate=candidate,queue_profile=queue,ecc_9_over_8=ecc,
        base_e43_address_bytes=base['provisioned_combined_bytes'],
        added_router_weight_tile_bytes=next(s['bytes'] for s in packed if s['name']=='router_fp32_weight_tile'),
        added_hc_post_tile_bytes=next(s['bytes'] for s in packed if s['name']=='hc_post_fp32_tiles'),
        added_dma_role_bytes=sum(s['bytes'] for s in packed if s['name'].startswith('dma_')),
        supplemented_shared_span_bytes=shared,private_reserved_bytes=private,
        rounded_data_bytes=data,optional_code_storage_bytes=physical,
        dma_credits=credits,burst_bytes=burst,descriptor_bytes=credits*32,full_return_reserve_bytes=credits*burst,
        fits_selected_384k=physical<=384*1024,fits_selected_512k=physical<=512*1024,
        whole_chip_feasible=False)


def precision_rows():
    result=[]
    for r in matrix_rows():
        fmt=r['reference_weight_dtype'];router=r['operator']=='router'
        tensor='fp32' if router or fmt=='fp32' else 'fp8' if fmt in ('fp4','fp8') else 'bf16'
        result.append(dict(operator=r['operator'],storage_weight_dtype=fmt,source_input_tensor_dtype_assumption=tensor,
            source_weight_operand_dtype_assumption='fp32' if router else 'fp8_after_fp4_decode' if fmt=='fp4' else fmt,mac_per_token=r['mac_per_decode'],
            runtime_numeric_precision_verified=False))
    return result


def matrix_local_traffic():
    read=write=activation=partial=0
    for r in matrix_rows():
        n,m,c,fmt=r['n'],r['m'],r['calls_per_decode'],r['reference_weight_dtype']
        raw=r['cold_weight_bytes_per_decode']
        # Ingress write + operand/decode read. FP4 expanded to FP8, router BF16 to FP32.
        read+=raw;write+=raw
        expanded=m*n*c if fmt=='fp4' else 4*m*n*c if r['operator']=='router' else 0
        read+=expanded;write+=expanded
        scalar=1 if fmt in ('fp4','fp8') else 4 if fmt=='fp32' or r['operator']=='router' else 2
        activation+=math.ceil(m/16)*n*scalar*c
        partial+=2*(math.ceil(n/512)-1)*m*4*c
    return dict(weight_ingress_and_operand_read_bytes=read,weight_ingress_and_expansion_write_bytes=write,
        tiled_activation_read_bytes=activation,partial_checkpoint_read_write_bytes=partial,
        named_matrix_local_bytes=read+write+activation+partial)


def traffic(context,candidate):
    if candidate not in CANDIDATES:raise ValueError('candidate')
    mode='packed_candidate_g16' if candidate=='g16_external' else 'packed_candidate_g8'
    base=combined(context,mode,'internal_or_streamed')
    qospill=10485760
    output=0 if candidate=='g8_internal_logits' else V*4
    # Baseline E42 internal omits all activation-boundary reads/writes. Add only specified placement.
    supp=supplements(context)
    small=sum(supp[k] for k in ('norm_weight_bf16_bytes','hc_base_scale_fp32_bytes','attention_sink_fp32_bytes','route_bias_fp32_bytes','engram_qk_weight_bf16_bytes','rope_ideal_row_reads_bytes'))
    return base['conditional_link_bytes_per_token']+qospill+output+small


def demand(context,candidate,batch,tps,reuse):
    if batch not in (1,4,16) or tps not in (1,10,30) or reuse not in ('none','dense_only','identical_experts'):raise ValueError('workload scenario')
    s=summary();mat=s['matrix_cold_weight_bytes_per_decode']
    routed=sum(r['cold_weight_bytes_per_decode'] for r in matrix_rows() if r['operator'].startswith('routed.'))
    matrix_batch=mat*batch if reuse=='none' else routed*batch+(mat-routed) if reuse=='dense_only' else mat
    extra=traffic(context,candidate)-mat
    bytes_batch=matrix_batch+batch*extra
    c=context_budget(context);mac=s['matrix_mac_per_decode']+c['attention_mac']+c['candidate_only_index_mac']
    return dict(context=context,candidate=candidate,batch=batch,per_sequence_tps=tps,reuse_assumption=reuse,
        aggregate_tps=batch*tps,conditional_bytes_per_batch=bytes_batch,
        useful_link_bytes_per_s=bytes_batch*tps,logical_mac_per_s=mac*batch*tps,
        packed_kv_capacity_bytes=batch*(c['packed_global_kv_bytes']+c['packed_window_capacity_bytes']),
        compute_schedule_and_capacity_verified=False)


def dma_need(useful_bps,latency_ns,burst_bytes=256):
    if useful_bps<0 or latency_ns<0 or burst_bytes<=0:raise ValueError('DMA scenario')
    credits=math.ceil(useful_bps*latency_ns/(1e9*burst_bytes))
    return dict(useful_bytes_per_s=useful_bps,assumed_latency_ns=latency_ns,burst_bytes=burst_bytes,
        bandwidth_delay_credits=credits,full_inflight_payload_bytes=credits*burst_bytes,
        assumed_descriptor_bytes=credits*32,measured=False)


def ceilings(context,candidate,peak_gbps,efficiency,logical_gmacps):
    row=demand(context,candidate,1,1,'none')
    mem=peak_gbps*1e9*efficiency/row['useful_link_bytes_per_s']
    comp=logical_gmacps*1e9/row['logical_mac_per_s']
    dma=128*256/(200e-9)/row['useful_link_bytes_per_s']
    rates={'memory':mem,'logical_MAC':comp,'DMA':dma}
    return dict(context=context,candidate=candidate,assumed_peak_link_GBps=peak_gbps,
        assumed_link_efficiency=efficiency,assumed_aggregate_logical_GMACps=logical_gmacps,
        named_memory_ceiling_tps=mem,named_mac_ceiling_tps=comp,
        assumed_dma_credits=128,assumed_dma_latency_ns=200,assumed_dma_burst_bytes=256,
        named_dma_ceiling_tps=dma,named_service_ceiling_tps=min(rates.values()),limiting_named_service=min(rates,key=rates.get),
        performance_verified=False,precision_throughput_equal_proxy=True)


def requirements_v02():
    rows=requirement_rows()
    changes={
        'R01':('E39 pinned source hashes/config; E44 runtime limits explicitly assumed','runtime graph/shapes and max_seq_len/max_batch overrides unexecuted'),
        'R02':('E40 independent C candidate; E44 router FP32 tensor casts','backend numeric agreement/model quality unverified; GPU gate deferred'),
        'R03':('E29 matrix work; E44 per-operator source tensor vs storage precision','native mixed-precision rates/partial-scale order and RTL interface unverified'),
        'R05':('E42/E44 placement and weight reuse/cache sensitivity','cold baseline; hit/union-expert/physical traffic and system tier choice unverified'),
        'R06':('E39 online BF16 source vs E36 FP32 two-pass proposal kept separate','actual numeric/dataflow contract must be chosen before RTL acceptance'),
        'R07':('E43 lifetimes plus E44 router/HC/DMA/granule/optional codebit storage','named local envelope only; ports/banks/ECC/queues/area/timing incomplete'),
        'R08':('E44 bandwidth-delay credits and 8/32/128 queue stress','not current AXI_CRED units; burst/latency/order/backpressure/dedup interface unverified'),
        'R09':('E44 streaming heap comparison upper budgets and records','heap/tie/block ordering vs original TopK and numeric semantics unverified'),
        'R10':('E29 lookup rows; E44 Engram gate/parameter work','actual lookup locality/burst/hash/DMA transaction distribution unverified'),
        'R11':('E43 full logits+main_hidden retained; E44 host sampling workspace','A external full logits/host sampling selected; sampling precision/RNG/latency and output transport detail unresolved'),
        'R12':('E44 primary A and alternatives B/C; necessary rate scenarios','owner selected A/512KiB review envelope; context/tps/batch/external tier/cost not chosen; no RTL authorization')}
    for r in rows:
        if r['id'] in changes:r['evidence'],r['open_gap']=changes[r['id']]
        r['version']='0.2'
    return rows


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def generate(source,out):
    out.mkdir(parents=True,exist_ok=True)
    names=('work','precision','nonlinear_io','supplements','resources','demands','ceilings','dma','dma_ceilings','bank_rates','cache_sensitivity','vector_rates','candidates','requirements')
    for name in names:(out/(name+'.csv')).unlink(missing_ok=True)
    (out/'summary.json').unlink(missing_ok=True)
    audit_report=audit(source,load_manifest())
    work=[dict(context=t,**r) for t in CONTEXTS for r in extra_work(t)]
    supp=[supplements(t) for t in CONTEXTS]
    resources=[enriched_map(c,q,e) for c in CANDIDATES for q in QUEUE_PROFILES for e in (False,True)]
    demands=[demand(t,c,b,r,u) for t in CONTEXTS for c in CANDIDATES for b in (1,4,16) for r in (1,10,30) for u in ('none','dense_only','identical_experts')]
    roofs=[ceilings(t,c,p,e,m) for t in CONTEXTS for c in CANDIDATES for p in (32,128,256,512) for e in (.5,.8) for m in (64,256,1024)]
    dma=[dict(context=t,per_sequence_tps=r,**dma_need(demand(t,'g8_external',1,r,'none')['useful_link_bytes_per_s'],lat)) for t in CONTEXTS for r in (1,10,30) for lat in (50,200,500)]
    dma_caps=[]
    for t in CONTEXTS:
        for c in CANDIDATES:
            for name,(credits,burst) in QUEUE_PROFILES.items():
                for lat in (50,200,500):
                    dma_caps.append(dict(context=t,candidate=c,queue_profile=name,credits=credits,burst_bytes=burst,latency_ns_assumption=lat,
                        dma_payload_rate_ceiling_GBps=credits*burst/(lat*1e-9)/1e9,named_dma_tps_ceiling=credits*burst/(lat*1e-9)/traffic(t,c),actual_performance_verified=False))
    vector_rates=[dict(context=t,assumed_tps=rate,operator=r['operator'],unit=r['unit'],units_per_s=r['count']*rate) for t in CONTEXTS for rate in (1,10,30) for r in extra_work(t)]
    bank=[];local=matrix_local_traffic()['named_matrix_local_bytes']
    for r in (1,10,30):
        for clock in (120,400,800):
            for width in (16,32,64):
                needed=local*r;service=clock*1000000*width
                bank.append(dict(assumed_tps=r,clock_MHz_assumption=clock,port_bytes_per_cycle=width,
                    named_matrix_local_bytes_per_s=needed,aggregate_port_equivalents=math.ceil(needed/service),
                    actual_bank_count_verified=False))
    cache=[]
    for t in CONTEXTS:
        for c in CANDIDATES:
            for hit in (0,.5,.9):
                for rate in (1,10,30):
                    mat=summary()['matrix_cold_weight_bytes_per_decode'];total=traffic(t,c)-mat+mat*(1-hit)
                    cache.append(dict(context=t,candidate=c,assumed_weight_byte_hit=hit,assumed_tps=rate,
                        conditional_useful_bytes_per_s=total*rate,trace_hit_verified=False))
    candidates=[]
    for c in CANDIDATES:
        row=enriched_map(c,'deep',True);d=demand(1048576,c,1,10,'none')
        candidates.append(dict(candidate=c,rounded_data_bytes=row['rounded_data_bytes'],optional_coded_storage_bytes=row['optional_code_storage_bytes'],
            example_1M_10tps_peak_GBps=d['useful_link_bytes_per_s']/.8/1e9,
            example_1M_10tps_logical_GMACps=d['logical_mac_per_s']/1e9,
            assumed_dma_credits=row['dma_credits'],assumed_dma_burst_bytes=row['burst_bytes'],
            planning_combined_envelope_KiB=512 if c!='g8_internal_logits' else 1024,
            priority='primary' if c=='g8_external' else 'alternative',
            rationale='small local set' if c=='g8_external' else 'less KV reread, larger local set' if c=='g16_external' else 'resident logits; postprocess location/workspace unresolved',
            owner_selected_baseline=(c=='g8_external'),rtl_authorized=False,
            approved_target=False,whole_chip_feasible=False))
    groups=(work,precision_rows(),nonlinear_io(),supp,resources,demands,roofs,dma,dma_caps,bank,cache,vector_rates,candidates,requirements_v02())
    for name,rows in zip(names,groups):write_csv(out/(name+'.csv'),rows)
    report=dict(experiment='E44',version='0.2',owner_decision=dict(date='2026-12-08',candidate='g8_external',scope='selected planning baseline A; 512KiB review envelope; host sampling/full external logits; workload targets not selected; no RTL authorization'),source_revision=audit_report['revision'],
        source_hashes={r['path']:r['sha256'] for r in audit_report['files']},counts={name:len(rows) for name,rows in zip(names,groups)},
        formulas_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),matrix_local_traffic=matrix_local_traffic(),
        completed='named residual operator work, router cast/rope/sampling supplements, service reservations, port/DMA stress, batch/reuse/cache sensitivity, candidate comparison',
        assumptions=['text batch1 baseline; batch4/16 sensitivity only','source ModelArgs runtime defaults max_batch_size4/max_seq_len4096; axes require explicit runtime overrides, not executed','all positive rates/queues/ECC/granules are assumptions','E42 internal baseline plus E43 placement, no duplicate activation spill','logical MAC rate proxy does not establish native mixed-precision throughput','host sampling and complete logits retained; auxiliary main_hidden retained','DMA return payload fully buffered for service capacity stress; not mandatory minimum'],
        unverified=['source runtime precision/trace and actual weight reuse/cache','TopK tie semantics and heap implementation vs torch','DMA bank/ports/ECC area and timing','complete nonlinear/Engram/norm physical traffic','batch schedules, host latency, whole model correctness/performance/area/power'],
        no_download=True,upstream_executed=False,gpu_compared=False,new_rtl=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    print(json.dumps(generate(a.source_dir,a.out),indent=2))

if __name__=='__main__':main()
