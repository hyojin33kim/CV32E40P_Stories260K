#!/usr/bin/env python3
"""E48 independent ABI-model vectors and standalone RTL regression/mutations. No downloads."""
import csv, hashlib, json, os
from pathlib import Path
import random, re, struct, subprocess, sys
import deepseek_command_contract as abi
ROOT=Path(__file__).resolve().parents[1]
REGIONS=[abi.Region('src',0x100000000,0x100000,True,False),
         abi.Region('dst',0x200000000,0x100000),
         abi.Region('index',0x300000000,0x10000,True,False),
         abi.Region('engram',0x10000000000,1<<42,True,False),
         abi.Region('top',0xffffffffffff0000,65536,True,False)]
SRC=REGIONS[0].base;DST=REGIONS[1].base;IDX=REGIONS[2].base

def pattern(a):return ((a*13)^(a>>8)^0x5a)&255

def fnv(data):
    h=14695981039346656037
    for b in data:h=((h^b)*1099511628211)&((1<<64)-1)
    return h

def vectors():
    cases=[]
    def add(name,values,indices=(),fault=-1,mode=0,raw_change=None,detail=None):
        raw=bytearray(abi.encode(dict(epoch=1,tag=1,**values)))
        if raw_change:raw_change(raw)
        d={n:struct.unpack_from('<'+f,raw,o)[0] for n,o,f in abi.FIELDS}
        mem=abi.Memory(REGIONS);m=abi.ControlModel(mem,credits=1)
        # Source/index bytes and destination sentinels use independent address patterns.
        dest_spans=[]
        if d['opcode'] in (1,2) and DST<=d['dst']<DST+0x100000:
            rows=d['count'] if d['opcode']==2 else 1
            n=d['row_bytes'] if d['opcode']==2 else d['byte_length']
            stride=d['stride_dst'] if d['opcode']==2 else 0
            if rows<=16 and 0<n<=8192:
                dest_spans=[(d['dst']+i*stride,n) for i in range(rows)]
                for a,n in dest_spans:
                    if a+n<=DST+0x100000:mem.write(a,bytes(pattern(a+i) for i in range(n)))
        if indices:
            mem.data.update({d['index']+i:b for i,b in enumerate(struct.pack('<'+'i'*len(indices),*indices))})
        m.submit(bytes(raw))
        req=[]
        if m.active:
            if d['opcode']==2:
                a=d['index'];left=4*d['count']
                while left:
                    n=min(left,4096-a%4096);req.append((2,a,0,n));a+=n;left-=n
            for a,b,n in m.active['chunks']:
                req.append((1 if a is None else 0,0 if a is None else a,b,n))
                if a is not None:mem.data.update({a+i:pattern(a+i) for i in range(n)})
            # This runs the E46 model, independently of RTL segmentation implementation.
            while m.active:m.step()
        cq=m.cq.copy()
        if cq['detail_code']==6:
            a=d['index'];left=4*d['count']
            while left:
                n=min(left,4096-a%4096);req.append((2,a,0,n));a+=n;left-=n
        if detail is not None:cq.update(status='REJECTED',dst_valid=False,detail_code=detail,bytes_done=0);req=[]
        # Structural decode failure has no decoded tag in E46; hardware reports captured tag.
        cq['tag']=d['tag'];cq['epoch']=1
        if fault>=0:
            assert fault<len(req)
            req=req[:fault+1];last=req[-1]
            cq.update(status='BUS_ERROR',dst_valid=False,detail_code=8,
                      bytes_done=sum(n for k,a,b,n in req[:-1] if k!=2),fault_addr=last[1] if last[0]==2 else last[2])
            # Reconstruct successful destination writes for this injected response failure.
            for a,n in dest_spans:
                for i in range(n):mem.data[a+i]=pattern(a+i)
            for k,a,b,n in req[:-1]:
                if k!=2:
                    mem.data.update({b+i:0 if k==1 else pattern(a+i) for i in range(n)})
        checks=[]
        for a,n in dest_spans:
            if a+n<=DST+0x100000:checks.append((a,n,fnv(mem.read(a,n))))
        cases.append(dict(name=name,raw=bytes(raw),indices=indices,requests=req,fault=fault,mode=mode,
                          completion=abi.encode_completion(cq),checks=checks))
    def copy(**kw):return dict(opcode=1,src0=SRC+4093,dst=DST+4087,byte_length=529,**kw)
    def gather(**kw):
        d=dict(opcode=2,src0=SRC+4000,dst=DST+4050,index=IDX+4090,count=3,max_index=8,
               stride0=528,stride_dst=544,row_bytes=528,flags=1);d.update(kw);return d
    for n in (1,15,16,17,255,256,257,264,288,528,529,4097):
        add('copy_tail_'+str(n),dict(opcode=1,src0=SRC+4093,dst=DST+4087,byte_length=n))
    rng=random.Random(48)
    for i in range(80):add('random_copy_'+str(i),dict(opcode=1,src0=SRC+rng.randrange(16000),dst=DST+rng.randrange(16000),byte_length=rng.randrange(1,6000)))
    add('end_2pow64',dict(opcode=1,src0=(1<<64)-17,dst=DST,byte_length=17))
    add('engram_64bit',gather(src0=REGIONS[3].base,count=1,max_index=384006168),[384006167])
    add('gather_duplicate_mask',gather(),[7,-1,7])
    for i in range(20):
        count=rng.randrange(1,17);ids=[rng.randrange(-1,8) for _ in range(count)]
        add('random_gather_'+str(i),gather(count=count,row_bytes=rng.randrange(1,529)),ids)
    for ids in ([0,1,8],[0,1,-2],[0,1,-1]):add('bad_last_index_'+str(ids[-1]),gather(flags=0),ids)
    add('gather_count17',gather(count=17))
    add('gather_huge_extent',gather(stride0=0xffffffff,max_index=0x80000000))
    add('gather_index_range',gather(index=IDX+65532),[0,1,2])
    add('gather_dst_stride_extent',gather(stride_dst=0xffffffff),[0,1,2])
    for f,val in [('max_index',0),('max_index',0x80000001),('row_bytes',0),('stride0',527),('stride_dst',527)]:
        add('gather_bad_'+f+str(val),gather(**{f:val}))
    for fault in range(4):add('data_error_'+str(fault),copy(),fault=fault,mode=1)
    for mode in (1,2,3,4):
        add('index_response_error_'+str(mode),gather(),[7,-1,7],fault=1,mode=mode)
        add('data_response_error_'+str(mode),copy(),fault=1,mode=mode)
    for f,val in [('src0',SRC+0x100000-100),('dst',SRC),('src0',(1<<64)-5),('dst',SRC+4094),('dst',DST+0x100000-10)]:
        v=copy();v[f]=val;add('bounds_'+f+str(val),v)
    add('index_dst_alias',gather(index=DST+4060),[0,1,2])
    for f in ('src1','scale0','scale1','partial','index','rows','cols','n_total','n_offset','stride0','stride1','stride_dst','count','max_index','row_bytes','fmt0','fmt1','fmt_dst','numeric_policy','scale_stride','qid','aux0','aux1','flags'):
        v=copy();v[f]=1;add('unused_'+f,v)
    for off in (0,4,160,191):add('malformed_byte_'+str(off),copy(),raw_change=lambda b,o=off:b.__setitem__(o,b[o]^128))
    for val in (0,1<<32):
        v=copy();v['byte_length']=val;add('bad_length_'+str(val),v)
    for f,val,detail in [('epoch',0,2),('epoch',2,2),('tag',0,2),('tag',2,2),('wait_tag',1,3),('opcode',0,7),('opcode',5,7),('opcode',3,7)]:
        add('header_'+f+str(val),copy(),raw_change=lambda b,f=f,v=val:struct.pack_into('<'+next(t for n,o,t in abi.FIELDS if n==f),b,next(o for n,o,t in abi.FIELDS if n==f),v),detail=detail)
    add('fence',dict(opcode=4))
    add('fence_payload',dict(opcode=4,src0=SRC))
    return cases

