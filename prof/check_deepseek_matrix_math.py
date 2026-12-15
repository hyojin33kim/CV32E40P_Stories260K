#!/usr/bin/env python3
"""Fixtures for actual E72-candidate arithmetic RTL, C O0/O2 + Fraction oracle.
No GPU golden, policy adoption, model accuracy or timing claim.
"""
import argparse
import ctypes as ct
import hashlib
import json
from pathlib import Path
import random
import subprocess

import check_deepseek_numeric_ref as nr
import check_deepseek_matrix_formats as mf
import deepseek_fp8_mapping as fp

ROOT=Path(__file__).resolve().parents[1]
LUT=[0,48,56,60,64,68,72,76,128,176,184,188,192,196,200,204]

def snapshot():
    files=[ROOT/p for p in ('prof/check_deepseek_matrix_math.py',
        'prof/deepseek_matrix_formats.c','prof/deepseek_fp8_ref.c',
        'prof/deepseek_numeric_ref.c','prof/check_deepseek_numeric_ref.py',
        'prof/deepseek_fp8_mapping.py','prof/check_deepseek_matrix_formats.py')]
    files+=list((ROOT/'acc/deepseek_r0').glob('*.sv'))
    files+=list((ROOT/'acc/deepseek_r1').glob('*.sv'))
    files+=list((ROOT/'acc/deepseek_r1/tb_math').glob('*'))
    files+=[ROOT/'acc/deepseek_r1/tb_control/sources.txt']
    for line in (ROOT/'acc/deepseek_r1/tb_math/sources.txt').read_text().splitlines():
        if not line.startswith('+'):files.append(ROOT/line)
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(set(files)) if p.is_file()}

def record(out):
    before=json.loads((out/'source_hashes.json').read_text())
    assert before==snapshot(),'source changed during verification'
    fixture=json.loads((out/'fixtures.json').read_text())
    unit=(out/'unit.out').read_text().strip()
    assert unit.startswith('PASS arithmetic RTL cases=279 rows=4234 stop_phases=48 invalid=8 ')
    joint=[(out/f'joint_{seed}.out').read_text().strip() for seed in (1,2,3,4)]
    assert all(s.startswith(f'PASS real arithmetic integration seed={seed} cases=32 tiles=32 ')
               for seed,s in zip((1,2,3,4),joint))
    mutations={name:(out/f'mut_{name}.out').read_text().strip()
        for name in ('ROUND','WEIGHT_SCALE','XSCALE','CLEAR','EARLY_BF16','STOP','PACKET','HOLD','PADDING')}
    assert all(s.startswith('FAIL arithmetic RTL ') for s in mutations.values())
    result=dict(experiment='E78',policy='E72_SERIAL_FP32_K32_V1_CANDIDATE',
        upstream_gpu_verified=False,R02_closed=False,production_soc_integrated=False,
        synthesis_timing_verified=False,fixture=fixture,unit=unit,joint=joint,
        mutations=mutations,source_hashes=before,
        verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0])
    (ROOT/'prof/deepseek_matrix_math_run.json').write_text(json.dumps(result,indent=2)+'\n')
    print(f'PASS source hashes unchanged={len(before)}; evidence recorded; R02 open')

