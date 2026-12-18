#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/dense_e79_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_dense_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 prof/deepseek_extended_evidence.py begin dense "$OUT"
python3 -u prof/check_deepseek_dense_rtl.py --prepare "$OUT"
ARGS=(-Wall -Wno-UNUSEDSIGNAL -Wno-PINCONNECTEMPTY acc/deepseek_r1/tb_math/lint.vlt -f acc/deepseek_r1/tb_dense/sources.txt)
verilator --lint-only --top-module r1_dense_top "${ARGS[@]}" -f acc/deepseek_r1/tb_control/sources.txt acc/deepseek_r1/r1_dense_top.sv > "$OUT/lint.log" 2>&1
printf 'PASS dense strict lint (existing vendor lint excluded)\n'
build(){
 local name=$1;shift
 verilator --cc --exe --build --assert -j 4 --top-module r1_dense_consumer "${ARGS[@]}" "$@" "$ROOT/acc/deepseek_r1/tb_dense/test.cpp" -Mdir "$OUT/$name" > "$OUT/${name}_build.log" 2>&1
}
build normal
for seed in 1 2 3 4; do
 timeout 180 "$OUT/normal/Vr1_dense_consumer" "$OUT/dense.txt" "$seed" > "$OUT/seed_$seed.out" 2>&1
 cat "$OUT/seed_$seed.out"
done
build_joint(){
 local name=$1;shift
 verilator --cc --exe --build --assert -j 4 --top-module r1_dense_top "${ARGS[@]}" -f acc/deepseek_r1/tb_control/sources.txt acc/deepseek_r1/r1_dense_top.sv "$@" "$ROOT/acc/deepseek_r1/tb_dense/integration.cpp" -Mdir "$OUT/$name" > "$OUT/${name}_build.log" 2>&1
}
build_joint joint
for seed in 1 2 3 4; do
 timeout 180 "$OUT/joint/Vr1_dense_top" "$OUT/dense.txt" "$seed" > "$OUT/joint_$seed.out" 2>&1
 cat "$OUT/joint_$seed.out"
done
for fault in SCALE BANK ROUTER RESET CP EARLY HOLD DRAIN LINEAGE BF16; do
 build "mut_$fault" "-DMUT_DENSE_$fault"
 set +e
 timeout 180 "$OUT/mut_$fault/Vr1_dense_consumer" "$OUT/dense.txt" 1 > "$OUT/mut_$fault.out" 2>&1
 rc=$?
 set -e
 if [[ "$rc" != 1 ]] || ! rg -q '^FAIL dense RTL (FP32|BF16/router output|native bank/scale plan|result hold|held native request cancelled|checkpoint mismatch admitted)' "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out";printf 'FAIL dense mutation not detected %s exit=%s\n' "$fault" "$rc";exit 1
 fi
 printf 'PASS dense RTL mutation %s: ' "$fault";cat "$OUT/mut_$fault.out"
done
build_joint mut_WRAP_GUARD -DMUT_DENSE_WRAP_GUARD
set +e
timeout 180 "$OUT/mut_WRAP_GUARD/Vr1_dense_top" "$OUT/dense.txt" 1 > "$OUT/mut_WRAP_GUARD.out" 2>&1
rc=$?
set -e
if [[ "$rc" != 1 ]] || ! rg -q '^FAIL dense R0 integration dense wrapper job guard' "$OUT/mut_WRAP_GUARD.out"; then
 cat "$OUT/mut_WRAP_GUARD.out";printf 'FAIL dense wrapper guard mutation exit=%s\n' "$rc";exit 1
fi
printf 'PASS dense RTL mutation WRAP_GUARD: ';cat "$OUT/mut_WRAP_GUARD.out"
python3 prof/deepseek_extended_evidence.py end dense "$OUT"
printf 'E79 PASS FP8/shared32x32 scale, BF16 matrix, FP32/BF16 router; CPU candidate only\n'
