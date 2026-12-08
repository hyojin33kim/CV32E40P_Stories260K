#!/usr/bin/env python3
"""Static AST anchors on approved, hash-checked source. Never imports it."""
import argparse
import ast
import json
from pathlib import Path
from deepseek_source_audit import audit,load_manifest,outside_repository


def need(ok,message):
    if not ok:raise ValueError(message)


def named(parent,name,kind):
    nodes=[n for n in parent.body if isinstance(n,kind) and n.name==name]
    need(len(nodes)==1,'definition differs: '+name)
    return nodes[0]


def calls(node,name):
    return [n for n in ast.walk(node) if isinstance(n,ast.Call) and ast.unparse(n.func)==name]


def assignments(node,target):
    return [n for n in ast.walk(node) if isinstance(n,ast.Assign) and any(ast.unparse(t)==target for t in n.targets)]


def analyze(payload):
    model=ast.parse(payload['model.py']);kernel=ast.parse(payload['kernel.py'])
    block8=assignments(model,'fp8_block_size')[0];block4=assignments(model,'fp4_block_size')[0]
    need(ast.literal_eval(block8.value)==32 and ast.literal_eval(block4.value)==32,'quant block size differs')
    linear=named(model,'linear',ast.FunctionDef)
    quant=calls(linear,'act_quant')
    need(len(quant)==2 and all(ast.unparse(n.args[1])=='fp8_block_size' for n in quant),'linear FP8 activation contract differs')
    fp4=calls(linear,'fp4_gemm')
    need(len(fp4)==1 and any(k.arg=='act_block_size' and ast.unparse(k.value)=='fp8_block_size' for k in fp4[0].keywords),'FP4 activation block differs')
    gemm=named(kernel,'fp4_gemm_kernel',ast.FunctionDef)
    defaults=dict(zip([n.arg for n in gemm.args.args][-len(gemm.args.defaults):],map(ast.unparse,gemm.args.defaults)))
    need(defaults.get('out_dtype')=='BF16' and defaults.get('accum_dtype')=='FP32','GEMM dtype contract differs')
    need(ast.literal_eval(assignments(gemm,'block_K')[0].value)==32,'FP4 reduction block differs')
    sparse=named(kernel,'sparse_attn_kernel',ast.FunctionDef)
    need(ast.literal_eval(assignments(sparse,'block')[0].value)==64,'attention block differs')
    body=named(sparse,'sparse_attn_kernel_',ast.FunctionDef)
    annotations={n.arg:ast.unparse(n.annotation) for n in body.args.args}
    need(all(annotations[n].endswith(', BF16]') for n in ('q','kv','o')),'attention BF16 interface differs')
    casts=assignments(body,'acc_s_cast');need(len(casts)==1,'attention probability buffer differs')
    need(isinstance(casts[0].value,ast.Call) and ast.unparse(casts[0].value.args[-1])=='BF16','probability cast differs')
    copies=[n for n in calls(body,'T.copy') if [ast.unparse(a) for a in n.args]==['acc_s','acc_s_cast']]
    av=[n for n in calls(body,'T.gemm') if ast.unparse(n.args[0])=='acc_s_cast']
    need(len(copies)==len(av)==1 and copies[0].lineno<av[0].lineno,'probability copy/AV order differs')
    sink=[n for n in ast.walk(body) if isinstance(n,ast.AugAssign) and ast.unparse(n.target)=='sum_exp[i]' and calls(n,'T.exp')]
    need(len(sink)==1 and 'attn_sink' in ast.unparse(sink[0].value),'attention sink differs')
    rescale=assignments(body,'sum_exp[i]')
    need(any('scores_scale' in ast.unparse(n.value) for n in rescale),'online sum rescale differs')
    indexer=named(model,'Indexer',ast.ClassDef);forward=named(indexer,'forward',ast.FunctionDef)
    dots=calls(forward,'torch.einsum');masks=calls(forward,'index_score.masked_fill')
    need(len(dots)==len(masks)==1 and dots[0].lineno<masks[0].lineno,'full-index before candidate mask differs')
    transformer=named(model,'Transformer',ast.ClassDef);init=named(transformer,'__init__',ast.FunctionDef)
    embed=assignments(init,'self.embed');head=assignments(init,'self.head')
    need(len(embed)==len(head)==1 and isinstance(embed[0].value,ast.Call) and isinstance(head[0].value,ast.Call)
         and ast.unparse(embed[0].value.func)=='ParallelEmbedding' and ast.unparse(head[0].value.func)=='ParallelHead','main embed/head constructors differ')
    tied=assignments(init,'self.mtp[-1].embed')+assignments(init,'self.mtp[-1].head')
    need(len(tied)==2 and {ast.unparse(n.value) for n in tied}=={'self.embed','self.head'},'MTP alias declarations differ')
    head_init=named(named(model,'ParallelHead',ast.ClassDef),'__init__',ast.FunctionDef)
    hc=calls(head_init,'torch.empty')
    need(any(k.arg=='dtype' and ast.unparse(k.value)=='torch.float32' for n in hc for k in n.keywords),'head FP32 storage differs')
    embed_init=named(named(model,'ParallelEmbedding',ast.ClassDef),'__init__',ast.FunctionDef)
    need(all(k.arg!='dtype' for n in calls(embed_init,'torch.empty') for k in n.keywords),'embedding caller-default assumption differs')
    return dict(kind='static AST evidence, not runtime/numerical proof',
        block_size=32,linear_activation='FP8 for FP4 and FP8 weights',fp4_weight='E2M1 packed, E8M0 scale per32 K',
        fp4_kernel_defaults=dict(output='BF16',accumulator='FP32',reduction_block=32),
        attention=dict(tile_rows=64,io='BF16',probability_cast='BF16 before AV',sum='online rescaled',sink=True),
        index='full einsum precedes candidate mask',
        aliases='main embed/head constructed separately; MTP aliases main; checkpoint aliases not inspected',
        embedding='torch default dtype dependency remains',
        evidence_lines=dict(linear=linear.lineno,gemm=gemm.lineno,attention=body.lineno,
            probability_cast=casts[0].lineno,sink=sink[0].lineno,index_dot=dots[0].lineno,
            index_mask=masks[0].lineno,embed=embed[0].lineno,head=head[0].lineno))


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source-dir',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True);p.add_argument('--check-mutations',action='store_true')
    a=p.parse_args();a.out.unlink(missing_ok=True)
    integrity=audit(a.source_dir,load_manifest());base=outside_repository(a.source_dir)/'inference'
    payload={name:(base/name).read_text() for name in ('model.py','kernel.py')}
    result=analyze(payload);result['integrity_revision']=integrity['revision'];faults=[]
    if a.check_mutations:
        # AST mutations exist in memory only; approved source files are unchanged.
        def run_fault(name,change,diagnostic):
            trees={k:ast.parse(v) for k,v in payload.items()};change(trees)
            bad={k:ast.unparse(v) for k,v in trees.items()}
            try:analyze(bad)
            except ValueError as e:need(diagnostic in str(e),f'{name}: wrong failure {e}')
            else:raise ValueError('semantic mutation missed: '+name)
            faults.append(name);print('MUTATION DETECTED: '+name+': '+diagnostic)
        def activation(t):
            fn=named(t['model.py'],'linear',ast.FunctionDef)
            for n in calls(fn,'act_quant'):n.func.id='fp4_act_quant'
        def block(t):assignments(named(t['kernel.py'],'sparse_attn_kernel',ast.FunctionDef),'block')[0].value=ast.Constant(128)
        def cast(t):
            fn=named(named(t['kernel.py'],'sparse_attn_kernel',ast.FunctionDef),'sparse_attn_kernel_',ast.FunctionDef)
            assignments(fn,'acc_s_cast')[0].value.args[-1]=ast.Name(id='FP32',ctx=ast.Load())
        def sink(t):
            fn=named(named(t['kernel.py'],'sparse_attn_kernel',ast.FunctionDef),'sparse_attn_kernel_',ast.FunctionDef)
            for n in ast.walk(fn):
                if isinstance(n,ast.AugAssign) and ast.unparse(n.target)=='sum_exp[i]':n.value=ast.Constant(0.0)
        def alias(t):
            fn=named(named(t['model.py'],'Transformer',ast.ClassDef),'__init__',ast.FunctionDef)
            assignments(fn,'self.head')[0].value=ast.Attribute(value=ast.Name(id='self',ctx=ast.Load()),attr='embed',ctx=ast.Load())
        for args in [('activation',activation,'linear FP8 activation contract differs'),('block',block,'attention block differs'),
                     ('cast',cast,'probability cast differs'),('sink',sink,'attention sink differs'),('alias',alias,'main embed/head constructors differ')]:run_fault(*args)
        # Recheck original byte hashes after in-memory faults.
        audit(a.source_dir,load_manifest())
    result['semantic_faults_detected']=faults
    a.out.write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))


if __name__=='__main__':main()
