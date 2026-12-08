#!/usr/bin/env python3
"""E49 proposed AXI byte/burst plan and drain ledger. Software specification, not RTL."""
from dataclasses import dataclass

COPY=0;ZERO=1;INDEX_READ=2
LIMIT=1<<64

@dataclass(frozen=True)
class Request:
    kind:int
    src:int
    dst:int
    length:int
    epoch:int=1
    tag:int=0

@dataclass(frozen=True)
class Burst:
    address:int
    size:int     # AXI AxSIZE, log2 bytes/beat
    beats:int

    def beat_addresses(self):
        return [self.address+i*(1<<self.size) for i in range(self.beats)]


def span(address,length):
    if not 0<=address<LIMIT or not 0<length<=256 or address+length>LIMIT:
        raise ValueError('address/length/overflow')
    if address//4096!=(address+length-1)//4096:raise ValueError('service crosses4KiB')


def validate(req):
    if req.kind not in (COPY,ZERO,INDEX_READ):raise ValueError('kind')
    if not 1<=req.epoch<1<<32 or not 0<=req.tag<1<<32:raise ValueError('epoch/tag width')
    if req.kind!=ZERO:span(req.src,req.length)
    elif req.src:raise ValueError('unused zero source')
    if req.kind!=INDEX_READ:span(req.dst,req.length)
    elif req.dst or req.length>64:raise ValueError('index payload limit/unused dst')
    if req.kind==COPY and req.src<req.dst+req.length and req.dst<req.src+req.length:
        raise ValueError('copy alias')


