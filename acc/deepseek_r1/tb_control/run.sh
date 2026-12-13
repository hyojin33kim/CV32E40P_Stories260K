#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../../.." && pwd)
cd "$ROOT"
mkdir -p .scratch
OUT=$(mktemp -d "$ROOT/.scratch/consumer_e73_$(date -u +%Y%m%d_%H%M%S)_XXXXXX")
printf '%s\n' "$OUT" > .scratch/deepseek_consumer_latest.txt
printf '%s\n' "$$" > "$OUT/runner.pid"
export CCACHE_DISABLE=1
python3 prof/check_deepseek_consumer_control.py --prepare "$OUT"
verilator --lint-only --top-module r1_consumer_top -Wall -Wno-UNUSEDSIGNAL -f acc/deepseek_r1/tb_control/sources.txt > "$OUT/lint.log" 2>&1
printf 'PASS strict complete consumer/decoder/controller lint (UNUSEDSIGNAL excluded)\n'
build(){
 local name=$1 top=$2 test=$3
 shift 3
 local -a sources=(-f acc/deepseek_r1/tb_control/sources.txt)
 if [[ "$top" == r1_consumer_control ]]; then sources=(acc/deepseek_r1/r1_consumer_control.sv); fi
 verilator --cc --exe --build --assert -j 4 --top-module "$top" -Wall -Wno-UNUSEDSIGNAL -Mdir "$OUT/$name" "$@" "${sources[@]}" "$ROOT/acc/deepseek_r1/tb_control/$test.cpp" > "$OUT/${name}_build.log" 2>&1
}
build unit r1_consumer_control unit
build joint r1_consumer_top integration
timeout 90 "$OUT/unit/Vr1_consumer_control" > "$OUT/unit.out" 2>&1
cat "$OUT/unit.out"
for seed in 1 2 3 4; do
 timeout 180 "$OUT/joint/Vr1_consumer_top" "$seed" > "$OUT/joint_$seed.out" 2>&1
 cat "$OUT/joint_$seed.out"
done
for fault in LINEAGE EARLY_DONE REQ_STOP SCALE_STRIDE SCALE_OWNER SNAPSHOT MASK BF16_EARLY RESULT_HOLD OP_HOLD PARTIAL_BITS FAULT_STOP HALTED UNEXPECTED CHECKPOINT START_HOLD FAULT_START; do
 top=r1_consumer_top;test=integration
 if [[ "$fault" == REQ_STOP || "$fault" == OP_HOLD || "$fault" == START_HOLD ]]; then top=r1_consumer_control;test=unit; fi
 build "mut_$fault" "$top" "$test" "-DMUT_C0_$fault"
 set +e
 timeout 90 "$OUT/mut_$fault/V$top" 1 > "$OUT/mut_$fault.out" 2>&1
 result=$?
 set -e
 case "$fault" in
  LINEAGE) reason='FAIL consumer integration checkpoint lineage admitted';;
  EARLY_DONE|RESULT_HOLD) reason='FAIL consumer integration result lease released';;
  REQ_STOP) reason='FAIL consumer unit native request hold';;
  SCALE_STRIDE) reason='FAIL consumer integration native consumer plan';;
  SCALE_OWNER) reason='FAIL consumer integration math weight/row scale';;
  SNAPSHOT) reason='FAIL consumer integration activation snapshot';;
  MASK) reason='FAIL consumer integration partial result/mask bits';;
  BF16_EARLY) reason='FAIL consumer integration BF16 final/mask';;
  OP_HOLD) reason='FAIL consumer unit math operand hold';;
  PARTIAL_BITS) reason='FAIL consumer integration partial seed snapshot';;
  FAULT_STOP) reason='FAIL consumer integration fault stop adapter';;
  HALTED) reason='FAIL consumer integration cancelled result withdrawn/released';;
  UNEXPECTED) reason='FAIL consumer integration late math response reused ACK';;
  CHECKPOINT) reason='FAIL consumer integration checkpoint exposed before lease completion';;
  START_HOLD) reason='FAIL consumer unit math start hold';;
  FAULT_START) reason='FAIL consumer integration math start fault pulse lost';;
 esac
 if [[ "$result" != 1 ]] || ! rg -Fxq "$reason" "$OUT/mut_$fault.out"; then
  cat "$OUT/mut_$fault.out"; printf 'FAIL mutation unexpected %s exit=%s\n' "$fault" "$result";exit 1
 fi
 printf 'PASS RTL mutation detected %s: %s\n' "$fault" "$reason"
done
python3 prof/check_deepseek_consumer_control.py --record "$OUT"
printf 'E73 PASS consumer control/native/decoder integration; arithmetic mock, no numerical RTL/SoC/timing proof\n'
