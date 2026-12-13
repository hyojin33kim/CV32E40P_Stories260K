#!/usr/bin/env python3
"""E75 executable software-contract checks and mutation-qualified sensitivity tables."""
import argparse
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import random
import types
import deepseek_shared_ddr as m
ROOT=Path(__file__).resolve().parents[1]
NAMES=['deepseek_shared_ddr_topologies.csv','deepseek_shared_ddr_capacities.csv','deepseek_shared_ddr_schedules.csv','deepseek_shared_ddr_buffers.csv','deepseek_shared_ddr_run.json']

def deny(mod,fn):
    try:fn()
    except mod.GateError:return
    raise AssertionError('unsafe operation accepted')

def contract(mod):
    bad=[('drained',dict(reads=1)),('drained',dict(writes=1)),('drained',dict(write_recovered=False)),
         ('parked',dict(banks_closed=False)),('parked',dict(timing_elapsed=False)),('parked',dict(refresh_safe=False)),
         ('released',dict(old_phy_released=False)),('guarded',dict(guard_elapsed=False)),('guarded',dict(clock_safe=False)),
         ('grant',dict(training_ready=False)),('grant',dict(dram_profile_compatible=False))]
    stages=['drained','parked','released','guarded','grant','resumed'];count=0
    for name,kwargs in bad:
        p=mod.Pair(3);t=p.request(1)
        for previous in stages[:stages.index(name)]:getattr(p,previous)(t)
        before=copy.deepcopy(p.__dict__)
        deny(mod,lambda:getattr(p,name)(t,**kwargs));assert before==p.__dict__;count+=1
    for index,name in enumerate(stages):
        for wrong in ((9,1,0,1),(3,0,0,1),(3,1,1,0)):
            p=mod.Pair(3);t=p.request(1)
            for previous in stages[:index]:getattr(p,previous)(t)
            deny(mod,lambda:getattr(p,name)(wrong));count+=1
        p=mod.Pair(3);t=p.request(1)
        for previous in stages[:index]:getattr(p,previous)(t)
        p.fault();deny(mod,lambda:getattr(p,name)(t));assert len(p.drivers)<=1;count+=1
    p=mod.Pair(0);t=p.request(1)
    deny(mod,lambda:p.write(0,(1,0,0),[42]));count+=1  # no new work after quiesce
    # An admitted write MUST still finish during DRAIN, without admitting another write.
    p=mod.Pair(0);p.write(0,(7,0,0),[42,0xffffffff]);t=p.request(1)
    deny(mod,lambda:p.drained(t));count+=1
    p.complete_write(0);deny(mod,lambda:p.drained(t));count+=1
    deny(mod,lambda:p.publish(0,write_visible=False));count+=1
    deny(mod,lambda:p.publish(0,write_recovered=False));count+=1
    p.publish(0)
    deny(mod,lambda:p.read(0,(7,0,0)));count+=1
    for name in stages:getattr(p,name)(t)
    deny(mod,lambda:p.read(1,(8,0,0)));count+=1
    deny(mod,lambda:p.read(0,(7,0,0)));count+=1
    deny(mod,lambda:p.consume(1,(7,0,0)));count+=1
    deny(mod,lambda:p.write(1,(8,0,0),[5]));count+=1
    assert p.read(1,(7,0,0))==[42,0xffffffff]
    deny(mod,lambda:p.consume(1,(7,0,0),sram_copy_complete=False));count+=1
    mod.handoff(p,0);deny(mod,lambda:p.consume(0,(7,0,0)));count+=1
    mod.handoff(p,1);p.consume(1,(7,0,0));mod.handoff(p,0)
    # Completed read does not make an old epoch ACK valid for the next handoff.
    current=p.request(1);deny(mod,lambda:p.drained(t));count+=1
    assert current[1]>t[1]
    # Wrong shape and uint32 payload are rejected, including invalid root partials.
    for partials in ([[1]],[[1],[1,2]],[[-1],[0]],[[True],[0]]):
        deny(mod,lambda:mod.collective(partials));count+=1
    return count

