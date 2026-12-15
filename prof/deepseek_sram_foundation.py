#!/usr/bin/env python3
"""Selected SRAM role review, NOT a full-chip capacity/throughput proof."""
import csv
import json
from decimal import Decimal, ROUND_CEILING
from pathlib import Path
import deepseek_buffer_map as legacy

ROOT=Path(__file__).resolve().parents[1]
OLD_ATTENTION={'kv_expanded_fp32','kv_ingress','attention_scores_fp32','attention_sum',
               'attention_continuation','engine_query','engine_av'}

def build():
    _,old,phases=legacy.plan('qo_logits_external',8,16,1,1,True)
    # E43 is a lifetime proposal. Remove its hypothetical two-pass engine and
    # phase-aliased weight storage before reserving current standalone roles.
    retained=[dict(s) for s in old if s['name'] not in OLD_ATTENTION and
              not s['name'].startswith('weight_') and s['name']!='matrix_partial_fp32']
    all_events=(1<<len(phases))-1
    def add(name,size,pool,role):
        retained.append(dict(name=name,bytes=size,pool=pool,role=role,mask=all_events))
    add('native_weight_banks',4*8192,'weight','four native weight banks; includes compact expansion capacity')
    add('native_scale_bank',256,'weight','FP4 row/K32 or FP8 shared32x32 scale, distinct format contract')
    for name,size in [('kv_cache',64*512*2),('query',512*2),('output',512*2),
                      ('indices',640*4),('av',512*4),('score',64*4),('probability',64*2)]:
        add('online64_'+name,size,'attention','E80 named persistent RTL array, no inter-engine alias')
    add('dense_named_snapshot',2048+16+16+64+64+64+32,'matrix',
        'E79 x/sa/sw/seed/result/checkpoint/BF16 snapshots; control registers excluded')
    add('matrix_math_raw_total',2*(16*4+16*4),'matrix',
        'E78 and E79 separate math raw/total arrays; no unification assumed')
    add('code_reservation',65536,'code','step1 code address reservation, not implemented ROM or measured FW size')
    add('command_completion_reservation',32*(192+64),'control',
        'proposal: 32 command and CQ slots; not an implemented CPU queue')
    add('tp_payload_reservation',2*5120*4,'tp',
        'proposal: two FP32 payloads at P=20480B; no h-dependent full TP workspace proof')
    allocated=legacy.allocate(retained)
    pools={p:max(s['offset']+s['bytes'] for s in allocated if s['pool']==p)
           for p in sorted({s['pool'] for s in allocated})}
    selected=sum(pools.values())
    rows=[]
    for cap in (16,32,64,128):
        for unit,factor in (('MB',1000000),('MiB',1048576)):
            raw=cap*factor
            rows.append(dict(capacity=cap,unit=unit,capacity_bytes=raw,selected_bytes=selected,
                             remaining_unassigned_bytes=raw-selected,
                             fits_selected_only=selected<=raw,full_chip_verified=False,
                             capacity_selected=False,macro_port_verified=False))
    return dict(kind='selected_role_review_not_full_chip',pools=pools,selected_bytes=selected,
                attention_named_bytes=sum(s['bytes'] for s in allocated if s['pool']=='attention'),
                removed_legacy_names=sorted(s['name'] for s in old if s['name'] in OLD_ATTENTION or
                   s['name'].startswith('weight_') or s['name']=='matrix_partial_fp32'),
                capacity_selected=False,full_chip_verified=False),allocated,rows

def validate(summary,slots,options):
    legacy.validate(slots)
    names={s['name'] for s in slots}
    if names&OLD_ATTENTION or any(n.startswith('weight_') for n in names):raise ValueError('legacy role duplicated')
    if summary['attention_named_bytes']!=72576:raise ValueError('online64 named arrays')
    if summary['pools']['weight']!=33024:raise ValueError('native weight/scale capacity')
    if sum(summary['pools'].values())!=summary['selected_bytes']:raise ValueError('pool accounting')
    if summary['capacity_selected'] or summary['full_chip_verified']:raise ValueError('unjustified qualification')
    if len(options)!=8:raise ValueError('capacity options')
    for r in options:
        factor={'MB':1000000,'MiB':1048576}.get(r['unit'])
        if factor is None or r['capacity_bytes']!=r['capacity']*factor:raise ValueError('capacity unit')
        if r['remaining_unassigned_bytes']!=r['capacity_bytes']-summary['selected_bytes']:raise ValueError('remaining bytes')
        if r['full_chip_verified'] or r['capacity_selected'] or r['macro_port_verified']:raise ValueError('unjustified fit')

def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)

def handoff_sensitivity(summary,options):
    # E75 conservative two-neighbor transport roles, replacing (not adding to)
    # the E81 two-payload proposal. This is a blackout model, not measured h.
    payload=20480
    fixed=summary['selected_bytes']-2*payload
    rate=Decimal(112000000000)*Decimal('0.8')
    rows=[]
    for option in options:
        for h_us in (0,1,10,100,1000):
            prefetch=int((rate*(2*Decimal(h_us)/1000000)+payload).to_integral_value(rounding=ROUND_CEILING))
            required=fixed+6*payload+prefetch
            rows.append(dict(capacity=option['capacity'],unit=option['unit'],capacity_bytes=option['capacity_bytes'],
                assumed_h_us=h_us,assumed_consumption_Bps=int(rate),fixed_selected_bytes=fixed,
                transport_bytes=6*payload,prefetch_bytes=prefetch,required_named_bytes=required,
                fits_named_only=required<=option['capacity_bytes'],actual_h_min_us=None,actual_h_max_us=None,
                PHY_verified=False,whole_chip_fit_verified=False))
    return rows

def generate(out):
    out.mkdir(parents=True,exist_ok=True)
    for n in ('sram_summary.json','sram_roles.csv','sram_options.csv','sram_handoff_sensitivity.csv'):(out/n).unlink(missing_ok=True)
    summary,slots,options=build();validate(summary,slots,options)
    roles=[dict(name=s['name'],pool=s['pool'],offset=s['offset'],bytes=s['bytes'],
                live_event_count=s['mask'].bit_count(),lifetime_mask_hex=hex(s['mask']),role=s['role']) for s in slots]
    (out/'sram_summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    write_csv(out/'sram_roles.csv',roles);write_csv(out/'sram_options.csv',options)
    write_csv(out/'sram_handoff_sensitivity.csv',handoff_sensitivity(summary,options))
    return summary

if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True)
    print(json.dumps(generate(p.parse_args().out),indent=2))
