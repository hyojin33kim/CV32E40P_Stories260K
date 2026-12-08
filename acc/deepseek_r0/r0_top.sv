// Control-only prototype: backend executes COPY/ZERO and acknowledges write visibility.
// Hard reset requires external bus isolation. Soft reset waits for explicit quiesce ACK.
module r0_top #(
  parameter logic [31:0] INITIAL_EPOCH=1
)(
  input logic clk_i, rst_ni,
  input logic cmd_valid_i, output logic cmd_ready_o,
  input logic [1535:0] cmd_data_i,
  output logic cpl_valid_o, input logic cpl_ready_i,
  output logic [511:0] cpl_data_o,
  input logic cfg_valid_i, output logic cfg_ready_o, cfg_error_o,
  input logic [2:0] cfg_slot_i,
  input logic [63:0] cfg_base_i, cfg_size_i,
  input logic cfg_read_i, cfg_write_i,
  input logic soft_reset_i, output logic reset_ready_o,
  output logic quiesce_o, input logic quiesce_ack_i, backend_quiescent_i,
  output logic [31:0] epoch_o, output logic faulted_o, epoch_exhausted_o,
  output logic req_valid_o, input logic req_ready_i,
  output logic [1:0] req_kind_o,
  output logic [31:0] req_epoch_o, req_tag_o,
  output logic [63:0] req_src_o, req_dst_o,
  output logic [8:0] req_length_o,
  input logic rsp_valid_i, output logic rsp_ready_o,
  input logic [31:0] rsp_epoch_i, rsp_tag_i,
  input logic rsp_error_i,
  input logic [8:0] rsp_bytes_i,
  input logic [511:0] rsp_indices_i
);
  import r0_contract_pkg::*;
  typedef enum logic [3:0] {IDLE,CHECK,INDEX_REQ,INDEX_WAIT,INDEX_CHECK,ROW_START,
    DATA_REQ,DATA_WAIT,FINISH,CQ_WAIT,HALT,QUIESCE} state_t;
  state_t state;
  logic [1535:0] snapshot;
  desc_t d;
  logic [31:0] desc_detail,last_tag,ret_status,ret_detail;
  logic [63:0] done_bytes,ret_fault,src,dst,remaining;
  logic [31:0] segment_tag;
  logic [4:0] row,index_check;
  logic [6:0] index_offset,index_total,index_n;
  logic [511:0] indices;
  logic [31:0] selected_id,check_id;
  logic zero_row;
  logic [8:0] segment_n;
  logic [7:0][63:0] bases,sizes;
  logic [7:0] reads,writes;
  logic bounds_ok,cfg_bad,reset_commit,emit,drain_done;
  logic [64:0] cfg_end;
  logic [63:0] index_addr;
  r0_desc_frontend frontend(snapshot,epoch_o,last_tag,d,desc_detail);
  r0_region_guard guard(d,bases,sizes,reads,writes,bounds_ok);
  r0_transfer_planner planner(src,dst,remaining,zero_row,segment_n);
  r0_retire_epoch #(.INITIAL_EPOCH(INITIAL_EPOCH)) retire(
    .clk_i,.rst_ni,.reset_commit_i(reset_commit),.emit_i(emit),.tag_i(d.tag),
    .status_i(ret_status),.detail_i(ret_detail),.bytes_i(done_bytes),.fault_i(ret_fault),
    .cpl_ready_i,.cpl_valid_o,.cpl_data_o,.epoch_o,.last_tag_o(last_tag),.faulted_o,.epoch_exhausted_o);
  always_comb begin
    reset_ready_o=(state!=QUIESCE) && !epoch_exhausted_o;
    quiesce_o=(state==QUIESCE) || (soft_reset_i && reset_ready_o);
`ifdef R0_MUT_QUIESCE
    drain_done=1;
`else
    drain_done=quiesce_ack_i;
