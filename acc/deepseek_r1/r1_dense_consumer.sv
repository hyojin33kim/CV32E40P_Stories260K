// Standalone native consumer: fmt0 FP8xFP8/shared32x32 scale,
// fmt1 BF16xBF16, fmt2 FP32xBF16 router (FP32 output).
// Local sideband contract, not the unsupported 192-byte MATRIX_JOB ABI.
module r1_dense_consumer (
 input logic clk_i,rst_ni,stop_i,
 output logic stop_ack_o,fault_o,protocol_fault_o,
 input logic start_valid_i,
 output logic start_ready_o,start_reject_o,
 input logic [1:0] format_i,
 input logic [4:0] rows_i,
 input logic [9:0] k_i,
 input logic final_i,
 input logic [31:0] job_i,epoch_i,generation_i,m_total_i,m_start_i,n_total_i,k_offset_i,
 input logic [16383:0] activation_i,
 input logic [127:0] activation_scale_i,
 input logic [511:0] partial_i,
 output logic req_valid_o,
 input logic req_ready_i,
 output logic [2:0] req_bank_o,
 output logic [10:0] req_word_o,
 input logic rsp_valid_i,
 output logic rsp_ready_o,
 input logic [31:0] rsp_data_i,
 input logic rsp_error_i,
 output logic result_valid_o,result_cancelled_o,
 input logic result_ready_i,result_discard_i,
 output logic [511:0] result_partial_o,
 output logic [255:0] result_bf16_o,
 output logic checkpoint_valid_o,
 output logic [3:0] state_o
);
 import r1_numeric_pkg::*;
 typedef enum logic [3:0]{IDLE,MSTART,SREQ,SWAIT,WREQ,WWAIT,OP,WAIT_RESULT,RESULT,DRAIN,HALT,FATAL} state_t;
 state_t state;
 logic [1:0] fmt_q;logic [4:0] rows_q;logic [9:0] k_q;
 logic final_q,cancel_q,fault_q,fatal_q,cp_valid_q;
 logic [16383:0] x_q;logic [127:0] sa_q,sw_q;
 logic [511:0] seed_q,result_q,cp_q;logic [255:0] bf_q,key_q,cp_key_q,key_in;
 logic [31:0] offset_q,n_q,generation_q,cp_next_q,cp_generation_q,word_q;
 logic [8:0] pos_q;logic [2:0] group_q;logic [1:0] scale_word_q;
 logic shape_ok,inputs_ok,bad_word,bad_scale,cancel_now;
 logic [3:0] groups,rowbase,mask;
 logic [127:0] weights,scales;logic [31:0] x,xs;
 logic ms_ready,mo_ready,mr_valid,mr_ready,mhalt;
 logic [511:0] mr_partial;logic [255:0] mr_bf;
 assign key_in={job_i,epoch_i,m_start_i,n_total_i,{27'b0,rows_i},{30'b0,format_i},m_total_i,32'b0};
 always_comb begin
  inputs_ok=1;
  for(int j=0;j<512;j++)if(32'(j)<32'(k_i))begin
   case(format_i)
    0:if(activation_i[j*8+:7]==127)inputs_ok=0;
    1:if(activation_i[j*16+7+:8]==255)inputs_ok=0;
    2:if(!finite32(activation_i[j*32+:32]))inputs_ok=0;
    default:inputs_ok=0;
   endcase
  end
  if(format_i==0)for(int g=0;g<16;g++)if(32'(g)<(32'(k_i)>>5)&&activation_scale_i[g*8+:8]==255)inputs_ok=0;
 end
 assign shape_ok=format_i<=2 && rows_i!=0 && rows_i<=16 && k_i!=0 && k_i<=512 && k_i[4:0]==0 &&
  job_i!=0 && epoch_i!=0 && generation_i!=0 && m_total_i!=0 && m_total_i<=129280 && m_start_i<m_total_i && m_start_i[3:0]==0 &&
  32'(rows_i)==(m_total_i-m_start_i<16 ? m_total_i-m_start_i : 32'd16) &&
  n_total_i!=0 && n_total_i<=20480 && n_total_i[4:0]==0 && k_offset_i[8:0]==0 && k_offset_i<n_total_i &&
  32'(k_i)==(n_total_i-k_offset_i<512 ? n_total_i-k_offset_i : 32'd512) &&
  final_i==(k_offset_i+32'(k_i)==n_total_i) && inputs_ok &&
  (k_offset_i==0 ? !cp_valid_q&&partial_i==0 : cp_valid_q&&key_in==cp_key_q&&k_offset_i==cp_next_q&&generation_i>cp_generation_q&&
`ifdef MUT_DENSE_LINEAGE
   1'b1);
`else
   partial_i==cp_q);
`endif
 assign cancel_now=cancel_q||stop_i||fault_q||fatal_q;
 assign start_ready_o=state==IDLE&&!cancel_now&&shape_ok;
 assign start_reject_o=state==IDLE&&start_valid_i&&!stop_i&&!shape_ok;
`ifdef MUT_DENSE_DRAIN
 assign req_valid_o=(state==SREQ||state==WREQ)&&!cancel_now;
`else
 assign req_valid_o=state==SREQ||state==WREQ;
`endif
 assign req_bank_o=state==SREQ ? 3'd4 : {1'b0,group_q[1:0]};
