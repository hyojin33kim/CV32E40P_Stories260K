#!/usr/bin/env python3
"""E72 proposed FP4 consumer software contract. Not RTL or MATRIX_JOB support."""
from dataclasses import dataclass, replace
from collections import deque
import deepseek_fp8_mapping as fp
import check_deepseek_numeric_ref as nr

LAYOUT='E61_FP4_EXPANDED_4BANK_ROW_SCALE16'
POLICY='SERIAL_FP32_K32_V1_CANDIDATE'
FP4_CODES=frozenset((0,48,56,60,64,68,72,76,128,176,184,188,192,196,200,204))

@dataclass(frozen=True)
class Tile:
    job:int
    epoch:int
    generation:int
    m_total:int
    m_start:int
    rows:int
    n_total:int
    k_offset:int
    valid_k:int
    last:bool
    source_format:str='FP4_E2M1'
    bank_format:str='FP8_E4M3'
    scale_owner:str='ROW_K32'
    layout:str=LAYOUT
    policy:str=POLICY

    @property
    def identity(self):
        return (self.job,self.epoch,self.m_total,self.m_start,self.rows,self.n_total,self.layout,self.policy)

@dataclass(frozen=True)
class Checkpoint:
    identity:tuple
    next_k:int
    previous_generation:int
    partials:tuple

@dataclass(frozen=True)
class Request:
    epoch:int
    generation:int
    sequence:int
    bank:int
    word:int
    write:bool=False
    be:int=15

@dataclass(frozen=True)
class Result:
    job:int
    epoch:int
    generation:int
    next_k:int
    last:bool
    partials:tuple
    bf16:tuple

class ProtocolFault(RuntimeError):pass

def validate(t,x,sa,checkpoint,lease):
    if any(type(v)!=int or not 0<v<2**32 for v in (t.job,t.epoch,t.generation)):
        raise ValueError('identity width/nonzero')
    if any(type(v)!=int for v in (t.m_total,t.m_start,t.rows,t.n_total,t.k_offset,t.valid_k)) or type(t.last)!=bool:
        raise ValueError('geometry types')
    if not (1<=t.m_total<=129280 and t.m_start>=0 and t.m_start%16==0 and t.m_start<t.m_total and t.rows==min(16,t.m_total-t.m_start)):
        raise ValueError('M geometry')
    if not (0<t.n_total<=20480 and t.n_total%32==0 and 0<=t.k_offset<t.n_total and t.k_offset%512==0 and t.valid_k==min(512,t.n_total-t.k_offset) and t.last==(t.k_offset+t.valid_k==t.n_total)):
        raise ValueError('K geometry/final')
    if (t.source_format,t.bank_format,t.scale_owner,t.layout,t.policy)!=('FP4_E2M1','FP8_E4M3','ROW_K32',LAYOUT,POLICY):
        raise ValueError('format/layout/scale/policy')
    if lease!=(t.epoch,t.generation):raise ValueError('lease token')
    if len(x)!=t.valid_k or len(sa)!=t.valid_k//32 or any((v&127)==127 for v in x) or 255 in sa:
        raise ValueError('activation/scale')
    if t.k_offset==0:
        if checkpoint is not None:raise ValueError('live checkpoint overwrite')
    elif checkpoint is None or checkpoint.identity!=t.identity or checkpoint.next_k!=t.k_offset or len(checkpoint.partials)!=t.rows or any(type(v)!=int or not 0<=v<2**32 for v in checkpoint.partials) or t.generation<=checkpoint.previous_generation:
        raise ValueError('checkpoint lineage')

