#!/usr/bin/env python3
"""E80 attention fixture: E40 scalar algorithm, existing fdlibm exp candidate.
No host-libm/GPU numerical-policy equivalence is assumed.
"""
import argparse,ctypes as ct,json,random,subprocess,math
from pathlib import Path
import check_deepseek_numeric_ref as nr
ROOT=Path(__file__).resolve().parents[1]

def build(out):
    source=(ROOT/'vfu/ref/sf_exp.c').read_text()
    source=source.replace('#include "fdlibm.h"','').replace('#include "math_config.h"','')
    source=source.replace('(k << 23)','((uint32_t)k << 23)').replace('((k + 100) << 23)','((uint32_t)(k + 100) << 23)')
    prefix='''#include <stdint.h>
#include <string.h>
#include <math.h>
#define __OBSOLETE_MATH_FLOAT 1
#define _MATH_ALIAS_f_f(x)
#define FLT_UWORD_IS_NAN(x) ((x)>0x7f800000u)
#define FLT_UWORD_IS_INFINITE(x) ((x)==0x7f800000u)
#define FLT_UWORD_LOG_MAX 0x42b17217
#define FLT_UWORD_LOG_MIN 0x42cff1b5
static uint32_t port_bits(float v){uint32_t u;memcpy(&u,&v,4);return u;}
static float port_float(uint32_t u){float v;memcpy(&v,&u,4);return v;}
#define GET_FLOAT_WORD(u,v) ((u)=port_bits(v))
#define SET_FLOAT_WORD(v,u) ((v)=port_float(u))
static float __math_oflowf(int x){(void)x;return INFINITY;}
static float __math_uflowf(int x){(void)x;return 0;}
#define expf ds_fd_exp
'''
    (out/'fdlibm_portable.c').write_text(prefix+source)
    (out/'attention_candidate.c').write_text('#include <math.h>\nfloat ds_fd_exp(float);\n#define expf ds_fd_exp\n#include "'+str(ROOT/'prof/deepseek_numeric_ref.c')+'"\n')
    libs=[]
    for opt in ('O0','O2'):
        p=out/(opt+'.so')
        subprocess.run(['cc','-'+opt,'-std=c11','-ffp-contract=off','-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math','-shared','-fPIC',
            str(out/'attention_candidate.c'),str(out/'fdlibm_portable.c'),'-lm','-o',str(p)],check=True)
        libs.append(nr.load(p))
    return libs

def prepare(out):
    out.mkdir(parents=True,exist_ok=True);libs=build(out);host=nr.load(nr.build(out,'O2'))
    rng=random.Random(80064);cases=[]
    for count in (0,1,63,64,65,127,128,511,512,513,640):
        d=8;rows=max(1,count)
        q=[nr.bf(rng.uniform(-2,2)) for _ in range(d)]
        kv=[nr.bf(rng.uniform(-2,2)) for _ in range(rows*d)]
        idx=[-1 if i%11==3 else (i*7)%rows for i in range(count)]
        cases.append((q,kv,idx,[float(count%5-2)],1,rows,d,False))
    for d,count in ((1,65),(16,65),(64,65),(512,65),(512,640)):
        rows=count;q=[nr.bf((j%9-4)/8) for j in range(d)]
        kv=[nr.bf((r%17+j%7-11)/16) for r in range(rows) for j in range(d)]
        cases.append((q,kv,list(range(count)),[1.5],1,rows,d,False))
    cases += [([nr.bf(2.)]*8,[nr.bf(-1. if i<64 else 2.) for i in range(65) for _ in range(8)],list(range(65)),[0.],1,65,8,False),
        ([nr.bf(1.)]*8,[nr.bf(1.)]*65*8,[-1]*65,[0.],1,65,8,False)]
    for sink in (-104.,-90.,80.):
        cases.append(([nr.bf(0.)]*8,[nr.bf(0.5)]*8,[0],[sink],1,1,8,False))
    results=[];hostbad=pybad=0;maxden=0.
    for c in cases:
        r=[nr.attention_call(lib,c) for lib in libs];assert r[0]==r[1] and r[0][0]==0
        h=nr.attention_call(host,c);p,pd=nr.attention_ref(*c)
        hostbad+=sum(a!=b for a,b in zip(h[1],r[0][1]));pybad+=sum(a!=b for a,b in zip(p,r[0][1]))
        for a,b in zip(h[2],r[0][2]):
            av,bv=nr.val(a),nr.val(b)
            if math.isfinite(av) and math.isfinite(bv):maxden=max(maxden,abs(av-bv)/max(abs(av),1e-30))
        results.append((r[0][1],r[0][2][0]))
    with (out/'attention.txt').open('w') as f:
        f.write(str(len(cases))+'\n')
        for c,(result,den) in zip(cases,results):
            q,kv,idx,sink,_,rows,d,_=c
            scale=nr.bits(nr.f32(1/nr.f32(math.sqrt(d))))
            vals=[d,rows,len(idx),scale,nr.bits(sink[0])]+q+kv+[x&0xffffffff for x in idx]+result+[den]
            f.write(' '.join(map(str,vals))+'\n')
    meta=dict(cases=len(cases),bf16_outputs=sum(c[6] for c in cases),host_bf16_mismatches=hostbad,
        python_bf16_mismatches=pybad,host_den_max_relative_error=maxden,policy='online64_fdlibm_candidate_not_GPU',
        exp_source='vfu/ref/sf_exp.c',max_dim=512,max_count=640)
    (out/'attention_meta.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('PASS attention C O0/O2 and independent host/Python comparison',json.dumps(meta,sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',type=Path,required=True);prepare(p.parse_args().prepare.resolve())
