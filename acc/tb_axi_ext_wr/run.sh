#!/bin/bash
# Unit test of acc/axi_ext_wr.sv with Verilator. usage: acc/tb_axi_ext_wr/run.sh [extra verilator args, e.g. -DMUT_BUSY_NO_OUT]
set -eu
W=$(cd "$(dirname "$0")/../.." && pwd); cd "$W"
D=${TB_OUT:-$W/.scratch/tb_axi_ext_wr}; rm -rf "$D"; mkdir -p "$D"
verilator --cc --exe --build -j 4 -Wno-fatal -Wno-lint -Wno-style --top-module axi_ext_wr "$@" -Mdir "$D" acc/axi_ext_wr.sv acc/tb_axi_ext_wr/tb.cpp > "$D/build.log" 2>&1 || { tail -20 "$D/build.log"; exit 1; }
rc=0
for s in 1 2 3 4 5 6; do
  case $s in 1) A="1 200000 60 50 20";; 2) A="2 200000 90 90 2";; 3) A="3 200000 20 20 40";; 4) A="4 200000 100 100 0";; 5) A="5 200000 50 10 60";; 6) A="6 200000 80 70 8";; esac
  "$D/Vaxi_ext_wr" $A || rc=1
done
exit $rc
