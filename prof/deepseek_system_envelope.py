#!/usr/bin/env python3
"""A-baseline tier/target/cost decision packet; no product or market-price claims."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

from deepseek_budget import matrix_rows,summary,context_budget
from deepseek_requirements import CONTEXTS
from deepseek_requirements_v02 import demand,traffic,dma_need
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]
GIB=1<<30


def inventory():
    rows=matrix_rows();s=summary()
    routed=[r for r in rows if r['operator'].startswith('routed.')]
    return dict(matrix_capacity=sum(r['resident_weight_bytes'] for r in rows),
        routed_capacity=sum(r['resident_weight_bytes'] for r in routed),
        dense_capacity=sum(r['resident_weight_bytes'] for r in rows if not r['operator'].startswith('routed.')),
        cold_matrix=s['matrix_cold_weight_bytes_per_decode'],routed_read=sum(r['cold_weight_bytes_per_decode'] for r in routed),
        lookup_capacity=s['engram_table_bytes']+s['embedding_table_bytes'],
        engram_capacity=s['engram_table_bytes'],embedding_capacity=s['embedding_table_bytes'],
        lookup_useful=s['engram_lookup_bytes_per_decode']+s['embedding_lookup_bytes_per_decode'])


def aligned_record_io(size,stride,granule):
    """Mean and worst spans over the stride's modular offsets; base assumed granule aligned."""
    period=granule//math.gcd(stride,granule)
    spans=[math.ceil(((i*stride)%granule+size)/granule) for i in range(period)]
    return sum(spans)/period*granule,max(spans)*granule


