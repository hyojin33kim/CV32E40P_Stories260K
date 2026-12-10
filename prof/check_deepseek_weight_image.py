#!/usr/bin/env python3
"""E61 synthetic image/ABI COPY/scale ownership and mutation checks, offline."""
import hashlib
import importlib.util
import json
from pathlib import Path
import random
import struct

import deepseek_weight_image as w
import deepseek_matrix_formats as mf
import check_deepseek_matrix_formats as numeric
import deepseek_fp8_mapping as fp

ROOT=Path(__file__).resolve().parents[1];WORK=ROOT/'.scratch/deepseek_weight_image_e61'
ARTIFACTS=('deepseek_prepack_shapes.csv','deepseek_prepack_phases.csv','deepseek_prepack_copy.csv','deepseek_prepack_schema.json','deepseek_prepack_run.json')
PATHS=[('fp4',w.COMPACT4),('fp4',w.EXPANDED4)]+[(f,w.NATIVE) for f in ('fp8','bf16','fp32','router')]


def source(fmt,m,n):
    f=mf.FORMATS[fmt];rng=random.Random(6100+m+n+f['id'])
    raw=bytes(rng.randrange(256) for _ in range(m*n*f['stored_bits']//8))
    g=w.geometry(fmt,w.COMPACT4 if fmt=='fp4' else w.NATIVE,m,n)
    scales=bytes((r*7+k)%254 for r in range(g['scale_rows']) for k in range(g['scale_stride']))
    return raw,scales


def check_image(module=w,quick=False):
    count=0;commands=0
    shapes=((19,640),) if quick else ((1,32),(16,512),(19,640),(33,1280))
    for fmt,encoding in PATHS:
        for m,n in shapes:
            raw,scales=source(fmt,m,n);blob,sha=module.build(raw,scales,fmt,encoding,m,n)
            wirebits=4 if encoding==w.COMPACT4 else mf.FORMATS[fmt]['bank_bytes']*8
            assert len(blob)==128+((m+15)//16)*16*n*wirebits//8+len(scales),'dense K-tail image size'
            assert module.restore(blob,sha)==(raw,scales),(fmt,encoding,m,n,'roundtrip')
            loader=module.Loader(blob,sha);g=module.parse(blob,sha);f=mf.FORMATS[fmt]
            for mi in range(g['m_tiles']):
                for ki in range(g['k_tiles']):
                    _,spans=module.copy_plan(blob,sha,mi,ki)
                    valid=min(512,n-ki*512);rows=min(16,m-mi*16)
                    expected_bank_bytes=16*valid*(8 if encoding==w.EXPANDED4 else f['stored_bits'])//8
                    expected_scale_bytes=(rows if fmt=='fp4' else 1 if fmt=='fp8' else 0)*(valid//32)
                    assert sum(s['length'] for s in spans)==expected_bank_bytes+expected_scale_bytes
                    assert loader.load(mi,ki)
                    if encoding==w.COMPACT4:
                        assert loader.state=='DECODE_REQUIRED'
                        try:loader.retire(True)
                        except ValueError:pass
                        else:raise AssertionError('released before decode')
                        loader.decode()
                    assert loader.state=='READY'
                    assert loader.valid_rows==rows
                    rows=min(16,m-mi*16);k=min(512,n-ki*512);stride=n*f['stored_bits']//8
                    rawtile=b''.join(raw[(mi*16+r)*stride+ki*512*f['stored_bits']//8:
                        (mi*16+r)*stride+(ki*512+k)*f['stored_bits']//8] for r in range(rows))
                    expected=mf.pack_weights(rawtile,fmt,rows,k)
                    for b in range(4):
                        for group in range(f['bank_bytes']):
                            lo=group*2048;assert loader.memory.read(module.BANKS[b]+lo,k*4)==expected[b][lo:lo+k*4],(fmt,encoding,mi,ki,b,group,'loaded bank')
                    for r in range(rows if fmt=='fp4' else 1 if fmt=='fp8' else 0):
                        owner=mi*16+r if fmt=='fp4' else (mi*16)//32
                        offset=owner*(n//32)+ki*16
                        assert loader.memory.read(module.SCALE+r*16,k//32)==scales[offset:offset+k//32],(fmt,mi,ki,r,'scale')
                    try:loader.load(mi,ki)
                    except ValueError:pass
                    else:raise AssertionError('bank overwritten before compute release')
                    try:loader.retire(False)
                    except ValueError:pass
                    else:raise AssertionError('release without compute done')
                    loader.retire(True)
            assert loader.control.max_outstanding<=1
            for d in loader.commands:
                assert d['opcode']==w.abi.DMA_COPY and d['src0']>=1<<32 and d['dst']>=1<<32
                assert w.abi.decode(w.abi.encode(d))['byte_length']==d['byte_length']
            count+=1;commands+=len(loader.commands)
    return count,commands


def numeric_check():
    numeric.WORK.mkdir(parents=True,exist_ok=True);lib=numeric.build();count=0
    for fmt,encoding in PATHS:
        m,n=3,640;f=mf.FORMATS[fmt];x,weights,sa,sw=numeric.fixture(fmt,m,n)
        scale=bytes(v for row in sw for v in row) if f['quantized'] else b''
        blob,sha=w.build(b''.join(weights),scale,fmt,encoding,m,n);loader=w.Loader(blob,sha);partials=[0]*m
        for ki in range(2):
            loader.load(0,ki)
            if loader.state=='DECODE_REQUIRED':loader.decode()
            k=min(512,n-ki*512);banks=[loader.memory.read(b,2048*f['bank_bytes']) for b in w.BANKS]
            for r in range(m):
                encoded=mf.unpack_row(banks,r,k,f['bank_bytes']);sc=list(loader.memory.read(w.SCALE+(r if fmt=='fp4' else 0)*16,k//32)) if f['quantized'] else []
                rc,state,out=numeric.c_dot(lib,1 if fmt=='fp4' else f['id'],x[ki*512*f['xbytes']:(ki*512+k)*f['xbytes']],encoded,sa[ki*16:ki*16+k//32],sc,k,partials[r],8*f['outbytes'])
                assert rc==0;partials[r]=state
            loader.retire(True)
        for r in range(m):
            expected,_=numeric.reference(fmt,x,weights[r],sa,sw[r if fmt=='fp4' else 0],n)
            assert partials[r]==expected,(fmt,encoding,r)
            count+=1
    return count


def validation_checks(module=w):
    for code,value in enumerate(module.FP4_TO_FP8):
        assert numeric.nr.ref_decode(4,code)==numeric.nr.ref_decode(8,value)
    raw,sc=source('fp4',19,640);blob,sha=module.build(raw,sc,'fp4',module.COMPACT4,19,640)
    for offset,value in ((8,2),(12,99),(16,0),(20,0),(28,32),(32,256),(40,2048),(64,16),(68,1),(80,len(blob)-1),(88,1)):
        bad=bytearray(blob);struct.pack_into('<I',bad,offset,value)
        try:module.parse(bytes(bad),hashlib.sha256(bad).hexdigest())
        except ValueError:pass
        else:raise AssertionError('invalid header '+str(offset))
    bad=bytearray(blob);bad[128]^=1
    try:module.parse(bytes(bad),sha)
    except ValueError:pass
    else:raise AssertionError('bad payload digest')
    bad=bytearray(blob);bad[-1]=255
    try:module.parse(bytes(bad),hashlib.sha256(bad).hexdigest())
    except ValueError:pass
    else:raise AssertionError('scale255')
    _,spans=module.copy_plan(blob,sha,0,0)
    for fault in (0,len(spans)//2,len(spans)-1):
        loader=module.Loader(blob,sha);assert not loader.load(0,0,fault_command=fault)
        assert loader.state=='FAILED'
        try:loader.load(0,1)
        except ValueError:pass
        else:raise AssertionError('failed bank reused')
    # A 32-row FP8 scale is owned once even though two M16 tiles reference it.
    raw,sc=source('fp8',33,640);blob,sha=module.build(raw,sc,'fp8',module.NATIVE,33,640)
    _,a=module.copy_plan(blob,sha,0,0);_,b=module.copy_plan(blob,sha,1,0);_,c=module.copy_plan(blob,sha,2,0)
    aa=next(e['src'] for e in a if e['role']=='wscale');bb=next(e['src'] for e in b if e['role']=='wscale');cc=next(e['src'] for e in c if e['role']=='wscale')
    assert aa==bb and cc-aa==20
    for group in (8,16):
        p=module.phase_plan(group);assert p['fits_selected_512k']
        assert p['e58_append_bytes']-p['append_bytes']==32512


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    for name in ARTIFACTS:(ROOT/'prof'/name).unlink(missing_ok=True)
    cases,commands=check_image();validation_checks();outputs=numeric_check()
    print('PASS image roundtrip/load',cases,'COPY descriptors',commands,'numeric rows',outputs,'header/ownership/fault/phase checks')
    faults=[];text=Path(w.__file__).read_text()
    edits={
      'forward_expand':('range(valid*2-1,-1,-1)','range(valid*2)'),
      'nibble_order':('code<<(4*(r%2))','code<<(4*(1-r%2))'),
      'tile_order':("mi*g['m_tile_bytes']+ki*g['tile_bytes']","ki*g['m_tile_bytes']+mi*g['tile_bytes']"),
      'scale_owner':("else (mi*16)//32","else mi"),
      'scale_stride':("owner*g['scale_stride']+ki*16","owner*16+ki*16"),
      'tail_copy':('length=valid*wordbytes','length=512*wordbytes'),
      'padded_k_image':('m_tile_bytes=16*n*','m_tile_bytes=16*((n+511)//512*512)*'),
      'truncate_address':('tile+=base;spans=[]','tile+=base&0xffffffff;spans=[]'),
      'early_ready':("'DECODE_REQUIRED' if g['encoding']==COMPACT4 else 'READY'","'READY'"),
      'drop_failed_completion':("c['status']!='OK' or not c['dst_valid'] or c['bytes_done']!=s['length']","False"),
      'reuse':("if self.state!='IDLE':raise ValueError('bank ownership/reuse')","if False:raise ValueError('bank ownership/reuse')"),
      'header_scale_extent':("if struct.unpack_from('<QQIIQQ',blob,48)!=","if False and struct.unpack_from('<QQIIQQ',blob,48)!="),
    }
    for name,(old,new) in edits.items():
        assert old in text,name
        path=WORK/(name+'.py');path.write_text(text.replace(old,new));spec=importlib.util.spec_from_file_location(name,path);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
        try:check_image(mod,True);validation_checks(mod)
        except (AssertionError,ValueError,IndexError,KeyError):pass
        else:raise AssertionError('escaped '+name)
        faults.append(name);print('DETECTED',name)
    shapes=[]
    for row in mf.matrix_rows():
        for enc in ((w.COMPACT4,w.EXPANDED4) if row['reference_weight_dtype']=='fp4' else (w.NATIVE,)):
            shapes.append(w.budget(row,enc))
    phases=[w.phase_plan(g) for g in (8,16)]
    mf.write_csv(ROOT/'prof'/ARTIFACTS[0],shapes);mf.write_csv(ROOT/'prof'/ARTIFACTS[1],phases)
    examples=[]
    for fmt,enc in PATHS:
        raw,scales=source(fmt,19,640);blob,sha=w.build(raw,scales,fmt,enc,19,640)
        for mi,ki in ((0,0),(1,1)):
            _,spans=w.copy_plan(blob,sha,mi,ki)
            for tag,s in enumerate(spans,1):
                d=dict(opcode=w.abi.DMA_COPY,epoch=1,tag=tag,wait_tag=tag-1,src0=s['src'],dst=s['dst'],byte_length=s['length'])
                regions=[w.abi.Region('image',w.BASE,len(blob),write=False),w.abi.Region('banks',w.LOCAL,524288,kind='shared')]
                w.abi.validate(d,regions);assert w.abi.decode(w.abi.encode(d))['src0']==s['src']
                examples.append(dict(format=fmt,encoding=enc,m_offset=mi*16,k_offset=ki*512,tag=tag,wait_tag=tag-1,
                    role=s['role'],src=hex(s['src']),dst=hex(s['dst']),bytes=s['length'],services=len(fp.copy_segments(s['src'],s['dst'],s['length']))))
    mf.write_csv(ROOT/'prof'/ARTIFACTS[2],examples)
    schema=dict(magic='DSWGT001',version=1,header_bytes=128,endianness='little',matrix_layout='M16-major then K512-major; dense valid-K tail; bank-major then output-group within tile',
        scale_plane='canonical full K/32 stride; FP4 per row even after FP8 expansion; FP8 per32 rows',
        scope='COPY descriptors only; MATRIX_JOB layout/ownership lowering is not implemented',
        fp4_encodings=dict(compact=1,expanded=2),host_integrity='SHA256 verified before DMA; sidecar is trusted, not authentication',
        fields=[dict(name=n,offset=12+4*i,bits=32) for i,n in enumerate(w.KEYS)]+[dict(name=n,offset=o,bits=b) for n,o,b in [('payload',48,64),('scale_offset',56,64),('scale_stride',64,32),('scale_rows',68,32),('scale_bytes',72,64),('image_bytes',80,64)]])
    (ROOT/'prof'/ARTIFACTS[3]).write_text(json.dumps(schema,indent=2)+'\n')
    report=dict(experiment='E61',images=cases,copy_descriptors=commands,example_descriptors=len(examples),numeric_rows=outputs,faults_detected=faults,
        tool_hashes={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in ['prof/deepseek_weight_image.py','prof/check_deepseek_weight_image.py','prof/deepseek_matrix_formats.py','prof/deepseek_command_contract.py','prof/deepseek_buffer_map.py','prof/deepseek_budget.py','prof/deepseek_matrix_formats.c','prof/check_deepseek_matrix_formats.py','prof/deepseek_numeric_ref.c','prof/deepseek_fp8_ref.c','prof/deepseek_fp8_mapping.py','prof/check_deepseek_numeric_ref.py','prof/deepseek_numeric_gates.py']},
        artifact_hashes={n:hashlib.sha256((ROOT/'prof'/n).read_bytes()).hexdigest() for n in ARTIFACTS[:-1]},
        rtl_or_gpu_executed=False,real_weights_used=False,source_reaudited=False,physical_bridge_verified=False,
        arithmetic_abi_supported=False,format_status='proposal, not production model image or ABI revision')
    (ROOT/'prof'/ARTIFACTS[-1]).write_text(json.dumps(report,sort_keys=True,indent=2)+'\n')
    print('PASS E61 prepack layouts6 images24 shapes20 mutations',len(faults),'R0/SoC/physical drain/arithmetic ABI not verified')


if __name__=='__main__':main()
