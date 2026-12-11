#!/usr/bin/env python3
"""E70 fixture and measured RTL result driver; no decoder arithmetic RTL claim."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import deepseek_weight_image as image
import deepseek_native_bank_contract as contract
import check_deepseek_weight_image as fixtures
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'prof/deepseek_native_controller_run.json'
SOURCES=tuple((ROOT/'acc/deepseek_r0/tb_controller/sources.txt').read_text().splitlines())+(
 'acc/deepseek_r0/tb_controller/sources.txt','acc/deepseek_r0/tb_controller/controller.cpp',
 'acc/deepseek_r0/tb_controller/run.sh','prof/check_deepseek_native_controller.py',
 'prof/deepseek_weight_image.py','prof/check_deepseek_weight_image.py','prof/deepseek_matrix_formats.py')

def snap():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}

def prepare(out):
    ART.unlink(missing_ok=True);(out/'source_before.json').write_text(json.dumps(snap(),indent=2)+'\n')
    records=[];commands=0
    for fmt,enc in fixtures.PATHS:
        raw,scales=fixtures.source(fmt,19,640);blob,sha=image.build(raw,scales,fmt,enc,19,640)
        for mi,ki in ((0,0),(1,1)):
            _,spans=image.copy_plan(blob,sha,mi,ki);commands+=len(spans)
            records.append('T '+str(int(enc==image.COMPACT4))+' '+str(min(512,640-ki*512))+' '+str(len(spans))+' '+str(len(blob))+' '+' '.join(map(str,blob)))
            loader=image.Loader(blob,sha)
            for w in contract.WINDOWS:loader.memory.data.update((w.base+i,0xa5) for i in range(w.size))
            assert loader.load(mi,ki)
            for s in spans:records.append('D '+str(s['src'])+' '+str(s['dst'])+' '+str(s['length']))
            for bank,w in enumerate(contract.WINDOWS):records.append('P '+str(bank)+' '+str(w.size)+' '+' '.join(map(str,loader.memory.read(w.base,w.size))))
            records.append('X')
            if enc==image.COMPACT4:loader.decode()
            for bank,w in enumerate(contract.WINDOWS):records.append('C '+str(bank)+' '+str(w.size)+' '+' '.join(map(str,loader.memory.read(w.base,w.size))))
            records.append('E')
    (out/'images.txt').write_text('\n'.join(records)+'\n');(out/'fixture.json').write_text(json.dumps(dict(tiles=12,commands=commands))+'\n')
    print('E70 synthetic fixture tiles=12 COPY descriptors='+str(commands)+'; full CQ/native/consumer path; compact transform performed by C++ client')

def record(out):
    assert json.loads((out/'source_before.json').read_text())==snap(),'sources changed during run'
    fixture=json.loads((out/'fixture.json').read_text());commands=fixture['commands']
    for seed in range(1,5):
        s=(out/f'seed_{seed}.out').read_text();assert f'PASS controller seed={seed} cases=1556' in s
        assert f'PASS controller images seed={seed} tiles=12 descriptors={commands} ' in s
    mutations=['READONLY','TOKEN','OWNER','HOLD','PENDING','CQ_HOLD','CQ_STATUS','DRAIN','DONE','PUBLISH','NATIVE_FAULT']
    for m in mutations:assert (out/f'mut_{m}.out').read_text().startswith('FAIL controller '),m
    ART.write_text(json.dumps(dict(experiment='E70',scope='standalone controller+frontend/CQ+R0+bridge+lease+arb actual RTL, abstract SRAM/external image',
        seeds=[1,2,3,4],controller_case_runs=6224,image_tile_runs=48,image_descriptor_runs=commands*4,
        rtl_mutations_detected=mutations,source_sha256=snap(),fixture_sha256=hashlib.sha256((out/'images.txt').read_bytes()).hexdigest(),
        verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        unverified=['decoder arithmetic RTL: C++ emulates expansion','matrix math RTL: client read checker only','whole MATRIX_JOB ABI','production SoC/CPU/RV32 physical mapping','physical SRAM/DDR/CDC/reset isolation hardware','synthesis/timing/model quality/GPU/tps']),indent=2)+'\n')
    print('PASS E70 controller6224/image48/descriptor'+str(commands*4)+'/RTLmutations11 source'+str(len(SOURCES))+' hashes')

if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',type=Path);g.add_argument('--record',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:record(a.record)
