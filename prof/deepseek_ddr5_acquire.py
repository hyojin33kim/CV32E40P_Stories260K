#!/usr/bin/env python3
"""Approved, bounded acquisition to an empty external directory; no global install."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import tarfile
import urllib.request

PINS={
 'migen':('m-labs/migen','0fb91737090fe45fd764ea3f71257a4c53c7a4ae'),
 'litex':('antmicro/litex','eadfa2f24ec5a6ab7130d96e3eade73239319452'),
 'litedram':('antmicro/litedram','0f1592b3534dc2b8ae74c9bf3151c777ba24b49a'),
}
PACKAGES={
 'setuptools':'>=65,<81','wheel':'>=0.43,<1','packaging':'>=24,<26',
 'pyserial':'==3.5','requests':'>=2.32.4,<3','param':'>=2,<3',
 'PyYAML':'>=6,<7','colorama':'==0.4.6','urllib3':'>=2,<3',
 'certifi':'','charset-normalizer':'>=3,<4','idna':'>=3,<4',
}

def acquire(work,budget):
    if any(work.iterdir()):raise ValueError('work directory must be empty')
    root=Path(__file__).resolve().parents[1]
    lock=json.loads((root/'prof/deepseek_ddr5_sources.json').read_text())
    if work==root or root in work.parents:raise ValueError('external sources must stay outside repository')
    for directory in ('downloads','sources','wheels'):(work/directory).mkdir()
    used=0;files=[]
    def save_budget():
        (work/'network_budget.json').write_text(json.dumps(dict(limit_bytes=budget,received_bytes=used,files=files),indent=2)+'\n')
    def fetch(url,dest):
        nonlocal used
        req=urllib.request.Request(url,headers={'User-Agent':'DeepSeek-DDR5-approved-source-audit'})
        with urllib.request.urlopen(req,timeout=60) as r,dest.open('xb') as f:
            advertised=r.headers.get('Content-Length')
            if advertised and int(advertised)>budget-used:
                raise RuntimeError('response would exceed approved network byte budget')
            while True:
                remaining=budget-used
                if remaining<=0:raise RuntimeError('approved network byte budget exhausted')
                data=r.read(min(65536,remaining))
                if not data:break
                used+=len(data);save_budget()
                if used>budget:raise RuntimeError('approved network byte budget exceeded')
                f.write(data)
        files.append(dict(url=url,path=str(dest.relative_to(work)),bytes=dest.stat().st_size,
                          sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
        save_budget();print('FETCH',dest.name,dest.stat().st_size,'total',used,flush=True)
    source_records=[]
    for name,(repo,sha) in PINS.items():
        archive=work/'downloads'/(name+'.tar.gz')
        fetch(f'https://codeload.github.com/{repo}/tar.gz/{sha}',archive)
        with tarfile.open(archive) as t:
            members=t.getmembers()
            if sum(m.size for m in members)>512*1024*1024:raise RuntimeError('unexpected archive expanded size')
            top={m.name.split('/')[0] for m in members}
            if len(top)!=1:raise RuntimeError('unexpected archive layout')
            t.extractall(work/'sources',filter='data')
        (work/'sources'/next(iter(top))).rename(work/'sources'/name)
        source_records.append(dict(name=name,repository=repo,revision=sha,archive_sha256=files[-1]['sha256']))
        if source_records[-1] != next(e for e in lock['sources'] if e['name']==name):
            raise RuntimeError('source archive differs from reviewed lock: '+name)
    # pip's vendored packaging supports wheel/tag selection before dependencies
    # are installed. Binary wheels only; local install will run without index.
    from pip._vendor.packaging.specifiers import SpecifierSet
    from pip._vendor.packaging.tags import sys_tags
    from pip._vendor.packaging.utils import parse_wheel_filename
    from pip._vendor.packaging.version import Version,InvalidVersion
    supported=set(sys_tags());selected=[]
    for project,constraint in PACKAGES.items():
        frozen=next(e for e in lock['wheels'] if e['project']==project)
        metadata=work/'downloads'/(project+'.json')
        fetch(f'https://pypi.org/pypi/{project}/json',metadata)
        data=json.loads(metadata.read_text());allowed=SpecifierSet(constraint);choices=[]
        for version,releases in data['releases'].items():
            try:v=Version(version)
            except InvalidVersion:continue
            if str(v)!=frozen['version']:continue
            if v.is_prerelease or v.is_devrelease or v not in allowed:continue
            for release in releases:
                if release.get('yanked') or not release['filename'].endswith('.whl'):continue
                if release['filename']!=frozen['filename']:continue
                requires=release.get('requires_python')
                if requires and Version('.'.join(map(str,sys.version_info[:3]))) not in SpecifierSet(requires):continue
                _,_,_,tags=parse_wheel_filename(release['filename'])
                if tags&supported:choices.append((v,release))
        if not choices:raise RuntimeError('no compatible binary wheel for '+project)
        version,release=max(choices,key=lambda x:x[0])
        dest=work/'wheels'/release['filename'];fetch(release['url'],dest)
        actual=hashlib.sha256(dest.read_bytes()).hexdigest()
        if actual!=release['digests']['sha256'] or actual!=frozen['sha256']:
            raise RuntimeError('wheel digest mismatch')
        selected.append(dict(project=project,version=str(version),filename=dest.name,sha256=actual))
    result=dict(sources=source_records,wheels=selected,received_bytes=used,limit_bytes=budget,
                rowhammer_revision='9e0561b3359c0532e31dc3a3c512214114627a62',
                source_execution_verified=False,DDR5_functional_verified=False)
    (work/'acquisition.json').write_text(json.dumps(result,indent=2)+'\n')
    print('ACQUIRED sources=3 wheels='+str(len(selected))+' bytes='+str(used),flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True)
    p.add_argument('--max-bytes',type=int,default=100_000_000)
    a=p.parse_args()
    if not 0<a.max_bytes<=100_000_000:raise ValueError('100MB maximum authorized')
    a.work.mkdir(parents=True,exist_ok=True);acquire(a.work.resolve(),a.max_bytes)
