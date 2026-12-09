#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
WD=$(realpath -m "${1:-.scratch/ddr_board}")
mkdir -p "$WD"
export DESIGN_RTL_DIR="$PWD/cv32e40p-master/rtl"
export CCACHE_DISABLE=1
riscv64-unknown-elf-gcc -march=rv32imfc -mabi=ilp32f -nostdlib -T acc/tb_ddr_board/probe.ld acc/tb_ddr_board/probe.S -o "$WD/probe.elf"
riscv64-unknown-elf-objcopy -O binary "$WD/probe.elf" "$WD/probe.bin"
verilator --cc --exe --build -j 4 -Wno-fatal -Wno-lint -Wno-style -Wno-BLKANDNBLK --top-module chip_axi_ddr_board_top ${MUTATION:+-D$MUTATION} \
 acc/gemv_acc.sv acc/vfu_exp2.sv acc/vfu_lane.sv acc/vfu.sv acc/soc_top.sv acc/sram_dp.sv acc/soc_chip.sv \
 acc/axi_ext_rd.sv acc/axi_ext_wr.sv acc/ddr_board_guard.sv acc/chip_axi_ddr_board_top.sv \
 -f cv32e40p-master/cv32e40p_fpu_manifest.flist -f dbg/dbg_files.f "$PWD/acc/tb_ddr_board/tb.cpp" \
 --Mdir "$WD/obj" > "$WD/build.log" 2>&1 || { rg '%Error' "$WD/build.log";exit 1; }
timeout 120 "$WD/obj/Vchip_axi_ddr_board_top" "$WD/probe.bin"
