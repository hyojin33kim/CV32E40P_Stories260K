#!/usr/bin/env python3
"""Copies the raw output of experiments from the untracked scratch folder (.scratch) into docs/experiments/raw (tracked) and rewrites
docs/experiments/raw/INDEX.md. Run it after every experiment (rule R12 in docs/LESSONS_LEARNED.md): .scratch is not in git and is the only
place where most raw numbers exist.
 - commit-message drafts (msg*.txt), build logs (*.log), files over 200 KB and binary files are skipped (large traces and memory dumps are regenerable);
 - a file is copied again when it changed (newer mtime or different size);
 - files outside .scratch worth keeping are listed in EXTRA below (name in raw/ -> producer of the content).
The "what is this" column of INDEX.md comes from DESC (known files); for the rest it shows the first line of the file and says that no description exists.
usage: python3 docs/experiments/archive_raw.py [--only scratch_basename ...]"""
import argparse
import re
import shutil
import time
from pathlib import Path

W = Path(__file__).resolve().parents[2]
S = W / '.scratch'
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--only', nargs='+', help='archive only these scratch basenames; omit to keep the original all-files behavior')
args = parser.parse_args()
if args.only and any(Path(n).name != n for n in args.only):
    parser.error('--only expects basenames, not paths')
selected = set(args.only) if args.only else None
R = W / 'docs' / 'experiments' / 'raw'
R.mkdir(parents=True, exist_ok=True)
MAX = 200_000

