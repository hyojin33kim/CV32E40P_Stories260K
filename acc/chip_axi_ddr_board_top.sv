// ZCU104 preparation top: existing DDR datapath, CPU-only stop/reset and always-on DM.
// AXI master reset is system reset, NEVER RUN/ndmreset. System reset/reconfiguration
// requires an externally quiescent/isolated fabric. This top does not provide isolation.
module chip_axi_ddr_board_top #(
    parameter int ACC_LANES   = 4,
    parameter int VFU_LANES   = 4,
    parameter int ACC_RUN     = 8,
    parameter int ACC_FDEPTH  = 256,
    parameter int CPU_FPU_LAT = 4,
    parameter int ACC_FPU_LAT = 4,
    parameter int VFU_FPU_LAT = 4,
    parameter int SRAM_RLAT   = 1,
    parameter int SRAM_RLAT_B = 2,
    parameter int SRAM_CASCADE = 0,
    parameter bit SRAM_BREG    = 1'b1,
    parameter bit SRAM_AREG    = 1'b0,
    parameter logic [31:0] DDR_WIN = 32'h0020_0000,   // external (DDR) window 0 .. DDR_WIN; the SRAM starts there
    parameter int SRAM_LINES   = 8192,               // SRAM size in 16-byte lines (65536 = 1 MiB)
    parameter bit HOLD_EN      = 1'b1,    // 0 = mutation for acc/tb_kvwr: reads do not wait for stores (the test must then fail)
    parameter int AXI_MAXB     = 16,
    parameter int AXI_WT       = 3,
    parameter int AXI_CRED     = 48,
    parameter bit ENABLE_DM = 1'b1,
    parameter logic [32:0] DDR_PHYS_LIMIT = 33'h080000000
) (
    input  logic        clk_i,
    input  logic        rst_ni,
    // AXI4-Lite slave
    input  logic [25:0] s_axi_awaddr,
    input  logic        s_axi_awvalid,
    output logic        s_axi_awready,
    input  logic [31:0] s_axi_wdata,
    input  logic [ 3:0] s_axi_wstrb,
    input  logic        s_axi_wvalid,
    output logic        s_axi_wready,
    output logic [ 1:0] s_axi_bresp,
    output logic        s_axi_bvalid,
    input  logic        s_axi_bready,
    input  logic [25:0] s_axi_araddr,
    input  logic        s_axi_arvalid,
    output logic        s_axi_arready,
    output logic [31:0] s_axi_rdata,
    output logic [ 1:0] s_axi_rresp,
    output logic        s_axi_rvalid,
    input  logic        s_axi_rready,
    // AXI4 read master (128-bit) to DDR
    output logic [31:0] m_axi_araddr,
    output logic [ 7:0] m_axi_arlen,
    output logic [ 2:0] m_axi_arsize,
    output logic [ 1:0] m_axi_arburst,
    output logic        m_axi_arvalid,
    input  logic        m_axi_arready,
    input  logic [127:0] m_axi_rdata,
    input  logic [ 1:0] m_axi_rresp,
    input  logic        m_axi_rlast,
    input  logic        m_axi_rvalid,
    output logic        m_axi_rready,
    // AXI4 write master (128-bit): CPU stores into the DDR window (KV cache), docs/DDR_ARCH_PLAN.md P1
    output logic [31:0] m_axi_awaddr,
    output logic [ 7:0] m_axi_awlen,
    output logic [ 2:0] m_axi_awsize,
    output logic [ 1:0] m_axi_awburst,
    output logic        m_axi_awvalid,
    input  logic        m_axi_awready,
    output logic [127:0] m_axi_wdata,
    output logic [15:0] m_axi_wstrb,
    output logic        m_axi_wlast,
    output logic        m_axi_wvalid,
    input  logic        m_axi_wready,
    input  logic [ 1:0] m_axi_bresp,
    input  logic        m_axi_bvalid,
    output logic        m_axi_bready,
    input logic jtag_tck_i,jtag_tms_i,jtag_trst_ni,jtag_tdi_i,
    output logic jtag_tdo_o,
    output logic        done_o
);
  // ---------------------------------------------------------------- control registers
  logic        run_q, done_q;
  logic [31:0] done_v_q, cyc_q, ddr_base_q;
  logic        core_rst_n, ext_err;
  logic ndmreset,dbg_halted,rd_busy,wr_busy,bus_busy,base_valid_q,hold_core,stopped_safe;
  logic guard_write,guard_start,guard_reject,write_legal;
  logic [31:0] reject_count_q;
  logic [31:0] burst_base_q,line_base_q,write_base_q;
  logic [1:0] bresp_q,rresp_q;
  logic [3:0] wstrb_q;
  logic [32:0] candidate_end;
  assign bus_busy=rd_busy || wr_busy || m_axi_rvalid || m_axi_bvalid;
  assign candidate_end={1'b0,wdata_q}+33'(DDR_WIN);
  assign write_legal=wstrb_q==4'hf && addr_q[1:0]==0;
  assign guard_write=st_q==S_WR && is_ctrl && addr_q[6:2]==0 && write_legal;
  ddr_board_guard lifecycle(.clk_i,.rst_ni,.ctrl_write_i(guard_write),.ctrl_run_i(wdata_q[0]),
    .base_valid_i(base_valid_q),.bus_busy_i(bus_busy),.bus_error_i(ext_err),.ndmreset_i(ndmreset),
    .run_o(run_q),.core_reset_no(core_rst_n),.hold_o(hold_core),.stopped_o(stopped_safe),
    .start_o(guard_start),.reject_o(guard_reject));
  assign done_o = done_q;

  logic        d_req, d_gnt, d_rvalid, d_we;
  logic [ 3:0] d_be;
  logic [31:0] d_addr, d_wdata, d_rdata;
  logic        a_req, a_we, a_gnt, a_rvalid;
  logic [31:0] a_addr, a_wdata;
  logic [127:0] a_rdata;
  logic        ld_req, ld_we, ld_rvalid;
  logic [31:0] pf_gemv, pf_vfu, pf_stall, pf_rd, pf_tq, pf_eq;
  logic [31:0] ld_addr, ld_wdata, ld_rdata;

  generate if(ENABLE_DM) begin: g_dm
  soc_chip_dm #(.ACC_LANES(ACC_LANES), .VFU_LANES(VFU_LANES), .ACC_RUN(ACC_RUN), .ACC_FDEPTH(ACC_FDEPTH),
             .CPU_FPU_LAT(CPU_FPU_LAT), .ACC_FPU_LAT(ACC_FPU_LAT), .VFU_FPU_LAT(VFU_FPU_LAT),
             .SRAM_RLAT(SRAM_RLAT), .SRAM_RLAT_B(SRAM_RLAT_B), .SRAM_CASCADE(SRAM_CASCADE),
             .SRAM_BREG(SRAM_BREG), .SRAM_AREG(SRAM_AREG), .WEIGHTS_ONCHIP(1'b0), .SRAM_BASE_X(DDR_WIN), .SRAM_LINES_X(SRAM_LINES)) chip_i (
      .clk_i, .rst_ni(core_rst_n), .dm_rst_ni(rst_ni), .fetch_enable_i(1'b1),
      .ld_req_i(ld_req), .ld_we_i(ld_we), .ld_addr_i(ld_addr), .ld_wdata_i(ld_wdata),
      .ld_rdata_o(ld_rdata), .ld_rvalid_o(ld_rvalid),
      .data_req_o(d_req), .data_gnt_i(d_gnt), .data_rvalid_i(d_rvalid), .data_we_o(d_we),
      .data_be_o(d_be), .data_addr_o(d_addr), .data_wdata_o(d_wdata), .data_rdata_i(d_rdata),
      .acc_req_o(a_req), .acc_we_o(a_we), .acc_addr_o(a_addr), .acc_wdata_o(a_wdata),
      .acc_gnt_i(a_gnt), .acc_rvalid_i(a_rvalid), .acc_rdata_i(a_rdata),
      .dbg_instr_req_o(), .dbg_instr_addr_o(), .dbg_data_req_o(), .dbg_data_we_o(), .dbg_data_addr_o(),
      .perf_gemv_busy_o(pf_gemv), .perf_vfu_busy_o(pf_vfu), .perf_acc_stall_o(pf_stall), .perf_acc_rd_o(pf_rd),
      .perf_tq_full_o(pf_tq), .perf_eq_max_o(pf_eq),
      .jtag_tck_i,.jtag_tms_i,.jtag_trst_ni,.jtag_tdi_i,.jtag_tdo_o,
      .ndmreset_o(ndmreset),.debug_halted_o(dbg_halted));

  end else begin: g_no_dm
    assign ndmreset=0;assign dbg_halted=0;assign jtag_tdo_o=0;
  soc_chip #(.ACC_LANES(ACC_LANES), .VFU_LANES(VFU_LANES), .ACC_RUN(ACC_RUN), .ACC_FDEPTH(ACC_FDEPTH),
             .CPU_FPU_LAT(CPU_FPU_LAT), .ACC_FPU_LAT(ACC_FPU_LAT), .VFU_FPU_LAT(VFU_FPU_LAT),
             .SRAM_RLAT(SRAM_RLAT), .SRAM_RLAT_B(SRAM_RLAT_B), .SRAM_CASCADE(SRAM_CASCADE),
             .SRAM_BREG(SRAM_BREG), .SRAM_AREG(SRAM_AREG), .WEIGHTS_ONCHIP(1'b0), .SRAM_BASE_X(DDR_WIN), .SRAM_LINES_X(SRAM_LINES)) chip_plain_i (
      .clk_i, .rst_ni(core_rst_n), .fetch_enable_i(1'b1),
      .ld_req_i(ld_req), .ld_we_i(ld_we), .ld_addr_i(ld_addr), .ld_wdata_i(ld_wdata),
      .ld_rdata_o(ld_rdata), .ld_rvalid_o(ld_rvalid),
      .data_req_o(d_req), .data_gnt_i(d_gnt), .data_rvalid_i(d_rvalid), .data_we_o(d_we),
      .data_be_o(d_be), .data_addr_o(d_addr), .data_wdata_o(d_wdata), .data_rdata_i(d_rdata),
      .acc_req_o(a_req), .acc_we_o(a_we), .acc_addr_o(a_addr), .acc_wdata_o(a_wdata),
      .acc_gnt_i(a_gnt), .acc_rvalid_i(a_rvalid), .acc_rdata_i(a_rdata),
      .dbg_instr_req_o(), .dbg_instr_addr_o(), .dbg_data_req_o(), .dbg_data_we_o(), .dbg_data_addr_o(),
      .perf_gemv_busy_o(pf_gemv), .perf_vfu_busy_o(pf_vfu), .perf_acc_stall_o(pf_stall), .perf_acc_rd_o(pf_rd),
      .perf_tq_full_o(pf_tq), .perf_eq_max_o(pf_eq),
      .dm_debug_req_i(1'b0),.dm_slave_req_o(),.dm_slave_we_o(),.dm_slave_addr_o(),
      .dm_slave_be_o(),.dm_slave_wdata_o(),.dm_slave_rdata_i(32'd0),.debug_halted_o());

  end endgenerate

  // ---------------------------------------------------------------- DDR read master
  logic        c_gnt, c_rvalid, ax_err;
  logic [31:0] c_rdata, n_bursts, n_lines;
  logic        ext_w, ext_rd, mm_rv_q, ext_out_q;
  assign ext_w  = d_addr < DDR_WIN;                 // weight region (DDR)
  assign ext_rd = d_req && ext_w && !d_we && !mm_rv_q;    // CPU read of DDR (no MMIO response pending)
  axi_ext_rd #(.MAXB(AXI_MAXB), .WT(AXI_WT), .CRED(AXI_CRED), .EXPORT_BUSY(1)) axi_i (
      .clk_i,
`ifdef MUT_BOARD_AXI_RESET
      .rst_ni(core_rst_n),
`else
      .rst_ni(rst_ni),
`endif
      .base_i(ddr_base_q), .hold_i(HOLD_EN && wr_busy),
      .acc_req_i(a_req && core_rst_n), .acc_addr_i(a_addr), .acc_gnt_o(a_gnt), .acc_rvalid_o(a_rvalid), .acc_rdata_o(a_rdata),
      .cpu_req_i(ext_rd && core_rst_n), .cpu_addr_i(d_addr), .cpu_gnt_o(c_gnt), .cpu_rvalid_o(c_rvalid), .cpu_rdata_o(c_rdata),
      .m_araddr_o(m_axi_araddr), .m_arlen_o(m_axi_arlen), .m_arvalid_o(m_axi_arvalid), .m_arready_i(m_axi_arready),
      .m_rdata_i(m_axi_rdata), .m_rresp_i(m_axi_rresp), .m_rlast_i(m_axi_rlast), .m_rvalid_i(m_axi_rvalid),
      .m_rready_o(m_axi_rready), .err_o(ax_err), .n_bursts_o(n_bursts), .n_lines_o(n_lines),.busy_o(rd_busy));
  assign m_axi_arsize  = 3'd4;       // 16 bytes
  assign m_axi_arburst = 2'b01;      // INCR

  // CPU stores into the DDR window go to the write master. A store is granted when the master's FIFO has room and no CPU read of DDR is outstanding
  // (responses stay in order). Reads of DDR (CPU and accelerator) wait while any store is not yet written (wr_busy).
  logic wr_gnt, wr_err;
  logic [31:0] n_writes;
  axi_ext_wr wr_i (
      .clk_i,
`ifdef MUT_BOARD_AXI_RESET
      .rst_ni(core_rst_n),
`else
      .rst_ni(rst_ni),
`endif
      .base_i(ddr_base_q),
      .cpu_req_i(d_req && core_rst_n && ext_w && d_we && c_gnt), .cpu_addr_i(d_addr), .cpu_be_i(d_be), .cpu_wdata_i(d_wdata), .cpu_gnt_o(wr_gnt), .busy_o(wr_busy),
      .m_awaddr_o(m_axi_awaddr), .m_awlen_o(m_axi_awlen), .m_awvalid_o(m_axi_awvalid), .m_awready_i(m_axi_awready),
      .m_wdata_o(m_axi_wdata), .m_wstrb_o(m_axi_wstrb), .m_wlast_o(m_axi_wlast), .m_wvalid_o(m_axi_wvalid), .m_wready_i(m_axi_wready),
      .m_bresp_i(m_axi_bresp), .m_bvalid_i(m_axi_bvalid), .m_bready_o(m_axi_bready), .err_o(wr_err), .n_writes_o(n_writes));
  assign m_axi_awsize  = 3'd4;
  assign m_axi_awburst = 2'b01;

  // CPU data port: DDR reads go to the master; everything else (the DONE write, sim MMIO) is answered
  // next cycle. Responses stay in order: MMIO only while no DDR read is outstanding and vice versa.
  logic mm_req;
  assign mm_req = d_req && !ext_w && !ext_out_q;
  assign d_gnt  = ext_w ? (!d_we ? (c_gnt && !mm_rv_q) : (c_gnt && wr_gnt)) : !ext_out_q;
  assign d_rvalid = c_rvalid || mm_rv_q;
  assign d_rdata  = c_rvalid ? c_rdata : 32'h0;
  always_ff @(posedge clk_i or negedge core_rst_n)
    if (!core_rst_n) begin mm_rv_q <= 1'b0; ext_out_q <= 1'b0; end
    else begin
      mm_rv_q <= (mm_req && d_gnt) || (d_req && ext_w && d_we && d_gnt);   // a store to the DDR window is accepted by axi_ext_wr (response next cycle)
      if (ext_rd && c_gnt) ext_out_q <= 1'b1;
      else if (c_rvalid) ext_out_q <= 1'b0;
    end
  assign ext_err = ax_err || wr_err;

  // ---------------------------------------------------------------- AXI4-Lite slave
  typedef enum logic [2:0] {S_IDLE, S_WR, S_B, S_RD, S_RWAIT, S_R} st_e;
  st_e st_q;
  logic [25:0] addr_q;
  logic [31:0] wdata_q, rdata_q;
  logic        is_mem, is_ctrl;
  localparam logic [25:0] SRAM_END26 = 26'(DDR_WIN) + 26'(SRAM_LINES) * 26'd16;
  assign is_mem  = (addr_q >= 26'(DDR_WIN) && addr_q < SRAM_END26) || (addr_q >= 26'h100_0000 && addr_q < 26'h100_4000);
  assign is_ctrl = addr_q[25:7] == 19'(26'h200_0000 >> 7);

  assign s_axi_awready = st_q == S_IDLE && s_axi_awvalid && s_axi_wvalid;
  assign s_axi_wready  = s_axi_awready;
  assign s_axi_arready = st_q == S_IDLE && !(s_axi_awvalid && s_axi_wvalid) && s_axi_arvalid;
  assign s_axi_bvalid  = st_q == S_B;
  assign s_axi_bresp = bresp_q;
  assign s_axi_rvalid  = st_q == S_R;
  assign s_axi_rresp = rresp_q;
  assign s_axi_rdata   = rdata_q;

  assign ld_req = stopped_safe && is_mem && addr_q[1:0]==0 && ((st_q==S_WR && write_legal) || st_q==S_RD);
  assign ld_we    = st_q == S_WR;
  assign ld_addr  = addr_q < SRAM_END26 ? 32'(addr_q) : 32'h0100_0000 + 32'(addr_q[13:0]);
  assign ld_wdata = wdata_q;

  task automatic reject_write;
    bresp_q<=2'b10;
    reject_count_q<=reject_count_q+1;
  endtask
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      st_q<=S_IDLE;addr_q<=0;wdata_q<=0;wstrb_q<=0;rdata_q<=0;bresp_q<=0;rresp_q<=0;
      done_q<=0;done_v_q<=0;cyc_q<=0;ddr_base_q<=0;base_valid_q<=0;reject_count_q<=0;
      burst_base_q<=0;line_base_q<=0;write_base_q<=0;
    end else begin
      if(core_rst_n && !done_q) cyc_q<=cyc_q+1;
      if(core_rst_n && d_req && d_gnt && d_we && d_addr==32'h2000_0000) begin done_q<=1;done_v_q<=d_wdata;end
      if(ndmreset) begin done_q<=0;done_v_q<=0;cyc_q<=0;end
      if(guard_start) begin
        done_q<=0;done_v_q<=0;cyc_q<=0;
        burst_base_q<=n_bursts;line_base_q<=n_lines;write_base_q<=n_writes;
      end
      case(st_q)
        S_IDLE: begin
          if(s_axi_awready) begin
            addr_q<=s_axi_awaddr;wdata_q<=s_axi_wdata;wstrb_q<=s_axi_wstrb;bresp_q<=0;st_q<=S_WR;
          end else if(s_axi_arready) begin addr_q<=s_axi_araddr;rresp_q<=0;st_q<=S_RD;end
        end
        S_WR: begin
          if(!write_legal) reject_write();
          else if(is_ctrl) begin
            case(addr_q[6:2])
              0: if(guard_reject) reject_write();
              4: begin
                if(stopped_safe && wdata_q[11:0]==0 && candidate_end<=DDR_PHYS_LIMIT) begin
                  ddr_base_q<=wdata_q;base_valid_q<=1;
                end else reject_write();
              end
              23: begin // DISARM: remove stale DMA address before releasing its PS buffer.
                if(stopped_safe && wdata_q==1) begin base_valid_q<=0;ddr_base_q<=0;end
                else reject_write();
              end
              default: reject_write();
            endcase
          end else if(!is_mem || !stopped_safe) reject_write();
          st_q<=S_B;
        end
        S_B: if(s_axi_bready) st_q<=S_IDLE;
        S_RD: begin
          rdata_q<=0;
          if(addr_q[1:0]!=0) begin rresp_q<=2'b10;st_q<=S_R;end
          else if(is_mem) begin
            if(stopped_safe) st_q<=S_RWAIT;
            else begin rresp_q<=2'b10;st_q<=S_R;end
          end else begin
            st_q<=S_R;
            if(is_ctrl) case(addr_q[6:2])
              0:rdata_q<={31'd0,run_q};
              1:rdata_q<={30'd0,ext_err,done_q};
              2:rdata_q<=done_v_q;
              3:rdata_q<=cyc_q;
              4:rdata_q<=ddr_base_q;
              5:rdata_q<=n_bursts-burst_base_q;
              6:rdata_q<=n_lines-line_base_q;
              7:rdata_q<=n_writes-write_base_q;
              8:rdata_q<=pf_gemv;
              9:rdata_q<=pf_vfu;
              10:rdata_q<=pf_stall;
              11:rdata_q<=pf_rd;
              12:rdata_q<=pf_tq;
              13:rdata_q<=pf_eq;
              14:rdata_q<={24'd0,(reject_count_q!=0),base_valid_q,hold_core,ndmreset,core_rst_n,wr_busy,rd_busy,bus_busy};
              15:rdata_q<=32'h44445231; // DDR1
              16:rdata_q<=DDR_WIN;
              17:rdata_q<=32'(SRAM_LINES)*16;
              18:rdata_q<=16384;
              19:rdata_q<={29'd0,ndmreset,dbg_halted,ENABLE_DM};
              20:rdata_q<=reject_count_q;
              21:rdata_q<=DDR_PHYS_LIMIT[31:0];
              22:rdata_q<=1; // ABI
              23:rdata_q<={31'd0,base_valid_q};
              default:rresp_q<=2'b10;
            endcase
            else rresp_q<=2'b10;
          end
        end
        S_RWAIT: if(ld_rvalid) begin rdata_q<=ld_rdata;st_q<=S_R;end
        S_R: if(s_axi_rready) st_q<=S_IDLE;
        default:st_q<=S_IDLE;
      endcase
    end
  end
endmodule
