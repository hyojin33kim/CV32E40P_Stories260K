// Vivado xsim testbench for chip_axi_ddr_top in the DDR layout of docs/DDR_ARCH_PLAN.md P2 (2 MiB DDR window with weights and the KV cache, 128 KiB SRAM):
// the board flow, no backdoor except the DDR content (the PS writes DDR through its own path).
//   1. DDR window content (win.hex, 128-bit lines) is placed in the DDR model; imem (imem.hex) and the SRAM (sram.hex, every word) go through AXI4-Lite
//   2. DDR_BASE is written, RUN = 1, STATUS.DONE is polled
//   3. RUN = 0, the SRAM is read back through AXI4-Lite; files dump_sram.hex (32-bit words) and dump_win.hex (the DDR model, 128-bit lines)
// DDR model (AXI4, 128-bit): reads return after RLAT cycles, one beat per cycle, the data is the memory content when the AR was accepted;
// writes are applied when their B response is delivered (WLAT cycles after AW and W), the weakest ordering AXI guarantees.
// Output line: "TB DONE run_cycles=<CYCLES register>".
`timescale 1ns / 1ps
module tb_ddr;
  localparam int WIN = 32'h0020_0000, SRAM_LINES = 8192, IMEM_WORDS = 4096;
  localparam int WIN_LINES = WIN / 16, SRAM_WORDS = SRAM_LINES * 4;
  localparam logic [31:0] DDR_BASE = 32'h4000_0000;
  localparam int RLAT = 40, WLAT = 20;
  logic clk = 1'b0, rst_n = 1'b0;
  always #4.1665 clk = ~clk;                      // 120 MHz (the period only matters for waveforms)

  // AXI4-Lite master side
  logic [25:0] awaddr = 0, araddr = 0; logic awvalid = 0, wvalid = 0, bready = 0, arvalid = 0, rready = 0;
  logic [31:0] wdata = 0; logic [3:0] wstrb = 4'hf;
  wire awready, wready, bvalid, arready, rvalid; wire [1:0] bresp, rresp; wire [31:0] rdata;
  // AXI4 DDR side
  wire [31:0] m_araddr; wire [7:0] m_arlen; wire [2:0] m_arsize; wire [1:0] m_arburst; wire m_arvalid; logic m_arready = 1'b0;
  logic [127:0] m_rdata = '0; logic [1:0] m_rresp = '0; logic m_rlast = 1'b0, m_rvalid = 1'b0; wire m_rready;
  wire [31:0] m_awaddr; wire [7:0] m_awlen; wire [2:0] m_awsize; wire [1:0] m_awburst; wire m_awvalid; logic m_awready = 1'b0;
  wire [127:0] m_wdata; wire [15:0] m_wstrb; wire m_wlast, m_wvalid; logic m_wready = 1'b0;
  logic [1:0] m_bresp = '0; logic m_bvalid = 1'b0; wire m_bready;
  wire done_o;

  chip_axi_ddr_top #(.DDR_WIN(WIN), .SRAM_LINES(SRAM_LINES)) dut (
      .clk_i(clk), .rst_ni(rst_n),
      .s_axi_awaddr(awaddr), .s_axi_awvalid(awvalid), .s_axi_awready(awready), .s_axi_wdata(wdata), .s_axi_wstrb(wstrb), .s_axi_wvalid(wvalid),
      .s_axi_wready(wready), .s_axi_bresp(bresp), .s_axi_bvalid(bvalid), .s_axi_bready(bready),
      .s_axi_araddr(araddr), .s_axi_arvalid(arvalid), .s_axi_arready(arready), .s_axi_rdata(rdata), .s_axi_rresp(rresp), .s_axi_rvalid(rvalid), .s_axi_rready(rready),
      .m_axi_araddr(m_araddr), .m_axi_arlen(m_arlen), .m_axi_arsize(m_arsize), .m_axi_arburst(m_arburst), .m_axi_arvalid(m_arvalid), .m_axi_arready(m_arready),
      .m_axi_rdata(m_rdata), .m_axi_rresp(m_rresp), .m_axi_rlast(m_rlast), .m_axi_rvalid(m_rvalid), .m_axi_rready(m_rready),
      .m_axi_awaddr(m_awaddr), .m_axi_awlen(m_awlen), .m_axi_awsize(m_awsize), .m_axi_awburst(m_awburst), .m_axi_awvalid(m_awvalid), .m_axi_awready(m_awready),
      .m_axi_wdata(m_wdata), .m_axi_wstrb(m_wstrb), .m_axi_wlast(m_wlast), .m_axi_wvalid(m_wvalid), .m_axi_wready(m_wready),
      .m_axi_bresp(m_bresp), .m_axi_bvalid(m_bvalid), .m_axi_bready(m_bready), .done_o(done_o));

  // ------------------------------------------------------------------ DDR model
  logic [127:0] ddr[WIN_LINES];
  longint cyc = 0;
  always @(posedge clk) cyc <= cyc + 1;
  // reads: a ring of 16 bursts, each with the data captured at AR time
  localparam int RQ = 16;
  logic [127:0] rb_data[RQ][16]; int rb_len[RQ], rb_beat[RQ]; longint rb_due[RQ]; int rb_wp = 0, rb_rp = 0, rb_n = 0;
  // writes: AW and W are paired in order; B after WLAT cycles; the memory is written when B is delivered
  localparam int WQ = 8;
  logic [31:0] wa_addr[WQ]; int wa_wp = 0, wa_rp = 0, wa_n = 0;
  logic [127:0] wd_data[WQ]; logic [15:0] wd_strb[WQ]; int wd_wp = 0, wd_rp = 0, wd_n = 0;
  logic [31:0] wb_addr[WQ]; logic [127:0] wb_data[WQ]; logic [15:0] wb_strb[WQ]; longint wb_due[WQ]; int wb_wp = 0, wb_rp = 0, wb_n = 0;
  int bad = 0, n_wr = 0;
  int n, base_line, line;                          // assigned in the always block (a declaration initializer would run only once)
  always @(posedge clk) begin
    // read data channel (values set after the edge, sampled by the DUT at the next edge)
    if (m_rvalid && m_rready) begin
      if (rb_beat[rb_rp] == rb_len[rb_rp]) begin rb_rp = (rb_rp + 1) % RQ; rb_n--; end else rb_beat[rb_rp]++;
    end
    // accept AR (arready is 1 whenever the ring has room)
    if (m_arvalid && m_arready) begin
      n = m_arlen + 1; base_line = (m_araddr - DDR_BASE) / 16;
      if (m_araddr < DDR_BASE || base_line + n > WIN_LINES) bad++;
      else begin
        for (int b = 0; b < n; b++) rb_data[rb_wp][b] = ddr[base_line + b];
        rb_len[rb_wp] = m_arlen; rb_beat[rb_wp] = 0; rb_due[rb_wp] = cyc + RLAT; rb_wp = (rb_wp + 1) % RQ; rb_n++;
      end
    end
    // accept AW and W
    if (m_awvalid && m_awready) begin wa_addr[wa_wp] = m_awaddr; wa_wp = (wa_wp + 1) % WQ; wa_n++; if (m_awlen != 0) bad++; end
    if (m_wvalid && m_wready) begin wd_data[wd_wp] = m_wdata; wd_strb[wd_wp] = m_wstrb; wd_wp = (wd_wp + 1) % WQ; wd_n++; end
    while (wa_n > 0 && wd_n > 0) begin
      wb_addr[wb_wp] = wa_addr[wa_rp]; wb_data[wb_wp] = wd_data[wd_rp]; wb_strb[wb_wp] = wd_strb[wd_rp]; wb_due[wb_wp] = cyc + WLAT;
      wb_wp = (wb_wp + 1) % WQ; wb_n++; wa_rp = (wa_rp + 1) % WQ; wa_n--; wd_rp = (wd_rp + 1) % WQ; wd_n--;
    end
    // B delivered at this edge: apply the write
    if (m_bvalid && m_bready) begin
      line = (wb_addr[wb_rp] - DDR_BASE) / 16;
      if (wb_addr[wb_rp] < DDR_BASE || line >= WIN_LINES) bad++;
      else for (int i = 0; i < 16; i++) if (wb_strb[wb_rp][i]) ddr[line][8*i +: 8] = wb_data[wb_rp][8*i +: 8];
      wb_rp = (wb_rp + 1) % WQ; wb_n--; n_wr++;
    end
  end
  // outputs of the model after each edge
  always @(negedge clk) begin
    m_arready <= (rb_n < RQ - 1) && rst_n;
    m_awready <= (wa_n < WQ - 2); m_wready <= (wd_n < WQ - 2);
    m_bvalid  <= (wb_n > 0) && (cyc >= wb_due[wb_rp]); m_bresp <= 2'b00;
    if (rb_n > 0 && cyc >= rb_due[rb_rp] + rb_beat[rb_rp]) begin
      m_rvalid <= 1'b1; m_rdata <= rb_data[rb_rp][rb_beat[rb_rp]]; m_rlast <= (rb_beat[rb_rp] == rb_len[rb_rp]); m_rresp <= 2'b00;
    end else begin m_rvalid <= 1'b0; m_rlast <= 1'b0; end
  end

  // ------------------------------------------------------------------ AXI4-Lite master tasks (one transaction at a time)
  // Signals are driven at the falling edge and sampled 1 ps later: awready and arready of the DUT are combinational on the valid signals, and reading
  // them in the same time step as the drive returns the old value (a race that made the first version deadlock).
  task automatic axil_write(input logic [25:0] a, input logic [31:0] d);
    @(negedge clk); awaddr = a; awvalid = 1; wdata = d; wstrb = 4'hf; wvalid = 1; bready = 0; #0.001;
    while (!awready) begin @(negedge clk); #0.001; end
    @(posedge clk); @(negedge clk); awvalid = 0; wvalid = 0; bready = 1; #0.001;
    while (!bvalid) begin @(negedge clk); #0.001; end
    @(posedge clk); @(negedge clk); bready = 0;
  endtask
  task automatic axil_read(input logic [25:0] a, output logic [31:0] d);
    @(negedge clk); araddr = a; arvalid = 1; rready = 0; #0.001;
    while (!arready) begin @(negedge clk); #0.001; end
    @(posedge clk); @(negedge clk); arvalid = 0; rready = 1; #0.001;
    while (!rvalid) begin @(negedge clk); #0.001; end
    d = rdata;
    @(posedge clk); @(negedge clk); rready = 0;
  endtask

  logic [31:0] imem_img[IMEM_WORDS], sram_img[SRAM_WORDS], sram_dump[SRAM_WORDS];
  logic [31:0] v, run_cycles; int fd, maxcyc, polls, nimem, nsram;
  initial begin
    $display("TB initial at %0t", $time); $fflush();
    if (!$value$plusargs("MAXCYC=%d", maxcyc)) maxcyc = 0;
    if (!$value$plusargs("NIMEM=%d", nimem)) nimem = IMEM_WORDS;     // fewer words: a quick handshake check, not a run
    if (!$value$plusargs("NSRAM=%d", nsram)) nsram = SRAM_WORDS;
    $readmemh("win.hex", ddr);
    $readmemh("imem.hex", imem_img);
    $readmemh("sram.hex", sram_img);
    $display("TB images read at %0t", $time); $fflush();
    repeat (10) @(posedge clk);
    @(negedge clk); rst_n = 1;
    repeat (5) @(posedge clk);
    $display("TB reset released at %0t", $time); $fflush();
    axil_write(26'h200_0000, 0);                                       // core held
    $display("TB first AXI4-Lite write done at %0t", $time); $fflush();
    $display("TB start loading at %0t", $time); $fflush();
    for (int i = 0; i < nimem; i++) begin axil_write(26'h100_0000 + 4 * i, imem_img[i]); if (i % 1024 == 0) begin $display("TB imem %0d at %0t", i, $time); $fflush(); end end
    for (int i = 0; i < nsram; i++) begin axil_write(26'(WIN) + 4 * i, sram_img[i]); if (i % 8192 == 0) begin $display("TB sram %0d at %0t", i, $time); $fflush(); end end   // every word: the 4-state SRAM model starts as X
    $display("TB loaded imem %0d words, sram %0d words at %0t", nimem, nsram, $time); $fflush();
    axil_write(26'h200_0010, DDR_BASE);
    axil_write(26'h200_0000, 1);                                       // run
    polls = 0;
    forever begin
      repeat (200) @(posedge clk);
      axil_read(26'h200_0004, v); polls++;
      if (v[0]) break;
      if (maxcyc > 0 && polls * 205 >= maxcyc) begin $display("TB MAXCYC reached"); $finish; end
      if (polls % 100 == 0) begin $display("TB running, about %0d cycles", polls * 205); $fflush(); end
    end
    axil_read(26'h200_000C, run_cycles);
    $display("TB DONE run_cycles=%0d writes=%0d bad=%0d", run_cycles, n_wr, bad); $fflush();
    axil_write(26'h200_0000, 0);                                       // hold, then read the SRAM back
    for (int i = 0; i < SRAM_WORDS; i++) begin axil_read(26'(WIN) + 4 * i, v); sram_dump[i] = v; end
    fd = $fopen("dump_sram.hex", "w"); for (int i = 0; i < SRAM_WORDS; i++) $fdisplay(fd, "%08h", sram_dump[i]); $fclose(fd);
    fd = $fopen("dump_win.hex", "w"); for (int i = 0; i < WIN_LINES; i++) $fdisplay(fd, "%032h", ddr[i]); $fclose(fd);
    $display("TB WROTE dumps");
    $finish;
  end
endmodule
