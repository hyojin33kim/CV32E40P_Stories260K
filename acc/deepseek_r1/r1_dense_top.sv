// E79 actual R0 loader/native lease plus multi-format numerical consumer.
module r1_dense_top (


 input logic clk_i,
 input logic rst_ni,
 input logic tile_start_valid_i,
 output logic tile_start_ready_o,
 input logic [31:0] tile_commands_i,
 input logic [127:0] tile_metadata_i,
 input logic tile_compact_i,
 input logic [31:0] cmd_generation_i,
 input logic cmd_valid_i,
 output logic cmd_ready_o,
 output logic cmd_reject_o,
 input logic [1535:0] cmd_data_i,
 output logic cpl_valid_o,
 input logic cpl_ready_i,
 output logic [511:0] cpl_data_o,
 input logic cfg_valid_i,
 output logic cfg_ready_o,
 output logic cfg_error_o,
 input logic [2:0] cfg_slot_i,
 input logic [63:0] cfg_base_i,
 input logic [63:0] cfg_size_i,
 input logic cfg_read_i,
 input logic cfg_write_i,
 input logic stop_i,
 output logic stop_ack_o,
 output logic matrix_ready_o,
 output logic decoder_active_o,
 output logic consumer_active_o,
 output logic failed_o,
 output logic protocol_fault_o,
 output logic control_error_o,
 output logic [31:0] generation_o,
 output logic [31:0] epoch_o,
 output logic [31:0] completed_o,
 output logic [31:0] accepted_o,
 output logic [127:0] metadata_o,
 output logic [3:0] lease_state_o,
 output logic [63:0] m_araddr_o,
 output logic [7:0] m_arlen_o,
 output logic [2:0] m_arsize_o,
 output logic [1:0] m_arburst_o,
 output logic [3:0] m_arid_o,
 output logic m_arlock_o,
 output logic [3:0] m_arcache_o,
 output logic [2:0] m_arprot_o,
 output logic m_arvalid_o,
 input logic m_arready_i,
 input logic [127:0] m_rdata_i,
 input logic [1:0] m_rresp_i,
 input logic [3:0] m_rid_i,
 input logic m_rlast_i,
 input logic m_rvalid_i,
 output logic m_rready_o,
 output logic [4:0] n_req_valid_o,
 input logic [4:0] n_req_ready_i,
 output logic [10:0] n_word_o,
 output logic n_write_o,
 output logic [31:0] n_wdata_o,
 output logic [3:0] n_be_o,
 input logic [4:0] n_rsp_valid_i,
 output logic [4:0] n_rsp_ready_o,
 input logic [4:0] [31:0] n_rdata_i,
 input logic [4:0] n_error_i,
 input logic [9:0] decode_k_i,
 output logic decode_shape_error_o,
 input logic job_valid_i,
 output logic job_ready_o,
 output logic job_reject_o,
 input logic [383:0] job_data_i,
 input logic [16383:0] activation_i,
 input logic [127:0] activation_scale_i,
 input logic [511:0] partial_i,
 output logic result_valid_o,
 output logic result_cancelled_o,
 input logic result_ready_i,
 input logic result_discard_i,
 output logic [383:0] result_job_o,
 output logic [511:0] result_partial_o,
 output logic [255:0] result_bf16_o,
 output logic checkpoint_valid_o,
 output logic [3:0] consumer_state_o,
 output logic consumer_fault_o,
 output logic consumer_protocol_fault_o
);
 logic stop_q,stop_all,top_failed,top_protocol,done_q;
 logic load_tile_ready,load_shape_error,core_ready,core_reject,core_stop_ack,core_cp,format_ok,lease_match,start_fire;
 logic [1:0] fmt;
 logic [383:0] job_q;
 logic c_req_valid,c_req_ready,c_rsp_valid,c_rsp_ready,c_error;
 logic [2:0] c_bank;
 logic [10:0] c_word;
 logic [31:0] c_generation,c_rdata;
 logic c_start,c_start_ready,c_done,c_done_ready,c_halted;
 assign stop_all=stop_i||stop_q;
 assign failed_o=top_failed||consumer_fault_o;
 assign protocol_fault_o=top_protocol||consumer_protocol_fault_o;
 assign tile_start_ready_o=load_tile_ready&&!tile_compact_i;
 assign decode_shape_error_o=load_shape_error||(tile_start_valid_i&&tile_compact_i);
 always_comb begin
  fmt=3;
  case(job_data_i[320+:32])
   32'h02010303:fmt=0;
   32'h03020210:fmt=1;
   32'h03020220:fmt=2;
   default:;
  endcase
 end
 assign format_ok=fmt!=3&&job_data_i[352+:32]==2&&job_data_i[288+:32]<=1