def lookup_io(granule,layout):
    if granule not in (256,4096,65536) or layout not in ('source_split','packed_row'):raise ValueError('lookup layout')
    if layout=='source_split':
        v,vmax=aligned_record_io(256,256,granule);s,smax=aligned_record_io(8,8,granule)
        per=v+s;worst=vmax+smax;requests=2
    else:
        per,worst=aligned_record_io(264,264,granule);requests=worst//granule
    emb,embmax=aligned_record_io(10240,10240,granule)
    useful=48*264+10240
    return dict(layout=layout,granule_bytes=granule,logical_lookup_bytes=useful,
        mean_fetched_bytes=48*per+emb,worst_fetched_bytes=48*worst+embmax,
        engram_worst_requests_per_row=int(requests),embedding_worst_requests=int(embmax//granule),
        base_alignment_assumed=True,cache_hits_assumed=0,physical_trace_verified=False)


def lookup_delay(latency_us,concurrency,granule=4096,layout='source_split'):
    if latency_us<=0 or concurrency<=0:raise ValueError('lookup service')
    r=lookup_io(granule,layout)
    # Two sequential Engram sites, 24 rows at each; embedding is a separate dependency.
    waves=2*math.ceil(24*r['engram_worst_requests_per_row']/concurrency)+math.ceil(r['embedding_worst_requests']/concurrency)
    return dict(assumed_read_latency_us=latency_us,assumed_outstanding=concurrency,
        layout=layout,granule_bytes=granule,dependent_waves=waves,
        lookup_service_us=waves*latency_us,actual_latency_verified=False)


def runtime_state(context,batch):
    if context not in CONTEXTS or batch not in (1,4,16):raise ValueError('runtime state')
    c=context_budget(context)
    # Rope tables shared across batch; max_seq_len assumed equal to context.
    return batch*(c['packed_global_kv_bytes']+c['packed_window_capacity_bytes'])+512*context


def tiers(context,batch,fast_cache_gib=16):
    inv=inventory();state=runtime_state(context,batch)
    useful=traffic(context,'g8_external')
    lookup=lookup_io(4096,'source_split')['worst_fetched_bytes']
    # Single-token demands only; batch>1 capacity rows do not assert a working schedule.
    common=dict(context=context,batch=batch,runtime_state_named_bytes=state,enumeration_not_minimum=True)
    cache=fast_cache_gib*GIB
    dense=inv['dense_capacity'];available=max(0,cache-state-dense)
    fraction=min(1,available/inv['routed_capacity'])
    miss=inv['routed_read']*(1-fraction)
    return [dict(**common,tier='F0_all_resident',fast_data_bytes=inv['matrix_capacity']+inv['lookup_capacity']+state,
                 backing_data_bytes=0,fast_bytes_per_token=useful,backing_bytes_per_token=0,
                 uniform_routed_hit_fraction=1.,routed_miss_read_bytes_per_token=0,lookup_bytes_per_token=0,
                 capacity_precondition_met=True),
            dict(**common,tier='F1_matrix_resident',fast_data_bytes=inv['matrix_capacity']+state,
                 backing_data_bytes=inv['lookup_capacity'],fast_bytes_per_token=useful-inv['lookup_useful'],
                 backing_bytes_per_token=lookup,uniform_routed_hit_fraction=1.,routed_miss_read_bytes_per_token=0,
                 lookup_bytes_per_token=lookup,capacity_precondition_met=True),
            dict(**common,tier=f'F2_static_route_cache_{fast_cache_gib}GiB',fast_data_bytes=cache,
                 backing_data_bytes=inv['routed_capacity']+inv['lookup_capacity'],
                 fast_bytes_per_token=useful-inv['lookup_useful']-miss,backing_bytes_per_token=miss+lookup,
                 uniform_routed_hit_fraction=fraction,routed_miss_read_bytes_per_token=miss,
                 lookup_bytes_per_token=lookup,capacity_precondition_met=(cache>=state+dense))]


def target_rows(context,tps,batch,fast_cache_gib):
    rows=[]
    for t in tiers(context,batch,fast_cache_gib):
        bps_fast=t['fast_bytes_per_token']*batch*tps
        bps_back=t['backing_bytes_per_token']*batch*tps
        rows.append(dict(**t,per_sequence_tps=tps,aggregate_tps=batch*tps,
            fast_useful_GBps=bps_fast/1e9,fast_peak_if_eff80_GBps=bps_fast/.8/1e9,
            backing_useful_GBps=bps_back/1e9,backing_peak_if_eff80_GBps=bps_back/.8/1e9,
            fast_capacity_if_util80_bytes=math.ceil(t['fast_data_bytes']/.8),
            backing_capacity_if_util80_bytes=math.ceil(t['backing_data_bytes']/.8),
            schedule_and_hit_verified=False,model_performance_verified=False))
    return rows


def cost_index(tier,fast_to_backing_price_ratio,utilization=.8):
    if fast_to_backing_price_ratio<=0 or not 0<utilization<=1:raise ValueError('cost axis')
    # Dimensionless capacity-only price index. No market prices/currency asserted.
    return (tier['fast_data_bytes']*fast_to_backing_price_ratio+tier['backing_data_bytes'])/(utilization*GIB)


def generate(source,out):
    out.mkdir(parents=True,exist_ok=True)
    names=('inventory','lookup_io','lookup_latency','targets','cost_index','milestones')
    for name in names:(out/(name+'.csv')).unlink(missing_ok=True)
    (out/'summary.json').unlink(missing_ok=True)
    audited=audit(source,load_manifest())
    lookups=[lookup_io(g,l) for g in (256,4096,65536) for l in ('source_split','packed_row')]
    delays=[lookup_delay(lat,con,g,l) for lat in (.2,2,20,200) for con in (1,8,32) for g in (4096,) for l in ('source_split','packed_row')]
    targets=[]
    for t in CONTEXTS:
        for b in (1,4,16):
            for rate in (1,10,30):
                for cap in (16,32,64,128):
                    rows=target_rows(t,rate,b,cap)
                    targets.extend(rows if cap==16 else rows[2:])
    costs=[]
    for t in CONTEXTS:
        for tier in tiers(t,1,16):
            for ratio in (1,4,16,64):
                costs.append(dict(context=t,tier=tier['tier'],fast_to_backing_unit_price_ratio=ratio,
                    capacity_only_index=cost_index(tier,ratio),actual_quote=False,
                    bandwidth_controller_power_cost_included=False))
    milestones=[]
    for label,ctx,rate in [('P0_method_check',4096,1),('P1_capacity_index',32768,1),('P2_rate_stress',32768,10),('P3_long_context',1048576,10)]:
        d=demand(ctx,'g8_external',1,rate,'none');req=dma_need(d['useful_link_bytes_per_s'],200)
        f1=target_rows(ctx,rate,1,16)[1]
        milestones.append(dict(priority=label,context=ctx,batch=1,per_sequence_tps_assumption=rate,
            logical_GMACps=d['logical_mac_per_s']/1e9,combined_link_peak_eff80_GBps=d['useful_link_bytes_per_s']/.8/1e9,
            full_burst_requests_200ns_256B=req['bandwidth_delay_credits'],
            F1_fast_peak_eff80_GBps=f1['fast_peak_if_eff80_GBps'],F1_backing_peak_eff80_GBps=f1['backing_peak_if_eff80_GBps'],
            owner_approved_workload=False,rtl_authorized=False))
    datasets=([inventory()],lookups,delays,targets,costs,milestones)
    for name,rows in zip(names,datasets):
        with (out/(name+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    report=dict(experiment='E45',selected_accelerator='A',tier_recommendation='F1_matrix_resident',
        suggested_first_analysis_workload='4K/batch1/1tps; proposed validation milestone, not product target',
        source_revision=audited['revision'],source_hashes={r['path']:r['sha256'] for r in audited['files']},
        counts={n:len(r) for n,r in zip(names,datasets)},formulas_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        assumptions=['distinct parameter enumeration/packed KV/complex64 rope tables; not verified residency minimum',
          'batch capacity scales; batch execution schedule not established',
          'F1 lookup source-split 4KiB granule worst-case fetching, base aligned, zero block-cache hits',
          'F2 static dense-pinned cache, uniform independent expert selection, direct backing-to-engine bypass; no refill write counted',
          'physical granule/latency/concurrency/80pct capacity utilization are illustrative',
          'price ratios dimensionless; no quotes, currency, products or cost commitment'],
        exclusions=['source runtime/aliases/checkpoint size','cache lookup/address/hash traces','backing fabric/burst arbitration and compute overlap','cost of bandwidth/controllers/packaging/host/energy/software','full allocator/system slack/sampling and output temporary capacity','prefill, TP and batch design'],
        no_product_recommendation=True,no_market_price_claim=True,upstream_executed=False,new_rtl=False,physical_feasibility_verified=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    print(json.dumps(generate(a.source_dir,a.out),indent=2))

if __name__=='__main__':main()
