#!/usr/bin/env python3
"""Integrated decode accounting envelopes, not measured token latency.

Composes reviewed E29 arithmetic and E34/E36 capacity assumptions. Each byte
term is named. E36 schedule cycles are never added to aggregate MAC work.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from deepseek_budget import summary, matrix_rows, context_budget, weight_bytes
from deepseek_supply_cost import cost

CONTEXTS=(4096,32768,131072,1048576)
MODES=('bf16_full_index_g8_concat','packed_candidate_g8','packed_candidate_g16')


def inventory():
    rows=matrix_rows();s=summary()
    return dict(matrix_mac=s['matrix_mac_per_decode'],matrix_cold_bytes=s['matrix_cold_weight_bytes_per_decode'],
                **{f'weight_{f}_mac':sum(r['mac_per_decode'] for r in rows if r['reference_weight_dtype']==f)
                   for f in ('fp4','fp8','bf16','fp32')},
                matrix_enumerated_bytes=s['enumerated_matrix_resident_bytes'],
                engram_table_bytes=s['engram_table_bytes'],embedding_table_bytes=s['embedding_table_bytes'],
                enumerated_parameter_bytes=s['enumerated_matrix_resident_bytes']+s['engram_table_bytes']+s['embedding_table_bytes'],
                flat_parameter_address_bits=(s['enumerated_matrix_resident_bytes']+s['engram_table_bytes']+s['embedding_table_bytes']-1).bit_length(),
                max_matrix_inner=max(r['n'] for r in rows),max_matrix_rows=max(r['m'] for r in rows),
                logits_fp32_bytes=s['logits_fp32_bytes'])


def envelope(context,mode):
    if context not in CONTEXTS or mode not in MODES:raise ValueError('unsupported envelope')
    s=summary();c=context_budget(context);v=inventory()
    packed=mode.startswith('packed');group=16 if mode.endswith('g16') else 8
    groups=64//group
    # BF16 case is a diagnostic combination of full-index/concat costs and
    # group8 selected attention. It is not literal upstream execution traffic.
    selected=c['packed_selected_kv_read_bytes'] if packed else (18*512+20*512+40*128)*512*2
    att_bytes=2*groups*selected
    index_bytes=c['packed_candidate_index_read_bytes'] if packed else c['reference_index_read_bytes']
    concat_bytes=0 if packed else c['reference_concat_compressed_copy_bytes']
    idx_mac=c['candidate_only_index_mac'] if packed else c['reference_index_mac']
    io=s['engram_lookup_bytes_per_decode']+s['embedding_lookup_bytes_per_decode']
    accounted=v['matrix_cold_bytes']+att_bytes+index_bytes+concat_bytes+io
    # Shared-SRAM candidates from E36, not total chip memory or feasibility.
    peak=cost(group=group,buffers=2 if group==16 else 1,
              budget_kib=256 if group==16 else (128 if packed else 192),
              fmt='packed' if packed else 'bf16',broadcast=True)
    return dict(context=context,mode=mode,group=group,
        matrix_mac=v['matrix_mac'],attention_mac=c['attention_mac'],index_mac=idx_mac,
        accounted_mac=v['matrix_mac']+c['attention_mac']+idx_mac,
        **{k:v[k] for k in ('weight_fp4_mac','weight_fp8_mac','weight_bf16_mac','weight_fp32_mac')},
        matrix_cold_bytes=v['matrix_cold_bytes'],attention_kv_read_bytes=att_bytes,
        index_read_bytes=index_bytes,concat_read_write_bytes=concat_bytes,
        lookup_read_bytes=io,accounted_useful_bytes=accounted,
        global_kv_capacity_bytes=c['packed_global_kv_bytes'] if packed else c['reference_global_kv_bytes'],
        swa_capacity_bytes=c['packed_window_capacity_bytes'] if packed else c['reference_window_capacity_bytes'],
        enumerated_parameter_bytes=v['enumerated_parameter_bytes'],
        reference_index_score_tensor_bytes=c['reference_largest_index_score_tensor_bytes'],
        topk_score_id_list_logical_bytes=512*(4+4),
        attention_shared_reservation_bytes=peak['shared_bytes'],
        attention_shared_budget_kib=peak['budget_kib'],attention_engine_private_bytes=peak['engine_private_bytes'],
        analytical_only=True)


def target(e,tps,efficiency):
    if tps<=0 or not math.isfinite(tps) or not 0<efficiency<=1:raise ValueError('invalid target')
    # MAC/s are logical work-equivalent quantities; dtype engines differ.
    return dict(context=e['context'],mode=e['mode'],assumed_tps=tps,
        link_efficiency=efficiency,required_work_mac_per_s=e['accounted_mac']*tps,
        **{k+'_per_s':e[k]*tps for k in ('weight_fp4_mac','weight_fp8_mac','weight_bf16_mac','weight_fp32_mac')},
        attention_index_mac_per_s=(e['attention_mac']+e['index_mac'])*tps,
        accounted_useful_bytes_per_s=e['accounted_useful_bytes']*tps,
        required_peak_link_bytes_per_s=math.ceil(e['accounted_useful_bytes']*tps/efficiency),
        goal_is_assumption=True,omitted_costs=True)


def tile_storage():
    return [dict(rows=m,inner=n,format=f,raw_weight_bytes=weight_bytes(m,n,f),
                 expanded_fp32_bytes=m*n*4,query_fp32_bytes=n*4,partial_sum_fp32_bytes=m*4)
            for m,n in ((16,512),(64,512)) for f in ('fp4','fp8','bf16','fp32')]


def requirement_rows():
    items=[
      ('R01','P0','공식 source/revision·shape·dtype 고정','config/model/kernel/Engram hash와 실행 shape 대조','E39 source7 hash/config31/AST','runtime shape/graph 교차 미검증'),
      ('R02','P0','혼합 정밀도 decode·반올림 기준','FP4/FP8/BF16/FP32 및 scale layout별 C oracle와 HW bit-exact','E39 FP8 activation·FP4 weight·E8M0 scale 정적확인','dtype별 실제 oracle/모델 품질 미검증'),
      ('R03','P0','M/N 타일과 dtype별 scale/partial-sum 계약','N최대20480/M최대129280 및 source block32 scale 순서 oracle 대조','E39 FP4 block32·E35는FP32 실험 계약','projection/FFN N축 HW 미검증'),
      ('R04','P0','주소 폭·window/descriptor 체계','4 GiB 경계 넘는 주소·bounds·stride·overflow 변이 검출','현행GEMV32bit·distinct 열거39bit 가정','64bit descriptor/분산 address 설계 미정'),
      ('R05','P0','메모리 계층·cold/cache 전송 계약','context/tps별 BW 조건과 expert hit/miss/traffic 실측','E29 cold bytes·E37 envelope','cache/trace/전체시스템 성능 미검증'),
      ('R06','P0','attention online/BF16/sink·mask 수치 계약','원본64행 online/BF16 probability/sink oracle 및640행64head 검증','E39 원본 AST·E35 FP32 OptionA 별도계약','원본 runtime/RTL oracle·모델 정확도 미검증'),
      ('R07','P1','shared SRAM·ingress·engine bank 장부','각 operator liveness·port·fanout·면적·timing·guard 검증','E34/E36 shared128/256 후보','전체chip peak/면적/주파수 미검증'),
      ('R08','P1','coarse command·전송/연산 의존성','nested tile descriptor·발행 횟수·read-after-write/fence 검증','E33 관측·E36 launch 가정','새interface/overlap 미검증'),
      ('R09','P1','index scan/candidate·streaming TopK','4K~1M에서 full/candidate MAC/traffic/TopK 결과 대조','E29 index 식·E37 context 곡선','mask시점·TopK liveness/원본trace 미검증'),
      ('R10','P1','Engram·embedding lookup 계층','48개264 B row·hash/locality/충돌/scale 주소 추적','E29 열거·lookup 소계','실제hash 분포·cache·layout 미검증'),
      ('R11','P1','LM output·logits 저장/후처리','129280 FP32 logits 보존 또는 명시된 sampling/argmax 계약 검증','E29 logits517120 B','전체모델 출력 경로 미검증·P5 착수 아님'),
      ('R12','P0','시스템 성능·수치·회귀 인수 기준','소유자 context/tps/batch 지정 후 trace replay·SW/HW·mutation·quick 검증','E29~E37·기존120MHz/DM 유지 규칙','목표미정·prefill/통신/전력/비용 미검증')]
    return [dict(id=i,priority=p,requirement=r,acceptance=a,evidence=e,open_gap=g,
                 status='draft',rtl_authorized=False) for i,p,r,a,e,g in items]


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    for n in ('envelopes.csv','targets.csv','tiles.csv','requirements.csv','summary.json'):(a.out/n).unlink(missing_ok=True)
    env=[envelope(t,m) for t in CONTEXTS for m in MODES]
    targets=[target(e,tps,eff) for e in env for tps in (1,10,30) for eff in (0.5,0.8)]
    for n,rows in [('envelopes',env),('targets',targets),('tiles',tile_storage()),('requirements',requirement_rows())]:
        with (a.out/(n+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    s=dict(analytical_only=True,revision=summary()['revision'],inventory=inventory(),
        envelopes=len(env),targets=len(targets),tiles=8,requirements=12,
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        precision='work MAC counts by weight dtype; no assumption of equal hardware throughput',
        capacity='enumeration sum assumes disjoint listed tables; not checkpoint size or verified resident minimum',
        scenarios='cold matrix, two attention KV passes/group; full-index+concat diagnostic or packed candidate proposal',
        omitted=['activation/score/KV write traffic','weight quantization/activation conversion latency',
                 'nonlinear/router/TopK/norm/sink costs','TP/interconnect/host/storage transfers',
                 'SRAM/indexer liveness, cache/miss behavior, prefill','area/power/timing/model accuracy'],
        no_double_count='E36 cycles are not added to aggregate MAC; stage timing integration remains open')
    (a.out/'summary.json').write_text(json.dumps(s,indent=2)+'\n')
    print(f'CALCULATED envelopes={len(env)} target assumptions={len(targets)} tiles=8; no token/s measurement')
    print(json.dumps(s['inventory'],indent=2))
    for e in env:
        print(e['context'],e['mode'],'GMAC',round(e['accounted_mac']/1e9,6),
              'accountedGB',round(e['accounted_useful_bytes']/1e9,6))


if __name__=='__main__':main()
