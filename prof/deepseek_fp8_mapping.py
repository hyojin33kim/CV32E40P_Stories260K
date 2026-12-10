#!/usr/bin/env python3
"""P0 candidate numerical policy and one representative software tile mapping.
No GPU/RTL timing claim. Fractions implement independent binary32 RNE arithmetic.
"""
from fractions import Fraction
import ctypes as ct
import math
import struct
import check_deepseek_numeric_ref as nr
from deepseek_numeric_gates import dyadic


def rne(x):
    q,r=divmod(x.numerator,x.denominator)
    return q+(2*r>x.denominator or (2*r==x.denominator and q&1))


def round32(x):
    if not x:return 0
    sign=0x80000000 if x<0 else 0;x=abs(x)
    exponent=x.numerator.bit_length()-x.denominator.bit_length()
    if x<Fraction(2)**exponent:exponent-=1
    if exponent< -126:
        significand=rne(x*2**149)
        return sign|significand
    if exponent>127:return sign|0x7f800000
    significand=rne(x*Fraction(2)**(23-exponent))
    if significand==2**24:significand>>=1;exponent+=1
    if exponent>127:return sign|0x7f800000
    return sign|((exponent+127)<<23)|(significand-2**23)


def rational(u):
    e=(u>>23)&255;m=u&0x7fffff
    if e==255:raise ValueError('nonfinite FP32 has no rational value')
    value=Fraction(m,2**149) if e==0 else Fraction((1<<23)+m)*Fraction(2)**(e-150)
    return -value if u>>31 else value


def op(a,b,multiply=False):
    ea=(a>>23)&255;eb=(b>>23)&255
    if ea==255 or eb==255:
        av=nr.val(a);bv=nr.val(b);value=av*bv if multiply else av+bv
        return 0x7fc00000 if math.isnan(value) else nr.bits(value)
    value=rational(a)*rational(b) if multiply else rational(a)+rational(b)
    if not value:
        return (a^b)&0x80000000 if multiply else (a&b&0x80000000)
    return round32(value)


