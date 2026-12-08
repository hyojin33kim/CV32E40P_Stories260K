#!/usr/bin/env python3
"""E49 specification checks. No AXI/backend RTL is built or claimed to pass."""
import csv,hashlib,json,os,signal,sys,tempfile,types
from pathlib import Path
import deepseek_axi_backend_plan as p
ROOT=Path(__file__).resolve().parents[1]


def check_phase(module,bursts,address,n,write=False):
    got=[]
    for b in bursts:
        assert 0<=b.size<=4 and 1<=b.beats<=16
        assert b.address%(1<<b.size)==0
        assert b.address//4096==(b.address+b.beats*(1<<b.size)-1)//4096
        if b.size!=4:assert b.beats==1
        masks=module.lanes(b)
        for i,a in enumerate(b.beat_addresses()):
            width=1<<b.size
            assert 0<=a<p.LIMIT and a+width<=p.LIMIT
            expected=sum(1<<j for j in range(a%16,a%16+width))
            assert masks[i]==expected and masks[i]<1<<16
            got.extend(range(a,a+width))
    assert got==list(range(address,address+n)),'over-read/gap/order/address truncation'


def require_reject(module,req):
    try:module.validate(req)
    except ValueError:return
    raise AssertionError('invalid service accepted')


def focuses(module):
    def bytes_exact():check_phase(module,module.phase_plan(0x100000001,17),0x100000001,17)
    def address64():check_phase(module,module.phase_plan(0x100000000,16),0x100000000,16)
    def strobes():check_phase(module,module.phase_plan(0x100000004,4),0x100000004,4,True)
    def indexlimit():require_reject(module,module.Request(module.INDEX_READ,0x1000,0,65))
    def ar_held():
        l=module.DrainLedger();l.present('AR',dict(beats=2));l.quiesce=True
        assert not l.drained(),'held AR disappeared from drain obligations'
    def early_b():
        l=module.DrainLedger();l.present('W',dict(beats=1,last=True));l.accept('W');l.write_response()
        assert l.protocol_fault,'B accepted without AW'
    def rlast():
        l=module.DrainLedger();l.present('AR',dict(beats=2));l.accept('AR');l.read_beat(True)
        assert l.protocol_fault,'early RLAST not quarantined'
    def response_hold():
        l=module.DrainLedger();l.quiesce=True;l.response_owed=True
        assert not l.drained(),'unretired service response ignored'
    def withdraw():
        l=module.DrainLedger();l.present('AW',dict(beats=2));
        try:l.withdraw('AW')
        except AssertionError:return
        raise AssertionError('AWVALID withdrawn while stalled')
    return dict(bytes_exact=bytes_exact,address64=address64,strobes=strobes,indexlimit=indexlimit,
                ar_held=ar_held,early_b=early_b,rlast=rlast,response_hold=response_hold,withdraw=withdraw)


def drain_checks():
    count=0
    # AW and W are allowed in either order, including W-before-AW while quiescing.
    for first in ('AW','W'):
        l=p.DrainLedger()
        payload=dict(beats=2,last=False)
        l.present(first,payload);l.quiesce=True
        assert not l.drained();assert not l.timeout()
        l.accept(first)
        other='W' if first=='AW' else 'AW'
        l.present(other,payload);l.accept(other)
        assert not l.drained()
        l.present('W',dict(beats=2,last=True));l.accept('W')
        assert not l.drained();l.write_response();l.response_owed=True
        assert not l.drained();l.response_owed=False
        assert l.ack();count+=1
    l=p.DrainLedger();l.present('AR',dict(beats=3));l.quiesce=True;l.accept('AR')
    assert not l.read_beat(False,response=2) and not l.drained()
    l.read_beat(False);assert not l.drained();l.read_beat(True);assert l.ack();count+=1
    for failure in ('early','missing','wrong_id','extra'):
        l=p.DrainLedger();l.present('AR',dict(beats=2));l.accept('AR');l.quiesce=True
        if failure=='early':l.read_beat(True);l.read_beat(True)
        elif failure=='missing':l.read_beat(False);l.read_beat(False)
        elif failure=='wrong_id':l.read_beat(False,rid=1);l.read_beat(True)
        else:l.read_beat(False);l.read_beat(True);l.read_beat(True)
        assert l.protocol_fault and not l.drained() and not l.timeout()
        l.isolate(True);assert l.ack();count+=1
    for ch in ('AR','AW','W'):
        l=p.DrainLedger();l.present(ch,dict(beats=1,last=True))
        l.present(ch,dict(beats=1,last=True))
        try:l.present(ch,dict(beats=2,last=False))
        except AssertionError:count+=1
        else:raise AssertionError('unstable VALID accepted')
    return count


