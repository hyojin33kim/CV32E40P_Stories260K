#!/usr/bin/env bash
# Prepare a NEW work directory. Optionally create/validate the BD; never launch synthesis.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
[[ $# -ge 1 ]] || { echo 'usage: prepare_ddr_board.sh NEW_WORKDIR [--validate]';exit 2; }
WORK=$1
if [[ -e "$WORK" ]] && [[ -n "$(ls -A "$WORK")" ]]; then echo 'work directory must be empty';exit 2;fi
mkdir -p "$WORK"
WITH_DDR=1 DDR_BOARD=1 DM=1 PIPE_DIST=1 python3 "$ROOT/fpga/prepare.py" "$WORK"
cp "$ROOT/fpga/bd/chip_axi_ddr_board_wrap.v" "$ROOT/fpga/bd/build_board_ddr.tcl" "$ROOT/fpga/bd/board_ddr.xdc" "$WORK/"
if [[ "${2:-}" == --validate ]]; then
  cd "$WORK"
  printf '%s\n' "$$" > validate.pid
  "${VIVADO:-$HOME/bin/vivado}" -mode batch -nojournal -log validate.log -source build_board_ddr.tcl > validate.out 2>&1
  rg -Fq 'DDR_BOARD_BD_VALIDATED_ONLY' validate.out
  if rg -q '^ERROR:' validate.out; then echo 'BD validation has errors';exit 1;fi
  echo 'BD validated; synthesis and hardware run not performed'
fi
