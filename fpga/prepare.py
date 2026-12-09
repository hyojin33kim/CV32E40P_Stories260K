#!/usr/bin/env python3
"""Copy the synthesizable RTL to a Windows-visible work directory and write files.tcl.

usage: [PIPE_DIST=1] fpga/prepare.py <work dir; under /mnt/<drive>/... when Windows Vivado is used through WSL>
PIPE_DIST=1 (default) patches the work-dir copy of cv32e40p_fp_wrapper.sv to PipeConfig
DISTRIBUTED (register placement only; the repo RTL and the simulator keep AFTER, which has
the same latency).
Source list = cv32e40p_fpu_manifest.flist minus simulation-only files (bhv/ tracer,
tb wrapper, sim clock gate) + fpga/cv32e40p_clock_gate_fpga.sv + acc/*.sv.
"""
import shutil, sys
from pathlib import Path

W = Path(__file__).resolve().parent.parent
D = Path(sys.argv[1]); D.mkdir(parents=True, exist_ok=True)
rtl = W / 'cv32e40p-master' / 'rtl'
SIM_ONLY = ('bhv/cv32e40p_sim_clock_gate.sv', 'bhv/include/cv32e40p_tracer_pkg.sv', 'bhv/cv32e40p_tb_wrapper.sv')
files, incs = [], []
for line in (W / 'cv32e40p-master' / 'cv32e40p_fpu_manifest.flist').read_text().splitlines():
    line = line.strip()
    if not line or line.startswith('//'): continue
    path = line.replace('${DESIGN_RTL_DIR}', 'rtl').replace('rtl/../', '')
    if path.startswith('+incdir+'):
        p = path[len('+incdir+'):]
        if p.startswith('bhv') or p.startswith('sva'): continue
        incs.append(p)
    elif not any(path.endswith(s) for s in SIM_ONLY):
        files.append(path)
# copy the RTL tree (vendor included) and the accelerator / FPGA sources
if (D / 'rtl').exists(): shutil.rmtree(D / 'rtl')
shutil.copytree(rtl, D / 'rtl')
import os
if os.environ.get('PIPE_DIST', '1') == '1':
    fw = D / 'rtl' / 'cv32e40p_fp_wrapper.sv'
    t = fw.read_text(); assert 'PipeConfig: fpnew_pkg::AFTER' in t
    fw.write_text(t.replace('PipeConfig: fpnew_pkg::AFTER', 'PipeConfig: fpnew_pkg::DISTRIBUTED'))
if os.environ.get('NO_TRIGGERS', '0') == '1':   # debug triggers are unused here; their match logic sat on the 150 MHz critical path (imem address)
    co = D / 'rtl' / 'cv32e40p_core.sv'
    t = co.read_text(); assert 'localparam DEBUG_TRIGGER_EN = 1;' in t
    co.write_text(t.replace('localparam DEBUG_TRIGGER_EN = 1;', 'localparam DEBUG_TRIGGER_EN = 0;'))
(D / 'acc').mkdir(exist_ok=True); (D / 'fpga').mkdir(exist_ok=True)
ACC_FILES = ['gemv_acc.sv', 'vfu_exp2.sv', 'vfu_lane.sv', 'vfu.sv', 'soc_top.sv', 'sram_dp.sv', 'soc_chip.sv', 'chip_axi_top.sv']
if os.environ.get('WITH_DDR', '0') == '1':   # S5b: weights in DDR top (kept out of the board build by default)
    ACC_FILES += ['axi_ext_rd.sv', 'axi_ext_wr.sv', 'chip_axi_ddr_top.sv']
if os.environ.get('DDR_BOARD', '0') == '1':
    if os.environ.get('WITH_DDR') != '1' or os.environ.get('DM') != '1':
        raise SystemExit('DDR_BOARD requires WITH_DDR=1 DM=1')
    ACC_FILES += ['ddr_board_guard.sv', 'chip_axi_ddr_board_top.sv']
for f in ACC_FILES:
    shutil.copy(W / 'acc' / f, D / 'acc' / f)
shutil.copy(W / 'fpga' / 'cv32e40p_clock_gate_fpga.sv', D / 'fpga')
shutil.copy(W / 'fpga' / 'synth.tcl', D)
files += ['fpga/cv32e40p_clock_gate_fpga.sv', 'acc/gemv_acc.sv', 'acc/vfu_exp2.sv', 'acc/vfu_lane.sv', 'acc/vfu.sv', 'acc/soc_top.sv', 'acc/sram_dp.sv', 'acc/soc_chip.sv', 'acc/chip_axi_top.sv']
files += ['acc/' + f for f in ACC_FILES if f in ('axi_ext_rd.sv', 'axi_ext_wr.sv', 'chip_axi_ddr_top.sv', 'ddr_board_guard.sv', 'chip_axi_ddr_board_top.sv')]
if os.environ.get('DM', '0') == '1':   # RISC-V Debug Module + JTAG TAP on pins (dbg/, docs/DEBUG_MODULE.md); synth.tcl needs the token DM_BUILD
    if (D / 'dbg').exists(): shutil.rmtree(D / 'dbg')
    shutil.copytree(W / 'dbg', D / 'dbg')
    for line in (W / 'dbg' / 'dbg_files.f').read_text().splitlines():
        line = line.strip()
        if not line or line.startswith('//'): continue
        if line.startswith('+incdir+'): incs.append(line[len('+incdir+'):]); continue
        files.append(line)   # dmi_jtag_tap.sv: a real TAP on pins, as in the ASIC (no BSCANE2)
for f in files:
    assert (D / f).exists(), f
with open(D / 'files.tcl', 'w') as o:
    o.write('set inc_dirs [list ' + ' '.join(incs) + ']\n')
    for f in files:
        o.write(('read_verilog ' if f.endswith('.v') else 'read_verilog -sv ') + f + '\n')
print(f'{len(files)} files, include dirs {incs} -> {D}')