def dot8_reference(a,w,sa,sw,initial=0):
    total=initial;trace=[]
    for start in range(0,len(a),32):
        part=0
        for j in range(start,start+32):part=op(part,round32(dyadic(8,a[j])*dyadic(8,w[j])))
        part=op(part,round32(Fraction(2)**(sa[start//32]-127)),True)
        part=op(part,round32(Fraction(2)**(sw[start//32]-127)),True)
        total=op(total,part);trace.append(total)
    return total,trace


def equal_fp32(a,b):
    # NaN sign/payload is intentionally not part of the candidate contract.
    return a==b or ((a&0x7fffffff)>0x7f800000 and (b&0x7fffffff)>0x7f800000)


def c_load(path):
    lib=nr.load(path)
    lib.nr_dot8.argtypes=[ct.POINTER(nr.U8)]*4+[nr.U32,ct.POINTER(nr.U16)];lib.nr_dot8.restype=ct.c_int
    lib.nr_dot8_accumulate.argtypes=[ct.POINTER(nr.U8)]*4+[nr.U32,nr.U32,ct.POINTER(nr.U32),ct.POINTER(nr.U32)];lib.nr_dot8_accumulate.restype=ct.c_int
    return lib


def c_dot(lib,a,w,sa,sw,initial=0):
    n=len(a);g=n//32
    final=(nr.U32*3)(0xa55a,0xa55a,0xa55a);trace=(nr.U32*(g+2))(*([0xa55a]*(g+2)))
    fp=ct.cast(ct.byref(final,4),ct.POINTER(nr.U32));tp=ct.cast(ct.byref(trace,4),ct.POINTER(nr.U32))
    rc=lib.nr_dot8_accumulate((nr.U8*n)(*a),(nr.U8*n)(*w),(nr.U8*len(sa))(*sa),(nr.U8*len(sw))(*sw),n,initial,fp,tp)
    assert final[0]==final[2]==trace[0]==trace[-1]==0xa55a
    return rc,final[1],list(trace)[1:-1]


ARENA_BYTES=32768
SLOTS={'x':(0,512),'sa':(0x200,16),'sw':(0x300,16),'partial':(0x400,64),'out':(0x500,32),'raw_w':(0x1000,8192),'banked_w':(0x3000,8192)}


def weight_location(row,k):
    # Four independent 32-bit banks; each word holds weights for four output lanes.
    return row//4,4*k+row%4


def tile_schedule(k,rows,read_beats,write_beats,services,mac_ii=4,fp_latency=4,dma_startup=24):
    # Explicit serial scenario. These are assumed logical cycles, NOT measured cycles.
    dma=dma_startup*services+read_beats+write_beats
    pack=((k+15)//16)*4*(4+16) # Four raw16B reads plus sixteen 32-bit writes per four-row/16K block.
    compute=(k//32)*(32*mac_ii+3*fp_latency+1)
    zero_fill=(512+8192+8192)//16
    checkpoint=2*((rows*4+15)//16)
    return dict(load_store=dma,zero_fill=zero_fill,pack=pack,compute=compute,checkpoint=checkpoint,total=dma+zero_fill+pack+compute+checkpoint,
                assumptions='16 lanes; MAC II4; FP latency4; serial DMA16B/cycle startup24/service; no overlap; no timing proof')


def copy_segments(src,dst,n):
    out=[]
    while n:
        length=min(n,256,4096-src%4096,4096-dst%4096)
        out.append((src,dst,length));src+=length;dst+=length;n-=length
    return out


def mapped_matrix(lib,x,weights,sa,scale_plane,m_start=0):
    rows=len(weights);k_total=len(x)
    if not 1<=rows<=16 or not k_total or k_total%32 or k_total>20480 or m_start%16:raise ValueError('shape/alignment outside prototype')
    if any(len(w)!=k_total for w in weights) or len(sa)!=k_total//32:raise ValueError('short operand')
    if len(scale_plane)<=((m_start+rows-1)//32) or any(len(s)!=k_total//32 for s in scale_plane):raise ValueError('full-K weight scale stride')
    arena=bytearray(ARENA_BYTES);partial=[0]*16;traces=[[] for _ in weights];events=[];schedules=[];external={}
    # Byte-addressed software memory only. Distinct64bit windows exercise high addresses.
    xa,wa,asa,wsa,oa=0x100000ff0,0x200000ff0,0x300000ff8,0x400000ff8,0x500000ff0
    for i,v in enumerate(x):external[xa+i]=v
    for r,w in enumerate(weights):
        for j,v in enumerate(w):external[wa+(m_start+r)*k_total+j]=v
    for i,v in enumerate(sa):external[asa+i]=v
    for r,scales in enumerate(scale_plane):
        for i,v in enumerate(scales):external[wsa+r*(k_total//32)+i]=v
    def transfer(src,dst,n,direction):
        for s,d,count in copy_segments(src,dst,n):
            if direction=='load':arena[d:d+count]=bytes(external[s+i] for i in range(count))
            else:
                for i,v in enumerate(arena[s:s+count]):external[d+i]=v
            events.append(dict(kind=direction,src=s,dst=d,bytes=count))
    for offset in range(0,k_total,512):
        k=min(512,k_total-offset);first=len(events)
        for name in ('x','raw_w','banked_w'):base,size=SLOTS[name];arena[base:base+size]=bytes(size)
        transfer(xa+offset,SLOTS['x'][0],k,'load')
        transfer(asa+offset//32,SLOTS['sa'][0],k//32,'load')
        # m_start is16-aligned, so one16-row tile never crosses a32-row scale block.
        scale_row=m_start//32
        transfer(wsa+scale_row*(k_total//32)+offset//32,SLOTS['sw'][0],k//32,'load')
        for row in range(rows):transfer(wa+(m_start+row)*k_total+offset,SLOTS['raw_w'][0]+row*512,k,'load')
        for row in range(16):
            for j in range(k):
                bank,index=weight_location(row,j)
                arena[SLOTS['banked_w'][0]+bank*2048+index]=arena[SLOTS['raw_w'][0]+row*512+j]
        for row in range(rows):
            encoded=[arena[SLOTS['banked_w'][0]+weight_location(row,j)[0]*2048+weight_location(row,j)[1]] for j in range(k)]
            rc,part,trace=c_dot(lib,list(arena[:k]),encoded,list(arena[0x200:0x200+k//32]),list(arena[0x300:0x300+k//32]),partial[row])
            if rc:raise ValueError('numeric candidate rejected tile')
            partial[row]=part;traces[row]+=trace
            struct.pack_into('<I',arena,0x400+row*4,part)
        # Store/reload FP32 checkpoint at K512 boundary; never round partial to BF16.
        partial=[struct.unpack_from('<I',arena,0x400+row*4)[0] for row in range(16)]
        phase=events[first:]
        read_beats=sum((e['src']%16+e['bytes']+15)//16 for e in phase)
        write_beats=sum((e['dst']%16+e['bytes']+15)//16 for e in phase)
        schedules.append(tile_schedule(k,rows,read_beats,write_beats,len(phase)))
    for row in range(rows):struct.pack_into('<H',arena,0x500+row*2,nr.bf(nr.val(partial[row])))
    before_store=len(events)
    transfer(0x500,oa,rows*2,'store')
    output_cycles=4+(rows*2+15)//16+24*(len(events)-before_store)+2*((rows*2+15)//16)
    output=[int.from_bytes(bytes(external[oa+2*r+i] for i in range(2)),'little') for r in range(rows)]
    return dict(output=output,partial=partial[:rows],trace=traces,events=events,schedules=schedules,
                arena_bytes=ARENA_BYTES,live_payload_bytes=sum(size for _,size in SLOTS.values()),address_span_bytes=max(base+size for base,size in SLOTS.values()),
                raw_pack_extra_traffic=sum(2*16*min(512,k_total-off) for off in range(0,k_total,512)),
                weight_scale_stride=k_total//32,conditional_output_cycles=output_cycles,conditional_total_cycles=sum(s['total'] for s in schedules)+output_cycles,real_bus_or_sram=False)