def transport(mod,full=False):
    cases=0;turns=0;messages=0
    widths=(1,17,5120) if full else (1,17)
    for n in (2,4,8,16):
        for width in widths:
            for seed in (1,2,3) if full else (1,):
                rng=random.Random(7000+seed+n+width)
                partials=[[rng.randrange(2**32) for _ in range(width)] for _ in range(n)]
                expected=[sum(p[j] for p in partials)%2**32 for j in range(width)]
                got,r=mod.collective(partials,seed)
                assert got==[expected]*n
                assert r['messages']==2*(n-1) and r['handoffs']==4*(n-1)
                assert r['payload_ddr_bytes']==4*(n-1)*width*4
                assert all(len(e['drivers'])<=1 for e in r['events'])
                cases+=1;turns+=r['handoffs'];messages+=r['messages']
    return dict(collectives=cases,handoffs=turns,messages=messages)

def resource(mod):
    t=mod.topology(8,16);assert t['physical_ddrs']==14 and t['total_bytes']==224_000_000_000 and t['raw_Bps']==784_000_000_000
    assert t['average_ddrcs_per_tile']==1.75
    c=mod.capacity_rows();assert len(c)==8
    assert [r['minimum_open_chain_tiles'] for r in c]==[11,17,6,9,10,16,6,9]
    s=mod.schedule(8,20480,1)
    assert s['ddr_bytes_per_collective']==573440 and s['handoffs_per_collective']==28
    assert math.isclose(s['collective_data_us'],6.4) and math.isclose(s['collective_serial_us'],34.4)
    assert math.isclose(s['exchange_us_per_token'],2752)
    assert math.isclose(s['ideal_balanced_weight_us'],15_787_737_088/627200)
    b=mod.buffer_budget(16,10**6,20480,100)
    assert b['prefetch_bytes']==17940480 and b['transport_reserved_bytes']==122880
    assert b['named_total_bytes']==18407424 and not b['named_roles_fit']
    assert mod.buffer_budget(32,10**6,20480,100)['named_roles_fit']
    assert not b['whole_chip_fit_verified'] and not s['performance_measured']
    assert not mod.buffer_budget(128,10**6,20480,1000)['named_roles_fit']
    for fn in (lambda:mod.topology(1,16),lambda:mod.schedule(8,0,1),lambda:mod.schedule(8,20480,-1),
               lambda:mod.schedule(8,20480,1,eff=0),lambda:mod.buffer_budget(8,10**6,20480,1)):
        deny(mod,fn)


def mutations():
    source=(ROOT/'prof/deepseek_shared_ddr.py').read_text()
    faults=[
      ('duplicate_ddr','pairs=n-1;ddrs=2*pairs','pairs=n-1;ddrs=4*n'),
      ('chain_endpoints','pairs=n-1;','pairs=n;'),
      ('bit_byte','7_000_000_000*64//8','7_000_000_000*64//4'),
      ('omit_ddr_read','data_bytes=4*edges*payload_bytes','data_bytes=2*edges*payload_bytes'),
      ('omit_return_handoff','turns=4*edges','turns=2*edges'),
      ('private_ddr_scaling','weight_us=wload/(edges*per_pair)','weight_us=wload/(n*per_pair)'),
      ('half_blackout',"blackout=2*Decimal(str(handoff_us))","blackout=Decimal(str(handoff_us))"),
      ('buffer_alias','transport=6*payload_bytes','transport=3*payload_bytes'),
      ('refresh_gate','and timing_elapsed and refresh_safe','and timing_elapsed'),
      ('driver_release','self.drivers.clear();self.owner=None','self.owner=None'),
      ('stale_ack','require(ticket==self.pending,','require(True,'),
      ('training_gate','and training_ready and dram_profile_compatible','and dram_profile_compatible'),
      ('publish_visibility','and write_visible and write_recovered',''),
      ('message_identity',"self.mailbox['published'] and self.mailbox['label']==label","self.mailbox['published']"),
      ('early_reuse',"and sram_copy_complete,'consumer",",'consumer"),
      ('broadcast_payload','values[i+1]=exchange(edges[i],0,(collective_id,1,i),values[i],events)','values[i+1]=values[i+1]'),
    ]
    detected=[]
    for name,old,new in faults:
        assert source.count(old)==1,(name,source.count(old))
        mod=types.ModuleType('e75_mutant');mod.__file__=str(ROOT/'prof/deepseek_shared_ddr.py')
        # dataclasses resolves the module through sys.modules.
        import sys
        sys.modules[mod.__name__]=mod
        exec(compile(source.replace(old,new),mod.__file__,'exec'),mod.__dict__)
        try:resource(mod);contract(mod);transport(mod)
        except (AssertionError,mod.GateError):detected.append(name)
        else:raise AssertionError('undetected semantic mutation '+name)
    return detected


