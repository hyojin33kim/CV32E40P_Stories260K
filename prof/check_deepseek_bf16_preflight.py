#!/usr/bin/env python3
"""Offline resource-accounting tests and semantic/source mutations; no GPU execution."""
import copy
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import deepseek_bf16_preflight as pf


def checks(module,spec,device):
    rows=module.budgets(spec,device)
    assert [r['declared_bytes']//1024 for r in rows]==[98,162,200,264]
    assert [r['optimistic_output_reuse_bytes']//1024 for r in rows]==[82,146,136,200]
    assert [r['declared_fits'] for r in rows]==[True,False,False,False]
    assert [r['optimistic_reuse_fits'] for r in rows]==[True,False,False,False]
    assert all(r['limit_bytes']==101376 and r['threads_fit'] for r in rows)
    for limit,expected in ((98304,False),(100352,True),(100351,False)):
        altered=dict(device,shared_optin_bytes=limit)
        assert module.budgets(spec,altered)[0]['declared_fits']==expected
    too_few_threads=dict(device,max_threads_per_block=128)
    assert not any(r['threads_fit'] for r in module.budgets(spec,too_few_threads))


def main():
    root=pf.ROOT;work=root/'.scratch/deepseek_bf16_preflight_e53';device_path=work/'device.json'
    report_path=root/'prof/deepseek_bf16_feasibility.json';report_path.unlink(missing_ok=True)
    device=json.loads(device_path.read_text());assert [device['compute_major'],device['compute_minor']]==[8,6]
    assert device['shared_default_bytes']==49152 and device['shared_optin_bytes']==101376
    source=Path((root/'.scratch/deepseek_source_audit/source_directory.txt').read_text().strip());kernel=(source/'inference/kernel.py').read_text()
    spec=pf.extract(kernel);checks(pf,spec,device)
    original=(root/'prof/deepseek_bf16_preflight.py').read_text();defects=[]
    mutations={
       'BF16_as_one_byte':('bytes_per_element=2','bytes_per_element=1'),
       'omit_KV_buffer':('declared=q+kv*copies+q+p','declared=q+q+p'),
       'omit_pipeline_replication':('declared=q+kv*copies+q+p','declared=q+kv+q+p'),
       'use_per_SM_limit':("device['shared_optin_bytes']","device['shared_per_sm_bytes']"),
       'strict_boundary_rejection':("declared<=device['shared_optin_bytes']","declared<device['shared_optin_bytes']"),
    }
    for name,(before,after) in mutations.items():
        assert before in original
        p=work/(name+'.py');p.write_text(original.replace(before,after))
        specmod=importlib.util.spec_from_file_location(name,p);module=importlib.util.module_from_spec(specmod);specmod.loader.exec_module(module)
        try:checks(module,module.extract(kernel),device)
        except AssertionError:pass
        else:raise AssertionError('escaped '+name)
        defects.append(name);print('DETECTED accounting',name)
    for before,after in [('num_stages = 2','num_stages = 1'),('block = 64','block = 32'),('q_shared = T.alloc_shared((h, d), BF16)','q_shared = T.alloc_shared((h, d), FP32)')]:
        assert before in kernel
        try:pf.extract(kernel.replace(before,after,1))
        except (ValueError,AssertionError):pass
        else:raise AssertionError('escaped source '+before)
        defects.append(before);print('DETECTED source',before)
    report_path=root/'prof/deepseek_bf16_feasibility.json'
    subprocess.run([sys.executable,str(root/'prof/deepseek_bf16_preflight.py'),'--device-json',str(device_path),'--out',str(report_path)],check=True)
    report=json.loads(report_path.read_text());assert report['bf16_mma_hardware_supported'] and not report['fp8_mma_sm89_necessary_condition']
    assert not any(report[x] for x in ('upstream_imported','kernel_compiled','kernel_executed','installation_performed'))
    report['accounting_and_source_faults_detected']=defects
    report['checker_sha256']=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    report_path.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS E53 measured attributes + conditional budgets/boundaries, mutations',len(defects),'NO compile/kernel/install')

if __name__=='__main__':main()
