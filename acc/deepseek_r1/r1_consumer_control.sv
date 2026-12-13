// E73 R1-C0: control only; all arithmetic is an external mock/engine.
// Local 12x32-bit sideband record, NOT the E46 192-byte MATRIX_JOB ABI.
module r1_consumer_control (
 input logic clk_i,rst_ni,cancel_i,host_stop_i,stop_ack_i,
 input logic lease_ready_i,lease_active_i,
 input logic [31:0] lease_epoch_i,lease_generation_i,
 input logic job_valid_i,
 output logic job_ready_o,job_reject_o,
 input logic [383:0] job_data_i,
 input logic [4095:0] activation_i,
 input logic [127:0] activation_scale_i,
 input logic [511:0] partial_i,
 output logic consumer_start_valid_o,consumer_done_valid_o,halted_o,
 input logic consumer_start_ready_i,consumer_done_ready_i,
 output logic [31:0] consumer_generation_o,
 output logic req_valid_o,
 input logic req_ready_i,
 output logic [2:0] req_bank_o,
 output logic [10:0] req_word_o,
 output logic [31:0] req_generation_o,
 input logic rsp_valid_i,
 output logic rsp_ready_o,
 input logic [31:0] rsp_data_i,
 input logic rsp_error_i,
 output logic math_start_valid_o,
 input logic math_start_ready_i,
 output logic [383:0] math_job_o,
 output logic [511:0] math_partial_o,
 output logic math_op_valid_o,
 input logic math_op_ready_i,
 output logic [8:0] math_k_o,
 output logic [1:0] math_bank_o,
 output logic [3:0] math_mask_o,
 output logic [31:0] math_weight_o,math_wscale_o,
 output logic [7:0] math_x_o,math_xscale_o,
 output logic math_first32_o,math_last32_o,math_last_o,math_stop_o,
 input logic math_result_valid_i,
 output logic math_result_ready_o,
 input logic [511:0] math_result_partial_i,
 input logic [255:0] math_result_bf16_i,
 input logic math_fault_i,math_halted_i,
 output logic result_valid_o,result_cancelled_o,
 input logic result_ready_i,result_discard_i,
 output logic [383:0] result_job_o,
 output logic [511:0] result_partial_o,
 output logic [255:0] result_bf16_o,
 output logic fault_o,protocol_fault_o,checkpoint_valid_o,
 output logic [3:0] state_o
);
 typedef enum logic [3:0] {IDLE,START,MSTART,SREQ,SWAIT,WREQ,WWAIT,OP,MRESULT,RESULT,DONE,CANCEL,HALT,FATAL} state_t;
 state_t state;
 logic [383:0] job_q;
 logic [4095:0] x_q;
 logic [127:0] sa_q;
 logic [511:0] seed_q,partial_q;
 logic [255:0] bf_q;
 logic [15:0][127:0] scales_q;
 logic [31:0] word_q;
 logic [3:0] scale_row_q;
 logic [1:0] scale_word_q,bank_q;
 logic [8:0] k_q;
 logic [4:0] rows_q;
 logic [9:0] valid_k_q;
 logic [2:0] scale_words_q,weight_banks_q;
 logic abort_q,fault_q,fatal_q,math_started_q;
 logic [255:0] cp_key_q;
 logic [31:0] cp_next_q,cp_generation_q;
 logic cp_valid_q;
 logic [255:0] in_key;
 logic [31:0] in_job,in_epoch,in_gen,in_m,in_ms,in_rows,in_n,in_off,in_k,in_flags;
 logic valid_job,valid_inputs,cancel_now,unexpected_native,unexpected_math,math_fault_active;
 logic [31:0] expected_rows,expected_k;
 assign in_job=job_data_i[0+:32];assign in_epoch=job_data_i[32+:32];assign in_gen=job_data_i[64+:32];
 assign in_m=job_data_i[96+:32];assign in_ms=job_data_i[128+:32];assign in_rows=job_data_i[160+:32];
 assign in_n=job_data_i[192+:32];assign in_off=job_data_i[224+:32];assign in_k=job_data_i[256+:32];assign in_flags=job_data_i[288+:32];
 assign in_key={job_data_i[352+:32],job_data_i[320+:32],in_n,in_rows,in_ms,in_m,in_epoch,in_job};
 assign expected_rows=in_m-in_ms<16 ? in_m-in_ms : 32'd16;
 assign expected_k=in_n-in_off<512 ? in_n-in_off : 32'd512;
 always_comb begin
  valid_inputs=1;
  for(int i=0;i<512;i++) if(32'(i)<in_k && (activation_i[i*8+:8]&8'h7f)==8'h7f) valid_inputs=0;
  for(int i=0;i<16;i++) if(32'(i)<(in_k>>5) && activation_scale_i[i*8+:8]==8'hff) valid_inputs=0;
 end
 assign valid_job=in_job!=0 && in_epoch!=0 && in_gen!=0 && in_epoch==lease_epoch_i && in_gen==lease_generation_i &&
  in_m!=0 && in_m<=129280 && in_ms<in_m && in_ms[3:0]==0 && in_rows==expected_rows &&
  in_n!=0 && in_n<=20480 && in_n[4:0]==0 && in_off<in_n && in_off[8:0]==0 && in_k==expected_k &&
  in_flags==(in_off+in_k==in_n ? 32'd1 : 32'd0) && job_data_i[320+:32]==32'h01010304 && job_data_i[352+:32]==1 && valid_inputs &&
