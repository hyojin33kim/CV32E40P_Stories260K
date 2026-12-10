#!/usr/bin/env python3
"""E56 FP8xFP8 candidate and P0 representative mapping: offline only."""
import ast
import csv
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import re
import subprocess

import check_deepseek_numeric_ref as nr
import deepseek_fp8_mapping as mp
from deepseek_source_audit import ROOT,audit,load_manifest
from deepseek_numeric_gates import source_contracts

WORK=ROOT/'.scratch/deepseek_p0_mapping_e56'


def build(opt='O2',mutation=None):
    path=WORK/('fp8_'+opt+('_'+mutation if mutation else '')+'.so')
    flags=['-'+opt,'-std=c11','-ffp-contract=off','-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math','-shared','-fPIC']
    if mutation:flags+=['-DMUT8_'+mutation]
    subprocess.run(['cc',*flags,str(ROOT/'prof/deepseek_fp8_ref.c'),'-lm','-o',str(path)],check=True)
    asm=subprocess.check_output(['objdump','-d',str(path)],text=True)
    assert not re.search(r'\b(?:v?fmadd\w*|v?fmsub\w*|v?fnmadd\w*|v?fnmsub\w*)\b',asm)
    return mp.c_load(path)


def inputs():
    rng=random.Random(5401);cases=[]
    for k in (32,64,96,512,640,1280,20480):
        a=[rng.randrange(127)|(128 if rng.randrange(2) else 0) for _ in range(k)]
        w=[rng.randrange(127)|(128 if rng.randrange(2) else 0) for _ in range(k)]
        sa=[rng.randrange(122,132) for _ in range(k//32)];sw=[rng.randrange(121,130) for _ in range(k//32)]
        cases.append(dict(id='random_'+str(k),a=a,w=w,sa=sa,sw=sw))
    for name,a,w,sa,sw in (
        ('signed_zero',[128]*32,[128]*32,[127],[127]),
        ('cancel',[126]*15+[254]*15+[1,0],[56]*32,[127],[127]),
        ('tiny',[1]+[0]*31,[1]+[0]*31,[105],[31]),
        ('overflow',[120]*32,[120]*32,[246],[8]),
        ('nan_after_overflow',[120]*32+[248]*32,[120]*64,[246]*2,[8]*2)):
        cases.append(dict(id=name,a=a,w=w,sa=sa,sw=sw))
    return cases


def numeric_checks(lib,cases):
    records=[]
    for c in cases:
        expected,trace=mp.dot8_reference(c['a'],c['w'],c['sa'],c['sw'])
        rc,actual,observed=mp.c_dot(lib,c['a'],c['w'],c['sa'],c['sw'])
        assert rc==0 and mp.equal_fp32(expected,actual) and len(trace)==len(observed),c['id']
        assert all(mp.equal_fp32(x,y) for x,y in zip(trace,observed)),c['id']
        out=nr.U16();k=len(c['a'])
        rc=lib.nr_dot8((nr.U8*k)(*c['a']),(nr.U8*k)(*c['w']),(nr.U8*(k//32))(*c['sa']),(nr.U8*(k//32))(*c['sw']),k,nr.ct.byref(out))
        want=nr.bf(nr.val(expected));isnan=(expected&0x7fffffff)>0x7f800000
        assert rc==0 and (out.value==want or isnan and (out.value&0x7fff)>0x7f80),c['id']
        records.append(dict(id=c['id'],k=k,fp32_result=actual,bf16_output=out.value,steps=len(observed),trace_sha256=hashlib.sha256(json.dumps(observed).encode()).hexdigest(),nan_payload_not_fixed=isnan))
    for n in (0,1,31,33):assert mp.c_dot(lib,[0]*n,[0]*n,[127]*((n+31)//32),[127]*((n+31)//32))[0]==1
    for field,bad in (('a',127),('w',255),('sa',255),('sw',255)):
        case=dict(a=[0]*32,w=[0]*32,sa=[127],sw=[127]);case[field][0]=bad
        rc,out,trace=mp.c_dot(lib,**case);assert rc==1 and out==0xa55a and trace==[0xa55a]
    return records


def mapping_cases():
    rng=random.Random(5411);out=[]
    for rows,k,start in ((16,512,0),(8,640,16),(3,1280,32)):
        x=[rng.randrange(24,104)|(128 if rng.randrange(2) else 0) for _ in range(k)]
        weights=[[rng.randrange(24,104)|(128 if rng.randrange(2) else 0) for _ in range(k)] for _ in range(rows)]
        sa=[rng.randrange(124,130) for _ in range(k//32)]
        plane=[[rng.randrange(123,130) for _ in range(k//32)] for _ in range((start+rows+31)//32)]
        out.append(dict(id=f'm{rows}_k{k}_offset{start}',x=x,weights=weights,sa=sa,plane=plane,start=start))
    return out


def check_mapping(module,lib,cases):
    records=[]
    slots=sorted(module.SLOTS.values())
    assert all(a+s<=b for (a,s),(b,_) in zip(slots,slots[1:]));assert max(a+s for a,s in slots)<=32768
    assert len({module.weight_location(r,k) for r in range(16) for k in range(512)})==8192
    for case in cases:
        r=module.mapped_matrix(lib,case['x'],case['weights'],case['sa'],case['plane'],case['start'])
        for row,w in enumerate(case['weights']):
            final,trace=mp.dot8_reference(case['x'],w,case['sa'],case['plane'][(case['start']+row)//32])
            assert r['output'][row]==nr.bf(nr.val(final)) and r['partial'][row]==final and r['trace'][row]==trace,case['id']
        for e in r['events']:
            assert 0<e['bytes']<=256 and e['src']//4096==(e['src']+e['bytes']-1)//4096 and e['dst']//4096==(e['dst']+e['bytes']-1)//4096
        k=len(case['x']);rows=len(case['weights']);tiles=(k+511)//512
        phase=[];index=0
        for off in range(0,k,512):
            valid=min(512,k-off);needed=valid+rows*valid+2*(valid//32);moved=0;group=[]
            while moved<needed:
                e=r['events'][index];assert e['kind']=='load';group.append(e);moved+=e['bytes'];index+=1
            assert moved==needed
            beats=sum((e['src']%16+e['bytes']+15)//16+(e['dst']%16+e['bytes']+15)//16 for e in group)
            assert r['schedules'][len(phase)]['load_store']==24*len(group)+beats
            phase.append(group)
        assert sum(e['bytes'] for e in r['events'] if e['kind']=='load')==k+rows*k+2*(k//32)
        assert sum(e['bytes'] for e in r['events'] if e['kind']=='store')==2*rows
        assert r['raw_pack_extra_traffic']==32*k
        assert r['arena_bytes']==32768 and r['live_payload_bytes']==17024 and r['address_span_bytes']==20480
        assert len(r['schedules'])==tiles and r['weight_scale_stride']==k//32
        records.append(dict(id=case['id'],rows=rows,k=k,m_start=case['start'],macs=rows*k,tiles=tiles,load_bytes=k+rows*k+2*(k//32),store_bytes=2*rows,pack_extra_bytes=r['raw_pack_extra_traffic'],services=len(r['events']),conditional_cycles=r['conditional_total_cycles'],schedules=r['schedules'],output_sha256=hashlib.sha256(json.dumps(r['output']).encode()).hexdigest(),event_sha256=hashlib.sha256(json.dumps(r['events'],sort_keys=True).encode()).hexdigest()))
    return records


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    names=['deepseek_p0_mapping_run.json','deepseek_fp8_numeric_cases.csv','deepseek_p0_matrix_cases.json','deepseek_p0_matrix_slots.csv']
    for n in names:(ROOT/'prof'/n).unlink(missing_ok=True)
    source=Path((ROOT/'.scratch/deepseek_source_audit/source_directory.txt').read_text().strip())
    audit_result=audit(source,load_manifest());assert len(source_contracts((source/'inference/kernel.py').read_text(),(source/'inference/model.py').read_text()))==11
    # Rational RNE midpoint/underflow checks, independent of the candidate C implementation.
    assert mp.round32(mp.rational(0x3f800000)+mp.rational(0x33800000))==0x3f800000
    assert mp.round32(mp.rational(0x3f800001)+mp.rational(0x33800000))==0x3f800002
    # Two8B services consume two16B beats, not a single aggregated16B beat.
    assert mp.tile_schedule(32,16,2,2,2)['load_store']==52
    assert mp.round32(mp.rational(1)/2)==0 and mp.round32(mp.rational(1)*mp.Fraction(3,2))==2
    cases=inputs();maps=mapping_cases();lib=build();numbers=numeric_checks(lib,cases);mapping=check_mapping(mp,lib,maps)
    lib0=build('O0');numbers0=numeric_checks(lib0,cases);assert numbers0==numbers;assert check_mapping(mp,lib0,maps)==mapping
    print('PASS rational binary32 RNE / C O0 O2 dot cases',len(numbers),'all K32 states; invalid8/canaries')
    print('PASS mapped matrix cases',json.dumps(mapping,sort_keys=True))
    faults=[]
    for mutation in ('NO_CLEAR','NO_WEIGHT_SCALE','EARLY_BF16'):
        try:numeric_checks(build(mutation=mutation),cases)
        except AssertionError:pass
        else:raise AssertionError('escaped C '+mutation)
        faults.append(mutation);print('DETECTED C',mutation)
    original=(ROOT/'prof/deepseek_fp8_mapping.py').read_text()
    mutations={
        'bank_lane_swap':('row//4,4*k+row%4','row//4,4*k+(3-row%4)'),
        'drop_weight_scale_stride':('scale_row*(k_total//32)+offset//32','scale_row*16+offset//32'),
        'round_checkpoint_bf16':("part)\n        # Store/reload", "nr.bits(nr.bval(nr.bf(nr.val(part)))))\n        # Store/reload"),
        'drop_partial_beats':("(e['src']%16+e['bytes']+15)//16","e['bytes']//16"),
        'omit_pack_traffic':('sum(2*16*min(512,k_total-off)','sum(0*16*min(512,k_total-off)'),
    }
    # A write/read symmetric bank permutation is numerically equivalent; inspect lane ownership as well.
    assert mp.weight_location(0,0)==(0,0) and mp.weight_location(15,511)==(3,2047)
    for name,(before,after) in mutations.items():
        assert before in original,name
        path=WORK/(name+'.py');path.write_text(original.replace(before,after));spec=importlib.util.spec_from_file_location(name,path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        try:
            assert module.weight_location(0,0)==(0,0)
            check_mapping(module,lib,maps)
        except AssertionError:pass
        else:raise AssertionError('escaped mapping '+name)
        faults.append(name);print('DETECTED mapping',name)
    def write_csv(n,rows):
        with (ROOT/'prof'/n).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    write_csv(names[1],numbers)
    write_csv(names[3],[dict(name=n,offset=a,size=b,end=a+b) for n,(a,b) in mp.SLOTS.items()])
    (ROOT/'prof'/names[2]).write_text(json.dumps(mapping,sort_keys=True,indent=2)+'\n')
    files=['prof/deepseek_fp8_ref.c','prof/deepseek_fp8_mapping.py','prof/check_deepseek_fp8_mapping.py','prof/deepseek_numeric_ref.c']
    report=dict(experiment='E56',first_mapping_workload=dict(context=4096,batch=1,token_s=1,owner_selected=True,final_product_target=False),
      source_revision=audit_result['revision'],source_hashes={f['path']:f['sha256'] for f in audit_result['files']},numeric_cases=len(numbers),mapping_cases=len(mapping),faults_detected=faults,
      tool_hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in files},artifact_hashes={n:hashlib.sha256((ROOT/'prof'/n).read_bytes()).hexdigest() for n in names[1:]},
      gpu_executed=False,upstream_executed=False,new_rtl=False,synthesis_run=False,physical_sram_verified=False,P0_rate_achieved=False,
      numeric_policy='serial K32 FP32 with activation then weight scale; FP32 partial across K512, BF16 at job end; NaN payload/sign unspecified',
      cycle_model='parameterized serial estimate; 16 lanes/MACII4/FPlat4/DMA16B/startup24; not hardware timing or whole-model tps',
      mapping_scope='one FP8xFP8 matrix vector tile and tails in a dedicated32KiB arena; not whole A512KiB mapping')
    (ROOT/'prof'/names[0]).write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS E56 candidate and representative mapping; faults',len(faults),'GPU/RTL/rate not verified')

if __name__=='__main__':main()
