#!/usr/bin/env python3
"""No-install CUDA attribute probe and conditional source shared-memory accounting.
No CUDA context/allocation/kernel launch; no torch/TileLang/upstream import.
"""
import argparse
import ast
import ctypes as ct
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
from deepseek_source_audit import ROOT,audit,load_manifest


def probe_driver():
    cuda=ct.CDLL('libcuda.so.1')
    def call(name,*args):
        rc=getattr(cuda,name)(*args)
        if rc:raise RuntimeError(name+' returned '+str(rc))
    call('cuInit',0);dev=ct.c_int();call('cuDeviceGet',ct.byref(dev),0)
    name=ct.create_string_buffer(256);call('cuDeviceGetName',name,256,dev)
    result={'gpu':name.value.decode()}
    attributes={'compute_major':75,'compute_minor':76,'shared_default_bytes':8,'shared_optin_bytes':97,'shared_per_sm_bytes':81,'registers_per_block':12,'max_threads_per_block':1}
    for label,attr in attributes.items():
        value=ct.c_int();call('cuDeviceGetAttribute',ct.byref(value),attr,dev);result[label]=value.value
    return result


def extract(kernel):
    tree=ast.parse(kernel)
    fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='sparse_attn_kernel')
    constants={n.targets[0].id:ast.literal_eval(n.value) for n in fn.body if isinstance(n,ast.Assign) and isinstance(n.targets[0],ast.Name) and n.targets[0].id in ('num_stages','threads','block')}
    buffers={}
    for n in ast.walk(fn):
        if isinstance(n,ast.Assign) and isinstance(n.value,ast.Call) and ast.unparse(n.value.func)=='T.alloc_shared':
            assert len(n.targets)==1 and isinstance(n.targets[0],ast.Name)
            shape,dtype=n.value.args;assert ast.unparse(dtype)=='BF16'
            dims=[x.id if isinstance(x,ast.Name) else ast.literal_eval(x) for x in shape.elts]
            buffers[n.targets[0].id]=dims
    expected={'q_shared':['h','d'],'kv_shared':['block','d'],'o_shared':['h','d'],'acc_s_cast':['h','block']}
    if constants!={'num_stages':2,'threads':256,'block':64} or buffers!=expected:
        raise ValueError('source allocation contract changed')
    return dict(constants=constants,buffers=buffers,source_line=fn.lineno,bytes_per_element=2)


def budgets(spec,device):
    if type(device.get('shared_optin_bytes')) is not int or device['shared_optin_bytes']<=0:raise ValueError('missing GPU shared-memory limit')
    rows=[]
    for h in (16,64):
        d=512;b=spec['constants']['block'];q=h*d*spec['bytes_per_element'];kv=b*d*spec['bytes_per_element'];p=h*b*spec['bytes_per_element']
        for copies in (1,2):
            declared=q+kv*copies+q+p
            # Assumes the output buffer can fully overlap q after the loop; NOT compiler evidence.
            reuse=max(q+kv*copies+p,q)
            rows.append(dict(heads=h,dim=d,kv_copies=copies,q_bytes=q,kv_bytes=kv*copies,probability_bytes=p,output_bytes=q,
              declared_bytes=declared,optimistic_output_reuse_bytes=reuse,limit_bytes=device['shared_optin_bytes'],
              declared_fits=declared<=device['shared_optin_bytes'],optimistic_reuse_fits=reuse<=device['shared_optin_bytes'],
              threads_fit=spec['constants']['threads']<=device['max_threads_per_block'],
              conclusion='conditional arithmetic budget only; compiler padding/buffering/liveness/registers not verified'))
    return rows


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--probe-driver',action='store_true');parser.add_argument('--device-json',type=Path);parser.add_argument('--source-dir',type=Path);parser.add_argument('--out',type=Path);a=parser.parse_args()
    if a.probe_driver:
        print(json.dumps(probe_driver(),sort_keys=True));return
    if a.device_json is None or a.out is None:parser.error('--device-json and --out required for static assessment')
    if a.out.resolve()==a.device_json.resolve():parser.error('output must not overwrite device evidence')
    a.out.unlink(missing_ok=True)
    source=a.source_dir or Path((ROOT/'.scratch/deepseek_source_audit/source_directory.txt').read_text().strip())
    audit_result=audit(source,load_manifest());spec=extract((source/'inference/kernel.py').read_text());device=json.loads(a.device_json.read_text())
    report=dict(experiment='E53',device=device,device_evidence_sha256=hashlib.sha256(a.device_json.read_bytes()).hexdigest(),
       source_revision=audit_result['revision'],source_hashes={f['path']:f['sha256'] for f in audit_result['files']},source_allocations=spec,
       budgets=budgets(spec,device),packages={name:importlib.util.find_spec(name) is not None for name in ('torch','tilelang')},nvcc_on_path=bool(shutil.which('nvcc')),
       bf16_mma_hardware_supported=(device['compute_major'],device['compute_minor'])>=(8,0),
       fp8_mma_sm89_necessary_condition=(device['compute_major'],device['compute_minor'])>=(8,9),
       upstream_imported=False,kernel_compiled=False,kernel_executed=False,installation_performed=False,
       source_num_stages_is_not_proof_of_two_kv_buffers=True,register_requirement_not_estimated=True,
       script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    a.out.write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('DEVICE_MEASURED',json.dumps(device,sort_keys=True))
    print('GPU',device['gpu'],'SM',str(device['compute_major'])+str(device['compute_minor']),'optin_shared_bytes',device['shared_optin_bytes'])
    for row in report['budgets']:print('BUDGET',json.dumps(row,sort_keys=True))
    print('PACKAGES',report['packages'],'NVCC_ON_PATH',report['nvcc_on_path'])
    print('STATIC ASSESSMENT ONLY; BF16 hardware support does not prove unchanged source kernel compile/run')

if __name__=='__main__':main()
