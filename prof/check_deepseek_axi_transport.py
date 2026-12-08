#!/usr/bin/env python3
"""E50 fixtures: E49 byte/burst oracle + E48 command/CQ/memory oracle, no new packages."""
import csv,hashlib,json,os,re,struct,sys
from pathlib import Path
import deepseek_axi_backend_plan as abi
import check_deepseek_transfer_control as front
ROOT=Path(__file__).resolve().parents[1]

def physical(req,fault=False):
    plans=abi.plan(req);out=[]
    for side in ('read','write'):
        for i,b in enumerate(plans[side]):
            out.append((int(side=='write'),b.address,b.size,b.beats-1,2 if fault and i==0 else 0,0))
            if fault:return out
    return out

def direct(path):
    count=0
    smoke_count=0
    with path.open('w') as f,path.with_name('direct_smoke.txt').open('w') as smoke:
        def put(name,req,error=False,wants=None):
            nonlocal count,smoke_count
            if wants is None:wants=[] if error else physical(req)
            text=f'{name} {req.kind} {req.src} {req.dst} {req.length} {int(error)} {len(wants)}\n'
            text+=''.join(' '.join(map(str,w))+'\n' for w in wants)
            f.write(text)
            if error or req.length in (1,8,15,16,17,63,64,65,254,255,256):smoke.write(text);smoke_count+=1
            count+=1
        for so in range(16):
            for do in range(16):
                for n in range(1,257):put('copy',abi.Request(0,0x100000000+so,0x200000000+do,n))
        for kind in (1,2):
            for off in range(16):
                for n in range(1,65 if kind==2 else 257):put('zero' if kind==1 else 'index',abi.Request(kind,0 if kind==1 else 0x100000000+off,0 if kind==2 else 0x200000000+off,n))
        for n in range(1,257):
            put('top_address',abi.Request(0,(1<<64)-n,0x200000000,n))
            put('page_end',abi.Request(0,0x100001000-n,0x200001000-n,n))
        invalid=[abi.Request(3,0,0,1),abi.Request(0,0x1000,0x2000,0),abi.Request(0,0x1000,0x2000,257),
          abi.Request(0,0x1fff,0x3000,2),abi.Request(0,0x1000,0x2fff,2),abi.Request(0,(1<<64)-1,0x2000,2),
          abi.Request(0,0x1000,0x1001,3),abi.Request(2,0x1000,0,65),abi.Request(2,0x1000,1,1),abi.Request(1,1,0x2000,1)]
        for req in invalid:put('invalid',req,True)
        for response in (2,3):
            for beat in (0,7,15):
                req=abi.Request(0,0x100000000,0x200000000,256)
                wants=physical(req)[:1];w=list(wants[0]);w[4]=response;w[5]=beat
                put('read_error',req,True,[tuple(w)])
            for burst in (0,4,8):
                req=abi.Request(0,0x100000001,0x200000001,254);wants=physical(req)[:burst+1]
                w=list(wants[-1]);w[4]=response;wants[-1]=tuple(w)
                put('read_error',req,True,wants)
            for burst in (0,4,8):
                req=abi.Request(0,0x100000001,0x200000001,254);wants=physical(req)
                pos=next(i for i,w in enumerate(wants) if w[0]==1)+burst
                wants=wants[:pos+1];w=list(wants[-1]);w[4]=response;wants[-1]=tuple(w)
                put('write_error',req,True,wants)
    return count,smoke_count

def joint(path):
    cases=[c for c in front.vectors() if c['fault']<0 or c['mode']==1]
    with path.open('w') as f:
        f.write(str(len(cases))+'\n')
        for c in cases:
            f.write(c['name']+'\n');f.write(' '.join(map(str,struct.unpack('<48I',c['raw'])))+'\n')
            f.write(str(len(c['indices']))+' '+' '.join(map(str,c['indices']))+'\n')
            wants=[]
            for i,(k,s,d,n) in enumerate(c['requests']):
                wants+=physical(abi.Request(k,s,d,n),i==c['fault'])
            f.write(str(len(wants))+'\n')
            for w in wants:f.write(' '.join(map(str,w))+'\n')
            f.write(' '.join(map(str,struct.unpack('<16I',c['completion'])))+'\n')
            f.write(str(len(c['checks']))+'\n')
            for x in c['checks']:f.write(' '.join(map(str,x))+'\n')
    return len(cases)

