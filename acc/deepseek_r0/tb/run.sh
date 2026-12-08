#!/usr/bin/env bash
# Fresh build per attempt; only simulation logs/build products go into scratch.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
OUT=$(mktemp -d "$ROOT/.scratch/transfer_e48_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_transfer_latest_dir.txt
export CCACHE_DISABLE=1 CCACHE_DIR="$OUT/ccache" CCACHE_TEMPDIR="$OUT/ccache_tmp"
printf '%s\n' "$$" > "$OUT/runner.pid"
python3 prof/check_deepseek_transfer_control.py --snapshot "$OUT/source_before.json"
python3 prof/check_deepseek_transfer_control.py "$OUT/vectors.txt"
SOURCES=(acc/deepseek_r0/r0_contract_pkg.sv acc/deepseek_r0/r0_desc_frontend.sv acc/deepseek_r0/r0_region_guard.sv acc/deepseek_r0/r0_transfer_planner.sv acc/deepseek_r0/r0_retire_epoch.sv acc/deepseek_r0/r0_top.sv)
verilator --lint-only --top-module r0_top -Wall -Wno-UNUSEDSIGNAL "${SOURCES[@]}" > "$OUT/lint.log" 2>&1
printf 'PASS strict RTL lint (unused field/bit warnings excluded)\n'
build() {
  local name=$1
  shift
  verilator --cc --exe --build --assert -j 4 --top-module r0_top -Wall -Wno-UNUSEDSIGNAL "$@" -Mdir "$OUT/$name" "${SOURCES[@]}" "$ROOT/acc/deepseek_r0/tb/tb.cpp" > "$OUT/${name}_build.log" 2>&1
}
build base
for seed in 1 2 3 4 5 6 7 8; do
  "$OUT/base/Vr0_top" "$OUT/vectors.txt" "$seed" > "$OUT/seed${seed}.out"
  cat "$OUT/seed${seed}.out"
done
for mutant in PAGE INDEX CQ QUIESCE ADDR32 BOUNDS; do
  build "$mutant" "-DR0_MUT_$mutant" -Wno-UNUSEDPARAM
  set +e
  "$OUT/$mutant/Vr0_top" "$OUT/vectors.txt" 1 > "$OUT/${mutant}_run.out" 2>&1
  result=$?
  set -e
  cat "$OUT/${mutant}_run.out"
  if [[ "$result" -ne 1 ]] || ! rg -q '^FAIL transfer-control ' "$OUT/${mutant}_run.out"; then
    printf 'FAIL mutation %s did not produce semantic test failure\n' "$mutant"
    exit 1
  fi
  printf 'PASS mutation %s detected (exit1)\n' "$mutant"
done
build wrap -GINITIAL_EPOCH=4294967295
"$OUT/wrap/Vr0_top" --wrap > "$OUT/wrap_run.out"
cat "$OUT/wrap_run.out"
python3 prof/check_deepseek_transfer_control.py --record "$OUT"
printf 'E48 PASS standalone transfer-control RTL; actual DMA/AXI/128-request/SoC/timing not tested\n'