`ifdef MUT_C0_LINEAGE
  (in_off==0 ? !cp_valid_q && partial_i==0 : cp_valid_q);
`else
  (in_off==0 ? !cp_valid_q && partial_i==0 : cp_valid_q && in_key==cp_key_q && in_off==cp_next_q && in_gen>cp_generation_q && partial_i==partial_q);
`endif
`ifdef MUT_C0_FAULT_START
 assign math_fault_active=math_fault_i && math_started_q;
`else
 // A fault belongs to the admitted job even before math start is accepted.
 assign math_fault_active=math_fault_i && state!=IDLE && state!=HALT && state!=FATAL;
`endif
 assign cancel_now=cancel_i || abort_q || fault_q || protocol_fault_o || math_fault_active;
 assign unexpected_native=rsp_valid_i && state!=SWAIT && state!=WWAIT;
`ifdef MUT_C0_UNEXPECTED
 assign unexpected_math=0;
`else
 assign unexpected_math=math_result_valid_i && !(state==MRESULT || (abort_q && math_started_q)) ||
  (abort_q && math_halted_i && math_result_valid_i);
`endif
 assign protocol_fault_o=fatal_q || unexpected_native || unexpected_math;
 assign fault_o=fault_q;
 assign state_o=state;
`ifdef MUT_C0_CHECKPOINT
 assign checkpoint_valid_o=cp_valid_q && !cancel_now;
`else
 assign checkpoint_valid_o=cp_valid_q && state==IDLE && !cancel_now;
`endif
 assign job_ready_o=state==IDLE && lease_ready_i && math_halted_i && !cancel_now && !math_fault_i && valid_job;
 assign job_reject_o=job_valid_i && state==IDLE && lease_ready_i && !cancel_now && !valid_job;
 assign consumer_generation_o=job_q[64+:32];assign req_generation_o=job_q[64+:32];
 assign consumer_start_valid_o=state==START && !cancel_now;
`ifdef MUT_C0_EARLY_DONE
 assign consumer_done_valid_o=(state==DONE || state==RESULT) && !cancel_now;
`else
 assign consumer_done_valid_o=state==DONE && !cancel_now;
`endif
`ifdef MUT_C0_HALTED
 assign halted_o=(state==IDLE || state==HALT || (state==RESULT && abort_q)) && math_halted_i
`else
 assign halted_o=(state==IDLE || state==HALT) && math_halted_i
`endif
  && !protocol_fault_o && !math_result_valid_i;
`ifdef MUT_C0_REQ_STOP
 assign req_valid_o=(state==SREQ || state==WREQ) && !cancel_now;
`else
 assign req_valid_o=state==SREQ || state==WREQ;
