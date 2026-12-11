// E69 test-only R0 transport loopback into native windows; no external DDR fabric.
module r0_native_bank_joint (
  input logic  clk_i,
  input logic  rst_ni,
  input logic  req_valid_i,
  output logic  req_ready_o,
  input logic [1:0] req_kind_i,
  input logic [31:0] req_epoch_i,
  input logic [31:0] req_tag_i,
  input logic [63:0] req_src_i,
  input logic [63:0] req_dst_i,
  input logic [8:0] req_length_i,
  output logic  rsp_valid_o,
  input logic  rsp_ready_i,
  output logic [31:0] rsp_epoch_o,
  output logic [31:0] rsp_tag_o,
  output logic  rsp_error_o,
  output logic [8:0] rsp_bytes_o,
  output logic [511:0] rsp_indices_o,
  input logic  quiesce_i,
  output logic  quiesce_ack_o,
  output logic  quiescent_o,
  output logic  protocol_fault_o,
  output logic  isolation_req_o,
  input logic  bus_isolated_i,
  input logic dma_permit_i,
  output logic native_stop_ack_o,native_fault_o,
  output logic [4:0] n_req_valid_o,n_rsp_ready_o,
  input logic [4:0] n_req_ready_i,n_rsp_valid_i,n_error_i,
  output logic [10:0] n_word_o,
  output logic n_write_o,
  output logic [31:0] n_wdata_o,
  output logic [3:0] n_be_o,
  input logic [4:0][31:0] n_rdata_i
);
  logic [63:0] m_araddr_o;
  logic [7:0] m_arlen_o;
  logic [2:0] m_arsize_o;
  logic [1:0] m_arburst_o;
  logic [3:0] m_arid_o;
  logic  m_arlock_o;
  logic [3:0] m_arcache_o;
  logic [2:0] m_arprot_o;
  logic  m_arvalid_o;
  logic  m_arready_i;
  logic [63:0] m_awaddr_o;
  logic [7:0] m_awlen_o;
  logic [2:0] m_awsize_o;
  logic [1:0] m_awburst_o;
  logic [3:0] m_awid_o;
  logic  m_awlock_o;
  logic [3:0] m_awcache_o;
  logic [2:0] m_awprot_o;
  logic  m_awvalid_o;
  logic  m_awready_i;
  logic [127:0] m_wdata_o;
  logic [15:0] m_wstrb_o;
  logic  m_wlast_o;
  logic  m_wvalid_o;
  logic  m_wready_i;
  logic [127:0] m_rdata_i;
  logic [1:0] m_rresp_i;
  logic [1:0] m_bresp_i;
  logic [3:0] m_rid_i;
  logic [3:0] m_bid_i;
  logic  m_rlast_i;
  logic  m_rvalid_i;
  logic  m_bvalid_i;
  logic  m_rready_o;
  logic  m_bready_o;
  logic native_quiet;
  r0_axi_backend transport(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .req_valid_i(req_valid_i),
    .req_ready_o(req_ready_o),
    .req_kind_i(req_kind_i),
    .req_epoch_i(req_epoch_i),
    .req_tag_i(req_tag_i),
    .req_src_i(req_src_i),
    .req_dst_i(req_dst_i),
    .req_length_i(req_length_i),
    .rsp_valid_o(rsp_valid_o),
    .rsp_ready_i(rsp_ready_i),
    .rsp_epoch_o(rsp_epoch_o),
    .rsp_tag_o(rsp_tag_o),
    .rsp_error_o(rsp_error_o),
    .rsp_bytes_o(rsp_bytes_o),
    .rsp_indices_o(rsp_indices_o),
    .quiesce_i(quiesce_i),
    .quiesce_ack_o(quiesce_ack_o),
    .quiescent_o(quiescent_o),
    .protocol_fault_o(protocol_fault_o),
    .isolation_req_o(isolation_req_o),
    .bus_isolated_i(bus_isolated_i),
    .m_araddr_o(m_araddr_o),
    .m_arlen_o(m_arlen_o),
    .m_arsize_o(m_arsize_o),
    .m_arburst_o(m_arburst_o),
    .m_arid_o(m_arid_o),
    .m_arlock_o(m_arlock_o),
    .m_arcache_o(m_arcache_o),
    .m_arprot_o(m_arprot_o),
    .m_arvalid_o(m_arvalid_o),
    .m_arready_i(m_arready_i),
    .m_awaddr_o(m_awaddr_o),
    .m_awlen_o(m_awlen_o),
    .m_awsize_o(m_awsize_o),
    .m_awburst_o(m_awburst_o),
    .m_awid_o(m_awid_o),
    .m_awlock_o(m_awlock_o),
    .m_awcache_o(m_awcache_o),
    .m_awprot_o(m_awprot_o),
    .m_awvalid_o(m_awvalid_o),
    .m_awready_i(m_awready_i),
    .m_wdata_o(m_wdata_o),
    .m_wstrb_o(m_wstrb_o),
    .m_wlast_o(m_wlast_o),
    .m_wvalid_o(m_wvalid_o),
    .m_wready_i(m_wready_i),
    .m_rdata_i(m_rdata_i),
    .m_rresp_i(m_rresp_i),
    .m_bresp_i(m_bresp_i),
    .m_rid_i(m_rid_i),
    .m_bid_i(m_bid_i),
    .m_rlast_i(m_rlast_i),
    .m_rvalid_i(m_rvalid_i),
    .m_bvalid_i(m_bvalid_i),
    .m_rready_o(m_rready_o),
    .m_bready_o(m_bready_o)
  );
  r0_native_bank_bridge bridge(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .dma_permit_i(dma_permit_i),
    .stop_i(quiesce_i),
    .master_quiet_i(quiescent_o),
    .decoder_quiet_i(1'b1),
    .consumer_quiet_i(1'b1),
    .quiet_o(native_quiet),
    .stop_ack_o(native_stop_ack_o),
    .protocol_fault_o(native_fault_o),
    .s_awaddr_i(m_awaddr_o),
    .s_araddr_i(m_araddr_o),
    .s_awlen_i(m_awlen_o),
    .s_arlen_i(m_arlen_o),
    .s_awsize_i(m_awsize_o),
    .s_arsize_i(m_arsize_o),
    .s_awburst_i(m_awburst_o),
    .s_arburst_i(m_arburst_o),
    .s_awid_i(m_awid_o),
    .s_arid_i(m_arid_o),
    .s_awvalid_i(m_awvalid_o),
    .s_arvalid_i(m_arvalid_o),
    .s_awready_o(m_awready_i),
    .s_arready_o(m_arready_i),
    .s_wdata_i(m_wdata_o),
    .s_wstrb_i(m_wstrb_o),
    .s_wlast_i(m_wlast_o),
    .s_wvalid_i(m_wvalid_o),
    .s_wready_o(m_wready_i),
    .s_bresp_o(m_bresp_i),
    .s_rresp_o(m_rresp_i),
    .s_bid_o(m_bid_i),
    .s_rid_o(m_rid_i),
    .s_bvalid_o(m_bvalid_i),
    .s_rvalid_o(m_rvalid_i),
    .s_rlast_o(m_rlast_i),
    .s_bready_i(m_bready_o),
    .s_rready_i(m_rready_o),
    .s_rdata_o(m_rdata_i),
    .n_req_valid_o(n_req_valid_o),
    .n_req_ready_i(n_req_ready_i),
    .n_word_o(n_word_o),
    .n_write_o(n_write_o),
    .n_wdata_o(n_wdata_o),
    .n_be_o(n_be_o),
    .n_rsp_valid_i(n_rsp_valid_i),
    .n_rsp_ready_o(n_rsp_ready_o),
    .n_rdata_i(n_rdata_i),
    .n_error_i(n_error_i)
  );
endmodule
