#!/usr/bin/env python3
"""E61 proposed prepacked weight file and sequential COPY ownership model.

Synthetic images only. No real model conversion, arithmetic RTL or SoC bridge.
"""
import hashlib
import struct
from pathlib import Path

import deepseek_matrix_formats as mf
import deepseek_buffer_map as bm
import deepseek_command_contract as abi

ROOT=Path(__file__).resolve().parents[1]
MAGIC=b'DSWGT001';HEADER=128
NATIVE=0;COMPACT4=1;EXPANDED4=2
FP4_TO_FP8=(0,48,56,60,64,68,72,76,128,176,184,188,192,196,200,204)
BASE=0x100000000;LOCAL=0x400000000;SCALE=LOCAL+0x50000
BANKS=tuple(LOCAL+b*0x10000 for b in range(4))
KEYS=('fmt','encoding','m','n','mtile','ktile','banks','wire_bank_bytes','tile_bytes')


def geometry(fmt,encoding,m,n):
    if fmt not in mf.FORMATS or not 0<m<=129280 or not 0<n<=20480 or n%32:
        raise ValueError('shape/format')
    if (fmt=='fp4' and encoding not in (COMPACT4,EXPANDED4)) or (fmt!='fp4' and encoding!=NATIVE):
        raise ValueError('source format/encoding mismatch')
    f=mf.FORMATS[fmt];bank=1024 if encoding==COMPACT4 else 2048*f['bank_bytes']
    mt=(m+15)//16;nt=(n+511)//512
    stride=n//32 if f['quantized'] else 0
    rows=m if fmt=='fp4' else (m+31)//32 if fmt=='fp8' else 0
    m_tile_bytes=16*n*(4 if encoding==COMPACT4 else f['bank_bytes']*8)//8
    scales=HEADER+mt*m_tile_bytes
    return dict(fmt=f['id'],encoding=encoding,m=m,n=n,mtile=16,ktile=512,banks=4,
        wire_bank_bytes=bank,tile_bytes=4*bank,m_tile_bytes=m_tile_bytes,m_tiles=mt,k_tiles=nt,
        payload=HEADER,scale_offset=scales,scale_stride=stride,scale_rows=rows,
        scale_bytes=stride*rows,image_bytes=scales+stride*rows,source_format=fmt)


def tile_position(g,mi,ki):
    valid=min(512,g['n']-ki*512)
    start=HEADER+mi*g['m_tile_bytes']+ki*g['tile_bytes']
    return start,valid*(2 if g['encoding']==COMPACT4 else 4*mf.FORMATS[g['source_format']]['bank_bytes'])


