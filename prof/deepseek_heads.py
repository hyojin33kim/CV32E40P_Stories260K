#!/usr/bin/env python3
"""Shared-KV QK -> VFU softmax2 -> CPU AV -> VFU divide -> DDR output.

Synthetic FP32 component workload in P2's 128 KiB SRAM. No upstream model,
RoPE, SWA, attention sink, FP8/FP4, DMA, or overlap is implemented here.
"""
import argparse
import csv
import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import random
import re
import struct
import subprocess
import sys
import time

import numpy as np
import deepseek_tiles as tiles

ROOT=Path(__file__).resolve().parents[1]
HEADER=Path(__file__).with_suffix('.h').read_text()
C={k:int(v,0) for k,v in re.findall(r'^#define (\w+) (0x[0-9a-fA-F]+|[0-9]+)u$',HEADER,re.M)}
K=float.fromhex(re.search(r'^#define K512 (\S+)f$',HEADER,re.M).group(1))
assert struct.pack('<f',K)==struct.pack('<f',math.log2(math.e)/math.sqrt(512))
assert sys.byteorder=='little'
N,STEP,STRIDE=C['HN'],C['HT'],C['HSSTRIDE']
SENT=struct.pack('<8I',*([0xdeadbeef]*8))
FIELDS=['marker','firmware_cycles','query_cycles','pack_cycles','qk_cycles','softmax_cycles','av_cycles',
        'score_write_cycles','score_read_cycles','normalize_cycles','output_cycles',
        'gemv_engine_cycles','vfu_engine_cycles','gemv_calls','vfu_calls','errors']


def case(h,g,d=65,packed=True,spill=False):
    return dict(name=f'h{h}_g{g}_d{d}_{"pack" if packed else "direct"}_{"spill" if spill else "resident"}',
                heads=h,group=g,rows=d,packed=packed,spill=spill)


def cases():
    return [case(1,1,packed=False),case(1,1),case(4,1,packed=False),case(4,4),case(4,4,spill=True),
            case(16,4),case(16,16),case(16,16,spill=True),case(4,4,d=64)]


PILOT=case(1,1,d=17,spill=True)


def guards(c):
    h,g,d=c['heads'],c['group'],c['rows']
    return dict(pack=C['HPACK']+STEP*N*4,query=C['HQ']+g*N*4,acc=C['HACC']+g*N*4,
                score=C['HSCORE']+g*STRIDE*4,sum=C['HSUM']+g*4,index=C['HIDX']+d*4,
                output=C['HOUT']+h*N*4,sumout=C['HSUMOUT']+h*4,spill=C['HSPILL']+h*d*4)


def make_image(base,c):
    h,g,d=c['heads'],c['group'],c['rows']
    if not (1<=h<=16 and 1<=g<=16 and h%g==0 and 1<=d<=65):
        raise ValueError('head/group/row limits')
    if not c['packed'] and g!=1:
        raise ValueError('direct control is head-major/group 1')
    m=bytearray(base)
    rr=np.arange(256,dtype=np.int64)[:,None];jj=np.arange(N,dtype=np.int64)[None,:]
    kv=((rr*31+jj*17+rr*jj%23)%255-127).astype(np.float32)/np.float32(32)
    hh=np.arange(h,dtype=np.int64)[:,None]
    q=((jj*7+hh*11+hh*jj%29+3)%31-15).astype(np.float32)/np.float32(32)
    m[C['HKV']:C['HKV']+kv.size*4]=kv.astype('<f4').tobytes()
    m[C['HQDDR']:C['HQDDR']+q.size*4]=q.astype('<f4').tobytes()
    idx=sorted(random.Random(17).sample(range(256),d))
    m[C['HIDX']:C['HIDX']+4*d]=struct.pack('<'+'I'*d,*idx)
    struct.pack_into('<5I',m,C['HCFG'],h,d,g,int(c['packed']),int(c['spill']))
    for name,a in guards(c).items():
        if name in ('pack','query','acc','score','sum','index'):
            assert 0x200000<=a<a+len(SENT)<=0x21a000
        else:assert a+len(SENT)<0x200000
        m[a:a+len(SENT)]=SENT
    return m