def main():
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True);a=p.parse_args();a.work.mkdir(parents=True,exist_ok=True)
    for name in NAMES:(ROOT/'prof'/name).unlink(missing_ok=True)
    files=['prof/deepseek_v1_budgets.csv','prof/deepseek_shared_ddr.py','prof/check_deepseek_shared_ddr.py','prof/deepseek_budget.py','prof/deepseek_system_envelope.py','prof/deepseek_matrix_inventory.csv']
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files}
    anchor=list(csv.DictReader((ROOT/'prof/deepseek_v1_budgets.csv').open()))
    assert int(anchor[1]['weight_scale_bytes_per_token'])==15787737088 and anchor[1]['layout']=='E61_compact_weight_replacement_only'
    assert m.budget.D==5120 and m.budget.HC==4,'model-specific constants require reprofile'
    gates=contract(m);result=transport(m,True);resource(m);faults=mutations();tables=m.tables()
    for key,name in zip(('topologies','capacities','schedules','buffers'),NAMES):
        rows=tables[key]
        with (ROOT/'prof'/name).open('w') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    assert hashes=={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in files}
    run=dict(experiment='E75',scope='abstract software shared-DDR physical ownership and opaque-u32 linear TP exchange; no PHY/RTL/FP arithmetic',
        protocol_rejections=gates,transport=result,semantic_mutations_detected=faults,table_rows={k:len(v) for k,v in tables.items()},
        source_sha256=hashes,owner_inputs=dict(no_dedicated_ddr=True,ddrcs_per_edge=2,ddrc_data_bits=64,rate_Gbps_per_bit=7,
          capacity_per_ddrc_options=[16,32],sram_options=[16,32,64,128],weight_KV_in_ddr=True,
          separate_data_link_assumed=False,tp='linear reduce/broadcast via DDR write-handoff-read'),
        endpoint_configuration_confirmed=False,one_way_handoff_measured=False,PHY_SI_training_verified=False,
        timing_flags_are_abstract_external_preconditions=True,model_collective_count_verified=False,
        FP_numeric_policy_adopted=False,R02_closed=False,whole_chip_sram_fit_verified=False,
        production_changed=False,quick_rerun=False,prior_quick='E73 existing production50/50 OK exit0 delta0, historical only')
    (ROOT/'prof'/NAMES[-1]).write_text(json.dumps(run,indent=2)+'\n')
    _,trace=m.collective([[1,2,0xffffffff],[3,4,1],[5,6,2],[7,8,3]],75)
    (a.work/'protocol_trace.json').write_text(json.dumps(trace,indent=2)+'\n')
    print(f'PASS E75 protocol invalid/late/fault guards{gates}; opaque-u32 collectives{result["collectives"]}/messages{result["messages"]}/handoffs{result["handoffs"]}')
    print(f'PASS semantic source mutations{len(faults)}: '+','.join(faults))
    print('PASS table rows '+json.dumps(run['table_rows'],sort_keys=True)+'; source6 hashes; integer transport only')
    print('Open-chain8 example: physical DDR14, raw784GB/s total, not 16/896; endpoints unconfirmed. Interior tile occupancy2 DDRCs raw112GB/s; assumed80%=89.6GB/s before handoff.')
    print('TP8 payload20480B h1us example: collective DDR573440B/handoffs28/data6.4us+handoff28us; illustrative80collectives=>2752us/token exchange, no compute/other traffic.')
    print('SRAM h100us/payload20480B example: named18407424B, does not fit16MB; fits32MB named roles only; no SRAM selection/physical whole-chip claim.')
    print('OPEN physical dual-PHY/clock/refresh/training/SI, endpoints, actual TP numerical schedule/compute/overlap/shard balance, SRAM ports/ECC, model accuracy/tps. No RTL/GPU/download/install/production changes; quick not rerun.')

if __name__=='__main__':main()
