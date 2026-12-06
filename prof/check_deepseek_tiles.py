#!/usr/bin/env python3
"""Prove fault detection, then run the 54-case unchanged-RTL kernel sweep."""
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
    a=p.parse_args()
    a.out.mkdir(parents=True,exist_ok=True)
    (a.out/'suite.complete').unlink(missing_ok=True)
    (a.out/'suite.pid').write_text(str(os.getpid())+'\n')
    runner=Path(__file__).with_name('deepseek_tiles.py')
    for name,diagnostic in [('address','output bytes differ'),('length','output bytes differ'),('sentinel','sentinel overwritten')]:
        cmd=[sys.executable,'-u',str(runner),'--sim',str(a.sim),'--out',str(a.out/('mut_'+name)),
             '--mutation',name,'--case','gather_per_row_scattered']
        r=subprocess.run(cmd,capture_output=True,text=True,timeout=240)
        (a.out/('mut_'+name+'.log')).write_text(r.stdout+r.stderr)
        if r.returncode!=1 or diagnostic not in r.stdout:
            print(f'FAIL mutation {name}: not rejected for the expected reason',flush=True)
            print(r.stdout+r.stderr,flush=True)
            return 1
        print(f'MUTATION DETECTED: {name}: {diagnostic}',flush=True)
    print('Starting normal sweep (54 cases)',flush=True)
    with (a.out/'sweep.log').open('w') as f:
        r=subprocess.run([sys.executable,'-u',str(runner),'--sim',str(a.sim),'--out',str(a.out/'sweep')],
                         stdout=f,stderr=subprocess.STDOUT,timeout=3600)
    if r.returncode:
        print('FAIL sweep; see sweep.log',flush=True)
        return 1
    metadata=json.loads((a.out/'sweep'/'metadata.json').read_text())
    results=json.loads((a.out/'sweep'/'results.json').read_text())
    if not metadata['completed'] or len(results)!=54:
        print('FAIL incomplete sweep metadata/results',flush=True)
        return 1
    (a.out/'suite.complete').write_text('54 PASS; 3 mutations detected\n')
    print('PASS: 54/54 synthetic RTL cases; 3/3 firmware faults detected',flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
