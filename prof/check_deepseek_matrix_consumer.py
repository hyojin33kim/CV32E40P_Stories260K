#!/usr/bin/env python3
"""E72 independently checked software consumer contract; no new RTL execution."""
import argparse
from dataclasses import replace
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import subprocess
import sys

import deepseek_matrix_consumer_contract as c
import deepseek_weight_image as image
import deepseek_native_bank_contract as bank
import check_deepseek_weight_image as wi
import check_deepseek_matrix_formats as mf
import deepseek_fp8_mapping as fp
import check_deepseek_numeric_ref as nr

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'prof/deepseek_matrix_consumer_run.json'
SOURCES=('prof/deepseek_matrix_consumer_contract.py','prof/check_deepseek_matrix_consumer.py',
 'prof/deepseek_weight_image.py','prof/deepseek_matrix_formats.c','prof/deepseek_fp8_ref.c',
 'prof/deepseek_numeric_ref.c','prof/deepseek_fp8_mapping.py','prof/check_deepseek_matrix_formats.py',
 'prof/check_deepseek_numeric_ref.py','prof/check_deepseek_weight_image.py','prof/deepseek_native_bank_contract.py',
 'prof/deepseek_matrix_formats.py','prof/deepseek_command_contract.py','prof/deepseek_numeric_gates.py')

def snap():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}
def rejects(fn,kind=ValueError):
    try:fn()
    except kind:return
    raise AssertionError('unsafe operation accepted')
def job(m,ms,n,off,gen=1):
    k=min(512,n-off)
    return c.Tile(7,1,gen,m,ms,min(16,m-ms),n,off,k,off+k==n)
