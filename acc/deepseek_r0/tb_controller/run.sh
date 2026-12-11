#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/controller_e70_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_controller_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 prof/check_deepseek_native_controller.py --prepare "$OUT"
verilator --lint-only --top-module r0_native_controller -Wall -Wno-UNUSEDSIGNAL -f acc/deepseek_r0/tb_controller/sources.txt > "$OUT/lint.log" 2>&1
printf 'PASS strict full controller lint (UNUSEDSIGNAL excluded)\n'
build(){
 local name=$1
 shift
 verilator --cc --exe --build --assert -j 4 --top-module r0_native_controller -Wall -Wno-UNUSEDSIGNAL -Mdir "$OUT/$name" "$@" -f acc/deepseek_r0/tb_controller/sources.txt "$ROOT/acc/deepseek_r0/tb_controller/controller.cpp" > "$OUT/${name}_build.log" 2>&1
}
build base
for seed in 1 2 3 4; do
 timeout 180 "$OUT/base/Vr0_native_controller" "$seed" "$OUT/images.txt" > "$OUT/seed_$seed.out" 2>&1
 cat "$OUT/seed_$seed.out"
done
for fault in READONLY TOKEN OWNER HOLD PENDING CQ_HOLD CQ_STATUS DRAIN DONE PUBLISH NATIVE_FAULT; do
 build "mut_$fault" "-DMUT_CTRL_$fault"
 set +e
 timeout 90 "$OUT/mut_$fault/Vr0_native_controller" 1 > "$OUT/mut_$fault.out" 2>&1
 result=$?
 set -e
 case "$fault" in
  READONLY|TOKEN) reason='client authorization/error';;
  OWNER) reason='native response wrong client';;
  HOLD) reason='decoder response unstable';;
  PENDING|DONE) reason='done acknowledged while native pending';;
  CQ_HOLD) reason='CQ consumption bypass';;
  CQ_STATUS) reason='failed CQ credited';;
  DRAIN) reason='epoch advanced before CQ drain';;
  PUBLISH) reason='premature publish/control pulse';;
  NATIVE_FAULT) reason='native unsolicited/wrong endpoint not fatal';;
 esac
 if [[ "$result" != 1 ]] || ! rg -Fxq "FAIL controller $reason" "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out"; printf 'FAIL mutation unexpected %s exit=%s\n' "$fault" "$result"; exit 1
 fi
 printf 'PASS RTL mutation detected %s: %s\n' "$fault" "$reason"
done
python3 prof/check_deepseek_native_controller.py --record "$OUT"
printf 'E70 PASS actual standalone frontend/CQ/controller/native ports; no decoder/matrix math or production SoC/timing proof\n'
