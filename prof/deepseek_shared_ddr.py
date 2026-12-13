#!/usr/bin/env python3
"""E75 abstract two-master shared-DDR contract and open-chain TP sensitivity.
Software protocol only: no DDR device timing, PHY/clock/training or FP arithmetic proof.
"""
from dataclasses import dataclass,field
from decimal import Decimal,ROUND_CEILING
import deepseek_budget as budget
import deepseek_system_envelope as system

RAW_DDRC_BPS=7_000_000_000*64//8
PAIR_RAW_BPS=2*RAW_DDRC_BPS
WORKSPACE=344064  # historical E44 named data roles; not whole-chip sizing

class GateError(ValueError):pass

def require(condition,message):
    if not condition:raise GateError(message)

@dataclass
class Pair:
    """One edge, its two DDR channels leased as a pair (proposed granularity)."""
    edge:int
    owner:int=0                 # local0=left, local1=right
    epoch:int=0
    state:str='OWNED'
    drivers:set=field(default_factory=lambda:{0})
    pending:object=None
    writing:object=None
    mailbox:object=None
    handoffs:int=0
    traffic:int=0

    def access(self,side,completion=False):
        require((self.state=='OWNED' or (completion and self.state=='DRAIN')) and self.owner==side and self.drivers=={side},'not current ready owner')

    def request(self,target):
        require(self.state=='OWNED' and target in (0,1) and target!=self.owner,'handoff admission')
        self.pending=(self.edge,self.epoch+1,self.owner,target)
        self.state='DRAIN'
        return self.pending

    def ack(self,ticket):
        require(ticket==self.pending,'stale/wrong edge or epoch acknowledgement')

    def drained(self,ticket,reads=0,writes=0,write_recovered=True):
        self.ack(ticket)
        require(self.state=='DRAIN' and reads==0 and writes==0 and self.writing is None and (self.mailbox is None or self.mailbox['published']) and write_recovered,'DDR operations not drained')
        self.state='PARK'

    def parked(self,ticket,banks_closed=True,timing_elapsed=True,refresh_safe=True):
        self.ack(ticket)
        require(self.state=='PARK' and banks_closed and timing_elapsed and refresh_safe,'DRAM common state not safe')
        self.state='RELEASE'

    def released(self,ticket,old_phy_released=True):
        self.ack(ticket)
        require(self.state=='RELEASE' and old_phy_released,'old PHY still driving')
        self.drivers.clear();self.owner=None;self.state='GUARD'

    def guarded(self,ticket,guard_elapsed=True,clock_safe=True):
        self.ack(ticket)
        require(self.state=='GUARD' and not self.drivers and guard_elapsed and clock_safe,'electrical guard/clock not established')
        self.state='GRANT'

    def grant(self,ticket,training_ready=True,dram_profile_compatible=True):
        self.ack(ticket)
        require(self.state=='GRANT' and not self.drivers and training_ready and dram_profile_compatible,'PHY resume qualification missing')
        self.owner=ticket[3];self.drivers.add(self.owner);self.state='RESUME'

    def resumed(self,ticket):
        self.ack(ticket)
        require(self.state=='RESUME' and self.drivers=={self.owner},'resume state')
        self.epoch=ticket[1];self.pending=None;self.state='OWNED';self.handoffs+=1

    def fault(self):
        # No software timeout can establish physical isolation. Do not grant peer.
        self.state='FAULT'

    def write(self,side,label,words):
        self.access(side)
        require(self.writing is None and self.mailbox is None,'mailbox reused before consume acknowledgement')
        require(isinstance(label,tuple) and len(label)==3 and all(type(v)==int and v>=0 for v in label),'message identity')
        require(bool(words) and all(type(v)==int and 0<=v<2**32 for v in words),'opaque uint32 payload')
        self.writing=(label,tuple(words))

    def complete_write(self,side):
        self.access(side,completion=True)
        require(self.writing is not None,'no write')
        self.traffic+=4*len(self.writing[1])
        self.mailbox=dict(label=self.writing[0],words=self.writing[1],published=False,read=False,writer=side)
        self.writing=None

    def publish(self,side,write_visible=True,write_recovered=True):
        self.access(side,completion=True)
        require(self.mailbox is not None and self.writing is None and write_visible and write_recovered,'write not globally visible/recovered')
        require(self.mailbox['writer']==side and not self.mailbox['published'],'publication owner/state')
        self.mailbox['published']=True

    def read(self,side,label):
        self.access(side)
        require(self.mailbox is not None and self.mailbox['published'] and self.mailbox['label']==label and self.mailbox['writer']!=side and not self.mailbox['read'],'message not committed or wrong identity')
        self.mailbox['read']=True;self.mailbox['reader']=side;self.traffic+=4*len(self.mailbox['words'])
        return list(self.mailbox['words'])

    def consume(self,side,label,sram_copy_complete=True):
        self.access(side)
        require(self.mailbox is not None and self.mailbox['label']==label and self.mailbox['read'] and self.mailbox.get('reader')==side and sram_copy_complete,'consumer has not captured payload')
        self.mailbox=None