def hashes():
    paths=sorted((ROOT/'acc/deepseek_r0').glob('*.sv'))+sorted((ROOT/'acc/deepseek_r0/tb_axi').glob('*'))
    paths += [Path(__file__).resolve(),ROOT/'prof/deepseek_axi_backend_plan.py',ROOT/'prof/check_deepseek_transfer_control.py',ROOT/'prof/deepseek_command_contract.py']
    return {str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest() for p in paths if p.is_file()}

def record(out):
    before=json.loads((out/'source_before.json').read_text());assert before==hashes(),'source changed during test'
    counts=json.loads((out/'fixture_counts.json').read_text());results=[]
    for kind in ('backend','joint'):
        for seed in (1,2,3,4):
            text=(out/f'{kind}_{seed}.out').read_text()
            m=re.search(r'PASS AXI '+kind+r' cases (\d+) cycles (\d+)',text)
            expected=(counts['direct'] if seed==1 else counts['direct_smoke'])+21 if kind=='backend' else counts['joint']+6
            assert m and int(m[1])==expected and 'FAIL' not in text,(kind,seed,text)
            results.append(dict(kind=kind,seed=seed,cases=int(m[1]),cycles=int(m[2])))
    names=('OVERFETCH','STROBE','RERROR','BERROR','LAST','ADDR32','DRAIN','ISOLATE','ACKRACE')
    faults=[]
    reasons=dict(OVERFETCH='AR oracle mismatch/overfetch',ADDR32='AR oracle mismatch/overfetch',
        STROBE='WSTRB oracle mismatch',RERROR='AW oracle mismatch',BERROR='AW oracle mismatch',
        LAST='protocol fault not detected',DRAIN='protocol fault reused before isolation',
        ISOLATE='protocol fault reused before isolation',ACKRACE='held ACK admitted unregistered response')
    for name in names:
        text=(out/f'mut_{name}.out').read_text();assert text.strip()=='FAIL AXI backend '+reasons[name],name
        faults.append(dict(name=name,semantic_failure=text.strip(),exit_code=1))
    coverage=[]
    for x in abi.acceptance():
        x=dict(x)
        x['status']='rtl_simulated'
        if x['id']=='BT-22':x['status']='rtl_no_false_ack; watchdog_deferred'
        if x['id']=='BT-23':x['status']='rtl_simulated; external_isolation_assumed'
        if x['id']=='BT-25':x['status']='deferred128_performance'
        coverage.append(x)
    target=ROOT/'prof/deepseek_axi_transport_acceptance.csv'
    with target.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(coverage[0]),lineterminator='\n');w.writeheader();w.writerows(coverage)
    report=dict(experiment='E50',scope='standalone backend+frontend wrapper RTL; C++ AXI subordinate',
        fixture_counts=counts,results=results,mutations=faults,source_sha256=before,
        fixture_sha256={n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ('direct.txt','direct_smoke.txt','joint.txt')},
        acceptance_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),strict_lint=True,
        strict_lint_exception='UNUSEDSIGNAL',actual_AXI_RTL_signals_tested=True,
        physical_bus_isolation_implemented=False,production_SoC_integrated=False,
        pipeline128_verified=False,timing_synthesis_board_verified=False,
        full_quick='separate existing production regression; see E50 quick raw')
    (ROOT/'prof/deepseek_axi_transport_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('PASS E50 source hash stability and metadata/coverage',flush=True)

if __name__=='__main__':
    if sys.argv[1]=='--snapshot':
        for name in ('deepseek_axi_transport_run.json','deepseek_axi_transport_acceptance.csv'):(ROOT/'prof'/name).unlink(missing_ok=True)
        Path(sys.argv[2]).write_text(json.dumps(hashes(),indent=2)+'\n')
    elif sys.argv[1]=='--record':record(Path(sys.argv[2]))
    else:
        out=Path(sys.argv[1]);out.mkdir(parents=True,exist_ok=True)
        a,sm=direct(out/'direct.txt');b=joint(out/'joint.txt')
        (out/'fixture_counts.json').write_text(json.dumps(dict(direct=a,direct_smoke=sm,joint=b))+'\n')
        print(f'E50 oracle fixtures direct{a} smoke{sm} joint{b}',flush=True)