# exact file name or prefix (ending with *) -> description. Only what is known for sure; everything else is listed without one.
DESC = {
    'deepseek_decode_e91.out': 'E91 real FP4 decoder in the E86 shell: DDR->DMA->SRAM->decoder->SRAM->DMA->DDR bit-exact vs independent oracle, K32/96/512, 5 rejected decodes, soft reset during decode, mutants 9/9, E86-E89 regression unchanged; no lease, seed 1 only; halted mutant dropped',
    'deepseek_shell_shared_e90.out': 'E90 step1 shared SRAM store in the E86 shell (DMA only client): per-word permit failed E86 DMA 4 seeds, cause check with allow=1, final E86 DMA/E87 CPU/E88 reset+4 RTL mutants/E89 suite all pass; E86/E87 mutations not re-run; decoder/consumer tied idle',
    'deepseek_shared_store_e89.out': 'E89 shared bridge+arbiter+SRAM with real FP4 decoder: latency1/3/8 x4 seeds, lint0, 14/14 detected RTL mutants, 2 undetected listed and not credited; unit scope, not wired into E86 shell',
    'deepseek_reset_e88.out': 'E88 final actual CPU/DM/R0/DDR5/SRAM warm reset: four seeds,14cases each/52warm resets;4semantic RTL mutants; bounded warm scope only',
    'deepseek_reset_diagnostics_e88.out': 'E88 labeled actual CASE/counter/property failure excerpts and model ERROR/WARN/REF',
    'deepseek_reset_cpu_regression_e88.out': 'E88 shared E87 CPU/DM/FW four-seed regression with current source hashes',
    'deepseek_reset_unit_e88.out': 'E88 real warm reset RTL unit90 checks: quiet/fault/epoch/pulse/cause/late fault hold',
    'deepseek_reset_unit_mut_e88.out': 'E88 unit real early-flush RTL mutation: compiled then unsafe drain assertion exit1; not compile/timeout credit',
    'deepseek_reset_lint_e88.out': 'E88 new warm reset module strict -Wall lint exit0; not whole core/backend or synthesis',
    'deepseek_reset_redundant_mut_e88.out': 'E88 rejected equivalent mutation: removing bridge quiet alone stayed protected by fabric quiet, exit0; not counted as detected; replaced by pulse loss',

    'deepseek_cpu_e87.out': 'E87 actual CPU/DM/FW control + E86 DMA/SRAM + E85 DDR5: final four baseline seeds/five semantic RTL mutants; bounded A4, no whole-chip signoff',
    'deepseek_cpu_diagnostics_e87.out': 'E87 labeled raw FW counts and semantic failures; independent model ERROR/WARN/REF',
    'deepseek_cpu_doorbell_prefx_e87.out': 'E87 pre-fix seed7: admission ready changed between FW polling and doorbell; request lost, FW watchdog fail; fixed pending VALID',
    'deepseek_cpu_tag_prefx_e87.out': 'E87 initial FW failure: reset epoch requires tag1; old tag4 rejected by unchanged R0 contract',

    'deepseek_ddr5_dma_e86.out': 'E86 real R0 frontend/DMA + DDR5 controller/pin model + actual SRAM: four seeds and eight semantic RTL mutants; bounded A3, no CPU/FW/chip signoff',
    'deepseek_ddr5_dma_diagnostics_e86.out': 'E86 raw counts, PASS/FAIL excerpts and independent model ERROR/WARN/REF counts',
    'deepseek_ddr5_dma_axi_regression_e86.out': 'E86 shared AXI generator regression, four seeds; E85 semantic mutation proof remains separate',
    'deepseek_ddr5_dma_lint_e86.out': 'E86 standalone common DMA/SRAM subsystem strict lint; unused-signal/empty-pin waivers; not generated DDR backend',
    'deepseek_ddr5_dma_define_lint_e86.out': 'E86 subsystem SYNTHESIS define lint, not actual synthesis or STA',

    'deepseek_ddr5_axi_e85.out': 'E85 actual AXI128 guard/FIFO4/native128-64/DDRC/SimPHY/pinmodel:4seeds write528/read520 incl124expectederrors;580560modelbytechecks;6semantic RTLmutations; no CPU/DMA/chip/ASIC PHY proof',
    'deepseek_ddr5_axi_diagnostics_e85.out': 'E85 labeled raw excerpts of AXI baseline counts, actual bad-response/held-valid/data mutation failures, and independent model ERROR/WARN counts',
    'deepseek_ddr5_axi_native_regression_e85.out': 'E85 shared-generator native64 regression:4seeds each1703write/read/modelchecks passed; E84 mutation proof remains separate',
    'deepseek_ddr5_guard_lint_e85.out': 'E85 standalone axi_ddr_guard strict -Wall lint exit0; not whole generated DDR backend or synthesis',
    'deepseek_ddr5_guard_define_lint_e85.out': 'E85 standalone guard strict lint with SYNTHESIS define exit0; elaboration only, not actual synthesis/STA',
    'deepseek_ddr5_native_e84.out': 'E84 actual controller/SimPHY/pin DRAM native64: 4 seeds each1703write/read/storecheck and REF101, ERROR/WARN0;4 completed numeric RTL mutations; simulation PHY corrections, no AXI/chip/ASIC PHY proof',
    'deepseek_ddr5_native_diagnostics_e84.out': 'E84 labeled diagnostic excerpts: independent model storage exposes E83 TX/RX shifts; zero-mask DFIff/DMI1; fixed 16word/reset and final multi-seed/model/mutation counts',
    'deepseek_ddr5_e83.out': 'E83 pinned DDR5 source acquisition/offline venv/export/build execution; smoke FAILED 16/16 readback, tINIT2 ERROR1; no DDR5/chip/mutation proof',
    'deepseek_ddr5_smoke_e83.out': 'E83 raw controller/SimPHY/pin DRAM model smoke; 16/16 high-byte mismatch and tINIT2 error; accelerated init, not a passed test',
    'deepseek_ddr5_diagnostics_e83.out': 'E83 diagnostic excerpts: latency/phase settings change missing-byte location, DQS preamble may Finish; failed baselines, not semantic mutation proof',
    'deepseek_sram_roles_e81.out': 'E81 selected SRAM role review:62 roles446960B,8 MB/MiB options,40 conditional handoff/prefetch cases,10 semantic source mutations and overlap rejection; not full-chip/PHY/macro proof',
    'deepseek_native_sram_e82.out': 'E82 generic native SRAM RTL:12 latency/seed runs836transactions each,8 actual AXI bridge+SRAM joint runs116reads each,4 functional RTL mutations; no macro/ECC/SoC/timing proof',
    'deepseek_native_sram_mutation_lint_e82.out': 'E82 preliminary BE/GUARD/legacy ADDR32 mutation compile/lint failures, excluded from functional detection counts; final variants use semantic output failures',
    'deepseek_native_sram_define_lint_e82.out': 'E82 strict Verilator lint with SYNTHESIS define for generic AXI SRAM subsystem; elaboration only, no synthesis/macro/timing proof',
    'deepseek_sram_quick_e82.out': 'E82 existing-production reproduce.sh quick regression; new SRAM subsystem remains standalone',
    'deepseek_dense_e79.out': 'E79 actual FP8/shared32x32 scale, BF16 and FP32/BF16 router RTL:65matrix77tile275rowtile C O0/O2/Fraction;4seed native308/R0joint308,11 semantic RTL mutations; CPU candidates, not GPU or physical timing proof',
    'deepseek_attention_e80.out': 'E80 actual per-head QK/online64/BF16 probability/AV/sink/divide RTL:21cases1233BF16,4seed84head,9semantic RTL mutations; fdlibm CPU candidate, host den differences retained, no GPU/DDR/SoC/timing proof',
    'deepseek_extended_quick_e80.out': 'E79/E80 existing-production reproduce.sh quick50/50 OK exit0 reported cycle delta0; new standalone dense/attention tops not production-integrated',
    'deepseek_matrix_math_padding_prefx_e78.out': 'E78 pre-fix semantic failure: changing inactive scale padding wrongly rejected a valid M-tail packet; fixed by active-lane scale comparison and re-detected by PADDING RTL mutation',
    'deepseek_matrix_math_e78.out': 'E78 actual FP8 x expanded-FP4 arithmetic RTL: C O0/O2/Fraction279cases4234rows/products4064, stop48/invalid8, real loader/decoder/consumer joint128tile128, RTLmutations9/source42; E72 CPU candidate, not GPU policy or timing proof',
    'deepseek_matrix_math_quick_e78.out': 'E78 existing-production reproduce.sh quick; new arithmetic top is standalone and not production-integrated',
    'deepseek_consumer_start_fault_prefx_e73.out': 'E73 pre-fix semantic failure: one-clock arithmetic fault before/at math start was lost; fixed by capturing throughout admitted-job lifetime and re-detected by FAULT_START mutation',
    'deepseek_phy_handoff_e76.out': 'E76 public feature/support distinction and inverse handoff requirements:questions9/sources4/budgets216/invalid15/mutations9; actual IP and h bounds unknown, no physical execution',
    'zcu104_mailbox_e77.out': 'E77 ZCU104 preparation:real RTL mailbox18/words17112/check234005+E51drain414,FWmut5/host15/7badresult/hostmut5/signal; no real board execution',
    'zcu104_mailbox_rtl_e77.out': 'E77 real RV32/DDR1 RTL with simulated DDR:normal15/invalid3 plus E51STOPdrain414 and firmware mutations5; no physical PHY switching',
    'zcu104_mailbox_host_e77.out': 'E77 offline host15 and existinghost mutations5/SIGTERM fault; fake board only, not actual PYNQ board result',
    'zcu104_mailbox_counter_prefx_e77.out': 'E77 initial incorrect test assertion:CPU-only reads expected nonzero accelerator burst CSR; source confirms CPU path excluded, corrected test not production RTL',
    'deepseek_shared_ddr_e75.out': 'E75 abstract two-PHY shared DDR ownership/mailbox and opaque-u32 linear TP:guards52/collectives36/messages468/handoffs936/mutations16; no PHY/RTL/FP/model performance proof',
    'deepseek_profile_v1_e74.out': 'E74 requirements1.0-review:CPU supplement17 O0/O2,quant52/build,invalid19,semantic mutations14; P0 conditional budgets only; R02/GPU/trace/product target/tier open',
    'deepseek_consumer_control_e73.out': 'E73 R1-C0 actual standalone consumer control/E71 load/decoder/native RTL:unit5/joint248/tile104,17 RTL mutations,source25; arithmetic is opaque C++ mock',
    'deepseek_consumer_checkpoint_prefx_e73.out': 'E73 pre-fix semantic failure: checkpoint availability exposed during held result before lease completion; fixed by IDLE gate and re-detected by CHECKPOINT mutation',
    'deepseek_consumer_quick_e73.out': 'E73 existing-production quick50/50 OK exit0/reported cycle delta0; new standalone consumer top not integrated into production',
    'deepseek_matrix_consumer_e72.out': 'E72 proposed SOFTWARE FP4 consumer:matrix15/row129/tile27,boundary5/control36,16 source mutations,source14; no consumer RTL/GPU/native physical execution, E71 quick evidence retained',
    'deepseek_fp4_decoder_e71.out': 'E71 actual reverse-word FP4 decoder RTL/controller: unit216/joint68,image48(compact8)/COPY432,12 RTL mutations; synthetic code/byte validation, no matrix/GPU/production SoC/timing',
    'deepseek_fp4_decoder_quick_e71.out': 'E71 existing-production quick regression; standalone decoder top not integrated into production top',
    'deepseek_native_controller_e70.out': 'E70 actual frontend/CQ/controller/bridge/lease/native arbiter RTL:6224 case-runs,image48/COPY432,RTLmutations11; decoder expansion is C++ client, no production SoC/physical SRAM/timing',
    'deepseek_native_controller_quick_e70.out': 'E70 existing-production quick regression; new standalone controller not integrated into production top',
    'deepseek_native_bank_rtl_e69.out': 'E69 actual standalone native bridge/lease RTL and R0 transport joint:2244/7196 case-runs,image48tiles/1840bursts,lease36,RTLmutations10; no production SoC/physical SRAM/timing',
    'deepseek_native_bank_quick_e69.out': 'E69 existing-production reproduce.sh quick regression; standalone native bridge not integrated into production top',
    'deepseek_native_bank_e68.out': 'E68 software native bank contract: lanes465/tiles12/bursts460,13 mutations; no RTL/physical SRAM/timing proof',
    'deepseek_weight_image_e61.out': 'E61 synthetic prepacked layouts6/images24,COPY773/numeric18,header/scale/ownership and12 mutations; no R0 RTL/SoC/GPU/physical drain proof',
    'deepseek_matrix_formats_e58.out': 'E58 offline matrix formats5,scalar C O0/O2/Fraction matrix15,port/DMA/shape18/phase3692,mutations11; no GPU or physical SRAM/tps validation',
    'deepseek_p0_quick_e56.out': 'E56 PR50 reconciliation existing-production quick regression:50/50 OK,exit0,reported cycle delta0; no new FP8 RTL/GPU validation',
    'deepseek_p0_mapping_e56.out': 'E56 FP8xFP8 CPU candidate and P0 representative software matrix mapping:12 numeric/3 matrix cases,8 faults; no GPU/RTL/timing',
    'qwen38_dead_channel_e67.out': 'E67 Qwen3.8 almost-zero (dead) gate/up channels sampled over 20 layers x 4 experts (8 runs x 8 channels per expert, 167.8 MB of Range reads discarded, row maxima kept); statistics, fetch verification against a full tensor, 2 mutations; upper bound on skippable bytes, down_proj not sampled',
    'qwen38_dead_channel_rowmax_e67.json': 'E67 input of qwen38_dead_channel_stats.py: row maxima of 80 experts x 128 sampled gate_up rows (numbers only, no weights)',
    'qwen38_dead_channel_rowmax_verify_e67.json': 'E67 verification sample (layer 45 expert 256, 128 rows) compared with the fully downloaded tensor of E66',
    'qwen38_weight_format_deep_e66.out': 'E66 Qwen3.8 4-bit weight formats repeated on DEEPER layers (layer 45 experts 0/256, layer 91 expert 0; 302 MB Range download) plus a gate/up/down channel check; layer 0 re-run reproduces E64; 4 mutations; not task accuracy',
    'qwen38_numeric_ref_v02_e65.out': 'E65 Qwen3.8 numeric reference v0.2: E4M3 block scale + FP32 tensor scale GEMV (exact integer bound, R vs independent X, checked on real layer-0 expert tensors), dynamic range scan, 15 mutations; no accuracy comparison',
    'qwen38_weight_format_real_e64.out': 'E64 Qwen3.8 4-bit weight formats on REAL BF16 expert weights (layer 0, experts 0/256/511, gate_up+down, 302 MB Range download): FP4 with E8M0/BF16/E4M3 scale, INT4, block 16/32; weight and output RMSE; 4 mutations; not task accuracy',
    'qwen38_numeric_ref_e63.out': 'E63 Qwen3.8 numeric reference v0.1 on SYNTHETIC data: FP8xFP4 block-32 GEMV (R vs independent X), gated delta rule state format FP32/FP16/BF16, router tie rule, exp LUT, weight format comparison; 11 mutations; no checkpoint weights',
    'qwen38_link_repl_e62.out': 'E62 Qwen3.8 link payload serialisation (lump/cut-through/store-and-forward, 3+1 vs 2+2 break-even) and hot-expert replication (Zipf, 3 placements, r up to DDR spare); 6 mutations; also E59 Part B re-run after the hop correction; theory only',
    'qwen38_sensitivity_e59.out': 'E59 (Part B superseded by E62: 3+1 unidirectional hops were doubled) Qwen3.8 sensitivity of the tile model: routing skew (Zipf, 3 placements), weight ports vs ring links, MTP effective multiplier at 512 GMAC/s; 6 mutations; theory only',
    'qwen38_original_e57.out':'E57 Qwen3.8 transcribed config, operator map and tensor shapes vs the ORIGINAL config.json / index.json / 6 shard headers (O1-O6, 9 mutations); theory inputs only, no weights',
    'qwen38_compute_term_e55.out':'E55 Qwen3.8 compute/long-context terms and post-hoc Stories260K ctx linearity diagnostic (not blind); theory only',
    'qwen38_profile_e54.out': 'E54 Qwen3.8 static profile: inventory oracle check (14 mutations), tile model sweep + regression (9), Stories260K pre-registered held-out FAIL and 4 mutations; theory only, no model run',
    'deepseek_bf16_preflight_e53.out': 'E53 measured RTX3060 CUDA attributes and conditional BF16 shared-memory budgets/8 mutations; no package install or GPU kernel compile/run',
    'zcu104_ddr_synth_preflight_e60.out': 'E60 (labelled E55 inside the file, renumbered after merging main) synthesis preparation only: syntax/source hashes and host resource preflight; Vivado not started due to memory shortage',
    'deepseek_numeric_gates_e52.out': 'E52 offline source contracts, exact raw dot bounds and CPU numerical sensitivity:5 witnesses/13 mutations; no GPU/RTL/synthesis',
    'zcu104_ddr_board_e51.out': 'E51 DDR board CPU/DM/STOP-drain RTL, P2 bit-exact, host ownership/mutations, selected real Vivado BD validation and source hashes; no hardware/synthesis',
    'zcu104_ddr_board_quick_e51.out': 'E51 final existing-production reproduce.sh quick regression with CCACHE_DISABLE=1; new DM board top checked separately',
    'deepseek_axi_transport_e50.out': 'E50 actual backend+frontend AXI RTL simulation:80742 backend/740 joint case-runs and9 RTL mutations',
    'deepseek_axi_transport_race_e50.out': 'E50 pre-fix regression failure:coincident response/quiesce ACK race; fixed and tested in E50 final suite',
    'deepseek_axi_transport_quick_e50.out': 'E50 separate existing-production reproduce.sh quick regression; new standalone wrapper not integrated',
    'deepseek_axi_backend_e49.out': 'E49 backend scope software specification:65536 plans,7936 byte cases,10 mutations; no backend RTL/physical AXI',
    'deepseek_transfer_e48.out': 'E48 standalone transfer-control RTL:191 cases x8 seeds,6 RTL faults,epoch wrap; mock backend only',
    'deepseek_transfer_quick_e48.out': 'E48 separate unchanged-production reproduce.sh quick regression; no new transfer RTL integration',
    'deepseek_r0_scope_e47.out': 'E47 R0 scope review: unchanged legacy read32/write6 seeds and2 mutants; no new R0 RTL acceptance',
    'deepseek_execution_e46.out': 'E46 logical DAG/tile/ABI and DMA-only software control: 18 source faults; no tensor arithmetic/RTL',
    'deepseek_system_e45.out': 'E45 A tier/target/capacity-only cost packet: 12 faults; workload/tier not selected, no price/RTL claims',
    'deepseek_v02_e44.out': 'E44 requirements v0.2: residual work/resources/batch/bank/DMA ceilings, 12 mutations, A selected; no runtime/RTL',
    'deepseek_buffers_e43.out': 'E43 selected buffer lifetimes/placement: 48 proposals, 9 mutations; no runtime/RTL',
    'deepseek_memory_e42.out': 'E42 named memory accounting: activation/cache writes/score/concat/liveness; 11 mutations, no runtime/RTL',
    'deepseek_backend_e41.out': 'E41 offline backend corpus/comparator: 37 candidates, 20 faults; no GPU execution',
    'deepseek_backend_gpu_probe.out': 'E41 read-only GPU model/driver/memory/compute capability query outside sandbox',
    'deepseek_numeric_e40.out': 'E40 candidate C/Python numeric policy: O0/O2 formats/quant/dot/online attention and 9 mutations; GPU unverified',
 'deepseek_source_audit_e39.out': 'E39: approved source7/107164 B, real blob/SHA256/config31/AST checks; five semantic/five requirement faults; no upstream execution (12-07)',
 'deepseek_source_prep_e38.out': 'E38: source-audit preparation only, HEAD metadata7/107164 B, synthetic fixture31 fields, nine faults/three guards; no real source body download or audit (12-07)',
 'deepseek_requirements_e37.out': 'E37: integrated requirements draft; 12 envelopes/72 target assumptions/8 tiles/12 draft requirements, five source faults; no system measurement (12-07)',
 'deepseek_supply_e36.out': 'E36: hypothetical supply/SRAM/launch schedule, 176 scenarios, 72 closed forms, E33 observations11, seven source faults; no new RTL execution (12-07)',
 'deepseek_contract_e35.out': 'E35: native C global softmax/AV carry; normal35 + legacy host9, archived E33 dump1, nine source faults, invalid input10; no new RTL execution (12-07)',
 'deepseek_sizing_e34.out': 'E34: analytical 512/640-row, 64-head SRAM/traffic/latency base terms; 288 capacity and 486 rate scenarios, five source faults; no RTL execution (12-07)',
 'deepseek_heads_e33.out': 'E33: shared-KV head reuse/score spill, CPU AV 9 + GEMV AV 4 cases, seven firmware mutations and SRAM calculation (12-06)',
 'deepseek_static_e29.out': 'E29: static decode inventory and arithmetic fault checks; no model, GPU, or RTL execution (12-06)',
 'deepseek_tiles_e30.out': 'E30: 54 existing-RTL synthetic GEMV/row-access cases and three firmware mutations, with build/source hashes (12-06)',
 'deepseek_quick_e31.out': 'E31: existing reproduce.sh quick regression on c08b219 RTL, 50/50 OK and exit 0; full console output (12-06)',
 'deepseek128_e32.out': 'E32: P2 128 KiB SRAM chunk packing, 24 cases, four firmware faults, three legacy compatibility cases (12-06)',
 'fpu_after.out': 'xsim FPU test (1,402 vectors) before the workaround: RTL 671/1402 (MUL 301, I2F 201, ADD 229 wrong), synthesized netlist 1402/1402 (11-22)',
 'fpu_net.out': 'same experiment, netlist run repeated: RTL 671/1402, netlist 1402/1402 (11-22)',
 'fpu_workaround.out': 'xsim FPU test with xsim_workaround.py: RTL 1402/1402, netlist 1402/1402 (11-22)',
 'fpu_xsim_new.out': 'extended FPU vectors (3,896), first xsim run: RTL line is a STALE cached result (1402/3896, meaningless), netlist 3896/3896 (11-23)',
 'fpu_xsim_new2.out': 'extended FPU vectors, stale files removed: xsim RTL 3896/3896, netlist 3896/3896 (11-23)',
 'fpuv_run.out': 'Verilator, extended FPU vectors: single and stream mode x two pipeline configs, all 3896/3896, stream statistics (11-23)',
 'axi_ext_rd_1.out': 'acc/tb_axi_ext_rd/run.sh, six parameter sets (first set list incl. TD=1): five PASS, TD=1 FAIL (11-23)',
 'axi_checks.out': 'acc/tb_axi_ext_rd/checks.sh: constraint probes (TD=1/3/6, MAXB>CRED, CRED=8) and five mutation checks (11-23)',
 'a1_overlimit_512.out': 'GEMV mode D at and beyond the 512-word buffers (build obj_soc): limit cases pass, 7 over-limit cases silently wrong (11-23)',
 'a1_overlimit_1024.out': 'GEMV mode D at and beyond the 1024-word buffers (15M build obj_soc_big, TEST_BIG=1): 2 limit cases pass, 6 over-limit cases wrong, 1025x1025 filtered (cases 0) (11-23)',
 'a1_vfu_overlimit.out': 'VFU softmax/divsoftmax/softmax2 with chunk length 512, 513, 520, 1024 (buffer 512): 512 passes, longer chunks silently wrong (11-23)',
 'fpu_xsim_stream.out': 'xsim FPU test with the stream mode: RTL and netlist, single and stream, all 3896/3896, stream statistics per group (11-24)',
 'xsim_net_license_error.txt': 'the xsim error that stops the post-synthesis full-chip simulation: BASIC license, 107,091 instances > 50,000 allowed (11-24)',
 'exp2_q*': 'exhaustive vfu_exp2 check, one quarter of the 2^32 input patterns per file (RTL vs opta/exp2q.h), with wall time (11-25)',
 'vg7.out': 'V-G7: three full-chip xsim runs (A no patch, B rd_ok only, C FPU table only), MAXCYC=600000: A and C no DONE, B DONE 149,074 cycles dump differs 5,718 bytes (11-25)',
 'vg7_a_unbounded.out': 'first V-G7 run of step A, MAXCYC did not take effect (env var not passed to Windows vivado): ran about 3 h to 85M cycles before it was stopped, no result (11-25)',
 'tb_dm*': 'Debug Module JTAG test (dbg/tb_dm) outputs of successive RTL versions (tb_dm6d = final; tb_dm_mut = mutation check, expected FAIL) (11-26)',
 'chip_dm.out': 'DM build 125 MHz synthesis and implementation summary printed by fpga/run_chip.sh, final RTL (11-26)',
 'axi_checks_d7.out': 'acc/tb_axi_ext_rd/checks.sh after the parameter assertions: mutation checks all FAIL (detected); the constraint probes were empty in this run (the simulation stops before it prints its result line), fixed afterwards (11-27)',
 'boot_walkthrough.out': 'cycle-by-cycle view of the first 8,000 cycles after reset release: fetch addresses mapped to fw.dis, function segments, first data accesses, g_busy rises (11-28)',
 'boot_events.out': 'key events of the whole run from the CPU data-port trace (SIM_TRACE_CPU): .bss clear, stack, DONE (11-28); MMIO accesses are not in this trace',
 'g120_route_summary.txt': 'plain chip_axi_top (no Debug Module) at 120 MHz with the guards and observation registers: routed WNS +0.191 ns, utilization, peak memory 13.1 GB (11-28)',
 'dm120_route_summary.txt': 'chip_axi_top WITH the Debug Module at 120 MHz (guards and observation registers in): routed WNS -3.114 ns (timing fails), worst path trigger match register to imem BRAM address, 8.8 ns of which 7.2 ns is routing (11-28)',
 'dm120b_route_summary.txt': 'chip_axi_top WITH the Debug Module at 120 MHz after the E17 fixes (clock gate pass-through, imem port select by rst_ni, real JTAG TAP): routed WNS +0.752 ns, timing met (11-28)',
 'g120b_route_summary.txt': 'chip_axi_top without the Debug Module at 120 MHz after the E17 fixes: routed WNS +0.673 ns, timing met (11-28)',
 'repro_e17.out': 'reproduce.sh quick after the E17 RTL changes: 42/42 OK, cycles +0 (11-28)',
 'dm_sim_e17.out': 'dbg/tb_dm after the E17 RTL changes: PASSED, 0 check failures (11-28)',
 'kvddr_p0.out': 'acc/tb_kvddr/run_test.py: attention QK/AV reads of a KV cache in DDR, layout [t][kv_dim] vs head-major, ctx 128 and 512, plus on-chip reference: ctx 512 268,536 vs 183,496 vs 169,176 cycles (11-28)',
 'axi_ext_wr_unit_p1.out': 'acc/tb_axi_ext_wr: 6 seeds PASS plus two mutations that are caught (11-29)',
 'kvwr_p1.out': 'acc/tb_kvwr: CPU stores then accelerator and CPU reads, hold ON passes, hold OFF fails, at write latency 20 and 300 (11-29)',
 'p1_regress.out': 'regressions after the P1 integration: axi_ext_rd unit test, P0 kvddr numbers, DDR board-flow images (11-29)',
 'ddr_wr120_route_summary.txt': 'chip_axi_ddr_top with the AXI write master at 120 MHz: routed WNS +0.164 ns, timing met (11-29)',
 'p2_latency.out': 'P2 layout (weights and KV cache in DDR, 128 KiB SRAM) vs the weights-only DDR layout at DDR read latency 40 and 80 (11-29)',
 'xsim_ddr_full_e20.out': 'Vivado xsim of chip_axi_ddr_top in the P2 layout (image ctx 1) compared with Verilator: logits and KV cache equal (11-29)',
 'a4_p2.out': 'acc/tb_a4: register interface boundaries of gemv_acc and vfu, 6 scenarios PASS, mutation caught (11-29)',
 'fpga_gate_check.out': 'soc_chip built with the FPGA pass-through clock gate: dumps and cycles identical to the latch model at ctx 1, 128, 512 (11-29)',
 'func_scan.out': 'fpga/xsim/func_scan.py: functions reading module signals (V-G1): 0 in the synthesized files, 1 in the pre-fix vfu.sv (positive control) (11-29)',
 'clock_sweep_summary.txt': 'DM-included chip_axi_top clock sweep (current RTL): 133 MHz met WNS +0.129 ns, 143 MHz WNS -0.049 ns, 150 MHz WNS -0.155 ns; the worst path starts at the SRAM URAM288 in all three (11-29)',
 'm15_ref_tokens.out': 'm15/ref15.c on stories15M.bin: config and 24 greedy tokens from the start token (11-29)',
 'm15_eval.out': 'm15/eval15.py: Stories15M, int8 weights and Option A against fp32 llama2.c (4 prompts x 255 steps); Option A with the 260K constant OPTA_K fails (nll +0.77), with OPTA_K for head_size 48 it matches fp32 (11-29)',
 'p5_logits_ddr.out': 'P5: chunked classifier with logits kept in a DDR array (-DLOGITS_DDR) on Stories260K: bit-exact, mutation fails, +2.0..4.8 % cycles (11-29)',
 'p5_w8_logits.out': 'P5: int8 chunked classifier with logits in a DDR array vs one big call on Stories260K: bit-exact, LCH 96 edge case, mutation fails (11-29)',
 'v_p3_maxb.out': 'V-P3: AXI_MAXB / CRED / EQ sweep on the DDR layout (run_p2.py ctx 128 512, DDR latency 40 and 80); the gain comes from CRED, not burst length (11-30)',
 'v_f2_flags.out': 'V-F2: CPU FPU exception flags vs the host IEEE arithmetic, 3896 vectors x 4 configurations, plus the mutations of the check (11-30)',
 'v_r1_isa.out': 'V-R1: riscv-arch-test 2.7.4 I, M, C, F on the CPU simulator: 218 of 219 pass, cebreak-01 times out, mutation checks (12-01)',
 'npu_perf.out': 'DONE cycles and PERF counters of image_1/128/512 on the board-top simulation, the data of the NPU scaling analysis (11-27)',
 'dm_chip_route_summary.txt': 'RISC-V Debug Module build at 125 MHz: routed timing summary (WNS +0.110 ns), utilization, synthesis LUT/register lines (11-26)',
 'xsim_full_after_tbnet.out': 'full-chip RTL xsim rerun after the tb_chip.sv changes for the netlist: DONE run_cycles=157433, dump equal to Verilator (11-24)',
 'a3_conc.out': 'V-A3: four concurrency scenarios (CPU with GEMV, CPU with VFU, VFU started during GEMV, GEMV started during VFU) (11-24)',
 'net_lint*': 'Verilator lint of the post-synthesis soc_chip netlist with the UNISIM models: successive attempts (deassign, specify, tri-state errors), the last ones ran out of memory (11-24)',
 'net_speed_a.out': 'xsim run of the post-synthesis netlist: wall time and the license error (11-24)',
 'trace_compare.txt': 'Verilator CPU data-port trace of 200k cycles: 20,133 events (11-23)',
 'trace_compare2.txt': 'first xsim-vs-Verilator trace compare: first difference was a store response (Verilator 0 vs xsim x), later shown to be a don\'t care (11-23)',
 'xsim_fix.out': 'full-chip xsim with the FPU workaround only: run was stopped after about 15 h without reaching DONE (11-23)',
 'xsim_full.out': 'full-chip xsim with both workarounds: DONE run_cycles=157433, dump equal to Verilator (sim.cpp 157437) (11-23)',
 'xsim_probe.out': 'run that produced the XSPROBE lines (x_req terms) (11-23)',
 'xsim_vfu.out': 'run that produced the VFU state trace (11-23)',
 'xsim_pc.out': 'run that produced the instruction fetch trace (11-23)',
 'xsim_trace.out': 'xsim trace run of the first 200k cycles (11-23)',
 'sweep_ddr.txt': 'DDR sweep ddr_full_opt (speedup vs ideal-memory SW baseline, OVH=4) (11-14)',
 'vfu_test*': 'VFU unit test output (mismatch counts, software and hardware cycles)',
 'repro_*': 'reproduce.sh output (build, regression, profiles, VFU test)',
 'vt_*': 'VFU unit test output (v3 variants, 11-15)',
 'reproduce_quick*': 'reproduce.sh quick output',
 'w8_*': 'int8 weight (I1) end-to-end run result (JSON, 11-21)',
 'tiled_verify.txt': 'pre-tiled weights (CTRL bit2) GEMV test (11-22)',
 'notrig.txt': 'DDR top run with and without trigger cells (NO_TRIGGERS option), cycle counts (11-22)',
 'chip_ddr*_synth.out': 'Vivado out-of-context synthesis/implementation timing summary of the DDR top (one file per attempt)',
 'chip_on125_synth.out': 'Vivado out-of-context timing summary of the on-chip top at 125 MHz (11-22)',
 'board*.out': 'Vivado log of a PS-connected block design build attempt (Tcl output)',
 'cpu_lat*': 'Vivado timing summary for CPU/FPU latency variants (11-15)',
 'cpu_pipe*': 'Vivado timing summary for CPU/FPU pipeline variants (11-15)',
 'cpu_rt*': 'Vivado timing summary (11-15)',
 'pv*': 'Vivado timing summary of a VFU/SoC variant (11-15)',
 'soc_v2.txt': 'Vivado timing summary of the SoC v2 variant (11-15)',
 'r8*': 'accelerator profile of a single step (JSON, 11-13/14)',
}
EXTRA = {
 'fpfmt_repro.txt': ('FMT lines of the minimal xsim reproduction fpga/xsim/tb_fpfmt.sv (variable index gives exp=7/bias=63 for every format)',
                     Path('/mnt/e/fpga_work/fpu_test/fpfmt.out'), re.compile(r'^FMT')),
 'xsim_hang_window_trace.txt': ('xsim trace of cycles 9900..10300: instruction fetch (IF), VFU state (VFU) and the x_req term probe (XSPROBE); shows x_req=0 while every term is 1',
                                Path('/mnt/e/fpga_work/xsim_fix/trace_xsim.txt'), re.compile(r' (IF|VFU|XSPROBE) ')),
}