def word(memory,q):return int.from_bytes(memory.read(bank.WINDOWS[q.bank].base+q.word*4,4),'little')
def make_memory(m,n,ms,off):
    raw,scales=wi.source('fp4',m,n)
    blob,sha=image.build(raw,scales,'fp4',image.COMPACT4,m,n)
    loader=image.Loader(blob,sha)
    for w in bank.WINDOWS:loader.memory.data.update((w.base+i,0xa5) for i in range(w.size))
    assert loader.load(ms//16,off//512);loader.decode()
    return loader.memory,raw,scales

def feed(model,memory,rng,expected=None):
    trace=[]
    for _ in range(10000):
        q=model.request()
        if q is None:break
        assert not q.write and q.be==15
        if expected is not None:assert (q.bank,q.word)==expected[len(trace)],'native read plan'
        for _ in range(rng.randrange(4)):assert model.request()==q
        assert model.accept_request()==q
        assert model.request() is None
        model.reply(q,word(memory,q));trace.append(q)
        assert not model.failed and not model.fatal
    else:raise AssertionError('bounded progress')
    assert model.result is not None and model.pending is None
    return trace

def numerical(module,libs,seeds=(1,2,3),with_fraction=True):
    records=[]
    for seed in seeds:
        rng=random.Random(seed)
        for m,ms,n in ((16,0,32),(16,0,512),(19,16,640),(1,0,1280),(7,0,1024)):
            model=module.Consumer();rows=min(16,m-ms)
            x,_,sa,_=mf.fixture('fp4',rows,n)
            allraw,allsw=wi.source('fp4',m,n)
            row_weights=[allraw[(ms+r)*(n//2):(ms+r+1)*(n//2)] for r in range(rows)]
            row_scales=[list(allsw[(ms+r)*(n//32):(ms+r+1)*(n//32)]) for r in range(rows)]
            reference=[]
            for r in range(rows):
                vals=[mf.c_dot(lib,0,x,row_weights[r],sa,row_scales[r],n) for lib in libs]
                assert vals[0]==vals[1] and vals[0][0]==0
                if with_fraction:assert vals[0][1:]==mf.reference('fp4',x,row_weights[r],sa,row_scales[r],n)
                reference.append(vals[0][1:])
            counts=[]
            for off in range(0,n,512):
                k=min(512,n-off);t=job(m,ms,n,off,off//512+1)
                memory,_,_=make_memory(m,n,ms,off)
                before={a:v for a,v in memory.data.items()}
                act=bytearray(x[off:off+k]);asc=bytearray(sa[off//32:(off+k)//32])
                assert model.submit(t,act,asc,(t.epoch,t.generation))
                act[:]=bytes([127])*k;asc[:]=bytes([255])*len(asc) # prove snapshot, not live input
                # Independent observed-port schedule: active row16B stride, then bank words per k.
                expected=[(4,r*4+g) for r in range(rows) for g in range((k//32+3)//4)]
                expected += [(b,j) for j in range(k) for b in range((rows+3)//4)]
                trace=feed(model,memory,rng,expected)
                assert [(q.bank,q.word) for q in trace]==expected,'native read plan'
                assert all(q.generation==t.generation and q.epoch==t.epoch and q.sequence==i+1 for i,q in enumerate(trace))
                assert memory.data==before,'consumer wrote weight/scale memory'
                held=model.result
                for _ in range(5):assert model.result==held and not model.done and not model.halted
                assert not model.submit(t,bytes(x[off:off+k]),sa[off//32:(off+k)//32],(t.epoch,t.generation))
                rejects(model.ack_done,module.ProtocolFault)
                if not t.last:assert not held.bf16,'early BF16 output'
                else:
                    for r,(state,out) in enumerate(reference):
                        assert fp.equal_fp32(held.partials[r],state),'FP32 arithmetic/partial'
                        assert held.bf16[r]==out,'BF16 arithmetic'
                result=model.accept_result();assert model.done and not model.halted
                for _ in range(4):assert model.done and not model.submit(t,x[:k],sa[:k//32],(t.epoch,t.generation))
                model.ack_done();counts.append(len(trace))
                if not t.last:assert model.checkpoint.next_k==off+k and model.checkpoint.partials==result.partials
                else:assert model.checkpoint is None
            records.append(dict(seed=seed,m=m,m_start=ms,n=n,rows=rows,tiles=len(counts),native_reads=counts,partials=list(result.partials),bf16=list(result.bf16)))
    return records

def boundaries(module,libs):
    rows=[]
    for a,w,sa,sw in ((1,1,0,254),(126,7,254,254),(0,1,254,254),(128,1,0,0),(56,1,0,0)):
        raw=bytes([w|(w<<4)])*16;x=bytes([a])*32
        blob,sha=image.build(raw,bytes([sw]),'fp4',image.COMPACT4,1,32)
        loader=image.Loader(blob,sha)
        assert loader.load(0,0);loader.decode()
        model=module.Consumer();t=job(1,0,32,0)
        assert model.submit(t,x,bytes([sa]),(1,1))
        feed(model,loader.memory,random.Random(7))
        refs=[mf.c_dot(lib,0,x,raw,[sa],[sw],32) for lib in libs]
        assert refs[0]==refs[1] and refs[0][0]==0
        assert refs[0][1:]==mf.reference('fp4',x,raw,[sa],[sw],32)
        assert fp.equal_fp32(model.result.partials[0],refs[0][1]) and model.result.bf16[0]==refs[0][2],'gradual underflow/overflow/zero policy'
        rows.append(dict(x=a,w=w,sa=sa,sw=sw,partial=refs[0][1],bf16=refs[0][2]))
    assert rows[0]['partial']==0x3d000000 and rows[1]['partial']==0x7f800000
    return rows


def control(module):
    count=0;t=job(3,0,640,0);x=bytes([56])*512;sa=bytes([127])*16
    # Admission must be side-effect free; every invalid field gets its own case.
    bad=[dict(job=0),dict(epoch=0),dict(generation=2**32),dict(m_start=1),dict(rows=0),dict(rows=4),
         dict(n_total=639),dict(k_offset=32),dict(valid_k=480),dict(last=True),dict(source_format='FP8_E4M3'),
         dict(bank_format='FP4_E2M1'),dict(scale_owner='BLOCK32x32'),dict(layout='row_major'),dict(policy='GPU_GOLDEN')]
    for d in bad:
        model=module.Consumer();rejects(lambda:model.submit(replace(t,**d),x,sa,(1,1)))
        assert not model.busy and not model.request() and model.checkpoint is None;count+=1
    model=module.Consumer();rejects(lambda:model.submit(t,x,sa,(1,2)));count+=1
    for xx,ss in ((x[:-1],sa),(bytes([127])+x[1:],sa),(x,sa[:-1]),(x,bytes([255])+sa[1:])):
        rejects(lambda:module.Consumer().submit(t,xx,ss,(1,1)));count+=1
    assert not module.Consumer().submit(t,x,sa,(1,1),lease_ready=False);count+=1
    # Produce a real checkpoint and reject wrong identity/offset/generation/shape.
    memory,_,_=make_memory(3,640,0,0);model=module.Consumer();assert model.submit(t,x,sa,(1,1))
    feed(model,memory,random.Random(1));model.accept_result();model.ack_done();cp=model.checkpoint
    next_t=job(3,0,640,512,2)
    for d in (dict(job=8),dict(epoch=2),dict(generation=1),dict(m_total=4,rows=4),dict(n_total=768,valid_k=256)):
        badt=replace(next_t,**d);probe=module.Consumer();probe.checkpoint=cp
        rejects(lambda:probe.submit(badt,bytes([56])*badt.valid_k,bytes([127])*(badt.valid_k//32),(badt.epoch,badt.generation)));count+=1
    rejects(lambda:model.submit(t,x,sa,(1,1)));count+=1
    rejects(lambda:module.Consumer().submit(next_t,bytes([56])*128,bytes([127])*4,(1,2)));count+=1
    # Offered or accepted native reads survive stop until explicit reply drain.
    for accepted in (False,True):
        model=module.Consumer();model.submit(t,x,sa,(1,1));q=model.request()
        if accepted:model.accept_request()
        model.stop();assert model.checkpoint is None and not model.halted
        if not accepted:assert model.request()==q;model.accept_request()
        model.reply(q,0);assert model.halted and not model.public_valid and model.result is None
        model.discard();assert not model.busy;count+=1
    # Read/scale errors poison without publishing partial/output.
    for error_kind in ('response','scale','weight'):
        model=module.Consumer();model.submit(t,x,sa,(1,1));q=model.request();model.accept_request()
        if error_kind=='weight':
            while q.bank==4:
                model.reply(q,0x7f7f7f7f);q=model.request();model.accept_request()
        model.reply(q,0x7f7f7fff if error_kind=='scale' else 0x7f7f7f7f,error=error_kind=='response')
        assert model.failed and model.checkpoint is None and model.result is None and model.halted;count+=1
    # Stale native response cannot be treated as a successful word or safe reset.
    model=module.Consumer();model.submit(t,x,sa,(1,1));q=model.request();model.accept_request()
    rejects(lambda:model.reply(replace(q,generation=2),0),module.ProtocolFault)
    assert model.fatal and not model.halted and not model.result;rejects(model.discard,module.ProtocolFault);count+=1
    # Held success result during stop must remain stable until sink explicitly discards it.
    model=module.Consumer();model.submit(t,x,sa,(1,1));feed(model,memory,random.Random(2));held=model.result
    model.stop();assert model.result==held and not model.halted
    rejects(model.accept_result,module.ProtocolFault);model.accept_result(discard=True)
    assert model.halted and model.checkpoint is None and not model.public_valid;model.discard();count+=1
    # Stop invalidates a previously accepted checkpoint before done/lease release.
    model=module.Consumer();model.submit(t,x,sa,(1,1));feed(model,memory,random.Random(3));model.accept_result()
    assert model.checkpoint is not None;model.stop();assert model.checkpoint is None and not model.public_valid and model.halted;count+=1
    return count

MUTATIONS={
 'SCALE_OWNER':("self.scales[row][group]","self.scales[0][group]"),
 'SCALE_STRIDE':("row*4+g//4","row+g//4"),
 'LANE':("row=q.bank*4+lane","row=q.bank*4+(3-lane)"),
 'NO_CLEAR':("self.parts[row]=0","self.parts[row]=self.parts[row]"),
 'FTZ':("scaled=fp.op(self.parts[row],nr.ref_decode(80,self.sa[group]),True)","scaled=fp.op(self.parts[row],nr.ref_decode(80,self.sa[group]),True);scaled=0 if scaled&0x7f800000==0 else scaled"),
 'EARLY_BF16':("tuple(self.totals),out","tuple(nr.bf(nr.val(v))<<16 for v in self.totals),out"),
 'NO_WEIGHT_SCALE':("scaled=fp.op(scaled,nr.ref_decode(80,self.scales[row][group]),True)","scaled=scaled"),
 'INIT_LOST':("list(self.checkpoint.partials) if self.checkpoint else [0]*t.rows","[0]*t.rows"),
 'EARLY_OUTPUT':("if self.t.last else ()","if True else ()"),
 'LEASE':("if lease!=(t.epoch,t.generation):","if False:"),
 'IDENTITY':("checkpoint.identity!=t.identity","False"),
 'GENERATION':("t.generation<=checkpoint.previous_generation","False"),
 'EARLY_DONE':("self.done=False;self.reads=0;self.public_valid=False","self.done=True;self.reads=0;self.public_valid=False"),
 'EARLY_HALTED':("and self.result is None and not self.done and (not self.busy or self.aborted)","and (not self.busy or self.aborted)"),
 'LATE_RESPONSE':("request!=self.pending","False"),
 'STOP_CHECKPOINT':("self.aborted=True;self.done=False;self.plan.clear();self.checkpoint=None;self.public_valid=False","self.aborted=True;self.done=False;self.plan.clear();self.public_valid=False"),
}

def main():
    import datetime
    work=ROOT/'.scratch'/('consumer_e72_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S'))
    work.mkdir(parents=True,exist_ok=False);(work/'runner.pid').write_text(str(__import__('os').getpid())+'\n')
    (ROOT/'.scratch/deepseek_consumer_latest.txt').write_text(str(work)+'\n')
    ART.unlink(missing_ok=True);before=snap()
    mf.WORK=work;libs=[mf.build('O0'),mf.build('O2')]
    records=numerical(c,libs);edges=boundaries(c,libs);ctrl=control(c)
    print(f'PASS E72 C O0/O2 and Fraction: matrices={len(records)} rows={sum(r["rows"] for r in records)} tile_runs={sum(r["tiles"] for r in records)}')
    print(f'PASS E72 boundary cases={len(edges)}: gradual underflow/overflow/signed-zero candidate')
    print(f'PASS E72 software control cases={ctrl}; snapshot/scale/partial/result/done/stop/stale tokens')
    source=(ROOT/'prof/deepseek_matrix_consumer_contract.py').read_text();detected={}
    for name,(old,new) in MUTATIONS.items():
        assert source.count(old)==1,(name,source.count(old))
        path=work/f'mut_{name}.py';path.write_text(source.replace(old,new))
        spec=importlib.util.spec_from_file_location('e72_mut_'+name,path);mod=importlib.util.module_from_spec(spec);sys.modules[spec.name]=mod;spec.loader.exec_module(mod)
        try:
            numerical(mod,libs,seeds=(1,),with_fraction=False);boundaries(mod,libs);control(mod)
        except AssertionError as e:
            detected[name]=str(e);print('PASS semantic mutation',name,repr(str(e)))
        else:raise AssertionError('escaped mutation '+name)
    assert before==snap(),'source changed during run'
    # Existing hardware/firmware matches the exact E71 regression tree. No new quick run.
    paths=('acc','cv32e40p-master','gen','fpga','baseline','vfu')
    unchanged={p:subprocess.check_output(['git','rev-parse',f'HEAD:{p}'],text=True).strip() for p in paths}
    for p,h in unchanged.items():assert h==subprocess.check_output(['git','rev-parse',f'041093a:{p}'],text=True).strip()
    data=dict(experiment='E72',scope='proposed FP4-expanded consumer SOFTWARE contract; scalar policy candidate not GPU golden',
        matrices=len(records),numeric_rows=sum(r['rows'] for r in records),tile_runs=sum(r['tiles'] for r in records),
        control_cases=ctrl,boundary_cases=edges,semantic_mutations=detected,
        contract=dict(version='0.1_proposed_software_only',layout=c.LAYOUT,policy=c.POLICY,source_format='FP4_E2M1',bank_format='FP8_E4M3',scale_owner='ROW_K32',
          existing_MATRIX_JOB='UNSUPPORTED_unmodified',command_encoding='new_sideband_not_serialized',
          native_read_port='existing_E71_consumer_port_not_executed_here',response_tags='epoch/generation/sequence are software correlation labels, not E71 native wires',
          new_ports_required=['activation_and_scale_load','FP32_checkpoint_input','held_result_ready_discard','consumer_internal_fault_to_stop']),
        cc=subprocess.check_output(['cc','--version'],text=True).splitlines()[0],source_sha256=before,production_subtree_same_as_e71=unchanged,
        previous_quick='E71 50/50 OK exit0 cycle delta0; not rerun in E72',records=records,
        unverified=['consumer/matrix RTL','actual E71 controller/native-port execution with this consumer','GPU golden/model accuracy','result ports/serialization/physical partial storage','actual DDR/SRAM/CDC/isolation/synthesis/timing/area/power/tps'])
    ART.write_text(json.dumps(data,indent=2)+'\n')
    print(f'PASS E72 mutations={len(detected)} source={len(before)} unchanged hardware/firmware subtrees={len(unchanged)}; no new RTL/GPU/model/quick run')
if __name__=='__main__':main()
