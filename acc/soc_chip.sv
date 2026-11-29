// S5 chip top: soc_top (CPU + gemv_acc + vfu) with its memories in RTL.
//   imem  : 0x0100_0000 .. +16 KB, 32-bit, 1-cycle read (BRAM), preloaded (sim: public array,
//           FPGA: IMEM_INIT hex file)
//   SRAM  : WEIGHTS_ONCHIP=1 (default): 0x0000_0000 .. 0x0020_0000 (2 MiB: weights, KV cache,
//           activations, control/stack); =0: 0x0010_0000 .. 0x0020_0000 (1 MiB, weights external).
//           sram_dp (URAM via XPM in synthesis), port A = CPU data, port B = accelerator master
//   external (ports below, same names/protocol as soc_top's, so sim.cpp drives them as before):
//     data_* : CPU data accesses outside the SRAM (DDR weights < 0x10_0000, sim MMIO 0x2000_0000)
//     acc_*  : accelerator reads below 0x10_0000 (DDR weights), 128-bit lines, in order
// Ordering: the CPU never has SRAM and external responses in flight together; accelerator
// responses are returned in request order (tag FIFO, fall-through data FIFOs), so with
// SRAM_RLAT = 1 and an ideal external memory the timing equals the soc_top simulation.
module soc_chip #(
    parameter int    ACC_LANES   = 4,
    parameter int    VFU_LANES   = 4,
    parameter int    ACC_RUN     = 8,
    parameter int    ACC_FDEPTH  = 256,
    parameter int    CPU_FPU_LAT = 4,
    parameter int    ACC_FPU_LAT = 4,
    parameter int    VFU_FPU_LAT = 4,
    parameter int    SRAM_RLAT   = 1,             // SRAM read latency, CPU port A
    parameter int    SRAM_RLAT_B = 2,             // SRAM read latency, accelerator port B (150 MHz: 2)
    parameter int    SRAM_CASCADE = 0,   // URAM cascade height in synthesis (0 = Vivado's choice)
    // 1: register the accelerator request (enable, write, address, data) in front of the SRAM's
    //    port B. Cuts the path accelerator address arithmetic -> URAM cascade address (150 MHz,
    //    11-17); accelerator reads take one more cycle. 0: request goes straight to the SRAM.
    parameter bit    SRAM_BREG = 1'b1,
    // 1: register the CPU / loader request in front of the SRAM's port A (timing margin option,
    //    11-18); CPU SRAM loads take one more cycle. 0 (default): straight to the SRAM.
    parameter bit    SRAM_AREG = 1'b0,
    // 1 (default, Decision 11-14 "260K all on-chip"): weights in the on-chip SRAM too, SRAM =
    //   0x0000_0000 .. 0x0020_0000 (2 MiB); the external acc_* port is unused.
    // 0: weights outside (< 0x0010_0000) through the external acc_*/data_* ports (DDR), SRAM =
    //   0x0010_0000 .. 0x0020_0000 (1 MiB) - the S5a layout, kept for larger models.
    parameter bit    WEIGHTS_ONCHIP = 1'b1,
    // WEIGHTS_ONCHIP = 0 only: the external window is 0 .. SRAM_BASE_X (DDR: weights, KV cache) and the SRAM is SRAM_BASE_X .. + SRAM_LINES_X * 16 bytes.
    // Defaults = the S5a layout (1 MiB window, 1 MiB SRAM). docs/DDR_ARCH_PLAN.md P2 uses a 2 MiB window and a 128 KiB SRAM.
    parameter logic [31:0] SRAM_BASE_X = 32'h0010_0000,
    parameter int    SRAM_LINES_X = 65536,
    parameter string IMEM_INIT   = "",
    // 1: RISC-V Debug Module (dbg/riscv-dbg, JTAG transport) at DM_BASE .. +4 KiB: debug ROM and program buffer are fetched through the
    //    instruction port, its data registers are accessed through the data port. 0 (default): none, nothing below changes. docs/DEBUG_MODULE.md
    parameter bit    DM_EN = 1'b0,
    parameter logic [31:0] DM_BASE = 32'h1A11_0000
) (
    input logic clk_i,
    input logic rst_ni,
    input logic fetch_enable_i,

    // loader port (board: chip_axi_top's AXI-lite slave; sim: preloaded, tied 0). Used only while
    // the core is held in reset (rst_ni = 0): 32-bit word read/write of imem or the SRAM (the SRAM
    // shares the CPU's port A). Reads return ld_rdata_o with ld_rvalid_o (imem 1, SRAM RLAT cycles).
    input  logic        ld_req_i,
    input  logic        ld_we_i,
    input  logic [31:0] ld_addr_i,
    input  logic [31:0] ld_wdata_i,
    output logic [31:0] ld_rdata_o,
    output logic        ld_rvalid_o,

    output logic        data_req_o,
    input  logic        data_gnt_i,
    input  logic        data_rvalid_i,
    output logic        data_we_o,
    output logic [ 3:0] data_be_o,
    output logic [31:0] data_addr_o,
    output logic [31:0] data_wdata_o,
    input  logic [31:0] data_rdata_i,

    output logic         acc_req_o,
    output logic         acc_we_o,
    output logic [ 31:0] acc_addr_o,
    output logic [ 31:0] acc_wdata_o,
    input  logic         acc_gnt_i,
    input  logic         acc_rvalid_i,
    input  logic [127:0] acc_rdata_i,

    // observation only (simulator profiler / trap check; unconnected on the FPGA)
    output logic        dbg_instr_req_o,
    output logic [31:0] dbg_instr_addr_o,
    output logic        dbg_data_req_o,
    output logic        dbg_data_we_o,
    output logic [31:0] dbg_data_addr_o,
    // performance counters (see soc_top) and the accelerator-port FIFO statistics
    output logic [31:0] perf_gemv_busy_o,
    output logic [31:0] perf_vfu_busy_o,
    output logic [31:0] perf_acc_stall_o,
    output logic [31:0] perf_acc_rd_o,
    output logic [31:0] perf_tq_full_o,      // cycles the accelerator request tag FIFO is full
    output logic [31:0] perf_eq_max_o,       // high-water mark of the external line FIFO (lines)
    // Debug Module bus (used when DM_EN = 1; dbg/soc_chip_dm.sv connects the Debug Module, otherwise tie the input to 0 and leave the outputs open).
    // dm_slave_*: one 32-bit slave port for the region DM_BASE .. +4 KiB, response (dm_slave_rdata_i) exactly one cycle after dm_slave_req_o.
    input  logic        dm_debug_req_i,
    output logic        dm_slave_req_o,
    output logic        dm_slave_we_o,
    output logic [31:0] dm_slave_addr_o,
    output logic [ 3:0] dm_slave_be_o,
    output logic [31:0] dm_slave_wdata_o,
    input  logic [31:0] dm_slave_rdata_i,
    output logic        debug_halted_o
);
  localparam logic [31:0] SRAM_BASE = WEIGHTS_ONCHIP ? 32'h0000_0000 : SRAM_BASE_X;
  localparam int          SRAM_LINES = WEIGHTS_ONCHIP ? 131072 : SRAM_LINES_X;
  localparam logic [31:0] SRAM_END = SRAM_BASE + 32'(SRAM_LINES) * 16;
  localparam int          SAW = $clog2(SRAM_LINES) + 4;          // SRAM byte address bits
  localparam logic [31:0] IMEM_BASE = 32'h0100_0000;
  // imem read port: CPU fetch, or the loader while the core is in reset
  logic        im_ren;
  logic [11:0] im_raddr;
  // Selected by the reset (early, a register output), not by i_req (late: it comes out of the core's decode logic): while the core runs the port reads every cycle,
  // the data is used only in the cycle after a granted fetch (im_rv_q), also a debug-region fetch is harmless.
  assign im_ren   = rst_ni || (ld_imem && !ld_we_i);
  assign im_raddr = rst_ni ? i_addr[13:2] : ld_addr_i[13:2];
  // loader decode (core in reset only)
  logic        ld_imem, ld_sram;
  logic [31:0] ld_off;
  assign ld_imem = !rst_ni && ld_req_i && (ld_addr_i & ~32'h3fff) == IMEM_BASE;
  assign ld_sram = !rst_ni && ld_req_i && ld_addr_i >= SRAM_BASE && ld_addr_i < SRAM_END;
  assign ld_off  = ld_addr_i - SRAM_BASE;
  localparam int IMEM_WORDS = 4096;

  // ---------------------------------------------------------------- core + accelerators
  logic        i_req, i_gnt, i_rvalid;
  logic [31:0] i_addr, i_rdata;
  logic        dm_i_sel, dm_d_sel, dm_d_go, dm_i_go, dm_rsp_i_q, dm_rsp_d_q, d_idle;
  logic        dm_busy_i_q, dm_busy_d_q;           // a debug-region access was granted last cycle: same-port requests wait one cycle (in-order responses)
  logic [31:0] dm_rdata;
  // CPU data port (public for the simulator's SIM_TRACE_CPU trace; no effect on the hardware)
  logic        d_req /*verilator public_flat_rd*/;
  logic        d_gnt /*verilator public_flat_rd*/;
  logic        d_rvalid /*verilator public_flat_rd*/;
  logic        d_we /*verilator public_flat_rd*/;
  logic [ 3:0] d_be /*verilator public_flat_rd*/;
  logic [31:0] d_addr /*verilator public_flat_rd*/;
  logic [31:0] d_wdata /*verilator public_flat_rd*/;
  logic [31:0] d_rdata /*verilator public_flat_rd*/;
  logic        a_req, a_gnt, a_rvalid, a_we, a_ext_w;
  logic [31:0] a_addr, a_wdata;
  logic [127:0] a_rdata;

  soc_top #(.ACC_LANES(ACC_LANES), .VFU_LANES(VFU_LANES), .ACC_RUN(ACC_RUN), .ACC_FDEPTH(ACC_FDEPTH),
            .CPU_FPU_LAT(CPU_FPU_LAT), .ACC_FPU_LAT(ACC_FPU_LAT), .VFU_FPU_LAT(VFU_FPU_LAT),
            .EXT_BELOW(WEIGHTS_ONCHIP ? 32'h0 : SRAM_BASE)) soc_i (
      .clk_i, .rst_ni, .pulp_clock_en_i(1'b1),
      .debug_req_i(dm_debug_req_i), .dm_halt_addr_i(DM_BASE + 32'h800), .dm_exception_addr_i(DM_BASE + 32'h810),
      .debug_havereset_o(), .debug_running_o(), .debug_halted_o(debug_halted_o),
      // clock gates forced open during reset (as sim.cpp drives soc_top): the FPU divider's
      // gated clock must see the reset, otherwise its first request is never granted
      .scan_cg_en_i(!rst_ni),
      .boot_addr_i(32'h0100_0080), .mtvec_addr_i(32'h0100_0000), .fetch_enable_i,
      .instr_req_o(i_req), .instr_gnt_i(i_gnt), .instr_rvalid_i(i_rvalid), .instr_addr_o(i_addr),
      .instr_rdata_i(i_rdata),
      .data_req_o(d_req), .data_gnt_i(d_gnt), .data_rvalid_i(d_rvalid), .data_we_o(d_we),
      .data_be_o(d_be), .data_addr_o(d_addr), .data_wdata_o(d_wdata), .data_rdata_i(d_rdata),
      .acc_req_o(a_req), .acc_we_o(a_we), .acc_ext_o(a_ext_w), .acc_addr_o(a_addr), .acc_wdata_o(a_wdata),
      .acc_gnt_i(a_gnt), .acc_rvalid_i(a_rvalid), .acc_rdata_i(a_rdata),
      .acc_wr_pend_i(SRAM_BREG && b_en_x && b_we_x),
      .perf_gemv_busy_o, .perf_vfu_busy_o, .perf_acc_stall_o, .perf_acc_rd_o);

  assign dbg_instr_req_o = i_req; assign dbg_instr_addr_o = i_addr;
  assign dbg_data_req_o = d_req; assign dbg_data_we_o = d_we; assign dbg_data_addr_o = d_addr;


  // ---------------------------------------------------------------- Debug Module bus (DM_EN)
  // Region DM_BASE .. +4 KiB (dm_mem: debug ROM at +0x800, program buffer, abstract command and data registers). The core fetches the debug code
  // through the instruction port and reads/writes the data registers through the data port; one slave port serves both, the data port first.
  // The data port is granted only when no other data response is in flight (the CPU data responses stay in order).
  // Both ports are registered before they reach the Debug Module (a first version with the region decode in the grant and in front of the DM missed 125 MHz:
  // the core's instruction address path, already the critical one, got longer). Instruction side: i_gnt depends only on a register (dm_busy_i_q); a fetch in the
  // debug region is captured at the grant (stage I), the next fetch waits until its response (response order stays). Data side: the debug-region grant is decoded
  // from d_addr like the SRAM grant, the access is captured in stage D. The Debug Module gets one request per cycle, data first.
  logic        stI_v_q, stD_v_q, stD_we_q, iss_i, iss_d;
  logic [31:0] stI_addr_q, stD_addr_q, stD_wdata_q;
  logic [ 3:0] stD_be_q;
  if (DM_EN) begin : g_dm
    assign dm_i_sel = i_req && (i_addr & ~32'hFFF) == DM_BASE;
    assign dm_d_sel = d_req && (d_addr & ~32'hFFF) == DM_BASE;
    assign dm_i_go  = i_req && i_gnt && dm_i_sel;                 // captured into stage I (feeds registers only)
    assign dm_d_go  = dm_d_sel && d_idle && !dm_busy_d_q && !stD_v_q;
    assign iss_d    = stD_v_q;
    assign iss_i    = stI_v_q && !stD_v_q;
    always_ff @(posedge clk_i or negedge rst_ni)
      if (!rst_ni) begin
        dm_busy_i_q <= 1'b0; dm_busy_d_q <= 1'b0; stI_v_q <= 1'b0; stD_v_q <= 1'b0; dm_rsp_i_q <= 1'b0; dm_rsp_d_q <= 1'b0;
      end else begin
        dm_rsp_i_q <= iss_i; dm_rsp_d_q <= iss_d;
        if (dm_i_go) begin stI_v_q <= 1'b1; dm_busy_i_q <= 1'b1; end
        else if (iss_i) stI_v_q <= 1'b0;
        if (dm_rsp_i_q) dm_busy_i_q <= 1'b0;
        if (dm_d_go) begin stD_v_q <= 1'b1; dm_busy_d_q <= 1'b1; end
        else if (iss_d) stD_v_q <= 1'b0;
        if (dm_rsp_d_q) dm_busy_d_q <= 1'b0;
      end
    always_ff @(posedge clk_i) begin
      if (dm_i_go) stI_addr_q <= i_addr;
      if (dm_d_go) begin stD_we_q <= d_we; stD_addr_q <= d_addr; stD_be_q <= d_be; stD_wdata_q <= d_wdata; end
    end
    assign dm_slave_req_o   = iss_d || iss_i;
    assign dm_slave_we_o    = iss_d && stD_we_q;
    assign dm_slave_addr_o  = iss_d ? stD_addr_q : stI_addr_q;
    assign dm_slave_be_o    = iss_d ? stD_be_q : 4'hf;
    assign dm_slave_wdata_o = stD_wdata_q;
    assign dm_rdata         = dm_slave_rdata_i;
  end else begin : g_nodm
    assign dm_i_sel = 1'b0; assign dm_d_sel = 1'b0; assign dm_d_go = 1'b0; assign dm_i_go = 1'b0;
    assign dm_rsp_i_q = 1'b0; assign dm_rsp_d_q = 1'b0; assign dm_rdata = '0; assign dm_busy_i_q = 1'b0; assign dm_busy_d_q = 1'b0;
    assign iss_i = 1'b0; assign iss_d = 1'b0; assign stI_v_q = 1'b0; assign stD_v_q = 1'b0; assign stD_we_q = 1'b0;
    assign stI_addr_q = '0; assign stD_addr_q = '0; assign stD_wdata_q = '0; assign stD_be_q = '0;
    assign dm_slave_req_o = 1'b0; assign dm_slave_we_o = 1'b0; assign dm_slave_addr_o = '0; assign dm_slave_be_o = '0; assign dm_slave_wdata_o = '0;
  end

  // ---------------------------------------------------------------- instruction memory
  // BRAM, not URAM: the fetch address comes straight from the core's prefetcher, and URAM's
  // EN/ADDR setup missed 150 MHz by 1.58 ns (11-16 synthesis)
  (* ram_style = "block" *) logic [31:0] imem[IMEM_WORDS] /*verilator public_flat_rw*/;
  if (IMEM_INIT != "") begin : g_init
    initial $readmemh(IMEM_INIT, imem);
  end
  logic [31:0] im_rdata_q;
  logic        im_rv_q;
  assign i_gnt = !dm_busy_i_q;
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) im_rv_q <= 1'b0; else im_rv_q <= i_req && i_gnt && !dm_i_sel;
  assign i_rvalid = im_rv_q || dm_rsp_i_q;
  assign i_rdata  = dm_rsp_i_q ? dm_rdata : im_rdata_q;
  always_ff @(posedge clk_i) begin
    if (ld_imem && ld_we_i) imem[ld_addr_i[13:2]] <= ld_wdata_i;
    if (im_ren) im_rdata_q <= imem[im_raddr];      // one read port (BRAM inference needs a single read)
  end
`ifndef SYNTHESIS
  always_ff @(posedge clk_i) if (rst_ni && i_req && (i_addr & ~32'h3fff) != IMEM_BASE && !dm_i_sel)
    $error("instruction fetch outside imem: %h", i_addr);
`endif

  // ---------------------------------------------------------------- SRAM
  logic        sa_en, sb_en;
  // port A as seen by the SRAM (registered when SRAM_AREG): CPU data or the loader
  logic           a_en_c, a_we_c, a_en_x, a_we_x;
  logic [3:0]     a_be_c, a_be_x;
  logic [SAW-1:0] a_addr_c, a_addr_x;
  logic [31:0]    a_wdata_c, a_wdata_x;
  // port B as seen by the SRAM (registered when SRAM_BREG)
  logic           b_en_x, b_we_x, b_rd_x;
  logic [SAW-1:0] b_addr_x;
  logic [31:0]    b_wdata_x;
  logic [31:0] sa_rdata;
  logic [127:0] sb_rdata;
  logic [31:0] d_off, a_off;
  assign d_off = d_addr - SRAM_BASE;
  assign a_off = a_addr - SRAM_BASE;
  sram_dp #(.LINES(SRAM_LINES), .RLAT(SRAM_RLAT), .RLAT_B(SRAM_RLAT_B), .CASCADE(SRAM_CASCADE)) sram_i (
      .clk_i,
      .a_en_i(a_en_x), .a_we_i(a_we_x), .a_be_i(a_be_x), .a_addr_i(a_addr_x), .a_wdata_i(a_wdata_x),
      .a_rdata_o(sa_rdata),
      .b_en_i(b_en_x), .b_we_i(b_we_x), .b_addr_i(b_addr_x), .b_wdata_i(b_wdata_x), .b_rdata_o(sb_rdata));
  if (SRAM_BREG) begin : g_breg
    always_ff @(posedge clk_i or negedge rst_ni)
      if (!rst_ni) begin b_en_x <= 1'b0; b_we_x <= 1'b0; end
      else begin b_en_x <= sb_en; b_we_x <= a_we; end
    always_ff @(posedge clk_i) begin b_addr_x <= a_off[SAW-1:0]; b_wdata_x <= a_wdata; end
  end else begin : g_nobreg
    assign b_en_x = sb_en; assign b_we_x = a_we; assign b_addr_x = a_off[SAW-1:0]; assign b_wdata_x = a_wdata;
  end
  assign b_rd_x = b_en_x && !b_we_x;           // a line read enters the SRAM this cycle
  assign a_en_c    = sa_en || ld_sram;
  assign a_we_c    = ld_sram ? ld_we_i : d_we;
  assign a_be_c    = ld_sram ? 4'hf : d_be;
  assign a_addr_c  = ld_sram ? ld_off[SAW-1:0] : d_off[SAW-1:0];
  assign a_wdata_c = ld_sram ? ld_wdata_i : d_wdata;
  if (SRAM_AREG) begin : g_areg
    always_ff @(posedge clk_i) begin   // no reset: the loader uses this port while the core is in reset
      a_en_x <= a_en_c; a_we_x <= a_we_c; a_be_x <= a_be_c; a_addr_x <= a_addr_c; a_wdata_x <= a_wdata_c;
    end
  end else begin : g_noareg
    assign a_en_x = a_en_c; assign a_we_x = a_we_c; assign a_be_x = a_be_c;
    assign a_addr_x = a_addr_c; assign a_wdata_x = a_wdata_c;
  end

  // ---------------------------------------------------------------- CPU data port
  // responses in order: an SRAM request is granted only when no external response is
  // pending beyond this cycle, and vice versa
  logic        d_sram;
  localparam int ALAT = SRAM_RLAT + (SRAM_AREG ? 1 : 0);   // port A request -> read data
  logic [ALAT-1:0] s_pipe_q;                   // SRAM responses in flight (shift register)
  logic [1:0]  e_pend_q;                       // external responses pending
  logic        s_busy, e_busy;
  assign d_idle = (s_pipe_q == '0) && (e_pend_q == '0);        // no data response in flight (used by the debug region grant)
  assign d_sram = d_addr >= SRAM_BASE && d_addr < SRAM_END;
  assign s_busy = |(s_pipe_q >> 1);            // SRAM responses due after this cycle
  assign e_busy = (e_pend_q - (data_rvalid_i ? 2'd1 : 2'd0)) != 0;
  assign sa_en  = d_req && d_sram && !e_busy && !dm_busy_d_q;
  assign data_req_o   = d_req && !d_sram && !dm_d_sel && !s_busy && !dm_busy_d_q;
  assign data_we_o    = d_we; assign data_be_o = d_be; assign data_addr_o = d_addr; assign data_wdata_o = d_wdata;
  assign d_gnt    = dm_d_sel ? dm_d_go : (d_sram ? !e_busy : (data_gnt_i && !s_busy)) && !dm_busy_d_q;
  assign d_rvalid = s_pipe_q[0] || data_rvalid_i || dm_rsp_d_q;
  assign d_rdata  = dm_rsp_d_q ? dm_rdata : s_pipe_q[0] ? sa_rdata : data_rdata_i;
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) begin s_pipe_q <= '0; e_pend_q <= '0; end
    else begin
      s_pipe_q <= ALAT'({sa_en, s_pipe_q} >> 1);   // bit 0 = due this cycle
      e_pend_q <= e_pend_q + ((data_req_o && data_gnt_i) ? 2'd1 : 2'd0) - (data_rvalid_i ? 2'd1 : 2'd0);
    end

  // ---------------------------------------------------------------- accelerator port
  localparam int TQ = 256, SQ = 32, EQ = 64;
  logic        a_ext, a_go, t_full, s_room;
  assign a_ext  = !WEIGHTS_ONCHIP && a_ext_w;              // gemv_acc weight reads below the SRAM: DDR (flag from the command's W_ADDR)
  // tag FIFO: one entry per granted read (1 = external)
  logic        tq[TQ];
  logic [$clog2(TQ)-1:0] tq_wp_q, tq_rp_q;
  logic [$clog2(TQ):0]   tq_n_q;
  // SRAM line FIFO (fall-through) and external line FIFO (fall-through)
  logic [127:0] sq[SQ], eq[EQ];
  logic [$clog2(SQ)-1:0] sq_wp_q, sq_rp_q;
  logic [$clog2(SQ):0]   sq_n_q, s_fly_n;
  logic [$clog2(EQ)-1:0] eq_wp_q, eq_rp_q;
  logic [$clog2(EQ):0]   eq_n_q;
  logic [SRAM_RLAT_B-1:0] b_pipe_q;                        // SRAM line reads in flight
  logic        s_in, e_in, head_v, head_ext, pop_s, pop_e;
  logic [127:0] s_head, e_head;
  always_comb begin
    s_fly_n = '0;
    for (int i = 0; i < SRAM_RLAT_B; i++) s_fly_n = s_fly_n + b_pipe_q[i];
    if (SRAM_BREG) s_fly_n = s_fly_n + b_rd_x;   // read in the input register
  end
  assign t_full = tq_n_q >= TQ - 1;
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) begin perf_tq_full_o <= '0; perf_eq_max_o <= '0; end
    else begin
      if (a_req && t_full) perf_tq_full_o <= perf_tq_full_o + 32'd1;
      if (32'(eq_n_q) > perf_eq_max_o) perf_eq_max_o <= 32'(eq_n_q);
    end
  assign s_room = sq_n_q + s_fly_n < SQ - 1;
  assign acc_req_o   = a_req && a_ext && !a_we && !t_full;
  assign acc_we_o    = 1'b0;
  assign acc_addr_o  = a_addr; assign acc_wdata_o = '0;
  assign sb_en = a_req && !a_ext && (a_we || (!t_full && s_room));
  assign a_gnt = a_ext ? (!a_we && !t_full && acc_gnt_i) : (a_we || (!t_full && s_room));
  assign a_go  = a_req && a_gnt && !a_we;                 // granted read -> one response
  assign s_in  = b_pipe_q[0];
  assign e_in  = acc_rvalid_i;
  assign head_v   = tq_n_q != 0;
  assign head_ext = tq[tq_rp_q];
  assign s_head   = (sq_n_q != 0) ? sq[sq_rp_q] : sb_rdata;
  assign e_head   = (eq_n_q != 0) ? eq[eq_rp_q] : acc_rdata_i;
  assign pop_s    = head_v && !head_ext && (sq_n_q != 0 || s_in);
  assign pop_e    = head_v &&  head_ext && (eq_n_q != 0 || e_in);
  assign a_rvalid = pop_s || pop_e;
  assign a_rdata  = pop_e ? e_head : s_head;
  always_ff @(posedge clk_i) begin
    if (a_go) tq[tq_wp_q] <= a_ext;
    if (s_in && !(pop_s && sq_n_q == 0)) sq[sq_wp_q] <= sb_rdata;
    if (e_in && !(pop_e && eq_n_q == 0)) eq[eq_wp_q] <= acc_rdata_i;
  end
  always_ff @(posedge clk_i or negedge rst_ni)
    if (!rst_ni) begin
      {tq_wp_q, tq_rp_q, tq_n_q, sq_wp_q, sq_rp_q, sq_n_q, eq_wp_q, eq_rp_q, eq_n_q} <= '0; b_pipe_q <= '0;
    end else begin
      b_pipe_q <= SRAM_RLAT_B'({b_rd_x, b_pipe_q} >> 1);
      if (a_go) tq_wp_q <= tq_wp_q + 1;
      if (a_rvalid) tq_rp_q <= tq_rp_q + 1;
      tq_n_q <= tq_n_q + (a_go ? 1 : 0) - (a_rvalid ? 1 : 0);
      begin : sfifo
        logic push, pop;
        push = s_in && !(pop_s && sq_n_q == 0);           // not bypassed
        pop  = pop_s && sq_n_q != 0;
        if (push) sq_wp_q <= sq_wp_q + 1;
        if (pop)  sq_rp_q <= sq_rp_q + 1;
        sq_n_q <= sq_n_q + (push ? 1 : 0) - (pop ? 1 : 0);
      end
      begin : efifo
        logic push, pop;
        push = e_in && !(pop_e && eq_n_q == 0);
        pop  = pop_e && eq_n_q != 0;
        if (push) eq_wp_q <= eq_wp_q + 1;
        if (pop)  eq_rp_q <= eq_rp_q + 1;
        eq_n_q <= eq_n_q + (push ? 1 : 0) - (pop ? 1 : 0);
      end
    end
  // loader read response: imem after 1 cycle (i_rdata), SRAM after SRAM_RLAT cycles (port A)
  logic             ld_i_q;
  logic [ALAT-1:0] ld_s_q;
  always_ff @(posedge clk_i) begin
    ld_i_q <= ld_imem && !ld_we_i;
    ld_s_q <= ALAT'({ld_sram && !ld_we_i, ld_s_q} >> 1);
  end
  assign ld_rvalid_o = ld_i_q || ld_s_q[0];
  assign ld_rdata_o  = ld_i_q ? im_rdata_q : sa_rdata;
`ifndef SYNTHESIS
  always_ff @(posedge clk_i) begin
    if (rst_ni && a_req && a_we && a_ext) $error("accelerator write to DDR address %h", a_addr);
    if (rst_ni && eq_n_q >= EQ) $error("acc external line FIFO overflow");
  end
`endif
endmodule
