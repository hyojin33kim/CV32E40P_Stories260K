// E71: in-place compact E2M1 -> E4M3, reverse packed-word traversal.
// Scale is never accessed. One native request/response at a time.
module r0_fp4_decoder (
  input logic clk_i,rst_ni,stop_i,
  input logic start_valid_i,
  output logic start_ready_o,
  input logic [9:0] valid_k_i,
  input logic [31:0] generation_i,
  output logic req_valid_o,
  input logic req_ready_i,
  output logic [31:0] req_generation_o,
  output logic [2:0] req_bank_o,
  output logic [10:0] req_word_o,
  output logic req_write_o,
  output logic [31:0] req_wdata_o,
  output logic [3:0] req_be_o,
  input logic rsp_valid_i,
  output logic rsp_ready_o,
  input logic [31:0] rsp_rdata_i,
  input logic rsp_error_i,
  output logic done_valid_o,
  input logic done_ready_i,
  output logic done_error_o,
  output logic [31:0] done_generation_o,
  output logic halted_o
);
  typedef enum logic [3:0] {IDLE,RREQ,RWAIT,LREQ,LWAIT,HREQ,HWAIT,DONE} state_t;
  state_t state;
  logic [7:0] word_q,last_q;
  logic [1:0] bank_q;
  logic [31:0] packed_q,generation_q;
  logic abort_q,error_q;
  logic [31:0] low_data,high_data;
  logic response_error;
`ifdef MUT_DEC_ERROR
  assign response_error=0;
`else
  assign response_error=rsp_error_i;
`endif
  function automatic logic [7:0] expand(input logic [3:0] code);
    logic [7:0] magnitude;
    case(code[2:0])
      0:magnitude=8'h00; 1:magnitude=8'h30;
      2:magnitude=8'h38; 3:magnitude=8'h3c;
      4:magnitude=8'h40; 5:magnitude=8'h44;
      6:magnitude=8'h48; default:magnitude=8'h4c;
    endcase
`ifdef MUT_DEC_SIGN
    return magnitude;
`else
    return magnitude | {code[3],7'b0};
`endif
  endfunction
  always_comb begin
    low_data=0;high_data=0;
    for(int j=0;j<4;j++) begin
`ifdef MUT_DEC_NIBBLE
      low_data[j*8+:8]=expand(packed_q[(3-j)*4+:4]);
`else
      low_data[j*8+:8]=expand(packed_q[j*4+:4]);
`endif
      high_data[j*8+:8]=expand(packed_q[(j+4)*4+:4]);
    end
  end
  assign start_ready_o=state==IDLE && !stop_i;
  assign halted_o=state==IDLE;
`ifdef MUT_DEC_STOP_VALID
  assign req_valid_o=(state==RREQ || state==LREQ || state==HREQ) && !stop_i;
`else
  assign req_valid_o=state==RREQ || state==LREQ || state==HREQ;
`endif
  assign rsp_ready_o=state==RWAIT || state==LWAIT || state==HWAIT;
`ifdef MUT_DEC_GENERATION
  assign req_generation_o=generation_i;
`else
  assign req_generation_o=generation_q;
`endif
  assign done_generation_o=generation_q;
`ifdef MUT_DEC_SCALE
  assign req_bank_o={1'b1,bank_q};
`else
  assign req_bank_o={1'b0,bank_q};
`endif
  assign req_word_o=state==RREQ ? {3'b0,word_q} : {2'b0,word_q,1'b0}+(state==HREQ ? 11'd1 : 11'd0);
  assign req_write_o=state!=RREQ;
  assign req_wdata_o=state==HREQ ? high_data : low_data;
  assign req_be_o=4'hf;
`ifdef MUT_DEC_EARLY_DONE
  assign done_valid_o=(state==DONE || state==HWAIT) && !stop_i && !abort_q;
`else
  assign done_valid_o=state==DONE && !stop_i && !abort_q;
`endif
  assign done_error_o=error_q;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;word_q<=0;last_q<=0;bank_q<=0;packed_q<=0;generation_q<=0;abort_q<=0;error_q<=0;
    end else begin
      if(stop_i && state!=IDLE) abort_q<=1;
      case(state)
        IDLE: begin
          abort_q<=0;
          if(start_valid_i && start_ready_o) begin
            generation_q<=generation_i;bank_q<=0;
            // valid K is 32..512, in 32-element blocks; max packed words = 256.
            if(valid_k_i==0 || valid_k_i>512 ||
`ifdef MUT_DEC_SHAPE
              1'b0
`else
              valid_k_i[4:0]!=0
`endif
            ) begin error_q<=1;state<=DONE;end
            else begin
              error_q<=0;last_q<=8'((32'(valid_k_i)>>1)-1);
`ifdef MUT_DEC_FORWARD
              word_q<=0;
`else
              word_q<=8'((32'(valid_k_i)>>1)-1);
`endif
              state<=RREQ;
            end
          end
        end
        // Once offered, VALID/payload remain until accepted, even during stop.
        RREQ:if(req_ready_i) state<=RWAIT;
        LREQ:if(req_ready_i) state<=LWAIT;
        HREQ:if(req_ready_i) state<=HWAIT;
        RWAIT:if(rsp_valid_i) begin
          packed_q<=rsp_rdata_i;
          if(stop_i || abort_q) state<=IDLE;
          else if(response_error) begin error_q<=1;state<=DONE;end
          else state<=LREQ;
        end
        LWAIT:if(rsp_valid_i) begin
          if(stop_i || abort_q) state<=IDLE;
          else if(response_error) begin error_q<=1;state<=DONE;end
          else state<=HREQ;
        end
        HWAIT:if(rsp_valid_i) begin
          if(stop_i || abort_q) state<=IDLE;
          else if(response_error) begin error_q<=1;state<=DONE;end
          else begin
`ifdef MUT_DEC_FORWARD
            if(word_q!=last_q) begin word_q<=word_q+1;state<=RREQ;end
`else
            if(word_q!=0) begin word_q<=word_q-1;state<=RREQ;end
`endif
            else if(bank_q!=3) begin
              bank_q<=bank_q+1;
`ifdef MUT_DEC_FORWARD
              word_q<=0;
`else
              word_q<=last_q;
`endif
              state<=RREQ;
            end else state<=DONE;
          end
        end
`ifdef MUT_DEC_DONE_HOLD
        DONE:state<=IDLE;
`else
        DONE:if(stop_i || abort_q || done_ready_i) state<=IDLE;
`endif
        default:begin error_q<=1;state<=DONE;end
      endcase
    end
  end
endmodule
