// Common same-clock R0 DMA + real generic SRAM + burst-locked DDR routing.
// Host AXI is only for boot/test loading and observation; DMA owns fabric until retirement.
module r0_ddr_sram_subsystem(
input logic  clk_i,
input logic  rst_ni,
input logic  cmd_valid_i,
output logic  cmd_ready_o,
input logic [1535:0] cmd_data_i,
output logic  cpl_valid_o,
input logic  cpl_ready_i,
output logic [511:0] cpl_data_o,
input logic  cfg_valid_i,
output logic  cfg_ready_o,
output logic  cfg_error_o,
input logic [2:0] cfg_slot_i,
input logic [63:0] cfg_base_i,
input logic [63:0] cfg_size_i,
input logic  cfg_read_i,
input logic  cfg_write_i,
input logic  soft_reset_i,
output logic  reset_ready_o,
output logic  quiesce_o,
output logic [31:0] epoch_o,
output logic  faulted_o,
output logic  epoch_exhausted_o,
output logic  quiesce_ack_o,
output logic  quiescent_o,
output logic  protocol_fault_o,
output logic  isolation_req_o,
input logic  bus_isolated_i,
input logic mem_ready_i,
input logic dma_permit_i,
output logic fabric_quiet_o,
output logic sram_quiet_o,
output logic sram_stop_ack_o,
output logic sram_fault_o,
output logic fabric_fault_o,
output logic dma_owned_o,
output logic [31:0] dma_ddr_reads_o,
output logic [31:0] dma_ddr_writes_o,
output logic [31:0] dma_sram_reads_o,
output logic [31:0] dma_sram_writes_o,
input logic h_aw_valid,
output logic h_aw_ready,
input logic [63:0] h_aw_addr,
input logic [7:0] h_aw_len,
input logic [2:0] h_aw_size,
input logic [1:0] h_aw_burst,
input logic [3:0] h_aw_id,
input logic h_aw_lock,
input logic h_ar_valid,
output logic h_ar_ready,
input logic [63:0] h_ar_addr,
input logic [7:0] h_ar_len,
input logic [2:0] h_ar_size,
input logic [1:0] h_ar_burst,
input logic [3:0] h_ar_id,
input logic h_ar_lock,
input logic h_w_valid,
output logic h_w_ready,
input logic [127:0] h_w_data,
input logic [15:0] h_w_strb,
input logic h_w_last,
output logic h_b_valid,
input logic h_b_ready,
output logic [3:0] h_b_id,
output logic [1:0] h_b_resp,
output logic h_r_valid,
input logic h_r_ready,
output logic [127:0] h_r_data,
output logic h_r_last,
output logic [3:0] h_r_id,
output logic [1:0] h_r_resp,
output logic d_aw_valid,
input logic d_aw_ready,
output logic [63:0] d_aw_addr,
output logic [7:0] d_aw_len,
output logic [2:0] d_aw_size,
output logic [1:0] d_aw_burst,
output logic [3:0] d_aw_id,
output logic d_aw_lock,
output logic d_ar_valid,
input logic d_ar_ready,
output logic [63:0] d_ar_addr,
output logic [7:0] d_ar_len,
output logic [2:0] d_ar_size,
output logic [1:0] d_ar_burst,
output logic [3:0] d_ar_id,
output logic d_ar_lock,
output logic d_w_valid,
input logic d_w_ready,
output logic [127:0] d_w_data,
output logic [15:0] d_w_strb,
output logic d_w_last,
input logic d_b_valid,
output logic d_b_ready,
input logic [3:0] d_b_id,
input logic [1:0] d_b_resp,
input logic d_r_valid,
output logic d_r_ready,
input logic [127:0] d_r_data,
input logic d_r_last,
input logic [3:0] d_r_id,
input logic [1:0] d_r_resp,
// E91: real FP4 decoder as second client of the shared SRAM store. All of these ports default to 0, which
// keeps the previous behaviour (decoder never started, never permitted). The caller still owns the
// permission and generation hand-over (no lease here), and decoder_allow_i must only rise while the DMA is quiet.
input logic decoder_allow_i,
input logic [31:0] arb_generation_i,
input logic dec_start_valid_i,
output logic dec_start_ready_o,
input logic [9:0] dec_k_i,
input logic [31:0] dec_generation_i,
output logic dec_done_valid_o,
input logic dec_done_ready_i,
output logic dec_done_error_o,
output logic [31:0] dec_done_generation_o,
output logic dec_halted_o,
output logic arb_quiet_o,
output logic [31:0] dec_native_reads_o,
output logic [31:0] dec_native_writes_o
);
logic r_aw_valid;
logic r_aw_ready;
logic [63:0] r_aw_addr;
logic [7:0] r_aw_len;
logic [2:0] r_aw_size;
logic [1:0] r_aw_burst;
logic [3:0] r_aw_id;
logic r_aw_lock;
logic r_ar_valid;
logic r_ar_ready;
logic [63:0] r_ar_addr;
logic [7:0] r_ar_len;
logic [2:0] r_ar_size;
logic [1:0] r_ar_burst;
logic [3:0] r_ar_id;
logic r_ar_lock;
logic r_w_valid;
logic r_w_ready;
logic [127:0] r_w_data;
logic [15:0] r_w_strb;
logic r_w_last;
logic r_b_valid;
logic r_b_ready;
logic [3:0] r_b_id;
logic [1:0] r_b_resp;
logic r_r_valid;
logic r_r_ready;
logic [127:0] r_r_data;
logic r_r_last;
logic [3:0] r_r_id;
logic [1:0] r_r_resp;
logic m_aw_valid;
logic m_aw_ready;
logic [63:0] m_aw_addr;
logic [7:0] m_aw_len;
logic [2:0] m_aw_size;
logic [1:0] m_aw_burst;
logic [3:0] m_aw_id;
logic m_aw_lock;
logic m_ar_valid;
logic m_ar_ready;
logic [63:0] m_ar_addr;
logic [7:0] m_ar_len;
logic [2:0] m_ar_size;
logic [1:0] m_ar_burst;
logic [3:0] m_ar_id;
logic m_ar_lock;
logic m_w_valid;
logic m_w_ready;
logic [127:0] m_w_data;
logic [15:0] m_w_strb;
logic m_w_last;
logic m_b_valid;
logic m_b_ready;
logic [3:0] m_b_id;
logic [1:0] m_b_resp;
logic m_r_valid;
logic m_r_ready;
logic [127:0] m_r_data;
logic m_r_last;
logic [3:0] m_r_id;
logic [1:0] m_r_resp;
logic n_aw_valid;
logic n_aw_ready;
logic [63:0] n_aw_addr;
logic [7:0] n_aw_len;
logic [2:0] n_aw_size;
logic [1:0] n_aw_burst;
logic [3:0] n_aw_id;
logic n_aw_lock;
logic n_ar_valid;
logic n_ar_ready;
logic [63:0] n_ar_addr;
logic [7:0] n_ar_len;
logic [2:0] n_ar_size;
logic [1:0] n_ar_burst;
logic [3:0] n_ar_id;
logic n_ar_lock;
logic n_w_valid;
logic n_w_ready;
logic [127:0] n_w_data;
logic [15:0] n_w_strb;
logic n_w_last;
logic n_b_valid;
logic n_b_ready;
logic [3:0] n_b_id;
logic [1:0] n_b_resp;
logic n_r_valid;
logic n_r_ready;
logic [127:0] n_r_data;
logic n_r_last;
logic [3:0] n_r_id;
logic [1:0] n_r_resp;
logic active_q,retired_q;
logic r_cmd_ready,r_protocol_fault,r_isolation_req;
logic r_cfg_ready,r_cfg_error;
logic [31:0] accepted_epoch;
logic select_sram,route_sram_q;
logic command_admit,host_offers;
logic sram_stop_q,master_quiet_q;
typedef enum logic[1:0] {IDLE,WRITE,READ} route_t;route_t route_q;
assign host_offers=h_aw_valid||h_ar_valid||h_w_valid;
assign command_admit=!active_q && !sram_stop_q && fabric_quiet_o && !host_offers && mem_ready_i && !fabric_fault_o;
assign cmd_ready_o=r_cmd_ready&&command_admit;
assign cfg_ready_o=r_cfg_ready;assign cfg_error_o=r_cfg_error;
assign protocol_fault_o=r_protocol_fault||fabric_fault_o;
assign isolation_req_o=r_isolation_req||fabric_fault_o;
assign dma_owned_o=active_q;
assign select_sram=(m_aw_valid ? m_aw_addr[63:32] : m_ar_addr[63:32])==32'd4;
assign fabric_quiet_o=route_q==IDLE && !(m_aw_valid||m_ar_valid||m_w_valid) && !fabric_fault_o;
r0_transfer_axi_top dma(
.clk_i(clk_i),
.rst_ni(rst_ni),
.cmd_valid_i(cmd_valid_i&&command_admit),
.cmd_ready_o(r_cmd_ready),
.cmd_data_i(cmd_data_i),
.cpl_valid_o(cpl_valid_o),
.cpl_ready_i(cpl_ready_i),
.cpl_data_o(cpl_data_o),
.cfg_valid_i(cfg_valid_i),
.cfg_ready_o(r_cfg_ready),
.cfg_error_o(r_cfg_error),
.cfg_slot_i(cfg_slot_i),
.cfg_base_i(cfg_base_i),
.cfg_size_i(cfg_size_i),
.cfg_read_i(cfg_read_i),
.cfg_write_i(cfg_write_i),
.soft_reset_i(soft_reset_i),
.reset_ready_o(reset_ready_o),
.quiesce_o(quiesce_o),
.epoch_o(epoch_o),
.faulted_o(faulted_o),
.epoch_exhausted_o(epoch_exhausted_o),
.quiesce_ack_o(quiesce_ack_o),
.quiescent_o(quiescent_o),
.protocol_fault_o(r_protocol_fault),
.isolation_req_o(r_isolation_req),
.bus_isolated_i(bus_isolated_i),
.m_awvalid_o(r_aw_valid),
.m_awready_i(r_aw_ready),
.m_awaddr_o(r_aw_addr),
.m_awlen_o(r_aw_len),
.m_awsize_o(r_aw_size),
.m_awburst_o(r_aw_burst),
.m_awid_o(r_aw_id),
.m_awlock_o(r_aw_lock),
.m_arvalid_o(r_ar_valid),
.m_arready_i(r_ar_ready),
.m_araddr_o(r_ar_addr),
.m_arlen_o(r_ar_len),
.m_arsize_o(r_ar_size),
.m_arburst_o(r_ar_burst),
.m_arid_o(r_ar_id),
.m_arlock_o(r_ar_lock),
.m_wvalid_o(r_w_valid),
.m_wready_i(r_w_ready),
.m_wdata_o(r_w_data),
.m_wstrb_o(r_w_strb),
.m_wlast_o(r_w_last),
.m_bvalid_i(r_b_valid),
.m_bready_o(r_b_ready),
.m_bid_i(r_b_id),
.m_bresp_i(r_b_resp),
.m_rvalid_i(r_r_valid),
.m_rready_o(r_r_ready),
.m_rdata_i(r_r_data),
.m_rlast_i(r_r_last),
.m_rid_i(r_r_id),
.m_rresp_i(r_r_resp),
.m_arcache_o(),
.m_awcache_o(),
.m_arprot_o(),
.m_awprot_o()
);
always_comb begin
 m_aw_valid=active_q ? r_aw_valid : h_aw_valid;
 r_aw_ready=active_q ? m_aw_ready : '0; h_aw_ready=active_q ? '0 : m_aw_ready;
 m_aw_addr=active_q ? r_aw_addr : h_aw_addr;
 m_aw_len=active_q ? r_aw_len : h_aw_len;
 m_aw_size=active_q ? r_aw_size : h_aw_size;
 m_aw_burst=active_q ? r_aw_burst : h_aw_burst;
 m_aw_id=active_q ? r_aw_id : h_aw_id;
 m_aw_lock=active_q ? r_aw_lock : h_aw_lock;
 m_ar_valid=active_q ? r_ar_valid : h_ar_valid;
 r_ar_ready=active_q ? m_ar_ready : '0; h_ar_ready=active_q ? '0 : m_ar_ready;
 m_ar_addr=active_q ? r_ar_addr : h_ar_addr;
 m_ar_len=active_q ? r_ar_len : h_ar_len;
 m_ar_size=active_q ? r_ar_size : h_ar_size;
 m_ar_burst=active_q ? r_ar_burst : h_ar_burst;
 m_ar_id=active_q ? r_ar_id : h_ar_id;
 m_ar_lock=active_q ? r_ar_lock : h_ar_lock;
 m_w_valid=active_q ? r_w_valid : h_w_valid;
 r_w_ready=active_q ? m_w_ready : '0; h_w_ready=active_q ? '0 : m_w_ready;
 m_w_data=active_q ? r_w_data : h_w_data;
 m_w_strb=active_q ? r_w_strb : h_w_strb;
 m_w_last=active_q ? r_w_last : h_w_last;
 r_b_valid=active_q ? m_b_valid : '0; h_b_valid=active_q ? '0 : m_b_valid;
 m_b_ready=active_q ? r_b_ready : h_b_ready;
 r_b_id=active_q ? m_b_id : '0; h_b_id=active_q ? '0 : m_b_id;
 r_b_resp=active_q ? m_b_resp : '0; h_b_resp=active_q ? '0 : m_b_resp;
 r_r_valid=active_q ? m_r_valid : '0; h_r_valid=active_q ? '0 : m_r_valid;
 m_r_ready=active_q ? r_r_ready : h_r_ready;
 r_r_data=active_q ? m_r_data : '0; h_r_data=active_q ? '0 : m_r_data;
 r_r_last=active_q ? m_r_last : '0; h_r_last=active_q ? '0 : m_r_last;
 r_r_id=active_q ? m_r_id : '0; h_r_id=active_q ? '0 : m_r_id;
 r_r_resp=active_q ? m_r_resp : '0; h_r_resp=active_q ? '0 : m_r_resp;