`endif
 assign rsp_ready_o=state==SWAIT || state==WWAIT;
 assign req_bank_o=state==SREQ || state==SWAIT ? 3'd4 : {1'b0,bank_q};
`ifdef MUT_C0_SCALE_STRIDE
 assign req_word_o=state==SREQ || state==SWAIT ? {7'b0,scale_row_q}+{9'b0,scale_word_q} : {2'b0,k_q};
`else
 assign req_word_o=state==SREQ || state==SWAIT ? {5'b0,scale_row_q,2'b0}+{9'b0,scale_word_q} : {2'b0,k_q};
`endif
 assign math_start_valid_o=state==MSTART;
 assign math_job_o=job_q;assign math_partial_o=seed_q;
 assign math_op_valid_o=state==OP;
 assign math_k_o=k_q;assign math_bank_o=bank_q;assign math_weight_o=word_q;
 assign math_x_o=x_q[k_q*8+:8];assign math_xscale_o=sa_q[(k_q>>5)*8+:8];
 assign math_first32_o=k_q[4:0]==0;assign math_last32_o=k_q[4:0]==31;
 assign math_last_o={1'b0,k_q}+10'd1==valid_k_q && {1'b0,bank_q}+3'd1==weight_banks_q;
 assign math_stop_o=cancel_now;
 always_comb begin
  math_mask_o=0;math_wscale_o=0;
  for(int lane=0;lane<4;lane++) if(32'(bank_q)*4+32'(lane)<32'(rows_q)) begin
   math_mask_o[lane]=1;
`ifdef MUT_C0_SCALE_OWNER
   math_wscale_o[lane*8+:8]=scales_q[0][(k_q>>5)*8+:8];
`else
   math_wscale_o[lane*8+:8]=scales_q[32'(bank_q)*4+32'(lane)][(k_q>>5)*8+:8];
`endif
  end
 end
 assign math_result_ready_o=state==MRESULT || (abort_q && math_started_q);
 assign result_valid_o=state==RESULT;
 assign result_cancelled_o=cancel_now;
 assign result_job_o=job_q;assign result_partial_o=partial_q;assign result_bf16_o=bf_q;
 function automatic logic fp4_code(input logic [7:0] v);
  case(v & 8'h7f)
   8'h00,8'h30,8'h38,8'h3c,8'h40,8'h44,8'h48,8'h4c:return 1;
   default:return 0;
  endcase
 endfunction
 logic bad_scale,bad_weight;
 always_comb begin
  bad_scale=0;bad_weight=0;
  for(int lane=0;lane<4;lane++) begin
   if(32'(scale_word_q)*4+32'(lane)<(32'(valid_k_q)>>5) && rsp_data_i[lane*8+:8]==8'hff) bad_scale=1;
   if(32'(bank_q)*4+32'(lane)<32'(rows_q) && !fp4_code(rsp_data_i[lane*8+:8])) bad_weight=1;
  end
 end
 always_ff @(posedge clk_i or negedge rst_ni) begin
  if(!rst_ni) begin
   state<=IDLE;job_q<=0;x_q<=0;sa_q<=0;seed_q<=0;partial_q<=0;bf_q<=0;scales_q<=0;word_q<=0;
   scale_row_q<=0;scale_word_q<=0;bank_q<=0;k_q<=0;rows_q<=0;valid_k_q<=0;scale_words_q<=0;weight_banks_q<=0;
   abort_q<=0;fault_q<=0;fatal_q<=0;math_started_q<=0;cp_key_q<=0;cp_next_q<=0;cp_generation_q<=0;cp_valid_q<=0;
  end else begin
   if(cancel_now) begin abort_q<=1;cp_valid_q<=0;end
   if(math_fault_active) fault_q<=1;
   if(!cancel_now && state!=IDLE && state!=START && state!=CANCEL && state!=HALT && state!=FATAL && !lease_active_i) fault_q<=1;
   if(protocol_fault_o) begin fatal_q<=1;state<=FATAL;cp_valid_q<=0;end
   else case(state)
    IDLE: begin
     if(cancel_now) state<=CANCEL;
     else if(job_valid_i && job_ready_o) begin
      job_q<=job_data_i;
`ifdef MUT_C0_SNAPSHOT
      x_q<=0;sa_q<=0;
`else
      x_q<=activation_i;sa_q<=activation_scale_i;
`endif
`ifdef MUT_C0_PARTIAL_BITS
      seed_q<={partial_i[511:16],16'b0};
`else
      seed_q<=partial_i;
`endif
      rows_q<=5'(in_rows);valid_k_q<=10'(in_k);
      scale_words_q<=3'((in_k+127)>>7);weight_banks_q<=3'((in_rows+3)>>2);
      scale_row_q<=0;scale_word_q<=0;bank_q<=0;k_q<=0;scales_q<=0;state<=START;math_started_q<=0;
     end
    end
    START:if(cancel_now) state<=CANCEL;else if(consumer_start_ready_i) state<=MSTART;
`ifdef MUT_C0_START_HOLD
    MSTART:if(1'b1)
`else
    MSTART:if(math_start_ready_i)
`endif
     begin math_started_q<=1;state<=cancel_now ? CANCEL : SREQ;end
    SREQ:if(req_ready_i) state<=SWAIT;
    WREQ:if(req_ready_i) state<=WWAIT;
    SWAIT:if(rsp_valid_i) begin
     if(cancel_now) state<=CANCEL;
     else if(rsp_error_i || bad_scale) begin fault_q<=1;state<=CANCEL;end
     else begin
      scales_q[scale_row_q][scale_word_q*32+:32]<=rsp_data_i;
      if({1'b0,scale_word_q}+3'd1<scale_words_q) begin scale_word_q<=scale_word_q+1;state<=SREQ;end
      else if({1'b0,scale_row_q}+5'd1<rows_q) begin scale_row_q<=scale_row_q+1;scale_word_q<=0;state<=SREQ;end
      else state<=WREQ;
     end
    end
    WWAIT:if(rsp_valid_i) begin
     if(cancel_now) state<=CANCEL;
     else if(rsp_error_i || bad_weight) begin fault_q<=1;state<=CANCEL;end
     else begin word_q<=rsp_data_i;state<=OP;end
    end
`ifdef MUT_C0_OP_HOLD
    OP:begin
`else
    OP:if(math_op_ready_i) begin
`endif
     if(cancel_now) state<=CANCEL;
     else if(math_last_o) state<=MRESULT;
     else if({1'b0,bank_q}+3'd1<weight_banks_q) begin bank_q<=bank_q+1;state<=WREQ;end
     else begin bank_q<=0;k_q<=k_q+1;state<=WREQ;end
    end
    MRESULT:begin
     if(cancel_now) state<=CANCEL;
     else if(math_result_valid_i) begin
      for(int row=0;row<16;row++) begin
`ifdef MUT_C0_MASK
       partial_q[row*32+:32]<=math_result_partial_i[row*32+:32];
`else
       partial_q[row*32+:32]<=32'(row)<32'(rows_q) ? math_result_partial_i[row*32+:32] : 32'b0;
`endif
`ifdef MUT_C0_BF16_EARLY
       bf_q[row*16+:16]<=32'(row)<32'(rows_q) ? math_result_bf16_i[row*16+:16] : 16'b0;
`else
       bf_q[row*16+:16]<=32'(row)<32'(rows_q) && job_q[288] ? math_result_bf16_i[row*16+:16] : 16'b0;
`endif
      end
      state<=RESULT;
     end
    end
`ifdef MUT_C0_RESULT_HOLD
    RESULT:state<=DONE;
`else
    RESULT:if(result_ready_i) begin
     if(cancel_now && !result_discard_i) begin fatal_q<=1;state<=FATAL;end
     else if(cancel_now || result_discard_i) begin fault_q<=1;cp_valid_q<=0;state<=CANCEL;end
     else begin
      cp_valid_q<=!job_q[288];cp_key_q<={job_q[352+:32],job_q[320+:32],job_q[192+:32],job_q[160+:32],job_q[128+:32],job_q[96+:32],job_q[32+:32],job_q[0+:32]};
      cp_next_q<=job_q[224+:32]+{22'b0,valid_k_q};cp_generation_q<=job_q[64+:32];state<=DONE;
     end
    end
`endif
    DONE:if(cancel_now) state<=CANCEL;else if(consumer_done_ready_i) state<=IDLE;
    CANCEL:if(math_halted_i && !math_result_valid_i) begin state<=HALT;math_started_q<=0;end
    HALT:if(stop_ack_i && !host_stop_i) begin state<=IDLE;abort_q<=0;fault_q<=0;end
    default:begin state<=FATAL;fatal_q<=1;end
   endcase
  end
 end
endmodule