`endif
    reset_commit=(state==QUIESCE) && drain_done;
    emit=(state==FINISH) && !quiesce_o;
    cmd_ready_o=(state==IDLE) && !cpl_valid_o && !faulted_o && !quiesce_o && !cfg_valid_i;
    cfg_ready_o=(state==IDLE) && !cpl_valid_o && backend_quiescent_i && !quiesce_o && !faulted_o;
    cfg_end=end65(cfg_base_i,cfg_size_i);
    cfg_bad=wrap65(cfg_end) || (cfg_size_i==0 && (cfg_read_i || cfg_write_i));
    for(int i=0;i<8;i++)
      if(i!=int'(cfg_slot_i) && sizes[i]!=0 && cfg_size_i!=0 &&
         {1'b0,cfg_base_i}<end65(bases[i],sizes[i]) && {1'b0,bases[i]}<cfg_end) cfg_bad=1;
    cfg_error_o=cfg_valid_i && cfg_ready_o && cfg_bad;
    req_valid_o=(state==INDEX_REQ || state==DATA_REQ) && !quiesce_o;
    req_kind_o=(state==INDEX_REQ) ? S_INDEX : (zero_row ? S_ZERO : S_COPY);
    req_epoch_o=epoch_o; req_tag_o=segment_tag;
    index_total=7'(d.count*4); index_addr=d.index_ptr+64'(index_offset);
    index_n=index_total-index_offset;
    if(64'(index_n)>64'd4096-{52'd0,index_addr[11:0]})
      index_n=7'(64'd4096-{52'd0,index_addr[11:0]});
    req_src_o=(state==INDEX_REQ) ? index_addr : src;
    req_dst_o=(state==INDEX_REQ) ? 64'd0 : dst;
`ifdef R0_MUT_ADDR32
    req_src_o={32'd0,req_src_o[31:0]};
    req_dst_o={32'd0,req_dst_o[31:0]};
`endif
    req_length_o=(state==INDEX_REQ) ? 9'(index_n) : segment_n;
    rsp_ready_o=(state==INDEX_WAIT || state==DATA_WAIT || state==QUIESCE);
    selected_id=indices[32*row[3:0]+:32];
    check_id=indices[32*index_check[3:0]+:32];
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      state<=IDLE; snapshot<=0; bases<='0; sizes<='0; reads<=0; writes<=0;
      done_bytes<=0; ret_status<=OK; ret_detail<=0; ret_fault<=0;
      src<=0; dst<=0; remaining<=0; segment_tag<=0; row<=0;
      index_check<=0; index_offset<=0; indices<=0; zero_row<=0;
    end else if(soft_reset_i && reset_ready_o) begin
      state<=QUIESCE;
    end else if(state==QUIESCE) begin
      if(drain_done) begin
        state<=epoch_o==32'hffffffff ? HALT : IDLE;
        snapshot<=0; indices<=0; done_bytes<=0; segment_tag<=0;
      end
    end else begin
      if(cfg_valid_i && cfg_ready_o && !cfg_bad) begin
        bases[cfg_slot_i]<=cfg_base_i; sizes[cfg_slot_i]<=cfg_size_i;
        reads[cfg_slot_i]<=cfg_read_i; writes[cfg_slot_i]<=cfg_write_i;
      end
      case(state)
        IDLE: if(cmd_valid_i && cmd_ready_o) begin
          snapshot<=cmd_data_i; done_bytes<=0; ret_fault<=0; segment_tag<=0;
          ret_status<=OK; ret_detail<=0; index_offset<=0; row<=0; indices<=0;
          state<=CHECK;
        end
        CHECK: begin
`ifdef R0_MUT_BOUNDS
          if(desc_detail!=0) begin
`else
          if(desc_detail!=0 || !bounds_ok) begin
`endif
            ret_status<=REJECTED; ret_detail<=desc_detail!=0 ? desc_detail : D_BOUNDS; state<=FINISH;
          end else if(d.opcode==FENCE) begin
            if(backend_quiescent_i) state<=FINISH;
          end else if(d.opcode==GATHER) state<=INDEX_REQ;
          else begin src<=d.src0; dst<=d.dst; remaining<=d.byte_length; zero_row<=0; state<=DATA_REQ; end
        end
        INDEX_REQ: if(req_valid_o && req_ready_i) state<=INDEX_WAIT;
        INDEX_WAIT: if(rsp_valid_i && rsp_ready_o) begin
          if(rsp_error_i || rsp_epoch_i!=epoch_o || rsp_tag_i!=segment_tag || rsp_bytes_i!=9'(index_n)) begin
            ret_status<=BUS_ERROR; ret_detail<=D_BUS; ret_fault<=index_addr; state<=FINISH;
          end else begin
            // Returned low bytes correspond exactly to this index-list fragment.
            for(int b=0;b<64;b++) if(b<int'(index_n))
              indices[8*(int'(index_offset)+b)+:8]<=rsp_indices_i[8*b+:8];
            segment_tag<=segment_tag+1;
            if(index_offset+index_n==index_total) begin index_check<=0; state<=INDEX_CHECK; end
            else begin index_offset<=index_offset+index_n; state<=INDEX_REQ; end
          end
        end
        INDEX_CHECK: begin
`ifndef R0_MUT_INDEX
          if((check_id==32'hffffffff && !d.flags[0]) ||
             (check_id!=32'hffffffff && (check_id[31] || check_id>=d.max_index))) begin
            ret_status<=REJECTED; ret_detail<=D_INDEX; state<=FINISH;
          end else
`endif
          if(index_check+1==5'(d.count)) begin row<=0; state<=ROW_START; end
          else index_check<=index_check+1;
        end
        ROW_START: begin
          zero_row<=selected_id==32'hffffffff;
          src<=selected_id==32'hffffffff ? 64'd0 : d.src0+64'(selected_id)*64'(d.stride0);
          dst<=d.dst+64'(row)*64'(d.stride_dst);
          remaining<=64'(d.row_bytes); state<=DATA_REQ;
        end
        DATA_REQ: if(req_valid_o && req_ready_i) state<=DATA_WAIT;
        DATA_WAIT: if(rsp_valid_i && rsp_ready_o) begin
          if(rsp_error_i || rsp_epoch_i!=epoch_o || rsp_tag_i!=segment_tag || rsp_bytes_i!=segment_n) begin
            ret_status<=BUS_ERROR; ret_detail<=D_BUS; ret_fault<=dst; state<=FINISH;
          end else begin
            done_bytes<=done_bytes+64'(segment_n); segment_tag<=segment_tag+1;
            if(remaining==64'(segment_n)) begin
              if(d.opcode==GATHER && row+1<5'(d.count)) begin row<=row+1; state<=ROW_START; end
              else state<=FINISH;
            end else begin
              src<=zero_row ? src : src+64'(segment_n); dst<=dst+64'(segment_n);
              remaining<=remaining-64'(segment_n); state<=DATA_REQ;
            end
          end
        end
        FINISH: state<=CQ_WAIT;
        CQ_WAIT: if(cpl_valid_o && cpl_ready_i) state<=faulted_o ? HALT : IDLE;
        HALT: ;
        default: state<=HALT;
      endcase
    end
  end
endmodule
