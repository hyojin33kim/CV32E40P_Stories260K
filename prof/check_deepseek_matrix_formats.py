#!/usr/bin/env python3
"""E58 offline byte layouts, scalar candidates, budget and mutation checks."""
import ctypes as ct
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import re
import struct
import subprocess

import deepseek_matrix_formats as m
import deepseek_fp8_mapping as fp
import check_deepseek_numeric_ref as nr

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.scratch/deepseek_matrix_formats_e58'
OUTPUTS=[f'deepseek_format_{n}.csv' for n in ('tiles','shapes','plans','slots','phases')]+['deepseek_format_run.json']


def build(opt='O2',mutation=None):
    p=WORK/(opt+('_'+mutation if mutation else '')+'.so')
    flags=['-'+opt,'-std=c11','-ffp-contract=off','-fno-tree-vectorize','-fexcess-precision=standard','-frounding-math','-shared','-fPIC']
    if mutation:flags+=['-DMUT_FMT_'+mutation]
    subprocess.run(['cc',*flags,str(ROOT/'prof/deepseek_matrix_formats.c'),'-lm','-o',str(p)],check=True)
    asm=subprocess.check_output(['objdump','-d',str(p)],text=True)
    assert not re.search(r'\b(?:v?fmadd\w*|v?fmsub\w*|v?fnmadd\w*|v?fnmsub\w*)\b',asm)
    lib=nr.load(p);lib.mf_dot.argtypes=[nr.U32,ct.c_void_p,ct.c_void_p,ct.POINTER(nr.U8),ct.POINTER(nr.U8),nr.U32,nr.U32,nr.U32,ct.POINTER(nr.U32),ct.POINTER(nr.U32)];lib.mf_dot.restype=ct.c_int
    return lib


def c_dot(lib,fmt,x,w,sa,sw,k,initial=0,outbits=16):
    final=(nr.U32*3)(0xa55a,0xa55a,0xa55a);out=(nr.U32*3)(0xa55a,0xa55a,0xa55a)
    a=(nr.U8*len(x)).from_buffer_copy(x);b=(nr.U8*len(w)).from_buffer_copy(w)
    rc=lib.mf_dot(fmt,a,b,(nr.U8*len(sa))(*sa),(nr.U8*len(sw))(*sw),k,initial,outbits,ct.cast(ct.byref(final,4),ct.POINTER(nr.U32)),ct.cast(ct.byref(out,4),ct.POINTER(nr.U32)))
    assert final[0]==final[2]==out[0]==out[2]==0xa55a
    return rc,final[1],out[1]


