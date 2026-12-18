// Functional AXI-to-native storage subsystem; caller supplies lease permission.
// Existing E69 bridge + generic SRAM, same clock. Not a whole-chip top.
module native_weight_store #(parameter int READ_LATENCY=1)(
 input logic clk_i,rst_ni,
 input logic dma_permit_i,stop_i,master_quiet_i,decoder_quiet_i,consumer_quiet_i,
 output logic quiet_o,stop_ack_o,protocol_fault_o,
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
 output logic [127:0] s_rdata_o
);
 logic bridge_quiet,bridge_ack,bridge_fault,mem_quiet,mem_fault;
 logic [4:0] req_valid,req_ready,rsp_valid,rsp_ready,error;
 logic [10:0] word_addr;
 logic write_enable;
 logic [31:0] wdata;
 logic [3:0] be;
 logic [4:0][31:0] rdata;
 assign protocol_fault_o=bridge_fault||mem_fault;
`ifdef MUT_SRAM_AXI_QUIET
 assign quiet_o=(bridge_quiet||mem_quiet)&&!protocol_fault_o;
`else
 assign quiet_o=bridge_quiet&&mem_quiet&&!protocol_fault_o;
`endif
 assign stop_ack_o=bridge_ack&&mem_quiet&&!protocol_fault_o;
 r0_native_bank_bridge bridge(
  .clk_i,.rst_ni,.dma_permit_i,.stop_i,.master_quiet_i,.decoder_quiet_i,.consumer_quiet_i,
  .quiet_o(bridge_quiet),.stop_ack_o(bridge_ack),.protocol_fault_o(bridge_fault),
  .s_awaddr_i,.s_araddr_i,.s_awlen_i,.s_arlen_i,.s_awsize_i,.s_arsize_i,
  .s_awburst_i,.s_arburst_i,.s_awid_i,.s_arid_i,.s_awvalid_i,.s_arvalid_i,.s_awready_o,.s_arready_o,
  .s_wdata_i,.s_wstrb_i,.s_wlast_i,.s_wvalid_i,.s_wready_o,
  .s_bresp_o,.s_rresp_o,.s_bid_o,.s_rid_o,.s_bvalid_o,.s_rvalid_o,.s_rlast_o,
  .s_bready_i,.s_rready_i,.s_rdata_o,
  .n_req_valid_o(req_valid),.n_req_ready_i(req_ready),.n_word_o(word_addr),
  .n_write_o(write_enable),.n_wdata_o(wdata),.n_be_o(be),
  .n_rsp_valid_i(rsp_valid),.n_rsp_ready_o(rsp_ready),.n_rdata_i(rdata),.n_error_i(error));
 native_weight_sram #(.READ_LATENCY(READ_LATENCY)) memory_backend(
  .clk_i,.rst_ni,.req_valid_i(req_valid),.req_ready_o(req_ready),.req_word_i(word_addr),
  .req_write_i(write_enable),.req_wdata_i(wdata),.req_be_i(be),
  .rsp_valid_o(rsp_valid),.rsp_ready_i(rsp_ready),.rsp_rdata_o(rdata),.rsp_error_o(error),
  .quiet_o(mem_quiet),.protocol_fault_o(mem_fault));
endmodule
