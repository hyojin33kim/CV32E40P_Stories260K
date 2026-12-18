// Four FP32 operands per packet; serial shared FP32 unit, separate MUL/ADD.
// Quantized=1 uses E56 K32 raw/sa/sw/outer sum. Quantized=0 uses full-K sum.
module r1_dense_math (
 input logic clk_i,rst_ni,stop_i,
 input logic start_valid_i,quantized_i,bf16_output_i,final_i,
 output logic start_ready_o,
 input logic [4:0] rows_i,
 input logic [511:0] partial_i,
 input logic op_valid_i,
 output logic op_ready_o,
 input logic [3:0] row_i,mask_i,
 input logic [31:0] x_i,xscale_i,
 input logic [127:0] weight_i,wscale_i,
 input logic first32_i,last32_i,last_i,
 output logic result_valid_o,
 input logic result_ready_i,
 output logic [511:0] partial_o,
 output logic [255:0] bf16_o,
 output logic halted_o
);
 import r1_numeric_pkg::*;
 typedef enum logic [3:0] {IDLE,OP,PICK,MR,MW,AR,AW,XR,XW,WR,WW,TR,TW,NEXT,RESULT} state_t;
 state_t state;
 logic quant_q,bf_q,final_q,first_q,last32_q,last_q;
 logic [4:0] rows_q;
 logic [3:0] row_q,mask_q,row;
 logic [1:0] lane_q;
 logic [31:0] x_q,xs_q,product_q,scaled_q,raw_q[16],total_q[16];
 logic [127:0] w_q,ws_q;
 logic fv,fr,rv;logic [1:0] op;logic [31:0] a,b,res;
 assign row=row_q+{2'b0,lane_q};
 assign start_ready_o=state==IDLE||stop_i;
 assign op_ready_o=state==OP||stop_i;
 assign halted_o=state==IDLE;
 assign result_valid_o=state==RESULT;
 always_comb begin
  partial_o=0;bf16_o=0;
  for(int r=0;r<16;r++)if(32'(r)<32'(rows_q))begin
   partial_o[r*32+:32]=total_q[r];
   if(bf_q&&final_q)bf16_o[r*16+:16]=bf16(total_q[r]);
  end
  fv=0;op=0;a=0;b=0;
  case(state)
   MR:begin fv=1;a=x_q;b=w_q[lane_q*32+:32];end
   AR:begin fv=1;op=1;
`ifdef MUT_DENSE_RESET
    a=first_q ? 32'b0 : (quant_q ? raw_q[row] : total_q[row]);
`else
    a=quant_q ? (first_q ? 32'b0 : raw_q[row]) : total_q[row];
`endif
    b=product_q;end
   XR:begin fv=1;a=raw_q[row];b=xs_q;end
   WR:begin fv=1;a=scaled_q;b=ws_q[lane_q*32+:32];end
   TR:begin fv=1;op=1;a=total_q[row];b=scaled_q;end
   default:;
  endcase
 end
 r1_fp32_unit fpu(.clk_i,.rst_ni,.flush_i(stop_i),.valid_i(fv),.ready_o(fr),.op_i(op),.a_i(a),.b_i(b),.valid_o(rv),.result_o(res));
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)begin
   state<=IDLE;quant_q<=0;bf_q<=0;final_q<=0;first_q<=0;last32_q<=0;last_q<=0;rows_q<=0;
   row_q<=0;mask_q<=0;lane_q<=0;x_q<=0;xs_q<=0;product_q<=0;scaled_q<=0;w_q<=0;ws_q<=0;
   for(int r=0;r<16;r++)begin raw_q[r]<=0;total_q[r]<=0;end
  end else if(stop_i)state<=IDLE;
  else case(state)
   IDLE:if(start_valid_i)begin
    rows_q<=rows_i;quant_q<=quantized_i;bf_q<=bf16_output_i;final_q<=final_i;
    for(int r=0;r<16;r++)begin raw_q[r]<=0;
`ifdef MUT_DENSE_CP
     total_q[r]<=0;
`else
     total_q[r]<=partial_i[r*32+:32];
`endif
    end
    state<=OP;
   end
   OP:if(op_valid_i)begin
    row_q<=row_i;mask_q<=mask_i;x_q<=x_i;xs_q<=xscale_i;w_q<=weight_i;ws_q<=wscale_i;
    first_q<=first32_i;last32_q<=last32_i;last_q<=last_i;lane_q<=0;state<=PICK;
   end
   PICK:state<=mask_q[lane_q] ? MR : NEXT;
   MR:if(fr)state<=MW;
   MW:if(rv)begin product_q<=res;state<=AR;end
   AR:if(fr)state<=AW;
   AW:if(rv)begin
    if(quant_q)begin raw_q[row]<=res;state<=last32_q ? XR : NEXT;end
    else begin total_q[row]<=res;state<=NEXT;end
   end
   XR:if(fr)state<=XW;
   XW:if(rv)begin scaled_q<=res;state<=WR;end
   WR:if(fr)state<=WW;
   WW:if(rv)begin scaled_q<=res;state<=TR;end
   TR:if(fr)state<=TW;
   TW:if(rv)begin
`ifdef MUT_DENSE_EARLY
    total_q[row]<={bf16(res),16'b0};
`else
    total_q[row]<=res;
`endif
    state<=NEXT;end
   NEXT:if(lane_q!=3)begin lane_q<=lane_q+1'b1;state<=PICK;end
    else state<=last_q ? RESULT : OP;
   RESULT:if(result_ready_i)state<=IDLE;
   default:state<=IDLE;
  endcase
 end
endmodule
