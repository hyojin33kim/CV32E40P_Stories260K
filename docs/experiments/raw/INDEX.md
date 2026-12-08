# Raw experiment outputs

Copied from `.scratch` (not tracked by git) by `docs/experiments/archive_raw.py`. The interpretation of each experiment is in `docs/EXPERIMENT_LOG.md`;
this folder only keeps the numbers as they were printed. A file without a description was archived but its meaning was not checked: the
first line is shown instead, do not trust a guess. Files over 200 KB (traces, memory dumps) are not archived because they can be regenerated.

| file | saved | bytes | what it is | first line |
|---|---|---|---|---|
| `a1_overlimit_1024.out` | 11-29 23:35 | 1330 | GEMV mode D at and beyond the 1024-word buffers (15M build obj_soc_big, TEST_BIG=1): 2 limit cases pass, 6 over-limit cases wrong, 1025x1025 filtered (cases 0) (11-23) | `simulator obj_soc_big/Vsoc_top, XBUF=YBUF=1024` |
| `a1_overlimit_512.out` | 11-29 23:35 | 1231 | GEMV mode D at and beyond the 512-word buffers (build obj_soc): limit cases pass, 7 over-limit cases silently wrong (11-23) | `simulator obj_soc/Vsoc_top, XBUF=YBUF=512` |
| `a1_vfu_overlimit.out` | 11-29 23:35 | 1670 | VFU softmax/divsoftmax/softmax2 with chunk length 512, 513, 520, 1024 (buffer 512): 512 passes, longer chunks silently wrong (11-23) | `chunk length 512:` |
| `a3_conc.out` | 11-29 23:35 | 1011 | V-A3: four concurrency scenarios (CPU with GEMV, CPU with VFU, VFU started during GEMV, GEMV started during VFU) (11-24) | `scenario 1: finished=True gemv mismatches 0/128, vfu mismatches 0/512, cpu mismatches 0/256, timeouts gemv=0 v` |
| `a4_p2.out` | 11-29 23:35 | 1548 | acc/tb_a4: register interface boundaries of gemv_acc and vfu, 6 scenarios PASS, mutation caught (11-29) | `# V-A4: acc/tb_a4/run_test.py (6 scenarios), then the mutation (gemv_acc accepts writes while busy; scenario 1` |
| `axi_checks.out` | 11-29 23:35 | 3155 | acc/tb_axi_ext_rd/checks.sh: constraint probes (TD=1/3/6, MAXB>CRED, CRED=8) and five mutation checks (11-23) | `== constraint probes (expected: the unsupported sets fail)` |
| `axi_checks_d7.out` | 11-29 23:35 | 1468 | acc/tb_axi_ext_rd/checks.sh after the parameter assertions: mutation checks all FAIL (detected); the constraint probes were empty in this run (the simulation stops before it prints its result line), fixed afterwards (11-27) | `== constraint probes (expected: the unsupported sets fail)` |
| `axi_ext_rd_1.out` | 11-29 23:35 | 4590 | acc/tb_axi_ext_rd/run.sh, six parameter sets (first set list incl. TD=1): five PASS, TD=1 FAIL (11-23) | `AXI_EXT_RD MAXB=16 CRED=48 TD=8 seeds 0..20: PASS / acc lines 107914, cpu words 6562, bursts 24788, beats 1144` |
| `axi_ext_wr_unit_p1.out` | 11-29 23:35 | 1542 | acc/tb_axi_ext_wr: 6 seeds PASS plus two mutations that are caught (11-29) | `# axi_ext_wr unit test (6 seeds), then the two mutations (each must FAIL)` |
| `b1.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `b2.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `b_fpgagate.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `b_mut.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `b_p2.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `b_p2a.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `board125.out` | 11-29 23:35 | 293 | Vivado log of a PS-connected block design build attempt (Tcl output) | `# if {$bp ne ""} { set_property board_part $bp [current_project]; puts "BOARD_PART $bp" } else { puts "BOARD_P` |
| `board125_final.out` | 11-29 23:35 | 293 | Vivado log of a PS-connected block design build attempt (Tcl output) | `# if {$bp ne ""} { set_property board_part $bp [current_project]; puts "BOARD_PART $bp" } else { puts "BOARD_P` |
| `board125_inproc.out` | 11-29 23:35 | 322 | Vivado log of a PS-connected block design build attempt (Tcl output) | `# if {$bp ne ""} { set_property board_part $bp [current_project]; puts "BOARD_PART $bp" } else { puts "BOARD_P` |
| `board_gui2.out` | 11-29 23:35 | 293 | Vivado log of a PS-connected block design build attempt (Tcl output) | `# if {$bp ne ""} { set_property board_part $bp [current_project]; puts "BOARD_PART $bp" } else { puts "BOARD_P` |
| `boot_events.out` | 11-29 23:35 | 727 | key events of the whole run from the CPU data-port trace (SIM_TRACE_CPU): .bss clear, stack, DONE (11-28); MMIO accesses are not in this trace | `data-port events in the trace: 10067; .bss clear loop: 39 stores` |
| `boot_walkthrough.out` | 11-29 23:35 | 7283 | cycle-by-cycle view of the first 8,000 cycles after reset release: fetch addresses mapped to fw.dis, function segments, first data accesses, g_busy rises (11-28) | `reset released at time 10 (cycle 0); the clock period is 2 time units` |
| `build_axi_ddr.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `build_axi_ddr2.out` | 11-29 23:35 | 13 | (no description recorded) | `BUILD_EXIT=0` |
| `build_nohold.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `chip_ddr2_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr3_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr4_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr5_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr6_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr7_synth.out` | 11-29 23:35 | 1571 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_ddr_synth.out` | 11-29 23:35 | 1570 | Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt) | `66 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_dm.out` | 11-29 23:35 | 1597 | DM build 125 MHz synthesis and implementation summary printed by fpga/run_chip.sh, final RTL (11-26) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `chip_dm120.out` | 11-29 23:35 | 1600 | (no description recorded) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `chip_dm120b.out` | 11-29 23:35 | 1601 | (no description recorded) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `chip_g120.out` | 11-29 23:35 | 1571 | (no description recorded) | `64 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_g120b.out` | 11-29 23:35 | 1572 | (no description recorded) | `64 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `chip_on125_synth.out` | 11-29 23:35 | 1572 | Vivado out-of-context timing summary of the on-chip top at 125 MHz (11-22) | `64 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/ch` |
| `clock_sweep_summary.txt` | 11-29 23:35 | 3646 | DM-included chip_axi_top clock sweep (current RTL): 133 MHz met WNS +0.129 ns, 143 MHz WNS -0.049 ns, 150 MHz WNS -0.155 ns; the worst path starts at the SRAM URAM288 in all three (11-29) | `Vivado 2026.1, out of context, chip_axi_top WITH the Debug Module (DM=1 DM_BUILD, real JTAG TAP), RTL of 11-28` |
| `cpu_lat.txt` | 11-29 23:35 | 1769 | Vivado timing summary for CPU/FPU latency variants (11-15) | `60 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/cv` |
| `cpu_lat2.txt` | 11-29 23:35 | 1778 | Vivado timing summary for CPU/FPU latency variants (11-15) | `60 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/cv` |
| `cpu_pipe.txt` | 11-29 23:35 | 2025 | Vivado timing summary for CPU/FPU pipeline variants (11-15) | `== cpu_grt3` |
| `cpu_pipe2.txt` | 11-29 23:35 | 1383 | Vivado timing summary for CPU/FPU pipeline variants (11-15) | `== DISTRIBUTED addmul 4 others 6` |
| `cpu_rt.txt` | 11-29 23:35 | 1121 | Vivado timing summary (11-15) | `60 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/cv` |
| `ddr_p2_120.out` | 11-29 23:35 | 1572 | (no description recorded) | `67 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/dd` |
| `ddr_p2_120_route_summary.txt` | 11-29 23:35 | 2978 | (no description recorded) | `Vivado 2026.1, out of context, chip_axi_ddr_top P2 layout (DDR_WIN 2 MiB, SRAM_LINES 8192 = 128 KiB, AXI write` |
| `ddr_wr120.out` | 11-29 23:35 | 1571 | (no description recorded) | `67 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/dd` |
| `ddr_wr120_route_summary.txt` | 11-29 23:35 | 3253 | chip_axi_ddr_top with the AXI write master at 120 MHz: routed WNS +0.164 ns, timing met (11-29) | `Vivado 2026.1, out of context, chip_axi_ddr_top (weights and KV window in DDR, with the AXI write master axi_e` |
| `deepseek128_e32.out` | 12-06 22:11 | 5136 | E32: P2 128 KiB SRAM chunk packing, 24 cases, four firmware faults, three legacy compatibility cases (12-06) | `E32: P2 2 MiB DDR / 128 KiB SRAM component tests; synthetic data, not full model execution.` |
| `deepseek_backend_e41.out` | 12-08 07:31 | 768 | E41 offline backend corpus/comparator: 37 candidates, 20 faults; no GPU execution | `OFFLINE MIRROR PASS {'quant': 24, 'dot': 4, 'attention': 9}` |
| `deepseek_backend_gpu_probe.out` | 12-08 07:29 | 48 | E41 read-only GPU model/driver/memory/compute capability query outside sandbox | `NVIDIA GeForce RTX 3060, 610.88, 12288 MiB, 8.6` |
| `deepseek_buffers_e43.out` | 12-08 17:45 | 4843 | E43 selected buffer lifetimes/placement: 48 proposals, 9 mutations; no runtime/RTL | `E43 PLANS PASS 48; event continuity/HC overlap/output preservation/dedicated pools/E36 roles` |
| `deepseek_contract_e35.out` | 12-07 22:14 | 3839 | E35: native C global softmax/AV carry; normal35 + legacy host9, archived E33 dump1, nine source faults, invalid input10; no new RTL execution (12-07) | `E35 native host C attention chunk contract; no new RTL/model execution.` |
| `deepseek_heads_e33.out` | 12-06 22:53 | 11532 | E33: shared-KV head reuse/score spill, CPU AV 9 + GEMV AV 4 cases, seven firmware mutations and SRAM calculation (12-06) | `E33 synthetic FP32 shared-KV component profile; no full model/640-row execution.` |
| `deepseek_memory_e42.out` | 12-08 16:45 | 805 | E42 named memory accounting: activation/cache writes/score/concat/liveness; 11 mutations, no runtime/RTL | `E42 ACCOUNTING PASS {'matrix': 18, 'cache': 4, 'vector': 3, 'score': 8, 'liveness': 8, 'envelopes': 24}` |
| `deepseek_numeric_e40.out` | 12-07 23:57 | 651 | E40 candidate C/Python numeric policy: O0/O2 formats/quant/dot/online attention and 9 mutations; GPU unverified | `CACHED SOURCE AUDIT PASS` |
| `deepseek_quick_e31.out` | 12-06 21:38 | 7954 | E31: existing reproduce.sh quick regression on c08b219 RTL, 50/50 OK and exit 0; full console output (12-06) | `E31: ./reproduce.sh quick on c08b219 RTL; local profiling tests do not modify RTL or production firmware.` |
| `deepseek_requirements_e37.out` | 12-07 23:05 | 3657 | E37: integrated requirements draft; 12 envelopes/72 target assumptions/8 tiles/12 draft requirements, five source faults; no system measurement (12-07) | `E37 integrated requirements draft and accounting envelopes; no system token/s measurement.` |
| `deepseek_sizing_e34.out` | 12-07 21:40 | 3681 | E34: analytical 512/640-row, 64-head SRAM/traffic/latency base terms; 288 capacity and 486 rate scenarios, five source faults; no RTL execution (12-07) | `E34 analytical attention capacity and latency base terms; no model or RTL execution.` |
| `deepseek_source_audit_e39.out` | 12-07 23:40 | 6273 | E39: approved source7/107164 B, real blob/SHA256/config31/AST checks; five semantic/five requirement faults; no upstream execution (12-07) | `E39 approved source static audit. Seven source bodies downloaded outside repository; no upstream import/execut` |
| `deepseek_source_prep_e38.out` | 12-07 23:24 | 4698 | E38: source-audit preparation only, HEAD metadata7/107164 B, synthetic fixture31 fields, nine faults/three guards; no real source body download or audit (12-07) | `E38 preparation only. Remote HEAD metadata, no source body download or actual source audit.` |
| `deepseek_static_e29.out` | 12-06 21:01 | 4293 | E29: static decode inventory and arithmetic fault checks; no model, GPU, or RTL execution (12-06) | `STATIC CHECK PASS (not model/RTL verification)` |
| `deepseek_supply_e36.out` | 12-07 22:50 | 2732 | E36: hypothetical supply/SRAM/launch schedule, 176 scenarios, 72 closed forms, E33 observations11, seven source faults; no new RTL execution (12-07) | `E36 hypothetical attention supply schedule, not measured hardware performance.` |
| `deepseek_tiles_e30.out` | 12-06 21:35 | 7271 | E30: 54 existing-RTL synthetic GEMV/row-access cases and three firmware mutations, with build/source hashes (12-06) | `E30: unchanged-RTL synthetic tile and row-access sweep; not DeepSeek model execution.` |
| `dm120_route_summary.txt` | 11-29 23:35 | 2853 | chip_axi_top WITH the Debug Module at 120 MHz (guards and observation registers in): routed WNS -3.114 ns (timing fails), worst path trigger match register to imem BRAM address, 8.8 ns of which 7.2 ns is routing (11-28) | `Vivado 2026.1, out of context, chip_axi_top WITH the Debug Module (DM=1 DM_BUILD), 120 MHz (8.333 ns), fpga/ru` |
| `dm120b_route_summary.txt` | 11-29 23:35 | 3063 | chip_axi_top WITH the Debug Module at 120 MHz after the E17 fixes (clock gate pass-through, imem port select by rst_ni, real JTAG TAP): routed WNS +0.752 ns, timing met (11-28) | `Vivado 2026.1, out of context, chip_axi_top WITH the Debug Module (DM=1 DM_BUILD, real JTAG TAP on pins), 120 ` |
| `dm_chip_route_summary.txt` | 11-29 23:35 | 1840 | RISC-V Debug Module build at 125 MHz: routed timing summary (WNS +0.110 ns), utilization, synthesis LUT/register lines (11-26) | `Vivado 2026.1, out of context, chip_axi_top, 125 MHz (8.0 ns), DM=1 fpga/run_chip.sh DM_BUILD, final RTL (v3),` |
| `dm_sim.out` | 11-29 23:35 | 1211 | (no description recorded) | `loaded` |
| `dm_sim_e17.out` | 11-29 23:35 | 1211 | dbg/tb_dm after the E17 RTL changes: PASSED, 0 check failures (11-28) | `loaded` |
| `drv_rtl.out` | 11-29 23:35 | 423 | (no description recorded) | `NS running 100000 cycles, 2 s, 60569 cycles/s` |
| `exp2_q1.out` | 11-29 23:35 | 188 | exhaustive vfu_exp2 check, one quarter of the 2^32 input patterns per file (RTL vs opta/exp2q.h), with wall time (11-25) | `268435456 checked` |
| `exp2_q2.out` | 11-29 23:35 | 188 | exhaustive vfu_exp2 check, one quarter of the 2^32 input patterns per file (RTL vs opta/exp2q.h), with wall time (11-25) | `268435456 checked` |
| `exp2_q3.out` | 11-29 23:35 | 188 | exhaustive vfu_exp2 check, one quarter of the 2^32 input patterns per file (RTL vs opta/exp2q.h), with wall time (11-25) | `268435456 checked` |
| `exp2_q4.out` | 11-29 23:35 | 188 | exhaustive vfu_exp2 check, one quarter of the 2^32 input patterns per file (RTL vs opta/exp2q.h), with wall time (11-25) | `268435456 checked` |
| `fpfmt_repro.txt` | 12-01 15:09 | 672 | FMT lines of the minimal xsim reproduction fpga/xsim/tb_fpfmt.sv (variable index gives exp=7/bias=63 for every format) | `FMT f=0  A(var idx) exp=7 man=7 bias=63 / B exp=7 / C exp=8 / expected exp 8` |
| `fpga_gate_check.out` | 11-29 23:35 | 290 | soc_chip built with the FPGA pass-through clock gate: dumps and cycles identical to the latch model at ctx 1, 128, 512 (11-29) | `3` |
| `fpu_after.out` | 11-29 23:35 | 339 | xsim FPU test (1,402 vectors) before the workaround: RTL 671/1402 (MUL 301, I2F 201, ADD 229 wrong), synthesized netlist 1402/1402 (11-22) | `1402 vectors -> /mnt/e/fpga_work/fpu_test` |
| `fpu_net.out` | 11-29 23:35 | 313 | same experiment, netlist run repeated: RTL 671/1402, netlist 1402/1402 (11-22) | `1402 vectors -> /mnt/e/fpga_work/fpu_test` |
| `fpu_workaround.out` | 11-29 23:35 | 221 | xsim FPU test with xsim_workaround.py: RTL 1402/1402, netlist 1402/1402 (11-22) | `1402 vectors -> /mnt/e/fpga_work/fpu_test` |
| `fpu_xsim_new.out` | 11-29 23:35 | 3681 | extended FPU vectors (3,896), first xsim run: RTL line is a STALE cached result (1402/3896, meaningless), netlist 3896/3896 (11-23) | `already patched /mnt/e/fpga_work/fpu_test/rtl/vendor/pulp_platform_fpnew/src/fpnew_pkg.sv` |
| `fpu_xsim_new2.out` | 11-29 23:35 | 425 | extended FPU vectors, stale files removed: xsim RTL 3896/3896, netlist 3896/3896 (11-23) | `already patched /mnt/e/fpga_work/fpu_test/rtl/vendor/pulp_platform_fpnew/src/fpnew_pkg.sv` |
| `fpu_xsim_stream.out` | 11-29 23:35 | 1103 | xsim FPU test with the stream mode: RTL and netlist, single and stream, all 3896/3896, stream statistics per group (11-24) | `already patched /mnt/e/fpga_work/fpu_test/rtl/vendor/pulp_platform_fpnew/src/fpnew_pkg.sv` |
| `fpuv_run.out` | 11-29 23:35 | 1012 | Verilator, extended FPU vectors: single and stream mode x two pipeline configs, all 3896/3896, stream statistics (11-23) | `FPU_VERILATOR 3896 vectors done` |
| `func_scan.out` | 11-29 23:35 | 449 | fpga/xsim/func_scan.py: functions reading module signals (V-G1): 0 in the synthesized files, 1 in the pre-fix vfu.sv (positive control) (11-29) | `# real synthesis file set (DDR top, 67 files)` |
| `g120_route_summary.txt` | 11-29 23:35 | 2120 | plain chip_axi_top (no Debug Module) at 120 MHz with the guards and observation registers: routed WNS +0.191 ns, utilization, peak memory 13.1 GB (11-28) | `Vivado 2026.1, out of context, chip_axi_top without the Debug Module, 120 MHz (8.333 ns), fpga/run_chip.sh, RT` |
| `g120b_route_summary.txt` | 11-29 23:35 | 2980 | chip_axi_top without the Debug Module at 120 MHz after the E17 fixes: routed WNS +0.673 ns, timing met (11-28) | `Vivado 2026.1, out of context, chip_axi_top without the Debug Module, 120 MHz (8.333 ns), after E17 (clock gat` |
| `kvddr_p0.out` | 11-29 23:35 | 1220 | acc/tb_kvddr/run_test.py: attention QK/AV reads of a KV cache in DDR, layout [t][kv_dim] vs head-major, ctx 128 and 512, plus on-chip reference: ctx 512 268,536 vs 183,496 vs 169,176 cycles (11-28) | `DDR model: latency 40, 12.8 B/cycle` |
| `kvwr_p1.out` | 11-29 23:35 | 864 | acc/tb_kvwr: CPU stores then accelerator and CPU reads, hold ON passes, hold OFF fails, at write latency 20 and 300 (11-29) | `## SIM_DDR_WLAT=20, hold OFF (mutation, must FAIL)` |
| `m15_eval.out` | 11-29 23:35 | 1033 | m15/eval15.py: Stories15M, int8 weights and Option A against fp32 llama2.c (4 prompts x 255 steps); Option A with the 260K constant OPTA_K fails (nll +0.77), with OPTA_K for head_size 48 it matches fp32 (11-29) | `prompt bos: 1 prompt tokens, 255 scored steps, fp32 greedy stream starts [9038, 2501, 263, 931, 29892, 727, 47` |
| `m15_eval_k48.out` | 11-29 23:35 | 546 | (no description recorded) | `stories15M.bin: 4 prompts, 255 steps each, against fp32 llama2.c` |
| `m15_ref_tokens.out` | 11-29 23:35 | 377 | m15/ref15.c on stories15M.bin: config and 24 greedy tokens from the start token (11-29) | `# m15/ref15.c on stories15M.bin (cc -O2 -ffp-contract=off), greedy from token 1, 24 steps` |
| `net_lint.out` | 11-29 23:35 | 2640 | Verilator lint of the post-synthesis soc_chip netlist with the UNISIM models: successive attempts (deassign, specify, tri-state errors), the last ones ran out of memory (11-24) | `%Error-BADVLTPRAGMA: /home/hyojinkim/work/3_Company_PJT/CSO/Server/LLM/CV32E40P_Stories260K/.claude/worktrees/` |
| `net_lint2.out` | 11-29 23:35 | 770 | Verilator lint of the post-synthesis soc_chip netlist with the UNISIM models: successive attempts (deassign, specify, tri-state errors), the last ones ran out of memory (11-24) | `%Error-BADVLTPRAGMA: /home/hyojinkim/work/3_Company_PJT/CSO/Server/LLM/CV32E40P_Stories260K/.claude/worktrees/` |
| `net_lint3.out` | 11-29 23:35 | 31248 | Verilator lint of the post-synthesis soc_chip netlist with the UNISIM models: successive attempts (deassign, specify, tri-state errors), the last ones ran out of memory (11-24) | `%Warning-TIMESCALEMOD: /home/hyojinkim/work/3_Company_PJT/CSO/Server/LLM/CV32E40P_Stories260K/.claude/worktree` |
| `net_lint5.out` | 11-29 23:35 | 667 | Verilator lint of the post-synthesis soc_chip netlist with the UNISIM models: successive attempts (deassign, specify, tri-state errors), the last ones ran out of memory (11-24) | `%Warning-TIMESCALEMOD: /home/hyojinkim/work/3_Company_PJT/CSO/Server/LLM/CV32E40P_Stories260K/.claude/worktree` |
| `net_speed_a.out` | 11-29 23:35 | 1222 | xsim run of the post-synthesis netlist: wall time and the license error (11-24) | `wall time 211 s (vivado project creation, elaboration and simulation)` |
| `notrig.txt` | 11-29 23:35 | 624 | DDR top run with and without trigger cells (NO_TRIGGERS option), cycle counts (11-22) | `build exit=0` |
| `npu_perf.out` | 11-29 23:35 | 715 | DONE cycles and PERF counters of image_1/128/512 on the board-top simulation, the data of the NPU scaling analysis (11-27) | `== image_1 (ctx 1), board-top simulation obj_axi, 11-27` |
| `p1_regress.out` | 11-29 23:35 | 3056 | regressions after the P1 integration: axi_ext_rd unit test, P0 kvddr numbers, DDR board-flow images (11-29) | `# axi_ext_rd unit test after the hold_i port was added` |
| `p2_latency.out` | 11-29 23:35 | 1548 | P2 layout (weights and KV cache in DDR, 128 KiB SRAM) vs the weights-only DDR layout at DDR read latency 40 and 80 (11-29) | `# on-chip layout reference (chip_full_opta_d2, Verilator soc_chip, firmware step cycles): ctx1 148,262 ctx128 ` |
| `p5_logits_ddr.out` | 11-29 23:35 | 923 | P5: chunked classifier with logits kept in a DDR array (-DLOGITS_DDR) on Stories260K: bit-exact, mutation fails, +2.0..4.8 % cycles (11-29) | `# P2_LOGITS=1 acc/tb_p2/run_p2.py 1 128 512   (-DLOGITS_DDR, LCH 128, logits array at DDR 0x1a0000)` |
| `p5_w8_logits.out` | 11-29 23:35 | 707 | P5: int8 chunked classifier with logits in a DDR array vs one big call on Stories260K: bit-exact, LCH 96 edge case, mutation fails (11-29) | `# acc/tb_p2/run_p5_w8.py 1 128   (W8 firmware, DDR layout; plain = one classifier call, logits in SRAM; chunk ` |
| `pv2a.txt` | 11-29 23:35 | 1781 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `pv2b.txt` | 11-29 23:35 | 1788 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `pv2c.txt` | 11-29 23:35 | 1783 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `pv2d.txt` | 11-29 23:35 | 1783 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `pv3_v3a.txt` | 11-29 23:35 | 1781 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `pv3_v3b.txt` | 11-29 23:35 | 1787 | Vivado timing summary of a VFU/SoC variant (11-15) | `/ region / ctx1 cycles (%) / ctx128 cycles (%) / ctx512 cycles (%) / ctx512 reads W/KV/act (words) /` |
| `r8all.txt` | 11-29 23:35 | 801 | accelerator profile of a single step (JSON, 11-13/14) | `{` |
| `r8attn.txt` | 11-29 23:35 | 787 | accelerator profile of a single step (JSON, 11-13/14) | `{` |
| `r8attn2.txt` | 11-29 23:35 | 787 | accelerator profile of a single step (JSON, 11-13/14) | `{` |
| `repro_d7.out` | 11-29 23:35 | 5513 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_dbgprobe.out` | 11-29 23:35 | 5513 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_dm.out` | 11-29 23:35 | 5513 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_e17.out` | 11-29 23:35 | 5513 | reproduce.sh quick after the E17 RTL changes: 42/42 OK, cycles +0 (11-28) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_g.out` | 11-29 23:35 | 5513 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_quick.txt` | 11-29 23:35 | 2111 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU+accelerator SoC)` |
| `repro_quick2.txt` | 11-29 23:35 | 2111 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU+accelerator SoC)` |
| `repro_quick3.txt` | 11-29 23:35 | 3098 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_quick4.txt` | 11-29 23:35 | 3440 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `repro_standard.txt` | 11-29 23:35 | 3841 | reproduce.sh output (build, regression, profiles, VFU test) | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `reproduce_quick.out` | 11-29 23:35 | 5513 | reproduce.sh quick output | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `reproduce_quick2.out` | 11-29 23:35 | 5513 | reproduce.sh quick output | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `reproduce_quick3.out` | 11-29 23:35 | 5513 | reproduce.sh quick output | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `reproduce_quick4_final.out` | 11-29 23:35 | 5558 | reproduce.sh quick output | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `reproduce_quick5_merged.out` | 11-29 23:35 | 5558 | reproduce.sh quick output | `=== build simulators (CPU, CPU profiler, CPU + accelerator SoC)` |
| `soc_v2.txt` | 11-29 23:35 | 1482 | Vivado timing summary of the SoC v2 variant (11-15) | `60 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include'] -> /mnt/e/fpga_work/so` |
| `sweep75_done.txt` | 11-29 23:35 | 13 | (no description recorded) | `SWEEP75_DONE` |
| `sweep_ddr.txt` | 11-29 23:35 | 4168 | DDR sweep ddr_full_opt (speedup vs ideal-memory SW baseline, OVH=4) (11-14) | `# DDR sweep `ddr_full_opt` (speedup vs ideal-memory SW baseline; OVH=4)` |
| `sweep_dm_6.667.out` | 11-29 23:35 | 1604 | (no description recorded) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `sweep_dm_7.0.out` | 11-29 23:35 | 1602 | (no description recorded) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `sweep_dm_7.5.out` | 11-29 23:35 | 0 | (no description recorded) | `` |
| `sweep_dm_7.5b.out` | 11-29 23:35 | 1603 | (no description recorded) | `84 files, include dirs ['rtl/include', 'rtl/vendor/pulp_platform_common_cells/include', 'dbg/common_cells/incl` |
| `sweep_done.txt` | 11-29 23:35 | 11 | (no description recorded) | `SWEEP_DONE` |
| `tb_dm.out` | 11-29 23:35 | 1138 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm6.out` | 11-29 23:35 | 824 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm6b.out` | 11-29 23:35 | 824 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm6c.out` | 11-29 23:35 | 824 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm6d.out` | 11-29 23:35 | 824 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm_bp.out` | 11-29 23:35 | 927 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm_eb.out` | 11-29 23:35 | 873 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm_mut.out` | 11-29 23:35 | 1356 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tb_dm_step.out` | 11-29 23:35 | 838 | Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26) | `loaded` |
| `tiled_verify.txt` | 11-29 23:35 | 738 | pre-tiled weights (CTRL bit2) GEMV test (11-22) | `soc_top build exit=0` |
| `trace_compare.txt` | 11-29 23:35 | 160 | Verilator CPU data-port trace of 200k cycles: 20,133 events (11-23) | `trace build exit=0` |
| `trace_compare2.txt` | 11-29 23:35 | 198 | first xsim-vs-Verilator trace compare: first difference was a store response (Verilator 0 vs xsim x), later shown to be a don't care (11-23) | `4562 .scratch/trv/trace_xsim.txt` |
| `v_f2_flags.out` | 12-01 11:19 | 1563 | V-F2: CPU FPU exception flags vs the host IEEE arithmetic, 3896 vectors x 4 configurations, plus the mutations of the check (11-30) | `# V-F2: FPU exception flags, fpga/xsim/run_fpu_verilator.sh (3896 vectors, both PipeConfig variants, one at a ` |
| `v_p3_maxb.out` | 12-01 11:19 | 9740 | V-P3: AXI_MAXB / CRED / EQ sweep on the DDR layout (run_p2.py ctx 128 512, DDR latency 40 and 80); the gain comes from CRED, not burst length (11-30) | `# V-P3: AXI_MAXB / CRED sweep on the DDR layout (acc/tb_p2/run_p2.py ctx 128 512, SIM_DDR_LAT 40 and 80); raw ` |
| `v_r1_isa.out` | 12-01 16:22 | 14971 | V-R1: riscv-arch-test 2.7.4 I, M, C, F on the CPU simulator: 218 of 219 pass, cebreak-01 times out, mutation checks (12-01) | `# V-R1: riscv-arch-test 2.7.4 (riscv-non-isa/riscv-arch-test, tag 2.7.4, commit 96e3589) I, M, C, F on obj_isa` |
| `vfu_test_big.txt` | 11-29 23:35 | 1671 | VFU unit test output (mismatch counts, software and hardware cycles) | `{'test': 'exp', 'seed': 0, 'n': 65536, 'mismatches': 0, 'sw_cycles': 9261117, 'hw_cycles': 4111332}` |
| `vfu_test_l4.txt` | 11-29 23:35 | 2103 | VFU unit test output (mismatch counts, software and hardware cycles) | `{'test': 'exp', 'seed': 0, 'n': 65536, 'mismatches': 0, 'sw_cycles': 9269325, 'hw_cycles': 2972919}` |
| `vg7.out` | 11-29 23:35 | 1738 | V-G7: three full-chip xsim runs (A no patch, B rd_ok only, C FPU table only), MAXCYC=600000: A and C no DONE, B DONE 149,074 cycles dump differs 5,718 bytes (11-25) | `== A no workaround  start 16:33:48` |
| `vg7_a_unbounded.out` | 11-29 23:35 | 31876 | first V-G7 run of step A, MAXCYC did not take effect (env var not passed to Windows vivado): ran about 3 h to 85M cycles before it was stopped, no result (11-25) | `INFO: [Common 17-3922] A valid Vivado Design Suite BASIC license has been detected. Your current license is ac` |
| `vt_v3a.txt` | 11-29 23:35 | 534 | VFU unit test output (v3 variants, 11-15) | `{'test': 'exp', 'seed': 0, 'n': 4096, 'mismatches': 0, 'sw_cycles': 650897, 'hw_cycles': 192087}` |
| `vt_v3b.txt` | 11-29 23:35 | 534 | VFU unit test output (v3 variants, 11-15) | `{'test': 'exp', 'seed': 0, 'n': 4096, 'mismatches': 0, 'sw_cycles': 650897, 'hw_cycles': 264381}` |
| `w8_acc.out` | 11-29 23:35 | 828 | int8 weight (I1) end-to-end run result (JSON, 11-21) | `{` |
| `w8_acc64.out` | 11-29 23:35 | 1144 | int8 weight (I1) end-to-end run result (JSON, 11-21) | `{` |
| `w8_os.out` | 11-29 23:35 | 675 | int8 weight (I1) end-to-end run result (JSON, 11-21) | `{` |
| `xsim_ddr_full.out` | 11-29 23:35 | 1282 | (no description recorded) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_ddr_full_e20.out` | 11-29 23:35 | 1779 | Vivado xsim of chip_axi_ddr_top in the P2 layout (image ctx 1) compared with Verilator: logits and KV cache equal (11-29) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_ddr_quick.out` | 11-29 23:35 | 1298 | (no description recorded) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_fix.out` | 11-29 23:35 | 1767 | full-chip xsim with the FPU workaround only: run was stopped after about 15 h without reaching DONE (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_full.out` | 11-29 23:35 | 828 | full-chip xsim with both workarounds: DONE run_cycles=157433, dump equal to Verilator (sim.cpp 157437) (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_full_after_tbnet.out` | 11-29 23:35 | 828 | full-chip RTL xsim rerun after the tb_chip.sv changes for the netlist: DONE run_cycles=157433, dump equal to Verilator (11-24) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_hang_window_trace.txt` | 12-01 15:09 | 20146 | xsim trace of cycles 9900..10300: instruction fetch (IF), VFU state (VFU) and the x_req term probe (XSPROBE); shows x_req=0 while every term is 1 | `9909 IF a=01000ec8` |
| `xsim_net_license_error.txt` | 11-29 23:35 | 300 | the xsim error that stops the post-synthesis full-chip simulation: BASIC license, 107,091 instances > 50,000 allowed (11-24) | `ERROR: The current Vivado Simulator license tier you have, BASIC, does not meet the requirement to run the num` |
| `xsim_pc.out` | 11-29 23:35 | 185 | run that produced the instruction fetch trace (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_probe.out` | 11-29 23:35 | 185 | run that produced the XSPROBE lines (x_req terms) (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_trace.out` | 11-29 23:35 | 185 | xsim trace run of the first 200k cycles (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
| `xsim_vfu.out` | 11-29 23:35 | 185 | run that produced the VFU state trace (11-23) | `FIXCLK: 15 always blocks reclocked to forever_cpuclk` |
