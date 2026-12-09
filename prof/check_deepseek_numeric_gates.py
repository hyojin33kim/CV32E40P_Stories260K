#!/usr/bin/env python3
"""E52: CPU-only source contracts, exact bounds, frozen adversarial cases, mutations."""
import argparse
import csv
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

import check_deepseek_numeric_ref as nr
import deepseek_numeric_gates as gate
from deepseek_source_audit import ROOT,audit,load_manifest


def validate(module,lib,cases):
    pair_count=0
    for fmt in (4,8):
        quantum=Fraction(1,1024 if fmt==4 else 262144)
        for a in range(256):
            if a&127==127:continue
            for w in range(16 if fmt==4 else 256):
                if fmt==8 and w&127==127:continue
                p=module.dyadic(8,a)*module.dyadic(fmt,w)
                # Independent C decoder values must yield the same exact dyadic product.
                ca=nr.val(lib.nr_decode(8,a));cw=nr.val(lib.nr_decode(fmt,w))
                assert Fraction.from_float(ca)*Fraction.from_float(cw)==p
                assert (p/quantum).denominator==1
                assert Fraction.from_float(nr.f32(float(p)))==p,'unscaled product not FP32 exact'
                pair_count+=1
        for k in (32,128):
            b=module.dot_bound(fmt,k);maximum=(448*(6 if fmt==4 else 448)*k)/quantum
            assert Fraction(b['quantum'])==quantum and b['max_abs_units']==maximum
            assert b['signed_bits']==(28 if fmt==4 and k==32 else 30 if fmt==4 else 42 if k==32 else 44)
            assert b['max_abs_units']<=2**(b['signed_bits']-1)-1
            assert b['max_abs_units']>2**(b['signed_bits']-2)-1,'bound is not minimal for exact sum'
    # Finite FP4 -> FP32 -> FP8 is numerically lossless, including signed zero in C policy.
    for c in range(16):
        u=lib.nr_decode(4,c);rc,fp8=nr.enc(lib,8,u)
        assert rc==0 and lib.nr_decode(8,fp8)==u
    for c in cases['dot']:
        terms=[float(module.dyadic(8,a)*module.dyadic(4,w)) for a,w in zip(c['a'],c['w'])]
        actual=nr.bf(module.scaled(module.reduce_terms(terms),c['sa'][0],c['sw'][0]))
        assert actual==c['candidate_bf16']==module.c_dot(lib,c['a'],c['w'],c['sa'],c['sw']),c['id']
        assert c['candidate_bf16']!=c['alternative_bf16']
    for c in cases['attention']:
        result=module.online(c['kv_bf16']);observed=module.c_attention(lib,c['kv_bf16'])
        assert result['output_bf16']==c['candidate']['output_bf16']==observed['output_bf16'],c['id']
        assert observed==c['candidate'] and result==c['python64']
        assert result['output_bf16']!=c['alternative']['output_bf16']
    return pair_count


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--source-dir',type=Path);args=parser.parse_args()
    source=args.source_dir or Path((ROOT/'.scratch/deepseek_source_audit/source_directory.txt').read_text().strip())
    output=ROOT/'prof';work=ROOT/'.scratch/deepseek_numeric_contract_e52';work.mkdir(parents=True,exist_ok=True)
    names=['deepseek_numeric_gate_contracts.csv','deepseek_numeric_gate_bounds.csv','deepseek_numeric_gate_cases.json','deepseek_numeric_gate_run.json']
    for name in names:(output/name).unlink(missing_ok=True)
    audit_result=audit(source,load_manifest());hashes={f['path']:f['sha256'] for f in audit_result['files']}
    kernel=(source/'inference/kernel.py').read_text();model=(source/'inference/model.py').read_text()
    facts=gate.source_contracts(kernel,model)
    lib=nr.load(nr.build(work,'O2'));cases=gate.fixtures(lib);pairs=validate(gate,lib,cases)
    print('PASS pinned source7 hashes, AST contracts',len(facts),'finite product pairs',pairs,flush=True)
    # Repeat the frozen inputs against a separately compiled O0 candidate; no GPU inference.
    lib0=nr.load(nr.build(work,'O0'));assert validate(gate,lib0,cases)==pairs
    print('PASS C O0/O2 frozen cases and exact bounds',flush=True)
    for c in cases['dot']:print('WITNESS',c['id'],hex(c['candidate_bf16']),'versus',hex(c['alternative_bf16']),flush=True)
    for c in cases['attention']:print('WITNESS',c['id'],hex(c['candidate']['output_bf16']),'versus',hex(c['alternative']['output_bf16']),'search_attempt',c['search_attempt'],flush=True)
    for fmt in (4,8):
        for k in (32,128):print('BOUND',gate.dot_bound(fmt,k),flush=True)
    defects=[]
    original=(ROOT/'prof/deepseek_numeric_gates.py').read_text()
    mutations={
      'insufficient_exact_width':('signed_bits=units.bit_length()+1','signed_bits=units.bit_length()'),
      'wrong_product_quantum':('quantum=Fraction(1,512)','quantum=Fraction(1,256)'),
      'replace_serial_by_tree':('        return total\n',"        return reduce_terms(values,'tree')\n"),
      'combine_scales_before_multiply':("if policy=='combined':","if policy in ('combined','sequential'):"),
      'flush_scaled_contribution':("if policy=='ftz' and 0<abs(result)", "if policy in ('ftz','sequential') and 0<abs(result)"),
      'attention_default32':('block=64,rounded_den=False','block=32,rounded_den=False'),
      'rounded_denominator':('block=64,rounded_den=False','block=64,rounded_den=True'),
    }
    for name,(before,after) in mutations.items():
        assert original.count(before)==1,(name,original.count(before))
        path=work/(name+'.py');path.write_text(original.replace(before,after))
        spec=importlib.util.spec_from_file_location('numeric_fault_'+name,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        try:validate(mod,lib,cases)
        except AssertionError:pass
        else:raise AssertionError('escaped semantic mutation '+name)
        defects.append(name);print('DETECTED semantic',name,flush=True)
    source_mutations={
      'model_group64':(kernel,model.replace('fp8_block_size = 32','fp8_block_size = 64',1)),
      'source_K64':(kernel.replace('block_K = 32  # matches','block_K = 64  # matches',1),model),
      'source_probability_fp32':(kernel.replace('acc_s_cast = T.alloc_shared((h, block), BF16)','acc_s_cast = T.alloc_shared((h, block), FP32)',1),model),
      'source_accumulator_fp16':(kernel.replace('acc_o = T.alloc_fragment((h, d), FP32)','acc_o = T.alloc_fragment((h, d), BF16)',1),model),
      'source_activation_floor':(kernel.replace('T.max(amax_local[i], 1e-4)','T.max(amax_local[i], 0.0)',1),model),
      'source_sink_omitted':(kernel.replace('sum_exp[i] += T.exp(attn_sink[i] - scores_max[i])','sum_exp[i] += 0',1),model),
    }
    for name,(k,m) in source_mutations.items():
        assert (k,m)!=(kernel,model),name
        try:gate.source_contracts(k,m)
        except ValueError:pass
        else:raise AssertionError('escaped source contract mutation '+name)
        defects.append(name);print('DETECTED source contract',name,flush=True)
    limits=[]
    for value,code in ((0.,105),(nr.bval(0x7f7f),247)):
        rc,(_,scales,_)=nr.quant_call(lib,[nr.bf(value)]+[0]*31,0)
        assert rc==0 and scales==[code]
        limits.append(code)
    print('PASS finite BF16 activation scale bounds E8M0 codes105..247 / exponents -22..120; first raw K32 scale multiply cannot underflow',flush=True)
    # Failure must not preserve a stale result generated by this checker.
    assert all(not (output/name).exists() for name in names)
    def csv_write(name,rows):
        with (output/name).open('w',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n");writer.writeheader();writer.writerows(rows)
    csv_write(names[0],facts)
    csv_write(names[1],[gate.dot_bound(fmt,k) for fmt in (4,8) for k in (32,128)])
    (output/names[2]).write_text(json.dumps(cases,indent=2,sort_keys=True,allow_nan=False)+'\n')
    files=['prof/deepseek_numeric_gates.py','prof/check_deepseek_numeric_gates.py','prof/deepseek_numeric_ref.c','prof/check_deepseek_numeric_ref.py']
    report=dict(experiment='E52',revision=audit_result.get('revision'),source_hashes=hashes,source_contracts=len(facts),finite_product_pairs_per_build=pairs,candidate_builds=['O0','O2'],dot_witnesses=3,attention_witnesses=2,mutations_detected=defects,
      upstream_executed=False,gpu_executed=False,rtl_changed=False,synthesis_run=False,actual_model_trace=False,R02_closed=False,
      activation_scale_code_bounds=limits,first_scale_min_nonzero_power=-32,exact_width_scope='finite unscaled mathematical dot only; exact-sum rounding may differ from candidate/GPU reductions',
      source_hashes_unchanged=hashes=={f['path']:f['sha256'] for f in audit(source,load_manifest())['files']},
      tool_hashes={name:hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in files},
      artifact_hashes={name:hashlib.sha256((output/name).read_bytes()).hexdigest() for name in names[:-1]})
    assert report['source_hashes_unchanged']
    (output/names[3]).write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS E52 offline sensitivity only; source contracts11, bounds4, witnesses5, mutations',len(defects),'R02 remains open',flush=True)

if __name__=='__main__':main()
