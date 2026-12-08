// Standalone AXI4 transport. Hard reset and bus_isolated require external isolation.
module r0_axi_backend (
  input  logic clk_i,
  input  logic rst_ni,
  input  logic req_valid_i,
  output logic req_ready_o,
  input  logic [1:0] req_kind_i,
  input  logic [31:0] req_epoch_i,
  input  logic [31:0] req_tag_i,
  input  logic [63:0] req_src_i,
  input  logic [63:0] req_dst_i,
  input  logic [8:0] req_length_i,
  output logic rsp_valid_o,
  input  logic rsp_ready_i,
  output logic [31:0] rsp_epoch_o,
  output logic [31:0] rsp_tag_o,
  output logic rsp_error_o,
  output logic [8:0] rsp_bytes_o,
  output logic [511:0] rsp_indices_o,
  input  logic quiesce_i,
  output logic quiesce_ack_o,
  output logic quiescent_o,
  output logic protocol_fault_o,
  output logic isolation_req_o,
  input  logic bus_isolated_i,
  output logic [63:0] m_araddr_o,
  output logic [7:0] m_arlen_o,
  output logic [2:0] m_arsize_o,
  output logic [1:0] m_arburst_o,
  output logic [3:0] m_arid_o,
  output logic m_arlock_o,
  output logic [3:0] m_arcache_o,
  output logic [2:0] m_arprot_o,
  output logic m_arvalid_o,
  input  logic m_arready_i,
  output logic [63:0] m_awaddr_o,
  output logic [7:0] m_awlen_o,
  output logic [2:0] m_awsize_o,
  output logic [1:0] m_awburst_o,
  output logic [3:0] m_awid_o,
  output logic m_awlock_o,
  output logic [3:0] m_awcache_o,
  output logic [2:0] m_awprot_o,
  output logic m_awvalid_o,
  input  logic m_awready_i,
  output logic [127:0] m_wdata_o,
  output logic [15:0] m_wstrb_o,
  output logic m_wlast_o,
  output logic m_wvalid_o,
  input  logic m_wready_i,
  input  logic [127:0] m_rdata_i,
  input  logic [1:0] m_rresp_i,
  input  logic [1:0] m_bresp_i,
  input  logic [3:0] m_rid_i,
  input  logic [3:0] m_bid_i,
  input  logic m_rlast_i,
  input  logic m_rvalid_i,
  input  logic m_bvalid_i,
  output logic m_rready_o,
  output logic m_bready_o
);
  typedef enum logic [3:0] {IDLE,CHECK,RPLAN,RWAIT,WPLAN,WWAIT,RESPONSE,HALT,QHOLD,PFAULT} state_t;
  state_t state;
  logic [1:0] kind_q;
  logic [63:0] src_q,dst_q;
  logic [8:0] length_q,offset_q,burst_bytes_q;
  logic active_q,error_q,fault_q,abort_q,isolate;
  logic [63:0] plan_address;
  logic [8:0] plan_bytes;
  logic [2:0] plan_size;
  logic [7:0] plan_len;
  logic read_start,read_ready,read_busy,read_done,read_error,read_fault;
  logic write_start,write_ready,write_busy,write_done,write_error,write_fault;
  logic put;
  logic [127:0] put_data,get_data;
  logic [8:0] put_offset,get_offset;
  logic [3:0] put_lane,get_lane;
  logic [4:0] put_width,get_width;
  logic [15:0] get_strobe;
  logic geometry_ok;
  logic [64:0] se,de;
  function automatic logic valid_span(input logic [63:0] address,input logic [8:0] n);
    logic [64:0] finish;
    finish={1'b0,address}+65'(n);
    return n!=0 && n<=256 && !(finish[64] && (|finish[63:0])) &&
      (13'(address[11:0])+13'(n)<=4096);
  endfunction
`ifdef MUT_AXI_ISOLATE
  assign isolate=quiesce_i;
`else
  assign isolate=quiesce_i && bus_isolated_i;
`endif
  assign protocol_fault_o=read_fault || write_fault;
  assign isolation_req_o=protocol_fault_o;
  assign req_ready_o=state==IDLE && !quiesce_i && !quiesce_ack_o && !fault_q && !protocol_fault_o;
  assign rsp_valid_o=state==RESPONSE;
  assign rsp_error_o=error_q;
  assign rsp_bytes_o=error_q ? 9'd0 : length_q;
  assign quiescent_o=(state==IDLE || state==QHOLD) && !active_q && !read_busy && !write_busy && !protocol_fault_o;
  assign plan_address=(state==RPLAN) ? src_q+64'(offset_q) : dst_q+64'(offset_q);
  r0_axi_span_plan planner(plan_address,length_q-offset_q,plan_size,plan_len,plan_bytes);
  assign read_start=state==RPLAN && !quiesce_i && !abort_q && !protocol_fault_o;
  assign write_start=state==WPLAN && !quiesce_i && !abort_q && !protocol_fault_o;
  r0_axi_read reader(.clk_i,.rst_ni,.isolate_i(isolate),.start_i(read_start),.ready_o(read_ready),
    .address_i(plan_address),.size_i(plan_size),.len_i(plan_len),.offset_i(offset_q),
    .busy_o(read_busy),.done_o(read_done),.error_o(read_error),.protocol_fault_o(read_fault),
    .put_o(put),.put_data_o(put_data),.put_offset_o(put_offset),.put_lane_o(put_lane),.put_width_o(put_width),
    .m_araddr_o,.m_arsize_o,.m_arlen_o,.m_arvalid_o,.m_arready_i,
    .m_rdata_i,.m_rresp_i,.m_rid_i,.m_rlast_i,.m_rvalid_i,.m_rready_o);
  r0_axi_write writer(.clk_i,.rst_ni,.isolate_i(isolate),.start_i(write_start),.ready_o(write_ready),
    .address_i(plan_address),.size_i(plan_size),.len_i(plan_len),.offset_i(offset_q),
    .busy_o(write_busy),.done_o(write_done),.error_o(write_error),.protocol_fault_o(write_fault),
    .get_offset_o(get_offset),.get_lane_o(get_lane),.get_width_o(get_width),.get_data_i(get_data),.get_strobe_i(get_strobe),
    .m_awaddr_o,.m_awsize_o,.m_awlen_o,.m_awvalid_o,.m_awready_i,
    .m_wdata_o,.m_wstrb_o,.m_wlast_o,.m_wvalid_o,.m_wready_i,.m_bresp_i,.m_bid_i,.m_bvalid_i,.m_bready_o);
  r0_axi_bytebuf buffer0(.clk_i,.rst_ni,.put_i(put),.put_data_i(put_data),.put_offset_i(put_offset),
    .get_offset_i(get_offset),.put_lane_i(put_lane),.get_lane_i(get_lane),
    .put_width_i(put_width),.get_width_i(get_width),.get_zero_i(kind_q==1),
    .index_enable_i(kind_q==2 && !error_q),.index_length_i(length_q),.get_data_o(get_data),.get_strobe_o(get_strobe),.indices_o(rsp_indices_o));
  r0_axi_drain drain(.clk_i,.rst_ni,.quiesce_i,.read_busy_i(read_busy),.write_busy_i(write_busy),
    .service_active_i(active_q),.response_pending_i(rsp_valid_o),.protocol_fault_i(protocol_fault_o),.response_seen_i(m_rvalid_i || m_bvalid_i),.ack_o(quiesce_ack_o));
  assign m_arburst_o=2'b01;assign m_awburst_o=2'b01;
  assign m_arid_o=0;assign m_awid_o=0;assign m_arlock_o=0;assign m_awlock_o=0;
  assign m_arcache_o=0;assign m_awcache_o=0;assign m_arprot_o=0;assign m_awprot_o=0;
  always_comb begin
    se={1'b0,src_q}+65'(length_q);de={1'b0,dst_q}+65'(length_q);
    geometry_ok=length_q!=0 && length_q<=256 && rsp_epoch_o!=0 && kind_q<3;
    if(kind_q!=1) geometry_ok=geometry_ok && valid_span(src_q,length_q);
    else geometry_ok=geometry_ok && src_q==0;
    if(kind_q!=2) geometry_ok=geometry_ok && valid_span(dst_q,length_q);
    else geometry_ok=geometry_ok && dst_q==0 && length_q<=64;
    if(kind_q==0) geometry_ok=geometry_ok && !({1'b0,src_q}<de && {1'b0,dst_q}<se);
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE;kind_q<=0;src_q<=0;dst_q<=0;length_q<=0;offset_q<=0;burst_bytes_q<=0;
      rsp_epoch_o<=0;rsp_tag_o<=0;active_q<=0;error_q<=0;fault_q<=0;abort_q<=0;
    end else begin
      if(quiesce_i) abort_q<=1;
      if(protocol_fault_o) fault_q<=1;
      if(isolate && state!=RESPONSE && state!=QHOLD) begin
        if(active_q) begin error_q<=1;fault_q<=1;state<=RESPONSE;end
        else state<=QHOLD;
      end else if(protocol_fault_o && state!=RESPONSE && state!=QHOLD) state<=PFAULT;
      else case(state)
        IDLE: begin
          if(quiesce_i) state<=QHOLD;
          else if(req_valid_i && req_ready_o) begin
            kind_q<=req_kind_i;src_q<=req_src_i;dst_q<=req_dst_i;length_q<=req_length_i;
            rsp_epoch_o<=req_epoch_i;rsp_tag_o<=req_tag_i;
            active_q<=1;error_q<=0;offset_q<=0;state<=CHECK;
          end
        end
        CHECK: begin
          if(!geometry_ok || quiesce_i || abort_q) begin error_q<=1;fault_q<=1;state<=RESPONSE;end
          else state<=kind_q==1 ? WPLAN : RPLAN;
        end
        RPLAN,WPLAN: begin
          if(quiesce_i || abort_q) begin error_q<=1;fault_q<=1;state<=RESPONSE;end
          else if((read_start && read_ready) || (write_start && write_ready)) begin
            burst_bytes_q<=plan_bytes;state<=state==RPLAN ? RWAIT : WWAIT;
          end
        end
        RWAIT: if(read_done) begin
          if(read_error || quiesce_i || abort_q) begin error_q<=1;fault_q<=1;state<=RESPONSE;end
          else if(offset_q+burst_bytes_q==length_q) begin
            offset_q<=0;state<=kind_q==2 ? RESPONSE : WPLAN;
          end else begin offset_q<=offset_q+burst_bytes_q;state<=RPLAN;end
        end
        WWAIT: if(write_done) begin
          if(write_error || quiesce_i || abort_q) begin error_q<=1;fault_q<=1;state<=RESPONSE;end
          else if(offset_q+burst_bytes_q==length_q) state<=RESPONSE;
          else begin offset_q<=offset_q+burst_bytes_q;state<=WPLAN;end
        end
        RESPONSE: if(rsp_ready_i) begin active_q<=0;state<=quiesce_i ? QHOLD : ((fault_q || protocol_fault_o) ? HALT : IDLE);end
        HALT: if(quiesce_i) state<=QHOLD;
        QHOLD: if(!quiesce_i && quiesce_ack_o) begin state<=IDLE;fault_q<=0;abort_q<=0;end
        PFAULT: ; // explicit external isolation is required, never a timeout
        default: state<=PFAULT;
      endcase
    end
  end
endmodule
