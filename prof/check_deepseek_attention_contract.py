#!/usr/bin/env python3
"""Native C bit-exact chunk contract checks; no new RTL/model execution."""
import argparse
import csv
import datetime
import hashlib
import json
import math
from pathlib import Path
import random
import re
import struct
import subprocess
import sys

import deepseek_heads as old

ROOT=Path(__file__).resolve().parents[1]
MAGIC=0x41434331
FLAGS=['-std=c11','-ffp-contract=off','-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math']


def digest(b):return hashlib.sha256(b).hexdigest()


def build(out,source,opt='O2',mutation=None):
    flags=FLAGS+['-'+opt]
    if mutation:flags+=['-DMUTATE_'+mutation.upper()]
    exe=out/(Path(source).stem+'_'+opt+('_'+mutation if mutation else ''))
    subprocess.run(['cc',*flags,str(ROOT/source),'-lm','-o',str(exe)],check=True,timeout=60)
    asm=subprocess.check_output(['objdump','-d',str(exe)],text=True)
    if re.search(r'\b(?:v?fmadd\w*|v?fmsub\w*|v?fnmadd\w*|v?fnmsub\w*)\b',asm):
        raise ValueError('unexpected fused MAC')
    return exe


def execute(exe,data,out):
    src=out/'input.bin';dst=out/'output.bin';src.write_bytes(data);dst.unlink(missing_ok=True)
    r=subprocess.run([str(exe),str(src),str(dst)],capture_output=True,timeout=60)
    if r.returncode:return r.returncode,b''
    if not dst.exists():raise ValueError('missing result')
    return 0,dst.read_bytes()


def fixture(h,s,k,pattern='random'):
    rng=random.Random(20261207+h*1000+s)
    # Non-integer, bounded finite values exercise rounding in QK, lane sums and AV.
    q=[rng.uniform(-0.75,0.75) for _ in range(h*512)]
    kv=[rng.uniform(-2,2) for _ in range(s*512)]
    if pattern=='cancel':
        q=[0.0]*(h*512);kv=[0.0]*(s*512)
        kv[0]=1e20;kv[512*512]=-1e20;kv[513*512]=3;kv[514*512]=4
    elif pattern=='max_last':
        q=[0.0]*(h*512)
        for x in range(h):q[x*512]=1
        for i in range(s):kv[i*512]=-4 if i<s-1 else 40
    elif pattern=='uniform':
        q=[0.0]*(h*512)
    return struct.pack('<4I',MAGIC,h,s,k)+struct.pack('<'+'f'*len(q),*q)+struct.pack('<'+'f'*len(kv),*kv)


