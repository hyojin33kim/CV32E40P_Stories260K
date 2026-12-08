#!/usr/bin/env python3
"""Named byte boundaries and conditional memory scenarios, never measured DDR traffic."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
from deepseek_budget import D,F,L,H,HD,HC,matrix_rows
from deepseek_requirements import CONTEXTS,MODES,envelope
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]
POLICIES=('internal_or_streamed','named_boundaries_external')


def matrix_boundaries():
    rows=[]
    for r in matrix_rows():
        name,n,m,c=r['operator'],r['n'],r['m'],r['calls_per_decode']
        quant=r['reference_weight_dtype'] in ('fp4','fp8')
        scalar=4 if r['reference_weight_dtype']=='fp32' else 2
        payload=n+(n+31)//32 if quant else 0
        # For quant: source BF16 read -> FP8/E8M0 write -> GEMM read -> BF16 output.
        read=(n*scalar+payload)*c;write=(payload+m*scalar)*c
        rows.append(dict(operator=name,calls=c,inner=n,outputs=m,input_scalar_bytes=scalar,
                         quantized=quant,quant_payload_per_call=payload,
                         read_bytes=read,write_bytes=write,boundary_bytes=read+write,
                         per_call_live_bytes=n*scalar+payload+m*scalar))
    return rows


def cache_writes(parity,packed):
    if parity not in ('even','odd'):raise ValueError('parity')
    emits=4 if parity=='even' else 1
    window=528 if packed else 1024;main=288 if packed else 1024;key=68 if packed else 256
    return dict(parity=parity,layout='packed_proposal' if packed else 'bf16_assumption',
        window_rows=L,main_rows=emits,index_rows=emits,
        window_write_bytes=L*window,main_write_bytes=emits*main,index_write_bytes=emits*key,
        cache_write_bytes=L*window+emits*(main+key),
        compressor_slot_write_bytes=3*2*HD*4,
        compressor_pool_read_bytes=3*2*2*HD*4 if parity=='even' else 0,
        compressor_persistent_bytes=3*2*2*HD*4)


def vector_boundaries():
    # Logical fused HC pre/post boundaries; excludes their internal eager temporaries.
    residual=HC*D*2;vector=D*2
    return [dict(operator='hc_pre_post',calls=2*L,read_bytes=(2*residual+vector)*2*L,
                 write_bytes=(residual+vector)*2*L),
            dict(operator='hc_mix_input_cast',calls=2*L,read_bytes=residual*2*L,write_bytes=HC*D*4*2*L),
            dict(operator='attention_query_and_output',calls=L,read_bytes=L*H*HD*2,write_bytes=L*H*HD*2)]


def score_materialization(context,scalar_bytes=4):
    if type(context)!=int or context<128 or scalar_bytes not in (2,4):raise ValueError('score scenario')
    positions=3*(context//2)+5*context
    # A=einsum [32,T], relu_(A), B=A*weights, sum(B)->[T].
    # Bytes per position in element units: writes32, relu R/W64, mul R/W64, sum R/W33.
    return dict(context=context,scalar_bytes=scalar_bytes,positions=positions,
        named_score_read_write_bytes=193*positions*scalar_bytes,
        largest_single_score_bytes=32*context*scalar_bytes,
        eager_expression_coexist_bytes=(2*32+1)*context*scalar_bytes,
        reduced_score_bytes=context*scalar_bytes,candidate_mask_bytes=context)


def fake_quant_boundaries():
    # Source inplace wrapper allocates y then x.copy_(y): read x/write y/read y/write x.
    # Source BF16/vector layout assumption, every encoder emits (even decode).
    return dict(window=4*L*HD*2+L*HD//32,compressed=4*4*HD*2+4*HD//16,
                index_key=4*4*128*2+4*128//32,index_query=4*8*32*128*2+8*32*128//32,
                attention_output=4*L*H*HD*2+L*H*HD//32)


def liveness(context,scalar_bytes):
    s=score_materialization(context,scalar_bytes)
    residual=HC*D*2;query=H*HD*2
    return dict(context=context,index_scalar_bytes=scalar_bytes,
        residual_bf16_bytes=residual,query_bf16_bytes=query,attention_output_bf16_bytes=query,
        full_query_output_residual_bytes=residual+2*query,
        serial_expert_gate_up_accum_residual_bytes=residual+D*2+D*4+2*F*4,
        lm_input_fp32_and_logits_bytes=D*4+129280*4,
        compressor_persistent_bytes=3*2*2*HD*4,
        reference_concat_output_bytes=(128+context)*HD*2,
        reference_index_expression_bytes=s['eager_expression_coexist_bytes'],
        index_candidate_mask_bytes=context,
        whole_model_peak_verified=False)


def combined(context,mode,policy):
    if policy not in POLICIES:raise ValueError('policy')
    old=envelope(context,mode);packed=mode.startswith('packed');external=policy=='named_boundaries_external'
    kv=cache_writes('even',packed)
    matrix=sum(r['boundary_bytes'] for r in matrix_boundaries())
    vector=sum(r['read_bytes']+r['write_bytes'] for r in vector_boundaries())
    # Old concat counts compressed prefix R/W only; add the copied window exactly once.
    concat_window=0 if packed else 2*38*128*HD*2
    score=score_materialization(context)['named_score_read_write_bytes'] if external and not packed else 0
    fake=sum(fake_quant_boundaries().values()) if external and not packed else 0
    activation=(matrix+vector) if external else 0
    extra=kv['cache_write_bytes']+concat_window+activation+score+fake
    total=old['accounted_useful_bytes']+extra
    return dict(context=context,mode=mode,activation_policy=policy,
        old_e37_named_bytes=old['accounted_useful_bytes'],new_cache_write_bytes=kv['cache_write_bytes'],
        concat_window_read_write_bytes=concat_window,matrix_activation_boundary_bytes=matrix if external else 0,
        vector_boundary_bytes=vector if external else 0,index_named_score_read_write_bytes=score,
        source_fake_quant_read_write_bytes=fake,added_named_bytes=extra,
        conditional_link_bytes_per_token=total,
        example_10tps_80pct_peak_bytes_per_s=(total*100+7)//8,
        compressor_state_external_bytes=0,
        score_scalar_assumption_bytes=4,
        analytical_partial=True)


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def generate(source,out):
    out.mkdir(parents=True,exist_ok=True)
    names=('matrix','cache','vector','score','liveness','envelopes')
    for name in names:(out/(name+'.csv')).unlink(missing_ok=True)
    (out/'summary.json').unlink(missing_ok=True)
    source_report=audit(source,load_manifest())
    matrices=matrix_boundaries();cache=[cache_writes(p,b) for p in ('even','odd') for b in (False,True)]
    vector=vector_boundaries();scores=[score_materialization(t,b) for t in CONTEXTS for b in (2,4)]
    live=[liveness(t,b) for t in CONTEXTS for b in (2,4)]
    env=[combined(t,m,p) for t in CONTEXTS for m in MODES for p in POLICIES]
    for name,rows in zip(names,(matrices,cache,vector,scores,live,env)):write_csv(out/(name+'.csv'),rows)
    report=dict(schema=1,experiment='E42',source_revision=source_report['revision'],
        source_hashes={r['path']:r['sha256'] for r in source_report['files']},
        formulas_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        matrix_boundary_bytes=sum(r['boundary_bytes'] for r in matrices),
        vector_boundary_bytes=sum(r['read_bytes']+r['write_bytes'] for r in vector),
        source_even_fake_quant_bytes=fake_quant_boundaries(),
        counts=dict(matrix=len(matrices),cache=len(cache),vector=len(vector),score=len(scores),liveness=len(live),envelopes=len(env)),
        scope='text batch1 even-context decode, BF16 activation and selected FP32 ops; named partial traffic only',
        policies='all old E37 named bytes assumed external; all KV caches external; compressor states internal; activation internal/streamed or selected named boundaries external',
        no_double_count='E37 weights/KV reads/index-key reads/prefix concat/lookup unchanged; only cache writes/window concat/selected activation/score ops added. No liveness capacity summed into traffic.',
        packed='packed cache/candidate-only index/no concat and fused fake quant are proposals, not reference runtime',
        omitted=['norm/RoPE/router/TopK and expert elementwise intermediates','HC internal broadcast/FP32 temporaries and Engram gating','all other allocator/lifetime/padding/alignment/scale padding','physical burst/cache/bank/coherence/TP/host/storage','prefill, model accuracy, whole-model peak, latency/power/area'],
        upstream_executed=False,gpu_compared=False,new_rtl=False)
    (out/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args()
    print(json.dumps(generate(a.source_dir,a.out),indent=2))

if __name__=='__main__':main()
