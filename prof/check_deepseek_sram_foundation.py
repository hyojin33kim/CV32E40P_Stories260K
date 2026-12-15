#!/usr/bin/env python3
"""Offline role-accounting fault tests; not SRAM hardware/capacity signoff."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import tempfile
import deepseek_sram_foundation as sram

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.scratch/sram_role_review_e81'

def check(mod):
    summary,slots,options=mod.build();mod.validate(summary,slots,options)
    # Independent live-pair overlap and pool span calculation.
    pools={}
    for i,a in enumerate(slots):
        pools[a['pool']]=max(pools.get(a['pool'],0),a['offset']+a['bytes'])
        for b in slots[:i]:
            if a['pool']==b['pool'] and a['mask']&b['mask']:
                assert a['offset']+a['bytes']<=b['offset'] or b['offset']+b['bytes']<=a['offset'],'lifetime overlap'
    assert summary['selected_bytes']==sum(pools.values())
    assert next(r for r in options if r['capacity']==16 and r['unit']=='MiB')['capacity_bytes']==16777216
    assert next(r for r in options if r['capacity']==16 and r['unit']=='MB')['capacity_bytes']==16000000
    sensitivity=mod.handoff_sensitivity(summary,options)
    assert len(sensitivity)==40
    for r in sensitivity:
        # Independent integer-byte equation for the selected h values.
        assert r['required_named_bytes']==summary['selected_bytes']-40960+143360+179200*r['assumed_h_us'],'blackout/double-count accounting'
        assert r['actual_h_min_us'] is None and r['actual_h_max_us'] is None,'invented measured h'
        assert not r['PHY_verified'] and not r['whole_chip_fit_verified'],'unjustified PHY qualification'
        if r['assumed_h_us']==100:
            assert r['required_named_bytes']==18469360
            assert r['fits_named_only']==(r['capacity']>=32)
    return summary,slots,options

def main():
    WORK.mkdir(parents=True,exist_ok=True);result=WORK/'review.json';result.unlink(missing_ok=True)
    for name in ('deepseek_sram_summary.json','deepseek_sram_roles.csv','deepseek_sram_options.csv','deepseek_sram_review_run.json','deepseek_sram_handoff_sensitivity.csv'):
        (ROOT/'prof'/name).unlink(missing_ok=True)
    summary,slots,options=check(sram)
    source=Path(sram.__file__).read_text()
    edits=[('KV_ARRAY','64*512*2','32*512*2'),
           ('SCALE_BANK',"add('native_scale_bank',256", "add('native_scale_bank',128"),
           ('UNITS',"('MB',1000000)","('MB',1048576)"),
           ('FIT_CLAIM','fits_selected_only=selected<=raw,full_chip_verified=False','fits_selected_only=selected<=raw,full_chip_verified=True'),
           ('POOL_SUM','selected=sum(pools.values())',"selected=pools['shared']"),
           ('LEGACY_ALIAS',"s['name'] not in OLD_ATTENTION and",'True and'),
           ('BLACKOUT','2*Decimal(h_us)','Decimal(h_us)'),
           ('TP_DOUBLECOUNT',"fixed=summary['selected_bytes']-2*payload","fixed=summary['selected_bytes']"),
           ('ACTUAL_H','actual_h_min_us=None','actual_h_min_us=0'),
           ('PHY_CLAIM','PHY_verified=False','PHY_verified=True')]
    detected=[]
    with tempfile.TemporaryDirectory(dir=WORK) as td:
        for name,old,new in edits:
            assert old in source;path=Path(td)/(name+'.py');path.write_text(source.replace(old,new,1))
            spec=importlib.util.spec_from_file_location('sram_mut_'+name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
            try:check(m)
            except (ValueError,AssertionError):detected.append(name)
            else:raise AssertionError('undetected semantic mutation '+name)
            print('PASS SRAM role semantic mutation',name)
    a,b,c=copy.deepcopy((summary,slots,options));b[1].update(pool=b[0]['pool'],offset=b[0]['offset'],mask=b[0]['mask'])
    try:sram.validate(a,b,c)
    except ValueError:pass
    else:raise AssertionError('overlap guard missed')
    print('PASS SRAM role invalid live overlap')
    summary=sram.generate(ROOT/'prof')
    # Rename to explicit project outputs after successful validation.
    for a,b in [('sram_summary.json','deepseek_sram_summary.json'),('sram_roles.csv','deepseek_sram_roles.csv'),('sram_options.csv','deepseek_sram_options.csv'),('sram_handoff_sensitivity.csv','deepseek_sram_handoff_sensitivity.csv')]:
        (ROOT/'prof'/a).replace(ROOT/'prof'/b)
    sources=['prof/deepseek_sram_foundation.py','prof/check_deepseek_sram_foundation.py','prof/deepseek_buffer_map.py',
             'prof/deepseek_budget.py','prof/deepseek_attention_sizing.py','prof/deepseek_source_audit.py']
    result.write_text(json.dumps(dict(summary=summary,role_count=len(slots),capacity_options=len(options),handoff_sensitivity_rows=40,mutations=detected,
        source_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in sources},
        actual_sram_or_model_verified=False),indent=2)+'\n')
    (ROOT/'prof/deepseek_sram_review_run.json').write_text(result.read_text())
    print('PASS SRAM role review',json.dumps(summary,sort_keys=True),'roles=',len(slots),'options=',len(options),'mutations=',len(detected))

if __name__=='__main__':main()
