module r0_axi_write (
  input logic clk_i,rst_ni,isolate_i,
  input logic start_i,output logic ready_o,
  input logic [63:0] address_i,
  input logic [2:0] size_i,
  input logic [7:0] len_i,
  input logic [8:0] offset_i,
  output logic busy_o,done_o,error_o,protocol_fault_o,
  output logic [8:0] get_offset_o,
  output logic [3:0] get_lane_o,
  output logic [4:0] get_width_o,
  input logic [127:0] get_data_i,
  input logic [15:0] get_strobe_i,
  output logic [63:0] m_awaddr_o,
  output logic [2:0] m_awsize_o,
  output logic [7:0] m_awlen_o,
  output logic m_awvalid_o,input logic m_awready_i,
  output logic [127:0] m_wdata_o,
  output logic [15:0] m_wstrb_o,
  output logic m_wlast_o,m_wvalid_o,input logic m_wready_i,
  input logic [1:0] m_bresp_i,
  input logic [3:0] m_bid_i,
  input logic m_bvalid_i,output logic m_bready_o
);
  typedef enum logic [1:0] {IDLE,ACTIVE,FAULT} state_t;
  state_t state;
  logic aw_pending_q;
  logic [8:0] offset_q;
  logic [4:0] count_q,index_q;
  logic b_expected;
  assign ready_o=state==IDLE && !protocol_fault_o;
  assign busy_o=state!=IDLE || protocol_fault_o;
  assign m_awvalid_o=state==ACTIVE && aw_pending_q;
  assign m_wvalid_o=state==ACTIVE && index_q<count_q;
  assign m_wlast_o=index_q+1==count_q;
  assign m_wdata_o=get_data_i;
  assign m_wstrb_o=get_strobe_i;
  assign get_offset_o=offset_q+(9'(index_q)<<m_awsize_o);
  assign get_lane_o=4'(m_awaddr_o+64'(index_q)*(64'd1<<m_awsize_o));
  assign get_width_o=5'd1<<m_awsize_o;
  assign b_expected=state==ACTIVE && !aw_pending_q && index_q==count_q;
  assign m_bready_o=b_expected || state==FAULT;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;aw_pending_q<=0;m_awaddr_o<=0;m_awsize_o<=0;m_awlen_o<=0;
      offset_q<=0;count_q<=0;index_q<=0;done_o<=0;error_o<=0;protocol_fault_o<=0;
    end else if(isolate_i) begin
      state<=IDLE;aw_pending_q<=0;done_o<=0;error_o<=0;protocol_fault_o<=0;
    end else begin
      done_o<=0;
      if(m_bvalid_i && !b_expected && state!=FAULT) begin
        protocol_fault_o<=1;
        if(state==IDLE) state<=FAULT;
      end
      case(state)
        IDLE: if(start_i && ready_o && !m_bvalid_i) begin
          m_awaddr_o<=address_i;m_awsize_o<=size_i;m_awlen_o<=len_i;
          offset_q<=offset_i;count_q<=5'(len_i)+1;index_q<=0;
          error_o<=0;aw_pending_q<=1;state<=ACTIVE;
        end
        ACTIVE: begin
          if(m_awvalid_o && m_awready_i) aw_pending_q<=0;
          if(m_wvalid_o && m_wready_i) index_q<=index_q+1;
          if(m_bvalid_i && b_expected) begin
`ifdef MUT_AXI_BERROR
            error_o<=0;
`else
            error_o<=m_bresp_i!=0;
`endif
            done_o<=1;
            if(m_bid_i!=0) protocol_fault_o<=1;
            state<=(protocol_fault_o || m_bid_i!=0) ? FAULT : IDLE;
          end
        end
        FAULT: ;
        default: state<=FAULT;
      endcase
    end
  end
endmodule
