#!/usr/bin/env python3
"""DAG, tile, ABI/address and DMA-state fault tests; no tensor arithmetic execution."""
import argparse
from collections import Counter
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import shutil
import struct
import sys
import tempfile

import deepseek_execution_contract as dag
import deepseek_command_contract as abi
from deepseek_budget import matrix_rows,context_budget


def graph_check(module):
    for context in (4096,4097,32768,1048576):
        g=module.build(context);nodes=g['nodes'];module.validate(g)
        by=Counter(n['accounting_group'] for n in nodes if n['kind']=='MATRIX')
        expected={r['operator']:r['calls_per_decode'] for r in matrix_rows()}
        if context%2:expected['index.key']=1
        assert dict(by)==expected,'matrix calls/parity'
        assert g['matrix_mac']==16129982464-(196608 if context%2 else 0)
        b=context_budget(context)
        assert g['index_mac']==b['candidate_only_index_mac'],'candidate scope'
        assert g['attention_mac']==b['attention_mac'],'38 compressed and 2 window-only'
        assert g['matrix_coarse_jobs']==(1470 if context%2==0 else 1467)
        assert g['internal_matrix_tiles']==(2057376 if context%2==0 else 2057352)
        bylayer={i:[n for n in nodes if n['layer']==i] for i in range(40)}
        for layer,ns in bylayer.items():
            named={n['operator']:n for n in ns}
            assert len([n for n in ns if n['operator'].endswith('_w2')])==7,'selected experts'
            pre=named['hc_pre_ffn'];assert f'L{layer}.attn_pre' in pre['inputs'],'HC coefficient handoff'
            prev='identity_pre_mix' if not layer else f'L{layer-1}.ffn_pre'
            assert prev in named['hc_pre_attention']['inputs'],'previous FFN pre-mix'
            if layer in (2,8,14,20):
                owns=context%2==0 or layer==20
                if owns:assert named['index_key']['id']<named['compressed_rope_pack']['id'],'latent before RoPE'
                assert ('main_cache_publish' in named)==owns,'cache append parity'
            if layer in (24,28,32,36):
                scan=named['index_scan'];assert 'L20.candidate_records' in scan['inputs'],'candidate source edge'
                assert scan['extra']['key_owner']==20
            att=named['QK_softmax_AV'];assert f'L{layer}.window_visible' in att['inputs'],'read after write publication'
        assert nodes[-1]['operator']=='host_sampling_and_return' and nodes[-1]['extra']['full_logits']
    # Independent tile coverage and boundary flags including tails/large M/N.
    for m,n in ((1,1),(17,513),(24,1280),(64,20480),(129280,5120)):
        tiles=list(module.matrix_tiles(m,n));assert sum(t['m_count']*t['k_count'] for t in tiles)==m*n
        for t in tiles:
            assert 1<=t['m_count']<=16 and 1<=t['k_count']<=512
            assert t['first']==(t['k0']==0),'tile first'
            assert t['last']==(t['k0']+t['k_count']==n),'tile last'
            assert t['accumulator_dtype']=='fp32' and t['cast_output_only_when_last'],'partial cast'
            assert t['scale_k_block']==32
    module.validate_routes([0,1,2,381,382,383])
    for ids in ([0]*6,[0,1,2,3,4,384],[0,1,2,3,4],[-1,1,2,3,4,5]):
        try:module.validate_routes(ids)
        except ValueError:pass
        else:raise AssertionError('route guard')


def regions():
    return [abi.Region('global',1<<32,1<<25),abi.Region('shared',0x10000000,480*1024,kind='shared'),
            abi.Region('private',0x20000000,32*1024,kind='private'),abi.Region('readonly',1<<40,4096,True,False)]


def command(**kw):
    d=dict(opcode=abi.DMA_COPY,epoch=1,tag=1,src0=(1<<32)+4080,dst=0x10000000,byte_length=1500)
    d.update(kw);return abi.decode(abi.encode(d))


def matrix():
    return command(opcode=abi.MATRIX_JOB,src0=0x10000000,src1=(1<<32)+0x10000,scale0=0x10004000,scale1=(1<<32)+0x20000,
        dst=(1<<32)+0x30000,partial=0x10008000,byte_length=0,rows=17,cols=1280,n_total=1280,
        stride1=640,stride_dst=2,scale_stride=40,fmt0=abi.FP8,fmt1=abi.FP4,fmt_dst=abi.BF16,numeric_policy=1)