`ifdef MUT_DENSE_BANK
 assign req_word_o=state==SREQ ? {9'b0,scale_word_q} : {2'b0,pos_q};
`else
 assign req_word_o=state==SREQ ? {9'b0,scale_word_q} : {2'b0,pos_q}+(fmt_q!=0&&group_q[2] ? 11'd512 : 11'b0);
`endif
 assign rsp_ready_o=state==SWAIT||state==WWAIT;
 assign fault_o=fault_q;assign protocol_fault_o=fatal_q;
 assign result_valid_o=state==RESULT;
 assign result_cancelled_o=cancel_now;
 assign result_partial_o=result_q;assign result_bf16_o=bf_q;
 assign checkpoint_valid_o=cp_valid_q&&state==IDLE&&!cancel_now;
 assign stop_ack_o=state==HALT&&!fatal_q&&mhalt;
 assign state_o=state;
 always_comb begin
  groups=fmt_q==0 ? 4'((32'(rows_q)+3)>>2) : 4'((32'(rows_q)+1)>>1);
  rowbase=fmt_q==0 ? {group_q[1:0],2'b0} : {group_q,1'b0};
  mask=0;weights=0;scales=0;bad_word=0;bad_scale=0;
  for(int l=0;l<4;l++)begin
   if(32'(rowbase)+32'(l)<32'(rows_q) && (fmt_q==0||l<2))begin
    mask[l]=1;
    if(fmt_q==0)begin
     weights[l*32+:32]=e4m3(word_q[l*8+:8]);
`ifdef MUT_DENSE_SCALE
     scales[l*32+:32]=32'h3f800000;
`else
     scales[l*32+:32]=e8m0(sw_q[(pos_q>>5)*8+:8]);
`endif
     if(rsp_data_i[l*8+:7]==127)bad_word=1;
    end else if(l<2)begin
