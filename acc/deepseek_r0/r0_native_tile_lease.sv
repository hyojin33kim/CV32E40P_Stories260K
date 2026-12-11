// E69 trusted-controller tile lease; metadata opaque, not a MATRIX_JOB ABI.
// No coverage bitmap, decoder arithmetic or matrix engine is implemented here.
module r0_native_tile_lease (
  input logic clk_i,rst_ni,stop_i,discard_i,drain_ack_i,bridge_quiet_i,native_pending_i,
  input logic start_valid_i,
  output logic start_ready_o,
  input logic [31:0] start_epoch_i,start_commands_i,
  input logic [127:0] start_metadata_i,
  input logic start_compact_i,
  input logic cq_valid_i,cq_ok_i,
  input logic [31:0] cq_epoch_i,cq_generation_i,cq_sequence_i,
  input logic publish_i,decoder_start_i,decoder_done_i,decoder_error_i,
  input logic consumer_start_i,consumer_done_i,
  input logic [31:0] client_generation_i,
  output logic dma_permit_o,decoder_permit_o,consumer_permit_o,tile_ready_o,
  output logic ctrl_error_o,failed_o,exhausted_o,
  output logic [31:0] generation_o,epoch_o,completed_o,
  output logic [127:0] metadata_o,
  output logic [3:0] state_o
);
  typedef enum logic [3:0] {FREE,LOADING,DECODE_WAIT,DECODING,READY,RUNNING,STOPPING} state_t;
  state_t state,prior;
  logic compact_q;
  logic [31:0] commands_q;
  logic client_match;
  assign state_o=state;
  assign client_match=client_generation_i==generation_o;
  assign start_ready_o=state==FREE && !stop_i && !native_pending_i && bridge_quiet_i && !exhausted_o;
  assign dma_permit_o=!failed_o && (state==LOADING || (state==STOPPING && prior==LOADING));
  assign decoder_permit_o=state==DECODING && !failed_o && !stop_i;
  assign consumer_permit_o=state==RUNNING && !failed_o && !stop_i;
  assign tile_ready_o=state==READY && !failed_o && !stop_i;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=FREE;prior<=FREE;compact_q<=0;commands_q<=0;
      generation_o<=0;epoch_o<=0;completed_o<=0;metadata_o<=0;
      ctrl_error_o<=0;failed_o<=0;exhausted_o<=0;
    end else begin
      ctrl_error_o<=0;
      if(stop_i && state!=STOPPING) begin prior<=state;state<=STOPPING;end
      else if(state==STOPPING) begin
        if(discard_i) begin
          if(drain_ack_i && bridge_quiet_i && !native_pending_i) begin state<=FREE;metadata_o<=0;end
          else ctrl_error_o<=1;
        end
      end else if(start_valid_i) begin
        if(start_ready_o && start_epoch_i!=0 && start_commands_i!=0 && generation_o!=32'hffffffff) begin
          state<=LOADING;generation_o<=generation_o+1;epoch_o<=start_epoch_i;
          completed_o<=0;commands_q<=start_commands_i;metadata_o<=start_metadata_i;
          compact_q<=start_compact_i;failed_o<=0;
          if(generation_o==32'hfffffffe) exhausted_o<=1;
        end else ctrl_error_o<=1;
      end else if(cq_valid_i) begin
        if(state==LOADING && !failed_o && cq_generation_i==generation_o &&
`ifdef MUT_LEASE_EPOCH
          1'b1 &&
`else
          cq_epoch_i==epoch_o &&
`endif
          completed_o<commands_q && cq_sequence_i==completed_o+1) begin
          if(cq_ok_i) completed_o<=completed_o+1;
          else failed_o<=1;
        end else ctrl_error_o<=1;
      end else if(publish_i) begin
        if(state==LOADING && !failed_o && completed_o==commands_q && bridge_quiet_i && !native_pending_i)
`ifdef MUT_LEASE_DECODE
          state<=READY;
`else
          state<=compact_q ? DECODE_WAIT : READY;
`endif
        else ctrl_error_o<=1;
      end else if(decoder_start_i) begin
        if(state==DECODE_WAIT && client_match) state<=DECODING;
        else ctrl_error_o<=1;
      end else if(decoder_done_i) begin
        if(state==DECODING && client_match && !native_pending_i && bridge_quiet_i) begin
          if(decoder_error_i) failed_o<=1;
          else state<=READY;
        end else ctrl_error_o<=1;
      end else if(consumer_start_i) begin
        if(state==READY && client_match && !failed_o) state<=RUNNING;
        else ctrl_error_o<=1;
      end else if(consumer_done_i) begin
        if(state==RUNNING && client_match &&
`ifdef MUT_LEASE_PENDING
          1'b1 &&
`else
          !native_pending_i &&
`endif
          bridge_quiet_i) begin state<=FREE;metadata_o<=0;end
        else ctrl_error_o<=1;
      end
    end
  end
endmodule
