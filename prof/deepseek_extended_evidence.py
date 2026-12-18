#!/usr/bin/env python3
"""Read-only source integrity and actual extended RTL-suite evidence."""
import argparse,hashlib,json,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
DENSE=('SCALE','BANK','ROUTER','RESET','CP','EARLY','HOLD','DRAIN','LINEAGE','BF16','WRAP_GUARD')
ATT=('ALPHA','PROB','SINK','SCALE','TILE32','DEN_BF16','HOLD','DRAIN','MASK')
def snapshot():
    paths=set()
    for base in ('acc/deepseek_r1','acc/deepseek_attention'):
        paths.update(p for p in (ROOT/base).rglob('*') if p.is_file() and p.suffix in ('.sv','.cpp','.sh','.txt','.vlt'))
    for f in ('prof/deepseek_extended_evidence.py','prof/check_deepseek_dense_rtl.py','prof/deepseek_dense_contract.py',
        'prof/check_deepseek_attention_rtl.py','prof/check_deepseek_numeric_ref.py','prof/deepseek_numeric_ref.c',
        'prof/check_deepseek_matrix_formats.py','prof/deepseek_matrix_formats.py','prof/deepseek_matrix_formats.c',
        'prof/deepseek_fp8_ref.c','prof/deepseek_fp8_mapping.py','prof/deepseek_numeric_gates.py',
        'acc/vfu_lane.sv','acc/vfu_exp2.sv','vfu/ref/sf_exp.c'):
        paths.add(ROOT/f)
    for f in ('acc/deepseek_r1/tb_dense/sources.txt','acc/deepseek_attention/tb/sources.txt','acc/deepseek_r1/tb_control/sources.txt'):
        for line in (ROOT/f).read_text().splitlines():
            if line and not line.startswith('+'):paths.add((ROOT/line).resolve())
    paths.update((ROOT/'cv32e40p-master/rtl/vendor/pulp_platform_common_cells/include').rglob('*.svh'))
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)}
def main():
    p=argparse.ArgumentParser();p.add_argument('phase',choices=('begin','end'));p.add_argument('kind',choices=('dense','attention'));p.add_argument('out',type=Path);a=p.parse_args();out=a.out.resolve()
    artifact=ROOT/('prof/deepseek_'+a.kind+'_rtl_run.json')
    if a.phase=='begin':
        artifact.unlink(missing_ok=True);(out/'source_hashes.json').write_text(json.dumps(snapshot(),indent=2)+'\n');return
    before=json.loads((out/'source_hashes.json').read_text());assert before==snapshot(),'source changed during suite'
    cases=json.loads((out/(a.kind+'_meta.json')).read_text())
    runs=[(out/f'seed_{i}.out').read_text().strip() for i in (1,2,3,4)]
    assert all(s.startswith(f'PASS {a.kind} RTL seed={i} ') for i,s in zip((1,2,3,4),runs))
    names=DENSE if a.kind=='dense' else ATT
    faults={n:(out/f'mut_{n}.out').read_text().strip() for n in names}
    assert all(s.startswith('FAIL '+a.kind+' RTL ') or (a.kind=='dense' and k=='WRAP_GUARD' and s.startswith('FAIL dense R0 integration dense wrapper job guard')) for k,s in faults.items())
    j=dict(experiment='E79' if a.kind=='dense' else 'E80',kind=a.kind,cases=cases,runs=runs,mutations=faults,
        source_hashes=before,GPU_verified=False,R02_closed=False,production_soc_integrated=False,
        synthesis_timing_verified=False,verilator=subprocess.check_output(['verilator','--version'],text=True).strip(),
        compiler=subprocess.check_output(['cc','--version'],text=True).splitlines()[0])
    if a.kind=='dense':
        joint=[(out/f'joint_{i}.out').read_text().strip() for i in (1,2,3,4)]
        assert all(s.startswith(f'PASS dense R0 integration seed={i} ') for i,s in zip((1,2,3,4),joint))
        j['R0_integration_runs']=joint
    artifact.write_text(json.dumps(j,indent=2)+'\n')
    print(f'PASS {a.kind} source hashes unchanged={len(before)}; mutations={len(faults)}; R02 open')
if __name__=='__main__':main()
