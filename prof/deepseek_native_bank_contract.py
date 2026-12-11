#!/usr/bin/env python3
"""E68 proposed 128-bit AXI to 5x32-bit SRAM contract, event model only.

No RTL, real SRAM macro, fabric mapping, CDC or performance proof.
"""
from dataclasses import dataclass
from pathlib import Path
import deepseek_weight_image as image
import deepseek_buffer_map as buffers
import deepseek_matrix_formats as formats

ROOT=Path(__file__).resolve().parents[1]
OKAY=0;SLVERR=2;DECERR=3


@dataclass(frozen=True)
class Window:
    name:str
    base:int
    size:int


WINDOWS=tuple(Window('weight'+str(i),base,8192) for i,base in enumerate(image.BANKS))+(Window('weight_scales',image.SCALE,256),)


def decode(address,length):
    if type(address)!=int or type(length)!=int or address<0 or length<=0 or address+length>1<<64:raise ValueError('address extent')
    found=[(i,address-w.base) for i,w in enumerate(WINDOWS) if w.base<=address and address+length<=w.base+w.size]
    if len(found)!=1:raise ValueError('unmapped/cross-window')
    return found[0]


class Lease:
    """One immutable tile lease for all four weight banks and scale window.

    Planned producer completion is trusted-controller evidence, not a hardware
    byte-coverage bitmap. The checker independently verifies payload coverage.
    """
    def __init__(self):
        self.state='FREE';self.generation=0;self.epoch=0;self.tile=None
        self.expected=0;self.completed=0;self.failed=False;self.native_pending=0
        self.prior=None
    def begin(self,epoch,tile,compact,commands):
        if self.state!='FREE' or self.native_pending or not 0<epoch<1<<32 or commands<1 or self.generation==0xffffffff:raise ValueError('lease unavailable/epoch/wrap')
        self.generation+=1;self.epoch=epoch;self.tile=tuple(tile);self.compact=compact
        self.expected=commands;self.completed=0;self.failed=False;self.state='LOADING'
        return self.generation
    def allowed(self,client,token,write=False):
        if token!=self.generation or self.failed:return False
        if self.state=='LOADING':return client=='DMA'
        if self.state=='DECODING':return client=='DECODER'
        if self.state=='RUNNING':return client=='CONSUMER' and not write
        if self.state=='STOPPING':return client=='DMA' and self.prior=='LOADING'
        return False
    def cq(self,epoch,token,seq,ok):
        if self.state!='LOADING' or epoch!=self.epoch or token!=self.generation or seq!=self.completed+1 or seq>self.expected:raise ValueError('stale/out-of-order completion')
        if not ok:self.failed=True
        else:self.completed=seq
    def publish(self,quiet):
        if self.state!='LOADING' or self.failed or self.completed!=self.expected or self.native_pending or not quiet:raise ValueError('publish before commit/completion')
        self.state='DECODE_WAIT' if self.compact else 'READY'
    def claim_decoder(self,token):
        if token!=self.generation or self.state!='DECODE_WAIT':raise ValueError('decode lease')
        self.state='DECODING'
    def decoder_done(self,token):
        if token!=self.generation or self.state!='DECODING' or self.native_pending or self.failed:raise ValueError('decode pending')
        self.state='READY'
    def claim_consumer(self,token):
        if token!=self.generation or self.state!='READY' or self.failed:raise ValueError('consumer before READY')
        self.state='RUNNING'
    def release(self,token):
        if token!=self.generation or self.state!='RUNNING' or self.native_pending:raise ValueError('consumer pending/stale')
        self.state='FREE';self.tile=None
    def stop(self):
        if self.state!='STOPPING':self.prior=self.state;self.state='STOPPING'