def write_vectors(path,cases):
    with path.open('w') as f:
        f.write(str(len(cases))+'\n')
        for c in cases:
            f.write(c['name']+'\n')
            f.write(' '.join(str(x) for x in struct.unpack('<48I',c['raw']))+'\n')
            f.write(str(len(c['indices']))+' '+' '.join(str(x) for x in c['indices'])+'\n')
            f.write(f"{len(c['requests'])} {c['fault']} {c['mode']}\n")
            for r in c['requests']:f.write(' '.join(map(str,r))+'\n')
            f.write(' '.join(str(x) for x in struct.unpack('<16I',c['completion']))+'\n')
            f.write(str(len(c['checks']))+'\n')
            for r in c['checks']:f.write(' '.join(map(str,r))+'\n')

def source_hashes():
    paths=sorted((ROOT/'acc/deepseek_r0').glob('*.sv'))+[
        ROOT/'acc/deepseek_r0/tb/tb.cpp', ROOT/'acc/deepseek_r0/tb/run.sh',
        Path(__file__).resolve(),ROOT/'prof/deepseek_command_contract.py']
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}

def record(out):
    before=json.loads((out/'source_before.json').read_text())
    assert before==source_hashes(),'source changed during regression'
    results=[]
    for seed in range(1,9):
        text=(out/f'seed{seed}.out').read_text()
        match=re.fullmatch(r'PASS transfer-control seed (\d+) cases (\d+) cycles (\d+)\n',text)
        assert match and int(match[1])==seed and int(match[2])==len(vectors())+6
        results.append(dict(seed=seed,cases=int(match[2]),cycles=int(match[3])))
    mutants=[]
    for name in ('PAGE','INDEX','CQ','QUIESCE','ADDR32','BOUNDS'):
        text=(out/f'{name}_run.out').read_text();assert text.startswith('FAIL transfer-control ')
        mutants.append(dict(name=name,semantic_failure=text.strip(),exit_code=1))
    assert 'PASS transfer-control epoch wrap rejected' in (out/'wrap_run.out').read_text()
    old=list(csv.DictReader((ROOT/'prof/deepseek_r0_acceptance.csv').open()))
    target=ROOT/'prof/deepseek_transfer_acceptance.csv'
    with target.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['id','area','status','scope'],lineterminator='\n');w.writeheader()
        for i,row in enumerate(old):
            w.writerow(dict(id=row['id'],area=row['area'],status='rtl_control_tested' if i<22 else 'deferred',
              scope='single-slot control + mock byte-operation backend' if i<22 else 'actual DMA/AXI/pipeline/SoC outside this implementation'))
    report=dict(experiment='E48',scope='standalone R0-F transfer control, mock backend; no physical DMA/AXI',
        source_sha256=before,fixture_sha256=hashlib.sha256((out/'vectors.txt').read_bytes()).hexdigest(),
        fixture_count=len(vectors()),direct_cases_per_seed=6,normal_results=results,mutations=mutants,
        epoch_wrap_test=True,strict_lint=True,strict_lint_exceptions=['UNUSEDSIGNAL'],
        mutation_build_only_additional_exception='UNUSEDPARAM',
        acceptance_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        matrix_rejection='capability first; matrix payload validation not implemented',
        bad_descriptor_tag='captured raw tag; software decode failure previously reported0',
        full_quick='separate existing SoC regression; see E48 quick raw log',
        timing_synthesis_board_verified=False,actual_DMA_AXI_verified=False,
        model_numeric_verified=False,production_integration=False)
    (ROOT/'prof/deepseek_transfer_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS source hash stability, metadata and control acceptance22/deferred4',flush=True)

if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='--snapshot':
        Path(sys.argv[2]).write_text(json.dumps(source_hashes(),indent=2)+'\n')
    elif len(sys.argv)>1 and sys.argv[1]=='--record':record(Path(sys.argv[2]))
    else:
        cases=vectors();out=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT/'.scratch/deepseek_transfer_e48/vectors.txt'
        write_vectors(out,cases);print('E48 ABI model fixtures',len(cases),flush=True)
