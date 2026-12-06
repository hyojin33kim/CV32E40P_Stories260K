#!/usr/bin/env python3
"""Measure synthetic tiles/row access on unchanged chip_axi_ddr_top RTL.

Not a DeepSeek inference benchmark. FP32 and existing W8 are measured; FP8,
FP4, mixed-precision MAC, arbitrary-index DMA and expert caches are absent.
Build the simulator separately using build_sim.sh, with default 1 MiB DDR and
1 MiB SRAM. Only the first 256 KiB of SRAM is loaded/dumped by the host harness;
the test linker and buffers fit there. All artifacts go to a scratch directory.
"""
import argparse
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import random
import re
import shlex
import struct
import subprocess
import time

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
X, Y, SC, IDX, CFG, RES, PACK = 0x120000, 0x121000, 0x0f0000, 0x123000, 0x12ff80, 0x12ff00, 0x100000
BASE, WIN, SRAM, MARK, SENTINEL = 0x10000, 0x100000, 0x40000, 0x600d600d, 0xdeadbeef
P2 = False


def configure_layout(p2):
    global X,Y,SC,IDX,CFG,RES,PACK,WIN,SRAM,P2
    P2 = p2
    X,Y,SC,IDX,CFG,RES,PACK = ((0x210100,0x211000,0x0f0000,0x212000,0x213080,0x213000,0x200000)
                              if p2 else (0x120000,0x121000,0x0f0000,0x123000,0x12ff80,0x12ff00,0x100000))
    WIN,SRAM = (0x200000,0x20000) if p2 else (0x100000,0x40000)


def verified_build_parameters(sim,p2):
    path=sim.parent/'Vchip_axi_ddr_top__verFiles.dat'
    line=next((s for s in path.read_text().splitlines() if s.startswith('C ')),None)
    if line is None:
        raise ValueError('missing Verilator command record')
    cmd=shlex.split(shlex.split(line[2:])[0])
    params={s[2:].split('=',1)[0]:s.split('=',1)[1] for s in cmd if s.startswith('-G') and '=' in s}
    expected=dict(ACC_LANES='4',VFU_LANES='4',ACC_RUN='8',ACC_FDEPTH='256',CPU_FPU_LAT='4',ACC_FPU_LAT='4',
                  VFU_FPU_LAT='4',SRAM_RLAT='1',SRAM_RLAT_B='2',SRAM_AREG='0',AXI_MAXB='16',AXI_WT='3',AXI_CRED='48',
                  DDR_WIN=str(WIN),SRAM_LINES=str(8192 if p2 else 65536))
    if params!=expected:
        raise ValueError('simulator build parameters do not match the selected layout/D2 baseline')
    return params


def p2_cases():
    result=[c for c in cases() if c['name'] in ('gather_strided_contiguous','gather_per_row_scattered','engram_cpu_scattered','tile_w8_64x512')]
    for d in (64,65):
        for size in (1,4,16,32):
            result.append(dict(name=f'gather_pack{size}_{d}',kind=4,fmt=0,n=512,d=d,pattern='scattered',pack_rows=size))
    return result


def cases():
    result = []
    for n, d in [(128,64),(512,16),(512,64),(512,256)]:
        for fmt in (0,1):
            result.append(dict(name=f'tile_{"w8" if fmt else "f32"}_{d}x{n}',kind=0,fmt=fmt,n=n,d=d,pattern='contiguous'))
    for pattern in ('contiguous','stride4','scattered'):
        for kind, label in ((0,'strided'),(1,'per_row'),(2,'cpu_pack')):
            if kind == 0 and pattern == 'scattered':
                continue  # existing GEMV cannot accept arbitrary row indices
            result.append(dict(name=f'gather_{label}_{pattern}',kind=kind,fmt=0,n=512,d=64,pattern=pattern))
    for pattern in ('contiguous','scattered'):
        result.append(dict(name=f'engram_cpu_{pattern}',kind=3,fmt=0,n=66,d=48,pattern=pattern))
    return result


