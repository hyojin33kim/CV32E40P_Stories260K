// E69: standalone single-transaction E50 AXI subset -> 5 single-port SRAMs.
// Same clock only. Hard reset is legal ONLY behind external bus/native isolation.
module r0_native_bank_bridge (
  input logic clk_i,rst_ni,
  input logic dma_permit_i,stop_i,master_quiet_i,decoder_quiet_i,consumer_quiet_i,
  output logic quiet_o,stop_ack_o,protocol_fault_o,
  input logic [63:0] s_awaddr_i,s_araddr_i,
  input logic [7:0] s_awlen_i,s_arlen_i,
  input logic [2:0] s_awsize_i,s_arsize_i,
  input logic [1:0] s_awburst_i,s_arburst_i,
  input logic [3:0] s_awid_i,s_arid_i,
  input logic s_awvalid_i,s_arvalid_i,
  output logic s_awready_o,s_arready_o,
  input logic [127:0] s_wdata_i,
  input logic [15:0] s_wstrb_i,
  input logic s_wlast_i,s_wvalid_i,
  output logic s_wready_o,
  output logic [1:0] s_bresp_o,s_rresp_o,
  output logic [3:0] s_bid_o,s_rid_o,
  output logic s_bvalid_o,s_rvalid_o,s_rlast_o,
  input logic s_bready_i,s_rready_i,
  output logic [127:0] s_rdata_o,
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
  typedef enum logic [3:0] {IDLE,WBEAT,PREP,NREQ,NRSP,NEXT,BRESP,RRESP,FAULT} state_t;
  state_t state;
  logic write_q,fault_q;
  logic [63:0] addr_q;
  logic [2:0] size_q,bank_q,word_q;
  logic [7:0] len_q,beat_q;
  logic [1:0] resp_q;
  logic [127:0] wdata_q,rdata_q;
  logic [15:0] strb_q,legal,mask;
  logic [3:0] be;
  logic live_fault,unexpected;
  function automatic logic geometry(input logic [63:0] a,input logic [2:0] sz,
    input logic [7:0] ln,input logic [1:0] burst,input logic [3:0] id);
    logic [64:0] finish;
    logic [12:0] amount;
    amount=(13'(ln)+1)<<sz;
    finish={1'b0,a}+65'(amount);
    return sz<=4 && ln<16 && burst==1 && id==0 &&
      (a & ((64'd1<<sz)-1))==0 &&
      !(finish[64] && |finish[63:0]) && 13'(a[11:0])+amount<=4096;
  endfunction
  function automatic logic [2:0] window(input logic [63:0] a,input logic [2:0] sz,input logic [7:0] ln);
    logic [64:0] finish,base;
    logic [2:0] result;
    finish={1'b0,a}+((65'(ln)+1)<<sz);result=7;
    for(int b=0;b<5;b++) begin
      base=65'h400000000+65'(b==4 ? 5 : b)*65536;
`ifdef MUT_NATIVE_ADDR32
      if(a[31:0]>=base[31:0] && finish[31:0]<=base[31:0]+(b==4 ? 256 : 8192)) result=3'(b);
`else
      if({1'b0,a}>=base && finish<=base+(b==4 ? 256 : 8192)) result=3'(b);
`endif
    end
    return result;
  endfunction
  always_comb begin
    legal=16'(((32'd1<<(1<<size_q))-1)<<addr_q[3:0]);
    mask=write_q ? strb_q : legal;
    be=0;
    if(word_q<4) be=4'(mask>>(4*word_q));
    n_req_valid_o=0;n_rsp_ready_o=0;
    if(state==NREQ && !fault_q) n_req_valid_o[bank_q]=1;
    if(state==NRSP && !fault_q) n_rsp_ready_o[bank_q]=1;
    n_word_o={addr_q[12:4],2'b00}+11'(word_q);
    n_write_o=write_q;n_wdata_o=32'(wdata_q>>(32*word_q));n_be_o=be;
`ifdef MUT_NATIVE_BE
    n_be_o=15;
`endif
    // An unsolicited/wrong-endpoint native response requires external isolation.
    unexpected=|(n_rsp_valid_i & ~n_rsp_ready_o);
    live_fault=unexpected || (state==IDLE && stop_i && master_quiet_i && (s_awvalid_i || s_arvalid_i || s_wvalid_i));
    protocol_fault_o=fault_q || live_fault;
`ifdef MUT_NATIVE_QUIET
    quiet_o=state==IDLE && !protocol_fault_o;
`else
    // Publish/lease release must also see an offered address/data in this cycle.
    quiet_o=state==IDLE && !protocol_fault_o && !(s_awvalid_i || s_arvalid_i || s_wvalid_i);
`endif
`ifdef MUT_NATIVE_ACK
    stop_ack_o=stop_i && master_quiet_i;
`else
    stop_ack_o=stop_i && master_quiet_i && decoder_quiet_i && consumer_quiet_i && quiet_o &&
      !(s_awvalid_i || s_arvalid_i || s_wvalid_i);
`endif
    s_awready_o=state==IDLE && !protocol_fault_o && !(stop_i && master_quiet_i);
    s_arready_o=s_awready_o && !s_awvalid_i;
    s_wready_o=state==WBEAT && !protocol_fault_o;
    s_bvalid_o=state==BRESP && !protocol_fault_o;
`ifdef MUT_NATIVE_EARLY_B
    s_bvalid_o=(state==BRESP || (state==NREQ && write_q && beat_q==len_q)) && !protocol_fault_o;
`endif
    s_rvalid_o=state==RRESP && !protocol_fault_o;
    s_bresp_o=resp_q;s_rresp_o=resp_q;s_bid_o=0;s_rid_o=0;
    s_rdata_o=rdata_q;s_rlast_o=beat_q==len_q;
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;fault_q<=0;addr_q<=0;size_q<=0;bank_q<=0;word_q<=0;
      len_q<=0;beat_q<=0;resp_q<=0;write_q<=0;wdata_q<=0;rdata_q<=0;strb_q<=0;
    end else if(live_fault) begin state<=FAULT;fault_q<=1;end
    else case(state)
      IDLE: if(s_awvalid_i || s_arvalid_i) begin
        write_q<=s_awvalid_i;beat_q<=0;word_q<=0;rdata_q<=0;
        if(s_awvalid_i) begin
          if(!geometry(s_awaddr_i,s_awsize_i,s_awlen_i,s_awburst_i,s_awid_i)) begin state<=FAULT;fault_q<=1;end
          else begin
            addr_q<=s_awaddr_i;size_q<=s_awsize_i;len_q<=s_awlen_i;
            bank_q<=window(s_awaddr_i,s_awsize_i,s_awlen_i);
            resp_q<=window(s_awaddr_i,s_awsize_i,s_awlen_i)==7 ? 3 : !dma_permit_i ? 2 : 0;
            state<=WBEAT;
          end
        end else begin
          if(!geometry(s_araddr_i,s_arsize_i,s_arlen_i,s_arburst_i,s_arid_i)) begin state<=FAULT;fault_q<=1;end
          else begin
            addr_q<=s_araddr_i;size_q<=s_arsize_i;len_q<=s_arlen_i;
            bank_q<=window(s_araddr_i,s_arsize_i,s_arlen_i);
            resp_q<=window(s_araddr_i,s_arsize_i,s_arlen_i)==7 ? 3 : !dma_permit_i ? 2 : 0;
            state<=PREP;
          end
        end
      end
      WBEAT: if(s_wvalid_i && s_wready_o) begin
        if(s_wlast_i!=(beat_q==len_q) || (s_wstrb_i & ~legal)!=0) begin state<=FAULT;fault_q<=1;end
        else begin wdata_q<=s_wdata_i;strb_q<=s_wstrb_i;word_q<=0;state<=PREP;end
      end
      PREP: if(resp_q!=0 || word_q==4) state<=NEXT;
        else if(be==0) word_q<=word_q+1;
        else state<=NREQ;
      NREQ: if(n_req_valid_o[bank_q] && n_req_ready_i[bank_q]) state<=NRSP;
      NRSP: if(n_rsp_valid_i[bank_q] && n_rsp_ready_o[bank_q]) begin
        if(n_error_i[bank_q]) begin
`ifndef MUT_NATIVE_ERROR
          resp_q<=2;
`endif
          state<=NEXT;
        end else begin
          if(!write_q) begin
`ifdef MUT_NATIVE_LANE
            rdata_q[31:0]<=n_rdata_i[bank_q];
`else
            rdata_q[32*word_q+:32]<=n_rdata_i[bank_q];
`endif
          end
          word_q<=word_q+1;state<=PREP;
        end
      end
      NEXT: if(write_q) begin
        if(beat_q==len_q) state<=BRESP;
        else begin beat_q<=beat_q+1;addr_q<=addr_q+(64'd1<<size_q);state<=WBEAT;end
      end else state<=RRESP;
      BRESP: if(s_bready_i) state<=IDLE;
      RRESP: if(s_rready_i) begin
        if(beat_q==len_q) state<=IDLE;
        else begin beat_q<=beat_q+1;addr_q<=addr_q+(64'd1<<size_q);word_q<=0;rdata_q<=0;state<=PREP;end
      end
      default: begin state<=FAULT;fault_q<=1;end
    endcase
  end
endmodule