end
always_comb begin
 d_aw_valid=m_aw_valid; n_aw_valid=m_aw_valid;
 m_aw_ready='0;
 d_aw_addr=m_aw_addr; n_aw_addr=m_aw_addr;
 d_aw_len=m_aw_len; n_aw_len=m_aw_len;
 d_aw_size=m_aw_size; n_aw_size=m_aw_size;
 d_aw_burst=m_aw_burst; n_aw_burst=m_aw_burst;
 d_aw_id=m_aw_id; n_aw_id=m_aw_id;
 d_aw_lock=m_aw_lock; n_aw_lock=m_aw_lock;
 d_ar_valid=m_ar_valid; n_ar_valid=m_ar_valid;
 m_ar_ready='0;
 d_ar_addr=m_ar_addr; n_ar_addr=m_ar_addr;
 d_ar_len=m_ar_len; n_ar_len=m_ar_len;
 d_ar_size=m_ar_size; n_ar_size=m_ar_size;
 d_ar_burst=m_ar_burst; n_ar_burst=m_ar_burst;
 d_ar_id=m_ar_id; n_ar_id=m_ar_id;
 d_ar_lock=m_ar_lock; n_ar_lock=m_ar_lock;
 d_w_valid=m_w_valid; n_w_valid=m_w_valid;
 m_w_ready='0;
 d_w_data=m_w_data; n_w_data=m_w_data;
 d_w_strb=m_w_strb; n_w_strb=m_w_strb;
 d_w_last=m_w_last; n_w_last=m_w_last;
 m_b_valid='0;
 d_b_ready=m_b_ready; n_b_ready=m_b_ready;
 m_b_id='0;
 m_b_resp='0;
 m_r_valid='0;
 d_r_ready=m_r_ready; n_r_ready=m_r_ready;
 m_r_data='0;
 m_r_last='0;
 m_r_id='0;
 m_r_resp='0;
 d_aw_valid=0;n_aw_valid=0;
 d_ar_valid=0;n_ar_valid=0;
 d_w_valid=0;n_w_valid=0;
 d_b_ready=0;n_b_ready=0;d_r_ready=0;n_r_ready=0;
 if(route_q==IDLE && mem_ready_i && !fabric_fault_o && (active_q || !sram_stop_q)) begin
  if(m_aw_valid) begin
   if(select_sram) begin n_aw_valid=m_aw_valid;m_aw_ready=n_aw_ready;end
   else begin d_aw_valid=m_aw_valid;m_aw_ready=d_aw_ready;end
  end else if(m_ar_valid) begin
   if(select_sram) begin n_ar_valid=m_ar_valid;m_ar_ready=n_ar_ready;end
   else begin d_ar_valid=m_ar_valid;m_ar_ready=d_ar_ready;end
  end
 end
 if(route_q==WRITE) begin
  if(route_sram_q) begin n_w_valid=m_w_valid;m_w_ready=n_w_ready;n_b_ready=m_b_ready;
   m_b_valid=n_b_valid;m_b_id=n_b_id;m_b_resp=n_b_resp;end
  else begin d_w_valid=m_w_valid;m_w_ready=d_w_ready;d_b_ready=m_b_ready;
   m_b_valid=d_b_valid;m_b_id=d_b_id;m_b_resp=d_b_resp;end
 end
 if(route_q==READ) begin
  if(route_sram_q) begin n_r_ready=m_r_ready;m_r_valid=n_r_valid;m_r_data=n_r_data;
   m_r_last=n_r_last;m_r_id=n_r_id;m_r_resp=n_r_resp;end
  else begin d_r_ready=m_r_ready;m_r_valid=d_r_valid;m_r_data=d_r_data;
   m_r_last=d_r_last;m_r_id=d_r_id;m_r_resp=d_r_resp;end
 end
