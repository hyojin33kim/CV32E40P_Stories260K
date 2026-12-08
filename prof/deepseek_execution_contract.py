#!/usr/bin/env python3
"""Logical one-token DAG and matrix tile jobs. No weights/tensor math/RTL execution."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path

from deepseek_budget import D,F,L,H,HD,Q,G,O,HC,K,V,KV_SOURCES,INDEX_SOURCES,matrix_rows,context_budget
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]


def matrix_tiles(rows,inner):
    if type(rows)!=int or type(inner)!=int or not 0<rows<=129280 or not 0<inner<=20480:raise ValueError('matrix geometry')
    for m0 in range(0,rows,16):
        for k0 in range(0,inner,512):
            yield dict(m0=m0,m_count=min(16,rows-m0),k0=k0,k_count=min(512,inner-k0),
                       first=(k0==0),last=(k0+512>=inner),accumulator_dtype='fp32',
                       cast_output_only_when_last=True,scale_k_block=32)


def validate_routes(ids):
    if len(ids)!=6 or len(set(ids))!=6 or any(type(v)!=int or not 0<=v<384 for v in ids):raise ValueError('route IDs')


def buffer_hint(name):
    if name=='q_a':return 'q_rank_bf16'
    if name=='q_b':return 'external_Q'
    if name=='window_kv':return 'window_row_bf16'
    if name=='lm_head':return 'external_logits'
    if name=='o_b':return 'attention_result_bf16'
    if name.startswith('o_a_'):return 'o_lowrank_bf16'
    if name.endswith('_w1'):return 'expert_gate_fp32'
    if name.endswith('_w3'):return 'expert_up_fp32'
    if name.endswith('_w2'):return 'expert_output_bf16'
    return {'hc_attn_matrix':'attn_coefficients','hc_ffn_matrix':'ffn_coefficients','router':'router_fp32_vectors',
            'engram_projection':'engram_projection_bf16','index_query':'index_query_bf16','index_key':'index_key_bf16',
            'compress_kv':'compress_latent_bf16','compress_gate':'compress_kv_gate_fp32'}.get(name,'materialization_pending')


def build(context=4096):
    if type(context)!=int or context<1024 or context>1048576:raise ValueError('decode context')
    nodes=[];produced={};initial=set();serial=None
    def seed(name):initial.add(name);return name
    def emit(layer,name,kind,inputs,outputs,group='',m=0,n=0,fmt='',mac=0,extra=None):
        nonlocal serial
        deps=set()
        for item in inputs:
            if item in produced:deps.add(produced[item])
            elif item not in initial:raise ValueError('undefined input '+item)
        if serial is not None:deps.add(serial)  # conservative deterministic single stream
        ident=len(nodes)
        for item in outputs:
            if item in produced or item in initial:raise ValueError('duplicate producer '+item)
            produced[item]=ident
        node=dict(id=ident,layer=layer,operator=name,kind=kind,inputs=list(inputs),outputs=list(outputs),
                  dependencies=sorted(deps),accounting_group=group,m=m,n=n,storage_weight_dtype=fmt,
                  mac=mac,internal_matrix_tiles=math.ceil(m/16)*math.ceil(n/512) if kind=='MATRIX' else 0,
                  extra=extra or {})
        nodes.append(node);serial=ident;return outputs[0] if outputs else None
    def vec(layer,name,inputs,outputs,extra=None):
        params=[]
        if 'norm' in name or 'sinkhorn' in name or name=='engram_gate':params.append(seed(f'parameters.{layer}.{name}'))
        if 'rope' in name:params.append(seed('rope.tables'))
        params.append(seed('model.constants'))
        return emit(layer,name,'VECTOR',list(inputs)+params,outputs,extra=extra)
    def mat(layer,name,group,m,n,fmt,x,out,routing=None):
        weight=seed(f'weights.{layer}.{name}')
        return emit(layer,name,'MATRIX',[x,weight]+([routing] if routing else []),[out],group,m,n,fmt,m*n,
                    extra=dict(tile_m=16,tile_k=512,input_quant_group=32 if fmt in ('fp4','fp8') else 0,
                    weight_scale='row32K E8M0' if fmt=='fp4' else '32x32 E8M0' if fmt=='fp8' else 'none',
                    tensor_operands='fp32' if name=='router' or fmt=='fp32' else 'quantized_or_bf16',
                    output_buffer_role='compress_kv_gate_fp32' if name=='compress_kv' and fmt=='fp32' else buffer_hint(name),buffer_hints_are_not_a_lowered_allocation=True,
                    output_numeric_contract_pending=True))
    token=seed('token_id');history=seed('token_history');pre=seed('identity_pre_mix')
    hashes=emit(-1,'ngram_hash_update','HOST',[token,history],['engram_hashes','token_history.next'],extra=dict(hash_implementation_pending=True))
    h=emit(-1,'embedding_lookup','LOOKUP',[token],['embedding.bf16'])
    h=vec(-1,'expand_HC',[h],['HC.initial'])
    main={i:seed(f'main_cache.{i}.previous') for i in KV_SOURCES}
    key={i:seed(f'index_cache.{i}.previous') for i in KV_SOURCES}
    state={i:seed(f'compressor_state.{i}.previous') for i in KV_SOURCES if i!=20}
    selection=None;candidate=None;snapshots=[]
    for layer in range(L):
        p=f'L{layer}.'
        if layer in (1,14):
            look=emit(layer,'engram_lookup','LOOKUP',[hashes],[p+'lookup_bf16'],extra=dict(rows=24,value_bytes=256,scale_bytes=8,backing_tier_unselected=True))
            projected=mat(layer,'engram_projection','engram.projection',D*(HC+1),6144,'fp8',look,p+'engram_kv')
            h=vec(layer,'engram_gate',[h,projected],[p+'engram_HC'])
        if layer in (37,38,39):snapshots.append(vec(layer,'main_hidden_snapshot',[h],[p+'snapshot']))
        residual=h
        stats=vec(layer,'hc_attn_statistics',[h],[p+'hc_attn_fp32_stats'])
        mixed=mat(layer,'hc_attn_matrix','hc.mix',24,HC*D,'fp32',stats,p+'hc_attn_mixed')
        coef=vec(layer,'hc_attn_sinkhorn',[mixed],[p+'attn_pre',p+'attn_post_comb'])
        x=vec(layer,'hc_pre_attention',[residual,pre],[p+'attn_collapsed'])
        x=vec(layer,'attention_norm',[x],[p+'attn_input'])
        qa=mat(layer,'q_a','attention.q_a',Q,D,'fp8',x,p+'qr_raw')
        qr=vec(layer,'q_norm',[qa],[p+'qr'])
        qb=mat(layer,'q_b','attention.q_b',H*HD,Q,'fp8',qr,p+'q_raw')
        q=vec(layer,'q_rope_and_store',[qb],[p+'q_external'])
        kv=mat(layer,'window_kv','attention.window_kv',HD,D,'fp8',x,p+'window_raw')
        kv=vec(layer,'window_norm_rope_pack',[kv],[p+'window_packed'])
        old=seed(f'window_cache.{layer}.previous')
        w=emit(layer,'window_write','CACHE_WRITE',[old,kv],[p+'window_written'])
        w=emit(layer,'window_publish','FENCE',[w],[p+'window_visible'])
        ratio=0 if layer<2 else 2 if layer<20 else 1
        latent=None
        if layer in KV_SOURCES:
            if ratio==2:
                ck=mat(layer,'compress_kv','compress.ratio2.kv+gate',HD,D,'fp32',x,p+'compress_kv')
                cg=mat(layer,'compress_gate','compress.ratio2.kv+gate',HD,D,'fp32',x,p+'compress_gate')
                state[layer]=emit(layer,'compress_slot_write','STATE_WRITE',[state[layer],ck,cg],[p+'compress_state'],extra=dict(slot=(context-1)%2))
                if context%2==0:latent=vec(layer,'compress_pool_norm',[state[layer]],[p+'latent_pre_rope'])
            else:
                ck=mat(layer,'compress_kv','compress.ratio1.kv',HD,D,'bf16',x,p+'compress_kv')
                latent=vec(layer,'compress_norm',[ck],[p+'latent_pre_rope'])
        owner=max((i for i in KV_SOURCES if i<=layer),default=None)
        if layer in INDEX_SOURCES:
            if layer in KV_SOURCES and latent is not None:
                ik=mat(layer,'index_key','index.key',128,HD,'bf16',latent,p+'index_key_raw')
                ik=vec(layer,'index_key_norm_rope_pack',[ik],[p+'index_key_packed'])
                ik=emit(layer,'index_key_write','CACHE_WRITE',[key[layer],ik],[p+'index_key_written'])
                key[layer]=emit(layer,'index_key_publish','FENCE',[ik],[p+'index_key_visible'])
            iq=mat(layer,'index_query','index.q',32*128,Q,'fp8',qr,p+'index_q_raw')
            iq=vec(layer,'index_q_rope_quant',[iq],[p+'index_q'])
            iw=mat(layer,'index_weights','index.weights',32,D,'bf16',x,p+'index_weights')
            scan=context//ratio if layer<=20 else min(context,2048*8)
            scan_inputs=[iq,iw,key[owner]]+([candidate] if layer>20 else [])
            scan_out=emit(layer,'index_scan','INDEX',scan_inputs,[p+'index_score_stream'],mac=32*128*scan,
                          extra=dict(key_owner=owner,positions=scan,layout='packed-proposal',candidate_filter_before_scan=(layer>20)))
            outputs=[p+'selection']+([p+'candidate_records'] if layer==20 else [])
            selection=emit(layer,'index_reduce_topk','TOPK',[scan_out],outputs,extra=dict(topk=512,block_topk=2048 if layer==20 else 0,tie_policy_pending=True))
            if layer==20:candidate=p+'candidate_records'
        if layer in KV_SOURCES and latent is not None:
            # Must follow index-key read of the unrotated latent.
            ck=vec(layer,'compressed_rope_pack',[latent],[p+'main_packed'])
            ck=emit(layer,'main_cache_write','CACHE_WRITE',[main[layer],ck],[p+'main_written'])
            main[layer]=emit(layer,'main_cache_publish','FENCE',[ck],[p+'main_visible'])
        a_inputs=[q,w]+([main[owner],selection] if ratio else [])
        positions=min(context,128)+(min(512,context//ratio) if ratio else 0)
        o=emit(layer,'QK_softmax_AV','ATTENTION',a_inputs,[p+'o_external'],mac=2*H*HD*positions,
               extra=dict(group=8,kv_owner=owner if ratio else -1,positions=positions,mask_sink_required=True,
                          numeric_contract='source online64/BF16 vs E36 two-pass unresolved; do not treat as equivalent'))
        o=vec(layer,'inverse_rope_output_quant',[o],[p+'o_projection_input'])
        grouped=[]
        for group in range(G):grouped.append(mat(layer,f'o_a_{group}','attention.o_a.group',O,H*HD//G,'bf16',o,p+f'o_group{group}'))
        oa=vec(layer,'join_group_outputs',grouped,[p+'o_lowrank'])
        out=mat(layer,'o_b','attention.o_b',D,G*O,'fp8',oa,p+'attention_result')
        h=vec(layer,'hc_post_attention',[out,residual,p+'attn_post_comb'],[p+'HC_after_attention'])
        residual=h
        stats=vec(layer,'hc_ffn_statistics',[h],[p+'hc_ffn_fp32_stats'])
        mix=mat(layer,'hc_ffn_matrix','hc.mix',24,HC*D,'fp32',stats,p+'hc_ffn_mixed')
        vec(layer,'hc_ffn_sinkhorn',[mix],[p+'ffn_pre',p+'ffn_post_comb'])
        x=vec(layer,'hc_pre_ffn',[residual,p+'attn_pre'],[p+'ffn_collapsed'])
        x=vec(layer,'ffn_norm',[x],[p+'ffn_input'])
        router=mat(layer,'router','router',384,D,'bf16',x,p+'router_raw')
        routes=emit(layer,'router_scores_topk','TOPK',[router,seed(f'parameters.{layer}.router_bias_scale')],[p+'routes'],extra=dict(count=6,expert_count=384,unique_ids_required=True,source_tensor_fp32=True))
        accum=vec(layer,'moe_zero',[],[p+'moe_acc0'])
        for expert in range(K+1):
            routed=expert<K;group='routed' if routed else 'shared';tag=f'e{expert}' if routed else 'shared';fmt='fp4' if routed else 'fp8'
            gate=mat(layer,tag+'_w1',group+'.w1+w3',F,D,fmt,x,p+tag+'_gate',routes if routed else None)
            up=mat(layer,tag+'_w3',group+'.w1+w3',F,D,fmt,x,p+tag+'_up',routes if routed else None)
            hidden=vec(layer,tag+'_swiglu_weight',[gate,up]+([routes] if routed else []),[p+tag+'_hidden'])
            eo=mat(layer,tag+'_w2',group+'.w2',D,F,fmt,hidden,p+tag+'_output',routes if routed else None)
            accum=vec(layer,tag+'_accumulate',[accum,eo],[p+f'moe_acc{expert+1}'])
        result=vec(layer,'moe_final_cast',[accum],[p+'moe_result'])
        h=vec(layer,'hc_post_ffn',[result,residual,p+'ffn_post_comb'],[p+'HC_out'])
        pre=p+'ffn_pre'
    collapsed=vec(-1,'final_HC_collapse_norm',[h,pre],['head_input'])
    logits=mat(-1,'lm_head','lm_head',V,D,'fp32',collapsed,'logits_written')
    visible=emit(-1,'logits_publish','FENCE',[logits],['logits_visible'])
    hidden=vec(-1,'main_hidden_concat',snapshots,['main_hidden_visible'])
    emit(-1,'host_sampling_and_return','HOST',[visible,hidden,seed('host.sampling_context')],['output_contract'],extra=dict(full_logits=True,main_hidden=True,sampling_precision_rng_pending=True))
    report=dict(context=context,parity='even' if context%2==0 else 'odd',nodes=nodes,initial_resources=sorted(initial),
                matrix_mac=sum(n['mac'] for n in nodes if n['kind']=='MATRIX'),index_mac=sum(n['mac'] for n in nodes if n['kind']=='INDEX'),
                attention_mac=sum(n['mac'] for n in nodes if n['kind']=='ATTENTION'),
                matrix_coarse_jobs=sum(n['kind']=='MATRIX' for n in nodes),internal_matrix_tiles=sum(n['internal_matrix_tiles'] for n in nodes))
    validate(report);return report


def validate(report):
    defined=set(report['initial_resources']);seen=set()
    for n in report['nodes']:
        if n['id'] in seen or any(d not in seen for d in n['dependencies']):raise ValueError('invalid dependency/order')
        if any(x not in defined for x in n['inputs']):raise ValueError('undefined resource')
        if any(x in defined for x in n['outputs']):raise ValueError('duplicate output')
        for inp in n['inputs']:
            producer=next((p['id'] for p in reversed(report['nodes'][:n['id']]) if inp in p['outputs']),None)
            if producer is not None and producer not in n['dependencies']:raise ValueError('missing producer dependency')
        defined.update(n['outputs']);seen.add(n['id'])


def generate(source,out):
    out.mkdir(parents=True,exist_ok=True)
    for name in ('nodes.csv','example_nodes.csv','resources.csv','matrices.csv','contexts.csv','summary.json'):(out/name).unlink(missing_ok=True)
    audited=audit(source,load_manifest());graphs=[build(c) for c in (4096,4097,32768,1048576)]
    node_rows=[]
    for n in graphs[0]['nodes']:
        node_rows.append({k:json.dumps(v,separators=(',',':'),sort_keys=True) if isinstance(v,(dict,list)) else v for k,v in n.items()})
    counts=Counter(n['accounting_group'] for n in graphs[0]['nodes'] if n['kind']=='MATRIX')
    matrices=[dict(**r,dag_calls=counts[r['operator']],tile_m=16,tile_k=512,internal_tiles_per_token=math.ceil(r['m']/16)*math.ceil(r['n']/512)*r['calls_per_decode']) for r in matrix_rows()]
    contexts=[{k:v for k,v in g.items() if k not in ('nodes','initial_resources')}|dict(operator_nodes=len(g['nodes']),proposed_host_command_bytes=g['matrix_coarse_jobs']*192,proposed_host_completion_bytes=g['matrix_coarse_jobs']*64,per_tile_command_bytes_if_host=g['internal_matrix_tiles']*192) for g in graphs]
    examples=[n for n in node_rows if n['layer'] in (-1,0,1,2,20,24,37)]
    uses={}
    for n in graphs[0]['nodes']:
        for item in n['inputs']:uses.setdefault(item,[]).append(n['id'])
    resources=[]
    for n in graphs[0]['nodes']:
        if n['layer'] not in (-1,0,1,2,20,24,37):continue
        for item in n['outputs']:
            resources.append(dict(resource=item,producer=n['id'],last_consumer=max(uses.get(item,[n['id']])),
                layer=n['layer'],producer_kind=n['kind'],matrix_output_elements=n['m'] if n['kind']=='MATRIX' else 0,
                buffer_role_hint=n['extra'].get('output_buffer_role','operator_specific_or_state_marker'),
                physical_allocation_verified=False))
    for name,rows in (('nodes',node_rows),('example_nodes',examples),('resources',resources),('matrices',matrices),('contexts',contexts)):
        with (out/(name+'.csv')).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    s=dict(experiment='E46',source_revision=audited['revision'],source_hashes={r['path']:r['sha256'] for r in audited['files']},
        counts=dict(operator_nodes=len(node_rows),example_nodes=len(examples),resource_examples=len(resources),matrix_groups=len(matrices),contexts=len(contexts)),
        formulas_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        full_node_csv_sha256=hashlib.sha256((out/'nodes.csv').read_bytes()).hexdigest(),
        scope='logical SSA resources, conservative serial DAG, symbolic routing/weights, even/odd decode; not a lowered executable tensor program',
        missing=['numeric execution/backend contracts','concrete weight loader/address allocation and all tensor materialization','A RoPE/norm/pack fusion paths are not expressed by primitive MATRIX_JOB ABI; naive lowering can increase traffic','vector/index/attention opcode lowering','prefill/TP/batch/runtime traces and true command/latency counts'],
        original_source_executed=False,new_rtl=False)
    (out/'summary.json').write_text(json.dumps(s,indent=2)+'\n');return s

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();print(json.dumps(generate(a.source_dir,a.out),indent=2))
