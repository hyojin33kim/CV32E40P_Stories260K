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
from pathlib import Path
import subprocess
import sys
import venv

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--work', type=Path, required=True)
    p.add_argument('--install', action='store_true', help='offline only, dedicated venv')
    a = p.parse_args()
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
             '"litedram.phy.ddr5.sdram_simulation_model"]}))')
    imported = json.loads(subprocess.check_output([python,'-c',probe], env=env))
    source_hashes = {}
    for module, path in imported.items():
        relative = Path(*module.split('.')).with_suffix('.py')
        expected = work/'sources/litedram'/relative
        digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
        if digest != hashlib.sha256(expected.read_bytes()).hexdigest():
            raise ValueError('installed source differs: '+module)
        source_hashes[str(relative)] = digest
    if execute('generate', [python,ROOT/'prof/deepseek_ddr5_generate.py','--out',run/'rtl']):
        raise RuntimeError('RTL generation failed')
    if execute('build', ['verilator','--cc','--exe','--build','-j','4','-Wno-fatal',
                  '--top-module','ddr5_fixture','--Mdir',run/'obj',
                  run/'rtl/ddr5_fixture.v',ROOT/'prof/deepseek_ddr5_smoke.cpp']):
        raise RuntimeError('Verilator build failed')
    status = execute('smoke', [run/'obj/Vddr5_fixture'], timeout=60)
    output = (run/'smoke.out').read_text()
    issues = [x for x in output.splitlines() if '[ERROR]' in x or '[WARN]' in x or 'FAIL' in x]
    passed = status == 0 and not issues and 'PASS DDR5 native' in output
    result = dict(download_bytes=acquired['received_bytes'], budget_bytes=acquired['limit_bytes'],
        verified_archives_and_wheels=checked, imported_source_sha256=source_hashes,
        isolated_venv=True, offline_pip_check=True, rtl_generated=True, rtl_executed=True,
        smoke_exit=status, model_error_count=output.count('[ERROR]'),
        model_warning_count=output.count('[WARN]'),
        data_mismatch_count=output.count('FAIL addr='), issues=issues,
        DDR5_functional_verified=passed, accelerated_init=True,
        reset_training_verified=False, chip_level_verified=False,
        mutation_proof=False,
        production_changes=False)
    (run/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    (work/'last_run.json').write_text(json.dumps(dict(run_directory=str(run),result=result),indent=2)+'\n')
    print(json.dumps(result,indent=2))
    return 0 if passed else 1


if __name__ == '__main__':
    sys.exit(main())