def describe(name):
    if name in DESC: return DESC[name]
    for k, v in DESC.items():
        if k.endswith('*') and name.startswith(k[:-1]): return v
        if '*' in k and re.fullmatch(k.replace('.', r'\.').replace('*', '.*'), name): return v
    return None

def is_text(p):
    try:
        p.read_text(); return True
    except (UnicodeDecodeError, OSError):
        return False

copied = skipped = 0
files = sorted(p for p in S.glob('*') if p.is_file() and p.suffix in ('.out', '.txt', '.json') and not p.name.startswith('msg') and (selected is None or p.name in selected)) if S.exists() else []
for p in files:
    if p.stat().st_size > MAX or not is_text(p): skipped += 1; continue
    d = R / p.name
    if not d.exists() or d.stat().st_size != p.stat().st_size or p.stat().st_mtime > d.stat().st_mtime:
        shutil.copy2(p, d); copied += 1
for name, (desc, src, pat) in EXTRA.items():
    if selected is not None and name not in selected:
        continue
    if src.exists():
        lines = [l for l in src.read_text(errors='replace').splitlines() if pat.search(l)]
        (R / name).write_text('\n'.join(lines) + '\n'); copied += 1

rows = []
for p in sorted(R.glob('*')):
    if p.name == 'INDEX.md': continue
    first = next((l.strip() for l in p.read_text(errors='replace').splitlines() if l.strip()), '')[:110]
    d = EXTRA[p.name][0] if p.name in EXTRA else describe(p.name)
    rows.append((p.name, time.strftime('%m-%d %H:%M', time.localtime(p.stat().st_mtime)), p.stat().st_size, d, first))
out = ['# Raw experiment outputs', '',
       'Copied from `.scratch` (not tracked by git) by `docs/experiments/archive_raw.py`. The interpretation of each experiment is in `docs/EXPERIMENT_LOG.md`;',
       'this folder only keeps the numbers as they were printed. A file without a description was archived but its meaning was not checked: the',
       'first line is shown instead, do not trust a guess. Files over 200 KB (traces, memory dumps) are not archived because they can be regenerated.', '',
       '| file | saved | bytes | what it is | first line |', '|---|---|---|---|---|']
for n, t, sz, d, f in rows:
    out.append(f'| `{n}` | {t} | {sz} | {d or "(no description recorded)"} | `{f.replace("|", "/")}` |')
(R / 'INDEX.md').write_text('\n'.join(out) + '\n')
print(f'{copied} copied or refreshed, {skipped} skipped (large or binary), {len(rows)} files in {R}')
