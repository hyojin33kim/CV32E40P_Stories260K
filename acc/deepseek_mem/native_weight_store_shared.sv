// E89: AXI bridge + exclusive native port arbiter + generic SRAM, shared by DMA, decoder and consumer.
// Same E69 bridge / E70 arbiter / E68 SRAM as before; native_weight_store stays unchanged for E86-E88.
// Caller supplies the lease permissions (dma/decoder/consumer allow, generation). Same clock only.
// decoder/consumer quiet is now the real client halted flag AND the arbiter being idle.
module native_weight_store_shared #(parameter int READ_LATENCY=1)(
 input logic clk_i,rst_ni,
 input logic dma_permit_i,decoder_allow_i,consumer_allow_i,
 input logic [31:0] generation_i,
 input logic stop_i,master_quiet_i,decoder_halted_i,consumer_halted_i,
 output logic quiet_o,stop_ack_o,protocol_fault_o,arb_quiet_o,
 // AXI side (DMA / host), same subset as native_weight_store.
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
 // Decoder client (word access).
 input logic x_req_valid_i,
 output logic x_req_ready_o,
 input logic [31:0] x_generation_i,
 input logic [2:0] x_bank_i,
 input logic [10:0] x_word_i,
 input logic x_write_i,
 input logic [31:0] x_wdata_i,
 input logic [3:0] x_be_i,
 output logic x_rsp_valid_o,
 input logic x_rsp_ready_i,
 output logic [31:0] x_rdata_o,
 output logic x_error_o,
 // Consumer client (read only).
 input logic c_req_valid_i,
 output logic c_req_ready_o,
 input logic [31:0] c_generation_i,
 input logic [2:0] c_bank_i,
 input logic [10:0] c_word_i,
 input logic c_write_i,
 input logic [31:0] c_wdata_i,
 input logic [3:0] c_be_i,
 output logic c_rsp_valid_o,
 input logic c_rsp_ready_i,
 output logic [31:0] c_rdata_o,
 output logic c_error_o
);
 logic bridge_quiet,bridge_ack,bridge_fault,mem_quiet,mem_fault,arb_fault,arb_busy,arb_native_error;
 logic decoder_quiet,consumer_quiet;
 logic [4:0] d_req_valid,d_req_ready,d_rsp_valid,d_rsp_ready,d_error;
 logic [10:0] d_word;
 logic d_write;
 logic [31:0] d_wdata;
 logic [3:0] d_be;
 logic [4:0][31:0] d_rdata;
 logic [4:0] n_req_valid,n_req_ready,n_rsp_valid,n_rsp_ready,n_error;
 logic [10:0] n_word;
 logic n_write;
 logic [31:0] n_wdata;
 logic [3:0] n_be;
 logic [4:0][31:0] n_rdata;
 assign protocol_fault_o=bridge_fault||mem_fault||arb_fault;
`ifdef MUT_SHARED_QUIET
 assign decoder_quiet=1'b1;
 assign consumer_quiet=1'b1;
`else
 assign decoder_quiet=decoder_halted_i&&arb_quiet_o;
 assign consumer_quiet=consumer_halted_i&&arb_quiet_o;
`endif
`ifdef MUT_SHARED_ARBQ
 assign quiet_o=bridge_quiet&&mem_quiet&&!protocol_fault_o;