def compare(data,exes,out,name):
    _,h,s,k=struct.unpack_from('<4I',data)
    reference=None
    for exe in exes:
        rc,value=execute(exe,data,out)
        if rc:raise ValueError(name+': binary exit '+str(rc))
        if len(value)!=h*513*4:raise ValueError(name+': result length')
        floats=struct.unpack('<'+'f'*(len(value)//4),value)
        if not all(math.isfinite(v) for v in floats):raise ValueError('nonfinite output')
        if reference is None:reference=value
        elif reference!=value:raise ValueError(name+': bit mismatch: '+exe.name)
    return dict(name=name,heads=h,rows=s,chunk=k,output_words=h*513,sha256=digest(reference),
                implementations=len(exes),bit_exact=True),reference


def cases():
    rows=[]
    for s in (1,17,64,65,511,512,513,639,640):
        for k in (16,127,512):
            rows.append((64 if s>=511 else 4,s,k,'random'))
    rows += [(64,640,k,'random') for k in (1,3,31,128,511)]
    rows += [(1,640,512,'cancel'),(4,640,127,'max_last'),(4,640,3,'uniform')]
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out',required=True,type=Path)
    p.add_argument('--e33-dump',type=Path,help='optional previously saved E33 4-head/64-row dump; not a fresh RTL run')
    args=p.parse_args();out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    for n in ('complete','metadata.json','results.csv'):(out/n).unlink(missing_ok=True)
    files=['prof/check_deepseek_attention_contract.py','prof/deepseek_attention_contract.h',
           'prof/deepseek_attention_reference.c','prof/deepseek_attention_chunked.c',
           'prof/deepseek_heads_ref.c','prof/deepseek_heads.h','prof/deepseek_heads.py',
           'prof/deepseek_tiles.py','opta/exp2q.h']
    meta=dict(completed=False,host_c_only=True,start_utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
              base_commit=subprocess.check_output(['git','rev-parse','HEAD'],text=True,cwd=ROOT).strip(),
              sources_sha256={f:digest((ROOT/f).read_bytes()) for f in files},flags=FLAGS,
              compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0],
              scale_bits='0x3d8293ee',new_rtl_run=False)
    (out/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n')
    exes=[build(out,s,opt) for s in ('prof/deepseek_attention_reference.c','prof/deepseek_attention_chunked.c') for opt in ('O2','O0')]
    legacy=build(out,'prof/deepseek_heads_ref.c')
    rows=[]
    for h,s,k,pattern in cases():
        name=f'h{h}_s{s}_k{k}_{pattern}'
        row,_=compare(fixture(h,s,k,pattern),exes,out,name);rows.append(row)
        print('PASS '+name,flush=True)
    # Rebuild E33's independent host baseline and bridge the old image layout.
    bridge_value=None;bridge_input=None
    for h in (1,4,16):
        for s in (17,64,65):
            c=old.case(h,h,s)
            image=old.make_image(bytearray(0x1020000),c)
            rc,expected=execute(legacy,image,out)
            if rc:raise ValueError('legacy baseline failed')
            idx=struct.unpack_from('<'+'I'*s,image,old.C['HIDX'])
            data=struct.pack('<4I',MAGIC,h,s,31)+image[old.C['HQDDR']:old.C['HQDDR']+h*512*4]
            data+=b''.join(image[old.C['HKV']+i*2048:old.C['HKV']+(i+1)*2048] for i in idx)
            row,got=compare(data,exes,out,f'e33_h{h}_s{s}')
            if expected!=got:raise ValueError('E33 host bridge mismatch')
            rows.append(row);print('BRIDGE PASS '+row['name'],flush=True)
            if (h,s)==(4,64):bridge_value=got;bridge_input=image
    archived_dump=False
    if args.e33_dump:
        blob=args.e33_dump.read_bytes()
        if len(blob)!=0x220000:raise ValueError('wrong archived E33 dump length')
        # Require matching config, source/query/index data, completion, and guards.
        if blob[old.C['HCFG']:old.C['HCFG']+20]!=bridge_input[old.C['HCFG']:old.C['HCFG']+20]:raise ValueError('archived config mismatch')
        for a,n in [(old.C['HKV'],256*2048),(old.C['HQDDR'],4*2048),(old.C['HIDX'],64*4)]:
            if blob[a:a+n]!=bridge_input[a:a+n]:raise ValueError('archived input mismatch')
        mark=struct.unpack_from('<16I',blob,old.C['HRES'])
        if mark[0]!=0x600d600d or mark[-1]:raise ValueError('archived completion mismatch')
        for name,a in old.guards(old.case(4,4,64)).items():
            if blob[a:a+len(old.SENT)]!=old.SENT:raise ValueError('archived guard mismatch: '+name)
        got=blob[old.C['HOUT']:old.C['HOUT']+4*2048]+blob[old.C['HSUMOUT']:old.C['HSUMOUT']+16]
        if got!=bridge_value:raise ValueError('archived E33 output mismatch')
        archived_dump=True;meta['archived_e33_dump_sha256']=digest(blob)
        print('ARCHIVED E33 DUMP PASS: h4/s64; comparison only, no new RTL execution',flush=True)
    faults=[('max',fixture(4,640,127,'max_last')),('sum',fixture(4,640,127)),
            ('lane',fixture(4,640,127)),('av',fixture(1,640,512,'cancel')),
            ('merge',fixture(1,640,512,'cancel')),('normalize',fixture(4,640,127)),
            ('scale',fixture(4,640,127)),('state',fixture(4,640,127)),('guard',fixture(4,640,127))]
    for fault,data in faults:
        exe=build(out,'prof/deepseek_attention_chunked.c',mutation=fault)
        rc,expected=execute(exes[0],data,out)
        if rc:raise ValueError('fault reference failed')
        rc,bad=execute(exe,data,out)
        if fault in ('state','guard'):
            if rc!=3:raise ValueError('resume cursor corruption not rejected')
        elif rc!=0 or bad==expected:raise ValueError('fault not detected by expected bit mismatch: '+fault)
        print('MUTATION DETECTED: '+fault+(' (state exit3)' if fault in ('state','guard') else ' (bit mismatch)'),flush=True)
    # Out-of-range and malformed fixtures must be rejected by both implementations.
    base=bytearray(fixture(1,17,16));bad_inputs=[]
    for offset,value in [(0,0),(4,0),(4,65),(8,0),(8,641),(12,0),(12,513)]:
        b=bytearray(base);struct.pack_into('<I',b,offset,value);bad_inputs.append(bytes(b))
    bad_inputs.extend([bytes(base[:-1]),bytes(base)+b'x'])
    b=bytearray(base);struct.pack_into('<I',b,16,0x7fc00000);bad_inputs.append(bytes(b))
    for data in bad_inputs:
        for exe in (exes[0],exes[2]):
            if execute(exe,data,out)[0]!=2:raise ValueError('invalid input accepted')
    with (out/'results.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    meta.update(completed=True,normal_cases=35,legacy_host_bridges=9,archived_dump_bridge=archived_dump,
                source_faults_detected=9,invalid_inputs_rejected=len(bad_inputs),
                binary_sha256={e.name:digest(e.read_bytes()) for e in exes+[legacy]})
    (out/'metadata.json').write_text(json.dumps(meta,indent=2)+'\n');(out/'complete').write_text('44 PASS\n')
    print('COMPLETE normal35 + host bridges9; mutations9; invalid inputs10; host C only',flush=True)
    return 0


if __name__=='__main__':raise SystemExit(main())
