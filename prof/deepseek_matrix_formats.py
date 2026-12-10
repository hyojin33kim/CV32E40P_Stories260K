#!/usr/bin/env python3
"""E58 byte layouts, fixed 4x32-bit port budgets and conservative phase overlay.

All models are offline proposals; no GPU, RTL, SRAM timing or tps evidence.
"""
import csv
import hashlib
import json
from pathlib import Path

from deepseek_budget import matrix_rows,REVISION
import deepseek_buffer_map as bm
from deepseek_fp8_mapping import copy_segments

ROOT=Path(__file__).resolve().parents[1]
FORMATS={
 'fp4':dict(id=0,xbytes=1,stored_bits=4,bank_bytes=1,quantized=True,outbytes=2),
 'fp8':dict(id=1,xbytes=1,stored_bits=8,bank_bytes=1,quantized=True,outbytes=2),
 'bf16':dict(id=2,xbytes=2,stored_bits=16,bank_bytes=2,quantized=False,outbytes=2),
 'fp32':dict(id=3,xbytes=4,stored_bits=32,bank_bytes=4,quantized=False,outbytes=4),
 'router':dict(id=4,xbytes=4,stored_bits=16,bank_bytes=2,quantized=False,outbytes=4),
}


def align(n):return (n+63)//64*64