def prepare(out):
    out.mkdir(parents=True,exist_ok=True)
    # A failed attempt must never leave a previous success artifact looking new.
    (ROOT/'prof/deepseek_matrix_math_run.json').unlink(missing_ok=True)
    (out/'source_hashes.json').write_text(json.dumps(snapshot(),indent=2)+'\n')
    libs=[]
    for opt in ('O0','O2'):
        path=out/(opt+'.so')
        subprocess.run(['cc','-'+opt,'-std=c11','-ffp-contract=off',
            '-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math',
            '-shared','-fPIC',str(ROOT/'prof/deepseek_matrix_formats.c'),'-lm','-o',str(path)],check=True)
        lib=nr.load(path)
        lib.mf_dot.argtypes=[nr.U32,ct.c_void_p,ct.c_void_p,ct.POINTER(nr.U8),ct.POINTER(nr.U8),nr.U32,nr.U32,nr.U32,ct.POINTER(nr.U32),ct.POINTER(nr.U32)]
        lib.mf_dot.restype=ct.c_int;libs.append(lib)
    rng=random.Random(81401); cases=[]
    def case(label,rows,k,x,w,sa,sw,seeds=None,final=1):
        seeds=seeds or [0]*rows
        expected=[];bf=[]
        for r in range(rows):
            packed=bytes(w[r][i]|w[r][i+1]<<4 for i in range(0,k,2))
            c=[mf.c_dot(lib,0,bytes(x),packed,sa,sw[r],k,seeds[r]) for lib in libs]
            assert c[0][0]==c[1][0]==0 and fp.equal_fp32(c[0][1],c[1][1])
            total=seeds[r]
            for b in range(0,k,32):
                raw=0
                for j in range(b,b+32):
                    product=fp.op(nr.ref_decode(8,x[j]),nr.ref_decode(4,w[r][j]),True)
                    raw=fp.op(raw,product)
                scaled=fp.op(raw,nr.ref_decode(80,sa[b//32]),True)
                scaled=fp.op(scaled,nr.ref_decode(80,sw[r][b//32]),True)
                total=fp.op(total,scaled)
            assert fp.equal_fp32(total,c[0][1]),(label,r,hex(total),c)
            rounded=nr.ref_encode(16,total)[1]
            assert rounded==c[0][2] or ((rounded&0x7fff)>0x7f80 and (c[0][2]&0x7fff)>0x7f80)
            expected.append(total);bf.append(rounded if final else 0)
        cases.append(dict(label=label,rows=rows,k=k,final=final,seeds=seeds,x=x,sa=sa,
            w=[[LUT[c] for c in row] for row in w],sw=sw,expected=expected,bf=bf))
    # Every finite E4M3 activation times every signed E2M1 value (including ±0).
    for a in range(256):
        if a&127==127:continue
        case('product_'+str(a),16,32,[a]+[0]*31,[[r]*32 for r in range(16)],
             [127],[[127] for _ in range(16)])
    for k in range(32,513,32):
        rows=1+(k//32)%16
        case('tail_'+str(k),rows,k,[rng.choice([c for c in range(256) if c&127!=127]) for _ in range(k)],
             [[rng.randrange(16) for _ in range(k)] for _ in range(rows)],
             [rng.randrange(116,138) for _ in range(k//32)],
             [[rng.randrange(116,138) for _ in range(k//32)] for _ in range(rows)],
             [nr.bits(rng.uniform(-10,10)) for _ in range(rows)],k//32%2)
    for sa,sw in ((0,254),(1,253),(254,0),(254,254),(0,0),(127,127)):
        weights=[[(j+r)%16 for j in range(64)] for r in range(4)]
        activation=[1,129,126,254]*16
        if sa==sw==254:
            # Opposite overflowed K32 contributions must produce NaN, which
            # the CPU candidate compares by classification, not payload/sign.
            weights[0]=[7]*32+[15]*32
            activation=[0x38]*64
        case('scale_'+str(sa)+'_'+str(sw),4,64,activation,
             weights,
             [sa,sa],[[sw,sw] for _ in range(4)])
    case('bf16_ties',8,32,[0]*32,[[0]*32 for _ in range(8)],[127],[[127] for _ in range(8)],
         [0x3f808000,0x3f818000,0xbf808000,0xbf818000,0x7f7fffff,0x007fffff,0x00008000,0x00018000])
    case('ftz_rescale',1,32,[1]+[0]*31,[[2]*32],[0],[[254]])
    # This seed distinguishes preserving FP32 K32/K512 partial from early BF16.
    case('partial_precision',1,64,[0x38]*64,[[2]*64],[127,127],[[127,127]],[0x3f800001],0)
    with (out/'fixtures.txt').open('w') as f:
        f.write(str(len(cases))+'\n')
        for c in cases:
            values=[c['rows'],c['k'],c['final']]+c['seeds']+c['x']+c['sa']
            values+=sum(c['w'],[])+sum(c['sw'],[])+c['expected']+c['bf']
            f.write(' '.join(map(str,values))+'\n')
    (out/'fixtures.json').write_text(json.dumps(dict(cases=len(cases),rows=sum(c['rows'] for c in cases),
        products=254*16,labels=[c['label'] for c in cases],policy='E72_CPU_candidate_not_GPU'),indent=2)+'\n')
    print(f"PASS C O0/O2 + independent Fraction: cases={len(cases)} rows={sum(c['rows'] for c in cases)} exhaustive_products={254*16}")

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--prepare',type=Path);g.add_argument('--record',type=Path)
    a=p.parse_args()
    if a.prepare:prepare(a.prepare.resolve())
    else:record(a.record.resolve())