`ifndef MUT_DENSE_WRAP_GUARD
  &&job_data_i[160+:32]>=1&&job_data_i[160+:32]<=16&&job_data_i[256+:32]>=32&&job_data_i[256+:32]<=512
`endif
  ;
 assign lease_match=job_data_i[32+:32]==epoch_o&&job_data_i[64+:32]==generation_o;
 assign job_ready_o=core_ready&&matrix_ready_o&&c_start_ready&&format_ok&&lease_match&&!stop_all;
 assign job_reject_o=matrix_ready_o&&job_valid_i&&!stop_all&&((!format_ok||!lease_match)||core_reject);
 assign start_fire=job_valid_i&&job_ready_o;
 assign c_start=job_valid_i&&core_ready&&matrix_ready_o&&format_ok&&lease_match&&!stop_all;
 assign c_done=done_q&&!stop_all&&!consumer_protocol_fault_o&&!consumer_fault_o;
 assign c_halted=(consumer_state_o==0||core_stop_ack)&&!consumer_protocol_fault_o&&!done_q&&!c_req_valid;
 assign c_generation=job_q[64+:32];
 assign result_job_o=job_q;
 assign checkpoint_valid_o=core_cp&&!consumer_active_o&&!done_q&&!stop_all;
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)begin stop_q<=0;done_q<=0;job_q<=0;end
  else begin
   if(stop_ack_o&&!stop_i)stop_q<=0;
   else if(stop_i||consumer_fault_o||consumer_protocol_fault_o||(result_valid_o&&result_ready_i&&result_discard_i))stop_q<=1;
   if(done_q&&c_done_ready)done_q<=0;
   if(result_valid_o&&result_ready_i&&!result_discard_i&&!result_cancelled_o)done_q<=1;
   if(stop_all||stop_ack_o)done_q<=0;
   if(start_fire)job_q<=job_data_i;
  end
 end
 r0_native_decode_top load_path(
  .clk_i(clk_i),
  .rst_ni(rst_ni),
  .tile_start_valid_i(tile_start_valid_i&&!tile_compact_i),
  .tile_start_ready_o(load_tile_ready),
  .tile_commands_i(tile_commands_i),
  .tile_metadata_i(tile_metadata_i),
  .tile_compact_i(tile_compact_i),
  .cmd_generation_i(cmd_generation_i),
  .cmd_valid_i(cmd_valid_i),
  .cmd_ready_o(cmd_ready_o),
  .cmd_reject_o(cmd_reject_o),
  .cmd_data_i(cmd_data_i),
  .cpl_valid_o(cpl_valid_o),
  .cpl_ready_i(cpl_ready_i),
  .cpl_data_o(cpl_data_o),
  .cfg_valid_i(cfg_valid_i),
  .cfg_ready_o(cfg_ready_o),
  .cfg_error_o(cfg_error_o),
  .cfg_slot_i(cfg_slot_i),
  .cfg_base_i(cfg_base_i),
  .cfg_size_i(cfg_size_i),
  .cfg_read_i(cfg_read_i),
  .cfg_write_i(cfg_write_i),
  .stop_i(stop_all),
  .consumer_halted_i(c_halted),
  .stop_ack_o(stop_ack_o),
  .consumer_done_valid_i(c_done),
  .consumer_done_ready_o(c_done_ready),
  .consumer_done_generation_i(job_q[64+:32]),
  .consumer_start_valid_i(c_start),
  .consumer_start_ready_o(c_start_ready),
  .consumer_start_generation_i(job_data_i[64+:32]),
  .matrix_ready_o(matrix_ready_o),
  .decoder_active_o(decoder_active_o),
  .consumer_active_o(consumer_active_o),
  .failed_o(top_failed),
  .protocol_fault_o(top_protocol),
  .control_error_o(control_error_o),
  .generation_o(generation_o),
  .epoch_o(epoch_o),
  .completed_o(completed_o),
  .accepted_o(accepted_o),
  .metadata_o(metadata_o),
  .lease_state_o(lease_state_o),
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
  .m_rdata_i(m_rdata_i),
  .m_rresp_i(m_rresp_i),
  .m_rid_i(m_rid_i),
  .m_rlast_i(m_rlast_i),
  .m_rvalid_i(m_rvalid_i),
  .m_rready_o(m_rready_o),
  .c_req_valid_i(c_req_valid),
  .c_req_ready_o(c_req_ready),
  .c_generation_i(c_generation),
  .c_bank_i(c_bank),
  .c_word_i(c_word),
  .c_write_i(1'b0),
  .c_wdata_i(32'b0),
  .c_be_i(4'hf),
  .c_rsp_valid_o(c_rsp_valid),
  .c_rsp_ready_i(c_rsp_ready),
  .c_rdata_o(c_rdata),
  .c_error_o(c_error),
  .n_req_valid_o(n_req_valid_o),
  .n_req_ready_i(n_req_ready_i),
  .n_word_o(n_word_o),
  .n_write_o(n_write_o),
  .n_wdata_o(n_wdata_o),
  .n_be_o(n_be_o),
  .n_rsp_valid_i(n_rsp_valid_i),
  .n_rsp_ready_o(n_rsp_ready_o),
  .n_rdata_i(n_rdata_i),
  .n_error_i(n_error_i),
  .decode_k_i(decode_k_i),
  .decode_shape_error_o(load_shape_error)
 );
 r1_dense_consumer consumer(
 .clk_i,.rst_ni,.stop_i(stop_all),.stop_ack_o(core_stop_ack),.fault_o(consumer_fault_o),.protocol_fault_o(consumer_protocol_fault_o),
 .start_valid_i(job_valid_i&&matrix_ready_o&&c_start_ready&&format_ok&&lease_match&&!stop_all),.start_ready_o(core_ready),.start_reject_o(core_reject),
 .format_i(fmt),.rows_i(5'(job_data_i[160+:32])),.k_i(10'(job_data_i[256+:32])),.final_i(job_data_i[288]),
 .job_i(job_data_i[0+:32]),.epoch_i(job_data_i[32+:32]),.generation_i(job_data_i[64+:32]),
 .m_total_i(job_data_i[96+:32]),.m_start_i(job_data_i[128+:32]),.n_total_i(job_data_i[192+:32]),.k_offset_i(job_data_i[224+:32]),
 .activation_i,.activation_scale_i,.partial_i,
 .req_valid_o(c_req_valid),.req_ready_i(c_req_ready),.req_bank_o(c_bank),.req_word_o(c_word),
 .rsp_valid_i(c_rsp_valid),.rsp_ready_o(c_rsp_ready),.rsp_data_i(c_rdata),.rsp_error_i(c_error),
 .result_valid_o,.result_cancelled_o,.result_ready_i,.result_discard_i,.result_partial_o,.result_bf16_o,
 .checkpoint_valid_o(core_cp),.state_o(consumer_state_o));
endmodule