def build(raw,scales,fmt,encoding,m,n):
    g=geometry(fmt,encoding,m,n);f=mf.FORMATS[fmt]
    if len(raw)!=m*n*f['stored_bits']//8 or len(scales)!=g['scale_bytes']:
        raise ValueError('source byte count')
    if any(s==255 for s in scales):raise ValueError('unsupported scale255')
    if g['image_bytes']>8*1024*1024:raise ValueError('synthetic helper size bound')
    blob=bytearray(g['image_bytes']);struct.pack_into('<8sHH',blob,0,MAGIC,1,HEADER)
    struct.pack_into('<9I',blob,12,*(g[k] for k in KEYS))
    struct.pack_into('<QQIIQQ',blob,48,g['payload'],g['scale_offset'],g['scale_stride'],g['scale_rows'],g['scale_bytes'],g['image_bytes'])
    stride=n*f['stored_bits']//8
    for mi in range(g['m_tiles']):
        rows=min(16,m-mi*16)
        for ki in range(g['k_tiles']):
            k=min(512,n-ki*512);tile,bank_span=tile_position(g,mi,ki)
            if encoding==COMPACT4:
                for r in range(rows):
                    for j in range(k):
                        src=raw[(mi*16+r)*stride+ki*256+j//2]
                        code=(src>>(4*(j%2)))&15
                        offset=tile+(r//4)*bank_span+j*2+(r%4)//2
                        blob[offset]|=code<<(4*(r%2))
            else:
                data=b''.join(raw[(mi*16+r)*stride+ki*512*f['stored_bits']//8:
                    (mi*16+r)*stride+(ki*512+k)*f['stored_bits']//8] for r in range(rows))
                banks=mf.pack_weights(data,fmt,rows,k)
                for b,bank in enumerate(banks):
                    for group in range(f['bank_bytes']):
                        dst=tile+b*bank_span+group*k*4
                        blob[dst:dst+k*4]=bank[group*2048:group*2048+k*4]
    blob[g['scale_offset']:]=scales
    result=bytes(blob)
    return result,hashlib.sha256(result).hexdigest()


def parse(blob,digest):
    if len(blob)<HEADER or hashlib.sha256(blob).hexdigest()!=digest:raise ValueError('image digest/short header')
    magic,version,size=struct.unpack_from('<8sHH',blob)
    if (magic,version,size)!=(MAGIC,1,HEADER) or any(blob[88:128]):raise ValueError('header/version/reserved')
    values=dict(zip(KEYS,struct.unpack_from('<9I',blob,12)))
    names={f['id']:name for name,f in mf.FORMATS.items()}
    if values['fmt'] not in names:raise ValueError('format ID')
    g=geometry(names[values['fmt']],values['encoding'],values['m'],values['n'])
    if any(values[k]!=g[k] for k in KEYS):raise ValueError('header geometry')
    if struct.unpack_from('<QQIIQQ',blob,48)!=(g['payload'],g['scale_offset'],g['scale_stride'],g['scale_rows'],g['scale_bytes'],g['image_bytes']):raise ValueError('header extents/scale ownership')
    if len(blob)!=g['image_bytes'] or any(s==255 for s in blob[g['scale_offset']:]):raise ValueError('image extent/scale255')
    return g


def restore(blob,digest):
    g=parse(blob,digest);fmt=g['source_format'];f=mf.FORMATS[fmt]
    raw=bytearray(g['m']*g['n']*f['stored_bits']//8);inverse={v:i for i,v in enumerate(FP4_TO_FP8)}
    stride=g['n']*f['stored_bits']//8
    for r in range(g['m']):
        for j in range(g['n']):
            tile,bank_span=tile_position(g,r//16,j//512);rr=r%16;kk=j%512
            valid=min(512,g['n']-(j//512)*512)
            if g['encoding']==COMPACT4:
                src=blob[tile+(rr//4)*bank_span+kk*2+(rr%4)//2];code=(src>>(4*(rr%2)))&15
            else:
                b,o=mf.location(rr,kk,f['bank_bytes']);src=tile+b*bank_span+(o//2048)*valid*4+o%2048
                v=blob[src:src+f['bank_bytes']]
                if fmt=='fp4':code=inverse[v[0]]
                else:raw[r*stride+j*f['bank_bytes']:r*stride+(j+1)*f['bank_bytes']]=v;continue
            raw[r*stride+j//2]|=code<<(4*(j%2))
    return bytes(raw),blob[g['scale_offset']:]


def copy_plan(blob,digest,mi,ki,base=BASE):
    g=parse(blob,digest)
    if not 0<=mi<g['m_tiles'] or not 0<=ki<g['k_tiles']:raise ValueError('tile index')
    valid=min(512,g['n']-ki*512);rows=min(16,g['m']-mi*16)
    tile,bank_span=tile_position(g,mi,ki);tile+=base;spans=[]
    groups=1 if g['encoding']==COMPACT4 else mf.FORMATS[g['source_format']]['bank_bytes']
    wordbytes=2 if g['encoding']==COMPACT4 else 4
    for b in range(4):
        for group in range(groups):
            spans.append(dict(src=tile+b*bank_span+group*valid*4,
                dst=BANKS[b]+group*2048,length=valid*wordbytes,role='bank'))
    # Canonical source scale plane retains full-K stride and source ownership.
    scale_rows=rows if g['source_format']=='fp4' else 1 if g['source_format']=='fp8' else 0
    for r in range(scale_rows):
        owner=mi*16+r if g['source_format']=='fp4' else (mi*16)//32
        spans.append(dict(src=base+g['scale_offset']+owner*g['scale_stride']+ki*16,
            dst=SCALE+r*16,length=valid//32,role='wscale'))
    merged=[]
    for s in spans:
        if merged and merged[-1]['role']==s['role'] and merged[-1]['src']+merged[-1]['length']==s['src'] and merged[-1]['dst']+merged[-1]['length']==s['dst']:
            merged[-1]['length']+=s['length']
        else:merged.append(dict(s))
    return g,merged


def expand_compact(memory,valid):
    """CPU candidate decode step, explicitly NOT an R0 opcode.

    Read the packed byte before overwriting its expanded destination. Backward
    order makes source/destination overlap safe without a second raw buffer.
    """
    for bank in BANKS:
        for i in range(valid*2-1,-1,-1):
            packed=memory.read(bank+i,1)[0]
            memory.write(bank+2*i,bytes((FP4_TO_FP8[packed&15],FP4_TO_FP8[packed>>4])))


class Loader:
    def __init__(self,blob,digest):
        self.g=parse(blob,digest);self.blob=blob;self.digest=digest;self.state='IDLE';self.next_tag=1
        regions=[abi.Region('image',BASE,len(blob),write=False),abi.Region('local_bank_windows',LOCAL,524288,kind='shared')]
        self.memory=abi.Memory(regions);self.memory.data.update((BASE+i,v) for i,v in enumerate(blob))
        self.control=abi.ControlModel(self.memory,credits=1,latency=2);self.commands=[]
    def load(self,mi,ki,fault_command=None):
        if self.state!='IDLE':raise ValueError('bank ownership/reuse')
        g,spans=copy_plan(self.blob,self.digest,mi,ki);self.state='LOADING'
        for ci,s in enumerate(spans):
            tag=self.next_tag
            d=dict(opcode=abi.DMA_COPY,epoch=1,tag=tag,wait_tag=tag-1,
                src0=s['src'],dst=s['dst'],byte_length=s['length'])
            abi.validate(d,self.memory.regions)
            if not self.control.submit(abi.encode(d)):raise ValueError('command not accepted')
            self.commands.append(d);self.next_tag+=1
            for tick in range(100000):
                self.control.step(request_ready=tick%5!=0,response_ready=tick%7!=0,
                    fault_response=0 if ci==fault_command else None)
                if self.control.cq:break
            else:raise AssertionError('bounded COPY progress')
            c=self.control.consume(1,tag)
            if c['status']!='OK' or not c['dst_valid'] or c['bytes_done']!=s['length']:
                self.state='FAILED';return False
        self.valid=min(512,g['n']-ki*512);self.valid_rows=min(16,g['m']-mi*16);self.mi=mi;self.ki=ki
        self.state='DECODE_REQUIRED' if g['encoding']==COMPACT4 else 'READY'
        return True
    def decode(self):
        if self.state!='DECODE_REQUIRED':raise ValueError('decode ownership')
        expand_compact(self.memory,self.valid);self.state='READY'
    def retire(self,compute_done):
        if self.state!='READY' or compute_done is not True:raise ValueError('compute owner not released')
        self.state='IDLE'


def budget(row,encoding):
    fmt='router' if row['operator']=='router' else row['reference_weight_dtype']
    g=geometry(fmt,encoding,row['m'],row['n']);f=mf.FORMATS[fmt];calls=row['calls_per_decode']
    wirebits=4 if encoding==COMPACT4 else f['bank_bytes']*8
    payload_load=g['m_tiles']*16*row['n']*wirebits//8
    scale_load=(row['m'] if fmt=='fp4' else g['m_tiles'] if fmt=='fp8' else 0)*(row['n']//32)
    decode=transform=0
    if encoding==COMPACT4:
        decode=g['m_tiles']*16*row['n'];transform=decode*3//2
    return dict(operator=row['operator'],format=fmt,encoding=encoding,m=row['m'],k=row['n'],calls=calls,
        image_bytes=g['image_bytes'],original_stored_bytes=row['resident_weight_bytes']//row['stored_copies'],
        load_per_call=payload_load+scale_load,weight_scale_load_per_call=scale_load,
        load_per_token=(payload_load+scale_load)*calls,
        local_transform_bytes_per_token=transform*calls,decode_elements_per_token=decode*calls,
        m_padding_included=True,k_padding_stored=False,header_transfer_per_tile=False)


def phase_plan(group):
    base,slots,events=bm.plan('qo_logits_external',group,16,1,1,True)
    weight=[s for s in slots if s['name'] in ('weight_fp8','weight_bf16','weight_fp32')];mask=0
    for s in weight:mask|=s['mask']
    keep=[dict(s) for s in slots if s['name']!='weight_fp4_raw']
    cursor=mf.align(base['shared_address_span_bytes'])
    for name,size in [('matrix_input_tile',2048),('matrix_output_tile',64),('matrix_weight_scales',256)]:
        keep.append(dict(name=name,bytes=size,pool='shared',mask=mask,offset=cursor,role='prepacked serial matrix proposal'));cursor=mf.align(cursor+size)
    bm.validate(keep)
    return dict(group=group,append_bytes=cursor+base['private_reserved_bytes'],
        e58_append_bytes=base['provisioned_combined_bytes']+34880,
        saved_raw_sram_bytes=32512,fits_selected_512k=cursor+base['private_reserved_bytes']<=524288,
        physical_verified=False)
