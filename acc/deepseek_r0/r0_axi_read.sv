module r0_axi_read (
  input logic clk_i,rst_ni,isolate_i,
  input logic start_i,output logic ready_o,
  input logic [63:0] address_i,
  input logic [2:0] size_i,
  input logic [7:0] len_i,
  input logic [8:0] offset_i,
  output logic busy_o,done_o,error_o,protocol_fault_o,
  output logic put_o,
  output logic [127:0] put_data_o,
  output logic [8:0] put_offset_o,
  output logic [3:0] put_lane_o,
  output logic [4:0] put_width_o,
  output logic [63:0] m_araddr_o,
  output logic [2:0] m_arsize_o,
  output logic [7:0] m_arlen_o,
  output logic m_arvalid_o,input logic m_arready_i,
  input logic [127:0] m_rdata_i,
  input logic [1:0] m_rresp_i,
  input logic [3:0] m_rid_i,
  input logic m_rlast_i,m_rvalid_i,
  output logic m_rready_o
);
  typedef enum logic [1:0] {IDLE,ADDR,DATA,FAULT} state_t;
  state_t state;
  logic [8:0] offset_q;
  logic [4:0] count_q,index_q;
  logic response_bad;
  assign ready_o=state==IDLE && !protocol_fault_o;
  assign busy_o=state!=IDLE || protocol_fault_o;
  assign m_arvalid_o=state==ADDR;
  assign m_rready_o=state==DATA || state==FAULT;
  assign put_width_o=5'd1<<m_arsize_o;
  assign put_lane_o=4'(m_araddr_o+64'(index_q)*(64'd1<<m_arsize_o));
  assign put_offset_o=offset_q+(9'(index_q)<<m_arsize_o);
  assign put_data_o=m_rdata_i;
`ifdef MUT_AXI_LAST
  assign response_bad=m_rid_i!=0;
`else
  assign response_bad=m_rid_i!=0 || m_rlast_i!=(index_q+1==count_q);
`endif
  assign put_o=state==DATA && m_rvalid_i && !response_bad && m_rresp_i==0 && !protocol_fault_o;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;m_araddr_o<=0;m_arsize_o<=0;m_arlen_o<=0;offset_q<=0;
      count_q<=0;index_q<=0;done_o<=0;error_o<=0;protocol_fault_o<=0;
    end else if(isolate_i) begin
      state<=IDLE;protocol_fault_o<=0;done_o<=0;error_o<=0;
    end else begin
      done_o<=0;
      if(m_rvalid_i && state!=DATA && state!=FAULT) begin
        protocol_fault_o<=1;
        if(state==IDLE) state<=FAULT;
      end
      case(state)
        IDLE: if(start_i && ready_o && !m_rvalid_i) begin

`ifdef MUT_AXI_ADDR32
          m_araddr_o<={32'd0,address_i[31:0]};
`else
          m_araddr_o<=address_i;
`endif
          m_arsize_o<=size_i;m_arlen_o<=len_i;
          offset_q<=offset_i;count_q<=5'(len_i)+1;index_q<=0;error_o<=0;state<=ADDR;
        end
        ADDR: if(m_arready_i) state<=DATA;
        DATA: if(m_rvalid_i) begin
          if(response_bad) protocol_fault_o<=1;
`ifndef MUT_AXI_RERROR
          if(m_rresp_i!=0) error_o<=1;
`endif
          if(index_q+1==count_q) begin
            done_o<=1;
            state<=(protocol_fault_o || response_bad) ? FAULT : IDLE;
          end else index_q<=index_q+1;
        end
        FAULT: ;
        default: state<=FAULT;
      endcase
    end
  end
endmodule
