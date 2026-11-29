#!/usr/bin/env python3
"""P1 system test (docs/DDR_ARCH_PLAN.md): CPU stores into the DDR window, the accelerator reads the rows at once. Runs the board-flow simulator
obj_axi_ddr/Vchip_axi_ddr_top (DDR model with a write channel; a write becomes visible only when B is delivered).
usage: acc/tb_kvwr/run_test.py          env: TEST_SIM (default obj_axi_ddr/Vchip_axi_ddr_top), TEST_MAXCYC (default 3000000), SIM_DDR_LAT, SIM_DDR_WLAT
PASS = no mismatching word in QK, AV and the CPU read-back, no error bit, finished."""
import os, re, struct, subprocess, sys
from pathlib import Path
W = Path(__file__).resolve().parent.parent.parent
O = Path(os.environ.get('TEST_OUT', W / '.scratch' / 'kvwr')); O.mkdir(parents=True, exist_ok=True)
SIM = os.environ.get('TEST_SIM', str(W / 'obj_axi_ddr/Vchip_axi_ddr_top'))
subprocess.run(['env', 'SRC=acc/tb_kvwr/test_kvwr.c', f'OUT={O}/test_kvwr', 'CFLAGS_EXTRA=-O2', str(W / 'build.sh')], cwd=W, check=True, capture_output=True)
elf = (O / 'test_kvwr.elf').read_bytes()
phoff = struct.unpack_from('<I', elf, 28)[0]; sz, num = struct.unpack_from('<HH', elf, 42)
base = bytearray(0x1020000)
for i in range(num):
    typ, off, va, pa, fs, ms, fl, al = struct.unpack_from('<8I', elf, phoff + i * sz)
    if typ == 1: base[pa:pa + fs] = elf[off:off + fs]
os.environ.setdefault('SIM_DDR_WLAT', '300')   # slow write completion: the stores are still in flight when the accelerator starts reading
img, dump = O / 'img.bin', O / 'dump.bin'; img.write_bytes(base)
r = subprocess.run([SIM, str(img), str(dump), os.environ.get('TEST_MAXCYC', '3000000')], capture_output=True, text=True)
if not dump.exists(): print('FAIL: no dump (simulator timeout or error)'); print(r.stdout[-300:]); sys.exit(1)
d = dump.read_bytes(); bk, bv, mark, n, err, brb = struct.unpack_from('<6I', d, 0x1aff00)
mm = re.search(r'wr_axi=(\d+) wr_bad=(\d+)', r.stdout); wr, wbad = (int(mm.group(1)), int(mm.group(2))) if mm else (-1, -1)
cy = re.search(r'DONE cycles=(\d+)', r.stdout)
ok = mark == 0x600d600d and bk == 0 and bv == 0 and brb == 0 and err == 0 and wbad == 0 and wr > 0
print(f"iterations {n}: QK mismatching words {bk}, AV mismatching words {bv}, CPU read-back mismatches {brb}, GEMV err {err}, AXI writes {wr} (bad {wbad}), "
      f"cycles {cy.group(1) if cy else '?'}, finished {mark == 0x600d600d} -> {'PASS' if ok else 'FAIL'}")
sys.exit(0 if ok else 1)
