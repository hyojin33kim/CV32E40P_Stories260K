// E70 standalone external-image COPY -> frontend/CQ -> bridge/lease/native ports.
// Same clock; hard reset requires external AXI/native isolation. No decoder math.
module r0_native_controller (
  input logic clk_i,rst_ni,
  input logic tile_start_valid_i,
  output logic tile_start_ready_o,
  input logic [31:0] tile_commands_i,
  input logic [127:0] tile_metadata_i,
  input logic tile_compact_i,
  input logic [31:0] cmd_generation_i,
  input logic cmd_valid_i,
  output logic cmd_ready_o,cmd_reject_o,
  input logic [1535:0] cmd_data_i,
  output logic cpl_valid_o,
  input logic cpl_ready_i,
  output logic [511:0] cpl_data_o,
  input logic cfg_valid_i,
  output logic cfg_ready_o,cfg_error_o,
  input logic [2:0] cfg_slot_i,
  input logic [63:0] cfg_base_i,cfg_size_i,
  input logic cfg_read_i,cfg_write_i,
  input logic stop_i,decoder_halted_i,consumer_halted_i,
  output logic stop_ack_o,
  input logic decoder_done_valid_i,decoder_done_error_i,consumer_done_valid_i,
  output logic decoder_done_ready_o,consumer_done_ready_o,
  input logic [31:0] decoder_done_generation_i,consumer_done_generation_i,
  input logic consumer_start_valid_i,
  output logic consumer_start_ready_o,
  input logic [31:0] consumer_start_generation_i,
  output logic matrix_ready_o,decoder_active_o,consumer_active_o,
  output logic failed_o,protocol_fault_o,control_error_o,
  output logic [31:0] generation_o,epoch_o,completed_o,accepted_o,
  output logic [127:0] metadata_o,
  output logic [3:0] lease_state_o,
  output logic [63:0] m_araddr_o,
  output logic [7:0] m_arlen_o,
  output logic [2:0] m_arsize_o,
  output logic [1:0] m_arburst_o,
  output logic [3:0] m_arid_o,
  output logic  m_arlock_o,
  output logic [3:0] m_arcache_o,
  output logic [2:0] m_arprot_o,
  output logic  m_arvalid_o,
  input logic  m_arready_i,
  input logic [127:0] m_rdata_i,
  input logic [1:0] m_rresp_i,
  input logic [3:0] m_rid_i,
  input logic  m_rlast_i,
  input logic  m_rvalid_i,
  output logic  m_rready_o,
  input logic  x_req_valid_i,
  input logic  c_req_valid_i,
  output logic  x_req_ready_o,
  output logic  c_req_ready_o,
  input logic [31:0] x_generation_i,
  input logic [31:0] c_generation_i,
  input logic [2:0] x_bank_i,
  input logic [2:0] c_bank_i,
  input logic [10:0] x_word_i,
  input logic [10:0] c_word_i,
  input logic  x_write_i,
  input logic  c_write_i,
  input logic [31:0] x_wdata_i,
  input logic [31:0] c_wdata_i,
  input logic [3:0] x_be_i,
  input logic [3:0] c_be_i,
  output logic  x_rsp_valid_o,
  output logic  c_rsp_valid_o,
  input logic  x_rsp_ready_i,
  input logic  c_rsp_ready_i,
  output logic [31:0] x_rdata_o,
  output logic [31:0] c_rdata_o,
  output logic  x_error_o,
  output logic  c_error_o,
  output logic [4:0] n_req_valid_o,
  input logic [4:0] n_req_ready_i,
  output logic [10:0] n_word_o,
  output logic  n_write_o,
  output logic [31:0] n_wdata_o,
  output logic [3:0] n_be_o,
  input logic [4:0] n_rsp_valid_i,
  output logic [4:0] n_rsp_ready_o,
  input logic [4:0][31:0] n_rdata_i,
  input logic [4:0] n_error_i
);
  logic  fe_cmd_ready;
  logic  fe_cfg_ready;
  logic  fe_reset_ready_o;
  logic  fe_quiesce_o;
  logic  drain_safe;
  logic  be_quiescent_o;
  logic  fe_faulted_o;
  logic  fe_epoch_exhausted_o;
  logic  svc_req_valid;
  logic  svc_req_ready;
  logic [1:0] svc_req_kind;
  logic [31:0] svc_req_epoch;
  logic [31:0] svc_req_tag;
  logic [63:0] svc_req_src;
  logic [63:0] svc_req_dst;
  logic [8:0] svc_req_length;
  logic  svc_rsp_valid;
  logic  svc_rsp_ready;
  logic [31:0] svc_rsp_epoch;
  logic [31:0] svc_rsp_tag;
  logic  svc_rsp_error;
  logic [8:0] svc_rsp_bytes;
  logic [511:0] svc_rsp_indices;
  logic  be_quiesce_ack_o;
  logic  be_protocol_fault_o;
  logic  be_isolation_req_o;
  logic [63:0] axi_m_awaddr_o;
  logic [7:0] axi_m_awlen_o;
  logic [2:0] axi_m_awsize_o;
  logic [1:0] axi_m_awburst_o;
  logic [3:0] axi_m_awid_o;
  logic  axi_m_awlock_o;
  logic [3:0] axi_m_awcache_o;
  logic [2:0] axi_m_awprot_o;
  logic  axi_m_awvalid_o;
  logic  axi_m_awready_i;
  logic [127:0] axi_m_wdata_o;
  logic [15:0] axi_m_wstrb_o;
  logic  axi_m_wlast_o;
  logic  axi_m_wvalid_o;
  logic  axi_m_wready_i;
  logic [1:0] axi_m_bresp_i;
  logic [3:0] axi_m_bid_i;
  logic  axi_m_bvalid_i;
  logic  axi_m_bready_o;
  logic  bridge_quiet_o;
  logic  bridge_stop_ack_o;
  logic  bridge_protocol_fault_o;
  logic [1:0] unused_s_rresp_o;
  logic [3:0] unused_s_rid_o;
  logic  unused_s_rvalid_o;
  logic  unused_s_rlast_o;
  logic [127:0] unused_s_rdata_o;
  logic [4:0] dma_req_valid;
  logic [4:0] dma_req_ready;
  logic [10:0] dma_word;
  logic  dma_write;
  logic [31:0] dma_wdata;
  logic [3:0] dma_be;
  logic [4:0] dma_rsp_valid;
  logic [4:0] dma_rsp_ready;
  logic [4:0][31:0] dma_rdata;
  logic [4:0] dma_error;
  logic  arb_quiet_o;
  logic  arb_busy_o;
  logic  arb_native_error_o;
  logic  arb_protocol_fault_o;
  logic  discard_fire;
  logic  all_quiet;
  logic  lease_start_ready_o;
  logic  cq_ok;
  logic  publish_fire;
  logic  lease_dma_permit_o;
  logic  lease_decoder_permit_o;
  logic  lease_consumer_permit_o;
  logic  lease_tile_ready_o;
  logic  lease_ctrl_error_o;
  logic  lease_failed_o;
  logic  lease_exhausted_o;
  logic [31:0] lease_epoch;

  logic unused_arready;
  import r0_contract_pkg::*;
  desc_t desc;
  logic stop_q,discarded_q,poison_q,ctl_fault_q,pending_q;
  logic [3:0] stop_role_q;
  logic [31:0] stop_epoch_q,commands_q,tag_q;
  logic [63:0] bytes_q;
  logic stop_now,cq_fire,route_ok,late_client;
  logic [64:0] src_end,dst_end;
  function automatic logic native_span(input logic [63:0] a,input logic [63:0] n);
    logic [64:0] finish,b;
    logic valid;
    finish={1'b0,a}+{1'b0,n};valid=0;
    for(int i=0;i<5;i++) begin
      b=65'h400000000+65'(i==4 ? 5 : i)*65536;
      if(n!=0 && {1'b0,a}>=b && finish<=b+(i==4 ? 256 : 8192)) valid=1;
    end
    return valid;
  endfunction
  assign desc=cmd_data_i[1279:0];
  assign src_end={1'b0,desc.src0}+{1'b0,desc.byte_length};
  assign dst_end={1'b0,desc.dst}+{1'b0,desc.byte_length};
  assign route_ok=desc.opcode==COPY && desc.byte_length!=0 && !wrap65(src_end) &&
    native_span(desc.dst,desc.byte_length) &&
    !( {1'b0,desc.src0}<65'h400080000 && src_end>65'h400000000 );
  assign stop_now=stop_i || stop_q;
  assign late_client=stop_now && ((decoder_halted_i && x_req_valid_i) || (consumer_halted_i && c_req_valid_i));
  assign protocol_fault_o=be_protocol_fault_o || bridge_protocol_fault_o || arb_protocol_fault_o || ctl_fault_q || late_client;
  assign failed_o=poison_q || lease_failed_o || fe_faulted_o;
  assign all_quiet=bridge_quiet_o && arb_quiet_o && be_quiescent_o && !pending_q && !cpl_valid_o && (!cmd_valid_i || stop_now);
`ifdef MUT_CTRL_DRAIN
  assign drain_safe=be_quiesce_ack_o && !protocol_fault_o;
`else
  assign drain_safe=be_quiesce_ack_o && bridge_stop_ack_o && arb_quiet_o &&
    !cpl_valid_o && decoder_halted_i && consumer_halted_i && !protocol_fault_o;
`endif
  assign discard_fire=stop_q && !discarded_q && epoch_o!=stop_epoch_q && drain_safe && all_quiet;
  assign stop_ack_o=stop_q && discarded_q && lease_state_o==0 && drain_safe;
  assign tile_start_ready_o=lease_start_ready_o && fe_cmd_ready && !cfg_valid_i && !cmd_valid_i && !stop_now && !fe_faulted_o && !protocol_fault_o && tile_commands_i!=0;
  assign cfg_ready_o=fe_cfg_ready && lease_state_o==0 && !stop_now;
  assign cmd_ready_o=fe_cmd_ready && lease_state_o==1 && !pending_q && accepted_o<commands_q && !stop_now && !failed_o && !protocol_fault_o && route_ok && cmd_generation_i==generation_o;
  assign cmd_reject_o=cmd_valid_i && !stop_now && (lease_state_o!=1 || !route_ok || cmd_generation_i!=generation_o || accepted_o>=commands_q || failed_o);
`ifdef MUT_CTRL_CQ_HOLD
  assign cq_fire=cpl_valid_o && pending_q;
`else
  assign cq_fire=cpl_valid_o && cpl_ready_i && pending_q;
`endif
`ifdef MUT_CTRL_CQ_STATUS
  assign cq_ok=1;
`else
  assign cq_ok=cpl_data_o[31:0]==epoch_o && cpl_data_o[63:32]==tag_q && cpl_data_o[95:64]==OK && cpl_data_o[127:96]==1 && cpl_data_o[191:128]==bytes_q;
`endif
`ifdef MUT_CTRL_PUBLISH
  assign publish_fire=lease_state_o==1 && accepted_o==commands_q && commands_q!=0 && !stop_now && !failed_o;
`else
  assign publish_fire=lease_state_o==1 && completed_o==commands_q && commands_q!=0 && all_quiet && fe_cmd_ready && !stop_now && !failed_o && !protocol_fault_o;
`endif
  assign decoder_active_o=lease_decoder_permit_o && !failed_o && !stop_now && !protocol_fault_o;
  assign consumer_active_o=lease_consumer_permit_o && !failed_o && !stop_now && !protocol_fault_o;
  assign matrix_ready_o=lease_tile_ready_o && !failed_o && !stop_now && !protocol_fault_o;
  assign decoder_done_ready_o=decoder_active_o && decoder_done_generation_i==generation_o && all_quiet;
  assign consumer_start_ready_o=matrix_ready_o && consumer_start_generation_i==generation_o && all_quiet;
`ifdef MUT_CTRL_DONE
  assign consumer_done_ready_o=consumer_active_o && consumer_done_generation_i==generation_o;
`else
  assign consumer_done_ready_o=consumer_active_o && consumer_done_generation_i==generation_o && all_quiet;
`endif
  assign control_error_o=lease_ctrl_error_o || cmd_reject_o;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      stop_q<=0;discarded_q<=0;poison_q<=0;ctl_fault_q<=0;pending_q<=0;
      stop_role_q<=0;stop_epoch_q<=0;commands_q<=0;tag_q<=0;bytes_q<=0;accepted_o<=0;
    end else begin
      if(late_client) ctl_fault_q<=1;
      if(stop_i && !stop_q) begin stop_q<=1;stop_epoch_q<=epoch_o;stop_role_q<=lease_state_o;end
      if(stop_q && epoch_o!=stop_epoch_q) pending_q<=0;
      if(discard_fire) discarded_q<=1;
      if(stop_ack_o && !stop_i) begin stop_q<=0;discarded_q<=0;end
      if(tile_start_valid_i && tile_start_ready_o) begin commands_q<=tile_commands_i;accepted_o<=0;poison_q<=0;end
      if(cmd_valid_i && cmd_ready_o) begin pending_q<=1;accepted_o<=accepted_o+1;tag_q<=desc.tag;bytes_q<=desc.byte_length;end
      if(cq_fire) begin pending_q<=0;if(!cq_ok) poison_q<=1;end
      if(arb_native_error_o || (decoder_done_valid_i && decoder_done_ready_o && decoder_done_error_i)) poison_q<=1;
    end
  end
  r0_top fe(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .cmd_valid_i(cmd_valid_i && cmd_ready_o),
    .cmd_ready_o(fe_cmd_ready),
    .cmd_data_i(cmd_data_i),
    .cpl_valid_o(cpl_valid_o),
    .cpl_ready_i(cpl_ready_i),
    .cpl_data_o(cpl_data_o),
    .cfg_valid_i(cfg_valid_i && lease_state_o==0 && !stop_now),
    .cfg_ready_o(fe_cfg_ready),
    .cfg_error_o(cfg_error_o),
    .cfg_slot_i(cfg_slot_i),
    .cfg_base_i(cfg_base_i),
    .cfg_size_i(cfg_size_i),
    .cfg_read_i(cfg_read_i),
    .cfg_write_i(cfg_write_i),
    .soft_reset_i(stop_i && !stop_q),
    .reset_ready_o(fe_reset_ready_o),
    .quiesce_o(fe_quiesce_o),
    .quiesce_ack_i(drain_safe),
    .backend_quiescent_i(be_quiescent_o),
    .epoch_o(epoch_o),
    .faulted_o(fe_faulted_o),
    .epoch_exhausted_o(fe_epoch_exhausted_o),
    .req_valid_o(svc_req_valid),
    .req_ready_i(svc_req_ready),
    .req_kind_o(svc_req_kind),
    .req_epoch_o(svc_req_epoch),
    .req_tag_o(svc_req_tag),
    .req_src_o(svc_req_src),
    .req_dst_o(svc_req_dst),
    .req_length_o(svc_req_length),
    .rsp_valid_i(svc_rsp_valid),
    .rsp_ready_o(svc_rsp_ready),
    .rsp_epoch_i(svc_rsp_epoch),
    .rsp_tag_i(svc_rsp_tag),
    .rsp_error_i(svc_rsp_error),
    .rsp_bytes_i(svc_rsp_bytes),
    .rsp_indices_i(svc_rsp_indices)
  );
  r0_axi_backend be(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .req_valid_i(svc_req_valid),
    .req_ready_o(svc_req_ready),
    .req_kind_i(svc_req_kind),
    .req_epoch_i(svc_req_epoch),
    .req_tag_i(svc_req_tag),
    .req_src_i(svc_req_src),
    .req_dst_i(svc_req_dst),
    .req_length_i(svc_req_length),
    .rsp_valid_o(svc_rsp_valid),
    .rsp_ready_i(svc_rsp_ready),
    .rsp_epoch_o(svc_rsp_epoch),
    .rsp_tag_o(svc_rsp_tag),
    .rsp_error_o(svc_rsp_error),
    .rsp_bytes_o(svc_rsp_bytes),
    .rsp_indices_o(svc_rsp_indices),
    .quiesce_i(stop_now),
    .quiesce_ack_o(be_quiesce_ack_o),
    .quiescent_o(be_quiescent_o),
    .protocol_fault_o(be_protocol_fault_o),
    .isolation_req_o(be_isolation_req_o),
    .bus_isolated_i(1'b0),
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
    .m_awaddr_o(axi_m_awaddr_o),
    .m_awlen_o(axi_m_awlen_o),
    .m_awsize_o(axi_m_awsize_o),
    .m_awburst_o(axi_m_awburst_o),
    .m_awid_o(axi_m_awid_o),
    .m_awlock_o(axi_m_awlock_o),
    .m_awcache_o(axi_m_awcache_o),
    .m_awprot_o(axi_m_awprot_o),
    .m_awvalid_o(axi_m_awvalid_o),
    .m_awready_i(axi_m_awready_i),
    .m_wdata_o(axi_m_wdata_o),
    .m_wstrb_o(axi_m_wstrb_o),
    .m_wlast_o(axi_m_wlast_o),
    .m_wvalid_o(axi_m_wvalid_o),
    .m_wready_i(axi_m_wready_i),
    .m_rdata_i(m_rdata_i),
    .m_rresp_i(m_rresp_i),
    .m_bresp_i(axi_m_bresp_i),
    .m_rid_i(m_rid_i),
    .m_bid_i(axi_m_bid_i),
    .m_rlast_i(m_rlast_i),
    .m_rvalid_i(m_rvalid_i),
    .m_bvalid_i(axi_m_bvalid_i),
    .m_rready_o(m_rready_o),
    .m_bready_o(axi_m_bready_o)
  );
  r0_native_bank_bridge bridge(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .dma_permit_i(lease_dma_permit_o && !poison_q),
    .stop_i(stop_now),
    .master_quiet_i(be_quiescent_o),
    .decoder_quiet_i(decoder_halted_i && arb_quiet_o),
    .consumer_quiet_i(consumer_halted_i && arb_quiet_o),
    .quiet_o(bridge_quiet_o),
    .stop_ack_o(bridge_stop_ack_o),
    .protocol_fault_o(bridge_protocol_fault_o),
    .s_awaddr_i(axi_m_awaddr_o),
    .s_araddr_i('0),
    .s_awlen_i(axi_m_awlen_o),
    .s_arlen_i('0),
    .s_awsize_i(axi_m_awsize_o),
    .s_arsize_i('0),
    .s_awburst_i(axi_m_awburst_o),
    .s_arburst_i('0),
    .s_awid_i(axi_m_awid_o),
    .s_arid_i('0),
    .s_awvalid_i(axi_m_awvalid_o),
    .s_arvalid_i('0),
    .s_awready_o(axi_m_awready_i),
    .s_arready_o(unused_arready),
    .s_wdata_i(axi_m_wdata_o),
    .s_wstrb_i(axi_m_wstrb_o),
    .s_wlast_i(axi_m_wlast_o),
    .s_wvalid_i(axi_m_wvalid_o),
    .s_wready_o(axi_m_wready_i),
    .s_bresp_o(axi_m_bresp_i),
    .s_rresp_o(unused_s_rresp_o),
    .s_bid_o(axi_m_bid_i),
    .s_rid_o(unused_s_rid_o),
    .s_bvalid_o(axi_m_bvalid_i),
    .s_rvalid_o(unused_s_rvalid_o),
    .s_rlast_o(unused_s_rlast_o),
    .s_bready_i(axi_m_bready_o),
    .s_rready_i(1'b0),
    .s_rdata_o(unused_s_rdata_o),
    .n_req_valid_o(dma_req_valid),
    .n_req_ready_i(dma_req_ready),
    .n_word_o(dma_word),
    .n_write_o(dma_write),
    .n_wdata_o(dma_wdata),
    .n_be_o(dma_be),
    .n_rsp_valid_i(dma_rsp_valid),
    .n_rsp_ready_o(dma_rsp_ready),
    .n_rdata_i(dma_rdata),
    .n_error_i(dma_error)
  );
  r0_native_port_arb arb(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .dma_allow_i(lease_dma_permit_o && !poison_q),
    .decoder_allow_i(decoder_active_o || (stop_now && stop_role_q==3 && !decoder_halted_i && !failed_o)),
    .consumer_allow_i(consumer_active_o || (stop_now && stop_role_q==5 && !consumer_halted_i && !failed_o)),
    .generation_i(generation_o),
    .d_req_valid_i(dma_req_valid),
    .d_req_ready_o(dma_req_ready),
    .d_word_i(dma_word),
    .d_write_i(dma_write),
    .d_wdata_i(dma_wdata),
    .d_be_i(dma_be),
    .d_rsp_valid_o(dma_rsp_valid),
    .d_rsp_ready_i(dma_rsp_ready),
    .d_rdata_o(dma_rdata),
    .d_error_o(dma_error),
    .x_req_valid_i(x_req_valid_i),
    .c_req_valid_i(c_req_valid_i),
    .x_req_ready_o(x_req_ready_o),
    .c_req_ready_o(c_req_ready_o),
    .x_generation_i(x_generation_i),
    .c_generation_i(c_generation_i),
    .x_bank_i(x_bank_i),
    .c_bank_i(c_bank_i),
    .x_word_i(x_word_i),
    .c_word_i(c_word_i),
    .x_write_i(x_write_i),
    .c_write_i(c_write_i),
    .x_wdata_i(x_wdata_i),
    .c_wdata_i(c_wdata_i),
    .x_be_i(x_be_i),
    .c_be_i(c_be_i),
    .x_rsp_valid_o(x_rsp_valid_o),
    .c_rsp_valid_o(c_rsp_valid_o),
    .x_rsp_ready_i(x_rsp_ready_i),
    .c_rsp_ready_i(c_rsp_ready_i),
    .x_rdata_o(x_rdata_o),
    .c_rdata_o(c_rdata_o),
    .x_error_o(x_error_o),
    .c_error_o(c_error_o),
    .quiet_o(arb_quiet_o),
    .busy_o(arb_busy_o),
    .native_error_o(arb_native_error_o),
    .protocol_fault_o(arb_protocol_fault_o),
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
  r0_native_tile_lease lease(
    .clk_i(clk_i),
    .rst_ni(rst_ni),
    .stop_i(stop_now && !discarded_q),
    .discard_i(discard_fire),
    .drain_ack_i(drain_safe),
    .bridge_quiet_i(all_quiet),
    .native_pending_i(arb_busy_o),
    .start_valid_i(tile_start_valid_i && tile_start_ready_o),
    .start_ready_o(lease_start_ready_o),
    .start_epoch_i(epoch_o),
    .start_commands_i(tile_commands_i),
    .start_metadata_i(tile_metadata_i),
    .start_compact_i(tile_compact_i),
    .cq_valid_i(cq_fire && !stop_now && !poison_q),
    .cq_ok_i(cq_ok),
    .cq_epoch_i(cpl_data_o[31:0]),
    .cq_generation_i(generation_o),
    .cq_sequence_i(accepted_o),
    .publish_i(publish_fire),
    .decoder_start_i(lease_state_o==2 && !stop_now && !failed_o),
    .decoder_done_i(decoder_done_valid_i && decoder_done_ready_o),
    .decoder_error_i(decoder_done_error_i),
    .consumer_start_i(consumer_start_valid_i && consumer_start_ready_o),
    .consumer_done_i(consumer_done_valid_i && consumer_done_ready_o),
    .client_generation_i(generation_o),
    .dma_permit_o(lease_dma_permit_o),
    .decoder_permit_o(lease_decoder_permit_o),
    .consumer_permit_o(lease_consumer_permit_o),
    .tile_ready_o(lease_tile_ready_o),
    .ctrl_error_o(lease_ctrl_error_o),
    .failed_o(lease_failed_o),
    .exhausted_o(lease_exhausted_o),
    .generation_o(generation_o),
    .epoch_o(lease_epoch),
    .completed_o(completed_o),
    .metadata_o(metadata_o),
    .state_o(lease_state_o)
  );
endmodule
