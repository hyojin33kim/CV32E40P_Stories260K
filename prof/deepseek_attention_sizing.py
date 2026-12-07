#!/usr/bin/env python3
"""Analytical attention resource/roofline scenarios, never measured kernel timing.

External packed KV is a proposed FP4+scale global / FP8+scale window layout.
FP32 scores and accumulators remain FP32. No upstream code/model is executed.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

HEADS, DIM, TILE = 64, 512, 16
CONTROL = 26*1024  # E33: 24 KiB control/stack + 2 KiB alignment/guards
FORMATS = ('fp32', 'bf16', 'packed')


def row_bytes(fmt, window=False):
    if fmt == 'packed':
        return 512+512//32 if window else 512//2+512//16
    return DIM*{'fp32': 4, 'bf16': 2}[fmt]


def capacity(positions, fmt, group, query_bytes=4, buffers=1, spill=False):
    if (positions not in (128,512,640) or fmt not in FORMATS or group not in (1,4,8,16,32,64)
            or query_bytes not in (2,4) or buffers not in (1,2)):
        raise ValueError('unsupported sizing scenario')
    window = 128 if positions in (128,640) else 0
    global_rows = positions-window
    groups = HEADS//group
    selected_bytes = global_rows*row_bytes(fmt)+window*row_bytes(fmt,True)
    # Dequantized FP32 staging, not a packed SRAM compute engine.
    staging = buffers*TILE*DIM*4
    queries = group*DIM*query_bytes
    accumulators = group*DIM*4
    scores = (min(positions,512) if spill else positions)*group*4
    sums = group*4
    softmax_state = group*5*4  # max + four lane sums for global continuation
    indices = positions*4
    sram = CONTROL+staging+queries+accumulators+scores+sums+softmax_state+indices
    # Two phases, each group gathers the shared selection once for QK and AV.
    kv_reads = 2*groups*selected_bytes
    score_writes = HEADS*positions*4 if spill else 0
    score_reads = 2*score_writes  # global max, then exp/sum/AV; one SRAM chunk
    query_reads = HEADS*DIM*query_bytes
    output_writes = HEADS*(DIM+1)*4
    tiles = math.ceil(positions/TILE)
    return dict(positions=positions,global_rows=global_rows,window_rows=window,format=fmt,
        group=group,groups=groups,query_storage_bytes=query_bytes,buffers=buffers,score_spill=spill,
        control_bytes=CONTROL,staging_bytes=staging,query_bytes=queries,
        accumulator_bytes=accumulators,score_bytes=scores,sum_bytes=sums,softmax_state_bytes=softmax_state,index_bytes=indices,
        sram_bytes=sram,fits_128k=sram<=128*1024,
        selected_kv_bytes=selected_bytes,kv_external_read_bytes=kv_reads,
        score_external_write_bytes=score_writes,score_external_read_bytes=score_reads,
        query_external_read_bytes=query_reads,output_external_write_bytes=output_writes,
        external_useful_bytes=kv_reads+score_writes+score_reads+query_reads+output_writes,
        # Alternative conservative reservation: add full packed/stored KV cache.
        with_resident_stored_kv_sram_bytes=sram+selected_bytes,
        with_resident_fp32_kv_sram_bytes=sram+positions*DIM*4,
        mac=2*HEADS*positions*DIM,exp_count=HEADS*positions,
        global_max_comparisons=HEADS*(positions-1),final_divisions=HEADS*DIM,
        qk_tile_calls=HEADS*tiles,av_tile_calls=HEADS*tiles,
        av_carry_checkpoint_sram_bytes=2*(tiles-1)*HEADS*DIM*4,
        contiguous_512_chunks=math.ceil(positions/512),
        kv_decode_values=2*groups*positions*DIM,
        existing_whole_vector_buffers_fit=positions<=512,
        requires_av_carry=True,requires_global_softmax_state=positions>512 or spill,
        requires_kv_decode=fmt!='fp32',requires_native_bf16_query=query_bytes==2,
        analytical_only=True)


def latency(c, mac_per_cycle, bytes_per_cycle, burst_efficiency=1.0):
    if mac_per_cycle<=0 or bytes_per_cycle<=0 or not 0<burst_efficiency<=1:
        raise ValueError('invalid rate or efficiency')
    comp=math.ceil(c['mac']/mac_per_cycle)
    transfer=math.ceil(c['external_useful_bytes']/(bytes_per_cycle*burst_efficiency))
    return dict(positions=c['positions'],format=c['format'],group=c['group'],
        fits_128k=c['fits_128k'],mac_per_cycle=mac_per_cycle,
        bytes_per_cycle=bytes_per_cycle,burst_efficiency=burst_efficiency,
        mac_cycles_floor=comp,transfer_cycles_floor=transfer,
        perfect_overlap_floor=max(comp,transfer),no_overlap_base=comp+transfer,
        # Neither figure includes softmax, decode, SRAM/carry, launch, or dependencies.
        double_buffer_sram_bytes=c['sram_bytes']+(2-c['buffers'])*TILE*DIM*4,
        double_buffer_fits_128k=c['sram_bytes']+(2-c['buffers'])*TILE*DIM*4<=128*1024,
        unknown_costs_excluded=True)


def capacity_rows():
    return [capacity(s,f,g,q,b,spill) for s in (512,640) for f in FORMATS
            for g in (1,4,8,16,32,64) for q in (4,2) for b in (1,2) for spill in (False,True)]


def latency_rows():
    return [latency(capacity(s,f,g),m,b,e) for s in (512,640) for f in FORMATS
            for g in (4,8,16) for m in (4,64,256) for b in (4,16,64) for e in (1.0,0.5,0.25)]


def token_attention(fmt, group):
    # E29: 38 global+swa consumers, 2 swa-only layers; not 40*640.
    a=capacity(640,fmt,group);w=capacity(128,fmt,group)
    return dict(format=fmt,group=group,mac=38*a['mac']+2*w['mac'],
                ideal_shared_kv_read_bytes=38*a['selected_kv_bytes']+2*w['selected_kv_bytes'],
                tile_replay_kv_read_bytes=38*a['kv_external_read_bytes']+2*w['kv_external_read_bytes'])


def write_csv(path,rows):
    with Path(path).open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    # Remove stale published artifacts before calculating the new set.
    for name in ('capacity.csv','latency.csv','summary.json'):(a.out/name).unlink(missing_ok=True)
    caps=capacity_rows();times=latency_rows()
    write_csv(a.out/'capacity.csv',caps);write_csv(a.out/'latency.csv',times)
    result=dict(analytical_only=True,capacity_cases=len(caps),latency_cases=len(times),
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        base_model_revision='314113f8a7dadb388215396ba5fbee2c610a04d6',
        token_attention=[token_attention(f,g) for f in FORMATS for g in (4,8,16)],
        exclusions=['quantization/decode latency','softmax/reduction/divide latency',
                    'SRAM ports/carry traffic latency','launch/dependency cost',
                    'actual trace/burst efficiency','whole-model liveness and token/s'],
        schedules='group-major, two KV passes; no overlap counted in capacity; double buffer allocation only',
        spill_schedule='write all QK scores; read max pass; read exp/sum/AV pass; FP32 global sum retained',
        precision='FP32 staging/scores/accumulators; query BF16 requires native consumer or additional conversion scratch',
        numerical_contract='global max and continuous original-order accumulation required; independent chunk sums not bit-exact')
    (a.out/'summary.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'CALCULATED capacity={len(caps)} latency={len(times)}; no RTL/model execution')
    for f in FORMATS:
        c=capacity(640,f,8)
        print(f'{f} g8 S640 SRAM={c["sram_bytes"]} selected={c["selected_kv_bytes"]} KVread={c["kv_external_read_bytes"]} MAC={c["mac"]}')
    print(json.dumps(result['token_attention'],indent=2))


if __name__=='__main__':main()
