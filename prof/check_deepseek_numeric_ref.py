#!/usr/bin/env python3
"""Native candidate numeric policy versus independent enumerated/rational formats.
No upstream module is imported. GPU cast/GEMM/exp lowering remains unverified.
"""
import argparse
from bisect import bisect_left
import ctypes as ct
from fractions import Fraction
import hashlib
import json
import math
from pathlib import Path
import random
import re
import struct
import subprocess

ROOT=Path(__file__).resolve().parents[1]
U8=ct.c_uint8;U16=ct.c_uint16;U32=ct.c_uint32;I32=ct.c_int32;F32=ct.c_float


def bits(x):
    try:return struct.unpack('<I',struct.pack('<f',x))[0]
    except OverflowError:return 0x7f800000 if x>0 else 0xff800000

def val(u):return struct.unpack('<f',struct.pack('<I',u))[0]
def f32(x):return val(bits(x))


def finite_value(fmt,c):
    if fmt==4:
        e,m=c>>1,c&1
        return Fraction(m,2) if not e else Fraction(2+m)*Fraction(2)**(e-2)
    if fmt==8:
        e,m=c>>3,c&7
        return Fraction(m,512) if not e else Fraction(8+m)*Fraction(2)**(e-10)
    e,m=c>>7,c&127
    return Fraction(m)*Fraction(2)**(-133) if not e else Fraction(128+m)*Fraction(2)**(e-134)


TABLE={fmt:[finite_value(fmt,c) for c in range(n)] for fmt,n in ((4,8),(8,127),(16,32640))}
# BF16 overflow is rounded against a virtual next endpoint, represented as infinity.
TABLE[16].append(Fraction(2)**128)
FLOATS={fmt:list(map(float,t)) for fmt,t in TABLE.items()}


def ref_decode(fmt,c):
    if fmt==16:return c<<16
    if fmt==80:return bits(math.ldexp(1,c-127)) if c<255 else 0x7fc00000
    sign=(c>>(3 if fmt==4 else 7))<<31;mag=c& (7 if fmt==4 else 127)
    if fmt==8 and mag==127:return sign|0x7fc00000
    return bits(float(TABLE[fmt][mag]))|sign


def ref_encode(fmt,u):
    x=val(u);sign=u>>31;mag=u&0x7fffffff
    if fmt==16 and math.isnan(x):return 0,(u>>16)|64
    if fmt==80:
        if not math.isfinite(x) or x<=0:return 1,0
        a,e=math.frexp(x)
        if a!=.5 or not -127<=e-1<=127:return 1,0
        return 0,e-1+127
    if fmt==4 and math.isnan(x):return 1,0
    if fmt==8 and math.isnan(x):return 0,(sign<<7)|127
    shift={4:3,8:7,16:15}[fmt]
    if math.isinf(x):return 0,(sign<<shift)|{4:7,8:126,16:32640}[fmt]
    x=abs(x)
    p=bisect_left(FLOATS[fmt],x)
    if p==0:code=0
    elif p>=len(TABLE[fmt]):code=len(TABLE[fmt])-1
    else:
        exact=Fraction.from_float(x)
        candidates=(p-1,p)
        code=min(candidates,key=lambda c:(abs(TABLE[fmt][c]-exact),c&1))
    return 0,(sign<<shift)|code


def bf(x):return ref_encode(16,bits(x))[1]
def bval(x):return val(x<<16)


def load(path):
    lib=ct.CDLL(str(path));lib.nr_init.restype=ct.c_int
    assert lib.nr_init()==0
    lib.nr_decode.argtypes=[U32,U32];lib.nr_decode.restype=U32
    lib.nr_encode.argtypes=[U32,U32,ct.POINTER(U32)];lib.nr_encode.restype=ct.c_int
    lib.nr_quant.argtypes=[ct.POINTER(U16),U32,U32,ct.POINTER(U8),ct.POINTER(U8),ct.POINTER(U16)];lib.nr_quant.restype=ct.c_int
    lib.nr_pack4.argtypes=[ct.POINTER(U8),U32,ct.POINTER(U8)];lib.nr_pack4.restype=ct.c_int
    lib.nr_dot.argtypes=[ct.POINTER(U8)]*4+[U32,ct.POINTER(U16)];lib.nr_dot.restype=ct.c_int
    lib.nr_attention.argtypes=[ct.POINTER(U16),ct.POINTER(U16),ct.POINTER(I32),ct.POINTER(F32),U32,U32,U32,U32,ct.POINTER(U16),ct.POINTER(F32)]
    lib.nr_attention.restype=ct.c_int
    return lib


