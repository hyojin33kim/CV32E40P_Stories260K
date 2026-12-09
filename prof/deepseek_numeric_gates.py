#!/usr/bin/env python3
"""Offline numerical sensitivity and exact unscaled-dot bounds, never GPU emulation."""
import ast
from fractions import Fraction
import math
import random
import check_deepseek_numeric_ref as nr


def dyadic(fmt,code):
    sign=-1 if code>>(7 if fmt==8 else 3) else 1
    mag=code&(127 if fmt==8 else 7)
    if fmt==8:
        if mag==127:raise ValueError('FP8 NaN excluded from finite proof')
        e,m=mag>>3,mag&7
        value=Fraction(m,512) if e==0 else Fraction(8+m)*Fraction(2)**(e-10)
    elif fmt==4:
        e,m=mag>>1,mag&1
        value=Fraction(m,2) if e==0 else Fraction(2+m)*Fraction(2)**(e-2)
    else:raise ValueError('unsupported format')
    return sign*value


def dot_bound(weight_fmt,k):
    if weight_fmt not in (4,8) or k not in (32,128):raise ValueError('unsupported bound')
    quantum=Fraction(1,512)*Fraction(1,2 if weight_fmt==4 else 512)
    maximum=Fraction(448)*(6 if weight_fmt==4 else 448)
    units=int(maximum/quantum)*k
    return dict(weight_format=weight_fmt,k=k,quantum=str(quantum),max_abs_sum=str(maximum*k),max_abs_units=units,signed_bits=units.bit_length()+1,scope='exact finite unscaled mathematical dot only; no scale/outer accumulator/implementation cost')


def reduce_terms(values,order='serial'):
    if order=='serial':
        total=0.
        for value in values:total=nr.f32(total+value)
        return total
    if order=='tree':
        values=list(values)
        while len(values)>1:values=[nr.f32(values[i]+values[i+1]) if i+1<len(values) else values[i] for i in range(0,len(values),2)]
        return values[0] if values else 0.
    raise ValueError('reduction order')


def scaled(raw,sa,sw,policy='sequential'):
    a=math.ldexp(1,sa-127);b=math.ldexp(1,sw-127)
    if policy=='combined':return nr.f32(raw*math.ldexp(1,sa+sw-254))
    first=nr.f32(raw*a)
    if policy=='ftz' and 0<abs(first)<2**-126:first=math.copysign(0.,first)
    result=nr.f32(first*b)
    if policy=='ftz' and 0<abs(result)<2**-126:result=math.copysign(0.,result)
    return result


def online(kv,block=64,rounded_den=False):
    # Structured real-dimension fixture: d512, q[0]=8, other q=0; each KV row constant.
    scale=nr.f32(1/nr.f32(math.sqrt(512)))
    maximum=nr.f32(-1e30);total=0.;acc=0.;trace=[]
    for start in range(0,len(kv),block):
        values=[nr.bval(x) for x in kv[start:start+block]]
        scores=[nr.f32(nr.f32(8*x)*scale) for x in values]
        nxt=max([maximum]+scores);alpha=nr.f32(math.exp(nr.f32(maximum-nxt)))
        probs=[nr.f32(math.exp(nr.f32(s-nxt))) for s in scores]
        psum=0.
        for p in probs:psum=nr.f32(psum+(nr.bval(nr.bf(p)) if rounded_den else p))
        total=nr.f32(nr.f32(total*alpha)+psum);acc=nr.f32(acc*alpha)
        for p,v in zip(probs,values):acc=nr.f32(acc+nr.f32(nr.bval(nr.bf(p))*v))
        maximum=nxt
        trace.append(dict(start=start,count=len(values),max_fp32=nr.bits(maximum),den_fp32=nr.bits(total),numerator_fp32=nr.bits(acc)))
    # Sink=0, only denominator; follows the C candidate's host exp policy.
    total=nr.f32(total+nr.f32(math.exp(nr.f32(-maximum))))
    return dict(output_bf16=nr.bf(nr.f32(acc/total)),den_fp32=nr.bits(total),trace=trace)


def c_dot(lib,a,w,sa,sw):
    n=len(a);out=nr.U16()
    rc=lib.nr_dot((nr.U8*n)(*a),(nr.U8*n)(*w),(nr.U8*len(sa))(*sa),(nr.U8*len(sw))(*sw),n,nr.ct.byref(out))
    if rc:raise ValueError('C dot rejected fixture')
    return out.value


def c_attention(lib,kv):
    h,d=16,512;q=[0]*(h*d)
    for head in range(h):q[head*d]=nr.bf(8.)
    case=(q,[x for x in kv for _ in range(d)],list(range(len(kv))),[0.]*h,h,len(kv),d,False)
    rc,out,den=nr.attention_call(lib,case)
    if rc or len(set(out))!=1:raise ValueError('C structured fixture inconsistency')
    return dict(output_bf16=out[0],den_fp32=den[0])