def load_elf(path):
    elf = path.read_bytes()
    if elf[:6] != b'\x7fELF\x01\x01':
        raise ValueError('expected ELF32 little endian')
    mem = bytearray(0x1020000)
    off = struct.unpack_from('<I',elf,28)[0]
    size, count = struct.unpack_from('<HH',elf,42)
    for i in range(count):
        typ, pos, va, pa, fs, ms, flags, align = struct.unpack_from('<8I',elf,off+i*size)
        if typ == 1:
            if pa+ms > len(mem):
                raise ValueError('ELF outside image')
            mem[pa:pa+fs] = elf[pos:pos+fs]
    return mem


def compile_firmware(out, mutation):
    flags = '-O2 -ffp-contract=off'
    if mutation:
        flags += ' -DMUTATE_'+mutation.upper()
    if P2:
        flags += ' -DPROFILE_P2'
    env = dict(os.environ,SRC='prof/deepseek_tiles.c',OUT=str(out/'fw'),CFLAGS_EXTRA=flags,
               LDS='prof/deepseek_tiles_p2.ld' if P2 else 'prof/deepseek_tiles.ld')
    r = subprocess.run([str(ROOT/'build.sh')],cwd=ROOT,env=env,capture_output=True,text=True,timeout=60)
    if r.returncode:
        raise RuntimeError('firmware build failed: '+r.stderr[-1000:])
    return load_elf(out/'fw.elf')


def make_image(base_image, c):
    mem = bytearray(base_image)
    n, d, kind, fmt = (c[k] for k in ('n','d','kind','fmt'))
    corpus = 512 if kind==3 else (256 if c['name'].startswith('gather') else d)
    if c['pattern']=='contiguous':
        indices = list(range(d))
    elif c['pattern']=='stride4':
        indices = [4*i for i in range(d)]
    else:
        indices = sorted(random.Random(17).sample(range(corpus),d))
    rr = np.arange(corpus,dtype=np.int64)[:,None]
    jj = np.arange(n,dtype=np.int64)[None,:]
    if kind==3:
        source = ((rr*104729 + jj*8191 + 0x1234567)&0xffffffff).astype('<u4')
        expected = source[indices].tobytes()
        payload = source.tobytes()
        stride = n*4
    else:
        w = ((rr*31 + jj*17 + rr*jj%23)%255-127).astype(np.int64)
        xi = (np.arange(n,dtype=np.int64)*7+3)%16-8
        expected = ((w[indices]*xi).sum(axis=1).astype(np.float32)/np.float32(512)).astype('<f4').tobytes()
        mem[X:X+4*n] = (xi.astype(np.float32)/np.float32(16)).astype('<f4').tobytes()
        mem[SC:SC+4*d] = np.full(d,1/32,dtype='<f4').tobytes()
        if fmt:
            stride = (n+15)//16*16
            stored = np.zeros((corpus,stride),dtype=np.int8)
            stored[:,:n] = w.astype(np.int8)
            payload = stored.tobytes()
        else:
            stride = n*4
            payload = (w.astype(np.float32)/np.float32(32)).astype('<f4').tobytes()
    packed_rows=c.get('pack_rows',d)
    if kind==4 and (not P2 or not 1<=packed_rows<=32):
        raise ValueError('chunk packing requires P2 layout and 1..32 rows')
    if BASE+len(payload)>WIN or (kind>=2 and PACK+4*n*packed_rows+(32 if kind==4 else 0)>X):
        raise ValueError('test buffers overlap or exceed DDR')
    mem[BASE:BASE+len(payload)] = payload
    mem[IDX:IDX+4*d] = struct.pack('<'+'I'*d,*indices)
    for i in range(d+8):
        struct.pack_into('<I',mem,Y+4*i,SENTINEL)
    # Engram copy destination has its own guard after all row words.
    if kind==3:
        mem[PACK+len(expected):PACK+len(expected)+32] = struct.pack('<8I',*([SENTINEL]*8))
    if kind==4:
        mem[PACK+4*n*packed_rows:PACK+4*n*packed_rows+32] = struct.pack('<8I',*([SENTINEL]*8))
    direct_stride = stride*(4 if c['pattern']=='stride4' and kind==0 else 1)
    struct.pack_into('<6I',mem,CFG,kind,fmt,n,d,BASE,direct_stride)
    struct.pack_into('<I',mem,CFG+24,c.get('pack_rows',0))
    return mem, expected


