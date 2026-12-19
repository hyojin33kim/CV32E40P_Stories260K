#!/usr/bin/env python3
"""Offline install/export/build/run of pinned external DDR5 fixture.

Exit 0 requires an independent readback match AND no model ERROR/WARN/finish.
A failed smoke is evidence of an open integration issue, never DDR5 signoff.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]


# E91 mutants: shell-level hand-over wiring (MUT_E91_*) and decoder internals already used by E89 (MUT_DEC_*).
DECODE_MUTANTS=[('gen','MUT_E91_GEN'),('allow','MUT_E91_ALLOW'),('bank','MUT_E91_BANK'),
    ('write','MUT_E91_WRITE'),('dec_forward','MUT_DEC_FORWARD'),('dec_sign','MUT_DEC_SIGN'),('dec_scale','MUT_DEC_SCALE'),
    ('dec_generation','MUT_DEC_GENERATION'),('dec_error','MUT_DEC_ERROR')]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work', type=Path, required=True)
    p.add_argument('--install', action='store_true', help='offline only, dedicated venv')
    p.add_argument('--seeds', nargs='+', type=int, default=[1,7,23,101])
    p.add_argument('--mutations', action='store_true')
    p.add_argument('--axi', action='store_true')
    p.add_argument('--dma', action='store_true')
    p.add_argument('--decode', action='store_true', help='E91: DMA tile load + real FP4 decoder in the shell (implies --dma)')
    a = p.parse_args()
    if a.decode:
        a.dma=True
    if a.dma:
        a.axi=True
    work = a.work.resolve()
    if work == ROOT or ROOT in work.parents:
        raise ValueError('external sources/builds/venv must stay outside repository')
    acquired = json.loads((work/'acquisition.json').read_text())
    lock = json.loads((ROOT/'prof/deepseek_ddr5_sources.json').read_text())
    if any(acquired[k] != lock[k] for k in ['sources','wheels','rowhammer_revision']):
        raise ValueError('acquisition differs from reviewed source/wheel lock')
    if not 0 < acquired['received_bytes'] <= acquired['limit_bytes'] <= 100_000_000:
        raise ValueError('approved download budget exceeded')
    checked = 0
    for entry in lock['sources'] + lock['wheels']:
        if 'archive_sha256' in entry:
            path = work/'downloads'/(entry['name']+'.tar.gz')
            expected = entry['archive_sha256']
        else:
            path = work/'wheels'/entry['filename']
            expected = entry['sha256']
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError('digest mismatch: '+path.name)
        checked += 1
    run = work/'runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    run.mkdir(parents=True)
    env = dict(os.environ, PIP_NO_INDEX='1', PIP_NO_BUILD_ISOLATION='1',
               PIP_FIND_LINKS=str(work/'wheels'), PIP_DISABLE_PIP_VERSION_CHECK='1',
               PIP_NO_CACHE_DIR='1', CCACHE_DISABLE='1')
    python = work/'venv/bin/python'
    def execute(name, command, timeout=600):
        with (run/(name+'.out')).open('wb') as log:
            result = subprocess.run(list(map(str,command)), cwd=run, env=env,
                                    stdout=log, stderr=subprocess.STDOUT, timeout=timeout)
        print(name, 'exit='+str(result.returncode), flush=True)
        return result.returncode
    if a.install:
        if not python.exists():
            venv.EnvBuilder(with_pip=True).create(work/'venv')
        if execute('install_wheels', [python,'-m','pip','install','--no-index',
                  '--find-links',work/'wheels',*[e['project']+'=='+e['version'] for e in lock['wheels']]]):
            raise RuntimeError('offline wheel install failed')
        if execute('install_sources', [python,'-m','pip','install','--use-pep517',
                  '--no-index','--no-deps','--no-build-isolation',
                  *[work/'sources'/e['name'] for e in lock['sources']]]):
            raise RuntimeError('offline source install failed')
    if execute('pip_check', [python,'-m','pip','check']):
        raise RuntimeError('missing/conflicting Python dependency')
    subprocess.run([python,'-m','pip','list','--format=json'], env=env, check=True,
                   stdout=(run/'installed.json').open('w'))
    # Check executable Python against the approved extracted sources.
    probe = ('import importlib.util,json; '
             'print(json.dumps({n:importlib.util.find_spec(n).origin for n in '
             '["litedram.core.controller","litedram.dfii","litedram.phy.ddr5.simphy",'
             '"litedram.phy.ddr5.sdram_simulation_model","litedram.phy.ddr5.BasePHYDMPath",'
             '"litedram.phy.ddr5.BasePHYDQInterfaces","litedram.phy.ddr5.basephy",'
             '"litedram.frontend.axi","litedram.frontend.adapter","litedram.core.crossbar",'
             '"litex.soc.interconnect.axi.axi_full"]}))')
    imported = json.loads(subprocess.check_output([python,'-c',probe], env=env))
    source_hashes = {}
    for module, path in imported.items():
        relative = Path(*module.split('.')).with_suffix('.py')
        expected = work/'sources'/module.split('.')[0]/relative
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        if digest != hashlib.sha256(expected.read_bytes()).hexdigest():
            raise ValueError('installed source differs: '+module)
        source_hashes[str(relative)] = digest
    own_files = ['deepseek_ddr5_generate.py','deepseek_ddr5_sim_phy.py',
                 'deepseek_ddr5_compat.py','deepseek_ddr5_smoke.cpp','deepseek_ddr5_run.py']
    if a.axi:
        own_files = ['deepseek_ddr5_generate.py','deepseek_ddr5_sim_phy.py','deepseek_ddr5_compat.py',
                     'deepseek_ddr5_axi.cpp','deepseek_ddr5_axi_wrap.py','deepseek_ddr5_run.py',
                     '../acc/deepseek_mem/axi_ddr_guard.sv']
    dma_rtl = [ROOT/'acc/deepseek_r0'/name for name in [
        'r0_contract_pkg.sv','r0_desc_frontend.sv','r0_region_guard.sv','r0_transfer_planner.sv',
        'r0_retire_epoch.sv','r0_top.sv','r0_axi_backend.sv','r0_axi_span_plan.sv',
        'r0_axi_read.sv','r0_axi_write.sv','r0_axi_bytebuf.sv','r0_axi_drain.sv','r0_transfer_axi_top.sv','r0_fp4_decoder.sv']]
    dma_common = [ROOT/'acc/deepseek_mem'/name for name in [
        'r0_ddr_sram_subsystem.sv','native_weight_store.sv','native_weight_store_shared.sv','native_weight_sram.sv','sram_word_port.sv']]
    dma_common.append(ROOT/'acc/deepseek_r0/r0_native_bank_bridge.sv')
    dma_common.append(ROOT/'acc/deepseek_r0/r0_native_port_arb.sv')
    if a.dma:
        own_files = [name for name in own_files if name!='deepseek_ddr5_axi.cpp']
        own_files += ['deepseek_ddr5_dma.cpp','deepseek_ddr5_dma_wrap.py']+(['deepseek_ddr5_decode.cpp'] if a.decode else [])
        own_files += ['../'+str(path.relative_to(ROOT)) for path in dma_rtl+dma_common]
    own_hashes = {name:hashlib.sha256((ROOT/'prof'/name).read_bytes()).hexdigest() for name in own_files}
    guard_path = ROOT/'acc/deepseek_mem/axi_ddr_guard.sv'
    if a.axi:
        if execute('guard_lint',['verilator','--lint-only','-Wall','-Wno-DECLFILENAME',guard_path]):
            raise RuntimeError('strict guard lint failed')
    if a.dma:
        lint=['verilator','--lint-only','-Wall','-Wno-UNUSEDSIGNAL','-Wno-PINCONNECTEMPTY',
              '--top-module','r0_ddr_sram_subsystem',*dma_rtl,*dma_common]
        if execute('dma_lint',lint) or execute('dma_define_lint',lint+['-DSYNTHESIS']):
            raise RuntimeError('DMA subsystem lint failed')
    top_name = 'ddr5_dma_fixture' if a.dma else ('ddr5_axi_fixture' if a.axi else 'ddr5_fixture')
    def build_variant(name, flags, guard_source=None, fabric_source=None):
        folder = run/name
        gen_flags = ['--dma'] if a.dma else (['--axi'] if a.axi else flags)
        if execute('generate_'+name, [python,ROOT/'prof/deepseek_ddr5_generate.py','--out',folder/'rtl',*gen_flags]):
            raise RuntimeError('RTL generation failed: '+name)
        sources = [folder/'rtl/ddr5_fixture.v', ROOT/'prof/deepseek_ddr5_smoke.cpp']
        if a.axi:
            actual_guard = guard_path
            if guard_source is not None:
                actual_guard=folder/'mutant_guard.sv'; actual_guard.write_text(guard_source)
            sources = [folder/'rtl/ddr5_backend.v',folder/'rtl/ddr5_axi_fixture.sv',
                       actual_guard,ROOT/'prof/deepseek_ddr5_axi.cpp']
        if a.dma:
            actual_common=list(dma_common)
            if fabric_source is not None:
                mutant=folder/'mutant_subsystem.sv';mutant.write_text(fabric_source);actual_common[0]=mutant
            sources=[*dma_rtl,*actual_common,actual_guard,folder/'rtl/ddr5_backend.v',
                     folder/'rtl/ddr5_axi_fixture.sv',folder/'rtl/ddr5_dma_fixture.sv',ROOT/'prof'/('deepseek_ddr5_decode.cpp' if a.decode else 'deepseek_ddr5_dma.cpp')]
        if execute('build_'+name, ['verilator','--cc','--exe','--build','-j','4','-Wno-fatal',
                      '--top-module',top_name,'--Mdir',folder/'obj',*(flags if a.dma else []),*sources]):
            raise RuntimeError('Verilator build failed: '+name)
        return folder/'obj'/('V'+top_name)
    def smoke(name, binary, seed):
        status = execute(name, [binary,*([str(seed)] if a.axi else ['0','0','1',str(seed)])], timeout=120)
        output = (run/(name+'.out')).read_text()
        issues = [x for x in output.splitlines() if '[ERROR]' in x or '[WARN]' in x or 'FAIL' in x]
        match = re.search(r'COUNTS seed=(\d+) addresses=(\d+) writes=(\d+) reads=(\d+) model_checks=(\d+) failures=(\d+)',output)
        counts = dict(zip(['seed','addresses','writes','reads','model_checks','failures'],map(int,match.groups()))) if match else None
        if a.axi:
            line=next((line for line in output.splitlines() if line.startswith('COUNTS ')),'')
            counts={key:int(value) for key,value in re.findall(r'(\w+)=(\d+)',line)} or None
        banner=('PASS R0 DDR5 decode joint' if a.decode else 'PASS R0 DMA DDR5 SRAM joint') if a.dma else ('PASS DDR5 AXI128' if a.axi else 'PASS DDR5 native')
        return dict(smoke_exit=status,model_error_count=output.count('[ERROR]'),
                    model_warning_count=output.count('[WARN]'), counts=counts,
                    refresh_count=output.count('REF: all banks'), issues=issues,
                    passed=status==0 and not issues and bool(counts) and counts.get('failures',0)==0 and
                           banner in output and 'REF: all banks' in output)
    binary = build_variant('baseline',[])
    baselines = [smoke('smoke_'+str(seed),binary,seed) for seed in a.seeds]
    passed = all(b['passed'] for b in baselines)
    mutants = []
    if passed and a.mutations:
        if a.decode:
            variants=[(n,['-D'+m],None,['FAIL DECODE ']) for n,m in DECODE_MUTANTS]
            for name,flags,change,markers in variants:
                binary=build_variant(name,flags)
                observed=smoke('mutant_'+name,binary,a.seeds[0])
                detected=observed['smoke_exit']==1 and any(i.startswith(mk) for i in observed['issues'] for mk in markers)
                mutants.append(dict(name=name,detected=detected,**observed))
        elif a.dma:
            original=(ROOT/'acc/deepseek_mem/r0_ddr_sram_subsystem.sv').read_text()
            variants=[
                ('addr32',['-DR0_MUT_ADDR32'],None,['FAIL DMA CQ status/bytes']),
                ('strobe',['-DMUT_AXI_STROBE'],None,['FAIL DMA DMA protocol fault']),
                ('sram_be',['-DMUT_SRAM_BE'],None,['FAIL DMA R data mismatch','FAIL DMA model stored byte mismatch']),
                ('cq',['-DR0_MUT_CQ'],None,['FAIL DMA CQ hold or ownership']),
                ('b_error',['-DMUT_AXI_BERROR'],None,['FAIL DMA CQ status/bytes']),
                ('epoch',['-DR0_MUT_QUIESCE'],None,['FAIL DMA early reset/drain ACK']),
                ('ownership',[],('((cpl_valid_o&&cpl_ready_i)||epoch_o!=accepted_epoch)',
                                  '(cpl_valid_o||epoch_o!=accepted_epoch)'),['FAIL DMA CQ hold or ownership']),
                ('route',[],("==32'd4;", "==(active_q ? 32'd1 : 32'd4);"),['FAIL DMA CQ status/bytes']),
            ]
            for name,flags,change,markers in variants:
                mutated=None
                if change:
                    old,new=change
                    if original.count(old)!=1:raise RuntimeError('DMA mutation anchor changed: '+name)
                    mutated=original.replace(old,new)
                binary=build_variant(name,flags,fabric_source=mutated)
                observed=smoke('mutant_'+name,binary,a.seeds[0])
                detected=observed['smoke_exit']==1 and any(marker in observed['issues'] for marker in markers)
                mutants.append(dict(name=name,detected=detected,**observed))
        elif a.axi:
            original=guard_path.read_text()
            changes=[
                ('addr32', "last_byte[64] || a < BASE || last_byte >= ({1'b0,BASE}+{1'b0,CAPACITY})",
                 "last_byte[64] || a[31:0] < BASE[31:0] || {1'b0,last_byte[31:0]} >= ({1'b0,BASE[31:0]}+{1'b0,CAPACITY[31:0]})",['FAIL B response']),
                ('b_hold','RESP_B: if(s_b_ready)',"RESP_B: if(1'b1)",['FAIL BVALID withdrawn']),
                ('r_ready','b_r_ready=s_r_ready','b_r_ready=1', ['FAIL RVALID withdrawn','FAIL held R changed']),
                ('w_hold','WRITE_D: if(b_w_valid && b_w_ready)','WRITE_D: if(b_w_valid)', ['FAIL backend W held changed']),
                ('wlast', "if(last_mem[i] != (i == {24'd0,length})) payload_bad = 1;",
                 "if(1'b0) payload_bad = 1;", ['FAIL B response']),
                ('strobe', "if((strb_mem[i] & ~lanes(4'(addr)+(4'(i) << size),size)) != 0) payload_bad = 1;",
                 "if(1'b0) payload_bad = 1;", ['FAIL B response']),
            ]
            for name,old,new,markers in changes:
                if original.count(old)!=1:raise RuntimeError('mutation anchor changed: '+name)
                binary=build_variant(name,[],original.replace(old,new))
                observed=smoke('mutant_'+name,binary,a.seeds[0])
                detected=observed['smoke_exit']==1 and any(marker in observed['issues'] for marker in markers)
                mutants.append(dict(name=name,detected=detected,**observed))
        else:
            for name, flags in [('tx_no_ui',['--tx-delay-ui','0']),('rx_no_ui',['--rx-delay-ui','0']),
                                ('mask_no_fifo_read',['--fault-mask-fifo']),('mask_narrow',['--fault-mask-width'])]:
                binary = build_variant(name,flags)
                observed = smoke('mutant_'+name,binary,a.seeds[0])
                detected = observed['smoke_exit']==1 and observed['counts'] is not None and observed['counts']['failures']>0
                mutants.append(dict(name=name,detected=detected,**observed))
    for name,digest in own_hashes.items():
        if hashlib.sha256((ROOT/'prof'/name).read_bytes()).hexdigest()!=digest:
            raise RuntimeError('fixture source changed during run: '+name)
    mutation_proof = len(mutants)==(len(DECODE_MUTANTS) if a.decode else (8 if a.dma else (6 if a.axi else 4))) and all(m['detected'] for m in mutants)
    result = dict(download_bytes=acquired['received_bytes'],budget_bytes=acquired['limit_bytes'],
        verified_archives_and_wheels=checked,imported_source_sha256=source_hashes,
        fixture_source_sha256=own_hashes,isolated_venv=True,offline_pip_check=True,
        rtl_generated=True,rtl_executed=True,baselines=baselines,mutants=mutants,
        native_functional_verified=passed and not a.axi,DDR5_functional_verified=passed,
        accelerated_init=True,reset_cs_sequence_verified=passed,reset_training_verified=False,
        native_read_backpressure_verified=False,AXI_verified=passed and a.axi,chip_level_verified=False,
        mutation_proof=mutation_proof,production_changes=False,DMA_verified=passed and a.dma,
        scope=('R0 frontend/DMA + DDR5 + generic SRAM' if a.dma else 'AXI128/address64 guard + real DDR5; single global burst; INCR1..16/SIZE0..4/128MiB at4GiB; FIFO4' if a.axi else 'native64 128MiB')+'; accelerated simulation PHY; no ASIC PHY/chip claim')
    (run/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    (work/('last_decode_run.json' if a.decode else 'last_dma_run.json' if a.dma else ('last_axi_run.json' if a.axi else 'last_run.json'))).write_text(json.dumps(dict(run_directory=str(run),result=result),indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return 0 if passed and (not a.mutations or mutation_proof) else 1


if __name__ == '__main__':
    sys.exit(main())
