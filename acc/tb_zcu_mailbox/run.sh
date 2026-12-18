#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
OUT=$(realpath -m "${1:?new work directory required}")
[[ ! -e "$OUT" ]] || { echo 'work directory must be new';exit 2; }
mkdir -p "$OUT"
export DESIGN_RTL_DIR="$PWD/cv32e40p-master/rtl"
export CCACHE_DISABLE=1
for mut in NORMAL XOR ACK OUT STRIDE BOUND;do
  flags=();[[ "$mut" == NORMAL ]] || flags=(-D"MUT_MAILBOX_$mut")
  riscv64-unknown-elf-gcc -march=rv32imfc -mabi=ilp32f -nostdlib -T acc/tb_ddr_board/probe.ld "${flags[@]}" acc/tb_zcu_mailbox/probe.S -o "$OUT/$mut.elf"
  riscv64-unknown-elf-objcopy -O binary "$OUT/$mut.elf" "$OUT/$mut.bin"
done
riscv64-unknown-elf-gcc -march=rv32imfc -mabi=ilp32f -nostdlib -T acc/tb_ddr_board/probe.ld acc/tb_ddr_board/probe.S -o "$OUT/E51.elf"
riscv64-unknown-elf-objcopy -O binary "$OUT/E51.elf" "$OUT/E51.bin"
verilator --cc --exe --build -j 4 -Wno-fatal -Wno-lint -Wno-style -Wno-BLKANDNBLK --top-module chip_axi_ddr_board_top \
 acc/gemv_acc.sv acc/vfu_exp2.sv acc/vfu_lane.sv acc/vfu.sv acc/soc_top.sv acc/sram_dp.sv acc/soc_chip.sv \
 acc/axi_ext_rd.sv acc/axi_ext_wr.sv acc/ddr_board_guard.sv acc/chip_axi_ddr_board_top.sv \
 -f cv32e40p-master/cv32e40p_fpu_manifest.flist -f dbg/dbg_files.f "$PWD/acc/tb_zcu_mailbox/tb.cpp" \
 --Mdir "$OUT/obj" > "$OUT/build.log" 2>&1 || { rg '%Error' "$OUT/build.log";exit 1; }
timeout 120 "$OUT/obj/Vchip_axi_ddr_board_top" "$OUT/NORMAL.bin" | tee "$OUT/normal.out"
timeout 120 "$OUT/obj/Vchip_axi_ddr_board_top" --e51 "$OUT/E51.bin" | tee "$OUT/e51.out"
for mut in XOR ACK OUT STRIDE BOUND;do
  set +e
  timeout 120 "$OUT/obj/Vchip_axi_ddr_board_top" "$OUT/$mut.bin" > "$OUT/mut_$mut.out" 2>&1
  rc=$?
  set -e
  [[ $rc -eq 1 ]] && rg -q '^FAIL mailbox ' "$OUT/mut_$mut.out" && ! rg -q 'progress bound|firmware DONE|invalid mailbox DONE' "$OUT/mut_$mut.out" || { cat "$OUT/mut_$mut.out";exit 1; }
  echo "DETECTED firmware mutation $mut: $(head -1 "$OUT/mut_$mut.out")"
done
