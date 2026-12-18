#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/attention_e80_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_attention_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 prof/deepseek_extended_evidence.py begin attention "$OUT"
python3 -u prof/check_deepseek_attention_rtl.py --prepare "$OUT"
ARGS=(--unroll-count 1024 -Wall -Wno-UNUSEDSIGNAL -Wno-PINCONNECTEMPTY acc/deepseek_attention/tb/lint.vlt -f acc/deepseek_attention/tb/sources.txt)
verilator --lint-only --top-module attention_online64 "${ARGS[@]}" > "$OUT/lint.log" 2>&1
printf 'PASS attention lint (existing vendor WIDTHCONCAT/UNOPTFLAT and VFU O_DIV UNUSEDPARAM locally excluded; new RTL unsuppressed)\n'
build(){
 local name=$1;shift
 verilator --cc --exe --build --assert -j 4 --top-module attention_online64 "${ARGS[@]}" "$@" "$ROOT/acc/deepseek_attention/tb/test.cpp" -Mdir "$OUT/$name" > "$OUT/${name}_build.log" 2>&1
}
build normal
for seed in 1 2 3 4; do
 timeout 300 "$OUT/normal/Vattention_online64" "$OUT/attention.txt" "$seed" > "$OUT/seed_$seed.out" 2>&1
 cat "$OUT/seed_$seed.out"
done
for fault in ALPHA PROB SINK SCALE TILE32 DEN_BF16 HOLD DRAIN MASK; do
 build "mut_$fault" "-DMUT_ATT_$fault"
 set +e
 timeout 300 "$OUT/mut_$fault/Vattention_online64" "$OUT/attention.txt" 1 > "$OUT/mut_$fault.out" 2>&1
 rc=$?
 set -e
 if [[ "$rc" != 1 ]] || ! rg -q '^FAIL attention RTL (FP32 denominator|BF16 output|held request cancelled|result hold|gather index/order)' "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out";printf 'FAIL attention mutation not detected %s exit=%s\n' "$fault" "$rc";exit 1
 fi
 printf 'PASS attention RTL mutation %s: ' "$fault";cat "$OUT/mut_$fault.out"
done
python3 prof/deepseek_extended_evidence.py end attention "$OUT"
printf 'E80 PASS real QK/online64/BF16 probability/AV/sink/divide; fdlibm CPU candidate, not GPU golden\n'
