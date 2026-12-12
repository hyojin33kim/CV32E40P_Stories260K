#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/decoder_e71_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_decoder_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 prof/check_deepseek_fp4_decoder.py --prepare "$OUT"
verilator --lint-only --top-module r0_native_decode_top -Wall -Wno-UNUSEDSIGNAL -f acc/deepseek_r0/tb_decoder/sources.txt > "$OUT/lint.log" 2>&1
printf 'PASS strict decoder/controller lint (UNUSEDSIGNAL excluded)\n'
build(){
 local name=$1 top=$2 test=$3
 shift 3
 local -a sources=(-f acc/deepseek_r0/tb_decoder/sources.txt)
 if [[ "$top" == r0_fp4_decoder ]]; then sources=(acc/deepseek_r0/r0_fp4_decoder.sv); fi
 verilator --cc --exe --build --assert -j 4 --top-module "$top" -Wall -Wno-UNUSEDSIGNAL -Mdir "$OUT/$name" "$@" "${sources[@]}" "$ROOT/acc/deepseek_r0/tb_decoder/$test.cpp" > "$OUT/${name}_build.log" 2>&1
}
build unit r0_fp4_decoder decoder
build joint r0_native_decode_top integration
for seed in 1 2 3 4; do
 timeout 180 "$OUT/unit/Vr0_fp4_decoder" "$seed" > "$OUT/unit_$seed.out" 2>&1
 cat "$OUT/unit_$seed.out"
 timeout 180 "$OUT/joint/Vr0_native_decode_top" "$seed" "$OUT/images.txt" > "$OUT/joint_$seed.out" 2>&1
 cat "$OUT/joint_$seed.out"
done
for fault in SIGN NIBBLE FORWARD SCALE EARLY_DONE DONE_HOLD ERROR STOP_VALID GENERATION SHAPE ADMISSION K_LIVE; do
 top=r0_fp4_decoder; test=decoder
 if [[ "$fault" == ADMISSION || "$fault" == K_LIVE ]]; then top=r0_native_decode_top; test=integration; fi
 build "mut_$fault" "$top" "$test" "-DMUT_DEC_$fault"
 set +e
 timeout 90 "$OUT/mut_$fault/V$top" 1 > "$OUT/mut_$fault.out" 2>&1
 result=$?
 set -e
 case "$fault" in
  SIGN|NIBBLE|FORWARD) reason='FAIL decoder expanded bytes/guard/scale';;
  SCALE) reason='FAIL decoder bank/scale access';;
  EARLY_DONE) reason='FAIL decoder transaction count/tail';;
  DONE_HOLD) reason='FAIL decoder done hold';;
  ERROR) reason='FAIL decoder error continuation';;
  STOP_VALID) reason='FAIL decoder request hold';;
  GENERATION) reason='FAIL decoder generation snapshot';;
  SHAPE) reason='FAIL decoder bank/scale access';;
  ADMISSION) reason='FAIL decode integration bad shape admitted';;
  K_LIVE) reason='FAIL decode integration unexpected tile failure';;
 esac
 if [[ "$result" != 1 ]] || ! rg -Fxq "$reason" "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out"; printf 'FAIL mutation unexpected %s exit=%s\n' "$fault" "$result"; exit 1
 fi
 printf 'PASS RTL mutation detected %s: %s\n' "$fault" "$reason"
done
python3 prof/check_deepseek_fp4_decoder.py --record "$OUT"
printf 'E71 PASS actual compact FP4 decoder RTL/controller/native path; no matrix math, GPU, production SoC or timing proof\n'