def location(row,k,width):
    """Four banks of 32 bits; extra output groups occupy later words."""
    per_word=4//width
    return (row//per_word)%4,(row//(4*per_word))*512*4+k*4+(row%per_word)*width


def pack_weights(raw,fmt,rows,k):
    if fmt not in FORMATS or not 1<=rows<=16 or not 0<k<=512 or k%32:
        raise ValueError('unsupported tile')
    f=FORMATS[fmt];stride=k*f['stored_bits']//8
    if len(raw)!=rows*stride:raise ValueError('raw size')
    width=f['bank_bytes'];banks=[bytearray(16*512*width//4) for _ in range(4)]
    for r in range(rows):
        for j in range(k):
            if fmt=='fp4':
                code=(raw[r*stride+j//2]>>(4*(j%2)))&15
                # E2M1 is exactly representable in E4M3; conversion in registers.
                mag=(0,48,56,60,64,68,72,76)[code&7]
                value=bytes([mag|((code&8)<<4)])
            else:value=raw[r*stride+j*width:r*stride+(j+1)*width]
            b,o=location(r,j,width);banks[b][o:o+width]=value
    return banks


def unpack_row(banks,row,k,width):
    out=bytearray()
    for j in range(k):
        b,o=location(row,j,width);out+=banks[b][o:o+width]
    return bytes(out)


def tile_budget(fmt,rows=16,k=512):
    if fmt not in FORMATS or not 1<=rows<=16 or not 0<k<=512 or k%32:raise ValueError('tile')
    f=FORMATS[fmt];q=f['quantized'];sb=f['stored_bits'];wb=f['bank_bytes']
    x=k*f['xbytes'];xs=k//32 if q else 0
    w=rows*k*sb//8;ws=rows*(k//32) if fmt=='fp4' else k//32 if fmt=='fp8' else 0
    # Full-capacity ingress can co-locate the scales with raw W. Banked FP4
    # uses exact FP8 decode; other formats retain their stored widths.
    raw_capacity=16*512*sb//8+(256 if fmt=='fp4' else 16 if fmt=='fp8' else 0)
    bank_capacity=16*512*wb
    slots={};cursor=0
    for name,size in [('x',512*f['xbytes']),('xscale',16 if q else 0),
                      ('raw_w_scale',raw_capacity),('banked_w',bank_capacity),
                      ('partial',64),('out',16*f['outbytes'])]:
        if size:cursor=align(cursor);slots[name]=(cursor,size);cursor+=size
    # Writes include padded inactive rows. Reads include the zero-filled raw
    # rows, matching the deliberately simple full16-row packing strategy.
    pack_read=16*k*sb//8;pack_write=16*k*wb
    return dict(format=fmt,rows=rows,k=k,external_x=x,external_xscale=xs,
      external_weight=w,external_wscale=ws,external_load=x+xs+w+ws,
      weight_scale_preload_128bit_reads=(ws+15)//16,
      activation_scale_preload_128bit_reads=(xs+15)//16,
      scale_staging_register_code_bytes=xs+ws,
      external_store=rows*f['outbytes'],raw_capacity=raw_capacity,
      bank_capacity=bank_capacity,payload=sum(s for _,s in slots.values()),
      address_span=cursor,fits_32k=cursor<=32768,
      pack_read=pack_read,pack_write=pack_write,pack_local_bytes=pack_read+pack_write,
      zero_fill_bytes=512*f['xbytes']+raw_capacity+bank_capacity,
      fp32_checkpoint_read_write_bytes=rows*8,
      pack_raw_read_beats=(pack_read+15)//16,pack_bank_write_issues=(pack_write+3)//4,
      weight_read_issues_per_k=(16*wb+15)//16,weight_read_issues=k*((16*wb+15)//16),
      banks_for_16_weights_per_issue=(16*wb+3)//4,
      decode_fp4_elements=16*k if fmt=='fp4' else 0,
      router_cast_elements=rows*k if fmt=='router' else 0,slots=slots)


def dma_probe(fmt,rows,k):
    """Actual segmentation for both unaligned 64-bit endpoints and tile slots."""
    b=tile_budget(fmt,rows,k);f=FORMATS[fmt];events=[]
    def add(src,dst,n,kind):
        events.extend(dict(kind=kind,src=s,dst=d,bytes=z) for s,d,z in copy_segments(src,dst,n))
    add(0x100000ff1,b['slots']['x'][0],b['external_x'],'x')
    if f['quantized']:add(0x200000ff8,b['slots']['xscale'][0],k//32,'xs')
    stride=k*f['stored_bits']//8;raw=b['slots']['raw_w_scale'][0]
    for r in range(rows):add(0x300000ff3+r*stride,raw+r*stride,stride,'w')
    if b['external_wscale']:add(0x400000ff5,raw+16*512*f['stored_bits']//8,b['external_wscale'],'ws')
    add(b['slots']['out'][0],0x500000ff9,b['external_store'],'out')
    return events


def shape_budget(row):
    fmt='router' if row['operator']=='router' else row['reference_weight_dtype']
    f=FORMATS[fmt];m,n=row['m'],row['n'];mt=(m+15)//16;kt=(n+511)//512
    # Sum tile *types*, avoiding millions of synthetic per-token transactions.
    total={name:0 for name in ('external_load','external_store','pack_local_bytes','weight_read_issues','decode_fp4_elements','router_cast_elements')}
    for rows,mcount in [(16,m//16)]+([(m%16,1)] if m%16 else []):
        if not mcount:continue
        for k,kcount in [(512,n//512)]+([(n%512,1)] if n%512 else []):
            if not kcount:continue
            t=tile_budget(fmt,rows,k)
            for name in total:total[name]+=t[name]*mcount*kcount
    # A full output is written at job end, not at every K tile.
    total['external_store']=m*f['outbytes']
    calls=row['calls_per_decode']
    return dict(operator=row['operator'],format=fmt,m=m,k=n,calls=calls,
      m_tiles=mt,k_tiles=kt,tile_jobs=mt*kt,cold_weight_bytes=row['cold_weight_bytes_per_decode'],
      weight_scale_load_per_call=(m if fmt=='fp4' else mt if fmt=='fp8' else 0)*(n//32),
      x_load_per_call=mt*(n*f['xbytes']+(n//32 if f['quantized'] else 0)),
      **{name+'_per_call':v for name,v in total.items()},
      **{name+'_per_token':v*calls for name,v in total.items()})


def phase_overlay(group):
    """Conservative E43 slot reuse: serial, no DMA/compute overlap assumed.

    Existing native weight slots become compute banks. Replace the old FP4
    ingress by one shared ingress sized for the largest format. Quantized
    inputs already in E43 stay reserved; add one extra input tile anyway.
    """
    base,slots,events=bm.plan('qo_logits_external',group,16,1,1,True)
    masks=[s['mask'] for s in slots if s['name'] in ('weight_fp8','weight_bf16','weight_fp32')]
    mask=0
    for m in masks:mask|=m
    keep=[dict(s) for s in slots if s['name']!='weight_fp4_raw']
    extra=[dict(name=name,bytes=size,pool='shared',mask=mask,role=role)
           for name,size,role in [('matrix_raw_ingress',32768,'max FP32 raw32KiB or FP4 raw+scale4352B'),
             ('matrix_input_tile',2048,'conservative separate max FP32 K512 input'),
             ('matrix_output_tile',64,'max sixteen FP32 output values')]]
    # Stable existing offsets + append avoids assuming relocation is free.
    fixed=[dict(s) for s in keep];cursor=align(base['shared_address_span_bytes'])
    for s in extra:fixed.append(dict(s,offset=cursor));cursor=align(cursor+s['bytes'])
    bm.validate(fixed);greedy=bm.allocate(keep+extra)
    summaries=[];placed=[];phases=[]
    for label,allocated in [('append',fixed),('repack',greedy)]:
        shared=max(s['offset']+s['bytes'] for s in allocated if s['pool']=='shared')
        private=max(s['offset']+s['bytes'] for s in allocated if s['pool']=='private')
        for e in events:
            live=[s for s in allocated if s['mask']>>e['event']&1]
            shared_live=sum(s['bytes'] for s in live if s['pool']=='shared')
            private_live=sum(s['bytes'] for s in live if s['pool']=='private')
            phases.append(dict(group=group,placement=label,event=e['event'],layer=e['layer'],phase=e['phase'],
                live_shared_bytes=shared_live,live_private_bytes=private_live,live_total_bytes=shared_live+private_live))
        peak=max(p['live_total_bytes'] for p in phases if p['placement']==label)
        summaries.append(dict(group=group,placement=label,baseline_bytes=base['provisioned_combined_bytes'],
           combined_bytes=shared+private,delta_bytes=shared+private-base['provisioned_combined_bytes'],
           live_peak_bytes=peak,fits_selected_512k=shared+private<=524288,physical_ports_verified=False))
        placed.extend(dict(group=group,placement=label,name=s['name'],pool=s['pool'],bytes=s['bytes'],offset=s['offset'],mask=hex(s['mask'])) for s in allocated)
    return summaries,placed,phases


def write_csv(path,rows):
    with path.open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)


def generate():
    tiles=[{k:v for k,v in tile_budget(fmt).items() if k!='slots'} for fmt in FORMATS]
    shapes=[shape_budget(r) for r in matrix_rows()];plans=[];slots=[];phases=[]
    for group in (8,16):
        a,b,c=phase_overlay(group);plans+=a;slots+=b;phases+=c
    artifacts={'deepseek_format_tiles.csv':tiles,'deepseek_format_shapes.csv':shapes,
      'deepseek_format_plans.csv':plans,'deepseek_format_slots.csv':slots,'deepseek_format_phases.csv':phases}
    for name,rows in artifacts.items():write_csv(ROOT/'prof'/name,rows)
    return dict(experiment='E58',upstream_contract_revision=REVISION,counts={name:len(rows) for name,rows in artifacts.items()},
      artifact_hashes={name:hashlib.sha256((ROOT/'prof'/name).read_bytes()).hexdigest() for name in artifacts},
      source_files_reaudited=False,model_weights_used=False,gpu_executed=False,rtl_changed=False,
      scope='stored-format byte mapping, scalar CPU candidates, coarse phase capacity; no full chip/throughput proof')


if __name__=='__main__':print(json.dumps(generate(),sort_keys=True))