def build(out,opt='O2',mutation=None):
    path=out/('numeric_'+opt+('_'+mutation if mutation else '')+'.so')
    flags=['-'+opt,'-std=c11','-ffp-contract=off','-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math','-shared','-fPIC']
    if mutation:flags+=['-DMUTATE_'+mutation]
    subprocess.run(['cc',*flags,str(ROOT/'prof/deepseek_numeric_ref.c'),'-lm','-o',str(path)],check=True)
    asm=subprocess.check_output(['objdump','-d',str(path)],text=True)
    assert not re.search(r'\b(?:v?fmadd\w*|v?fmsub\w*|v?fnmadd\w*|v?fnmsub\w*)\b',asm)
    return path


def enc(lib,fmt,u):
    out=U32();rc=lib.nr_encode(fmt,u,ct.byref(out));return rc,out.value


def primitive_checks(lib):
    count=0
    for fmt,n in ((4,16),(8,256),(80,256),(16,65536)):
        for c in range(n):
            assert lib.nr_decode(fmt,c)==ref_decode(fmt,c),('decode',fmt,c)
            count+=1
    vectors={4:{0,0x80000000},8:{0,0x80000000},16:{0,0x80000000},80:{0,0x80000000}}
    for fmt in (4,8,16):
        vals=TABLE[fmt]
        for a,b in zip(vals,vals[1:]):
            u=bits(float((a+b)/2))
            for v in (u-1,u,u+1):
                if v>=0:
                    vectors[fmt].add(v);vectors[fmt].add(v|0x80000000)
        for c in range(16 if fmt==4 else 256 if fmt==8 else 65536):vectors[fmt].add(ref_decode(fmt,c))
        vectors[fmt].update((0x7f800000,0xff800000,0x7fc00000,0xff800001,0x7fffffff,0x00000001,0x80000001,0x7f7fffff))
    vectors[80].update(ref_decode(80,c) for c in range(256));vectors[80].update((bits(3),bits(-1),bits(.75),0x7f800000))
    for fmt,values in vectors.items():
        for u in values:
            actual=enc(lib,fmt,u);expected=ref_encode(fmt,u)
            assert actual[0]==expected[0] and (actual[0] or actual[1]==expected[1]),('encode',fmt,hex(u),actual,expected)
            count+=1
    codes=[c for byte in range(256) for c in (byte&15,byte>>4)]
    packed=(U8*258)(*([0xa5]*258));dest=ct.cast(ct.byref(packed,1),ct.POINTER(U8))
    assert lib.nr_pack4((U8*len(codes))(*codes),len(codes),dest)==0
    assert bytes(packed)[1:-1]==bytes(range(256)) and packed[0]==packed[-1]==0xa5
    return count,len(codes)//2


def quant_ref(x,mode):
    group=16 if mode==2 else 32;fmt=8 if mode==0 else 4
    codes=[];scales=[];dequant=[]
    for base in range(0,len(x),group):
        a=max(abs(bval(v)) for v in x[base:base+group])
        if mode==2:
            a=max(a,6*2.0**-9);sc=ref_encode(8,bits(f32(a/6)))[1];s=val(ref_decode(8,sc))
        else:
            floor=f32(1e-4) if mode==0 else 6*2.0**-126
            y=f32(max(a,floor)*f32(1/448 if mode==0 else 1/6))
            mant,ex=math.frexp(y);e=ex-1 if mant==.5 else ex;sc=e+127;s=2.0**e
        scales.append(sc)
        for v in x[base:base+group]:
            y=f32(bval(v)/s);y=max(-448 if mode==0 else -6,min(448 if mode==0 else 6,y))
            code=ref_encode(fmt,bits(y))[1];codes.append(code)
            dequant.append(bf(f32(val(ref_decode(fmt,code))*s)))
    return codes,scales,dequant


