#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/native_e69_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_native_rtl_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
BRIDGE=acc/deepseek_r0/r0_native_bank_bridge.sv
LEASE=acc/deepseek_r0/r0_native_tile_lease.sv
BACKEND=(acc/deepseek_r0/r0_axi_backend.sv acc/deepseek_r0/r0_axi_span_plan.sv acc/deepseek_r0/r0_axi_read.sv acc/deepseek_r0/r0_axi_write.sv acc/deepseek_r0/r0_axi_bytebuf.sv acc/deepseek_r0/r0_axi_drain.sv)
python3 prof/check_deepseek_native_bank_rtl.py --prepare "$OUT"
for top in r0_native_bank_bridge r0_native_tile_lease; do
  verilator --lint-only --top-module "$top" -Wall -Wno-UNUSEDSIGNAL "acc/deepseek_r0/$top.sv" > "$OUT/lint_$top.log" 2>&1
done
verilator --lint-only --top-module r0_native_bank_joint -Wall -Wno-UNUSEDSIGNAL "${BACKEND[@]}" "$BRIDGE" acc/deepseek_r0/tb_native/r0_native_bank_joint.sv > "$OUT/lint_joint.log" 2>&1
printf 'PASS strict RTL lint bridge/lease/R0 joint (UNUSEDSIGNAL excluded)\n'
build(){
  local name=$1 top=$2 bench=$3
  shift 3
  verilator --cc --exe --build --assert -j 4 --top-module "$top" -Wall -Wno-UNUSEDSIGNAL -Mdir "$OUT/$name" "$@" "$ROOT/acc/deepseek_r0/tb_native/$bench.cpp" > "$OUT/${name}_build.log" 2>&1
}
build bridge r0_native_bank_bridge bridge "$BRIDGE"
build lease r0_native_tile_lease lease "$LEASE"
build joint r0_native_bank_joint joint "${BACKEND[@]}" "$BRIDGE" acc/deepseek_r0/tb_native/r0_native_bank_joint.sv
for seed in 1 2 3 4; do
  timeout 90 "$OUT/bridge/Vr0_native_bank_bridge" "$seed" "$OUT/images.txt" > "$OUT/bridge_$seed.out" 2>&1
  cat "$OUT/bridge_$seed.out"
  timeout 90 "$OUT/joint/Vr0_native_bank_joint" "$seed" > "$OUT/joint_$seed.out" 2>&1
  cat "$OUT/joint_$seed.out"
done
timeout 30 "$OUT/lease/Vr0_native_tile_lease" > "$OUT/lease.out" 2>&1
cat "$OUT/lease.out"
for fault in BE LANE EARLY_B ERROR ADDR32 ACK QUIET; do
  build "mut_$fault" r0_native_bank_bridge bridge "-DMUT_NATIVE_$fault" "$BRIDGE"
  set +e
  timeout 30 "$OUT/mut_$fault/Vr0_native_bank_bridge" 1 > "$OUT/mut_$fault.out" 2>&1
  result=$?
  set -e
  case "$fault" in
    BE) reason='byte enable or guard mismatch';;
    LANE) reason='read lane mismatch';;
    EARLY_B) reason='B before native commit response';;
    ERROR) reason='native write error lost';;
    ADDR32) reason='DECERR wrote native memory';;
    ACK) reason='unsafe stop ACK';;
    QUIET) reason='quiet admitted live VALID';;
  esac
  if [[ "$result" != 1 ]] || ! rg -Fxq "FAIL native bridge $reason" "$OUT/mut_$fault.out"; then
    cat "$OUT/mut_$fault.out"; printf 'FAIL unexpected mutation outcome %s exit=%s\n' "$fault" "$result"; exit 1
  fi
  printf 'PASS RTL mutation detected NATIVE_%s: %s\n' "$fault" "$reason"
done
for fault in EPOCH DECODE PENDING; do
  build "mut_lease_$fault" r0_native_tile_lease lease "-DMUT_LEASE_$fault" "$LEASE"
  set +e
  timeout 30 "$OUT/mut_lease_$fault/Vr0_native_tile_lease" > "$OUT/mut_lease_$fault.out" 2>&1
  result=$?
  set -e
  case "$fault" in
    EPOCH) reason='CQ stale/order rejection';;
    DECODE) reason='decode gate bypass';;
    PENDING) reason='consumer pending release';;
  esac
  if [[ "$result" != 1 ]] || ! rg -Fxq "FAIL tile lease $reason" "$OUT/mut_lease_$fault.out"; then
    cat "$OUT/mut_lease_$fault.out"; printf 'FAIL unexpected lease mutation %s exit=%s\n' "$fault" "$result"; exit 1
  fi
  printf 'PASS RTL mutation detected LEASE_%s: %s\n' "$fault" "$reason"
done
python3 prof/check_deepseek_native_bank_rtl.py --record "$OUT"
printf 'E69 PASS standalone native bridge/lease/R0 transport joint RTL; no production SoC/physical SRAM/timing claim\n'
