#!/bin/bash
# Vivado xsim run of chip_axi_ddr_top in the DDR layout (docs/DDR_ARCH_PLAN.md P2: 2 MiB DDR window with weights and KV cache, 128 KiB SRAM, AXI write master),
# on one image made by acc/tb_p2/run_p2.py, compared with the Verilator run of the same image (obj_axi_ddr_p2).
# Usage: [XSIM_PLUS="MAXCYC=400000"] fpga/xsim/run_xsim_ddr.sh <image.bin> [workdir]
#   image.bin : .scratch/p2/image_<ctx>.bin (P2 layout, 0x1020000 bytes)
# Compared: the logits and the whole KV cache (not the cycle words: the two simulators count differently).
# Same FPU workarounds as fpga/xsim/run_xsim.sh (FIXCLK, FIXFMT; docs/XSIM_VS_VERILATOR.md).
set -u
[ -n "${VIVADO:-}" ] || { if [ -x ~/bin/vivado ]; then VIVADO=~/bin/vivado; else VIVADO=vivado; fi; }
FPGA_WORK=${FPGA_WORK:-/mnt/e/fpga_work}
W=$(cd "$(dirname "$0")/../.." && pwd)
IMG=$(readlink -f "$1"); WD=${2:-$FPGA_WORK/xsim_ddr}
PIPE_DIST=1 WITH_DDR=1 python3 "$W/fpga/prepare.py" "$WD" > /dev/null
cp "$W/fpga/xsim/tb_ddr.sv" "$W/fpga/xsim/run_xsim_ddr.tcl" "$WD/"
python3 - "$WD" <<'PYEOF'
import re, sys
from pathlib import Path
base = Path(sys.argv[1]) / 'rtl/vendor/pulp_platform_fpnew/vendor/opene906/E906_RTL_FACTORY/gen_rtl'
gated = ['fdsu_clk', 'ex1_pipe_clk', 'ex2_pipe_clk', 'expnt_rst_clk', 'ex3_pipe_clk', 'ex1_ex2_pipe_clk', 'srt_div_clk', 'qt_clk', 'ex2_data_clk']
n = 0
for f in list((base / 'fdsu/rtl').glob('*.v')) + [base / 'fpu/rtl/pa_fpu_dp.v']:
    t = f.read_text()
    t2 = re.sub(r'posedge\s+(' + '|'.join(gated) + r')\b', 'posedge forever_cpuclk', t)
    if t2 != t: n += len(re.findall(r'posedge\s+(?:' + '|'.join(gated) + r')\b', t)); f.write_text(t2)
print(f'FIXCLK: {n} always blocks reclocked to forever_cpuclk')
PYEOF
XW_ONLY=both python3 "$W/fpga/xsim/xsim_workaround.py" "$WD" || exit 1
python3 - "$IMG" "$WD" <<'EOF'
import struct, sys
from pathlib import Path
img, wd = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2])
WIN, SRAM = 0x200000, 0x20000
with open(wd / 'imem.hex', 'w') as f:
    for i in range(4096): f.write('%08x\n' % struct.unpack_from('<I', img, 0x1000000 + 4 * i)[0])
with open(wd / 'sram.hex', 'w') as f:
    for i in range(SRAM // 4): f.write('%08x\n' % struct.unpack_from('<I', img, WIN + 4 * i)[0])
with open(wd / 'win.hex', 'w') as f:                     # 128-bit lines, most significant byte first
    for i in range(WIN // 16): f.write(img[16 * i:16 * i + 16][::-1].hex() + '\n')
EOF
cd "$WD"
rm -f plusargs.txt; [ -n "${XSIM_PLUS:-}" ] && echo "$XSIM_PLUS" > plusargs.txt
rm -f xsim_proj/xsim_ddr.sim/sim_1/behav/xsim/dump_sram.hex
"$VIVADO" -mode batch -nojournal -log xsim.log -source run_xsim_ddr.tcl > xsim.out 2>&1
SIMDIR=xsim_proj/xsim_ddr.sim/sim_1/behav/xsim
grep -E "^TB |XSIM FINISHED|ERROR|Fatal" xsim.out $SIMDIR/simulate.log 2>/dev/null | head -20
[ -f $SIMDIR/dump_sram.hex ] || { echo "no dump"; exit 1; }
cd "$W"
python3 - "$WD/$SIMDIR" "$IMG" "$WD" <<'EOF'
import os, struct, subprocess, sys
from pathlib import Path
sd, img, wd = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
WIN, SRAM, SB = 0x200000, 0x20000, 0x200000
d = bytearray(WIN + SRAM)
for i, l in enumerate(open(sd / 'dump_win.hex')):
    d[16 * i:16 * i + 16] = bytes.fromhex(l.strip())[::-1]
for i, l in enumerate(open(sd / 'dump_sram.hex')):
    struct.pack_into('<I', d, WIN + 4 * i, int(l, 16))
(wd / 'xsim_dump.bin').write_bytes(d)
env = dict(os.environ, SIM_WIN=hex(WIN), SIM_SRAM=hex(SRAM))
sim = Path(__file__ if False else '.').resolve() / 'obj_axi_ddr_p2/Vchip_axi_ddr_top'
r = subprocess.run([str(sim), img, str(wd / 'verilator_dump.bin')], capture_output=True, text=True, env=env)
v = (wd / 'verilator_dump.bin').read_bytes()
lg = d[SB + 0x4a00:SB + 0x5200] == v[SB + 0x4a00:SB + 0x5200]
kv = d[0x100000:0x1a0000] == v[0x100000:0x1a0000]
rest = sum(1 for a, b in zip(d, v) if a != b)
print('Verilator:', [l for l in r.stdout.splitlines() if 'DONE' in l][:1])
print(f'xsim vs Verilator: logits {"equal" if lg else "DIFFERENT"}, KV cache {"equal" if kv else "DIFFERENT"}, differing bytes in the whole dump {rest} (cycle words differ by design)')
sys.exit(0 if lg and kv else 1)
EOF
