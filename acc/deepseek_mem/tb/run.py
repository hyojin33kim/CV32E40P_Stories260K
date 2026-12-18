#!/usr/bin/env python3
"""Native SRAM RTL latency/byte-write/response protocol tests + mutations."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[3]
FILES=['acc/deepseek_mem/sram_word_port.sv','acc/deepseek_mem/native_weight_sram.sv',
       'acc/deepseek_mem/tb/test.cpp','acc/deepseek_mem/tb/run.py',
       'acc/deepseek_mem/native_weight_store.sv','acc/deepseek_mem/tb/axi.cpp',
       'acc/deepseek_r0/r0_native_bank_bridge.sv']

def snapshot():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in FILES}
def main():
    os.chdir(ROOT);os.environ['CCACHE_DISABLE']='1'
    (ROOT/'.scratch').mkdir(exist_ok=True)
    out=Path(tempfile.mkdtemp(prefix=time.strftime('native_sram_%Y%m%d_%H%M%S_'),dir=ROOT/'.scratch'))
    (ROOT/'.scratch/native_sram_latest.txt').write_text(str(out)+'\n')
    (out/'runner.pid').write_text(str(os.getpid())+'\n')
    result=ROOT/'prof/deepseek_native_sram_run.json';result.unlink(missing_ok=True)
    before=snapshot();runs=[];joint_runs=[];detected=[]
    def build(name,latency,mutation=None,joint=False,full_define=None):
        obj=out/name
        top='native_weight_store' if joint else 'native_weight_sram'
        args=['verilator','--cc','--exe','--build','--assert','-Wall','-j','2',
              '--top-module',top,f'-GREAD_LATENCY={latency}',FILES[0],FILES[1]]
        if joint:args.extend([FILES[4],FILES[6]])
        args.extend([str(ROOT/FILES[5 if joint else 2]),'-Mdir',str(obj)])
        if mutation:args.append('-DMUT_SRAM_'+mutation)
        if full_define:args.append('-D'+full_define)
        with (out/(name+'_build.log')).open('w') as f:subprocess.run(args,stdout=f,stderr=subprocess.STDOUT,check=True,timeout=180)
        return obj/('V'+top)
    def run(exe,latency,seed,joint=False):
        args=[str(exe),str(seed)] if joint else [str(exe),str(latency),str(seed)]
        r=subprocess.run(args,text=True,capture_output=True,timeout=30)
        (out/(exe.parent.name+f'_seed{seed}.out')).write_text(r.stdout+r.stderr)
        return r
    for latency in (1,3,8):
        exe=build('latency'+str(latency),latency)
        for seed in (1,2,3,4):
            r=run(exe,latency,seed)
            if r.returncode!=0:raise RuntimeError(r.stdout+r.stderr)
            print(r.stdout.strip(),flush=True);runs.append(r.stdout.strip())
    reasons={'BE':'byte enable/read data','GUARD':'scale address guard','HOLD':'response hold'}
    for fault,reason in reasons.items():
        exe=build('mut_'+fault,3,fault);r=run(exe,3,1)
        if r.returncode!=1 or ('FAIL native SRAM '+reason) not in r.stderr:
            raise RuntimeError('mutation not semantically detected '+fault+': '+r.stdout+r.stderr)
        print('PASS native SRAM RTL mutation '+fault+': '+r.stderr.strip(),flush=True);detected.append(fault)
    for latency in (1,3):
        exe=build('axi'+str(latency),latency,joint=True)
        for seed in (1,2,3,4):
            r=run(exe,latency,seed,joint=True)
            if r.returncode!=0:raise RuntimeError(r.stdout+r.stderr)
            print(r.stdout.strip(),flush=True);joint_runs.append(r.stdout.strip())
    exe=build('axi_quiet_mutation',3,joint=True,full_define='MUT_SRAM_AXI_QUIET')
    r=run(exe,3,1,joint=True)
    if r.returncode!=1 or 'FAIL native SRAM AXI held B/stop ACK' not in r.stderr:
        raise RuntimeError('AXI quiet mutation not functionally detected '+r.stdout+r.stderr)
    print('PASS native SRAM AXI RTL mutation QUIET: '+r.stderr.strip(),flush=True);detected.append('AXI_QUIET')
    if before!=snapshot():raise RuntimeError('source changed during run')
    report=dict(kind='generic_native_sram_functional_RTL',runs=runs,joint_runs=joint_runs,mutations=detected,
                source_hashes=before,macro_verified=False,ECC_verified=False,
                production_soc_integrated=False,synthesis_timing_verified=False)
    result.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS native SRAM 12 unit/8 AXI joint runs, 4 RTL mutations; generic backend only, no macro/ECC/timing claim',flush=True)

if __name__=='__main__':main()
