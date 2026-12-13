#!/usr/bin/env python3
"""E76 checks unknown-latency handling and inverse E75 communication budgets."""
import copy
import csv
import hashlib
import json
import math
from pathlib import Path
import types
import deepseek_phy_handoff as m
ROOT=Path(__file__).resolve().parents[1]
OUTPUTS=['deepseek_phy_questions.csv','deepseek_phy_h_budgets.csv','deepseek_phy_qualification.json','deepseek_phy_handoff_run.json']

def rejects(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('invalid input accepted')


def check(mod):
    b=mod.bounds(mod.template());assert not b['components_complete'] and b['lower_us'] is None and b['upper_us'] is None
    assert not b['actual_handoff_bound_verified'] and not b['two_phy_support_established']
    r=mod.template();r[0].update(min_us=1,max_us=2)
    b=mod.bounds(r);assert b['upper_us'] is None and b['known_component_max_sum_us']==2
    for i,s in enumerate(r):s.update(min_us=(i+1)/10,max_us=(i+1)/5)
    b=mod.bounds(r);assert b['components_complete'] and b['lower_us']==2.1 and b['upper_us']==4.2
    assert not b['actual_handoff_bound_verified'] and not b['two_phy_support_established']
    count=0
    for lo,hi in ((-1,1),(2,1),(0,float('inf')),(float('nan'),1),(True,1),(1,None)):
        bad=copy.deepcopy(r);bad[0].update(min_us=lo,max_us=hi);rejects(lambda:mod.bounds(bad));count+=1
    bad=copy.deepcopy(r);bad[0]['stage']=bad[1]['stage'];rejects(lambda:mod.bounds(bad));count+=1
    rejects(lambda:mod.bounds(r[:-1]));count+=1
    for t,expected in ((1,44.41428571428571),(10,4.235714285714286),(100,0.21785714285714286)):
        b=mod.handoff_budget(8,20480,80,t,0.1)
        assert math.isclose(b['required_oneway_h_max_us'],expected,rel_tol=1e-12)
        assert b['handoffs_per_collective']==28 and math.isclose(b['data_us_per_collective'],6.4)
        assert not b['product_target_approved'] and not b['actual_handoff_bound_verified'] and not b['performance_measured']
        # Forward-check against independent existing E75 schedule at the computed boundary.
        forward=mod.shared.schedule(8,20480,b['required_oneway_h_max_us'],collectives_per_token=80)
        assert math.isclose(forward['exchange_us_per_token'],b['allocated_exchange_us_per_token'],rel_tol=1e-12)
    b=mod.handoff_budget(16,81920,160,100,0.1)
    assert not b['data_only_fits_budget'] and b['required_oneway_h_max_us'] is None
    for args in ((1,20480,80,1,.1),(8,0,80,1,.1),(8,20480,0,1,.1),(8,20480,80,0,.1),
                 (8,20480,80,1,0),(8,20480,80,1,1.1),(8,20480,80,float('nan'),.1)):
        rejects(lambda:mod.handoff_budget(*args));count+=1
    q=mod.questions();assert len(q)==9 and all(r['status']=='unknown' and r['physical_support_established'] is False for r in q)
    return count


def mutations():
    source=(ROOT/'prof/deepseek_phy_handoff.py').read_text()
    faults=[
       ('unknown_zero','upper_us=float(upper) if not missing else None','upper_us=float(upper)'),
       ('false_measured','actual_handoff_bound_verified=False,two_phy_support_established=False','actual_handoff_bound_verified=True,two_phy_support_established=False'),
       ('component_max','upper+=Decimal(str(hi))','upper+=Decimal(str(lo))'),
       ('missing_duplicate',"or {r['stage'] for r in rows}!=set(STAGES)",''),
       ('omit_read','turns=4*(tiles-1)','turns=2*(tiles-1)'),
       ('omit_count','available_us/Decimal(collectives_per_token)','available_us'),
       ('budget_fraction','Decimal(10**6)*Decimal(str(comm_fraction))/Decimal(str(target_tps))','Decimal(10**6)/Decimal(str(target_tps))'),
       ('negative_clamp','required_oneway_h_max_us=float(headroom/Decimal(turns)) if headroom>=0 else None','required_oneway_h_max_us=max(0,float(headroom/Decimal(turns)))'),
       ('false_product','product_target_approved=False','product_target_approved=True'),
    ]
    detected=[]
    for name,old,new in faults:
        assert source.count(old)==1,(name,source.count(old))
        mod=types.ModuleType('e76_mutant');exec(compile(source.replace(old,new),str(ROOT/'prof/deepseek_phy_handoff.py'),'exec'),mod.__dict__)
        try:check(mod)
        except AssertionError:detected.append(name)
        else:raise AssertionError('undetected semantic mutation '+name)
    return detected


def main():
    for name in OUTPUTS:(ROOT/'prof'/name).unlink(missing_ok=True)
    paths=['prof/deepseek_phy_handoff.py','prof/check_deepseek_phy_handoff.py','prof/deepseek_shared_ddr.py']
    hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}
    n=check(m);faults=mutations();tables=[m.questions(),m.budgets()]
    for name,rows in zip(OUTPUTS,tables):
        with (ROOT/'prof'/name).open('w') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    qualification=dict(scope='vendor qualification preparation; target IP/version not supplied in this session',
        public_sources_reviewed_on='2026-12-13',sources=m.SOURCES,questions=m.questions(),component_template=m.template(),
        actual_pair_handoff_bounds=m.bounds(m.template()),actual_phy_support='not established, not proven unsupported',
        trained_state_switching_is_pair_handoff=False,DFI_compliance_proves_dual_master=False,
        vendor_contacted=False,ip_code_downloaded=False,rtl_or_phy_executed=False,R02_closed=False)
    (ROOT/'prof'/OUTPUTS[2]).write_text(json.dumps(qualification,indent=2)+'\n')
    run=dict(experiment='E76',invalid_input_guards=n,semantic_mutations_detected=faults,questions=9,budget_rows=len(tables[1]),
        source_sha256=hashes,public_sources=len(m.SOURCES),actual_handoff_lower_us=None,actual_handoff_upper_us=None,
        actual_IP_support_verified=False,hardware_executed=False,production_changed=False,quick_rerun=False)
    (ROOT/'prof'/OUTPUTS[3]).write_text(json.dumps(run,indent=2)+'\n')
    assert hashes=={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in paths}
    print(f'PASS E76 interval/inverse-budget checks; invalid guards{n}; semantic mutations{len(faults)}: '+','.join(faults))
    print(f'PASS public source references4/vendor questions9/conditional h budget rows{len(tables[1])}; source3 hashes')
    print('TP8/P20480/C80/communication fraction10% example: target1/10/100tps => required h_max44.414285714/4.235714286/0.217857143us; requirements, not measured latency or approved product targets.')
    print('OPEN target DDRC/PHY IP+version, explicit dual-PHY topology support, pin release/clock/refresh/context/data preservation/PVT bounds. Actual h lower/upper unknown (null), never zero.')
    print('Public trained-state switching<3us is not pair ownership handoff. No vendor contact/IP download/RTL/PHY/GPU execution; production unchanged, quick not rerun.')

if __name__=='__main__':main()
