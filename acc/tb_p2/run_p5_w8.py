#!/usr/bin/env python3
"""P5: the int8 (W8) classifier in chunks with the logits kept in DDR (-DLOGITS_DDR) against the same firmware with one big classifier call and the logits in SRAM,
both on the DDR layout (weights and KV cache in the DDR window). Same image, same host-injected KV; the logits must be bit-identical and the greedy token equal.
usage: acc/tb_p2/run_p5_w8.py [ctx ...]   (simulator as in run_p2.py)    env: TEST_SIM, P5_OUT, SIM_DDR_LAT, SIM_DDR_WLAT, P5_EXTRA"""
import os, re, struct, subprocess, sys
from pathlib import Path
W = Path(__file__).resolve().parent.parent.parent
O = Path(os.environ.get('P5_OUT', W / '.scratch' / 'p5w8')); O.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get('TEST_SIM', str(W / 'obj_axi_ddr_p2/Vchip_axi_ddr_top'))
BASE = '-O2 -funroll-loops -DUSE_ACC -DUSE_ACC_ATTN -DUSE_ACC_VFU -DUSE_ACC_MM -DUSE_ACC_VFU_DIV -DRMS_SRAM -DEMB_WORDS -DOPTA -DW8 -DKV_DDR -DSB=0x200000 ' + os.environ.get('P5_EXTRA', '')
SB, WIN, SRAM = 0x200000, 0x200000, 0x20000
SEQ, KVD, HS, NKV, NL = 512, 32, 8, 4, 5
ctxs = [int(a) for a in sys.argv[1:]] or [1, 128]
sh = lambda *a, **k: subprocess.run(a, cwd=W, check=True, capture_output=True, **k)
sh('python3', str(W / 'image.py'), str(W / 'prof/chip_full_opta_d2/fw.elf'), str(O / 'old_image.bin'))
sh('python3', str(W / 'w8' / 'quantize.py'), 'pack', str(O / 'old_image.bin'))
old = (O / 'old_image.bin').read_bytes()

def to_headmajor(blk):
    out = bytearray(len(blk))
    for g in range(NKV):
        for pos in range(SEQ):
            src = (pos * KVD + g * HS) * 4; dst = ((g * SEQ + pos) * HS) * 4
            out[dst:dst + HS * 4] = blk[src:src + HS * 4]
    return bytes(out)

def build(tag, extra):
    d = O / tag; d.mkdir(exist_ok=True)
    sh('env', 'SRC=gen/firmware_gen.c', f'OUT={d}/fw', f'CFLAGS_EXTRA={BASE} {extra}', 'LDS=link_ddr.ld', str(W / 'build.sh'))
    return (d / 'fw.elf').read_bytes()

def image(elf, t):
    m = bytearray(0x1020000)
    m[0:0x100000] = old[0:0x100000]
    m[SB + 0x10000:SB + 0x14000] = old[0x1b0000:0x1b4000]
    m[WIN + SRAM - 0x1000:WIN + SRAM] = bytes([0xa5]) * 4096
    phoff = struct.unpack_from('<I', elf, 28)[0]; sz, num = struct.unpack_from('<HH', elf, 42)
    for i in range(num):
        typ, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', elf, phoff + i * sz)
        if typ == 1: m[pa:pa + fs] = elf[off:off + fs]
    kv = (W / f'kv_{t}.bin').read_bytes()
    for l in range(NL):
        for j in range(2):
            m[0x100000 + l * 0x20000 + j * 0x10000:0x100000 + l * 0x20000 + (j + 1) * 0x10000] = to_headmajor(kv[j * 327680 + l * 65536:j * 327680 + (l + 1) * 65536])
    struct.pack_into('<I', m, SB + 0xe000, 1); struct.pack_into('<III', m, SB + 0xfff0, 1, 1, t - 1)
    return m

def run(elf, t, tag):
    img, dump = O / f'{tag}_{t}.img', O / f'{tag}_{t}.dump'; img.write_bytes(image(elf, t))
    env = dict(os.environ, SIM_WIN=hex(WIN), SIM_SRAM=hex(SRAM))
    r = subprocess.run([SIM, str(img), str(dump), os.environ.get('TEST_MAXCYC', '60000000')], capture_output=True, text=True, env=env)
    if not dump.exists(): return None, None, None
    d = dump.read_bytes(); cy = struct.unpack_from('<I', d, SB + 0xd000 + 4 * (t - 1))[0]
    return d, cy, re.search(r'wr_axi=(\d+) wr_bad=(\d+)', r.stdout)

elf_a = build('plain', ''); elf_b = build('chunk', '-DLOGITS_DDR')
ok_all = True
for t in ctxs:
    a, ca, _ = run(elf_a, t, 'plain'); b, cb, wr = run(elf_b, t, 'chunk')
    if a is None or b is None: print(f'ctx {t}: FAIL (no dump)'); ok_all = False; continue
    la = a[SB + 0x4a00:SB + 0x5200]; lb = b[0x1a0000:0x1a0800]
    tok_a = struct.unpack_from('<I', a, SB + 0xe800 + 4 * (t - 1))[0]; tok_b = struct.unpack_from('<I', b, SB + 0xe800 + 4 * (t - 1))[0]
    nz = any(la)
    ok = la == lb and nz and tok_a == tok_b and wr and int(wr.group(2)) == 0
    ok_all &= bool(ok)
    print(f"ctx {t:3d}: W8 logits {'equal' if la == lb else 'DIFFERENT'} (nonzero {nz}), token {tok_a} vs {tok_b}, step cycles {ca:,} -> {cb:,} ({100 * (cb - ca) / ca:+.1f} %) -> {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok_all else 1)