def fixtures(lib):
    dot=[dict(id='K32_reduction',a=[126]*15+[254]*15+[1,0],w=[7]*30+[1,0],sa=[127],sw=[127],alternative='tree'),
         dict(id='scale_intermediate_overflow',a=[120]+[0]*31,w=[7]+[0]*31,sa=[246],sw=[8],alternative='combined'),
         dict(id='scale_contribution_ftz',a=[1]+[0]*31,w=[1]+[0]*31,sa=[105],sw=[27],alternative='ftz')]
    for c in dot:
        terms=[float(dyadic(8,a)*dyadic(4,w)) for a,w in zip(c['a'],c['w'])]
        raw=reduce_terms(terms);baseline=nr.bf(scaled(raw,c['sa'][0],c['sw'][0]));c['candidate_bf16']=c_dot(lib,c['a'],c['w'],c['sa'],c['sw'])
        assert baseline==c['candidate_bf16']
        alt=reduce_terms(terms,'tree') if c['alternative']=='tree' else scaled(raw,c['sa'][0],c['sw'][0],c['alternative'])
        c['alternative_bf16']=nr.bf(alt);assert c['candidate_bf16']!=c['alternative_bf16']
    for case,value in zip(dot[1:],(2.**127,2.**-31)):
        rc,(codes,scales,_)=nr.quant_call(lib,[nr.bf(value)]+[0]*31,0)
        assert rc==0 and codes==case['a'] and scales==case['sa']
        case['activation_quantization_checked']=True
    attention=[];rng=random.Random(5209)
    for alternative in ('tile32','rounded_den'):
        for attempt in range(1,1025):
            kv=[nr.bf(rng.uniform(-8,8)) for _ in range(65)]
            kv[-1]=nr.bf(rng.uniform(8,16))
            base=online(kv);alt=online(kv,32) if alternative=='tile32' else online(kv,rounded_den=True)
            if base['output_bf16']==alt['output_bf16']:continue
            candidate=c_attention(lib,kv)
            if base['output_bf16']!=candidate['output_bf16']:continue
            attention.append(dict(id='attention_'+alternative,kv_bf16=kv,candidate=candidate,python64=base,alternative=alt,search_attempt=attempt));break
        else:raise AssertionError('no attention witness '+alternative)
    return dict(dot=dot,attention=attention)


def source_contracts(kernel,model):
    kt=ast.parse(kernel);mt=ast.parse(model)
    def fn(name):return next(x for x in kt.body if isinstance(x,ast.FunctionDef) and x.name==name)
    def text(name):return ast.unparse(fn(name))
    def require(value,name):
        if not value:raise ValueError('source contract changed: '+name)
    globals_={x.targets[0].id:ast.literal_eval(x.value) for x in mt.body if isinstance(x,ast.Assign) and isinstance(x.targets[0],ast.Name) and x.targets[0].id in ('fp8_block_size','scale_fmt')}
    f4=text('fp4_gemm_kernel');f8=text('fp8_gemm_kernel');att=text('sparse_attn_kernel');quant=text('act_quant_kernel')
    facts=[('model_groups32',globals_.get('fp8_block_size')==32 and globals_.get('scale_fmt')=='ue8m0','model.py','FP8 activation group32/E8M0 selected by model'),
      ('activation_floor','T.max(amax_local[i], 0.0001)' in quant,'kernel.py','activation absmax floor1e-4'),
      ('fp4_K32','block_K = 32' in f4,'kernel.py','FP4 GEMM K step32'),
      ('fp4_via_fp32','T.Cast(FP8, T.Cast(FP32, B_fp4_shared[i, j]))' in f4,'kernel.py','FP4 to FP32 to FP8 before GEMM'),
      ('scaled_separate','C_local_accum[i, j] += C_local[i, j] * scale_a_frag[i] * scale_b_frag[j]' in f4 and 'T.clear(C_local)' in f4,'kernel.py','K32 temporary cleared; scaled contribution added to separate accumulator'),
      ('fp8_scale_block','block_K = group_size' in f8 and 'block_size in [32, 128]' in f8,'kernel.py','FP8 GEMM uses selected group size'),
      ('attention64','block = 64' in att,'kernel.py','online attention block64'),
      ('attention_fp32','acc_s = T.alloc_fragment((h, block), FP32)' in att and 'acc_o = T.alloc_fragment((h, d), FP32)' in att,'kernel.py','score and output accumulator declarations FP32'),
      ('probability_bf16','acc_s_cast = T.alloc_shared((h, block), BF16)' in att and 'T.copy(acc_s, acc_s_cast)' in att,'kernel.py','probability BF16 copy before AV GEMM'),
      ('denominator_before_cast',att.index('T.reduce_sum(acc_s, scores_sum, dim=1)')<att.index('T.copy(acc_s, acc_s_cast)'),'kernel.py','denominator uses FP32 probability before BF16 AV cast'),
      ('sink_denominator','sum_exp[i] += T.exp(attn_sink[i] - scores_max[i])' in att,'kernel.py','sink contributes only to denominator')]
    for name,ok,_,_ in facts:require(ok,name)
    return [dict(id=name,source_file='inference/'+file,observed=meaning,status='source AST observed; generated backend instruction order/rounding not verified') for name,_,file,meaning in facts]
