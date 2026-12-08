#!/usr/bin/env python3
"""Draft ABI codec, address preflight and DMA-only control model. No arithmetic RTL."""
from dataclasses import dataclass
import struct

DESC_BYTES=192;CQ_BYTES=64;MAGIC=0x31415344
DMA_COPY=1;GATHER=2;MATRIX_JOB=3;FENCE=4
MASK_INVALID=1;PROMOTE_W_FP32=32;PROMOTE_X_FP32=64
BF16=1;FP32=2;FP8=3;FP4=4
FIELDS=[('magic',0,'I'),('version',4,'H'),('opcode',6,'H'),('epoch',8,'I'),('tag',12,'I'),('wait_tag',16,'I'),('flags',20,'I'),
 ('src0',24,'Q'),('src1',32,'Q'),('scale0',40,'Q'),('scale1',48,'Q'),('dst',56,'Q'),('partial',64,'Q'),('index',72,'Q'),
 ('rows',80,'I'),('cols',84,'I'),('n_total',88,'I'),('n_offset',92,'I'),('stride0',96,'I'),('stride1',100,'I'),('stride_dst',104,'I'),
 ('count',108,'I'),('max_index',112,'I'),('row_bytes',116,'I'),('fmt0',120,'H'),('fmt1',122,'H'),('fmt_dst',124,'H'),('numeric_policy',126,'H'),
 ('scale_stride',128,'I'),('qid',132,'I'),('byte_length',136,'Q'),('aux0',144,'Q'),('aux1',152,'Q')]


def encode(values):
    names={n for n,_,_ in FIELDS}
    if set(values)-names:raise ValueError('unknown field')
    d=dict(magic=MAGIC,version=1);d.update(values);raw=bytearray(DESC_BYTES)
    for n,off,f in FIELDS:
        v=d.get(n,0);limit=1<<(struct.calcsize(f)*8)
        if type(v)!=int or not 0<=v<limit:raise ValueError('field range '+n)
        struct.pack_into('<'+f,raw,off,v)
    return bytes(raw)


def decode(raw):
    if len(raw)!=DESC_BYTES:raise ValueError('descriptor size')
    if any(raw[160:]):raise ValueError('reserved bytes')
    d={n:struct.unpack_from('<'+f,raw,off)[0] for n,off,f in FIELDS}
    if d['magic']!=MAGIC or d['version']!=1:raise ValueError('magic/version')
    return d


@dataclass(frozen=True)
class Region:
    name:str
    base:int
    size:int
    read:bool=True
    write:bool=True
    kind:str='external'


def span(regions,ptr,length,write=False):
    if type(ptr)!=int or type(length)!=int or ptr<0 or length<=0 or ptr+length>1<<64:raise ValueError('address overflow/length')
    found=[r for r in regions if r.base<=ptr and ptr+length<=r.base+r.size and (r.write if write else r.read)]
    if len(found)!=1:raise ValueError('region/bounds/permission')
    return ptr,ptr+length


def extent(regions,ptr,rows,stride,rowbytes,write=False):
    if rows<=0 or stride<rowbytes or rowbytes<=0:raise ValueError('shape/stride')
    return span(regions,ptr,(rows-1)*stride+rowbytes,write)


def overlap(a,b):return a[0]<b[1] and b[0]<a[1]


