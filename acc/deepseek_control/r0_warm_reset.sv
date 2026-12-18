// Drain-preserving warm reset. rst_ni is the cold/isolation reset only.
module r0_warm_reset(
 input logic clk_i,rst_ni,
 input logic dm_req_i,global_req_i,
 input logic reset_ready_i,
 input logic [31:0] epoch_i,
 input logic r0_quiet_i,fabric_quiet_i,sram_quiet_i,bridge_quiet_i,
 input logic dma_owned_i,protocol_fault_i,fabric_fault_i,sram_fault_i,epoch_exhausted_i,
 output logic block_o,flush_o,soft_reset_o,busy_o,ack_o,
 output logic [31:0] count_o,cause_o
);
 typedef enum logic[2:0] {RUN,REQUEST,DRAIN,FLUSH,WAIT_RELEASE,RESUME} state_t;
 state_t state;
 logic [31:0] old_epoch;
 logic request,safe;
 assign request=dm_req_i||global_req_i;
`ifdef MUT_WARM_PULSE
 assign block_o=request;
`else
 assign block_o=request||state!=RUN;
`endif
 assign busy_o=block_o;
 assign soft_reset_o=state==REQUEST&&reset_ready_i;
 assign safe=epoch_i!=old_epoch&&r0_quiet_i&&fabric_quiet_i&&sram_quiet_i&&bridge_quiet_i&&
             !dma_owned_i&&!protocol_fault_i&&!fabric_fault_i&&!sram_fault_i&&!epoch_exhausted_i;
 `ifdef MUT_WARM_NO_FLUSH
 assign flush_o=0;
`else
 assign flush_o=state==FLUSH;
`endif
 assign ack_o=(state==WAIT_RELEASE||state==RESUME)&&safe;
 always_ff @(posedge clk_i or negedge rst_ni) begin
  if(!rst_ni)begin state<=RUN;old_epoch<=0;count_o<=0;cause_o<=0;end
  else begin
   if(state!=RUN)cause_o<=cause_o|{30'd0,global_req_i,dm_req_i};
   case(state)
   RUN:if(request)begin state<=REQUEST;cause_o<={30'd0,global_req_i,dm_req_i};end
   REQUEST:if(reset_ready_i)begin old_epoch<=epoch_i;state<=DRAIN;end
`ifdef MUT_WARM_EARLY
   DRAIN:state<=FLUSH;
`else
   DRAIN:if(safe)state<=FLUSH;
`endif
   FLUSH:begin state<=WAIT_RELEASE;count_o<=count_o+1;end
   WAIT_RELEASE:if(!request&&safe)state<=RESUME;
   RESUME:if(!safe)state<=WAIT_RELEASE;
          else if(request)begin state<=REQUEST;cause_o<={30'd0,global_req_i,dm_req_i};end
          else state<=RUN;
   default:state<=RUN;
   endcase
  end
 end
endmodule
