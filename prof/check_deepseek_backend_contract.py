#!/usr/bin/env python3
"""Offline corpus/comparison tests; synthetic output never qualifies as GPU data."""
import argparse
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import patch
from types import SimpleNamespace

import deepseek_backend_contract as bc


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);p.add_argument('--bundle',type=Path,required=True);a=p.parse_args()
    work=bc.ROOT/'.scratch/deepseek_backend_e41';work.mkdir(parents=True,exist_ok=True)
    tracked=bc.ROOT/'prof/deepseek_backend_preparation_run.json';tracked.unlink(missing_ok=True)
    bundle=json.loads(a.bundle.read_text());digest=bc.validate_bundle(bundle)
    assert bc.source_audit(a.source_dir)==bundle['source_hashes']
    counts={k:sum(c['kind']==k for c in bundle['cases']) for k in ('quant','dot','attention')}
    assert counts==dict(quant=24,dot=4,attention=9)
    synthetic=dict(schema=1,provenance='synthetic-offline-fixture',bundle_sha256=digest,revision=bc.REVISION,source_hashes=bundle['source_hashes'],cases=[dict(id=c['id'],outputs=copy.deepcopy(c['expected'])) for c in bundle['cases']])
    r=bc.compare(bundle,synthetic,synthetic_test=True)
    assert r['all_bit_exact'] and r['synthetic'] and not r['gpu_execution_verified_here']
    print('OFFLINE MIRROR PASS',counts,flush=True)
    defects=[]
    def rejects(name,fn):
        try:fn()
        except (ValueError,RuntimeError):defects.append(name);print('DETECTED',name,flush=True)
        else:raise AssertionError('escaped '+name)
    rejects('synthetic provenance as GPU',lambda:bc.compare(bundle,synthetic))
    for name,change in [
        ('wrong corpus',lambda x:x.update(bundle_sha256='0'*64)),
        ('wrong revision',lambda x:x.update(revision='0'*40)),
        ('wrong source hash',lambda x:x.update(source_hashes={})),
        ('missing case',lambda x:x['cases'].pop()),
        ('duplicate case',lambda x:x['cases'].append(x['cases'][0])),
        ('wrong output shape',lambda x:x['cases'][0]['outputs']['codes'].pop()),
        ('wrong output type',lambda x:x['cases'][0]['outputs']['codes'].__setitem__(0,True)),
        ('out of range',lambda x:x['cases'][0]['outputs']['codes'].__setitem__(0,256)),
        ('missing output field',lambda x:x['cases'][0]['outputs'].pop('scales')),
    ]:
        changed=copy.deepcopy(synthetic);change(changed)
        rejects(name,lambda:bc.compare(bundle,changed,synthetic_test=True))
    # Numeric faults must report failure rather than be rejected as metadata.
    for kind,field in (('quant','scales'),('quant','packed'),('dot','output'),('attention','output')):
        changed=copy.deepcopy(synthetic);i=next(i for i,c in enumerate(bundle['cases']) if c['kind']==kind and (field!='packed' or c.get('mode')==1))
        changed['cases'][i]['outputs'][field][0]^=1
        report=bc.compare(bundle,changed,synthetic_test=True)
        assert not report['all_bit_exact'] and report['cases'][i]['mismatches'][field]==1
        defects.append(kind+' '+field);print('DETECTED numeric',kind,field,flush=True)
    for name,env in [('old torch',dict(torch='2.9.0',tilelang='0.1.12',capability=[9,0])),('wrong tilelang',dict(torch='2.10.0',tilelang='0.1.11',capability=[9,0])),('SM86',dict(torch='2.10.0',tilelang='0.1.12',capability=[8,6]))]:
        changed=copy.deepcopy(synthetic);changed.update(provenance='upstream-gpu',environment=env)
        rejects(name,lambda:bc.compare(bundle,changed))
    changed=copy.deepcopy(bundle);changed['cases'][0]['x'][0]^=1
    rejects('bundle content changed',lambda:bc.validate_bundle(changed))
    # No installed GPU modules needed. Prove preflight failure prevents source import.
    before=set(sys.modules)
    with patch.object(bc,'environment',return_value=dict(ready_for_import=False)):
        rejects('missing packages before upstream import',lambda:bc.run_gpu(a.source_dir,bundle))
    mock_env=dict(ready_for_import=True,packages=dict(torch=dict(version='2.10.0'),tilelang=dict(version='0.1.12')))
    mock_torch=SimpleNamespace(cuda=SimpleNamespace(is_available=lambda:True,get_device_capability=lambda:(8,6)))
    with patch.object(bc,'environment',return_value=mock_env),patch.dict(sys.modules,{'torch':mock_torch}):
        rejects('SM86 before upstream import',lambda:bc.run_gpu(a.source_dir,bundle))
    assert '_deepseek_pinned_kernel' not in sys.modules
    assert not ({'torch','tilelang'} & (set(sys.modules)-before))
    badfile=work/'bad_result.json';badfile.write_text(json.dumps(dict(synthetic,bundle_sha256='0'*64)))
    out=work/'stale_comparison.json';out.write_text('{"all_bit_exact":true}')
    run=subprocess.run([sys.executable,str(bc.ROOT/'prof/deepseek_backend_contract.py'),'compare','--bundle',str(a.bundle),'--result',str(badfile),'--out',str(out)],capture_output=True,text=True)
    assert run.returncode==2 and not out.exists(),'stale success survived'
    print('STALE OUTPUT REMOVAL PASS',flush=True)
    env=bc.environment()
    if not env['ready_for_import']:
        out=work/'stale_gpu_result.json';out.write_text('{"provenance":"upstream-gpu"}')
        run=subprocess.run([sys.executable,str(bc.ROOT/'prof/deepseek_backend_contract.py'),'run','--source-dir',str(a.source_dir),'--bundle',str(a.bundle),'--out',str(out)],capture_output=True,text=True)
        assert run.returncode==2 and not out.exists() and 'unavailable' in run.stderr
        print('ACTUAL CLI PREFLIGHT STOP PASS (missing packages; no upstream import)',flush=True)
    probe=bc.ROOT/'.scratch/deepseek_backend_gpu_probe.out'
    gpu_probe=probe.read_text().strip() if probe.exists() else 'not recorded'
    report=dict(schema=1,experiment='E41',local_gpu_probe=gpu_probe,phase='offline preparation only',bundle_sha256=digest,bundle_file_sha256=hashlib.sha256(a.bundle.read_bytes()).hexdigest(),bundle_bytes=a.bundle.stat().st_size,case_counts=counts,detected_faults=defects,stale_output_removal=True,preflight=env,adapter_gpu_tested=False,gpu_comparison_performed=False,upstream_executed=False,new_rtl=False,source_hashes=bundle['source_hashes'],tool_hashes={f:hashlib.sha256((bc.ROOT/f).read_bytes()).hexdigest() for f in ('prof/deepseek_backend_contract.py','prof/check_deepseek_backend_contract.py')})
    bc.save(tracked,report)
    print('E41 PASS OFFLINE ONLY; adapter/GPU result absent',len(defects),flush=True)

if __name__=='__main__':main()