def handoff(pair,target,events=None):
    if pair.owner==target:
        pair.access(target);return
    t=pair.request(target)
    for fn in (pair.drained,pair.parked,pair.released,pair.guarded,pair.grant,pair.resumed):
        fn(t)
        if events is not None:events.append(dict(edge=pair.edge,epoch=t[1],state=pair.state,drivers=sorted(pair.drivers)))


def exchange(pair,sender,label,words,events):
    receiver=1-sender
    handoff(pair,sender,events)
    pair.write(sender,label,words);pair.complete_write(sender);pair.publish(sender)
    handoff(pair,receiver,events)
    got=pair.read(receiver,label);pair.consume(receiver,label)
    handoff(pair,0,events)       # home=left; restore after each message
    return got


def collective(partials,collective_id=0):
    """Serialized linear reduce-to-left then broadcast; opaque u32 modulo sum only.
    All TP local partials already in SRAM. This does NOT model producing them.
    """
    require(len(partials)>=2 and len({len(p) for p in partials})==1 and bool(partials[0]),'collective shape')
    require(all(type(v)==int and 0<=v<2**32 for p in partials for v in p),'opaque u32 partials')
    edges=[Pair(i) for i in range(len(partials)-1)];events=[];values=[list(p) for p in partials]
    for i in range(len(partials)-2,-1,-1):
        received=exchange(edges[i],1,(collective_id,0,i),values[i+1],events)
        values[i]=[(a+b)&0xffffffff for a,b in zip(values[i],received)]
    for i in range(len(partials)-1):
        values[i+1]=exchange(edges[i],0,(collective_id,1,i),values[i],events)
    require(all(p.owner==0 and p.state=='OWNED' and p.mailbox is None and len(p.drivers)==1 for p in edges),'collective did not restore home ownership')
    return values,dict(messages=2*(len(partials)-1),handoffs=sum(p.handoffs for p in edges),
        payload_ddr_bytes=sum(p.traffic for p in edges),events=events)


def topology(n,capacity_gb,unit=10**9):
    require(type(n)==int and n>=2 and capacity_gb in (16,32) and unit in (10**9,2**30),'topology input')
    pairs=n-1;ddrs=2*pairs
    return dict(tiles=n,edges=pairs,physical_ddrs=ddrs,capacity_label=capacity_gb,capacity_unit='GB' if unit==10**9 else 'GiB',
        total_bytes=ddrs*capacity_gb*unit,raw_Bps=ddrs*RAW_DDRC_BPS,
        average_ddrcs_per_tile=ddrs/n,endpoints='owner-confirmed chain count 2(N-1); count each shared pair once')


def capacity_rows():
    inv=system.inventory();out=[]
    for unit in (10**9,2**30):
        for cap in (16,32):
            for scope,need in (('historical_matrix_only',inv['matrix_capacity']),('historical_matrix_lookup',inv['matrix_capacity']+inv['lookup_capacity'])):
                pairs=(need+2*cap*unit-1)//(2*cap*unit)
                out.append(dict(scope=scope,ddrc_capacity=cap,unit='GB' if unit==10**9 else 'GiB',static_enumerated_bytes=need,
                    minimum_open_chain_tiles=pairs+1,physical_ddrs=2*pairs,
                    excludes_runtime_layout_headroom=True,physical_fit_verified=False))
    return out


