#!/usr/bin/env python3
"""E69 offline fixture/record driver. RTL execution: tb_native/run.sh."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import deepseek_weight_image as image
import deepseek_native_bank_contract as contract
import deepseek_axi_backend_plan as axi
import check_deepseek_weight_image as fixtures

ROOT=Path(__file__).resolve().parents[1]
ARTIFACT=ROOT/'prof/deepseek_native_bank_rtl_run.json'
SOURCES=(
 'acc/deepseek_r0/r0_native_bank_bridge.sv','acc/deepseek_r0/r0_native_tile_lease.sv',
 'acc/deepseek_r0/tb_native/bridge.cpp','acc/deepseek_r0/tb_native/lease.cpp',
 'acc/deepseek_r0/tb_native/joint.cpp','acc/deepseek_r0/tb_native/r0_native_bank_joint.sv',
 'acc/deepseek_r0/tb_native/run.sh','prof/check_deepseek_native_bank_rtl.py',
 'prof/deepseek_weight_image.py','prof/deepseek_native_bank_contract.py',
 'prof/deepseek_axi_backend_plan.py','prof/check_deepseek_weight_image.py',
)+tuple('acc/deepseek_r0/'+n+'.sv' for n in ('r0_axi_backend','r0_axi_span_plan','r0_axi_read','r0_axi_write','r0_axi_bytebuf','r0_axi_drain'))

def snapshot():return {s:hashlib.sha256((ROOT/s).read_bytes()).hexdigest() for s in SOURCES}

def prepare(out):
    ARTIFACT.unlink(missing_ok=True)
    (out/'source_before.json').write_text(json.dumps(snapshot(),indent=2)+'\n')
    records=[];tiles=bursts=0
    for fmt,enc in fixtures.PATHS:
        raw,scales=fixtures.source(fmt,19,640);blob,sha=image.build(raw,scales,fmt,enc,19,640)
        for mi,ki in ((0,0),(1,1)):
            records.append('T');tiles+=1
            loader=image.Loader(blob,sha)
            for window in contract.WINDOWS:
                loader.memory.data.update((window.base+i,0xa5) for i in range(window.size))
            assert loader.load(mi,ki)
            # COPY only: compact format remains packed. Decoder RTL is not claimed.
            _,spans=image.copy_plan(blob,sha,mi,ki)
            for s in spans:
                done=0
                while done<s['length']:
                    a=s['dst']+done;n=min(256,s['length']-done,4096-a%4096)
                    for burst in axi.phase_plan(a,n):
                        start=s['src']-image.BASE+burst.address-s['dst'];length=(1<<burst.size)*burst.beats
                        records.append('W '+str(burst.address)+' '+str(burst.size)+' '+str(burst.beats)+' '+' '.join(map(str,blob[start:start+length])))
                        bursts+=1
                    done+=n
            for b,window in enumerate(contract.WINDOWS):
                expected=loader.memory.read(window.base,window.size)
                records.append('C '+str(b)+' 0 '+str(window.size)+' '+' '.join(map(str,expected)))
    assert (tiles,bursts)==(12,460)
    (out/'images.txt').write_text('\n'.join(records)+'\n')
    print('E69 synthetic prepacked image fixture tiles=12 bursts=460; expected native windows+guards from E61 COPY CPU model')

def record(out):
    assert json.loads((out/'source_before.json').read_text())==snapshot(),'source changed during RTL run'
    for seed in range(1,5):
        b=(out/f'bridge_{seed}.out').read_text();j=(out/f'joint_{seed}.out').read_text()
        assert f'PASS native bridge seed={seed} cases=561 ' in b
        assert f'PASS native images seed={seed} tiles=12 bursts=460 ' in b
        assert f'PASS R0+native bridge seed={seed} cases=1799 ' in j
    assert 'PASS tile lease checks=36 ' in (out/'lease.out').read_text()
    mutations=['NATIVE_'+s for s in ('BE','LANE','EARLY_B','ERROR','ADDR32','ACK','QUIET')]+['LEASE_'+s for s in ('EPOCH','DECODE','PENDING')]
    for name in mutations:
        filename='mut_'+name.removeprefix('NATIVE_')+'.out' if name.startswith('NATIVE_') else 'mut_lease_'+name.removeprefix('LEASE_')+'.out'
        assert (out/filename).read_text().startswith('FAIL '),name
    report=dict(experiment='E69',scope='actual standalone RTL simulation; no production SoC/physical SRAM/CDC/timing',
        seeds=[1,2,3,4],bridge_case_runs=2244,image_tile_runs=48,image_burst_runs=1840,
        r0_transport_joint_case_runs=7196,lease_checks=36,rtl_mutations_detected=mutations,
        source_sha256=snapshot(),fixture_sha256=hashlib.sha256((out/'images.txt').read_bytes()).hexdigest(),
        verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        missing=['decoder arithmetic RTL','matrix consumer RTL','lease+bridge full controller integration','descriptor frontend/CQ integration','external DDR/fabric','physical SRAM/CDC/reset isolation recovery','synthesis/timing/whole-chip/model/tps'])
    ARTIFACT.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS E69 source snapshots/fixture hash: bridge2244 image48/burst1840 R0joint7196 lease36 RTLmutations10')

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',type=Path);g.add_argument('--record',type=Path);args=p.parse_args()
    if args.prepare:prepare(args.prepare)
    else:record(args.record)
