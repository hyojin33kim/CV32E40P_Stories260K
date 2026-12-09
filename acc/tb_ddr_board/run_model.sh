#!/usr/bin/env bash
# Reuse the established DDR memory peer and P2 numerical oracle with the new DM board top.
set -euo pipefail
cd "$(dirname "$0")/../.."
WD=$(realpath -m "${1:-.scratch/ddr_board_model}")
[[ ! -e "$WD" ]] || { echo 'choose a new work directory (no stale dumps)';exit 2; }
REF=${P2_REF:-$PWD/repro/prof/chip_full_opta_d2}
for ctx in 1 128 512; do [[ -f "$REF/dump_$ctx.bin" ]] || { echo "missing P2 reference context $ctx: run reproduce.sh quick first or set P2_REF";exit 2; };done
mkdir -p "$WD"
python3 - "$WD" <<'PY'
from pathlib import Path
import sys
s=Path('sim_axi_ddr.cpp').read_text().replace('Vchip_axi_ddr_top','Vchip_axi_ddr_board_top')
s=s.replace('t.rst_ni = 0; t.s_axi_awvalid', 't.jtag_trst_ni=1; t.jtag_tck_i=0; t.jtag_tms_i=1; t.jtag_tdi_i=0;\n    t.rst_ni = 0; t.s_axi_awvalid')
old='axi_write(0x2000000, 0);                                          // hold, then read back the SRAM'
assert old in s
s=s.replace(old,old+'\n    for(unsigned n=0;axi_read(0x2000038)&0x39;n++){if(n>10000){std::cerr<<"drain failed\\n";return 1;}}')
Path(sys.argv[1],'model.cpp').write_text(s)
PY
export DESIGN_RTL_DIR="$PWD/cv32e40p-master/rtl" CCACHE_DISABLE=1
verilator --cc --exe --build -j 4 -Wno-fatal -Wno-lint -Wno-style -Wno-BLKANDNBLK --top-module chip_axi_ddr_board_top \
 acc/gemv_acc.sv acc/vfu_exp2.sv acc/vfu_lane.sv acc/vfu.sv acc/soc_top.sv acc/sram_dp.sv acc/soc_chip.sv \
 acc/axi_ext_rd.sv acc/axi_ext_wr.sv acc/ddr_board_guard.sv acc/chip_axi_ddr_board_top.sv \
 -f cv32e40p-master/cv32e40p_fpu_manifest.flist -f dbg/dbg_files.f "$WD/model.cpp" --Mdir "$WD/obj" > "$WD/build.log" 2>&1
P2_REF="$REF" P2_OUT="$WD/p2" TEST_SIM="$WD/obj/Vchip_axi_ddr_board_top" timeout 240 python3 acc/tb_p2/run_p2.py 1 128 512