def schedule(n,payload_bytes,handoff_us,eff=0.8,collectives_per_token=80):
    require(type(n)==int and n>=2 and type(payload_bytes)==int and payload_bytes>0 and payload_bytes%4==0,'schedule shape')
    require(0<eff<=1 and handoff_us>=0 and type(collectives_per_token)==int and collectives_per_token>0,'schedule timing')
    per_pair=PAIR_RAW_BPS*eff;edges=n-1
    data_bytes=4*edges*payload_bytes;turns=4*edges
    data_us=data_bytes/per_pair*1e6;turn_us=turns*handoff_us
    # Optimistic physically balanced weights across edge pairs; no compute term.
    wload=15_787_737_088  # E61 compact weight+scale term in E74; not total traffic
    weight_us=wload/(edges*per_pair)*1e6
    return dict(tiles=n,payload_bytes=payload_bytes,handoff_us=handoff_us,efficiency=eff,
        assumed_collectives_per_token=collectives_per_token,ddr_bytes_per_collective=data_bytes,handoffs_per_collective=turns,
        collective_data_us=data_us,collective_handoff_us=turn_us,collective_serial_us=data_us+turn_us,
        exchange_us_per_token=(data_us+turn_us)*collectives_per_token,
        ideal_balanced_weight_us=weight_us,
        illustrative_weight_plus_exchange_us=weight_us+(data_us+turn_us)*collectives_per_token,
        compute_and_other_traffic_included=False,overlap_assumed=False,performance_measured=False)


def buffer_budget(sram_mb,unit,payload_bytes,handoff_us,peer_dwell_us=0,eff=0.8):
    require(sram_mb in (16,32,64,128) and unit in (10**6,2**20) and payload_bytes>0 and handoff_us>=0 and peer_dwell_us>=0 and 0<eff<=1,'buffer input')
    rate=Decimal(PAIR_RAW_BPS)*Decimal(str(eff))/Decimal(10**6)
    # One borrower read OR write, two complete one-way handoffs, peer SRAM dwell.
    blackout=2*Decimal(str(handoff_us))+Decimal(payload_bytes)/rate+Decimal(str(peer_dwell_us))
    prefetch=int((rate*blackout).to_integral_value(rounding=ROUND_CEILING))
    transport=6*payload_bytes  # three disjoint roles for each neighbor; conservative reservation
    total=WORKSPACE+transport+prefetch
    return dict(sram_option=sram_mb,unit='MB' if unit==10**6 else 'MiB',sram_bytes=sram_mb*unit,
        payload_bytes=payload_bytes,handoff_us=handoff_us,peer_dwell_us=peer_dwell_us,
        assumed_consumption_Bps=int(rate*10**6),pair_blackout_us=float(blackout),prefetch_bytes=prefetch,
        transport_reserved_bytes=transport,historical_workspace_bytes=WORKSPACE,named_total_bytes=total,
        named_roles_fit=total<=sram_mb*unit,whole_chip_fit_verified=False,metadata_ecc_math_ports_included=False)


def tables():
    # D from historical source/config transcriptions; sizes are wire candidates, not adopted numeric policy.
    payloads=(budget.D*2,budget.D*4,budget.D*budget.HC*4)
    schedules=[schedule(n,p,h,e,c) for n in (2,4,8,16) for p in payloads for h in (0,0.1,1,10,100)
               for e in (0.5,0.8) for c in (40,80,160)]
    buffers=[buffer_budget(s,u,p,h,d) for s in (16,32,64,128) for u in (10**6,2**20)
             for p in payloads for h in (0.1,1,10,100,1000) for d in (0,10)]
    topologies=[topology(n,c,u) for n in (2,4,8,16) for c in (16,32) for u in (10**9,2**30)]
    return dict(topologies=topologies,capacities=capacity_rows(),schedules=schedules,buffers=buffers)