def rejects(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('expected rejection')


def protocol_check():
    rs=regions();d=command();raw=abi.encode(d)
    assert len(raw)==192 and abi.decode(raw)==d
    assert struct.unpack_from('<Q',raw,24)[0]>0xffffffff
    for data in (raw[:-1],raw[:160]+b'\1'+raw[161:],bytes(192)):rejects(lambda data=data:abi.decode(data))
    for change in (dict(src0=(1<<64)-4,byte_length=8),dict(dst=1<<40),dict(dst=d['src0']),dict(row_bytes=1),dict(opcode=99),dict(byte_length=0)):
        rejects(lambda change=change:abi.validate(dict(d,**change),rs))
    md=matrix();abi.validate(md,rs)
    for change in (dict(scale_stride=39),dict(cols=1279,n_total=1279),dict(partial=md['src0']),dict(partial=0x10000000+480*1024-32),dict(n_offset=32),dict(numeric_policy=0),dict(fmt0=abi.FP4)):
        rejects(lambda change=change:abi.validate(dict(md,**change),rs))
    mem=abi.Memory(rs);payload=bytes((i*7)&255 for i in range(1500));mem.write(d['src0'],payload)
    ctl=abi.ControlModel(mem,credits=3,latency=5);assert ctl.submit(raw)
    assert all((s is None or s%4096+n<=4096) and t%4096+n<=4096 and n<=256 for s,t,n in ctl.active['chunks']),'page splitting'
    assert not ctl.submit(raw),'active backpressure'
    rng=random.Random(46)
    for _ in range(2000):
        ctl.step(request_ready=rng.random()>.3,response_ready=rng.random()>.4)
        if ctl.cq:break
    else:raise AssertionError('DMA hang')
    assert mem.read(d['dst'],1500)==payload and ctl.max_outstanding<=3
    held=copy.deepcopy(ctl.cq)
    for _ in range(5):ctl.step()
    assert ctl.cq==held and not ctl.submit(raw),'CQ stable backpressure'
    cq=abi.decode_completion(abi.encode_completion(ctl.consume(1,1)));assert cq['status']=='OK' and cq['bytes_done']==1500
    badcq=bytearray(abi.encode_completion(cq));badcq[63]=1;rejects(lambda:abi.decode_completion(badcq))
    f=command(opcode=abi.FENCE,src0=0,dst=0,byte_length=0,tag=2,wait_tag=1)
    assert ctl.submit(abi.encode(f));ctl.step();assert ctl.consume(1,2)['status']=='OK'
    # Gather preserves duplicate positions, zero-fills -1 and validates all rows before writing.
    base=(1<<32)+0x50000;idx=0x10010000;dst=0x10011000
    for i in range(4):mem.write(base+i*288,bytes([i+1])*288)
    mem.write(idx,struct.pack('<iiii',2,-1,2,0))
    g=command(opcode=abi.GATHER,tag=3,src0=base,dst=dst,byte_length=0,index=idx,count=4,max_index=4,row_bytes=288,stride0=288,stride_dst=288,flags=abi.MASK_INVALID)
    assert ctl.submit(abi.encode(g))
    for _ in range(200):
        ctl.step()
        if ctl.cq:break
    assert ctl.consume(1,3)['status']=='OK'
    assert mem.read(dst,1152)==bytes([3])*288+bytes(288)+bytes([3])*288+bytes([1])*288
    mem.write(idx,struct.pack('<iiii',0,1,2,4));before=mem.read(dst,1152)
    assert ctl.submit(abi.encode(dict(g,tag=4)))
    assert ctl.cq is not None and ctl.cq['status']=='REJECTED' and ctl.cq['bytes_done']==0 and mem.read(dst,1152)==before,'all-index preflight before writes'
    assert not ctl.submit(raw),'fault must halt'
    ctl.reset();assert ctl.epoch==2
    assert ctl.submit(raw) and ctl.cq['status']=='REJECTED','stale command epoch'
    ctl.reset();old_epoch=ctl.epoch;ctl.submit(abi.encode(dict(d,epoch=old_epoch)))
    ctl.step();ctl.reset()
    for _ in range(20):ctl.step()
    assert ctl.cq is None,'reset ghost completion'
    fresh=command(epoch=ctl.epoch,dst=0x10014000);mem.write(fresh['dst'],bytes([0xa5])*1500)
    assert ctl.submit(abi.encode(fresh));first_bytes=ctl.active['chunks'][0][2]
    for _ in range(100):
        ctl.step(fault_response=1)
        if ctl.cq:break
    failure=ctl.cq;assert failure['status']=='BUS_ERROR' and not failure['dst_valid'] and failure['bytes_done']==first_bytes,'bus-error prefix'
    assert mem.read(fresh['dst']+first_bytes,1500-first_bytes)==bytes([0xa5])*(1500-first_bytes),'writes after bus error'
    rejects(lambda:ctl.consume(ctl.epoch-1,1))
    ctl.reset();job=matrix();job.update(epoch=ctl.epoch);assert ctl.submit(abi.encode(job))
    assert ctl.cq['status']=='REJECTED' and not ctl.cq['dst_valid'],'matrix must not fake numerical execution'
    class ReadTracker(abi.Memory):
        def __init__(self,rs):super().__init__(rs);self.read_count=0
        def read(self,p,n):self.read_count+=1;return super().read(p,n)
    checked_mem=ReadTracker(rs);checked=abi.ControlModel(checked_mem)
    bad_geometry=dict(g,tag=1,count=17)
    assert checked.submit(abi.encode(bad_geometry)) and checked.cq is not None
    assert checked.cq['status']=='REJECTED' and checked_mem.read_count==0,'geometry before index fetch'
    # Invalid waits and duplicate IDs cannot replay successful command effects.
    probe=abi.ControlModel(abi.Memory(rs));assert probe.submit(abi.encode(command(wait_tag=99)))
    assert probe.cq is not None and probe.cq['status']=='REJECTED' and probe.cq['bytes_done']==0,'unsatisfied wait'
    dup=abi.ControlModel(abi.Memory(rs));assert dup.submit(abi.encode(command()))
    for _ in range(100):
        dup.step()
        if dup.cq:break
    dup.consume(1,1);assert dup.submit(abi.encode(command()))
    assert dup.cq is not None and dup.cq['status']=='REJECTED','duplicate tag replay'
    # Engram-sized table: signed int32 row ID with a >4GiB 64-bit byte address.
    table_rows=384006168;large_base=1<<36
    big_mem=abi.Memory([abi.Region('table',large_base,table_rows*256),abi.Region('shared',0x10000000,480*1024,kind='shared')])
    big_mem.write(large_base+(table_rows-1)*256,bytes([0x6d])*256)
    big_mem.write(0x10000000,struct.pack('<i',table_rows-1))
    gather=command(opcode=abi.GATHER,src0=large_base,dst=0x10001000,byte_length=0,index=0x10000000,count=1,max_index=table_rows,row_bytes=256,stride0=256,stride_dst=256)
    big_ctl=abi.ControlModel(big_mem);assert big_ctl.submit(abi.encode(gather))
    for _ in range(20):big_ctl.step()
    assert big_ctl.cq is not None and big_ctl.cq['status']=='OK'
    assert big_mem.read(0x10001000,256)==bytes([0x6d])*256,'large lookup row/address'
    # Force all 128 proposed burst credits occupied, beyond the short-copy example.
    stress_mem=abi.Memory(rs);big=command(src0=(1<<32)+0x80000,dst=0x10020000,byte_length=40000)
    stress_mem.write(big['src0'],bytes([0x5a])*40000)
    stress=abi.ControlModel(stress_mem,credits=128,latency=400);assert stress.submit(abi.encode(big))
    for _ in range(2000):
        stress.step()
        if stress.cq:break
    assert stress.cq is not None and stress.cq['status']=='OK'
    assert stress.max_outstanding==128,'outstanding cap'
    assert stress_mem.read(big['dst'],40000)==bytes([0x5a])*40000
    return dict(codec_and_address=True,dma_backpressure=True,cq_stable=True,gather_masks=True,preflight_atomic_reject=True,
                bus_error_poison=True,reset_epoch=True,arithmetic_model_executed=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);a=p.parse_args()
    metadata=dag.ROOT/'prof/deepseek_execution_run.json';metadata.unlink(missing_ok=True)
    graph_check(dag);print('E46 DAG/TILES PASS matrix/index/attention/cadence/HC/cache edges/tails/routes',flush=True)
    controls=protocol_check();print('E46 ABI/CONTROL PASS',controls,flush=True)
    src=Path(dag.__file__).read_text()
    faults=[('matrix calls','for expert in range(K+1):','for expert in range(K):'),
        ('candidate edge',"+([candidate] if layer>20 else [])","+([] if layer>20 else [])"),
        ('append parity','if context%2==0:latent','if context%2!=0:latent'),
        ('HC pre handoff',"[residual,p+'attn_pre']","[residual,pre]"),
        ('cache visibility',"a_inputs=[q,w]","a_inputs=[q,kv]"),
        ('tile first','first=(k0==0)','first=True'),('tile last','last=(k0+512>=inner)','last=True'),
        ('partial cast','cast_output_only_when_last=True','cast_output_only_when_last=False'),
        ('route bounds','not 0<=v<384','not 0<=v<=384')]
    detected=[]
    with tempfile.TemporaryDirectory(dir=dag.ROOT/'.scratch',prefix='execution_fault_') as temp:
        for i,(name,old,new) in enumerate(faults):
            assert old in src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'execution_mutant_{i}',path);module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
            try:graph_check(module)
            except (AssertionError,ValueError) as e:detected.append(name);print(('MUTATION DETECTED '+name+' '+str(e)).rstrip(),flush=True)
            else:raise AssertionError('mutation escaped '+name)
    abi_src=Path(abi.__file__).read_text();original_abi=abi
    abi_faults=[('gather bound',"v>=d['max_index']","v>d['max_index']"),
        ('CQ backpressure','if self.active or self.cq or self.faulted','if self.active or self.faulted'),
        ('reset pending','self.epoch+=1;self.active=None;self.cq=None','self.epoch+=1;self.cq=None'),
        ('DMA bytes',"a['bytes_done']+=n","a['bytes_done']+=1"),
        ('page boundary','4096-src%4096 if src is not None else 256','4096 if src is not None else 256'),
        ('credit cap',"len(a['pending'])<self.credits","len(a['pending'])<=self.credits"),
        ('bus fault writes',"if not a['error']:\n                self.memory.write","if True:\n                self.memory.write"),
        ('dependency wait',"if d['wait_tag'] and d['wait_tag'] not in self.completed:","if False:"),
        ('duplicate tag',"d['tag']!=self.last_tag+1","d['tag']<self.last_tag")]
    with tempfile.TemporaryDirectory(dir=dag.ROOT/'.scratch',prefix='abi_fault_') as temp:
        for i,(name,old,new) in enumerate(abi_faults):
            assert old in abi_src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(abi_src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'abi_mutant_{i}',path);module=importlib.util.module_from_spec(spec);sys.modules[spec.name]=module;spec.loader.exec_module(module)
            globals()['abi']=module
            try:
                try:protocol_check()
                except (AssertionError,ValueError) as e:detected.append(name);print(('MUTATION DETECTED '+name+' '+str(e)).rstrip(),flush=True)
                else:raise AssertionError('ABI mutation escaped '+name)
            finally:globals()['abi']=original_abi
    out=dag.ROOT/'.scratch/deepseek_execution_e46';out.mkdir(parents=True,exist_ok=True);(out/'summary.json').write_text('stale')
    try:dag.generate(Path('/tmp/nonexistent-source-execution-e46'),out)
    except (ValueError,FileNotFoundError):pass
    else:raise AssertionError('invalid source accepted')
    assert not (out/'summary.json').exists()
    report=dag.generate(a.source_dir,out);report.update(controls=controls,mutations_detected=detected,stale_output_removed=True,
        checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),abi_source_sha256=hashlib.sha256(Path(abi.__file__).read_bytes()).hexdigest(),artifact_sha256={})
    for source,name in [('example_nodes.csv','example_nodes'),('resources.csv','resources'),('matrices.csv','matrices'),('contexts.csv','contexts')]:
        dst=dag.ROOT/'prof'/('deepseek_execution_'+name+'.csv');shutil.copyfile(out/source,dst);report['artifact_sha256'][dst.name]=hashlib.sha256(dst.read_bytes()).hexdigest()
    schema=dag.ROOT/'prof/deepseek_command_abi.json';schema.write_text(json.dumps(abi.schema(),indent=2)+'\n');report['artifact_sha256'][schema.name]=hashlib.sha256(schema.read_bytes()).hexdigest()
    metadata.write_text(json.dumps(report,indent=2)+'\n')
    print('COUNTS',report['counts'],flush=True)
    print((out/'contexts.csv').read_text().strip(),flush=True)
    print('E46 PASS logical/control contract; full tensor/numeric/RTL/performance unverified',len(detected),flush=True)

if __name__=='__main__':main()