end
always_ff @(posedge clk_i or negedge rst_ni) begin
 if(!rst_ni) begin route_q<=IDLE;route_sram_q<=0;fabric_fault_o<=0;
  sram_stop_q<=0;master_quiet_q<=0;
  active_q<=0;retired_q<=0;accepted_epoch<=0;
  dma_ddr_reads_o<=0;dma_ddr_writes_o<=0;dma_sram_reads_o<=0;dma_sram_writes_o<=0;
 end else begin
  // Registered control boundary: no response->drain->stop combinational loop.
  // New host requests wait for stop release; already offered DMA bursts drain.
  sram_stop_q<=quiesce_o;master_quiet_q<=quiescent_o&&fabric_quiet_o;
  if(cmd_valid_i&&cmd_ready_o) begin active_q<=1;retired_q<=0;accepted_epoch<=epoch_o;end
  if(active_q && ((cpl_valid_o&&cpl_ready_i)||epoch_o!=accepted_epoch)) retired_q<=1;
  if(active_q && retired_q && quiescent_o && fabric_quiet_o) begin active_q<=0;retired_q<=0;end
  if((d_b_valid && !(route_q==WRITE&&!route_sram_q)) ||
     (n_b_valid && !(route_q==WRITE&&route_sram_q)) ||
     (d_r_valid && !(route_q==READ&&!route_sram_q)) ||
     (n_r_valid && !(route_q==READ&&route_sram_q))) fabric_fault_o<=1;
  case(route_q)
   IDLE: if(m_aw_valid&&m_aw_ready) begin route_q<=WRITE;route_sram_q<=select_sram;
    if(active_q)begin if(select_sram)dma_sram_writes_o<=dma_sram_writes_o+1;else dma_ddr_writes_o<=dma_ddr_writes_o+1;end
   end else if(m_ar_valid&&m_ar_ready) begin route_q<=READ;route_sram_q<=select_sram;
    if(active_q)begin if(select_sram)dma_sram_reads_o<=dma_sram_reads_o+1;else dma_ddr_reads_o<=dma_ddr_reads_o+1;end
   end
   WRITE:if(m_b_valid&&m_b_ready)route_q<=IDLE;
   READ:if(m_r_valid&&m_r_ready&&m_r_last)route_q<=IDLE;
   default:route_q<=IDLE;
  endcase
 end
