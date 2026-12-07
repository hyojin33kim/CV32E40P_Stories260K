#!/usr/bin/env python3
"""Offline corpus/comparator and unvalidated upstream GPU adapter; no installer."""
import argparse
import copy
import hashlib
import importlib.util
import importlib.metadata
import json
import math
from pathlib import Path
import random
import re
import struct
import sys

import check_deepseek_numeric_ref as nr
from deepseek_source_audit import audit,load_manifest

ROOT=Path(__file__).resolve().parents[1]
REVISION='314113f8a7dadb388215396ba5fbee2c610a04d6'


def sha(data):return hashlib.sha256(data).hexdigest()
def canonical(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def save(path,obj):path.write_text(json.dumps(obj,sort_keys=True,indent=2,allow_nan=False)+'\n')
def torch_version_ok(version):
    m=re.match(r"(\d+)\.(\d+)",version or "")
    return bool(m and tuple(map(int,m.groups()))>=(2,10))


def source_audit(source):
    report=audit(source,load_manifest())
    return {r['path']:r['sha256'] for r in report['files']}


def prepare(source,work):
    hashes=source_audit(source);work.mkdir(parents=True,exist_ok=True)
    lib=nr.load(nr.build(work));cases=[];rng=random.Random(4100)
    for mode in (0,1,2):
        for n in (512,20480):
            for pattern in ('zero','tiny','random','extreme'):
                values=[(-0. if i&1 else 0.) if pattern=='zero' else (-1 if i&1 else 1)*2**-130 if pattern=='tiny' else rng.uniform(-20,20) if pattern=='random' else (1536 if i%3==0 else -768 if i%3==1 else .125) for i in range(n)]
                x=[nr.bf(v) for v in values];rc,output=nr.quant_call(lib,x,mode)
                assert rc==0 and output==nr.quant_ref(x,mode)
                codes,scales,dequant=output
                packed=codes if mode==0 else [a|(b<<4) for a,b in zip(codes[::2],codes[1::2])]
                cases.append(dict(id=f'q{mode}_{n}_{pattern}',kind='quant',mode=mode,x=x,expected=dict(codes=codes,scales=scales,dequant=dequant,packed=packed)))
    for n in (32,64,512,20480):
        a=[rng.randrange(127)|(128 if i&1 else 0) for i in range(n)];w=[rng.randrange(16) for _ in range(n)]
        sa=[rng.randrange(120,130) for _ in range(n//32)];sw=[rng.randrange(122,132) for _ in range(n//32)];out=nr.U16()
        rc=lib.nr_dot((nr.U8*n)(*a),(nr.U8*n)(*w),(nr.U8*len(sa))(*sa),(nr.U8*len(sw))(*sw),n,nr.ct.byref(out))
        assert rc==0 and out.value==nr.dot_ref(a,w,sa,sw)
        cases.append(dict(id=f'dot_{n}',kind='dot',a=a,w=w,sa=sa,sw=sw,expected=dict(output=[out.value])))
    # Original head_dim512, 16/64 heads, block boundary and online max change.
    for count in (63,64,65,512,513,640):
        h=64 if count>=512 else 16;d=512;q=[nr.bf(0.)]*(h*d)
        for j in range(h):q[j*d+j%d]=nr.bf(1+j%7)
        kv=[nr.bf((r%17-8)/8) for r in range(count) for _ in range(d)]
        idx=[-1 if r%11==3 else r for r in range(count)];sink=[float(j%5-2) for j in range(h)]
        case=(q,kv,idx,sink,h,count,d,True);rc,output,den=nr.attention_call(lib,case)
        ref,_=nr.attention_ref(*case);assert rc==0 and output==ref
        cases.append(dict(id=f'attn_{count}',kind='attention',q=q,kv=kv,idx=idx,sink=sink,heads=h,rows=count,dim=d,expected=dict(output=output)))
    # Non-structured BF16 inputs exercise full QK/AV, cancellation, rescale.
    for name in ('random','all_invalid','late_max'):
        h=16;d=512;r=65
        q=[nr.bf(rng.uniform(-1,1)) for _ in range(h*d)] if name=='random' else [nr.bf(.125)]*(h*d)
        kv=[nr.bf(rng.uniform(-1,1)) for _ in range(r*d)] if name=='random' else [nr.bf(-1. if row<64 else 2.) for row in range(r) for _ in range(d)]
        idx=[-1]*r if name=='all_invalid' else list(range(r));sink=[0.]*h
        case=(q,kv,idx,sink,h,r,d,False);rc,output,den=nr.attention_call(lib,case)
        # Full serial Python replay for these real-dimension fixtures.
        ref,_=nr.attention_ref(*case);assert rc==0 and output==ref
        cases.append(dict(id='attn_'+name,kind='attention',q=q,kv=kv,idx=idx,sink=sink,heads=h,rows=r,dim=d,expected=dict(output=output)))
    data=dict(schema=1,revision=REVISION,source_hashes=hashes,candidate_hashes={p:sha((ROOT/p).read_bytes()) for p in ('prof/deepseek_numeric_ref.c','prof/check_deepseek_numeric_ref.py')},cases=cases)
    data['bundle_sha256']=sha(canonical(data));return data


def validate_bundle(bundle):
    check=copy.deepcopy(bundle);digest=check.pop('bundle_sha256',None)
    if digest!=sha(canonical(check)):raise ValueError('bundle digest mismatch')
    if bundle['schema']!=1 or bundle['revision']!=REVISION:raise ValueError('bundle schema/revision mismatch')
    ids=[c['id'] for c in bundle['cases']]
    if len(ids)!=37 or len(ids)!=len(set(ids)):raise ValueError('case set mismatch')
    return digest


def compare(bundle,result,synthetic_test=False):
    digest=validate_bundle(bundle)
    if result.get('schema')!=1 or result.get('bundle_sha256')!=digest:raise ValueError('result corpus/schema mismatch')
    if result.get('revision')!=REVISION or result.get('source_hashes')!=bundle['source_hashes']:raise ValueError('result source mismatch')
    if result.get('provenance')!='upstream-gpu' and not synthetic_test:raise ValueError('not an upstream GPU result')
    env=result.get('environment',{})
    if result.get('provenance')=='upstream-gpu':
        if not torch_version_ok(env.get('torch')) or env.get('tilelang')!='0.1.12' or env.get('capability',[0,0])<[8,9]:raise ValueError('missing/unsupported backend environment')
    rows=result.get('cases',[])
    got={r['id']:r for r in rows}
    if len(got)!=len(rows) or set(got)!={c['id'] for c in bundle['cases']}:raise ValueError('missing/duplicate/extra result case')
    reports=[]
    for case in bundle['cases']:
        observed=got[case['id']].get('outputs',{});expected=case['expected']
        if set(observed)!=set(expected):raise ValueError('output field mismatch '+case['id'])
        errors={};elements=0
        for key,values in expected.items():
            actual=observed[key]
            limit=65535 if key in ('output','dequant') else 255
            if not isinstance(actual,list) or len(actual)!=len(values) or any(type(x)!=int or not 0<=x<=limit for x in actual):raise ValueError('output shape/type/range '+case['id'])
            errors[key]=sum(a!=b for a,b in zip(actual,values));elements+=len(values)
        reports.append(dict(id=case['id'],kind=case['kind'],elements=elements,mismatches=errors,bit_exact=not any(errors.values())))
    return dict(schema=1,bundle_sha256=digest,comparison_only=True,synthetic=synthetic_test,gpu_execution_verified_here=False,all_bit_exact=all(r['bit_exact'] for r in reports),cases=reports,qualification='fixture comparison only; not model accuracy, whole-model support, or performance')


def environment():
    found={}
    for name in ('torch','tilelang'):
        available=importlib.util.find_spec(name) is not None
        try:version=importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:version=None
        found[name]=dict(available=available,version=version)
    return dict(packages=found,upstream_imported=False,gpu_executed=False,ready_for_import=all(x['available'] for x in found.values()))


def run_gpu(source,bundle):
    digest=validate_bundle(bundle)
    if source_audit(source)!=bundle['source_hashes']:raise ValueError('source differs from corpus')
    env=environment()
    if not env['ready_for_import']:raise RuntimeError('torch/tilelang unavailable; no installation attempted')
    if env['packages']['tilelang']['version']!='0.1.12':raise RuntimeError('requires pinned tilelang==0.1.12')
    if not torch_version_ok(env['packages']['torch']['version']):raise RuntimeError('requires torch>=2.10')
    import torch
    if not torch.cuda.is_available():raise RuntimeError('CUDA device unavailable')
    capability=list(torch.cuda.get_device_capability())
    if capability<[8,9]:raise RuntimeError('native FP8 MMA requires SM89 or higher; not a sufficient compatibility guarantee')
    required=('float8_e4m3fn','float8_e8m0fnu','float4_e2m1fn_x2')
    if any(not hasattr(torch,n) for n in required):raise RuntimeError('required torch dtypes unavailable')
    # Import only the byte-audited original kernel module after preflight.
    spec=importlib.util.spec_from_file_location('_deepseek_pinned_kernel',source/'inference/kernel.py')
    kernel=importlib.util.module_from_spec(spec);spec.loader.exec_module(kernel)
    def u8(values,dtype):return torch.tensor(values,dtype=torch.uint8,device='cuda').view(dtype)
    def bf16(values):
        return torch.tensor(values,dtype=torch.int32,device='cuda').to(torch.int16).view(torch.bfloat16)
    def raw(t):return t.detach().contiguous().view(torch.uint8).flatten().cpu().tolist()
    def words(t):
        b=bytes(raw(t));return list(struct.unpack('<'+'H'*(len(b)//2),b))
    rows=[];old_dtype=torch.get_default_dtype()
    try:
        torch.set_default_dtype(torch.bfloat16)
        with torch.no_grad():
            for c in bundle['cases']:
                if c['kind']=='quant':
                    x=bf16(c['x']).reshape(1,-1);mode=c['mode'];g=16 if mode==2 else 32
                    if mode==0:
                        y,s=kernel.act_quant(x,block_size=g,scale_fmt='ue8m0',scale_dtype=torch.float8_e8m0fnu)
                        dq=kernel.act_quant(x.clone(),block_size=g,scale_fmt='ue8m0',scale_dtype=torch.float8_e8m0fnu,inplace=True)
                    else:
                        sd=torch.float8_e4m3fn if mode==2 else torch.float8_e8m0fnu
                        y,s=kernel.fp4_act_quant(x,block_size=g,scale_dtype=sd)
                        dq=kernel.fp4_act_quant(x.clone(),block_size=g,scale_dtype=sd,inplace=True)
                    packed=raw(y);codes=packed if mode==0 else [v for b in packed for v in (b&15,b>>4)]
                    outputs=dict(codes=codes,scales=raw(s),dequant=words(dq),packed=packed)
                elif c['kind']=='dot':
                    k=len(c['a']);packed=[a|(b<<4) for a,b in zip(c['w'][::2],c['w'][1::2])]
                    a=u8(c['a'],torch.float8_e4m3fn).reshape(1,k);w=u8(packed,torch.float4_e2m1fn_x2).reshape(1,k//2)
                    sa=u8(c['sa'],torch.float8_e8m0fnu).reshape(1,k//32);sw=u8(c['sw'],torch.float8_e8m0fnu).reshape(1,k//32)
                    outputs=dict(output=words(kernel.fp4_gemm(a,sa,w,sw,scale_dtype=torch.float8_e8m0fnu,act_block_size=32)))
                else:
                    h,r,d=c['heads'],c['rows'],c['dim']
                    q=bf16(c['q']).reshape(1,1,h,d);kv=bf16(c['kv']).reshape(1,r,d)
                    idx=torch.tensor(c['idx'],dtype=torch.int32,device='cuda').reshape(1,1,-1)
                    sink=torch.tensor(c['sink'],dtype=torch.float32,device='cuda')
                    outputs=dict(output=words(kernel.sparse_attn(q,kv,sink,idx,1/math.sqrt(d))))
                torch.cuda.synchronize();rows.append(dict(id=c['id'],outputs=outputs))
    finally:torch.set_default_dtype(old_dtype)
    return dict(schema=1,provenance='upstream-gpu',revision=REVISION,source_hashes=bundle['source_hashes'],bundle_sha256=digest,environment=dict(torch=torch.__version__,tilelang=env['packages']['tilelang']['version'],capability=capability,gpu=torch.cuda.get_device_name(),cuda=torch.version.cuda),cases=rows)


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('prepare','preflight','run','compare'))
    p.add_argument('--source-dir',type=Path);p.add_argument('--bundle',type=Path);p.add_argument('--result',type=Path);p.add_argument('--out',type=Path,required=True)
    p.add_argument('--work-dir',type=Path,default=ROOT/'.scratch/deepseek_backend_e41')
    a=p.parse_args()
    if a.out.resolve() in [x.resolve() for x in (a.bundle,a.result) if x]:p.error('--out must differ from inputs')
    a.out.unlink(missing_ok=True);a.out.parent.mkdir(parents=True,exist_ok=True)
    try:
        if a.action=='preflight':report=environment()
        elif a.action=='prepare':
            if not a.source_dir:p.error('--source-dir required')
            report=prepare(a.source_dir,a.work_dir)
        else:
            if not a.bundle:p.error('--bundle required')
            bundle=json.loads(a.bundle.read_text())
            if a.action=='run':
                if not a.source_dir:p.error('--source-dir required')
                report=run_gpu(a.source_dir,bundle)
            else:
                if not a.result:p.error('--result required')
                report=compare(bundle,json.loads(a.result.read_text()))
        save(a.out,report)
        if a.action=='compare' and not report['all_bit_exact']:return 1
    except (ValueError,RuntimeError) as e:
        print(type(e).__name__+': '+str(e),file=sys.stderr);return 2
    return 0

if __name__=='__main__':sys.exit(main())
