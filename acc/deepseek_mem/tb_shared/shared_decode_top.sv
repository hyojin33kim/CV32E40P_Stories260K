// E89 test top: real FP4 decoder + real bridge/arbiter/SRAM. Consumer port is driven by the testbench.
module shared_decode_top #(parameter int READ_LATENCY=3)(
 input logic clk_i,rst_ni,
 input logic dma_permit_i,decoder_allow_i,consumer_allow_i,
 input logic [31:0] arb_generation_i,
 input logic stop_i,master_quiet_i,
 output logic quiet_o,stop_ack_o,protocol_fault_o,arb_quiet_o,
 input logic [63:0] s_awaddr_i,s_araddr_i,
 input logic [7:0] s_awlen_i,s_arlen_i,
 input logic [2:0] s_awsize_i,s_arsize_i,
 input logic [1:0] s_awburst_i,s_arburst_i,
 input logic [3:0] s_awid_i,s_arid_i,
 input logic s_awvalid_i,s_arvalid_i,
 output logic s_awready_o,s_arready_o,
 input logic [127:0] s_wdata_i,
 input logic [15:0] s_wstrb_i,
 input logic s_wlast_i,s_wvalid_i,
 output logic s_wready_o,
 output logic [1:0] s_bresp_o,s_rresp_o,
 output logic [3:0] s_bid_o,s_rid_o,
 output logic s_bvalid_o,s_rvalid_o,s_rlast_o,
 input logic s_bready_i,s_rready_i,
 output logic [127:0] s_rdata_o,
 input logic dec_start_valid_i,
 output logic dec_start_ready_o,
 input logic [9:0] dec_k_i,
 input logic [31:0] dec_generation_i,
 output logic dec_done_valid_o,
 input logic dec_done_ready_i,
 output logic dec_done_error_o,
 output logic dec_halted_o,
 input logic consumer_halted_i,
 input logic c_req_valid_i,
 output logic c_req_ready_o,
 input logic [2:0] c_bank_i,
 input logic [10:0] c_word_i,
 input logic c_write_i,
 input logic c_rsp_ready_i,
 output logic c_rsp_valid_o,
 output logic [31:0] c_rdata_o,
 output logic c_error_o,
 output logic [31:0] dec_reads_o,dec_writes_o
);
 logic x_req_valid,x_req_ready,x_write,x_rsp_valid,x_rsp_ready,x_error;
 logic [31:0] x_generation,x_wdata,x_rdata;
 logic [2:0] x_bank;
 logic [10:0] x_word;
 logic [3:0] x_be;
 logic unused_start_ready;
 logic [31:0] done_generation;
 always_ff @(posedge clk_i or negedge rst_ni) begin
  if(!rst_ni) begin dec_reads_o<=0;dec_writes_o<=0;end
  else if(x_req_valid&&x_req_ready) begin
   if(x_write) dec_writes_o<=dec_writes_o+1; else dec_reads_o<=dec_reads_o+1;
  end
 end
 r0_fp4_decoder decoder(
  .clk_i,.rst_ni,.stop_i,.start_valid_i(dec_start_valid_i),.start_ready_o(dec_start_ready_o),
  .valid_k_i(dec_k_i),.generation_i(dec_generation_i),
  .req_valid_o(x_req_valid),.req_ready_i(x_req_ready),.req_generation_o(x_generation),
  .req_bank_o(x_bank),.req_word_o(x_word),.req_write_o(x_write),.req_wdata_o(x_wdata),.req_be_o(x_be),
  .rsp_valid_i(x_rsp_valid),.rsp_ready_o(x_rsp_ready),.rsp_rdata_i(x_rdata),.rsp_error_i(x_error),
  .done_valid_o(dec_done_valid_o),.done_ready_i(dec_done_ready_i),.done_error_o(dec_done_error_o),
  .done_generation_o(done_generation),.halted_o(dec_halted_o));
 assign unused_start_ready=^done_generation;
 native_weight_store_shared #(.READ_LATENCY(READ_LATENCY)) store(
  .clk_i,.rst_ni,.dma_permit_i,.decoder_allow_i,.consumer_allow_i,.generation_i(arb_generation_i),
  .stop_i,.master_quiet_i,.decoder_halted_i(dec_halted_o),.consumer_halted_i,
  .quiet_o,.stop_ack_o,.protocol_fault_o,.arb_quiet_o,
  .s_awaddr_i,.s_araddr_i,.s_awlen_i,.s_arlen_i,.s_awsize_i,.s_arsize_i,.s_awburst_i,.s_arburst_i,
  .s_awid_i,.s_arid_i,.s_awvalid_i,.s_arvalid_i,.s_awready_o,.s_arready_o,
  .s_wdata_i,.s_wstrb_i,.s_wlast_i,.s_wvalid_i,.s_wready_o,
  .s_bresp_o,.s_rresp_o,.s_bid_o,.s_rid_o,.s_bvalid_o,.s_rvalid_o,.s_rlast_o,.s_bready_i,.s_rready_i,.s_rdata_o,
  .x_req_valid_i(x_req_valid),.x_req_ready_o(x_req_ready),.x_generation_i(x_generation),
  .x_bank_i(x_bank),.x_word_i(x_word),.x_write_i(x_write),.x_wdata_i(x_wdata),.x_be_i(x_be),
  .x_rsp_valid_o(x_rsp_valid),.x_rsp_ready_i(x_rsp_ready),.x_rdata_o(x_rdata),.x_error_o(x_error),
  .c_req_valid_i,.c_req_ready_o,.c_generation_i(arb_generation_i),.c_bank_i,.c_word_i,.c_write_i,
  .c_wdata_i(32'h0),.c_be_i(4'h0),.c_rsp_valid_o,.c_rsp_ready_i,.c_rdata_o,.c_error_o);
endmodule
