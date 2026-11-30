#!/usr/bin/env python3
"""P2 (docs/DDR_ARCH_PLAN.md): Stories260K on the DDR layout. The weights AND the KV cache live in the 2 MiB DDR window (KV head-major, written by CPU
stores through axi_ext_wr), the SRAM is 128 KiB (scratch, control, stack). One decoding step at context 1, 128 and 512, compared bit for bit with the
committed result of the on-chip layout (prof/chip_full_opta_d2/dump_<t>.bin: logits and the whole KV cache, which is converted back to the old layout).
usage: acc/tb_p2/run_p2.py [ctx ...]     env: TEST_SIM (default obj_axi_ddr_p2/Vchip_axi_ddr_top), P2_OUT, P2_REF (directory with the on-chip dump_<t>.bin), P2_LOGITS=1 (-DLOGITS_DDR), SIM_DDR_LAT, SIM_DDR_WLAT, TEST_MAXCYC
build the simulator first:  MDIR=obj_axi_ddr_p2 DDR_WIN=2097152 SRAM_LINES=8192 TOP=chip_axi_ddr_top ./build_sim.sh"""
import os, re, struct, subprocess, sys
from pathlib import Path

W = Path(__file__).resolve().parent.parent.parent
O = Path(os.environ.get('P2_OUT', W / '.scratch' / 'p2')); O.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get('TEST_SIM', str(W / 'obj_axi_ddr_p2/Vchip_axi_ddr_top'))
REF = Path(os.environ.get('P2_REF', W / 'prof' / 'chip_full_opta_d2'))   # dump_<t>.bin of the on-chip layout (git-ignored; reproduce.sh makes them in repro/prof)
FLAGS = '-O2 -funroll-loops -DUSE_ACC -DUSE_ACC_ATTN -DUSE_ACC_VFU -DUSE_ACC_MM -DUSE_ACC_VFU_DIV -DRMS_SRAM -DEMB_WORDS -DOPTA -DKV_DDR -DSB=0x200000 ' + ('-DLOGITS_DDR ' if os.environ.get('P2_LOGITS') else '') + os.environ.get('P2_EXTRA', '')
SB, WIN, SRAM = 0x200000, 0x200000, 0x20000
SEQ, KVD, HS, NKV, NL = 512, 32, 8, 4, 5            # Stories260K: seq_len, kv_dim, head_size, kv heads, layers
ctxs = [int(a) for a in sys.argv[1:]] or [1, 128, 512]

# 1. firmware for the DDR layout
sh = lambda *a, **k: subprocess.run(a, cwd=W, check=True, capture_output=True, **k)
sh('env', 'SRC=gen/firmware_gen.c', f'OUT={O}/fw', f'CFLAGS_EXTRA={FLAGS}', 'LDS=link_ddr.ld', str(W / 'build.sh'))
# the weights and the RoPE table come from image.py (same bytes as the old layout)
sh('python3', str(W / 'image.py'), str(W / 'prof/chip_full_opta_d2/fw.elf'), str(O / 'old_image.bin'))
old = (O / 'old_image.bin').read_bytes()
elf = (O / 'fw.elf').read_bytes()

def base_image():
    m = bytearray(0x1020000)
    m[0:0x100000] = old[0:0x100000]                                  # weights (fp32, 1 MiB window)
    m[SB + 0x10000:SB + 0x14000] = old[0x1b0000:0x1b4000]            # RoPE table
    m[WIN + SRAM - 0x1000:WIN + SRAM] = bytes([0xa5]) * 4096         # stack canary, as image.py
    phoff = struct.unpack_from('<I', elf, 28)[0]; sz, num = struct.unpack_from('<HH', elf, 42)
    for i in range(num):
        typ, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', elf, phoff + i * sz)
        if typ == 1: m[pa:pa + fs] = elf[off:off + fs]
    return m

def to_headmajor(blk):          # one 64 KiB block [pos][kv_dim] -> [kv head][pos][head_size]
    out = bytearray(len(blk))
    for g in range(NKV):
        for pos in range(SEQ):
            src = (pos * KVD + g * HS) * 4; dst = ((g * SEQ + pos) * HS) * 4
            out[dst:dst + HS * 4] = blk[src:src + HS * 4]
    return bytes(out)

def to_old(blk):                # inverse
    out = bytearray(len(blk))
    for g in range(NKV):
        for pos in range(SEQ):
            dst = (pos * KVD + g * HS) * 4; src = ((g * SEQ + pos) * HS) * 4
            out[dst:dst + HS * 4] = blk[src:src + HS * 4]
    return bytes(out)

base = base_image()
ok_all = True
for t in ctxs:
    m = bytearray(base)
    kv = (W / f'kv_{t}.bin').read_bytes()                            # host-injected KV for context t, old layout [layer][K|V][pos][kv_dim]
    for l in range(NL):
        for j in range(2):
            blk = kv[j * 327680 + l * 65536: j * 327680 + (l + 1) * 65536]
            a = 0x100000 + l * 0x20000 + j * 0x10000
            m[a:a + 0x10000] = to_headmajor(blk)
    struct.pack_into('<I', m, SB + 0xe000, 1)                        # prompt token 1
    struct.pack_into('<III', m, SB + 0xfff0, 1, 1, t - 1)            # n_prompt, n_steps, first position
    img, dump = O / f'image_{t}.bin', O / f'dump_{t}.bin'; img.write_bytes(m)
    env = dict(os.environ, SIM_WIN=hex(WIN), SIM_SRAM=hex(SRAM))
    r = subprocess.run([SIM, str(img), str(dump), os.environ.get('TEST_MAXCYC', '30000000')], capture_output=True, text=True, env=env)
    if not dump.exists(): print(f'ctx {t}: FAIL (no dump; simulator stopped)'); print(r.stdout[-300:], r.stderr[-300:]); ok_all = False; continue
    d = dump.read_bytes(); ref = (REF / f'dump_{t}.bin').read_bytes()
    lo = 0x1a0000 if os.environ.get('P2_LOGITS') else SB + 0x4a00      # P2_LOGITS=1: logits are stored to the DDR array by the chunked classifier (-DLOGITS_DDR)
    logits_ok = d[lo:lo + 0x800] == ref[0x1a4a00:0x1a5200]
    kv_bad = 0
    for l in range(NL):
        for j in range(2):
            a = 0x100000 + l * 0x20000 + j * 0x10000
            if to_old(d[a:a + 0x10000]) != ref[a:a + 0x10000]: kv_bad += 1
    cy = re.search(r'DONE cycles=(\d+)', r.stdout); wr = re.search(r'wr_axi=(\d+) wr_bad=(\d+)', r.stdout)
    bl = re.search(r'bursts=(\d+) lines=(\d+)', r.stdout)
    fwc = struct.unpack_from('<I', d, SB + 0xd000 + 4 * (t - 1))[0]
    ok = logits_ok and kv_bad == 0 and wr and int(wr.group(2)) == 0 and cy
    ok_all &= bool(ok)
    print(f"ctx {t:3d}: logits {'equal' if logits_ok else 'DIFFERENT'}, KV blocks differing {kv_bad}/10, firmware step cycles {fwc:,}, run cycles {cy.group(1) if cy else '?'}, "
          f"AXI writes {wr.group(1) if wr else '?'} (bad {wr.group(2) if wr else '?'}), AXI read bursts {bl.group(1) if bl else '?'} lines {bl.group(2) if bl else '?'} -> {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok_all else 1)
