// Per-head BF16 latent KV attention, E40 online64 order with actual fdlibm VFU
// exp/subexp and FP32 divide. Not GPU golden; scalar reduction/exp are candidates.
// Read-only gathered KV native vector interface; one request outstanding.
module attention_online64 (
 input logic clk_i,rst_ni,stop_i,
 output logic stop_ack_o,fault_o,protocol_fault_o,
 input logic start_valid_i,
 output logic start_ready_o,start_reject_o,
 input logic [31:0] job_i,epoch_i,
 input logic [9:0] dim_i,rows_i,count_i,
 input logic [8191:0] query_i,
 input logic [20479:0] indices_i,
 input logic [31:0] scale_i,sink_i,
 output logic kv_req_valid_o,
 input logic kv_req_ready_i,
 output logic [31:0] kv_row_o,
 input logic kv_rsp_valid_i,
 output logic kv_rsp_ready_o,
 input logic [8191:0] kv_i,
 input logic kv_error_i,
 output logic result_valid_o,result_cancelled_o,
 input logic result_ready_i,result_discard_i,
 output logic [8191:0] result_o,
 output logic [31:0] denominator_o,result_job_o,result_epoch_o,
 output logic [5:0] state_o
);
 import r1_numeric_pkg::*;
 typedef enum logic [5:0]{IDLE,GATHER,FETCH_REQ,FETCH_WAIT,QM,QMW,QA,QAW,QS,QSW,
  ALPHA,ALPHAW,PROB,PROBW,PSUM,PSUMW,DENM,DENMW,DENA,DENAW,
  ASCALE,ASCALEW,AVCHECK,AVM,AVMW,AVA,AVAW,TILE_END,SINK,SINKW,SADD,SADDW,
  DIVIDE,DIVIDEW,RESULT,DRAIN,HALT,FATAL} state_t;
 state_t state;
`ifdef MUT_ATT_TILE32
 localparam logic [5:0] TILE_LAST=31;
 localparam logic [9:0] TILE_STEP=32;
`else
 localparam logic [5:0] TILE_LAST=63;
 localparam logic [9:0] TILE_STEP=64;
`endif
`ifdef MUT_ATT_PROB
 logic [31:0] unrounded_q[64];
`endif
 logic [8191:0] query_q,output_q,kv_q[64];
 logic [20479:0] index_q;
 logic [31:0] acc_q[512],score_q[64];logic [15:0] prob_q[64];
 logic [63:0] valid_q;
 logic [31:0] scale_q,sink_q,mx_q,next_q,alpha_q,sum_q,psum_q,dot_q,temp_q,job_q,epoch_q;
 logic [9:0] dim_q,rows_q,count_q,base_q;
 logic [5:0] slot_q;logic [8:0] j_q;
 logic cancel_q,fault_q,fatal_q,shape_ok,inputs_ok,kv_bad,cancel_now;
 logic [10:0] global_slot;
 logic fv,fr,rv;logic [1:0] fop;logic [31:0] a,b,res;
 logic nl_start,nl_busy,nl_done;logic [2:0] nl_op;logic [31:0] nl_a,nl_b,nl_res;
 assign global_slot={1'b0,base_q}+{5'b0,slot_q};
 assign cancel_now=stop_i||cancel_q||fault_q||fatal_q;
 always_comb begin
  inputs_ok=1;kv_bad=0;
  for(int d=0;d<512;d++)begin
   if(32'(d)<32'(dim_i)&&query_i[d*16+7+:8]==255)inputs_ok=0;
   if(32'(d)<32'(dim_q)&&kv_i[d*16+7+:8]==255)kv_bad=1;
  end
  for(int r=0;r<640;r++)if(32'(r)<32'(count_i) &&
   indices_i[r*32+:32]!=32'hffffffff && indices_i[r*32+:32]>=32'(rows_i))inputs_ok=0;
 end
 assign shape_ok=job_i!=0&&epoch_i!=0&&dim_i!=0&&dim_i<=512&&rows_i!=0&&rows_i<=640&&count_i<=640&&
  finite32(scale_i)&&!scale_i[31]&&scale_i[30:0]!=0&&finite32(sink_i)&&inputs_ok;
 assign start_ready_o=state==IDLE&&!cancel_now&&shape_ok;
 assign start_reject_o=state==IDLE&&start_valid_i&&!stop_i&&!shape_ok;
 `ifdef MUT_ATT_DRAIN
 assign kv_req_valid_o=state==FETCH_REQ&&!cancel_now;
`else
 assign kv_req_valid_o=state==FETCH_REQ;
`endif
 assign kv_row_o=global_slot<640 ? index_q[global_slot*32+:32] : 32'b0;
 assign kv_rsp_ready_o=state==FETCH_WAIT;
 assign result_valid_o=state==RESULT;
 assign result_cancelled_o=cancel_now;
 assign result_o=output_q;assign denominator_o=sum_q;assign result_job_o=job_q;assign result_epoch_o=epoch_q;
 assign stop_ack_o=state==HALT&&!fatal_q&&!nl_busy;
 assign fault_o=fault_q;assign protocol_fault_o=fatal_q;assign state_o=state;
 always_comb begin
  fv=0;fop=0;a=0;b=0;
  case(state)
   QM:begin fv=1;a={query_q[j_q*16+:16],16'b0};b={kv_q[slot_q][j_q*16+:16],16'b0};end
   QA:begin fv=1;fop=1;a=dot_q;b=temp_q;end
   QS:begin fv=1;a=dot_q;
