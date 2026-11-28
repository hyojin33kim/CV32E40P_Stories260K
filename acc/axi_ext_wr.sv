// AXI4 write master for CPU stores into the external (DDR) window: the KV cache lives in DDR (docs/DDR_ARCH_PLAN.md, P1).
//
//   CPU word stores -> 4-entry word FIFO -> one 16-byte line buffer that merges stores of the same line -> single-beat AXI write
//   (128-bit, AWLEN 0, byte strobes). A line is written when the next store is for another line, or after WT idle cycles.
//
// Ordering (the reason for busy_o): busy_o is 1 from the cycle after a store is accepted until its B response has arrived.
// axi_ext_rd must not issue an AR while busy_o is 1 (its hold_i), so every read sees every earlier store. The store is accepted
// at the end of cycle t, busy_o is 1 from cycle t+1; a later MMIO start of an accelerator takes effect at t+2 at the earliest,
// so its first read request always meets busy_o = 1.
// cpu_gnt_o depends only on the FIFO fill level (a register), never on the store address (timing, as in axi_ext_rd).
// Responses with BRESP != OKAY set err_o (sticky).
module axi_ext_wr #(
    parameter int DEPTH = 4,      // word FIFO entries
    parameter int WT    = 4,      // idle cycles before an open line is written
    parameter int TD    = 4       // max outstanding writes (AW issued, B not yet received)
) (
    input  logic         clk_i,
    input  logic         rst_ni,
    input  logic [31:0]  base_i,           // AXI address = base_i + line address; 4 KB aligned
    // CPU store port
    input  logic         cpu_req_i,
    input  logic [31:0]  cpu_addr_i,
    input  logic [ 3:0]  cpu_be_i,
    input  logic [31:0]  cpu_wdata_i,
    output logic         cpu_gnt_o,
    output logic         busy_o,           // a store is not yet in the memory
    // AXI4 write master (128-bit)
    output logic [31:0]  m_awaddr_o,
    output logic [ 7:0]  m_awlen_o,
    output logic         m_awvalid_o,
    input  logic         m_awready_i,
    output logic [127:0] m_wdata_o,
    output logic [ 15:0] m_wstrb_o,
    output logic         m_wlast_o,
    output logic         m_wvalid_o,
    input  logic         m_wready_i,
    input  logic [  1:0] m_bresp_i,
    input  logic         m_bvalid_i,
    output logic         m_bready_o,
    output logic         err_o,
    output logic [31:0]  n_writes_o        // AXI writes issued (performance study)
);
  localparam int LW = 28;
  localparam int FW = $clog2(DEPTH);

  // ---------------------------------------------------------------- word FIFO
  logic [31:0] f_addr[DEPTH], f_data[DEPTH];
  logic [ 3:0] f_be[DEPTH];
  logic [FW-1:0] f_wp_q, f_rp_q;
  logic [FW:0]   f_n_q;
  logic push, pop;
  assign cpu_gnt_o = f_n_q < (FW+1)'(DEPTH);
  assign push = cpu_req_i && cpu_gnt_o;

  // ---------------------------------------------------------------- line buffer
  logic            lb_v_q;
  logic [LW-1:0]   lb_ln_q;
  logic [127:0]    lb_d_q;
  logic [15:0]     lb_s_q;
  logic [7:0]      idle_q;
  logic [LW-1:0]   h_ln;
  logic [1:0]      h_w;
  logic            f_ne, merge, load, flush, flush_ok;
  assign f_ne = f_n_q != 0;
  assign h_ln = f_addr[f_rp_q][31:4];
  assign h_w  = f_addr[f_rp_q][3:2];
  assign merge = f_ne && lb_v_q && h_ln == lb_ln_q;
  assign load  = f_ne && !lb_v_q;
  assign pop   = merge || load;

  // ---------------------------------------------------------------- AXI stage (one write at a time in the registers)
  logic        aw_v_q, w_v_q;
  logic [31:0] aw_a_q;
  logic [127:0] w_d_q;
  logic [15:0]  w_s_q;
  logic [$clog2(TD):0] out_n_q;
  logic stage_free;
  assign stage_free = !aw_v_q && !w_v_q;
  // flush: the open line goes out when the next store is for another line, or after WT idle cycles with an empty FIFO
  assign flush    = lb_v_q && ((f_ne && h_ln != lb_ln_q) || (!f_ne && idle_q >= 8'(WT)));
  assign flush_ok = flush && stage_free && out_n_q < (($clog2(TD) + 1)'(TD));

  assign m_awaddr_o  = aw_a_q;
  assign m_awlen_o   = 8'd0;
  assign m_awvalid_o = aw_v_q;
  assign m_wdata_o   = w_d_q;
  assign m_wstrb_o   = w_s_q;
  assign m_wlast_o   = 1'b1;
  assign m_wvalid_o  = w_v_q;
  assign m_bready_o  = 1'b1;
`ifdef MUT_BUSY_NO_OUT
  assign busy_o = f_ne || lb_v_q || aw_v_q || w_v_q;          // mutation: ignores writes waiting for B
`elsif MUT_BUSY_NO_LB
  assign busy_o = f_ne || aw_v_q || w_v_q || out_n_q != 0;    // mutation: ignores the open line
`else
  assign busy_o = f_ne || lb_v_q || aw_v_q || w_v_q || out_n_q != 0;
`endif

  always_ff @(posedge clk_i or negedge rst_ni) begin
    if (!rst_ni) begin
      f_wp_q <= '0; f_rp_q <= '0; f_n_q <= '0;
      lb_v_q <= 1'b0; lb_ln_q <= '0; lb_d_q <= '0; lb_s_q <= '0; idle_q <= '0;
      aw_v_q <= 1'b0; w_v_q <= 1'b0; aw_a_q <= '0; w_d_q <= '0; w_s_q <= '0; out_n_q <= '0;
      err_o <= 1'b0; n_writes_o <= '0;
    end else begin
      // FIFO
      if (push) begin f_addr[f_wp_q] <= cpu_addr_i; f_data[f_wp_q] <= cpu_wdata_i; f_be[f_wp_q] <= cpu_be_i; f_wp_q <= f_wp_q + 1'b1; end
      if (pop) f_rp_q <= f_rp_q + 1'b1;
      f_n_q <= f_n_q + (push ? 1 : 0) - (pop ? 1 : 0);
      // line buffer: merge or load the head word (later stores override earlier bytes)
      if (merge || load) begin
        if (load) begin lb_v_q <= 1'b1; lb_ln_q <= h_ln; lb_d_q <= '0; lb_s_q <= '0; end
        for (int j = 0; j < 4; j++) if (f_be[f_rp_q][j]) begin
          lb_d_q[32*h_w + 8*j +: 8] <= f_data[f_rp_q][8*j +: 8];
          lb_s_q[4*h_w + j] <= 1'b1;
        end
        idle_q <= '0;
      end else if (lb_v_q && idle_q != 8'hff) idle_q <= idle_q + 8'd1;
      // flush the line buffer into the AXI registers
      if (flush_ok) begin
        aw_v_q <= 1'b1; w_v_q <= 1'b1;
        aw_a_q <= base_i + {lb_ln_q, 4'b0}; w_d_q <= lb_d_q; w_s_q <= lb_s_q;
        lb_v_q <= 1'b0; idle_q <= '0;
        n_writes_o <= n_writes_o + 32'd1;
      end
      if (aw_v_q && m_awready_i) aw_v_q <= 1'b0;
      if (w_v_q && m_wready_i)   w_v_q  <= 1'b0;
      if (m_bvalid_i && m_bresp_i != 2'b00) err_o <= 1'b1;
      out_n_q <= out_n_q + (flush_ok ? 1 : 0) - (m_bvalid_i ? 1 : 0);
    end
  end
`ifndef SYNTHESIS
  always_ff @(posedge clk_i) if (rst_ni && m_bvalid_i && out_n_q == 0) $error("axi_ext_wr: unexpected B response");
  initial begin
    if (DEPTH < 2 || (DEPTH & (DEPTH - 1)) != 0) $error("axi_ext_wr: DEPTH (%0d) must be a power of two >= 2", DEPTH);
  end
`endif
endmodule