def quant_call(lib,x,mode):
    n=len(x);g=16 if mode==2 else 32
    c=(U8*(n+2))(*([0xa5]*(n+2)));s=(U8*(n//g+2))(*([0xa5]*(n//g+2)));d=(U16*(n+2))(*([0xa55a]*(n+2)))
    cp=ct.cast(ct.byref(c,1),ct.POINTER(U8));sp=ct.cast(ct.byref(s,1),ct.POINTER(U8));dp=ct.cast(ct.byref(d,2),ct.POINTER(U16))
    rc=lib.nr_quant((U16*n)(*x),n,mode,cp,sp,dp)
    assert c[0]==c[-1]==s[0]==s[-1]==0xa5 and d[0]==d[-1]==0xa55a
    return rc,(list(c)[1:-1],list(s)[1:-1],list(d)[1:-1])


def quant_checks(lib):
    rng=random.Random(20261207);count=0
    for mode in (0,1,2):
        for n in ((32,64,512,20480) if mode<2 else (16,32,64,512,20480)):
            for pattern in ('zero','tiny','random','extreme'):
                values=[(-0.0 if i&1 else 0.0) if pattern=='zero' else
                        (-1 if i&1 else 1)*2.0**-130 if pattern=='tiny' else
                        rng.uniform(-20,20) if pattern=='random' else (1536 if i%3==0 else -768 if i%3==1 else .125)
                        for i in range(n)]
                x=[bf(v) for v in values]
                rc,actual=quant_call(lib,x,mode);assert rc==0
                assert actual==quant_ref(x,mode),('quant',mode,n,pattern)
                count+=1
    # Finite block contract rejects NaN; shape/scale-overflow limits are explicit.
    for x,mode,code in [([0]*31,0,1),([0x7fc1]*32,1,1),([bf(4096)]*16,2,2)]:
        assert quant_call(lib,x,mode)[0]==code
    return count


def dot_ref(a,w,sa,sw):
    total=0.
    for start in range(0,len(a),32):
        part=0.
        for i in range(start,start+32):part=f32(part+f32(val(ref_decode(8,a[i]))*val(ref_decode(4,w[i]))))
        scaled=f32(part*val(ref_decode(80,sa[start//32])))
        scaled=f32(scaled*val(ref_decode(80,sw[start//32])));total=f32(total+scaled)
    return bf(total)


def dot_checks(lib):
    rng=random.Random(91);ncase=0
    for n in (32,64,512,20480):
        a=[rng.randrange(127)|(128 if i&1 else 0) for i in range(n)];w=[rng.randrange(16) for _ in range(n)]
        sa=[rng.randrange(120,130) for _ in range(n//32)];sw=[rng.randrange(122,132) for _ in range(n//32)]
        out=U16()
        rc=lib.nr_dot((U8*n)(*a),(U8*n)(*w),(U8*len(sa))(*sa),(U8*len(sw))(*sw),n,ct.byref(out))
        assert rc==0 and out.value==dot_ref(a,w,sa,sw),('block32 dot',n)
        ncase+=1
    return ncase


def attention_ref(q,kv,idx,sink,heads,rows,dim,structured=False):
    output=[];dens=[];scale=f32(1/f32(math.sqrt(dim)))
    for h in range(heads):
        acc=[0.]*(1 if structured else dim);mx=f32(-1e30);total=0.
        for base in range(0,len(idx),64):
            scores=[]
            for r in idx[base:base+64]:
                dot=0.
                if r>=0:
                    if structured:dot=f32(bval(q[h*dim+h%dim])*bval(kv[r*dim]))
                    else:
                        for j in range(dim):dot=f32(dot+f32(bval(q[h*dim+j])*bval(kv[r*dim+j])))
                scores.append(f32(dot*scale) if r>=0 else -math.inf)
            nxt=max([mx]+scores);alpha=f32(math.exp(f32(mx-nxt)))
            ps=[f32(math.exp(f32(s-nxt))) for s in scores];psum=0.
            for p in ps:psum=f32(psum+p)
            total=f32(f32(total*alpha)+psum);acc=[f32(x*alpha) for x in acc]
            for r,p in zip(idx[base:base+64],ps):
                if r>=0:
                    p=bval(bf(p))
                    for j in range(len(acc)):acc[j]=f32(acc[j]+f32(p*bval(kv[r*dim+j])))
            mx=nxt
        try:se=f32(math.exp(f32(sink[h]-mx)))
        except OverflowError:se=math.inf
        total=f32(total+se);dens.append(bits(total))
        result=[bf(f32(x/total)) for x in acc]
        output+=result*dim if structured else result
    return output,dens


def attention_call(lib,case):
    q,kv,idx,sink,h,r,d,structured=case
    out=(U16*(h*d+2))(*([0xa55a]*(h*d+2)));den=(F32*(h+2))(*([-123.]*(h+2)))
    rc=lib.nr_attention((U16*len(q))(*q),(U16*len(kv))(*kv),(I32*len(idx))(*idx),(F32*h)(*sink),h,r,len(idx),d,
       ct.cast(ct.byref(out,2),ct.POINTER(U16)),ct.cast(ct.byref(den,4),ct.POINTER(F32)))
    assert out[0]==out[-1]==0xa55a and den[0]==den[-1]==-123.,'attention canary'
    return rc,list(out)[1:-1],[bits(x) for x in list(den)[1:-1]]


def attention_cases():
    rng=random.Random(4040);cases=[]
    for rows in (1,63,64,65,127,128,511,512,513,640):
        h=4;d=8
        q=[bf(rng.uniform(-2,2)) for _ in range(h*d)]
        kv=[bf(rng.uniform(-2,2)) for _ in range(rows*d)]
        idx=[-1 if i%11==3 else (i*7)%rows for i in range(rows)]
        cases.append((q,kv,idx,[-2.,0.,2.,4.],h,rows,d,False))
    for rows in (512,640):
        h=64;d=512;q=[bf(0.)]*(h*d)
        for i in range(h):q[i*d+i%d]=bf(1+i%7)
        kv=[bf((r%17-8)/8) for r in range(rows) for _ in range(d)]
        cases.append((q,kv,list(range(rows)),[float(i%5-2) for i in range(h)],h,rows,d,True))
    cases.append(([bf(1.)]*8,[bf(1.)]*65*8,[-1]*65,[0.],1,65,8,False))
    cases.append(([bf(1.)]*8,[bf(1.)]*8,[],[0.],1,1,8,False))
    cases.append(([bf(2.)]*8,[bf(-1. if i<64 else 2.) for i in range(65) for _ in range(8)],list(range(65)),[0.],1,65,8,False))
    return cases


def attention_checks(lib,cases):
    results=[];maxerr=0.
    for i,c in enumerate(cases):
        rc,out,den=attention_call(lib,c);expected,ed=attention_ref(*c)
        assert rc==0 and out==expected,('attention BF16',i,next(((k,x,y) for k,(x,y) in enumerate(zip(out,expected)) if x!=y),None))
        for a,b in zip(den,ed):
            av,bv=val(a),val(b)
            err=0 if av==bv else abs(av-bv)/max(abs(bv),1e-30)
            assert err<=2e-6,('attention denominator',i,av,bv)
            maxerr=max(maxerr,err)
        results.append((out,den))
    c=list(cases[0]);c[2]=[c[5]]
    assert attention_call(lib,c)[0]==1,'index bound guard'
    c=list(cases[0]);c[0]=list(c[0]);c[0][0]=0x7fc0
    assert attention_call(lib,c)[0]==1,'finite guard'
    return results,maxerr


def mutation_checks(out,cases,baseline):
    detected=[]
    for name in ('TIE','ZERO','SCALE_BIAS','FLOOR','NIBBLE','WEIGHT_SCALE','RESCALE','PROB','SINK'):
        lib=load(build(out,mutation=name));bad=False
        if name=='TIE':bad=enc(lib,4,bits(1.25))!=ref_encode(4,bits(1.25))
        elif name=='ZERO':bad=enc(lib,4,0x80000000)!=ref_encode(4,0x80000000)
        elif name=='SCALE_BIAS':bad=lib.nr_decode(80,127)!=ref_decode(80,127)
        elif name=='FLOOR':
            x=[bf(0.)]*32;bad=quant_call(lib,x,1)[1:]!=quant_ref(x,1)
        elif name=='NIBBLE':
            b=(U8*1)();lib.nr_pack4((U8*2)(1,2),2,b);bad=b[0]!=0x21
        elif name=='WEIGHT_SCALE':
            b=U16();lib.nr_dot((U8*32)(*([56]*32)),(U8*32)(*([2]*32)),(U8*1)(127),(U8*1)(128),32,ct.byref(b));bad=b.value!=bf(64.)
        else:
            bad=any(attention_call(lib,c)[1]!=v[0] for c,v in zip(cases,baseline))
        assert bad,('mutation escaped',name)
        detected.append(name);print('MUTATION DETECTED',name,flush=True)
    return detected


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--output-dir',type=Path,default=ROOT/'.scratch/deepseek_numeric_e40')
    parser.add_argument('--source-dir',type=Path,help='already approved cached source root; never downloads')
    args=parser.parse_args()
    args.output_dir.mkdir(parents=True,exist_ok=True)
    for name in ('deepseek_numeric_run.json','deepseek_numeric_results.csv'):
        (ROOT/'prof'/name).unlink(missing_ok=True)
    # Only already approved cached bytes are read; no upstream import/execution.
    from deepseek_source_audit import audit,load_manifest
    source=args.source_dir or Path((ROOT/'.scratch/deepseek_source_audit/source_directory.txt').read_text().strip())
    source_report=audit(source,load_manifest())
    print('CACHED SOURCE AUDIT PASS',flush=True)
    libs=[load(build(args.output_dir,opt)) for opt in ('O0','O2')]
    cases=attention_cases();runs=[];stats=[]
    for opt,lib in zip(('O0','O2'),libs):
        primitive,packing=primitive_checks(lib);quant=quant_checks(lib);dot=dot_checks(lib)
        att,err=attention_checks(lib,cases);runs.append(att)
        stats.append(dict(optimization=opt,primitive_checks=primitive,packed_pairs=packing,quant_cases=quant,dot_cases=dot,attention_cases=len(cases),max_den_relative_error=err))
        print('PASS',json.dumps(stats[-1],sort_keys=True),flush=True)
    assert runs[0]==runs[1],'own C O0/O2 attention mismatch'
    mutations=mutation_checks(args.output_dir,cases,runs[1])
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ('prof/deepseek_numeric_ref.c','prof/check_deepseek_numeric_ref.py','prof/deepseek_source_manifest.json')}
    report=dict(schema_version=1,experiment='E40',policy='candidate RNE/SAT; serial FP32 reductions; host expf; BF16 probability; online64; sink',source_revision='314113f8a7dadb388215396ba5fbee2c610a04d6',source_audit=source_report,compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0],compiler_flags='-O0/-O2 -std=c11 -ffp-contract=off -fno-tree-vectorize -fexcess-precision=standard -frounding-math -shared -fPIC',hashes=hashes,runs=stats,mutations_detected=mutations,own_c_attention_optimization_bit_exact=True,gpu_compared=False,upstream_executed=False,new_rtl=False,model_accuracy_verified=False)
    (ROOT/'prof/deepseek_numeric_run.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
    rows=['case,heads,rows,indices,dim,structured,output_sha256,den_sha256']
    for i,(c,(out,den)) in enumerate(zip(cases,runs[1])):
        oh=hashlib.sha256(struct.pack('<'+'H'*len(out),*out)).hexdigest();dh=hashlib.sha256(struct.pack('<'+'I'*len(den),*den)).hexdigest()
        rows.append(f'{i},{c[4]},{c[5]},{len(c[2])},{c[6]},{c[7]},{oh},{dh}')
    (ROOT/'prof/deepseek_numeric_results.csv').write_text('\n'.join(rows)+'\n')
    print('E40 PASS candidate numeric contract; GPU/whole-model/RTL unverified',flush=True)

if __name__=='__main__':main()