`ifdef MUT_ATT_SCALE
    b=32'h3f800000;
`else
    b=scale_q;
`endif
   end
   PSUM:begin fv=1;fop=1;a=psum_q;b=temp_q;end
   DENM:begin fv=1;a=sum_q;b=alpha_q;end
   DENA:begin fv=1;fop=1;a=temp_q;b=psum_q;end
   ASCALE:begin fv=1;a=acc_q[j_q];b=alpha_q;end
   AVM:begin fv=1;
`ifdef MUT_ATT_PROB
    a=unrounded_q[slot_q];
`else
    a={prob_q[slot_q],16'b0};
`endif
    b={kv_q[slot_q][j_q*16+:16],16'b0};end
   AVA:begin fv=1;fop=1;a=acc_q[j_q];b=temp_q;end
   SADD:begin fv=1;fop=1;a=sum_q;
`ifdef MUT_ATT_SINK
    b=0;
`else
    b=temp_q;
`endif
   end
   default:;
  endcase
  nl_start=0;nl_op=1;nl_a=0;nl_b=0;
  case(state)
   ALPHA:begin nl_start=!nl_busy&&!cancel_now;nl_a=mx_q;nl_b=next_q;end
   PROB:begin nl_start=!nl_busy&&!cancel_now;nl_a=score_q[slot_q];nl_b=next_q;end
   SINK:begin nl_start=!nl_busy&&!cancel_now;nl_a=sink_q;nl_b=mx_q;end
   DIVIDE:begin nl_start=!nl_busy&&!cancel_now;nl_op=3;nl_a=acc_q[j_q];nl_b=sum_q;end
   default:;
  endcase
 end
 r1_fp32_unit arithmetic(.clk_i,.rst_ni,.flush_i(cancel_now),.valid_i(fv),.ready_o(fr),.op_i(fop),.a_i(a),.b_i(b),.valid_o(rv),.result_o(res));
 // Cancellation drains this private lane instead of resetting a global FPU.
 vfu_lane #(.FPU_LAT(2)) nonlinear(.clk_i,.rst_ni,.start_i(nl_start),.op_i(nl_op),.a_i(nl_a),.b_i(nl_b),.busy_o(nl_busy),.done_o(nl_done),.res_o(nl_res));
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)begin
   state<=IDLE;query_q<=0;output_q<=0;index_q<=0;valid_q<=0;
   scale_q<=0;sink_q<=0;mx_q<=0;next_q<=0;alpha_q<=0;sum_q<=0;psum_q<=0;dot_q<=0;temp_q<=0;job_q<=0;epoch_q<=0;
   dim_q<=0;rows_q<=0;count_q<=0;base_q<=0;slot_q<=0;j_q<=0;cancel_q<=0;fault_q<=0;fatal_q<=0;
   for(int d=0;d<512;d++)acc_q[d]<=0;
   for(int r=0;r<64;r++)begin score_q[r]<=0;prob_q[r]<=0;end
  end else begin
   if(stop_i)cancel_q<=1;
   if(kv_rsp_valid_i&&state!=FETCH_WAIT)begin fatal_q<=1;state<=FATAL;end
   else if(cancel_now&&state!=FETCH_REQ&&state!=FETCH_WAIT&&state!=RESULT&&state!=DRAIN&&state!=HALT&&state!=FATAL)state<=DRAIN;
   else case(state)
    IDLE:if(start_valid_i&&start_ready_o)begin
     query_q<=query_i;index_q<=indices_i;scale_q<=scale_i;sink_q<=sink_i;job_q<=job_i;epoch_q<=epoch_i;
     dim_q<=dim_i;rows_q<=rows_i;count_q<=count_i;base_q<=0;slot_q<=0;j_q<=0;
     mx_q<=32'hf149f2ca;next_q<=32'hf149f2ca;sum_q<=0;valid_q<=0;output_q<=0;
     for(int d=0;d<512;d++)acc_q[d]<=0;
     state<=count_i==0 ? SINK : GATHER;
    end
    GATHER:begin
`ifdef MUT_ATT_MASK
     if(global_slot>={1'b0,count_q})begin
`else
     if(global_slot>={1'b0,count_q} || index_q[global_slot*32+:32]==32'hffffffff)begin
`endif
      valid_q[slot_q]<=0;score_q[slot_q]<=32'hff800000;
      if(slot_q==TILE_LAST)state<=ALPHA;else begin slot_q<=slot_q+1'b1;state<=GATHER;end
     end else begin valid_q[slot_q]<=1;state<=FETCH_REQ;end
    end
    FETCH_REQ:if(kv_req_ready_i)state<=FETCH_WAIT;
    FETCH_WAIT:if(kv_rsp_valid_i)begin
     if(cancel_now)state<=DRAIN;
     else if(kv_error_i||kv_bad)begin fault_q<=1;state<=DRAIN;end
     else begin kv_q[slot_q]<=kv_i;j_q<=0;dot_q<=0;state<=QM;end
    end
    QM:if(fr)state<=QMW;
    QMW:if(rv)begin temp_q<=res;state<=QA;end
    QA:if(fr)state<=QAW;
    QAW:if(rv)begin dot_q<=res;if({1'b0,j_q}+10'd1==dim_q)state<=QS;else begin j_q<=j_q+1'b1;state<=QM;end end
    QS:if(fr)state<=QSW;
    QSW:if(rv)begin
     if(!finite32(res))begin fault_q<=1;state<=DRAIN;end
     else begin score_q[slot_q]<=res;next_q<=max32(next_q,res);
      if(slot_q==TILE_LAST)state<=ALPHA;else begin slot_q<=slot_q+1'b1;state<=GATHER;end
     end
    end
    ALPHA:if(nl_start)state<=ALPHAW;
    ALPHAW:if(nl_done)begin
`ifdef MUT_ATT_ALPHA
     alpha_q<=32'h3f800000;
`else
     alpha_q<=nl_res;
`endif
     psum_q<=0;slot_q<=0;state<=PROB;end
    PROB:if(nl_start)state<=PROBW;
    PROBW:if(nl_done)begin prob_q[slot_q]<=bf16(nl_res);temp_q<=nl_res;
`ifdef MUT_ATT_PROB
     unrounded_q[slot_q]<=nl_res;
`endif
     state<=PSUM;end
    PSUM:if(fr)state<=PSUMW;
    PSUMW:if(rv)begin psum_q<=res;if(slot_q==TILE_LAST)state<=DENM;else begin slot_q<=slot_q+1'b1;state<=PROB;end end
    DENM:if(fr)state<=DENMW;
    DENMW:if(rv)begin temp_q<=res;state<=DENA;end
    DENA:if(fr)state<=DENAW;
    DENAW:if(rv)begin
`ifdef MUT_ATT_DEN_BF16
     sum_q<={bf16(res),16'b0};
`else
     sum_q<=res;
`endif
     j_q<=0;state<=ASCALE;end
    ASCALE:if(fr)state<=ASCALEW;
    ASCALEW:if(rv)begin acc_q[j_q]<=res;if({1'b0,j_q}+10'd1==dim_q)begin slot_q<=0;j_q<=0;state<=AVCHECK;end else begin j_q<=j_q+1'b1;state<=ASCALE;end end
    AVCHECK:if(valid_q[slot_q])state<=AVM;else if(slot_q==TILE_LAST)state<=TILE_END;else begin slot_q<=slot_q+1'b1;j_q<=0;end
    AVM:if(fr)state<=AVMW;
    AVMW:if(rv)begin temp_q<=res;state<=AVA;end
    AVA:if(fr)state<=AVAW;
    AVAW:if(rv)begin acc_q[j_q]<=res;
     if({1'b0,j_q}+10'd1==dim_q)begin j_q<=0;if(slot_q==TILE_LAST)state<=TILE_END;else begin slot_q<=slot_q+1'b1;state<=AVCHECK;end end
     else begin j_q<=j_q+1'b1;state<=AVM;end
    end
    TILE_END:begin
     mx_q<=next_q;
     if({1'b0,base_q}+{1'b0,TILE_STEP}<{1'b0,count_q})begin base_q<=base_q+TILE_STEP;slot_q<=0;valid_q<=0;state<=GATHER;end
     else state<=SINK;
    end
    SINK:if(nl_start)state<=SINKW;
    SINKW:if(nl_done)begin temp_q<=nl_res;state<=SADD;end
    SADD:if(fr)state<=SADDW;
    SADDW:if(rv)begin sum_q<=res;j_q<=0;state<=DIVIDE;end
    DIVIDE:if(nl_start)state<=DIVIDEW;
    DIVIDEW:if(nl_done)begin output_q[j_q*16+:16]<=bf16(nl_res);
     if({1'b0,j_q}+10'd1==dim_q)state<=RESULT;else begin j_q<=j_q+1'b1;state<=DIVIDE;end
    end
    `ifdef MUT_ATT_HOLD
    RESULT:if(1'b1)begin
`else
    RESULT:if(result_ready_i)begin
`endif
     if(cancel_now||result_discard_i)begin
      if(cancel_now&&!result_discard_i)begin fatal_q<=1;state<=FATAL;end else state<=DRAIN;
     end else state<=IDLE;
    end
    DRAIN:if(!nl_busy)state<=HALT;
    HALT:if(!stop_i)begin cancel_q<=0;fault_q<=0;state<=IDLE;end
    FATAL:;
    default:state<=FATAL;
   endcase
  end
 end
endmodule