end
// ---- E91: real FP4 decoder on the shared SRAM store ----
logic x_req_valid,x_req_ready,x_write,x_rsp_valid,x_rsp_ready,x_error;
logic [31:0] x_generation,x_wdata,x_rdata;
logic [2:0] x_bank;
logic [10:0] x_word;
logic [3:0] x_be;
`ifdef MUT_E91_GEN
wire [31:0] x_generation_to_store=x_generation^32'd1;
`else
wire [31:0] x_generation_to_store=x_generation;
`endif
`ifdef MUT_E91_ALLOW
wire decoder_allow_to_store=1'b1;
`else
wire decoder_allow_to_store=decoder_allow_i;
`endif
wire decoder_halted_to_store=dec_halted_o;
`ifdef MUT_E91_BANK
wire [2:0] x_bank_to_store=x_write ? (x_bank^3'd1) : x_bank; // writes land in the wrong bank (a symmetric swap would be an equivalent mutant)
`else
wire [2:0] x_bank_to_store=x_bank;
`endif
`ifdef MUT_E91_WRITE
wire x_write_to_store=1'b0;
`else
wire x_write_to_store=x_write;
`endif
always_ff @(posedge clk_i or negedge rst_ni) begin
 if(!rst_ni) begin dec_native_reads_o<=0;dec_native_writes_o<=0;end
 else if(x_req_valid&&x_req_ready) begin
  if(x_write) dec_native_writes_o<=dec_native_writes_o+1; else dec_native_reads_o<=dec_native_reads_o+1;
 end