def fixture(fmt,rows,k):
    f=m.FORMATS[fmt];rng=random.Random(5701+f['id']*100+rows+k)
    def vals(n,width):
        values=[]
        for _ in range(n):
            v=rng.randrange(1,13)/8*(-1 if rng.randrange(2) else 1)
            values.append(nr.bf(v) if width==2 else nr.bits(v))
        return b''.join(v.to_bytes(width,'little') for v in values)
    x=bytes(rng.choice([24,40,56,68,76,152,168,184,196]) for _ in range(k)) if f['quantized'] else vals(k,f['xbytes'])
    weights=[]
    for r in range(rows):
        if fmt=='fp4':
            codes=[rng.randrange(16) for _ in range(k)];weights.append(bytes(codes[j]|codes[j+1]<<4 for j in range(0,k,2)))
        elif fmt=='fp8':weights.append(bytes(rng.choice([1,24,40,56,68,72,129,152,168,184,196]) for _ in range(k)))
        else:weights.append(vals(k,f['bank_bytes']))
    sa=[rng.randrange(124,130) for _ in range(k//32)]
    # FP4 scales are per output row; FP8 matrix scales share a32-row block.
    sw=[[rng.randrange(123,131) for _ in range(k//32)] for _ in range(rows if fmt=='fp4' else 1)]
    return x,weights,sa,sw


def reference(fmt,x,w,sa,sw,k):
    f=m.FORMATS[fmt];total=0
    for start in range(0,k,32):
        part=0
        for j in range(start,start+32):
            if f['quantized']:
                a=nr.ref_decode(8,x[j]);b=nr.ref_decode(4,(w[j//2]>>(4*(j%2)))&15) if fmt=='fp4' else nr.ref_decode(8,w[j])
            else:
                a=int.from_bytes(x[j*f['xbytes']:(j+1)*f['xbytes']],'little')
                b=int.from_bytes(w[j*f['bank_bytes']:(j+1)*f['bank_bytes']],'little')
                if f['xbytes']==2:a<<=16
                if f['bank_bytes']==2:b<<=16
            product=fp.op(a,b,True)
            if f['quantized']:part=fp.op(part,product)
            else:total=fp.op(total,product)
        if f['quantized']:
            part=fp.op(part,nr.ref_decode(80,sa[start//32]),True)
            total=fp.op(total,fp.op(part,nr.ref_decode(80,sw[start//32]),True))
    return total,total if f['outbytes']==4 else nr.bf(nr.val(total))


def numeric_checks(lib,with_oracle=True):
    records=[]
    for fmt,f in m.FORMATS.items():
        for rows,k in ((3,640),(1,1280),(2,512)):
            x,weights,sa,scales=fixture(fmt,rows,k);partials=[0]*rows
            for off in range(0,k,512):
                valid=min(512,k-off);stride=valid*f['stored_bits']//8
                raw=b''.join(w[off*f['stored_bits']//8:off*f['stored_bits']//8+stride] for w in weights)
                banks=m.pack_weights(raw,fmt,rows,valid)
                for r,w in enumerate(weights):
                    encoded=m.unpack_row(banks,r,valid,f['bank_bytes'])
                    ws=scales[r if fmt=='fp4' else 0][off//32:(off+valid)//32]
                    # FP4 storage has already become FP8 bank data, so mapped
                    # arithmetic uses the FP8 candidate with original row scales.
                    rc,state,out=c_dot(lib,1 if fmt=='fp4' else f['id'],x[off*f['xbytes']:(off+valid)*f['xbytes']],encoded,sa[off//32:(off+valid)//32],ws,valid,partials[r],8*f['outbytes'])
                    assert rc==0;partials[r]=state
            for r,w in enumerate(weights):
                ws=scales[r if fmt=='fp4' else 0]
                rc,full,out=c_dot(lib,f['id'],x,w,sa,ws,k,0,8*f['outbytes'])
                assert rc==0 and partials[r]==full,(fmt,rows,k,r,'checkpoint')
                if with_oracle:assert (full,out)==reference(fmt,x,w,sa,ws,k),(fmt,rows,k,r,'rational')
            records.append(dict(format=fmt,rows=rows,k=k,states=partials))
    # Invalid dimensions, special values and output canaries.
    for fmt,f in m.FORMATS.items():
        x,w,sa,sw=fixture(fmt,1,32)
        assert c_dot(lib,f['id'],x,w[0],sa,sw[0],31)[0:]==(1,0xa55a,0xa55a)
        if f['quantized']:
            assert c_dot(lib,f['id'],x,w[0],[255],sw[0],32)==(1,0xa55a,0xa55a)
        else:
            bad=(0x7f80).to_bytes(2,'little') if f['xbytes']==2 else (0x7f800000).to_bytes(4,'little')
            assert c_dot(lib,f['id'],bad+x[f['xbytes']:],w[0],sa,sw[0],32)==(1,0xa55a,0xa55a)
    return records


def check_budgets(module):
    # Independent byte anchors for full tiles; no helper-derived expected values.
    expected={'fp4':(4880,4096,8192,1),'fp8':(8736,8192,8192,1),
              'bf16':(17408,16384,16384,2),'fp32':(34816,32768,32768,4),
              'router':(18432,16384,16384,2)}
    for fmt,(load,raw,bank,issues) in expected.items():
        b=module.tile_budget(fmt)
        assert b['external_load']==load and b['pack_read']==raw and b['pack_write']==bank and b['weight_read_issues_per_k']==issues,fmt
        assert b['fits_32k']==(fmt in ('fp4','fp8')),fmt
        assert b['scale_staging_register_code_bytes']==(272 if fmt=='fp4' else 32 if fmt=='fp8' else 0)
        assert b['weight_scale_preload_128bit_reads']==(16 if fmt=='fp4' else 1 if fmt=='fp8' else 0)
        for rows,k in ((16,512),(3,128),(8,256)):
            events=module.dma_probe(fmt,rows,k);b=module.tile_budget(fmt,rows,k)
            assert sum(e['bytes'] for e in events)==b['external_load']+b['external_store']
            for e in events:
                assert 0<e['bytes']<=256 and e['src']//4096==(e['src']+e['bytes']-1)//4096 and e['dst']//4096==(e['dst']+e['bytes']-1)//4096
                limit=max(a+z for a,z in b['slots'].values())
                local=e['src'] if e['kind']=='out' else e['dst']
                assert 0<=local and local+e['bytes']<=limit
    for width in (1,2,4):
        coords=[(b,o+i) for r in range(16) for k in range(512) for b,o in [module.location(r,k,width)] for i in range(width)]
        assert len(set(coords))==16*512*width
        assert all(0<=b<4 and 0<=o<16*512*width//4 for b,o in coords)
    for row in m.matrix_rows():
        s=module.shape_budget(row);fmt=s['format'];f=m.FORMATS[fmt]
        unique_scale=(row['m'] if fmt=='fp4' else (row['m']+31)//32 if fmt=='fp8' else 0)*(row['n']//32)
        weight_values=row['m']*row['n']*f['stored_bits']//8
        unique_weight=weight_values+unique_scale
        assert unique_weight*row['calls_per_decode']==row['cold_weight_bytes_per_decode']
        expected_scales=(row['m'] if fmt=='fp4' else (row['m']+15)//16 if fmt=='fp8' else 0)*(row['n']//32)
        assert s['weight_scale_load_per_call']==expected_scales
        assert s['external_load_per_call']==weight_values+expected_scales+s['x_load_per_call']
        assert s['external_store_per_call']==row['m']*f['outbytes']
        assert s['pack_local_bytes_per_call']==((row['m']+15)//16)*16*row['n']*(f['stored_bits']//4+2*f['bank_bytes'])//2
    for group in (8,16):
        plans,slots,phases=module.phase_overlay(group)
        assert len(phases)==1846 and all(p['fits_selected_512k'] for p in plans)
        for label in ('append','repack'):
            placed=[dict(s,mask=int(s['mask'],16)) for s in slots if s['placement']==label]
            module.bm.validate(placed)
            raw=next(s for s in placed if s['name']=='matrix_raw_ingress')
            weightmask=0
            for s in placed:
                if s['name'] in ('weight_fp8','weight_bf16','weight_fp32'):weightmask|=s['mask']
            assert raw['bytes']>=32768 and raw['mask']==weightmask
            assert not any(s['name']=='weight_fp4_raw' for s in placed)
            for e in (p for p in phases if p['placement']==label):
                active=[s for s in placed if s['mask']>>e['event']&1]
                assert e['live_total_bytes']==sum(s['bytes'] for s in active)
                assert e['live_total_bytes']==e['live_shared_bytes']+e['live_private_bytes']
    return True


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    for n in OUTPUTS:(ROOT/'prof'/n).unlink(missing_ok=True)
    lib=build();records=numeric_checks(lib);assert numeric_checks(build('O0'))==records
    print('PASS C O0/O2 and rational oracle:15 matrix cases,30 row outputs; invalid/canary10')
    check_budgets(m);print('PASS bytes/ports/nibbles/DMA/18 shapes and group8/16 phase overlays')
    faults=[]
    for name in ('NIBBLE','SCALE','CHECKPOINT'):
        try:numeric_checks(build(mutation=name))
        except AssertionError:pass
        else:raise AssertionError('escaped C '+name)
        faults.append(name);print('DETECTED C',name)
    source=Path(m.__file__).read_text()
    edits={
      'bank_alias':('(row//per_word)%4','(row//per_word)%2'),
      'fp4_nibble':('4*(j%2)','4*(1-j%2)'),
      'fp4_row_scale':("ws=rows*(k//32) if fmt=='fp4'","ws=(k//32) if fmt=='fp4'"),
      'port_width':('(16*wb+15)//16','1'),
      'drop_pack_read':('pack_local_bytes=pack_read+pack_write','pack_local_bytes=pack_write'),
      'drop_raw_reservation':("('matrix_raw_ingress',32768","('matrix_raw_ingress',16384"),
      'drop_phase':("for m in masks:mask|=m","for m in masks[:1]:mask|=m"),
      'scale_stride':("(n//32),\n      x_load_per_call","(512//32),\n      x_load_per_call"),
    }
    for name,(old,new) in edits.items():
        assert old in source,name
        path=WORK/(name+'.py');path.write_text(source.replace(old,new))
        spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        try:
            check_budgets(mod)
            # Byte permutation must be checked against original values too.
            raw=bytes(range(256))*4;b=mod.pack_weights(raw,'fp4',4,512)
            assert b==m.pack_weights(raw,'fp4',4,512)
        except (AssertionError,ValueError,IndexError):pass
        else:raise AssertionError('escaped model '+name)
        faults.append(name);print('DETECTED model',name)
    report=m.generate();report.update(numeric_cases=records,faults_detected=faults,
        tool_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in ['prof/deepseek_matrix_formats.c','prof/deepseek_matrix_formats.py','prof/check_deepseek_matrix_formats.py','prof/deepseek_buffer_map.py','prof/deepseek_budget.py','prof/deepseek_fp8_mapping.py','prof/check_deepseek_numeric_ref.py','prof/deepseek_numeric_gates.py','prof/deepseek_numeric_ref.c','prof/deepseek_fp8_ref.c']})
    (ROOT/'prof/deepseek_format_run.json').write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS E58 formats5/shape18/matrix15/mutations',len(faults),'GPU/physical SRAM/tps not verified')


if __name__=='__main__':main()
