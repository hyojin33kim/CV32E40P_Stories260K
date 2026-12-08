#!/usr/bin/env python3
"""Lifetime/placement proposals for selected decode buffers, not verified chip SRAM."""
import argparse
import csv
import hashlib
import json
from pathlib import Path

from deepseek_budget import D,F,H,HD,HC,Q,L,weight_bytes,context_budget
from deepseek_attention_sizing import capacity,CONTROL,TILE
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]
PHASES=('engram_lookup','engram_project','engram_gate','hidden_export','hc_attn_mix',
 'attn_norm','q_a','q_b','kv_compress','index','kv_publish','attention','o_a','o_b',
 'hc_attn_post','hc_ffn_mix','ffn_norm_router','expert_gate','expert_up',
 'expert_activate','expert_down','moe_reduce','hc_ffn_post')
POLICIES=('vectors_resident','qo_external','qo_logits_external')
WEIGHT_CHOICES=((16,1),(64,2))
END=L*len(PHASES)


def bit_range(start,end):return ((1<<(end-start+1))-1)<<start

def plan(policy,group,weight_rows,weight_buffers,copies,aux):
    if policy not in POLICIES or group not in (8,16) or (weight_rows,weight_buffers) not in WEIGHT_CHOICES or copies not in (1,2) or type(aux)!=bool:raise ValueError('unsupported plan')
    cfg=dict(policy=policy,group=group,weight_rows=weight_rows,weight_buffers=weight_buffers,query_av_copies=copies,retain_main_hidden=aux)
    cfg['id']=f'{policy}_g{group}_w{weight_rows}b{weight_buffers}_copy{copies}_aux{int(aux)}'
    slots={};events=[];hc=0
    def add(name,size,phases,role,pool='shared'):
        mask=sum(1<<i for i in set(phases))
        if not mask:return
        if name in slots:
            s=slots[name];assert (s['bytes'],s['pool'],s['role'])==(size,pool,role)
            s['mask']|=mask
        else:slots[name]=dict(name=name,bytes=size,pool=pool,role=role,mask=mask)
    def at(layer,*indices):return [layer*len(PHASES)+i for i in indices]
    def lease(name,size,layer,first,last,role,pool='shared'):add(name,size,range(layer*len(PHASES)+first,layer*len(PHASES)+last+1),role,pool)
    for layer in range(L):
        base=layer*len(PHASES)
        events.extend(dict(event=base+i,layer=layer,phase=p) for i,p in enumerate(PHASES))
        # HC bank changes only after the entire old residual has been consumed.
        if layer in (1,14):
            lease('hc'+str(hc),HC*D*2,layer,0,2,'HC residual BF16 ping-pong')
            lease('hc'+str(1-hc),HC*D*2,layer,2,14,'HC residual BF16 ping-pong');hc=1-hc
            lease('engram_lookup_bf16',6144*2,layer,0,1,'lookup dequantized input')
            lease('engram_projection_bf16',5*D*2,layer,1,2,'key/value projection retained through gate')
            lease('engram_gate_fp32_tiles',3*HC*512*4,layer,2,2,'three FP32 HC channel tiles; fused/two-pass proposal')
        else:lease('hc'+str(hc),HC*D*2,layer,0,14,'HC residual BF16 ping-pong')
        lease('hc'+str(1-hc),HC*D*2,layer,14,22,'HC residual BF16 ping-pong');hc=1-hc
        add('hc'+str(1-hc),HC*D*2,at(layer,22),'HC residual BF16 ping-pong');hc=1-hc
        lease('attn_coefficients',96,layer,4,16,'conservative pre/post/comb FP32 coefficients')
        end=min(END,base+len(PHASES)+5)
        add('ffn_coefficients',96,range(base+15,end+1),'conservative pre/post/comb FP32 coefficients')
        lease('attn_input_bf16',D*2,layer,5,9,'normed attention input')
        lease('q_rank_bf16',Q*2,layer,6,9,'q_a output retained for indexer')
        if policy=='vectors_resident':
            lease('full_q_bf16',H*HD*2,layer,7,11,'full Q retained')
            lease('full_o_bf16',H*HD*2,layer,11,12,'full attention output retained')
        else:
            add('qo_io_bf16',group*HD*2,at(layer,7,11,12),'serialized Q-load/O-store/grouped output input staging')
        lease('o_lowrank_bf16',8192*2,layer,12,13,'group output projection')
        lease('attention_result_bf16',D*2,layer,13,14,'attention sublayer result')
        lease('window_row_bf16',HD*2,layer,8,8,'window projection normalized row')
        lease('packed_window_row',528,layer,8,8,'packed window cache write')
        if layer in (2,8,14,20):
            lease('compress_latent_bf16',HD*2,layer,8,10,'latent before index key/RoPE/cache publish')
            lease('packed_main_row',288,layer,10,10,'packed compressed KV write')
            lease('index_key_bf16',128*2,layer,9,9,'new normalized index key')
            lease('packed_index_key',68,layer,9,9,'packed index K write')
            if layer!=20:lease('compress_kv_gate_fp32',2*HD*4,layer,8,8,'current kv/gate vector before persistent slot update')
        if layer in (2,8,14,20,24,28,32,36):
            lease('index_query_bf16',32*128*2,layer,9,9,'fused fake-quant index query proposal')
            lease('index_key_raw_tile',16*68,layer,9,9,'packed key ingress')
            lease('index_key_fp32_tile',16*128*4,layer,9,9,'key decode stage')
            lease('index_scores_fp32_tile',32*16*4,layer,9,9,'streamed score tile; full T tensor omitted')
            lease('index_fine_topk',512*8,layer,9,9,'streaming FP32 score/uint32 id records')
        # Native matrix tile banks: each bank is overwritten; inactive phases may reuse its address.
        matrix_kinds={1:'fp8',4:'fp32',6:'fp8',7:'fp8',8:'fp32',9:'bf16',12:'bf16',13:'fp8',15:'fp32',16:'bf16',17:'fp8',18:'fp8',20:'fp8'}
        for phase,fmt in matrix_kinds.items():
            if phase==1 and layer not in (1,14):continue
            if phase==9 and layer not in (2,8,14,20,24,28,32,36):continue
            if phase==8 and layer not in (2,8,14,20):fmt='fp8'
            add('weight_'+fmt,weight_buffers*weight_bytes(weight_rows,512,fmt),at(layer,phase),'native weight tiles; serial matrix/attention phases')
            add('matrix_partial_fp32',weight_rows*4,at(layer,phase),'N-tile partial sums')
        quant={1:6144,6:5120,7:1280,8:5120,9:1280,13:8192,17:5120,18:5120,20:2304}
        for phase,n in quant.items():
            if phase==1 and layer not in (1,14):continue
            if phase==9 and layer not in (2,8,14,20,24,28,32,36):continue
            # Separate slots by payload size so lifetime packing can exploit dead phases.
            add('quant_'+str(n),n+(n+31)//32,at(layer,phase),'FP8 activation+E8M0 scales; no activation sharing across calls')
        scratch=(HC*D*4 if policy=='vectors_resident' else 512*4)
        add('hc_mix_fp32',scratch,at(layer,4,15),'full HC cast or streamed FP32 tile proposal')
        add('vector_fp32_tile',512*4,at(layer,2,3,5,8,9,12,16,19),'fused norm/RoPE/conversion scratch proposal')
        lease('ffn_input_bf16',D*2,layer,16,20,'serial experts reuse same FFN input')
        lease('router_fp32_vectors',2*384*4,layer,16,16,'router score work vectors')
        lease('routing_records',6*8,layer,16,20,'six selected score/id pairs')
        lease('moe_accum_fp32',D*4,layer,17,21,'serial routed/shared expert accumulation')
        add('weight_fp4_raw',weight_buffers*weight_bytes(weight_rows,512,'fp4'),at(layer,17,18,20),'routed FP4 tile before FP8 expansion; conservative simultaneous raw/expanded')
        lease('expert_gate_fp32',F*4,layer,17,19,'SwiGLU gate')
        lease('expert_up_fp32',F*4,layer,18,19,'SwiGLU up')
        lease('expert_hidden_bf16',F*2,layer,19,20,'weighted activation for w2')
        lease('expert_output_bf16',D*2,layer,20,20,'one expert result before accumulation')
        lease('moe_result_bf16',D*2,layer,21,22,'final cast before HC post')
    events.extend(dict(event=END+i,layer=-1,phase=p) for i,p in enumerate(('head_collapse','lm_head','return_outputs')))
    add('hc'+str(hc),HC*D*2,[END],'HC residual BF16 ping-pong')
    add('head_bf16_input',D*2,[END],'collapsed/normed head input')
    add('head_fp32_input',D*4,[END,END+1],'LM input cast')
    add('weight_fp32',weight_buffers*weight_bytes(weight_rows,512,'fp32'),[END+1],'native weight tiles; serial matrix/attention phases')
    add('matrix_partial_fp32',weight_rows*4,[END+1],'N-tile partial sums')
    if policy!='qo_logits_external':add('full_logits_fp32',129280*4,[END+1,END+2],'full output preserved; sampling workspace excluded')
    if aux:
        start=37*len(PHASES)+3
        add('hidden_snapshots_bf16',3*D*2,range(start,END+3),'three late-layer snapshots retained, conservative full reservation from first')
        add('main_hidden_concat_bf16',3*D*2,[END+2],'separate concatenated main_hidden output')
    add('controller_guard',CONTROL,range(END+3),'E34/E36 26KiB control/stack/guard assumption, counted once')
    add('compressor_carry',3*2*2*HD*4,range(END+3),'persistent all-token FP32 kv/score states')
    add('selected_ids',640*4,range(2*len(PHASES)+9,39*len(PHASES)+12),'combined window/compressed ids; contiguous descriptor proposal')
    add('candidate_records',2048*8,range(20*len(PHASES)+9,36*len(PHASES)+10),'score/id candidate records from source20 until last consumer36')
    # Decompose E36 by role; global control/indices already allocated above.
    attention=[e['event'] for e in events if e['phase']=='attention']
    add('selected_ids',640*4,attention,'combined window/compressed ids; contiguous descriptor proposal')
    kv_buffers=1 if group==8 else 2;c=capacity(640,'packed',group,buffers=kv_buffers)
    for name,size in [('kv_expanded_fp32',c['staging_bytes']),('kv_ingress',kv_buffers*TILE*528),
                      ('attention_scores_fp32',c['score_bytes']),('attention_sum',c['sum_bytes']),('attention_continuation',c['softmax_state_bytes'])]:
        add(name,size,attention,'E36 hypothetical FP32 two-pass group working set')
    for name in ('query','av'):
        add('engine_'+name,group*HD*4,attention,'engine-private '+name,'private')
        if copies==2:add('shared_'+name+'_copy',group*HD*4,attention,'extra shared staging copy of '+name)
    allocated=allocate(list(slots.values()))
    phase_rows=[]
    for event in events:
        live=[s for s in allocated if (s['mask']>>event['event'])&1]
        shared=sum(s['bytes'] for s in live if s['pool']=='shared')
        private=sum(s['bytes'] for s in live if s['pool']=='private')
        phase_rows.append(dict(**event,live_shared_bytes=shared,live_private_bytes=private,live_total_bytes=shared+private))
    shared_span=max(s['offset']+s['bytes'] for s in allocated if s['pool']=='shared')
    private_span=max(s['offset']+s['bytes'] for s in allocated if s['pool']=='private')
    provision=shared_span+private_span
    summary=dict(**cfg,shared_address_span_bytes=shared_span,private_reserved_bytes=private_span,
        provisioned_combined_bytes=provision,
        dedicated_pool_capacity_floor_bytes=max(r['live_shared_bytes'] for r in phase_rows)+private_span,
        selected_live_peak_bytes=max(r['live_total_bytes'] for r in phase_rows),
        peak_phase=max(phase_rows,key=lambda r:r['live_total_bytes'])['phase'],
        fits_selected_256k=provision<=256*1024,fits_selected_384k=provision<=384*1024,
        fits_selected_512k=provision<=512*1024,fits_selected_768k=provision<=768*1024,
        q_o_spill_bytes_per_token=0 if policy=='vectors_resident' else L*4*H*HD*2,
        logits_external_write_bytes=129280*4 if policy=='qo_logits_external' else 0,
        logits_consumer_read_if_once_bytes=129280*4 if policy=='qo_logits_external' else 0,
        preserved_aux_output_bytes=3*D*2 if aux else 0,
        full_chip_verified=False)
    return summary,allocated,phase_rows


def allocate(slots):
    placed=[]
    for s in sorted(slots,key=lambda s:(s['pool'],-s['bytes'],s['name'])):
        conflicts=[p for p in placed if p['pool']==s['pool'] and p['mask']&s['mask']]
        offsets={0}|{((p['offset']+p['bytes']+63)//64)*64 for p in conflicts}
        for offset in sorted(offsets):
            if all(offset+s['bytes']<=p['offset'] or p['offset']+p['bytes']<=offset for p in conflicts):break
        else:raise AssertionError('allocator exhausted')
        placed.append(dict(s,offset=offset))
    validate(placed)
    return placed


def validate(slots):
    if len({s['name'] for s in slots})!=len(slots):raise ValueError('duplicate slot')
    for i,a in enumerate(slots):
        if type(a['bytes'])!=int or a['bytes']<=0 or a['offset']<0 or a['offset']%64 or a['mask']<=0:raise ValueError('invalid allocation')
        for b in slots[i+1:]:
            if a['pool']==b['pool'] and a['mask']&b['mask'] and a['offset']<b['offset']+b['bytes'] and b['offset']<a['offset']+a['bytes']:raise ValueError('live address overlap '+a['name']+'/'+b['name'])


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def generate(source,out):
    out.mkdir(parents=True,exist_ok=True)
    for name in ('plans.csv','slots.csv','phases.csv','summary.json'):(out/name).unlink(missing_ok=True)
    source_report=audit(source,load_manifest())
    plans=[];slot_rows=[];phase_rows=[]
    for policy in POLICIES:
        for group in (8,16):
            for wr,wb in WEIGHT_CHOICES:
                for copies in (1,2):
                    for aux in (False,True):
                        s,slots,events=plan(policy,group,wr,wb,copies,aux);plans.append(s)
                        # Detailed map for the 6 small-tile/single-copy/aux-preserving choices.
                        if (wr,wb,copies,aux)==(16,1,1,True):
                            for b in slots:
                                used=[e for e in events if (b['mask']>>e['event'])&1]
                                slot_rows.append(dict(plan=s['id'],name=b['name'],pool=b['pool'],bytes=b['bytes'],offset=b['offset'],end_exclusive=b['offset']+b['bytes'],first_event=used[0]['event'],last_event=used[-1]['event'],live_event_count=len(used),live_event_mask_hex=hex(b['mask']),role=b['role']))
                            for label in PHASES+('head_collapse','lm_head','return_outputs'):
                                worst=max((e for e in events if e['phase']==label),key=lambda e:e['live_total_bytes'])
                                phase_rows.append(dict(plan=s['id'],**worst))
    write_csv(out/'plans.csv',plans);write_csv(out/'slots.csv',slot_rows);write_csv(out/'phases.csv',phase_rows)
    report=dict(experiment='E43',source_revision=source_report['revision'],source_hashes={r['path']:r['sha256'] for r in source_report['files']},
        formulas_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),counts=dict(plans=len(plans),slots=len(slot_rows),phases=len(phase_rows)),
        schedule='40 layers; 23 phase labels/layer plus head collapse, LM head, output return; one expert at a time; no inter-phase overlap',
        assumptions=['BF16 data/selected FP32 accumulations','all weight/KV caches external, packed candidate proposal','streaming TopK; no full score/concat tensor','HC ping-pong; one engine-private query/AV pair; optional shared copies','native weight tile K512; 64-byte alignment; greedy placement, not optimal minimum','norm/RoPE/HC/Engram gate tile fusion and serialized q/o IO are unverified proposals','FP4 raw tile and FP8-capacity expansion bank reserved together; no all-FP32 weight expansion','aux late-layer snapshots optional, resident when retained; forward_spec/MTP not executed'],
        exclusions=['sampling workspace and host consumption','hash/tokenizer/vision/DSpark and TP buffers','full compiler/runtime lifetimes and allocator metadata','bank/port/DMA queues/ECC/interconnect/code beyond assumed control allowance','numeric/trace/throughput/area/power/timing validation'],
        full_chip_verified=False,gpu_compared=False,new_rtl=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n');return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    print(json.dumps(generate(a.source_dir,a.out),indent=2))

if __name__=='__main__':main()