def build(out,mutation):
    out.mkdir(parents=True,exist_ok=True)
    flags='-O2 -ffp-contract=off'
    if mutation:flags+=' -DMUTATE_'+mutation.upper()
    env=dict(os.environ,SRC='prof/deepseek_heads.c',LDS='prof/deepseek_heads.ld',OUT=str(out/'fw'),CFLAGS_EXTRA=flags)
    p=subprocess.run([str(ROOT/'build.sh')],cwd=ROOT,env=env,capture_output=True,text=True,timeout=60)
    if p.returncode:raise RuntimeError('firmware compile failed: '+p.stderr[-1000:])
    dis=(out/'fw.dis').read_text()
    if re.search(r'\b(?:fmadd|fmsub|fnmadd|fnmsub)\.s\b',dis):raise ValueError('unexpected fused MAC')
    return tiles.load_elf(out/'fw.elf')


def parse_counters(text):
    result={}
    for line in text.splitlines():
        if line.startswith(('DONE ','PERF ')):
            for k,v in re.findall(r'(\w+)=(0x[0-9a-fA-F]+|\d+(?:\.\d+)?)',line):
                result[k]=float(v) if '.' in v else int(v,16 if v.startswith('0x') else 10)
    need=['status','bad','wr_bad','lines','r_beats','wr_axi','ar','gemv_busy','vfu_busy']
    if any(k not in result for k in need):raise ValueError('missing counters')
    if result['status']!=1 or result['bad'] or result['wr_bad']:raise ValueError('AXI or DONE error')
    return result


