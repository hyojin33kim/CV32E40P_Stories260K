#!/usr/bin/env bash
# E89: shared bridge+arbiter+SRAM with the real FP4 decoder. Usage: run.sh [outdir]; prints the raw record to stdout.
set -uo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd);cd "$ROOT"
OUT=${1:-$(mktemp -d "$ROOT/.scratch/shared_e89_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")};mkdir -p "$OUT"
export CCACHE_DISABLE=1
SRC=(acc/deepseek_mem/tb_shared/shared_decode_top.sv acc/deepseek_mem/native_weight_store_shared.sv acc/deepseek_mem/native_weight_sram.sv
     acc/deepseek_mem/sram_word_port.sv acc/deepseek_r0/r0_native_bank_bridge.sv acc/deepseek_r0/r0_native_port_arb.sv acc/deepseek_r0/r0_fp4_decoder.sv)
echo "SOURCE SHA256"; sha256sum "${SRC[@]}" acc/deepseek_mem/tb_shared/test.cpp acc/deepseek_mem/tb_shared/run.sh | cut -c1-16,65-
for D in "" "-DSYNTHESIS"; do
 verilator --lint-only -Wall -Wno-UNUSEDSIGNAL $D --top-module shared_decode_top "${SRC[@]}" > "$OUT/lint.log" 2>&1
 echo "LINT strict -Wall ${D:-plain} rc=$? warnings=$(grep -c '%Warning' "$OUT/lint.log")"
done
build(){ local n=$1 L=$2;shift 2
 verilator --cc --exe --build --assert -Wall -Wno-UNUSEDSIGNAL -j 2 --top-module shared_decode_top -GREAD_LATENCY=$L "$@" -Mdir "$OUT/$n" "${SRC[@]}" acc/deepseek_mem/tb_shared/test.cpp > "$OUT/${n}_build.log" 2>&1; }
fail=0
for L in 1 3 8; do build lat$L $L || { echo "BUILD FAIL lat$L";exit 1; }
 for s in 1 2 3 4; do echo -n "latency=$L "; timeout 180 "$OUT/lat$L/Vshared_decode_top" $s 2>&1 || fail=1; done; done
for m in SHARED_QUIET SHARED_ARBQ SHARED_ALLOW CTRL_TOKEN CTRL_OWNER CTRL_READONLY CTRL_HOLD CTRL_PENDING DEC_NIBBLE DEC_FORWARD DEC_SCALE DEC_SIGN DEC_GENERATION DEC_ERROR; do
 build mut_$m 3 -DMUT_$m || { echo "MUTATION $m: BUILD FAIL (not credited)";fail=1;continue; }
 r=$(timeout 120 "$OUT/mut_$m/Vshared_decode_top" 1 2>&1);rc=$?
 if [[ $rc -eq 1 && "$r" == FAIL* ]]; then echo "MUTATION $m detected: $r"; else echo "MUTATION $m NOT detected rc=$rc: $r";fail=1; fi
done
for m in CTRL_NATIVE_FAULT DEC_STOP_VALID; do
 build mut_$m 3 -DMUT_$m || { echo "MUTATION $m: BUILD FAIL";continue; }
 r=$(timeout 120 "$OUT/mut_$m/Vshared_decode_top" 1 2>&1);rc=$?
 echo "MUTATION $m not detected by this test (rc=$rc), not credited: needs injected native response / held request-ready"
done
echo "E89 shared-store suite exit=$fail"; exit $fail