end
r0_fp4_decoder decoder(
 .clk_i,.rst_ni,.stop_i(sram_stop_q),.start_valid_i(dec_start_valid_i),.start_ready_o(dec_start_ready_o),
 .valid_k_i(dec_k_i),.generation_i(dec_generation_i),
 .req_valid_o(x_req_valid),.req_ready_i(x_req_ready),.req_generation_o(x_generation),
 .req_bank_o(x_bank),.req_word_o(x_word),.req_write_o(x_write),.req_wdata_o(x_wdata),.req_be_o(x_be),
 .rsp_valid_i(x_rsp_valid),.rsp_ready_o(x_rsp_ready),.rsp_rdata_i(x_rdata),.rsp_error_i(x_error),
 .done_valid_o(dec_done_valid_o),.done_ready_i(dec_done_ready_i),.done_error_o(dec_done_error_o),
 .done_generation_o(dec_done_generation_o),.halted_o(dec_halted_o));
native_weight_store_shared #(.READ_LATENCY(3)) local_store(
 .clk_i,.rst_ni,.dma_permit_i,.stop_i(sram_stop_q),
 .decoder_allow_i(decoder_allow_to_store),.consumer_allow_i(1'b0),.generation_i(arb_generation_i),
 .master_quiet_i(master_quiet_q),.decoder_halted_i(decoder_halted_to_store),.consumer_halted_i(1'b1),
 .quiet_o(sram_quiet_o),.stop_ack_o(sram_stop_ack_o),.protocol_fault_o(sram_fault_o),.arb_quiet_o(arb_quiet_o),
 // E91: decoder is the second client; the consumer client is still not connected (idle).
 .x_req_valid_i(x_req_valid),.x_req_ready_o(x_req_ready),.x_generation_i(x_generation_to_store),.x_bank_i(x_bank_to_store),.x_word_i(x_word),
 .x_write_i(x_write_to_store),.x_wdata_i(x_wdata),.x_be_i(x_be),.x_rsp_valid_o(x_rsp_valid),.x_rsp_ready_i(x_rsp_ready),.x_rdata_o(x_rdata),.x_error_o(x_error),
 .c_req_valid_i(1'b0),.c_req_ready_o(),.c_generation_i(32'd0),.c_bank_i(3'd0),.c_word_i(11'd0),
 .c_write_i(1'b0),.c_wdata_i(32'd0),.c_be_i(4'd0),.c_rsp_valid_o(),.c_rsp_ready_i(1'b1),.c_rdata_o(),.c_error_o(),
.s_awvalid_i(n_aw_valid),
.s_awready_o(n_aw_ready),
.s_awaddr_i(n_aw_addr),
.s_awlen_i(n_aw_len),
.s_awsize_i(n_aw_size),
.s_awburst_i(n_aw_burst),
.s_awid_i(n_aw_id),
.s_arvalid_i(n_ar_valid),
.s_arready_o(n_ar_ready),
.s_araddr_i(n_ar_addr),
.s_arlen_i(n_ar_len),
.s_arsize_i(n_ar_size),
.s_arburst_i(n_ar_burst),
.s_arid_i(n_ar_id),
.s_wvalid_i(n_w_valid),
.s_wready_o(n_w_ready),
.s_wdata_i(n_w_data),
.s_wstrb_i(n_w_strb),
.s_wlast_i(n_w_last),
.s_bvalid_o(n_b_valid),
.s_bready_i(n_b_ready),
.s_bid_o(n_b_id),
.s_bresp_o(n_b_resp),
.s_rvalid_o(n_r_valid),
.s_rready_i(n_r_ready),
.s_rdata_o(n_r_data),
.s_rlast_o(n_r_last),
.s_rid_o(n_r_id),
.s_rresp_o(n_r_resp)
);
endmodule