def read_plan(t):
    groups=t.valid_k//32
    scales=[(4,row*4+g//4) for row in range(t.rows) for g in range(0,groups,4)]
    weights=[(row//4,k) for k in range(t.valid_k) for row in range(0,t.rows,4)]
    return scales+weights

class Consumer:
    """One tile, one offered/accepted read, held result, then controller done.

    Activation/scales are copied into logical private storage on submit. There
    is no implemented hardware load port or result serialization in this model.
    """
    def __init__(self):
        self.checkpoint=None;self.busy=False;self.failed=False;self.fatal=False
        self.aborted=False;self.offered=None;self.pending=None;self.result=None
        self.done=False;self.public_valid=False;self.plan=deque();self.reads=0
        self.t=None

    def submit(self,t,x,sa,lease,lease_ready=True):
        if self.busy or self.fatal or not lease_ready:return False
        validate(t,x,sa,self.checkpoint,lease)
        self.t=replace(t);self.x=bytes(x);self.sa=bytes(sa)
        self.totals=list(self.checkpoint.partials) if self.checkpoint else [0]*t.rows
        self.parts=[0]*t.rows;self.scales=[[None]*(t.valid_k//32) for _ in range(t.rows)]
        self.plan=deque(read_plan(t));self.busy=True;self.failed=False;self.aborted=False
        self.offered=self.pending=self.result=None;self.done=False;self.reads=0;self.public_valid=False
        return True

    def request(self):
        if self.offered:return self.offered
        if not self.busy or self.pending or self.result or self.done or self.aborted or self.failed or self.fatal:return None
        if self.plan:
            bank,word=self.plan.popleft()
            self.offered=Request(self.t.epoch,self.t.generation,self.reads+1,bank,word)
        return self.offered

    def accept_request(self):
        if self.offered is None or self.pending is not None:raise ProtocolFault('request handshake')
        self.pending=self.offered;self.offered=None;self.reads+=1
        return self.pending

    def reply(self,request,data,error=False):
        if self.pending is None or request!=self.pending:
            self.fatal=True;self.aborted=True;self.plan.clear();self.checkpoint=None;self.public_valid=False
            raise ProtocolFault('stale/unexpected response')
        q=self.pending;self.pending=None
        if self.aborted:return
        if error:self._fail();return
        if not 0<=data<2**32:raise ValueError('native word width')
        if q.bank==4:
            row=q.word//4;g=(q.word%4)*4
            for lane in range(4):
                if g+lane<len(self.scales[row]):
                    value=(data>>(lane*8))&255
                    if value==255:self._fail();return
                    self.scales[row][g+lane]=value
        else:
            k=q.word;group=k//32
            for lane in range(4):
                row=q.bank*4+lane
                if row>=self.t.rows:continue
                w=(data>>(lane*8))&255
                if w not in FP4_CODES:self._fail();return
                product=fp.op(nr.ref_decode(8,self.x[k]),nr.ref_decode(8,w),True)
                self.parts[row]=fp.op(self.parts[row],product)
                if k%32==31:
                    scaled=fp.op(self.parts[row],nr.ref_decode(80,self.sa[group]),True)
                    scaled=fp.op(scaled,nr.ref_decode(80,self.scales[row][group]),True)
                    self.totals[row]=fp.op(self.totals[row],scaled)
                    self.parts[row]=0
        if not self.plan:
            out=tuple(nr.bf(nr.val(v)) for v in self.totals) if self.t.last else ()
            self.result=Result(self.t.job,self.t.epoch,self.t.generation,self.t.k_offset+self.t.valid_k,self.t.last,tuple(self.totals),out)

    def _fail(self):
        self.failed=True;self.aborted=True;self.plan.clear();self.checkpoint=None;self.public_valid=False

    def accept_result(self,discard=False):
        if self.result is None:raise ProtocolFault('no result')
        r=self.result
        if self.aborted and not discard:raise ProtocolFault('cancelled result needs discard')
        self.result=None
        if discard:self.checkpoint=None;self.public_valid=False;self.aborted=True
        else:
            self.checkpoint=None if r.last else Checkpoint(self.t.identity,r.next_k,self.t.generation,r.partials)
            self.public_valid=True;self.done=True
        return r

    def ack_done(self):
        if not self.done or self.pending or self.offered or self.result:raise ProtocolFault('done before result/native drain')
        self.done=False;self.busy=False

    def stop(self):
        self.aborted=True;self.done=False;self.plan.clear();self.checkpoint=None;self.public_valid=False
        # An already offered read and held result remain until explicit drain/discard.

    @property
    def halted(self):
        return not self.fatal and not self.offered and not self.pending and self.result is None and not self.done and (not self.busy or self.aborted)

    def discard(self):
        if not self.halted:raise ProtocolFault('discard before drain/isolation')
        self.busy=False;self.aborted=False;self.failed=False