`else
 assign quiet_o=bridge_quiet&&mem_quiet&&arb_quiet_o&&!protocol_fault_o;
`endif
 assign stop_ack_o=bridge_ack&&mem_quiet&&!protocol_fault_o;
 r0_native_bank_bridge bridge(
  .clk_i,.rst_ni,.dma_permit_i,.stop_i,.master_quiet_i,
  .decoder_quiet_i(decoder_quiet),.consumer_quiet_i(consumer_quiet),
  .quiet_o(bridge_quiet),.stop_ack_o(bridge_ack),.protocol_fault_o(bridge_fault),
  .s_awaddr_i,.s_araddr_i,.s_awlen_i,.s_arlen_i,.s_awsize_i,.s_arsize_i,
  .s_awburst_i,.s_arburst_i,.s_awid_i,.s_arid_i,.s_awvalid_i,.s_arvalid_i,.s_awready_o,.s_arready_o,
  .s_wdata_i,.s_wstrb_i,.s_wlast_i,.s_wvalid_i,.s_wready_o,
  .s_bresp_o,.s_rresp_o,.s_bid_o,.s_rid_o,.s_bvalid_o,.s_rvalid_o,.s_rlast_o,
  .s_bready_i,.s_rready_i,.s_rdata_o,
  .n_req_valid_o(d_req_valid),.n_req_ready_i(d_req_ready),.n_word_o(d_word),
  .n_write_o(d_write),.n_wdata_o(d_wdata),.n_be_o(d_be),
  .n_rsp_valid_i(d_rsp_valid),.n_rsp_ready_o(d_rsp_ready),.n_rdata_i(d_rdata),.n_error_i(d_error));
 r0_native_port_arb arb(
  .clk_i,.rst_ni,
  // A burst admitted by the bridge (it checked dma_permit_i at AW/AR) runs to completion; the bridge is
  // not quiet while it is in flight. A denied burst issues no native request, so this cannot open the port.
  // Tile hand-over is separately gated by bridge/arbiter quiet in the lease/controller (E70).
  .dma_allow_i(dma_permit_i||!bridge_quiet),
`ifdef MUT_SHARED_ALLOW
  .decoder_allow_i(1'b1),
`else
  .decoder_allow_i,
`endif
  .consumer_allow_i,.generation_i,
  .d_req_valid_i(d_req_valid),.d_req_ready_o(d_req_ready),.d_word_i(d_word),
  .d_write_i(d_write),.d_wdata_i(d_wdata),.d_be_i(d_be),
  .d_rsp_valid_o(d_rsp_valid),.d_rsp_ready_i(d_rsp_ready),.d_rdata_o(d_rdata),.d_error_o(d_error),
  .x_req_valid_i,.c_req_valid_i,.x_req_ready_o,.c_req_ready_o,
  .x_generation_i,.c_generation_i,.x_bank_i,.c_bank_i,.x_word_i,.c_word_i,
  .x_write_i,.c_write_i,.x_wdata_i,.c_wdata_i,.x_be_i,.c_be_i,
  .x_rsp_valid_o,.c_rsp_valid_o,.x_rsp_ready_i,.c_rsp_ready_i,.x_rdata_o,.c_rdata_o,.x_error_o,.c_error_o,
  .quiet_o(arb_quiet_o),.busy_o(arb_busy),.native_error_o(arb_native_error),.protocol_fault_o(arb_fault),
  .n_req_valid_o(n_req_valid),.n_req_ready_i(n_req_ready),.n_word_o(n_word),
  .n_write_o(n_write),.n_wdata_o(n_wdata),.n_be_o(n_be),
  .n_rsp_valid_i(n_rsp_valid),.n_rsp_ready_o(n_rsp_ready),.n_rdata_i(n_rdata),.n_error_i(n_error));
 native_weight_sram #(.READ_LATENCY(READ_LATENCY)) memory_backend(
  .clk_i,.rst_ni,.req_valid_i(n_req_valid),.req_ready_o(n_req_ready),.req_word_i(n_word),
  .req_write_i(n_write),.req_wdata_i(n_wdata),.req_be_i(n_be),
  .rsp_valid_o(n_rsp_valid),.rsp_ready_i(n_rsp_ready),.rsp_rdata_o(n_rdata),.rsp_error_o(n_error),
  .quiet_o(mem_quiet),.protocol_fault_o(mem_fault));
 logic unused;
 assign unused=arb_busy^arb_native_error;
endmodule