def evaluate(c, dump, stdout, returncode):
    if returncode or len(dump)<WIN+SRAM:
        raise ValueError('simulator failed or short dump')
    mark, total, packed, engine, calls, errors = struct.unpack_from('<6I',dump,RES)
    if mark!=MARK or errors:
        raise ValueError('missing completion marker or accelerator error')
    _, expected = make_image(bytearray(0x1020000),c)
    begin = PACK if c['kind']==3 else Y
    if dump[begin:begin+len(expected)] != expected:
        raise ValueError('output bytes differ from independent integer/dyadic reference')
    guard = PACK+len(expected) if c['kind']==3 else Y+4*c['d']
    if dump[guard:guard+32] != struct.pack('<8I',*([SENTINEL]*8)):
        raise ValueError('output sentinel overwritten')
    if c['kind']==4:
        guard=PACK+4*c['n']*c['pack_rows']
        if dump[guard:guard+32] != struct.pack('<8I',*([SENTINEL]*8)):
            raise ValueError('packing sentinel overwritten')
    counters = {}
    for line in stdout.splitlines():
        if line.startswith(('DONE ','PERF ','DRAM ')):
            for key,value in re.findall(r'(\w+)=(0x[0-9a-fA-F]+|\d+(?:\.\d+)?)',line):
                counters[key] = float(value) if '.' in value else int(value,16 if value.startswith('0x') else 10)
    required = ('cycles','status','bursts','lines','ar','r_beats','bad','wr_bad','gemv_busy','acc_stall','acc_rd_lines','tq_full','eq_max')
    if any(k not in counters for k in required):
        raise ValueError('missing simulator counter output')
    if counters['status']!=1 or counters['bad'] or counters['wr_bad']:
        raise ValueError('AXI/DONE status error')
    n,d,kind = c['n'],c['d'],c['kind']
    expected_lines = (n*d//(16 if c['fmt'] else 4) + ((d+3)//4 if c['fmt'] else 0)) if kind in (0,1) else 0
    expected_beats = expected_lines if kind in (0,1) else n*d
    if counters['lines']!=expected_lines or counters['r_beats']!=expected_beats:
        raise ValueError(f'transfer counts differ: lines={counters["lines"]}/{expected_lines}, beats={counters["r_beats"]}/{expected_beats}')
    expected_calls = (d+c['pack_rows']-1)//c['pack_rows'] if kind==4 else (0 if kind==3 else (d if kind==1 else 1))
    if calls!=expected_calls or counters['gemv_busy']!=engine:
        raise ValueError('command/busy accounting differs')
    mac = 0 if kind==3 else n*d
    useful = n*d*(1 if c['fmt'] else 4)
    details=dict(c);details.setdefault('pack_rows',0)
    return dict(**details,firmware_cycles=total,pack_cycles=packed,engine_cycles=engine,calls=calls,
                mac=mac,useful_weight_or_copy_bytes=useful,scale_bytes=4*d if c['fmt'] else 0,axi_read_bytes=counters['r_beats']*16,
                engine_mac_per_cycle=mac/engine if engine else 0,
                end_to_end_mac_per_cycle=mac/total if mac else 0,
                **counters)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--sim',type=Path,required=True)
    p.add_argument('--out',type=Path,required=True)
    p.add_argument('--mutation',choices=('address','length','sentinel','pack'))
    p.add_argument('--p2',action='store_true',help='DDR 2 MiB / SRAM 128 KiB; chunk packing sweep')
    p.add_argument('--case',help='run one named case')
    p.add_argument('--smoke',action='store_true',help='one tile and one gather, one DDR condition')
    args=p.parse_args()
    configure_layout(args.p2)
    out=args.out.resolve();out.mkdir(parents=True,exist_ok=True)
    for name in ('results.json','results.csv','metadata.json'):
        (out/name).unlink(missing_ok=True)
    sim=args.sim.resolve()
    if not sim.is_file():
        p.error('simulator does not exist; build it first')
    try:
        parameters=verified_build_parameters(sim,args.p2)
    except (OSError,ValueError) as e:
        p.error(str(e))
    (out/'runner.pid').write_text(str(os.getpid())+'\n')
    source_names=['prof/deepseek_tiles.py','prof/deepseek_tiles.c','prof/deepseek_tiles.ld','acc/gemv_acc.sv',
                  'prof/deepseek_tiles_p2.ld','acc/chip_axi_ddr_top.sv','sim_axi_ddr.cpp']
    metadata=dict(start=datetime.datetime.now(datetime.timezone.utc).isoformat(),completed=False,
        git_head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        simulator_sha256=hashlib.sha256(sim.read_bytes()).hexdigest(),
        sources_sha256={n:hashlib.sha256((ROOT/n).read_bytes()).hexdigest() for n in source_names},
        synthetic=True,mutation=args.mutation,
        verified_build_parameters=parameters,layout='p2-128k' if args.p2 else 'legacy-1m',
        simulator_config='D2, 4 MAC lanes, FPU latency 4, RUN 8, CRED 48, MAXB 16',
        ddr_model='fixed latency/bandwidth, OUT 8, ROWBANK disabled')
    (out/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    base=compile_firmware(out,args.mutation)
    selected=p2_cases() if args.p2 else cases()
    if args.case:
        selected=[c for c in selected if c['name']==args.case]
        if not selected:p.error('unknown case')
    if args.smoke:
        selected=[c for c in selected if c['name'] in ('tile_f32_64x128','gather_per_row_scattered')]
    if not selected:
        p.error('case/smoke selection is empty')
    conditions=[(40,12.8)] if args.case or args.smoke else ([(40,12.8),(80,12.8)] if args.p2 else [(40,12.8),(80,12.8),(40,4.0)])
    results=[]
    start=time.monotonic()
    for lat,bw in conditions:
        for c in selected:
            image,expected=make_image(base,c)
            (out/'image.bin').write_bytes(image)
            dump=out/'dump.bin'
            dump.unlink(missing_ok=True)  # never accept a stale dump after timeout
            env=dict(os.environ,SIM_WIN=hex(WIN),SIM_SRAM=hex(SRAM),SIM_DDR_LAT=str(lat),SIM_DDR_BW=str(bw),SIM_DDR_OUT='8',SIM_ROWBANK='0')
            r=subprocess.run([str(sim),str(out/'image.bin'),str(dump),'10000000'],cwd=ROOT,env=env,capture_output=True,text=True,timeout=180)
            label=f'{c["name"]}_lat{lat}_bw{bw}'
            (out/(label+'.log')).write_text(r.stdout+r.stderr)
            try:
                row=evaluate(c,dump.read_bytes() if dump.exists() else b'',r.stdout,r.returncode)
            except ValueError as e:
                metadata.update(failed_case=label,failure=str(e))
                (out/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
                print(f'FAIL {label}: {e}',flush=True)
                return 1
            row.update(ddr_latency=lat,ddr_bw=bw)
            results.append(row)
            print(f'PASS {label} fw={row["firmware_cycles"]} busy={row["engine_cycles"]} pack={row["pack_cycles"]} '
                  f'AXI_B={row["axi_read_bytes"]} MAC/cycle={row["engine_mac_per_cycle"]:.4f}',flush=True)
            # Save after each case so a stopped sweep has an explicit partial result.
            (out/'results.json').write_text(json.dumps(results,indent=2)+'\n')
    with (out/'results.csv').open('w',newline='') as f:
        writer=csv.DictWriter(f,fieldnames=list(results[0]),lineterminator='\n')
        writer.writeheader();writer.writerows(results)
    metadata.update(completed=True,cases=len(results),elapsed_seconds=time.monotonic()-start)
    (out/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    print(f'COMPLETE {len(results)} cases; elapsed {time.monotonic()-start:.1f}s; synthetic unchanged-RTL simulation only',flush=True)
    return 0


if __name__=='__main__':
    raise SystemExit(main())
