#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/matrix_math_e78_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_matrix_math_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 -u prof/check_deepseek_matrix_math.py --prepare "$OUT"
ARGS=(-Wall -Wno-UNUSEDSIGNAL -Wno-PINCONNECTEMPTY acc/deepseek_r1/tb_math/lint.vlt -f acc/deepseek_r1/tb_math/sources.txt)
verilator --lint-only --top-module r1_matrix_top "${ARGS[@]}" -f acc/deepseek_r1/tb_control/sources.txt acc/deepseek_r1/r1_matrix_top.sv > "$OUT/lint.log" 2>&1
printf 'PASS complete loader/decoder/consumer/arithmetic lint (vendor lint excluded, no UNOPTFLAT suppression)\n'
build_unit(){
 local name=$1
 shift
 verilator --cc --exe --build --assert -j 4 --top-module r1_matrix_math "${ARGS[@]}" "$@" "$ROOT/acc/deepseek_r1/tb_math/unit.cpp" -Mdir "$OUT/$name" > "$OUT/${name}_build.log" 2>&1
}
build_unit unit
timeout 120 "$OUT/unit/Vr1_matrix_math" "$OUT/fixtures.txt" > "$OUT/unit.out" 2>&1
cat "$OUT/unit.out"
cc -O2 -ffp-contract=off -frounding-math -c prof/deepseek_matrix_formats.c -o "$OUT/oracle.o"
verilator --cc --exe --build --assert -j 4 --top-module r1_matrix_top "${ARGS[@]}" -f acc/deepseek_r1/tb_control/sources.txt acc/deepseek_r1/r1_matrix_top.sv -LDFLAGS "$OUT/oracle.o" "$ROOT/acc/deepseek_r1/tb_math/integration.cpp" -Mdir "$OUT/joint" > "$OUT/joint_build.log" 2>&1
for seed in 1 2 3 4; do
 timeout 180 "$OUT/joint/Vr1_matrix_top" "$seed" > "$OUT/joint_$seed.out" 2>&1
 cat "$OUT/joint_$seed.out"
done
for fault in ROUND WEIGHT_SCALE XSCALE CLEAR EARLY_BF16 STOP PACKET HOLD PADDING; do
 build_unit "mut_$fault" "-DMUT_C1_$fault"
 set +e
 timeout 120 "$OUT/mut_$fault/Vr1_matrix_math" "$OUT/fixtures.txt" > "$OUT/mut_$fault.out" 2>&1
 rc=$?
 set -e
 # Only semantic assertion failure counts, never compilation failure/timeout.
 if [[ "$rc" != 1 ]] || ! rg -q '^FAIL arithmetic RTL (FP32|BF16|stop flush|invalid operand rejected|result hold|operand fault)' "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out";printf 'FAIL mutation not detected as expected %s exit=%s\n' "$fault" "$rc";exit 1
 fi
 printf 'PASS RTL mutation detected %s: ' "$fault";cat "$OUT/mut_$fault.out"
done
python3 prof/check_deepseek_matrix_math.py --record "$OUT"
printf 'E78 PASS actual FP8 x expanded-FP4, FP32 serial K32/scales/partial, final BF16 RNE; CPU candidate only, R02 open\n'
