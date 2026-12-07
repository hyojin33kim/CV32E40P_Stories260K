#!/usr/bin/env python3
"""Hypothetical tile supply schedule. No accelerator timing/model measurement.

Separate ingress banks, one operand SRAM port, serialized group phases, and
state-preserving AV continuation are requirements, not implemented hardware.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
from deepseek_attention_sizing import capacity, row_bytes, HEADS, DIM, TILE


def pipeline(fetch, supply, body, buffers):
    """Ordered blocking operand port; ingress fetch may prefetch into another slot."""
    if buffers not in (1,2) or not (len(fetch)==len(supply)==len(body)):
        raise ValueError('pipeline geometry')
    if any(not math.isfinite(x) or x<0 for seq in (fetch,supply,body) for x in seq):raise ValueError('invalid cycles')
    slot=[0]*buffers;link=port=0;events=[]
    for i,(f,s,c) in enumerate(zip(fetch,supply,body)):
        b=i%buffers
        start=max(link,slot[b]);end=start+f;link=end
        supply_start=max(end,port);compute_start=supply_start+s
        finish=compute_start+c;port=finish;slot[b]=finish
        events.append(dict(tile=i,slot=b,fetch_start=start,fetch_end=end,
                           supply_start=supply_start,compute_start=compute_start,finish=finish))
    return port,events


def phases(c, mac_rate, mem_rate, efficiency, decode_rate, sram_rate, broadcast,
           launch=64, row_latency=40, outstanding=8):
    rates=(mac_rate,mem_rate,decode_rate,sram_rate,outstanding)
    if any(x<=0 or not math.isfinite(x) for x in rates) or not 0<efficiency<=1 or any(not math.isfinite(x) or x<0 for x in (launch,row_latency)):
        raise ValueError('invalid rates')
    g=c['group'];result={};totals=dict(kv_bytes=0,decode_values=0,stage_write_bytes=0,
                                     operand_bytes=0,av_checkpoint_bytes=0)
    for phase in ('qk','av'):
        fetch=[];supply=[];body=[];operands=checkpoints=0
        for start in range(0,c['positions'],TILE):
            n=min(TILE,c['positions']-start)
            # Global rows precede window rows. Each row is a separate sparse request.
            glob=max(0,min(n,c['global_rows']-start));win=n-glob
            raw=glob*row_bytes(c['format'])+win*row_bytes(c['format'],True)
            f=max(math.ceil(raw/(mem_rate*efficiency)),math.ceil(n/outstanding)*row_latency,math.ceil(raw/sram_rate))
            values=n*DIM
            dec=0 if c['format']=='fp32' else math.ceil(values/decode_rate)
            supply.append(max(dec,math.ceil(values*4/sram_rate),math.ceil(raw/sram_rate)))
            kv_ops=values*4*(1 if broadcast else g)
            aux=g*DIM*4+g*n*4 if phase=='qk' else g*n*4
            cp=(g*DIM*4 if start else 0)+(g*DIM*4 if start+n<c['positions'] else 0) if phase=='av' else 0
            op=kv_ops+aux
            body.append(max(math.ceil(g*values/mac_rate),math.ceil(op/sram_rate))+
                        math.ceil(cp/sram_rate)+g*launch)
            fetch.append(f);operands+=op;checkpoints+=cp
            totals['kv_bytes']+=raw;totals['decode_values']+=values if c['format']!='fp32' else 0
            totals['stage_write_bytes']+=values*4
        cycles,events=pipeline(fetch,supply,body,c['buffers'])
        result[phase]=dict(cycles=cycles,events=events,operand_bytes=operands,checkpoint_bytes=checkpoints,
                           fetch_service=sum(fetch),supply_service=sum(supply),body_service=sum(body))
        totals['operand_bytes']+=operands;totals['av_checkpoint_bytes']+=checkpoints
    return result,totals


def cost(group=8,buffers=1,budget_kib=128,fmt='packed',mac_rate=256,mem_rate=16,
         efficiency=0.5,decode_rate=64,sram_rate=64,broadcast=False,
         exp_rate=4,div_rate=4,launch=64):
    if exp_rate<=0 or div_rate<=0 or not math.isfinite(exp_rate+div_rate) or budget_kib<=0 or not math.isfinite(budget_kib):raise ValueError('invalid nonlinear rate')
    c=capacity(640,fmt,group,buffers=buffers)
    phase,one=phases(c,mac_rate,mem_rate,efficiency,decode_rate,sram_rate,broadcast,launch)
    groups=HEADS//group
    # Full-tile ingress banks explicitly added to E34's expanded staging reservation.
    raw_tile=TILE*max(row_bytes(fmt),row_bytes(fmt,True))
    ingress=buffers*raw_tile
    shared=c['sram_bytes']+ingress
    # Hypothetical local query/AV buffers, separately accounted from shared SRAM.
    engine_private=2*(group if broadcast else 1)*DIM*4
    score_state=2*(math.ceil(640/512)-1)*group*28*2  # max + SUM passes; state read/write
    soft_sram=3*group*640*4+score_state
    soft_arith=math.ceil(group*639/exp_rate)+2*math.ceil(group*640/exp_rate)+math.ceil(3*group/exp_rate)
    soft=soft_arith+math.ceil(soft_sram/sram_rate)+4*group*launch
    normalize=math.ceil(group*DIM/div_rate)+math.ceil((2*group*DIM*4+group*4)/sram_rate)+group*launch
    # Contiguous query/output transfers at the same useful-byte efficiency.
    io_bytes=group*(DIM+DIM+1)*4
    io=math.ceil(io_bytes/(mem_rate*efficiency))+math.ceil(group*DIM*4/sram_rate)
    total=groups*(phase['qk']['cycles']+soft+phase['av']['cycles']+normalize+io)
    return dict(group=group,buffers=buffers,budget_kib=budget_kib,format=fmt,
        mac_rate=mac_rate,mem_rate=mem_rate,efficiency=efficiency,decode_rate=decode_rate,
        row_latency=40,outstanding=8,tile_rows=TILE,
        sram_rate=sram_rate,head_broadcast=broadcast,exp_rate=exp_rate,div_rate=div_rate,launch=launch,
        e34_shared_bytes=c['sram_bytes'],ingress_bytes=ingress,shared_bytes=shared,
        fits_shared_budget=shared<=budget_kib*1024,engine_private_bytes=engine_private,
        shared_plus_engine_bytes=shared+engine_private,
        kv_external_bytes=groups*one['kv_bytes'],ingress_read_bytes=groups*one['kv_bytes'],
        ingress_write_bytes=groups*one['kv_bytes'],decode_values=groups*one['decode_values'],
        stage_write_bytes=groups*one['stage_write_bytes'],operand_bytes=groups*one['operand_bytes'],
        av_checkpoint_bytes=groups*one['av_checkpoint_bytes'],soft_sram_bytes=groups*soft_sram,
        io_external_bytes=groups*io_bytes,qk_cycles=groups*phase['qk']['cycles'],
        softmax_cycles=groups*soft,av_cycles=groups*phase['av']['cycles'],
        normalize_cycles=groups*normalize,io_cycles=groups*io,
        scenario_cycles=total,analytical_only=True)


def sweep():
    candidates=((8,1,128),(16,2,256))
    rows=[dict(study='sram_decode_mac',**cost(g,b,budget,f,mac_rate=mac,decode_rate=dec,sram_rate=sr,broadcast=bc))
          for g,b,budget in candidates for f in ('fp32','bf16','packed')
          for mac in (4,256) for dec in (16,64) for sr in (16,64,256) for bc in (False,True)]
    rows += [dict(study='memory_sensitivity',**cost(g,b,budget,mem_rate=mr,efficiency=eff,broadcast=True))
             for g,b,budget in candidates for mr in (4,16,64) for eff in (0.25,0.5,1.0)]
    rows += [dict(study='launch_sensitivity',**cost(g,b,budget,launch=launch,broadcast=True))
             for g,b,budget in candidates for launch in (0,64,256)]
    rows += [dict(study='nonlinear_sensitivity',**cost(g,b,budget,exp_rate=er,div_rate=dr,broadcast=True))
             for g,b,budget in candidates for er in (0.25,4) for dr in (0.125,4)]
    return rows


def observations():
    root=Path(__file__).resolve().parents[1];rows=[]
    for file,kind in [('prof/deepseek_heads_results.csv','CPU_to_SRAM'),
                      ('prof/deepseek_heads_avhw_results.csv','CPU_to_DDR')]:
        with (root/file).open() as f:
            for r in csv.DictReader(f):
                if r['packed']!='True':continue
                values=int(r['kv_cpu_useful_bytes'])//4
                rows.append(dict(source=file,case=r['name'],kind=kind,
                    selected_rows=int(r['rows']),heads=int(r['heads']),
                    copied_values=values,measured_pack_cycles=int(r['pack_cycles']),
                    cycles_per_copied_value=int(r['pack_cycles'])/values,
                    measured_softmax_cycles_per_value=int(r['softmax_cycles'])/(int(r['heads'])*int(r['rows'])),
                    measured_normalize_cycles_per_value=int(r['normalize_cycles'])/(int(r['heads'])*DIM)))
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--out',required=True,type=Path)
    a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
    for name in ('scenarios.csv','observations.csv','summary.json'):(a.out/name).unlink(missing_ok=True)
    scenarios=sweep();obs=observations()
    for name,rows in [('scenarios',scenarios),('observations',obs)]:
        with (a.out/(name+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    summary=dict(analytical_only=True,scenarios=len(scenarios),observations=len(obs),
        source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        hypothetical='separate ingress banks and one blocking operand port; global group barriers; ordered AV carry',
        numeric_contract='E35 FP32 state order required; no arithmetic reordering modeled',
        missing=['real decoder implementation/precision','SRAM banking timing/area','actual sparse trace',
                 'engine bank/control feasibility','whole-model costs and token/s'],
        measurements='E33 existing CSV only; no new RTL or model execution; observed CPU rates not DMA rates',
        example=[cost(),cost(16,2,256),cost(broadcast=True),cost(16,2,256,broadcast=True)])
    (a.out/'summary.json').write_text(json.dumps(summary,indent=2)+'\n')
    print(f'CALCULATED {len(scenarios)} scenarios; E33 observations {len(obs)}; no new RTL execution')
    for r in summary['example']:
        print(f'g{r["group"]} B{r["buffers"]} bcast={r["head_broadcast"]} shared={r["shared_bytes"]} '
              f'private={r["engine_private_bytes"]} operand={r["operand_bytes"]} carry={r["av_checkpoint_bytes"]} '
              f'cycles={r["scenario_cycles"]}')


if __name__=='__main__':main()