class Bridge:
    """One AXI transaction, one W beat and one native word outstanding.

    Native response retires each write after its commit. Event latency/stalls
    are test parameters, not hardware clock-cycle estimates.
    """
    def __init__(self,lease,latency=2):
        if type(latency)!=int or latency<1:raise ValueError('native latency')
        self.lease=lease;self.latency=latency;self.memory=[bytearray([0xa5])*w.size for w in WINDOWS]
        self.tx=None;self.ops=[];self.pending=None;self.b=None;self.r=None
        self.fatal=False;self.commits=[];self.word_index=0;self.clock=0
    def quiet(self):return self.tx is None and not self.ops and self.pending is None and self.b is None and self.r is None and self.lease.native_pending==0
    def _header(self,address,size,beats):
        if not 0<=size<=4 or not 1<=beats<=16 or address<0 or address+(beats<<size)>1<<64 or address%(1<<size) or address//4096!=(address+(beats<<size)-1)//4096:
            self.fatal=True;raise ValueError('unsupported/protocol header requires isolation')
        try:decode(address,beats<<size)
        except ValueError:return DECERR
        return OKAY
    def begin(self,write,address,size,beats,token,master_quiet=False):
        if self.tx is not None or self.b is not None or self.r is not None or self.fatal:return False
        if self.lease.state=='STOPPING' and master_quiet:
            self.fatal=True;raise ValueError('late AXI after master stop ACK')
        status=self._header(address,size,beats)
        if status==OKAY and not self.lease.allowed('DMA',token,write):status=SLVERR
        self.tx=dict(write=write,address=address,size=size,beats=beats,index=0,status=status,token=token,abort=status!=OKAY)
        if not write:self._read_ops()
        return True
    def _word_ops(self,address,size,data=None,strobe=None):
        width=1<<size;lane=address&15
        legal=((1<<width)-1)<<lane
        if strobe is not None and strobe&~legal:
            self.fatal=True;raise ValueError('WSTRB outside addressed lanes')
        grouped={}
        for j in range(width):
            if strobe is not None and not (strobe>>(lane+j)&1):continue
            a=address+j;win,off=decode(a,1);key=(win,off//4*4)
            if key not in grouped:grouped[key]=dict(win=win,word=off//4*4,write=data is not None,be=0,data=0)
            op=grouped[key];op['be']|=1<<(off%4)
            if data is not None:op['data']|=((data>>(8*(lane+j)))&255)<<(8*(off%4))
        return list(grouped.values())
    def accept_w(self,data,strobe,last):
        t=self.tx
        if t is None or not t['write'] or self.ops or self.pending is not None or self.b is not None:return False
        if t['index']>=t['beats'] or last!=(t['index']+1==t['beats']):
            self.fatal=True;raise ValueError('WLAST framing requires isolation')
        address=t['address']+(t['index']<<t['size'])
        if not t['abort']:self.ops=self._word_ops(address,t['size'],data,strobe)
        t['index']+=1;self._advance();return True
    def _read_ops(self):
        t=self.tx;address=t['address']+(t['index']<<t['size'])
        self.read_data=int.from_bytes(bytes([0xcc])*16,'little')
        self.ops=[] if t['abort'] else self._word_ops(address,t['size'])
        self._advance()
    def _advance(self):
        t=self.tx
        if t is None or self.ops or self.pending is not None:return
        if t['write']:
            if t['index']==t['beats']:self.b=(t['status'],)
        else:self.r=(self.read_data,t['status'],t['index']+1==t['beats'])
    def tick(self,native_ready=True,native_rsp_ready=True,error_word=None):
        self.clock+=1
        if self.pending is None and self.ops and native_ready:
            op=self.ops.pop(0);self.pending=dict(op=op,left=self.latency,done=False)
            self.lease.native_pending+=1
        p=self.pending
        if p is not None:
            if not p['done']:
                p['left']-=1
                if p['left']==0:
                    op=p['op'];mem=self.memory[op['win']];off=op['word']
                    if op['write']:
                        # Error injection may occur after a real write: no rollback.
                        for j in range(4):
                            if op['be']>>j&1:mem[off+j]=(op['data']>>(8*j))&255
                    p['data']=int.from_bytes(mem[off:off+4],'little');p['error']=self.word_index==error_word
                    self.commits.append(dict(**op,event=self.clock,error=p['error']))
                    self.word_index+=1;p['done']=True
            if p['done'] and native_rsp_ready:
                if p['error']:
                    self.tx['status']=SLVERR;self.tx['abort']=True;self.ops=[]
                elif not p['op']['write']:
                    t=self.tx;address=t['address']+(t['index']<<t['size']);op=p['op']
                    for j in range(1<<t['size']):
                        win,off=decode(address+j,1)
                        if win==op['win'] and off//4*4==op['word']:
                            shift=8*((address&15)+j)
                            self.read_data=(self.read_data&~(255<<shift))|((p['data']>>(8*(off%4))&255)<<shift)
                self.lease.native_pending-=1;self.pending=None
        self._advance()
    def consume_b(self):
        if self.b is None:raise ValueError('B not ready')
        result=self.b;self.b=None;self.tx=None;return result
    def consume_r(self):
        if self.r is None:raise ValueError('R not ready')
        result=self.r;self.r=None;self.tx['index']+=1
        if self.tx['index']==self.tx['beats']:self.tx=None
        else:self._read_ops()
        return result
    def direct_word(self,client,token,address,write=False,data=0,be=15):
        if not self.lease.allowed(client,token,write) or not self.quiet():raise ValueError('native owner/pending')
        win,off=decode(address,4)
        if off%4:raise ValueError('native word alignment')
        if client=='DECODER' and win==4 and write:raise ValueError('decoder cannot alter scales')
        self.lease.native_pending+=1
        if write:
            for j in range(4):
                if be>>j&1:self.memory[win][off+j]=(data>>(8*j))&255
        result=int.from_bytes(self.memory[win][off:off+4],'little')
        self.lease.native_pending-=1;return result
    def stop_ack(self,master_quiet,decoder_quiet,consumer_quiet,arvalid=False,awvalid=False,wvalid=False):
        return self.lease.state=='STOPPING' and master_quiet and decoder_quiet and consumer_quiet and self.quiet() and not self.fatal and not (arvalid or awvalid or wvalid)
    def release_stop(self,**signals):
        if not self.stop_ack(**signals):raise ValueError('not drained; no bank reuse')
        self.lease.state='FREE';self.lease.tile=None


def dedicated_capacity(group):
    base,slots,events=buffers.plan('qo_logits_external',group,16,1,1,True)
    keep=[s for s in slots if not s['name'].startswith('weight_')]
    shared=formats.align(max(s['offset']+s['bytes'] for s in keep if s['pool']=='shared'))
    # Preserve other role offsets; permanent dedicated W pool cannot alias KV.
    total=shared+2048+64+base['private_reserved_bytes']+4*8192+256
    return dict(group=group,shared_preserved_span=shared,query_av_private=base['private_reserved_bytes'],
        matrix_input_output=2112,dedicated_weight_scale=33024,selected_bytes=total,
        e61_phase_reuse_bytes=image.phase_plan(group)['append_bytes'],fits_selected_512k=total<=524288,
        scope='conservative dedicated W pool, existing shared offsets retained; not whole chip')