def byte_roundtrip(req,plans):
    pattern=lambda a:((a>>8)^a*13^0x5a)&255
    buffer=[]
    for b in plans['read']:
        for a in b.beat_addresses():
            width=1<<b.size;lane=a%16
            # Other R lanes deliberately contain garbage: extract only the legal lanes.
            data=bytearray([0xa7]*16)
            for j in range(width):data[lane+j]=pattern(a+j)
            buffer.extend(data[lane:lane+width])
    if req.kind==p.ZERO:buffer=[0]*req.length
    if req.kind==p.INDEX_READ:
        assert buffer==[pattern(req.src+j) for j in range(req.length)];return
    written={};cursor=0
    for b in plans['write']:
        for a,mask in zip(b.beat_addresses(),p.lanes(b)):
            data=bytearray([0xdd]*16);width=1<<b.size;lane=a%16
            for j in range(width):data[lane+j]=buffer[cursor+j]
            for j in range(16):
                if mask>>j&1:written[(a//16)*16+j]=data[j]
            cursor+=width
    assert cursor==req.length and sorted(written)==list(range(req.dst,req.dst+req.length))
    assert [written[req.dst+j] for j in range(req.length)]==([0]*req.length if req.kind==p.ZERO else [pattern(req.src+j) for j in range(req.length)])


def summary(req,mode):
    plan=p.plan(req,single=mode=='single')
    return dict(mode=mode,kind=req.kind,src_offset=req.src%16,dst_offset=req.dst%16,bytes=req.length,
                read_transactions=len(plan['read']),write_transactions=len(plan['write']),
                read_beats=sum(b.beats for b in plan['read']),write_beats=sum(b.beats for b in plan['write']))


def main():
    (ROOT/'.scratch/deepseek_axi_backend_e49.pid').write_text(str(os.getpid())+'\n')
    before={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in ('prof/deepseek_axi_backend_plan.py','prof/check_deepseek_axi_backend_plan.py')}
    outputs=['deepseek_axi_backend_ports.csv','deepseek_axi_backend_acceptance.csv','deepseek_axi_backend_examples.csv','deepseek_axi_backend_run.json']
    for name in outputs:(ROOT/'prof'/name).unlink(missing_ok=True)
    count=0;roundtrips=0;max_tx=0;max_beats=0
    for so in range(16):
        for do in range(16):
            for n in range(1,257):
                req=p.Request(p.COPY,0x100000000+so,0x200000000+do,n)
                plans=p.plan(req)
                for side,address in [('read',req.src),('write',req.dst)]:
                    check_phase(p,plans[side],address,n,side=='write')
                    max_tx=max(max_tx,len(plans[side]));max_beats=max(max_beats,sum(b.beats for b in plans[side]))
                if n in (1,8,15,16,17,63,64,65,254,255,256):byte_roundtrip(req,plans);roundtrips+=1
                count+=1
    for kind in (p.ZERO,p.INDEX_READ):
        for off in range(16):
            for n in range(1,65 if kind==p.INDEX_READ else 257):
                req=p.Request(kind,0 if kind==p.ZERO else 0x100000000+off,0 if kind==p.INDEX_READ else 0x200000000+off,n)
                pl=p.plan(req);byte_roundtrip(req,pl);roundtrips+=1
                assert not pl['read'] if kind==p.ZERO else not pl['write']
    boundary=0
    for n in range(1,257):
        for address in ((1<<64)-n,0x100001000-n):
            check_phase(p,p.phase_plan(address,n),address,n);boundary+=1
    invalid=[p.Request(3,0,0,1),p.Request(p.COPY,0x1000,0x2000,0),p.Request(p.COPY,0x1000,0x2000,257),
        p.Request(p.COPY,0x1fff,0x3000,2),p.Request(p.COPY,0x1000,0x2fff,2),p.Request(p.COPY,(1<<64)-1,0x2000,2),
        p.Request(p.COPY,0x1000,0x1001,3),p.Request(p.INDEX_READ,0x1000,0,65),p.Request(p.INDEX_READ,0x1000,1,1),
        p.Request(p.ZERO,1,0x2000,1),p.Request(p.COPY,0x1000,0x2000,1,epoch=0),p.Request(p.COPY,0x1000,0x2000,1,tag=1<<32)]
    for req in invalid:require_reject(p,req)
    fs=focuses(p)
    for test in fs.values():test()
    dc=drain_checks()
    scratch=Path(tempfile.mkdtemp(prefix='axi_scope_e49_',dir=ROOT/'.scratch'))
    source=(ROOT/'prof/deepseek_axi_backend_plan.py').read_text()
    mutations=[
      ('overfetch','while width<16 and width*2<=length and address%(width*2)==0:width*=2','width=16','bytes_exact'),
      ('address32','Burst(address,size,beats)','Burst(address & 0xffffffff,size,beats)','address64'),
      ('strobes','<<(a%16)','<<0','strobes'),
      ('beats','Burst(address,size,beats)','Burst(address,size,beats+1)','bytes_exact'),
      ('indexlimit','req.length>64','req.length>256','indexlimit'),
      ('held_AR','self.valid or self.read_left','self.read_left','ar_held'),
      ('early_B','or not self.aw_taken or self.w_left','', 'early_b'),
      ('RLAST','or bool(last)!=(self.read_left==1)','', 'rlast'),
      ('response_owed','or self.response_owed','', 'response_hold'),
      ('withdraw',"assert channel not in self.valid,'cannot withdraw presented VALID'","self.valid.pop(channel,None)",'withdraw')]
    for name,old,new,focus in mutations:
        assert source.count(old)==1,(name,'mutation anchor')
        mutated=source.replace(old,new);path=scratch/(name+'.py');path.write_text(mutated)
        module=types.ModuleType('mut_'+name);sys.modules[module.__name__]=module
        exec(compile(mutated,str(path),'exec'),module.__dict__)
        try:focuses(module)[focus]()
        except AssertionError:print('PASS specification mutation detected',name,flush=True)
        else:raise AssertionError('mutation survived '+name)
    rows=[]
    for n,so,do in [(256,0,0),(256,1,7),(254,1,1),(8,0,8),(64,3,5)]:
        req=p.Request(p.COPY,0x100000000+so,0x200000000+do,n)
        rows.extend(summary(req,mode) for mode in ('mixed','single'))
    artifacts={}
    for name,data in [('ports',p.ports()),('acceptance',p.acceptance()),('examples',rows)]:
        target=ROOT/'prof'/f'deepseek_axi_backend_{name}.csv'
        with target.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]),lineterminator='\n');w.writeheader();w.writerows(data)
        artifacts[target.name]=hashlib.sha256(target.read_bytes()).hexdigest()
    assert before=={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in before},'source changed during run'
    report=dict(experiment='E49',scope='proposed backend port/byte/burst/drain contract; no backend RTL',
        plan_cases=count,copy_zero_index_roundtrips=roundtrips,boundary_cases=boundary,
        invalid_services=len(invalid),drain_scenarios=dc,focused_contracts=len(fs),mutations_detected=len(mutations),
        max_transactions_per_phase=max_tx,max_beats_per_phase=max_beats,
        ports=len(p.ports()),planned_RTL_acceptance=len(p.acceptance()),
        software_only=True,new_RTL_written=False,new_RTL_tested=False,physical_bus_drain_verified=False,
        quick_rerun=False,quick_reference='E48:50/50 OK, unchanged RTL/firmware',
        source_sha256=before,
        artifact_sha256=artifacts)
    (ROOT/'prof/deepseek_axi_backend_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print(f'E49 SOFTWARE SPEC PASS plans{count} bytechecks{roundtrips} boundaries{boundary} invalid{len(invalid)} drain{dc} focused{len(fs)} faults{len(mutations)} maxTx{max_tx}/maxBeats{max_beats} per phase',flush=True)
    print('Backend RTL/AXI signals/integration/timing not implemented or tested',flush=True)

def timeout_handler(signum,frame):
    raise TimeoutError('E49 suite exceeded60 seconds; timeout is failure, never a detected mutation')

if __name__=='__main__':
    signal.signal(signal.SIGALRM,timeout_handler);signal.alarm(60)
    main();signal.alarm(0)
