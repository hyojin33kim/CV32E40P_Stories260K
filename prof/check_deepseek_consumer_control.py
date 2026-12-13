#!/usr/bin/env python3
"""E73 measured R1-C0 RTL control tests. Arithmetic remains an opaque C++ mock."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'prof/deepseek_consumer_control_run.json'
SOURCES=tuple((ROOT/'acc/deepseek_r1/tb_control/sources.txt').read_text().splitlines())+(
 'acc/deepseek_r1/tb_control/sources.txt','acc/deepseek_r1/tb_control/unit.cpp',
 'acc/deepseek_r1/tb_control/integration.cpp','acc/deepseek_r1/tb_control/run.sh',
 'prof/check_deepseek_consumer_control.py')
FAULTS=['LINEAGE','EARLY_DONE','REQ_STOP','SCALE_STRIDE','SCALE_OWNER','SNAPSHOT','MASK','BF16_EARLY','RESULT_HOLD','OP_HOLD','PARTIAL_BITS','FAULT_STOP','HALTED','UNEXPECTED','CHECKPOINT','START_HOLD','FAULT_START']
def snap():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
def prepare(out):
    ART.unlink(missing_ok=True)
    (out/'source_before.json').write_text(json.dumps(snap(),indent=2)+'\n')
    print('E73 R1-C0 RTL/control actual E71 load/decoder/native path; C++ arithmetic is opaque bit-pattern mock')
def record(out):
    assert json.loads((out/'source_before.json').read_text())==snap(),'source changed during run'
    assert 'PASS consumer unit cases=5 ' in (out/'unit.out').read_text()
    for seed in range(1,5):assert f'PASS consumer integration seed={seed} cases=62 tiles=26 ' in (out/f'joint_{seed}.out').read_text()
    for f in FAULTS:
        s=(out/f'mut_{f}.out').read_text()
        assert s.startswith(('FAIL consumer unit ','FAIL consumer integration ')) and 'timeout' not in s and 'bound' not in s,f
    ART.write_text(json.dumps(dict(experiment='E73',scope='R1-C0 actual standalone consumer control with E71 loader/decoder/native RTL; opaque external arithmetic mock',
        unit_cases=5,integration_case_runs=248,normal_and_recovery_tile_runs=104,seeds=[1,2,3,4],rtl_mutations_detected=FAULTS,
        source_sha256=snap(),verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        local_sideband='12 little-endian u32 words, distinct from E46 192B MATRIX_JOB',
        fixed_regression='checkpoint availability at IDLE and math fault pulse before/at start handshake; pre-fix failures archived',
        unverified=['matrix arithmetic RTL/GPU golden/numerical model accuracy','actual SRAM/DDR/CDC/isolation/SoC integration','hardware activation/checkpoint/result DMA and physical storage','synthesis/timing/area/power/tps/full MATRIX_JOB support']),indent=2)+'\n')
    print(f'PASS E73 unit5/joint248/tile104/RTLmutations17 source{len(SOURCES)} hashes; numerical output is mock only')
if __name__=='__main__':
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--prepare',type=Path);g.add_argument('--record',type=Path);a=p.parse_args()
    if a.prepare:prepare(a.prepare)
    else:record(a.record)
