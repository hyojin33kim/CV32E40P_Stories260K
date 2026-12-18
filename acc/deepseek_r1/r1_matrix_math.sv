// E72 SERIAL_FP32_K32_V1_CANDIDATE. Not an upstream GPU numerical policy.
// One shared pipelined FP32 unit; separate MUL and ADD requests (no fused MAC).
// All architectural state is local to this engine; stop flushes only this FPU.
module r1_matrix_math (
 input logic clk_i, rst_ni,
 input logic start_valid_i,
 output logic start_ready_o,
 input logic [383:0] job_i,
 input logic [511:0] partial_i,
 input logic op_valid_i,
 output logic op_ready_o,
 input logic [8:0] k_i,
 input logic [1:0] bank_i,
 input logic [3:0] mask_i,
 input logic [31:0] weight_i, wscale_i,
 input logic [7:0] x_i, xscale_i,
 input logic first32_i, last32_i, last_i,
 input logic stop_i,
 output logic result_valid_o,
 input logic result_ready_i,
 output logic [511:0] result_partial_o,
 output logic [255:0] result_bf16_o,
 output logic fault_o, halted_o
);
 import fpnew_pkg::*;
 typedef enum logic [4:0] {IDLE, OPERAND, PICK, MUL_REQ, MUL_WAIT,
  ADD_REQ, ADD_WAIT, SA_REQ, SA_WAIT, SW_REQ, SW_WAIT,
  SUM_REQ, SUM_WAIT, ADVANCE, RESULT, FAULT} state_t;
 state_t state_q;
 logic [31:0] raw_q[16], total_q[16];
 logic [4:0] rows_q;
 logic [9:0] valid_k_q, next_k_q;
 logic [2:0] banks_q, next_bank_q;
 logic final_q, first_q, last32_q, last_q;
 logic [1:0] lane_q, bank_q;
 logic [3:0] mask_q;
 logic [31:0] weight_q, scale_q, product_q, scaled_q;
 logic [7:0] x_q, xs_q;
 logic [31:0] group_scale_q[4];
 logic [7:0] group_xs_q;
 logic [3:0] row;
 logic [3:0] expected_mask;
 logic packet_ok, start_ok;
 logic [2:0][31:0] operands;
 operation_e operation;
 logic fp_valid, fp_ready, fp_out_valid;
 logic [31:0] fp_result;
 assign row={bank_q,lane_q};

 // E4M3FN is finite through code 0x7e (448); 0x7f is NaN.
 function automatic logic [31:0] decode8(input logic [7:0] c);
  logic [31:0] u;
  int e, m, shift;
  begin
   e=int'(c[6:3]); m=int'(c[2:0]); u=0;
   if(e!=0) u=(32'(e+120)<<23)|(32'(m)<<20);
   else if(m!=0) begin
    shift=0;
    for(int b=0;b<3;b++) if((m & (1<<b))!=0) shift=b;
    u=(32'(118+shift)<<23)|((32'(m)<<(23-shift))&32'h007fffff);
   end
   if(c[6:0]==7'h7f) u=32'h7fc00000;
   return {c[7],u[30:0]};
  end
 endfunction
 function automatic logic [31:0] decode_scale(input logic [7:0] c);
  // E8M0 code 0 is 2^-127, a *nonzero FP32 subnormal*.
  return c==0 ? 32'h00400000 : {1'b0,c,23'b0};
 endfunction
 function automatic logic [15:0] bf16_rne(input logic [31:0] u);
  logic [31:0] rounded;
  begin
   if(u[30:23]==8'hff && u[22:0]!=0) return u[31:16]|16'h0040;
`ifdef MUT_C1_ROUND
   return u[31:16];
`else
   rounded=u+32'h00007fff+{31'b0,u[16]};
   return rounded[31:16];
`endif
  end
 endfunction
 function automatic logic expanded4(input logic [7:0] c);
  return c[6:0] inside {7'h00,7'h30,7'h38,7'h3c,7'h40,7'h44,7'h48,7'h4c};
 endfunction

 always_comb begin
  expected_mask=0;
  for(int l=0;l<4;l++) if(32'(next_bank_q)*4+32'(l)<32'(rows_q)) expected_mask[l]=1;
  packet_ok={1'b0,k_i}==next_k_q && {1'b0,bank_i}==next_bank_q && mask_i==expected_mask &&
   first32_i==(k_i[4:0]==0) && last32_i==(k_i[4:0]==31) &&
   last_i==({1'b0,k_i}+10'd1==valid_k_q && {1'b0,bank_i}+3'd1==banks_q) &&
   x_i[6:0]!=7'h7f && xscale_i!=8'hff;
  for(int l=0;l<4;l++) if(mask_i[l] &&
   (!expanded4(weight_i[l*8+:8]) || wscale_i[l*8+:8]==8'hff)) packet_ok=0;
  // Scale is per row/K32, not per word or global FP8 block32x32.
  if(k_i[4:0]!=0) begin
   if(xscale_i!=group_xs_q) packet_ok=0;
   for(int l=0;l<4;l++) if(mask_i[l] &&
    wscale_i[l*8+:8]!=group_scale_q[bank_i][l*8+:8]) packet_ok=0;
`ifdef MUT_C1_PADDING
   if(wscale_i!=group_scale_q[bank_i]) packet_ok=0;
`endif
  end
 end
 assign start_ok=job_i[160+:32]!=0 && job_i[160+:32]<=16 &&
  job_i[256+:32]!=0 && job_i[256+:32]<=512 && job_i[256+:5]==0 &&
  job_i[288+:32]<=1 && job_i[320+:32]==32'h01010304 && job_i[352+:32]==1;
 assign start_ready_o=state_q==IDLE || stop_i;
 assign op_ready_o=state_q==OPERAND || stop_i;
 // Never gate valid combinationally with stop: the consumer derives stop from
 // unexpected result-valid. Cancellation is synchronous and locally flushes.
 assign result_valid_o=state_q==RESULT;
 assign fault_o=state_q==FAULT;
 // IDLE follows completed result consumption or a clocked FPU flush. Do not
 // feed combinational FPU busy (which includes input valid) into stop/halted.
 assign halted_o=state_q==IDLE;
 always_comb begin
  result_partial_o=0; result_bf16_o=0;
  for(int r=0;r<16;r++) if(32'(r)<32'(rows_q)) begin
   result_partial_o[r*32+:32]=total_q[r];
   if(final_q) result_bf16_o[r*16+:16]=bf16_rne(total_q[r]);
  end
 end
 always_comb begin
  fp_valid=0; operands='0; operation=MUL;
  case(state_q)
   MUL_REQ: begin
    fp_valid=1;operands[0]=decode8(x_q);operands[1]=decode8(weight_q[lane_q*8+:8]);
   end
   ADD_REQ: begin
    fp_valid=1;operation=ADD;operands[1]=first_q ? 32'b0 : raw_q[row];operands[2]=product_q;
   end
   SA_REQ: begin
    fp_valid=1;operands[0]=raw_q[row];
`ifdef MUT_C1_XSCALE
    operands[1]=32'h3f800000;
`else
    operands[1]=decode_scale(xs_q);
`endif
   end
   SW_REQ: begin
    fp_valid=1;operands[0]=scaled_q;
`ifdef MUT_C1_WEIGHT_SCALE
    operands[1]=32'h3f800000;
`else
    operands[1]=decode_scale(scale_q[lane_q*8+:8]);
`endif
   end
   SUM_REQ: begin
    fp_valid=1;operation=ADD;operands[1]=total_q[row];operands[2]=scaled_q;
   end
   default: ;
  endcase
 end
 fpnew_fma #(.FpFormat(FP32),.NumPipeRegs(2),.PipeConfig(DISTRIBUTED)) fpu (
  .clk_i,.rst_ni,.operands_i(operands),.is_boxed_i(3'b111),.rnd_mode_i(RNE),
  .op_i(operation),.op_mod_i(1'b0),.tag_i(1'b0),.mask_i(1'b1),.aux_i(1'b0),
  .in_valid_i(fp_valid && !stop_i),.in_ready_o(fp_ready),.flush_i(stop_i),
  .result_o(fp_result),.status_o(),.extension_bit_o(),.tag_o(),.mask_o(),.aux_o(),
  .out_valid_o(fp_out_valid),.out_ready_i(1'b1),.busy_o(),.reg_ena_i(2'b00)
 );
 always_ff @(posedge clk_i or negedge rst_ni) begin
  if(!rst_ni) begin
   state_q<=IDLE;rows_q<=0;valid_k_q<=0;next_k_q<=0;banks_q<=0;
   next_bank_q<=0;final_q<=0;first_q<=0;last32_q<=0;last_q<=0;
   lane_q<=0;bank_q<=0;mask_q<=0;weight_q<=0;scale_q<=0;product_q<=0;scaled_q<=0;x_q<=0;xs_q<=0;
   group_xs_q<=0;
   for(int r=0;r<16;r++) begin raw_q[r]<=0;total_q[r]<=0;end
   for(int b=0;b<4;b++) group_scale_q[b]<=0;
`ifdef MUT_C1_STOP
  end else if(1'b0) begin
`else
  end else if(stop_i) begin
`endif
   // No external memory side effects. Flush pipeline and invalidate local result.
   state_q<=IDLE;
   for(int r=0;r<16;r++) begin raw_q[r]<=0;total_q[r]<=0;end
  end else case(state_q)
   IDLE: if(start_valid_i) begin
    if(!start_ok) state_q<=FAULT;
    else begin
     rows_q<=5'(job_i[160+:32]);valid_k_q<=10'(job_i[256+:32]);
     banks_q<=3'((job_i[160+:32]+3)>>2);final_q<=job_i[288];
     next_k_q<=0;next_bank_q<=0;state_q<=OPERAND;
     for(int r=0;r<16;r++) begin raw_q[r]<=0;total_q[r]<=32'(r)<job_i[160+:32] ? partial_i[r*32+:32] : 32'b0;end
    end
   end
   OPERAND: if(op_valid_i) begin
`ifdef MUT_C1_PACKET
    if(1'b0) state_q<=FAULT;
`else
    if(!packet_ok) state_q<=FAULT;
`endif
    else begin
     lane_q<=0;bank_q<=bank_i;mask_q<=mask_i;weight_q<=weight_i;scale_q<=wscale_i;
     x_q<=x_i;xs_q<=xscale_i;first_q<=first32_i;last32_q<=last32_i;last_q<=last_i;
     if(first32_i) begin group_xs_q<=xscale_i;group_scale_q[bank_i]<=wscale_i;end
     state_q<=PICK;
    end
   end
   PICK: if(mask_q[lane_q]) state_q<=MUL_REQ;else state_q<=ADVANCE;
   MUL_REQ: if(fp_ready) state_q<=MUL_WAIT;
   MUL_WAIT: if(fp_out_valid) begin product_q<=fp_result;state_q<=ADD_REQ;end
   ADD_REQ: if(fp_ready) state_q<=ADD_WAIT;
   ADD_WAIT: if(fp_out_valid) begin
`ifdef MUT_C1_CLEAR
    raw_q[row]<=product_q;
`else
    raw_q[row]<=fp_result;
`endif
    state_q<=last32_q ? SA_REQ : ADVANCE;
   end
   SA_REQ: if(fp_ready) state_q<=SA_WAIT;
   SA_WAIT: if(fp_out_valid) begin scaled_q<=fp_result;state_q<=SW_REQ;end
   SW_REQ: if(fp_ready) state_q<=SW_WAIT;
   SW_WAIT: if(fp_out_valid) begin scaled_q<=fp_result;state_q<=SUM_REQ;end
   SUM_REQ: if(fp_ready) state_q<=SUM_WAIT;
   SUM_WAIT: if(fp_out_valid) begin
`ifdef MUT_C1_EARLY_BF16
    total_q[row]<={bf16_rne(fp_result),16'b0};
`else
    total_q[row]<=fp_result;
`endif
    state_q<=ADVANCE;
   end
   ADVANCE: if(lane_q!=3) begin lane_q<=lane_q+1'b1;state_q<=PICK;end
    else if(last_q) state_q<=RESULT;
    else begin
     if(next_bank_q+3'd1==banks_q) begin next_bank_q<=0;next_k_q<=next_k_q+1'b1;end
     else next_bank_q<=next_bank_q+1'b1;
     state_q<=OPERAND;
    end
`ifdef MUT_C1_HOLD
   RESULT: state_q<=IDLE;
`else
   RESULT: if(result_ready_i) state_q<=IDLE;
`endif
   FAULT: ;
   default: state_q<=FAULT;
  endcase
 end
endmodule
