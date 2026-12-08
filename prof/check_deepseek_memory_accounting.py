#!/usr/bin/env python3
"""Independent ledger anchors and deliberate source faults; no model execution."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile

import deepseek_memory_accounting as m


def check(module):
    matrices={r['operator']:r for r in module.matrix_boundaries()}
    assert len(matrices)==18
    assert sum(r['boundary_bytes'] for r in matrices.values())==37403520,'matrix boundary/scale'
    assert matrices['routed.w1+w3']['calls']==480
    assert matrices['routed.w1+w3']['quant_payload_per_call']==5280
    assert matrices['attention.q_b']['per_call_live_bytes']==69416
    assert matrices['lm_head']['boundary_bytes']==537600
    assert sum(r['read_bytes']+r['write_bytes'] for r in module.vector_boundaries())==26542080,'vector boundaries'
    assert sum(module.fake_quant_boundaries().values())==10974992,'fake quant copy/scale'
    # Derive cache rows by walking the actual source configuration, rather than formula ownership count.
    source_config=json.loads((SOURCE/'inference/config.json').read_text())
    for parity,emits in [('even',4),('odd',1)]:
        end=4096 if parity=='even' else 4097
        events=[i for i in source_config['kv_source_layers'] if end%source_config['compress_ratios'][i]==0]
        assert len(events)==emits
        for packed,window,main,key,expected in [
            (False,1024,1024,256,46080 if parity=='even' else 42240),
            (True,528,288,68,22544 if parity=='even' else 21476)]:
            row=module.cache_writes(parity,packed)
            independent=sum(window for _ in range(source_config['n_layers']))+sum(main+key for _ in events)
            assert row['cache_write_bytes']==expected==independent,'cache ownership/scale'
            assert row['window_write_bytes']==40*window,'window write ownership'
            assert row['cache_write_bytes']==sum(row[k] for k in ('window_write_bytes','main_write_bytes','index_write_bytes')),'cache components'
            assert row['index_rows']==len(events) and row['window_rows']==40
            assert row['compressor_persistent_bytes']==24576,'compressor state'
            assert row['compressor_slot_write_bytes']==12288
            assert row['compressor_pool_read_bytes']==(24576 if parity=='even' else 0)
    # Materialized operator IO table, counting reads/writes independently per position.
    operations=[(0,32),(32,32),(32,32),(32,1)]
    for t in module.CONTEXTS:
        for width in (2,4):
            positions=sum(t//source_config['compress_ratios'][i] for i in source_config['index_source_layers'])
            score=module.score_materialization(t,width)
            assert score['positions']==positions
            assert score['named_score_read_write_bytes']==sum(a+b for a,b in operations)*positions*width,'score operator IO'
            assert score['eager_expression_coexist_bytes']==65*t*width,'expression coexistence'
            live=module.liveness(t,width)
            assert live['reference_concat_output_bytes']==(t+128)*1024
            assert live['full_query_output_residual_bytes']==172032
            assert live['lm_input_fp32_and_logits_bytes']==537600
            assert live['serial_expert_gate_up_accum_residual_bytes']==90112
            assert not live['whole_model_peak_verified']
        for mode in module.MODES:
            old=module.envelope(t,mode);internal=module.combined(t,mode,'internal_or_streamed');external=module.combined(t,mode,'named_boundaries_external')
            for row in (internal,external):
                terms=('new_cache_write_bytes','concat_window_read_write_bytes','matrix_activation_boundary_bytes','vector_boundary_bytes','index_named_score_read_write_bytes','source_fake_quant_read_write_bytes')
                assert row['added_named_bytes']==sum(row[k] for k in terms)
                assert row['conditional_link_bytes_per_token']==old['accounted_useful_bytes']+row['added_named_bytes'],'double-counted baseline'
                assert row['example_10tps_80pct_peak_bytes_per_s']==(row['conditional_link_bytes_per_token']*25+1)//2,'efficiency'
                assert row['compressor_state_external_bytes']==0
            assert internal['index_named_score_read_write_bytes']==internal['source_fake_quant_read_write_bytes']==0
            if mode.startswith('packed'):
                assert internal['concat_window_read_write_bytes']==0
                assert external['conditional_link_bytes_per_token']-internal['conditional_link_bytes_per_token']==63945600
                assert external['index_named_score_read_write_bytes']==0
            else:
                assert internal['concat_window_read_write_bytes']==9961472,'window concat R/W'
    # Fixed 1M anchors independent from generated CSV.
    assert module.combined(1048576,'packed_candidate_g8','internal_or_streamed')['conditional_link_bytes_per_token']==16045609360
    assert module.combined(1048576,'packed_candidate_g8','named_boundaries_external')['conditional_link_bytes_per_token']==16109554960
    assert module.combined(1048576,'bf16_full_index_g8_concat','named_boundaries_external')['conditional_link_bytes_per_token']==85501157392
    assert module.score_materialization(1048576)['eager_expression_coexist_bytes']==272629760
    for fn,args in [(module.cache_writes,('bad',False)),(module.score_materialization,(1,4)),(module.score_materialization,(4096,1)),(module.combined,(4096,'packed_candidate_g8','bad'))]:
        try:fn(*args)
        except ValueError:pass
        else:raise AssertionError('invalid scenario accepted')


def main():
    global SOURCE
    p=argparse.ArgumentParser();p.add_argument('--source-dir',type=Path,required=True);a=p.parse_args();SOURCE=a.source_dir
    (m.ROOT/'prof/deepseek_memory_run.json').unlink(missing_ok=True)
    for name in ('matrix','cache','vector','score','liveness','envelopes'):
        (m.ROOT/'prof'/('deepseek_memory_'+name+'.csv')).unlink(missing_ok=True)
    report=m.generate(SOURCE,m.ROOT/'.scratch/deepseek_memory_e42')
    check(m);print('E42 ACCOUNTING PASS',report['counts'],flush=True)
    src=Path(m.__file__).read_text()
    faults=[
        ('window ownership','window_write_bytes=L*window','window_write_bytes=4*window'),
        ('source cadence',"emits=4 if parity=='even' else 1","emits=8 if parity=='even' else 1"),
        ('packed index scale','key=68 if packed else 256','key=64 if packed else 256'),
        ('activation scale','payload=n+(n+31)//32 if quant else 0','payload=n if quant else 0'),
        ('window concat direction','2*38*128*HD*2','38*128*HD*2'),
        ('score materialization','193*positions*scalar_bytes','161*positions*scalar_bytes'),
        ('expression coexistence','(2*32+1)*context*scalar_bytes','(32+1)*context*scalar_bytes'),
        ('baseline duplicate',"total=old['accounted_useful_bytes']+extra","total=2*old['accounted_useful_bytes']+extra"),
        ('efficiency','(total*100+7)//8','total*100*8'),
        ('compressor carry','compressor_persistent_bytes=3*2*2*HD*4','compressor_persistent_bytes=3*2*HD*4'),
        ('fake quant copy','attention_output=4*L*H*HD*2','attention_output=2*L*H*HD*2')]
    detected=[]
    with tempfile.TemporaryDirectory(dir=m.ROOT/'.scratch',prefix='memory_fault_') as temp:
        for i,(name,old,new) in enumerate(faults):
            assert old in src,name
            path=Path(temp)/f'mutant_{i}.py';path.write_text(src.replace(old,new,1))
            spec=importlib.util.spec_from_file_location(f'memory_mutant_{i}',path);mutant=importlib.util.module_from_spec(spec);spec.loader.exec_module(mutant)
            try:check(mutant)
            except AssertionError as e:print('MUTATION DETECTED',name,str(e),flush=True);detected.append(name)
            else:raise AssertionError('mutation escaped '+name)
    # Generated outputs exist only after successful source audit, not a stale result.
    summary=m.ROOT/'.scratch/deepseek_memory_e42/summary.json';summary.write_text('stale')
    try:m.generate(Path('/tmp/nonexistent-deepseek-source-e42'),summary.parent)
    except (ValueError,FileNotFoundError):pass
    else:raise AssertionError('invalid source accepted')
    assert not summary.exists(),'stale generation survived'
    report=m.generate(SOURCE,summary.parent)
    report.update(mutations_detected=detected,stale_output_removed=True,checker_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    import shutil
    report['artifact_sha256']={}
    for name in ('matrix','cache','vector','score','liveness','envelopes'):
        dst=m.ROOT/'prof'/('deepseek_memory_'+name+'.csv')
        shutil.copyfile(summary.parent/(name+'.csv'),dst)
        report['artifact_sha256'][dst.name]=hashlib.sha256(dst.read_bytes()).hexdigest()
    (m.ROOT/'prof/deepseek_memory_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('E42 PASS analytical only; runtime/physical traffic/whole-chip peak unverified',len(detected),flush=True)

if __name__=='__main__':main()