`ifdef MUT_DENSE_BF16
     weights[l*32+:32]={16'b0,word_q[l*16+:16]};
`else
     weights[l*32+:32]={word_q[l*16+:16],16'b0};
`endif
     if(rsp_data_i[l*16+7+:8]==255)bad_word=1;
    end
   end
  end
  for(int l=0;l<4;l++)if(32'(scale_word_q)*4+32'(l)<(32'(k_q)>>5)&&rsp_data_i[l*8+:8]==255)bad_scale=1;
  x=fmt_q==0 ? e4m3(x_q[pos_q*8+:8]) : fmt_q==1 ? {x_q[pos_q*16+:16],16'b0} : x_q[pos_q*32+:32];
`ifdef MUT_DENSE_ROUTER
  if(fmt_q==2)x={bf16(x),16'b0};
`endif
  xs=e8m0(sa_q[(pos_q>>5)*8+:8]);
 end
 r1_dense_math math(
  .clk_i,.rst_ni,.stop_i(cancel_now),.start_valid_i(state==MSTART),.start_ready_o(ms_ready),
  .quantized_i(fmt_q==0),.bf16_output_i(fmt_q!=2),.final_i(final_q),.rows_i(rows_q),.partial_i(seed_q),
  .op_valid_i(state==OP),.op_ready_o(mo_ready),.row_i(rowbase),.mask_i(mask),.x_i(x),.xscale_i(xs),
  .weight_i(weights),.wscale_i(scales),.first32_i(pos_q[4:0]==0),.last32_i(pos_q[4:0]==31),
  .last_i({1'b0,pos_q}+10'd1==k_q && {1'b0,group_q}+4'd1==groups),
  .result_valid_o(mr_valid),.result_ready_i(mr_ready),.partial_o(mr_partial),.bf16_o(mr_bf),.halted_o(mhalt));
 assign mr_ready=state==WAIT_RESULT||cancel_now;
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)begin
   state<=IDLE;fmt_q<=0;rows_q<=0;k_q<=0;final_q<=0;cancel_q<=0;fault_q<=0;fatal_q<=0;cp_valid_q<=0;
   x_q<=0;sa_q<=0;sw_q<=0;seed_q<=0;result_q<=0;cp_q<=0;bf_q<=0;key_q<=0;cp_key_q<=0;
   offset_q<=0;n_q<=0;generation_q<=0;cp_next_q<=0;cp_generation_q<=0;word_q<=0;pos_q<=0;group_q<=0;scale_word_q<=0;
  end else begin
   if(stop_i)begin cancel_q<=1;cp_valid_q<=0;end
   if(rsp_valid_i && state!=SWAIT && state!=WWAIT)begin fatal_q<=1;state<=FATAL;cp_valid_q<=0;end
   else case(state)
    IDLE:if(cancel_now)state<=DRAIN;else if(start_valid_i&&start_ready_o)begin
     fmt_q<=format_i;rows_q<=rows_i;k_q<=k_i;final_q<=final_i;x_q<=activation_i;sa_q<=activation_scale_i;seed_q<=partial_i;
     key_q<=key_in;offset_q<=k_offset_i;n_q<=n_total_i;generation_q<=generation_i;
     pos_q<=0;group_q<=0;scale_word_q<=0;sw_q<=0;state<=MSTART;
    end
    MSTART:if(ms_ready)state<=cancel_now ? DRAIN : fmt_q==0 ? SREQ : WREQ;
    SREQ:if(req_ready_i)state<=SWAIT;
    SWAIT:if(rsp_valid_i)begin
     if(cancel_now)state<=DRAIN;
     else if(rsp_error_i||bad_scale)begin fault_q<=1;cp_valid_q<=0;state<=DRAIN;end
     else begin
      sw_q[scale_word_q*32+:32]<=rsp_data_i;
      if(32'(scale_word_q)+1<((32'(k_q)/32+3)/4))begin scale_word_q<=scale_word_q+1'b1;state<=SREQ;end
      else state<=WREQ;
     end
    end
    WREQ:if(req_ready_i)state<=WWAIT;
    WWAIT:if(rsp_valid_i)begin
     if(cancel_now)state<=DRAIN;
     else if(rsp_error_i||bad_word)begin fault_q<=1;cp_valid_q<=0;state<=DRAIN;end
     else begin word_q<=rsp_data_i;state<=OP;end
    end
    OP:if(mo_ready)begin
     if(cancel_now)state<=DRAIN;
     else if({1'b0,group_q}+4'd1<groups)begin group_q<=group_q+1'b1;state<=WREQ;end
     else if({1'b0,pos_q}+10'd1<k_q)begin group_q<=0;pos_q<=pos_q+1'b1;state<=WREQ;end
     else state<=WAIT_RESULT;
    end
    WAIT_RESULT:if(cancel_now)state<=DRAIN;else if(mr_valid)begin result_q<=mr_partial;bf_q<=mr_bf;state<=RESULT;end
`ifdef MUT_DENSE_HOLD
    RESULT:if(1'b1)begin
`else
    RESULT:if(result_ready_i)begin
`endif
     if(cancel_now||result_discard_i)begin
      cp_valid_q<=0;
      if(cancel_now&&!result_discard_i)begin fatal_q<=1;state<=FATAL;end
      else state<=DRAIN;
     end else begin
      cp_valid_q<=!final_q;cp_q<=result_q;cp_key_q<=key_q;cp_next_q<=offset_q+32'(k_q);cp_generation_q<=generation_q;state<=IDLE;
     end
    end
    DRAIN:if(mhalt)begin cp_valid_q<=0;state<=HALT;end
    HALT:if(!stop_i)begin cancel_q<=0;fault_q<=0;state<=IDLE;end
    FATAL:;
    default:state<=FATAL;
   endcase
  end
 end
endmodule
