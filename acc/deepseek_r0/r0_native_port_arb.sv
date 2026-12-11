// E70: exclusive tile native port arbiter; one word including held client response.
module r0_native_port_arb (
  input logic clk_i,rst_ni,
  input logic dma_allow_i,decoder_allow_i,consumer_allow_i,
  input logic [31:0] generation_i,
  input logic [4:0] d_req_valid_i,
  output logic [4:0] d_req_ready_o,
  input logic [10:0] d_word_i,
  input logic d_write_i,
  input logic [31:0] d_wdata_i,
  input logic [3:0] d_be_i,
  output logic [4:0] d_rsp_valid_o,
  input logic [4:0] d_rsp_ready_i,
  output logic [4:0][31:0] d_rdata_o,
  output logic [4:0] d_error_o,
  input logic x_req_valid_i,c_req_valid_i,
  output logic x_req_ready_o,c_req_ready_o,
  input logic [31:0] x_generation_i,c_generation_i,
  input logic [2:0] x_bank_i,c_bank_i,
  input logic [10:0] x_word_i,c_word_i,
  input logic x_write_i,c_write_i,
  input logic [31:0] x_wdata_i,c_wdata_i,
  input logic [3:0] x_be_i,c_be_i,
  output logic x_rsp_valid_o,c_rsp_valid_o,
  input logic x_rsp_ready_i,c_rsp_ready_i,
  output logic [31:0] x_rdata_o,c_rdata_o,
  output logic x_error_o,c_error_o,
  output logic quiet_o,busy_o,native_error_o,protocol_fault_o,
  output logic [4:0] n_req_valid_o,
  input logic [4:0] n_req_ready_i,
  output logic [10:0] n_word_o,
  output logic n_write_o,
  output logic [31:0] n_wdata_o,
  output logic [3:0] n_be_o,
  input logic [4:0] n_rsp_valid_i,
  output logic [4:0] n_rsp_ready_o,
  input logic [4:0][31:0] n_rdata_i,
  input logic [4:0] n_error_i
);
  typedef enum logic [2:0] {IDLE,ISSUE,WAIT_R,RESPONSE,FAULT} state_t;
  state_t state;
`ifdef MUT_CTRL_TOKEN
  localparam logic ignore_token=1;
`else
  localparam logic ignore_token=0;
`endif
  logic [1:0] owner_q;
  logic [2:0] bank_q,selected_bank;
  logic [31:0] data_q;
  logic error_q,fault_q,unsolicited;
  logic [4:0] expected_response;
`ifdef MUT_CTRL_PENDING
  assign busy_o=state!=IDLE && state!=RESPONSE;
`else
  assign busy_o=state!=IDLE;
`endif
`ifdef MUT_CTRL_PENDING
  assign quiet_o=(state==IDLE || state==RESPONSE)
`else
  assign quiet_o=state==IDLE
`endif
    && !(|d_req_valid_i) && !x_req_valid_i && !c_req_valid_i && !protocol_fault_o;
  always_comb begin
    selected_bank=7;
    for(int b=4;b>=0;b--) if(d_req_valid_i[b]) selected_bank=3'(b);
    d_req_ready_o=0;x_req_ready_o=0;c_req_ready_o=0;
    d_rsp_valid_o=0;d_rdata_o='0;d_error_o=0;
    x_rsp_valid_o=0;c_rsp_valid_o=0;
    x_rdata_o=data_q;c_rdata_o=data_q;x_error_o=error_q;c_error_o=error_q;
    n_req_valid_o=0;n_rsp_ready_o=0;expected_response=0;
    if(state==WAIT_R) begin n_rsp_ready_o[bank_q]=1;expected_response[bank_q]=1;end
`ifdef MUT_CTRL_NATIVE_FAULT
    unsolicited=0;
`else
    unsolicited=|(n_rsp_valid_i & ~expected_response);
`endif
    protocol_fault_o=fault_q || unsolicited;
    native_error_o=state==WAIT_R && n_rsp_valid_i[bank_q] && n_error_i[bank_q];
    if(!protocol_fault_o) begin
      if(state==IDLE) begin
        if(|d_req_valid_i) d_req_ready_o=5'b11111;
        else if(x_req_valid_i) x_req_ready_o=1;
        else c_req_ready_o=1;
      end
      if(state==ISSUE) n_req_valid_o[bank_q]=1;
      if(state==RESPONSE) case(owner_q)
        0: begin d_rsp_valid_o[bank_q]=1;d_rdata_o[bank_q]=data_q;d_error_o[bank_q]=error_q;end
        1: x_rsp_valid_o=1;
        default:c_rsp_valid_o=1;
      endcase
    end
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;owner_q<=0;bank_q<=0;data_q<=0;error_q<=0;fault_q<=0;
      n_word_o<=0;n_write_o<=0;n_wdata_o<=0;n_be_o<=0;
    end else if(unsolicited) begin state<=FAULT;fault_q<=1;end
    else case(state)
      IDLE: begin
        error_q<=0;
        if(|d_req_valid_i) begin
          owner_q<=0;bank_q<=selected_bank;n_word_o<=d_word_i;
          n_write_o<=d_write_i;n_wdata_o<=d_wdata_i;n_be_o<=d_be_i;
          if(!dma_allow_i || selected_bank>4 || (d_req_valid_i & (d_req_valid_i-1))!=0 || (selected_bank==4 && d_word_i>63)) begin error_q<=1;state<=RESPONSE;end
          else state<=ISSUE;
        end else if(x_req_valid_i) begin
          owner_q<=1;bank_q<=x_bank_i;n_word_o<=x_word_i;n_write_o<=x_write_i;n_wdata_o<=x_wdata_i;n_be_o<=x_be_i;
          if(!decoder_allow_i || (x_generation_i!=generation_i && !ignore_token) || x_bank_i>4 || (x_bank_i==4 && (x_word_i>63 || x_write_i))) begin error_q<=1;state<=RESPONSE;end
          else state<=ISSUE;
        end else if(c_req_valid_i) begin
          `ifdef MUT_CTRL_OWNER
          owner_q<=1;
`else
          owner_q<=2;
`endif
          bank_q<=c_bank_i;n_word_o<=c_word_i;n_write_o<=c_write_i;n_wdata_o<=c_wdata_i;n_be_o<=c_be_i;
          if(!consumer_allow_i || (c_generation_i!=generation_i && !ignore_token) || c_bank_i>4 || (c_bank_i==4 && c_word_i>63) ||
`ifdef MUT_CTRL_READONLY
            1'b0
`else
            c_write_i
`endif
          ) begin error_q<=1;state<=RESPONSE;end
          else state<=ISSUE;
        end
      end
      ISSUE: if(n_req_ready_i[bank_q]) state<=WAIT_R;
      WAIT_R: if(n_rsp_valid_i[bank_q]) begin data_q<=n_rdata_i[bank_q];error_q<=n_error_i[bank_q];state<=RESPONSE;end
`ifdef MUT_CTRL_HOLD
      RESPONSE: state<=IDLE;
`else
      RESPONSE: if((owner_q==0 && d_rsp_ready_i[bank_q]) || (owner_q==1 && x_rsp_ready_i) || (owner_q==2 && c_rsp_ready_i)) state<=IDLE;
`endif
      default:begin state<=FAULT;fault_q<=1;end
    endcase
  end
endmodule