def validate(d,regions,indices=None):
    # encode/decode also enforces integer widths; all addresses are byte addresses.
    d=decode(encode(d));op=d['opcode']
    if d['qid'] or d['aux0'] or d['aux1']:raise ValueError('unsupported queue/aux')
    if not d['epoch'] or not d['tag']:raise ValueError('zero epoch/tag')
    reads=[];writes=[]
    headers={'magic','version','opcode','epoch','tag','wait_tag'}
    used={DMA_COPY:{'src0','dst','byte_length'},GATHER:{'src0','dst','index','count','max_index','row_bytes','stride0','stride_dst','flags'},
          MATRIX_JOB:{'src0','src1','scale0','scale1','dst','partial','rows','cols','n_total','stride1','stride_dst','fmt0','fmt1','fmt_dst','numeric_policy','scale_stride','flags'},FENCE:set()}
    if op not in used:raise ValueError('unsupported opcode')
    if any(v for k,v in d.items() if k not in headers|used[op]):raise ValueError('unused nonzero field')
    if op==DMA_COPY:
        if d['flags'] or not 0<d['byte_length']<=0xffffffff:raise ValueError('copy length/flags')
        reads=[span(regions,d['src0'],d['byte_length'])];writes=[span(regions,d['dst'],d['byte_length'],True)]
    elif op==GATHER:
        if d['flags']&~MASK_INVALID or not 0<d['count']<=16 or not 0<d['max_index']<=0x80000000:raise ValueError('gather limits')
        reads=[extent(regions,d['src0'],d['max_index'],d['stride0'],d['row_bytes']),span(regions,d['index'],4*d['count'])]
        writes=[extent(regions,d['dst'],d['count'],d['stride_dst'],d['row_bytes'],True)]
        if indices is not None:
            if len(indices)!=d['count']:raise ValueError('index count')
            for v in indices:
                if type(v)!=int or (v==-1 and not d['flags']&MASK_INVALID) or v< -1 or v>=d['max_index']:raise ValueError('gather index bounds')
    elif op==MATRIX_JOB:
        if d['flags']&~(PROMOTE_W_FP32|PROMOTE_X_FP32) or d['numeric_policy']!=1:raise ValueError('matrix flags/numeric policy')
        m,n=d['rows'],d['cols']
        if not 0<m<=129280 or not 0<n<=20480 or d['n_total']!=n or d['n_offset']:raise ValueError('coarse matrix geometry')
        if d['fmt0'] not in (BF16,FP32,FP8) or d['fmt1'] not in (BF16,FP32,FP8,FP4) or d['fmt_dst'] not in (BF16,FP32):raise ValueError('matrix format')
        if d['fmt1'] in (FP4,FP8) and (d['fmt0']!=FP8 or n%32):raise ValueError('mixed input/group32')
        pairs={(FP8,FP4,0),(FP8,FP8,0),(BF16,BF16,0),(BF16,BF16,PROMOTE_W_FP32|PROMOTE_X_FP32),(FP32,FP32,0),(BF16,FP32,PROMOTE_X_FP32),(FP32,BF16,PROMOTE_W_FP32)}
        if (d['fmt0'],d['fmt1'],d['flags']) not in pairs:raise ValueError('unsupported arithmetic pair')
        sizes={BF16:2,FP32:4,FP8:1}
        reads.append(span(regions,d['src0'],n*sizes[d['fmt0']]))
        wrow=(n+1)//2 if d['fmt1']==FP4 else n*sizes[d['fmt1']]
        reads.append(extent(regions,d['src1'],m,d['stride1'],wrow))
        if d['fmt0']==FP8:reads.append(span(regions,d['scale0'],(n+31)//32))
        elif d['scale0']:raise ValueError('unneeded activation scale')
        if d['fmt1'] in (FP4,FP8):
            scalem=m if d['fmt1']==FP4 else (m+31)//32
            reads.append(extent(regions,d['scale1'],scalem,d['scale_stride'],(n+31)//32))
        elif d['scale1'] or d['scale_stride']:raise ValueError('unneeded weight scale')
        if d['partial']%4:raise ValueError('partial alignment')
        partial=span(regions,d['partial'],min(16,m)*4,True)
        if not any(r.kind=='shared' and r.base<=partial[0] and partial[1]<=r.base+r.size for r in regions):raise ValueError('partial pool')
        if any(overlap(partial,r) for r in reads):raise ValueError('partial/operand alias')
        reads.append(span(regions,d['partial'],min(16,m)*4));writes.append(partial)
        writes.append(extent(regions,d['dst'],m,d['stride_dst'],sizes[d['fmt_dst']],True))
    elif op==FENCE:
        if any(d[n] for n in ('flags','src0','src1','scale0','scale1','dst','partial','index','byte_length')):raise ValueError('fence payload')
    else:raise ValueError('unsupported opcode')
    for w in writes:
        for r in reads:
            if w==r and op==MATRIX_JOB and w[0]==d['partial']:continue
            if overlap(w,r):raise ValueError('read/write alias')
    for i,a in enumerate(writes):
        if any(overlap(a,b) for b in writes[i+1:]):raise ValueError('write alias')
    return d


class Memory:
    def __init__(self,regions):
        for i,r in enumerate(regions):
            if r.base<0 or r.size<=0 or r.base+r.size>1<<64:raise ValueError('region definition')
            if any(r.base<s.base+s.size and s.base<r.base+r.size for s in regions[i+1:]):raise ValueError('overlapping regions')
        self.regions=regions;self.data={}
    def read(self,p,n):span(self.regions,p,n);return bytes(self.data.get(p+i,0) for i in range(n))
    def write(self,p,data):
        span(self.regions,p,len(data),True)
        for i,x in enumerate(data):self.data[p+i]=x


class ControlModel:
    """One coarse command + one completion latch, up to credits burst requests internally.
    DMA/gather/fence only. MATRIX_JOB is validated but returns UNSUPPORTED, never fake success.
    """
    def __init__(self,memory,credits=128,latency=3):
        if not 0<credits<=128 or latency<1:raise ValueError('service geometry')
        self.memory=memory;self.credits=credits;self.latency=latency;self.epoch=1;self.tick=0
        self.active=None;self.cq=None;self.faulted=False;self.last_tag=0;self.completed=set();self.max_outstanding=0
    def reset(self):
        if self.epoch==0xffffffff:raise ValueError('epoch wrap prohibited')
        self.epoch+=1;self.active=None;self.cq=None;self.faulted=False;self.last_tag=0;self.completed=set()
    def submit(self,raw):
        if self.active or self.cq or self.faulted:return False
        try:
            d=decode(raw)
            if d['epoch']!=self.epoch or d['tag']!=self.last_tag+1:raise ValueError('epoch/tag sequence')
            if d['wait_tag'] and d['wait_tag'] not in self.completed:raise ValueError('unsatisfied dependency')
            validate(d,self.memory.regions)  # header/geometry/bounds before any index fetch
            if d['opcode']==GATHER:
                indices=list(struct.unpack('<'+'i'*d['count'],self.memory.read(d['index'],4*d['count'])))
                validate(d,self.memory.regions,indices)  # all indices before any destination write
            if d['opcode']==MATRIX_JOB:raise ValueError('arithmetic unsupported by control model')
        except ValueError as e:
            self.faulted=True;self.cq=dict(epoch=self.epoch,tag=locals().get('d',{}).get('tag',0),status='REJECTED',bytes_done=0,detail=str(e),detail_code=classify_error(str(e)),dst_valid=False);return True
        chunks=[]
        def copy(src,dst,n):
            while n:
                size=min(n,256,4096-dst%4096,4096-src%4096 if src is not None else 256)
                chunks.append((src,dst,size));src=src+size if src is not None else None;dst+=size;n-=size
        if d['opcode']==DMA_COPY:copy(d['src0'],d['dst'],d['byte_length'])
        elif d['opcode']==GATHER:
            for i,index in enumerate(indices):copy(None if index==-1 else d['src0']+index*d['stride0'],d['dst']+i*d['stride_dst'],d['row_bytes'])
        self.last_tag=d['tag'];self.active=dict(cmd=d,chunks=chunks,next=0,pending=[],bytes_done=0,error=None,responses=0)
        return True
    def step(self,request_ready=True,response_ready=True,fault_response=None):
        self.tick+=1
        a=self.active
        if a is None:return
        if request_ready and not a['error'] and a['next']<len(a['chunks']) and len(a['pending'])<self.credits:
            src,dst,n=a['chunks'][a['next']];a['next']+=1
            a['pending'].append((self.tick+self.latency,src,dst,n))
            self.max_outstanding=max(self.max_outstanding,len(a['pending']))
        if response_ready and a['pending'] and a['pending'][0][0]<=self.tick:
            _,src,dst,n=a['pending'].pop(0);idx=a['responses'];a['responses']+=1
            if idx==fault_response:a['error']='BUS_ERROR';a['fault_addr']=dst
            if not a['error']:
                self.memory.write(dst,bytes(n) if src is None else self.memory.read(src,n));a['bytes_done']+=n
        if not a['pending'] and (a['error'] or a['next']==len(a['chunks'])):
            d=a['cmd'];ok=a['error'] is None
            self.cq=dict(epoch=self.epoch,tag=d['tag'],status='OK' if ok else a['error'],bytes_done=a['bytes_done'],fault_addr=a.get('fault_addr',0),detail='',detail_code=0 if ok else 8,dst_valid=ok)
            self.active=None
            if ok:self.completed.add(d['tag'])
            else:self.faulted=True
    def consume(self,epoch,tag):
        if not self.cq or self.cq['epoch']!=epoch or self.cq['tag']!=tag:raise ValueError('stale/unexpected completion')
        r=self.cq;self.cq=None;return r


DETAIL_CODES={'NONE':0,'DESCRIPTOR':1,'EPOCH_TAG':2,'DEPENDENCY':3,'BOUNDS':4,'FORMAT_POLICY':5,'INDEX':6,'UNSUPPORTED':7,'BUS_RESPONSE':8}


def classify_error(text):
    if 'epoch/tag' in text:return 2
    if 'dependency' in text:return 3
    if 'gather index' in text or 'index count' in text:return 6
    if 'unsupported' in text:return 7
    if any(x in text for x in ('address','bounds','permission','region','stride','partial pool','alias')):return 4
    if any(x in text for x in ('format','policy','matrix flags','pair','scale')):return 5
    return 1


STATUS={'OK':0,'REJECTED':1,'BUS_ERROR':2}


def encode_completion(c):
    if c['status'] not in STATUS:raise ValueError('completion status')
    valid=c['dst_valid']
    if type(valid)!=bool or valid!=(c['status']=='OK'):raise ValueError('completion validity')
    fields=(c['epoch'],c['tag'],STATUS[c['status']],int(valid),c['bytes_done'],c.get('fault_addr',0),c.get('detail_code',0))
    try:return struct.pack('<IIIIQQI28x',*fields)
    except (struct.error,OverflowError):raise ValueError('completion range')


def decode_completion(raw):
    if len(raw)!=CQ_BYTES or any(raw[36:]):raise ValueError('completion size/reserved')
    e,t,status,flags,done,fault,detail=struct.unpack('<IIIIQQI28x',raw)
    if status not in STATUS.values() or flags not in (0,1) or bool(flags)!=(status==0):raise ValueError('completion status/flags')
    return dict(epoch=e,tag=t,status=next(k for k,v in STATUS.items() if v==status),dst_valid=bool(flags),bytes_done=done,fault_addr=fault,detail_code=detail)


def schema():
    return dict(status='draft',endianness='little',descriptor_bytes=DESC_BYTES,descriptor_alignment=64,completion_bytes=CQ_BYTES,
        fields=[dict(name=n,byte_offset=o,bits=struct.calcsize(f)*8) for n,o,f in FIELDS],reserved_bytes=[160,191],
        opcode=dict(DMA_COPY=DMA_COPY,GATHER=GATHER,MATRIX_JOB=MATRIX_JOB,FENCE=FENCE),
        format=dict(BF16=BF16,FP32=FP32,FP8_E4M3=FP8,FP4_E2M1=FP4),
        numeric_policy_1='E40 independent candidate, not source/GPU-approved',
        scope='one in-order logical queue, one CQ latch, internal DMA credits separate; model has no matrix arithmetic',
        completion_fields=[dict(name=n,byte_offset=o,bits=b) for n,o,b in [('epoch',0,32),('tag',4,32),('status',8,32),('flags',12,32),('bytes_done',16,64),('fault_addr',24,64),('detail_code',32,32)]],
        completion_status=STATUS,completion_detail=DETAIL_CODES,
        address_contract=dict(global_bits=64,shared_data_window_bytes=480*1024,private_data_window_bytes=32*1024,windows_are_not_physical_macros=True),
        reset_model='atomic cancellation of simulated events; real hardware must quiesce/drain old epoch before buffer reuse',
        completion_binary_codec_implemented=True,rtl_authorized=False)
