#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
OUT=$(mktemp -d "$ROOT/.scratch/axi_e50_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_axi_transport_latest_dir.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1 CCACHE_DIR="$OUT/ccache" CCACHE_TEMPDIR="$OUT/ccache_tmp"
python3 prof/check_deepseek_axi_transport.py --snapshot "$OUT/source_before.json"
python3 prof/check_deepseek_axi_transport.py "$OUT"
BACKEND=(acc/deepseek_r0/r0_axi_backend.sv acc/deepseek_r0/r0_axi_span_plan.sv acc/deepseek_r0/r0_axi_read.sv acc/deepseek_r0/r0_axi_write.sv acc/deepseek_r0/r0_axi_bytebuf.sv acc/deepseek_r0/r0_axi_drain.sv)
FRONT=(acc/deepseek_r0/r0_contract_pkg.sv acc/deepseek_r0/r0_desc_frontend.sv acc/deepseek_r0/r0_region_guard.sv acc/deepseek_r0/r0_transfer_planner.sv acc/deepseek_r0/r0_retire_epoch.sv acc/deepseek_r0/r0_top.sv)
JOINT=("${FRONT[@]}" "${BACKEND[@]}" acc/deepseek_r0/r0_transfer_axi_top.sv)
verilator --lint-only --top-module r0_transfer_axi_top -Wall -Wno-UNUSEDSIGNAL "${JOINT[@]}" > "$OUT/lint.log" 2>&1
printf 'PASS strict joint RTL lint (UNUSEDSIGNAL excluded)\n'
build_backend(){
  local name=$1
  shift
  verilator --cc --exe --build --assert -j 4 --top-module r0_axi_backend -Wall -Wno-UNUSEDSIGNAL "$@" -Mdir "$OUT/$name" -CFLAGS "-I$ROOT/acc/deepseek_r0/tb_axi" "${BACKEND[@]}" "$ROOT/acc/deepseek_r0/tb_axi/backend.cpp" > "$OUT/${name}_build.log" 2>&1
}
build_backend base
for seed in 1 2 3 4; do
  fixture=direct_smoke.txt
  if [[ "$seed" -eq 1 ]]; then fixture=direct.txt; fi
  timeout 180 "$OUT/base/Vr0_axi_backend" "$OUT/$fixture" "$seed" > "$OUT/backend_${seed}.out" 2>&1
  cat "$OUT/backend_${seed}.out"
done
verilator --cc --exe --build --assert -j 4 --top-module r0_transfer_axi_top -Wall -Wno-UNUSEDSIGNAL -Mdir "$OUT/joint" -CFLAGS "-I$ROOT/acc/deepseek_r0/tb_axi" "${JOINT[@]}" "$ROOT/acc/deepseek_r0/tb_axi/joint.cpp" > "$OUT/joint_build.log" 2>&1
for seed in 1 2 3 4; do
  timeout 60 "$OUT/joint/Vr0_transfer_axi_top" "$OUT/joint.txt" "$seed" > "$OUT/joint_${seed}.out" 2>&1
  cat "$OUT/joint_${seed}.out"
done
for mutant in OVERFETCH STROBE RERROR BERROR LAST ADDR32 DRAIN ISOLATE ACKRACE; do
  build_backend "mut_$mutant" "-DMUT_AXI_$mutant"
  set +e
  timeout 60 "$OUT/mut_$mutant/Vr0_axi_backend" "$OUT/direct_smoke.txt" 1 > "$OUT/mut_${mutant}.out" 2>&1
  result=$?
  set -e
  cat "$OUT/mut_${mutant}.out"
  case "$mutant" in
    OVERFETCH|ADDR32) reason='AR oracle mismatch/overfetch';;
    STROBE) reason='WSTRB oracle mismatch';;
    RERROR|BERROR) reason='AW oracle mismatch';;
    LAST) reason='protocol fault not detected';;
    DRAIN|ISOLATE) reason='protocol fault reused before isolation';;
    ACKRACE) reason='held ACK admitted unregistered response';;
  esac
  if [[ "$result" -ne 1 ]] || ! rg -Fxq "FAIL AXI backend $reason" "$OUT/mut_${mutant}.out"; then
    printf 'FAIL mutation %s did not produce semantic failure (exit=%s)\n' "$mutant" "$result"
    exit 1
  fi
  printf 'PASS RTL mutation detected %s (exit1)\n' "$mutant"
done
python3 prof/check_deepseek_axi_transport.py --record "$OUT"
printf 'E50 PASS standalone AXI backend+frontend RTL; no production SoC/physical isolation/timing claim\n'
