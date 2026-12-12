#!/usr/bin/env python3
"""E71 synthetic fixtures and measured RTL evidence, without GPU/SoC claims."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import deepseek_weight_image as image
import deepseek_native_bank_contract as contract
import check_deepseek_weight_image as fixtures
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'prof/deepseek_fp4_decoder_run.json'
SOURCES=tuple((ROOT/'acc/deepseek_r0/tb_decoder/sources.txt').read_text().splitlines())+(
 'acc/deepseek_r0/tb_decoder/sources.txt','acc/deepseek_r0/tb_decoder/decoder.cpp',
 'acc/deepseek_r0/tb_decoder/integration.cpp','acc/deepseek_r0/tb_decoder/run.sh',
 'prof/check_deepseek_fp4_decoder.py','prof/deepseek_weight_image.py',
 'prof/check_deepseek_weight_image.py','prof/deepseek_matrix_formats.py',
 'prof/deepseek_native_bank_contract.py')
MUTATIONS=['SIGN','NIBBLE','FORWARD','SCALE','EARLY_DONE','DONE_HOLD','ERROR','STOP_VALID','GENERATION','SHAPE','ADMISSION','K_LIVE']
def snap():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
def prepare(out):
    ART.unlink(missing_ok=True)
    (out/'source_before.json').write_text(json.dumps(snap(),indent=2)+'\n')
    records=[];commands=0
    for fmt,enc in fixtures.PATHS:
        raw,scales=fixtures.source(fmt,19,640)
        blob,sha=image.build(raw,scales,fmt,enc,19,640)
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
    (out/'images.txt').write_text('\n'.join(records)+'\n')
    (out/'fixture.json').write_text(json.dumps(dict(tiles=12,commands=commands))+'\n')
    print(f'E71 fixture12/COPY{commands}; C++ does not expand RTL bank data; E61 Python is expected-byte oracle')
def record(out):
    assert json.loads((out/'source_before.json').read_text())==snap(),'source changed during run'
    commands=json.loads((out/'fixture.json').read_text())['commands']
    for seed in range(1,5):
        assert f'PASS decoder seed={seed} cases=54 ' in (out/f'unit_{seed}.out').read_text()
        assert f'PASS decode integration seed={seed} cases=17 images=12 descriptors={commands} ' in (out/f'joint_{seed}.out').read_text()
    for m in MUTATIONS:
        s=(out/f'mut_{m}.out').read_text()
        assert s.startswith('FAIL decoder ') or s.startswith('FAIL decode integration '),m
        assert 'timeout' not in s and 'cycle limit' not in s,m
    ART.write_text(json.dumps(dict(experiment='E71',scope='standalone reverse-word compact FP4 decoder RTL plus unchanged E70 controller',
        seeds=[1,2,3,4],unit_case_runs=216,joint_case_runs=68,image_tile_runs=48,image_descriptor_runs=commands*4,
        rtl_mutations_detected=MUTATIONS,source_sha256=snap(),
        fixture_sha256=hashlib.sha256((out/'images.txt').read_bytes()).hexdigest(),
        verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        unverified=['GPU cast/kernel agreement','matrix/attention arithmetic RTL','real model/image conversion or task accuracy',
            'production SoC/CPU/RV32 physical addresses','physical SRAM/DDR/CDC/reset isolation hardware',
            'synthesis/timing/area/power/throughput/DMA-compute overlap']),indent=2)+'\n')
    print(f'PASS E71 unit216/joint68/image48/COPY{commands*4}/RTLmutations12 source{len(SOURCES)} hashes')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True)
    g.add_argument('--prepare',type=Path);g.add_argument('--record',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:record(a.record)