def evaluate(c,dump,expected,stdout):
    if len(dump)!=0x220000:raise ValueError('short dump')
    fields=dict(zip(FIELDS,struct.unpack_from('<16I',dump,C['HRES'])))
    if fields['marker']!=0x600d600d or fields['errors']:raise ValueError('completion or accelerator error')
    for name,a in guards(c).items():
        if dump[a:a+len(SENT)]!=SENT:raise ValueError('SRAM guard mismatch: '+name)
    h,g,d=c['heads'],c['group'],c['rows'];groups=h//g
    actual=dump[C['HOUT']:C['HOUT']+h*N*4]+dump[C['HSUMOUT']:C['HSUMOUT']+h*4]
    if actual!=expected:raise ValueError('reference mismatch: output or SUM bits')
    values=np.frombuffer(expected,dtype='<f4')
    if not np.isfinite(values).all() or not np.any(values[:h*N]):raise ValueError('invalid reference values')
    if h>1 and np.array_equal(values[:N],values[N:2*N]):raise ValueError('queries are not observably distinct')
    count=parse_counters(stdout)
    gemv_calls=h*((d+STEP-1)//STEP if c['packed'] else d)
    if (fields['gemv_calls']!=gemv_calls or fields['vfu_calls']!=2*h or
        fields['gemv_engine_cycles']!=count['gemv_busy'] or fields['vfu_engine_cycles']!=count['vfu_busy']):
        raise ValueError('command or busy counts differ')
    kv_words=(2*groups if c['packed'] else h)*d*N
    spill_words=h*d if c['spill'] else 0
    cpu_words=h*N+kv_words+spill_words+groups*(1+int(c['spill']))
    lines=0 if c['packed'] else h*d*N//4
    writes=h*(N+1)+spill_words
    if count['lines']!=lines or count['r_beats']!=cpu_words+lines or count['wr_axi']!=writes:
        raise ValueError(f'traffic mismatch: lines {count["lines"]}/{lines}, R {count["r_beats"]}/{cpu_words+lines}, W {count["wr_axi"]}/{writes}')
    phase=sum(fields[k] for k in FIELDS[2:11])
    if phase>fields['firmware_cycles']:raise ValueError('phase timers overlap')
    return dict(**c,**fields,**count,query_useful_bytes=h*N*4,kv_cpu_useful_bytes=kv_words*4,
                score_spill_useful_bytes=spill_words*4,output_useful_bytes=h*(N+1)*4,
                axi_read_bytes=count['r_beats']*16,axi_write_bytes=count['wr_axi']*16,
                other_cycles=fields['firmware_cycles']-phase)


def run_one(c,base,ref,sim,out):
    image=out/'image.bin';dump=out/'dump.bin';gold=out/'reference.bin'
    image.write_bytes(make_image(base,c));dump.unlink(missing_ok=True);gold.unlink(missing_ok=True)
    subprocess.run([str(ref),str(image),str(gold)],check=True,timeout=30)
    env=dict(os.environ,SIM_WIN='0x200000',SIM_SRAM='0x20000',SIM_DDR_LAT='40',SIM_DDR_BW='12.8',
             SIM_DDR_OUT='8',SIM_ROWBANK='0',SIM_DDR_WLAT='20')
    r=subprocess.run([str(sim),str(image),str(dump),'250000000'],cwd=ROOT,env=env,
                     capture_output=True,text=True,timeout=1800)
    (out/(c['name']+'.log')).write_text(r.stdout+r.stderr)
    if r.returncode or not dump.exists():raise ValueError('simulator failure or missing dump')
    return evaluate(c,dump.read_bytes(),gold.read_bytes(),r.stdout)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sim',required=True,type=Path);p.add_argument('--out',required=True,type=Path)
    p.add_argument('--pilot',action='store_true',help='one 17-row complete pipeline case only')
    args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    (out/'runner.pid').write_text(str(os.getpid())+'\n')
    for name in ['complete','metadata.json','results.csv','results.json']:(out/name).unlink(missing_ok=True)
    tiles.configure_layout(True);sim=args.sim.resolve();params=tiles.verified_build_parameters(sim,True)
    files=['prof/deepseek_heads.py','prof/deepseek_heads.c','prof/deepseek_heads_ref.c','prof/deepseek_heads.h',
           'prof/deepseek_heads.ld','prof/deepseek_tiles.py','opta/exp2q.h','acc/gemv_acc.sv','acc/vfu.sv','sim_axi_ddr.cpp']
    meta=dict(completed=False,start=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
              sources_sha256={f:hashlib.sha256((ROOT/f).read_bytes()).hexdigest() for f in files},
              simulator_sha256=hashlib.sha256(sim.read_bytes()).hexdigest(),verified_build_parameters=params,
              K512_bits=hex(struct.unpack('<I',struct.pack('<f',K))[0]),synthetic=True,
              ddr='LAT40 BW12.8 OUT8 WLAT20, no row/bank/cache',av='CPU sequential fp32, no FMA',overlap=False)
    (out/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
    ref=out/'host_reference'
    subprocess.run(['cc','-O2','-ffp-contract=off','-fno-tree-vectorize','-std=c11',str(ROOT/'prof/deepseek_heads_ref.c'),'-o',str(ref)],check=True,timeout=60)
    base=build(out/'normal',None)
    start=time.monotonic()
    try:
        row=run_one(PILOT,base,ref,sim,out/'normal')
        print(f'PILOT PASS: full pipeline, host bit-exact, cycles={row["firmware_cycles"]}',flush=True)
        if args.pilot:
            rows=[row]
        else:
            for mutation,diagnostic in [('kv','reference mismatch'),('head','reference mismatch'),('scale','reference mismatch'),('spill','reference mismatch'),('guard','SRAM guard mismatch')]:
                work=out/('mutation_'+mutation);badbase=build(work,mutation)
                try:run_one(PILOT,badbase,ref,sim,work)
                except ValueError as e:
                    if diagnostic not in str(e):raise
                    print('MUTATION DETECTED: '+mutation+': '+str(e),flush=True)
                else:raise ValueError('mutation not detected: '+mutation)
            rows=[]
            for c in cases():
                row=run_one(c,base,ref,sim,out/'normal');rows.append(row)
                (out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
                print(f'PASS {c["name"]} fw={row["firmware_cycles"]} pack={row["pack_cycles"]} AV={row["av_cycles"]} '
                      f'R_B={row["axi_read_bytes"]} W_B={row["axi_write_bytes"]}',flush=True)
        (out/'results.json').write_text(json.dumps(rows,indent=2)+'\n')
        with (out/'results.csv').open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        meta.update(completed=True,cases=len(rows),mutations=0 if args.pilot else 5,elapsed_seconds=time.monotonic()-start)
        (out/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
        (out/'complete').write_text(f'{len(rows)} PASS\n')
        print(f'COMPLETE {len(rows)} cases; elapsed {meta["elapsed_seconds"]:.1f}s; synthetic full pipeline only',flush=True)
        return 0
    except ValueError as e:
        meta['failure']=str(e);(out/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
        print('FAIL: '+str(e),flush=True);return 1


if __name__=='__main__':raise SystemExit(main())
