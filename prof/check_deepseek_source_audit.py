#!/usr/bin/env python3
"""Offline synthetic fixtures only: never downloads or executes upstream code."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch
import deepseek_source_audit as audit


def fixture(base):
    m=audit.load_manifest();m['synthetic_fixture']=True
    payload={'config.json':json.dumps(audit.EXPECTED).encode(),
             'README.md':b'Synthetic local fixture, not upstream source.\n',
             'requirements.txt':b'not-installed-placeholder==0\n'}
    for name,syms in audit.SYMBOLS.items():
        text="raise RuntimeError('fixture code must never execute')\n"
        text+='\n'.join(('def '+s+'()' if name=='kernel.py' else 'class '+s)+':\n    pass\n' for s in sorted(syms))
        payload[name]=text.encode()
    for row in m['files']:
        data=payload[Path(row['path']).name]
        row['size']=len(data);row['git_blob_sha1']=audit.git_blob(data)
        p=base/row['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data)
    m['total_bytes']=sum(r['size'] for r in m['files'])
    return m


def expect(diagnostic,fn):
    try:fn()
    except (ValueError,SyntaxError,UnicodeDecodeError) as e:
        assert diagnostic in str(e),(diagnostic,str(e))
    else:raise AssertionError('fault missed: '+diagnostic)
    print('FAULT DETECTED: '+diagnostic)


def main():
    real=audit.load_manifest();assert real['total_bytes']==107164 and len(real['files'])==7
    assert len(audit.EXPECTED)==31
    assert audit.git_blob(b'')=='e69de29bb2d1d6434b8b29ae775ad8c2e48c5391'
    with tempfile.TemporaryDirectory(prefix='deepseek-audit-fixture-') as td:
        root=Path(td);base=root/'sources';base.mkdir();m=fixture(base)
        mp=root/'fixture_manifest.json';mp.write_text(json.dumps(m))
        audit.load_manifest(mp)
        # No network is allowed anywhere in this test, including downloader guards.
        with patch('urllib.request.urlopen',side_effect=AssertionError('unexpected network')):
            result=audit.audit(base,m)
            assert result['synthetic_fixture'] and not result['model_executed']
            assert result['config_keys_checked']==31 and result['hashes_match_manifest']
            assert len(result['files'])==7
            print('FIXTURE PASS: seven files, 31 expected config keys, AST symbol checks; top-level raise never executed')
            expect('approval required',lambda:audit.download(base,real))
            expect('outside repository',lambda:audit.download(audit.ROOT,real,True))
            expect('empty directory',lambda:audit.download(base,real,True))
            r=m['files'][0];p=base/r['path'];original=p.read_bytes()
            p.write_bytes(original[:-1]);expect('size mismatch',lambda:audit.audit(base,m));p.write_bytes(original)
            changed=bytes([original[0]^1])+original[1:];p.write_bytes(changed)
            expect('Git blob mismatch',lambda:audit.audit(base,m));p.write_bytes(original)
            # Semantic fault has a consistent synthetic blob ID, so only shape check detects it.
            config=json.loads(original);config['dim']=2048;data=json.dumps(config).encode()
            bad=copy.deepcopy(m);bad['files'][0].update(size=len(data),git_blob_sha1=audit.git_blob(data))
            p.write_bytes(data);expect('config mismatch: dim',lambda:audit.audit(base,bad));p.write_bytes(original)
            config=json.loads(original);config['compress_ratios'][0]=False;data=json.dumps(config).encode()
            bad=copy.deepcopy(m);bad['files'][0].update(size=len(data),git_blob_sha1=audit.git_blob(data))
            p.write_bytes(data);expect('config mismatch: compress_ratios',lambda:audit.audit(base,bad));p.write_bytes(original)
            path=base/'inference/model.py';body=path.read_bytes();data=body.replace(b'class Transformer:',b'class WrongModel:')
            path.write_bytes(data);bad=copy.deepcopy(m)
            row=next(r for r in bad['files'] if r['path']=='inference/model.py');row.update(size=len(data),git_blob_sha1=audit.git_blob(data))
            expect('missing symbols',lambda:audit.audit(base,bad));path.write_bytes(body)
            path=base/'inference/kernel.py';body=path.read_bytes();data=body.replace(b'def sparse_attn():',b'class sparse_attn:')
            path.write_bytes(data);bad=copy.deepcopy(m)
            row=next(r for r in bad['files'] if r['path']=='inference/kernel.py');row.update(size=len(data),git_blob_sha1=audit.git_blob(data))
            expect('missing symbols',lambda:audit.audit(base,bad));path.write_bytes(body)
            bad=copy.deepcopy(m);bad['revision']='main';mp.write_text(json.dumps(bad))
            expect('revision differs',lambda:audit.load_manifest(mp))
            bad=copy.deepcopy(m);bad['files'][0]['url']=bad['files'][0]['url'].replace(audit.REVISION,'main');mp.write_text(json.dumps(bad))
            expect('unpinned file URL',lambda:audit.load_manifest(mp))
            bad=copy.deepcopy(m);bad['total_bytes']+=1;mp.write_text(json.dumps(bad))
            expect('total byte bound',lambda:audit.load_manifest(mp))
            mp.write_text(json.dumps(m))
        report=root/'report.json'
        for argv in ([sys.executable,str(Path(audit.__file__).resolve()),'--plan','--out',str(report)],
                     [sys.executable,str(Path(audit.__file__).resolve()),'--manifest',str(mp),'--source-dir',str(base),'--out',str(report)]):
            subprocess.run(argv,check=True,stdout=subprocess.DEVNULL)
        assert json.loads(report.read_text())['synthetic_fixture']
        bad=copy.deepcopy(m);bad['revision']='main';mp.write_text(json.dumps(bad))
        r=subprocess.run([sys.executable,str(Path(audit.__file__).resolve()),'--manifest',str(mp),'--plan','--out',str(report)],capture_output=True)
        assert r.returncode and not report.exists()
        print('CLI PASS: offline plan, synthetic audit, invalid manifest clears stale report')
    print('COMPLETE: fixture PASS, nine metadata/content faults detected; three pre-network download guards; no real source download/audit')


if __name__=='__main__':main()
