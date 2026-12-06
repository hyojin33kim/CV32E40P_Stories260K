#!/usr/bin/env python3
"""Prove fault detection, then run legacy 54 cases or P2/128 KiB 24 cases."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sim',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--p2',action='store_true')
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'suite.complete').unlink(missing_ok=True)
    (a.out/'suite.pid').write_text(str(os.getpid())+'\n')
    runner=Path(__file__).with_name('deepseek_tiles.py')
    extra=['--p2'] if a.p2 else []
    mutations=[('address','output bytes differ'),('length','output bytes differ'),('sentinel','sentinel overwritten')]
    if a.p2:mutations.append(('pack','packing sentinel overwritten'))
    for name,diagnostic in mutations:
        cmd=[sys.executable,'-u',str(runner),'--sim',str(a.sim),'--out',str(a.out/('mut_'+name)),
             '--mutation',name,'--case','gather_pack16_65' if a.p2 else 'gather_per_row_scattered',*extra]
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
        (a.out/('mut_'+name+'.log')).write_text(r.stdout+r.stderr)
        if r.returncode!=1 or diagnostic not in r.stdout:
            print(f'FAIL mutation {name}: not rejected for the expected reason',flush=True)
            print(r.stdout+r.stderr,flush=True)
            return 1
        print(f'MUTATION DETECTED: {name}: {diagnostic}',flush=True)
    count=24 if a.p2 else 54
    print(f'Starting normal sweep ({count} cases)',flush=True)
    with (a.out/'sweep.log').open('w') as f:
        r=subprocess.run([sys.executable,'-u',str(runner),'--sim',str(a.sim),'--out',str(a.out/'sweep'),*extra],
                         stdout=f,stderr=subprocess.STDOUT,timeout=3600)
    if r.returncode:
        print('FAIL sweep; see sweep.log',flush=True)
        return 1
    metadata=json.loads((a.out/'sweep'/'metadata.json').read_text())
    results=json.loads((a.out/'sweep'/'results.json').read_text())
    if not metadata['completed'] or len(results)!=count:
        print('FAIL incomplete sweep metadata/results',flush=True)
        return 1
    (a.out/'suite.complete').write_text(f'{count} PASS; {len(mutations)} mutations detected\n')
    print(f'PASS: {count}/{count} synthetic RTL cases; {len(mutations)}/{len(mutations)} firmware faults detected',flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
