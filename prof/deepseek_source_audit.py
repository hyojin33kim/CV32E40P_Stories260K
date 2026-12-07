#!/usr/bin/env python3
"""R01 acquisition plan and local static checks. No model import/execution.

Downloading requires separate owner approval under AGENTS.md. Default --plan
is offline; --download-approved must only be used after that approval.
"""
import argparse
import ast
import hashlib
import json
from pathlib import Path
import re
import urllib.request

ROOT=Path(__file__).resolve().parents[1]
MANIFEST=Path(__file__).with_name('deepseek_source_manifest.json')
REVISION='314113f8a7dadb388215396ba5fbee2c610a04d6'
NAMES=('config.json','model.py','kernel.py','engram.py','convert.py','README.md','requirements.txt')
EXPECTED=dict(vocab_size=129280,dim=5120,moe_inter_dim=2304,n_layers=40,n_heads=64,
    n_routed_experts=384,n_shared_experts=1,n_activated_experts=6,q_lora_rank=1280,
    head_dim=512,rope_head_dim=64,o_groups=8,o_lora_rank=1024,window_size=128,
    kv_source_layers=[2,8,14,20],index_source_layers=[2,8,14,20,24,28,32,36],
    index_n_heads=32,index_head_dim=128,index_topk=512,candidate_source_layer=20,
    candidate_topk_blocks=2048,candidate_block_size=8,hc_mult=4,
    engram_layer_ids=[1,14],engram_num_embeddings=[384006168,384016682],
    engram_max_ngram_size=4,engram_n_heads=8,engram_head_dim=256,dtype='fp8',expert_dtype='fp4',
    compress_ratios=[0,0]+[2]*18+[1]*20+[0]*3)
SYMBOLS={
 'model.py':{'ModelArgs','Linear','Attention','Indexer','Engram','MoE','Transformer','ParallelHead','ParallelEmbedding'},
 'kernel.py':{'act_quant','fp4_act_quant','fp4_gemm','fp8_gemm','sparse_attn','hc_split_sinkhorn'},
 'engram.py':{'EngramLayout','NgramHashState'},'convert.py':set()}


def git_blob(data):
    return hashlib.sha1(b'blob '+str(len(data)).encode()+b'\0'+data).hexdigest()


def load_manifest(path=MANIFEST):
    m=json.loads(Path(path).read_text())
    if m.get('repository')!='deepseek-ai/DeepSeek-V4.1-Flash' or m.get('revision')!=REVISION:
        raise ValueError('repository/revision differs')
    want={'inference/'+n for n in NAMES}
    if len(m.get('files',[]))!=7 or {r['path'] for r in m['files']}!=want:raise ValueError('file allowlist differs')
    total=0
    for r in m['files']:
        url=f'https://huggingface.co/{m["repository"]}/resolve/{REVISION}/{r["path"]}'
        if r['url']!=url or r['observed_commit']!=REVISION:raise ValueError('unpinned file URL/commit')
        if not re.fullmatch('[0-9a-f]{40}',r['git_blob_sha1']):raise ValueError('invalid blob ID')
        if type(r['size']) is not int or not 0<r['size']<=100000:raise ValueError('file byte bound')
        total+=r['size']
    if total!=m['total_bytes'] or total>200000 or m.get('max_total_bytes')!=200000:raise ValueError('total byte bound')
    return m


def outside_repository(path):
    p=Path(path).resolve()
    if p==ROOT or ROOT in p.parents:raise ValueError('source directory must be outside repository')
    return p


def verify_bytes(data,entry):
    if len(data)!=entry['size']:raise ValueError('size mismatch: '+entry['path'])
    if git_blob(data)!=entry['git_blob_sha1']:raise ValueError('Git blob mismatch: '+entry['path'])
    data.decode('utf-8')
    return dict(path=entry['path'],size=len(data),git_blob_sha1=git_blob(data),sha256=hashlib.sha256(data).hexdigest())


def static_checks(payload):
    config=json.loads(payload['inference/config.json'])
    for key,want in EXPECTED.items():
        value=config.get(key)
        if json.dumps(value,sort_keys=True)!=json.dumps(want,sort_keys=True):raise ValueError('config mismatch: '+key)
    symbols={}
    for name,required in SYMBOLS.items():
        tree=ast.parse(payload['inference/'+name],filename=name)
        kinds=(ast.FunctionDef,ast.AsyncFunctionDef) if name in ('kernel.py','convert.py') else (ast.ClassDef,)
        found={n.name:n.lineno for n in ast.walk(tree) if isinstance(n,kinds)}
        if not required<=set(found):raise ValueError('missing symbols: '+name)
        symbols[name]={k:found[k] for k in sorted(required)}
    return dict(config_keys_checked=len(EXPECTED),symbol_lines=symbols,
                scope='static shape/definition checks only; no operator graph, alias, precision or runtime proof')


def audit(source_dir,m):
    base=outside_repository(source_dir);payload={};rows=[]
    for r in m['files']:
        p=base/r['path']
        if p.is_symlink() or not p.is_file():raise ValueError('missing/linked source: '+r['path'])
        # Parent directories must not redirect into the repository or another tree.
        if base not in p.resolve().parents:raise ValueError('source path escaped directory')
        if p.stat().st_size!=r['size']:raise ValueError('size mismatch: '+r['path'])
        data=p.read_bytes();rows.append(verify_bytes(data,r));payload[r['path']]=data.decode('utf-8')
    return dict(revision=REVISION,files=rows,**static_checks(payload),model_executed=False,
                hashes_match_manifest=True,synthetic_fixture=bool(m.get('synthetic_fixture',False)))


def download(destination,m,approved=False):
    if not approved:raise ValueError('separate owner download approval required')
    base=outside_repository(destination)
    if not base.is_dir() or any(base.iterdir()):raise ValueError('download requires a new empty directory')
    payload=[]
    # Fetch all bounded text bodies first. Byte/hash failure writes no source files.
    for r in m['files']:
        req=urllib.request.Request(r['url'],headers={'User-Agent':'DeepSeekProfileSourceAudit/1'})
        with urllib.request.urlopen(req,timeout=30) as response:
            if response.headers.get('X-Repo-Commit')!=REVISION:raise ValueError('response revision mismatch')
            etag=response.headers.get('ETag','').strip('"')
            if etag!=r['git_blob_sha1']:raise ValueError('response ETag mismatch')
            data=response.read(r['size']+1)
        verify_bytes(data,r);payload.append((r['path'],data))
    for name,data in payload:
        path=base/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(data)
    return audit(base,m)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--manifest',type=Path,default=MANIFEST)
    choice=p.add_mutually_exclusive_group()
    choice.add_argument('--plan',action='store_true')
    choice.add_argument('--source-dir',type=Path,help='already acquired external source directory')
    choice.add_argument('--download-approved',type=Path,metavar='EMPTY_EXTERNAL_DIR',help='requires prior explicit owner approval')
    p.add_argument('--out',type=Path)
    a=p.parse_args()
    if a.out:a.out.unlink(missing_ok=True)
    m=load_manifest(a.manifest)
    if a.source_dir:result=audit(a.source_dir,m)
    elif a.download_approved:result=download(a.download_approved,m,approved=True)
    else:result=dict(phase='plan_only',source_bodies_downloaded=False,total_bytes=m['total_bytes'],
                     files=[r['path'] for r in m['files']],approval_required=True,revision=REVISION)
    if a.out:a.out.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