def phase_plan(address,length,single=False):
    span(address,length)
    result=[]
    while length:
        if address%16==0 and length>=16:
            size=4;beats=1 if single else min(16,length//16)
        else:
            width=1
            while width<16 and width*2<=length and address%(width*2)==0:width*=2
            size=width.bit_length()-1;beats=1
        result.append(Burst(address,size,beats))
        amount=(1<<size)*beats
        assert 0<amount<=length,'non-progress/overfetch plan'
        address+=amount;length-=amount
    return result


def plan(req,single=False):
    validate(req)
    return dict(read=[] if req.kind==ZERO else phase_plan(req.src,req.length,single),
                write=[] if req.kind==INDEX_READ else phase_plan(req.dst,req.length,single))


def lanes(burst):
    """Active byte lanes for each beat. For read, these are the only meaningful bytes."""
    return [((1<<(1<<burst.size))-1)<<(a%16) for a in burst.beat_addresses()]


def ports():
    rows=[]
    def add(names,bits,direction,contract):
        for name in names.split():rows.append(dict(port=name,bits=bits,direction=direction,contract=contract,status='proposed_not_RTL'))
    add('clk_i rst_ni',1,'in','one clock; hard reset requires external bus isolation')
    add('req_valid_i',1,'in','E48 request snapshot');add('req_ready_o',1,'out','one service outstanding; no accept under quiesce/fault')
    add('req_kind_i',2,'in','COPY0/ZERO1/INDEX_READ2');add('req_epoch_i req_tag_i',32,'in','captured and returned unchanged')
    add('req_src_i req_dst_i',64,'in','byte addresses; no implicit truncation');add('req_length_i',9,'in','1..256; INDEX_READ1..64, fragments need not be multiple4')
    add('rsp_valid_o',1,'out','stable until ready; response only after drain/last B');add('rsp_ready_i',1,'in','E48 WAIT/quiesce consumer')
    add('rsp_epoch_o rsp_tag_o',32,'out','request echo');add('rsp_error_o',1,'out','nonzero response/protocol/invalid service')
    add('rsp_bytes_o',9,'out','whole service length on success; zero on any service error')
    add('rsp_indices_o',512,'out','INDEX_READ low bytes in request order; COPY/ZERO0')
    add('quiesce_i',1,'in','stop accepting; preserve already-presented AXI VALIDs')
    add('quiesce_ack_o quiescent_o',1,'out','ACK only after all irrevocable obligations and service response retire')
    add('protocol_fault_o isolation_req_o',1,'out','bad framing/ID requires explicit isolation recovery')
    add('bus_isolated_i',1,'in','external guarantee: no old R/B or writes can emerge; not a timeout')
    for ch in ('ar','aw'):
        add('m_'+ch+'addr_o',64,'out','naturally aligned to AxSIZE; logical service may be unaligned')
        add('m_'+ch+'len_o',8,'out','0..15, beats-1');add('m_'+ch+'size_o',3,'out','0..4, bytes1/2/4/8/16')
        add('m_'+ch+'burst_o',2,'out','INCR01 only');add('m_'+ch+'id_o',4,'out','fixed0')
        add('m_'+ch+'lock_o',1,'out','0, no exclusive');add('m_'+ch+'cache_o',4,'out','prototype0/non-bufferable; platform attributes require integration review')
        add('m_'+ch+'prot_o',3,'out','prototype0; platform privilege/security policy not established')
        add('m_'+ch+'valid_o',1,'out','stable header until READY, independent of channel READY')
        add('m_'+ch+'ready_i',1,'in','independent channel backpressure')
    add('m_wdata_o',128,'out','little-endian lanes from staging buffer');add('m_wstrb_o',16,'out','exact valid lanes, no RMW')
    add('m_wlast_o m_wvalid_o',1,'out','stable beat until WREADY');add('m_wready_i',1,'in','independent of AWREADY')
    add('m_rdata_i',128,'in','use only lanes allowed by ARADDR/ARSIZE');add('m_rresp_i m_bresp_i',2,'in','OKAY00 only succeeds')
    add('m_rid_i m_bid_i',4,'in','must match fixed0');add('m_rlast_i m_rvalid_i m_bvalid_i',1,'in','framing/handshake monitored')
    add('m_rready_o m_bready_o',1,'out','receive expected responses; drain even after legal response error')
    return rows


def acceptance():
    cases=[
      ('preflight','kind/length/overflow/4KiB/alias/unused fields reject before any AXI VALID'),
      ('all_lanes','source16 x destination16 x lengths1..256 exact byte sequence'),
      ('index_fragments','1..64B fragments at unaligned addresses, not only multiples4'),
      ('narrow','head/tail AxSIZE0..3, natural alignment, correct R lanes/WSTRB'),
      ('burst','aligned interior AxSIZE4/INCR/LEN0..15; exact RLAST/WLAST'),
      ('no_overfetch','logical source extent exact; no aligned line over-read'),
      ('write_guards','destination gaps/sentinels unchanged; no read-modify-write'),
      ('address64','above4GiB/Engram/highest address and no silent32bit truncation'),
      ('AR_stall','ARVALID/header stable even if quiesce arrives'),
      ('AW_W_independent','AWfirst/Wfirst/both blocked; VALID must not depend on READY'),
      ('W_stall','WDATA/WSTRB/WLAST stable and complete presented burst despite quiesce'),
      ('R_B_stall','inter-beat delays, R/B response delays, rsp backpressure'),
      ('read_error','RRESP error on first/middle/last beat: finish promised burst, no destination write'),
      ('write_error','BRESP error after partial writes: whole service error/bytes0; no next burst'),
      ('early_B','B before AW handshake or final W handshake is protocol fault'),
      ('RLAST','early/missing/extra RLAST cannot be declared drained by beat count alone'),
      ('ID_response','wrong/unsolicited RID/BID quarantined; no success'),
      ('response_hold','epoch/tag/bytes/index response stable until ready'),
      ('quiesce_AR_R','reset under AR stall/R wait drains entire committed read obligation'),
      ('quiesce_AW_W_B','reset with AW-only/W-only/partial-W/B-wait still completes AW+all W+B'),
      ('quiesce_response','service response retires before ACK; ACK held until request drops'),
      ('timeout','timeout reports lack of progress, never proves drain or withdraws VALID'),
      ('isolation','bad framing/wrongID needs external bus isolation guarantee before reset reuse'),
      ('frontend_joint','E48 command/CQ/gather/reset tests repeated through real transport RTL'),
      ('performance_later','no128 pipeline/timing/BW claims from single service serial read/write')]
    return [dict(id=f'BT-{i:02d}',area=a,required=r,status='planned_RTL_not_run') for i,(a,r) in enumerate(cases,1)]


class DrainLedger:
    """Software specification of irrevocable VALID/response obligations, not an AXI simulator.
    Each ar/aw tuple represents one proposed burst; W tracks the single write burst.
    """
    def __init__(self):
        self.ar=None;self.aw=None;self.read_left=0
        self.write_active=False;self.aw_taken=False;self.w_left=0;self.b_owed=False
        self.valid={};self.quiesce=False;self.response_owed=False;self.protocol_fault=False
    def present(self,channel,payload):
        assert channel in ('AR','AW','W')
        if channel in self.valid:assert self.valid[channel]==payload,'VALID payload changed'
        else:
            assert not self.quiesce or (channel in ('AW','W') and self.write_active),'new burst under quiesce'
            if channel=='AR':assert self.read_left==0 and not self.write_active;self.ar=payload
            if channel in ('AW','W') and not self.write_active:
                assert self.read_left==0 and 'AR' not in self.valid
                self.write_active=True;self.w_left=payload['beats'];self.b_owed=True
            self.valid[channel]=dict(payload)
    def withdraw(self,channel):
        assert channel not in self.valid,'cannot withdraw presented VALID'
    def accept(self,channel):
        payload=self.valid.pop(channel)
        if channel=='AR':self.read_left=payload['beats']
        if channel=='AW':self.aw_taken=True
        if channel=='W':
            assert self.w_left>0 and bool(payload['last'])==(self.w_left==1)
            self.w_left-=1
    def read_beat(self,last,response=0,rid=0):
        if self.read_left==0 or rid!=0 or bool(last)!=(self.read_left==1):self.protocol_fault=True
        if self.read_left:self.read_left-=1
        # response errors do not discard future beats, nor imply a framing fault.
        return response==0 and not self.protocol_fault
    def write_response(self,bid=0):
        if not self.b_owed or not self.aw_taken or self.w_left or bid!=0:
            self.protocol_fault=True;return
        self.b_owed=False;self.write_active=False;self.aw_taken=False
    def drained(self):
        return not (self.valid or self.read_left or self.write_active or self.b_owed or self.response_owed or self.protocol_fault)
    def timeout(self):
        return False # no timeout value proves isolation/drain
    def isolate(self,guaranteed):
        assert guaranteed,'external bus isolation required'
        self.valid.clear();self.read_left=0;self.write_active=False;self.b_owed=False
        self.aw_taken=False;self.response_owed=False;self.protocol_fault=False
    def ack(self):
        assert self.quiesce and self.drained(),'early quiesce ACK'
        return True
