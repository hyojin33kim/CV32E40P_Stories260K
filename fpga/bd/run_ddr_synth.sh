#!/usr/bin/env bash
# One Vivado, fresh directory, explicit stage. Does not generate/program a bitstream.
set -euo pipefail
[[ $# -ge 1 && $# -le 2 ]] || { echo 'usage: bash fpga/bd/run_ddr_synth.sh NEW_WORKDIR [synth|route|prepare]'; exit 2; }
ROOT=$(cd "$(dirname "$0")/../.." && pwd)
WORK=$1
STAGE=${2:-synth}
case "$STAGE" in synth|route|prepare) ;; *) echo 'invalid stage'; exit 2;; esac
[[ ! -e "$WORK" ]] || { echo 'work directory must not exist'; exit 2; }
bash "$ROOT/fpga/bd/prepare_ddr_board.sh" "$WORK"
cp "$ROOT/fpga/bd/synth_board_ddr.tcl" "$WORK/"
(
  cd "$ROOT"
  git rev-parse HEAD
  git diff -- fpga/bd
) > "$WORK/build_source.txt"
(
  cd "$WORK"
  find rtl acc dbg fpga -type f -print0 | sort -z | xargs -0 sha256sum
  sha256sum files.tcl chip_axi_ddr_board_wrap.v build_board_ddr.tcl board_ddr.xdc synth_board_ddr.tcl
) > "$WORK/source_sha256.txt"
if [[ "$STAGE" == prepare ]]; then
  echo "PREPARED_ONLY: $WORK; no Vivado invoked"
  exit 0
fi
cd "$WORK"
printf '%s\n' "$$" > runner.pid
date -u +%FT%TZ > started_utc.txt
trap 'result=$?; printf "%s\n" "$result" > exit_code.txt; date -u +%FT%TZ > finished_utc.txt' EXIT
VIVADO=${VIVADO:-$HOME/bin/vivado}
set +e
"$VIVADO" -mode batch -nojournal -log synth.log -source synth_board_ddr.tcl -tclargs "$STAGE" > synth.out 2>&1
RC=$?
set -e
printf '%s\n' "$RC" > vivado_exit_code.txt
[[ $RC -eq 0 ]] || { tail -40 synth.out; exit "$RC"; }
if rg -q '^ERROR:' synth.out; then echo 'Vivado reported errors'; exit 1; fi
[[ -s out/post_synth.dcp && -s out/timing_synth.rpt && -s out/util_synth.rpt ]] || { echo 'synthesis artifacts missing'; exit 1; }
rg -Fq 'DDR_BOARD_SYNTH_COMPLETE' synth.out
if [[ "$STAGE" == route ]]; then
  [[ -s out/post_route.dcp && -s out/timing_route.rpt && -s out/util_route.rpt ]] || { echo 'route artifacts missing'; exit 1; }
  rg -Fq 'DDR_BOARD_ROUTE_COMPLETE' synth.out
fi
echo "DDR_BOARD_BUILD_FINISHED stage=$STAGE; inspect reports; not a timing PASS declaration"
