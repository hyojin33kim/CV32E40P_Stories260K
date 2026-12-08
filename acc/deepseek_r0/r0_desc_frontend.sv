module r0_desc_frontend (
  input logic [1535:0] snapshot_i,
  input logic [31:0] epoch_i, last_tag_i,
  output r0_contract_pkg::desc_t desc_o,
  output logic [31:0] detail_o
);
  import r0_contract_pkg::*;
  desc_t allowed;
  always_comb begin
    desc_o = snapshot_i[1279:0];
    allowed = '0;
    allowed.magic='1; allowed.version='1; allowed.opcode='1;
    allowed.epoch='1; allowed.tag='1; allowed.wait_tag='1;
    case (desc_o.opcode)
      COPY: begin allowed.src0='1; allowed.dst='1; allowed.byte_length='1; end
      GATHER: begin
        allowed.src0='1; allowed.dst='1; allowed.index_ptr='1;
        allowed.stride0='1; allowed.stride_dst='1; allowed.count='1;
        allowed.max_index='1; allowed.row_bytes='1; allowed.flags=32'd1;
      end
      default: ;
    endcase
    detail_o=0;
    if (|snapshot_i[1535:1280] || desc_o.magic!=MAGIC || desc_o.version!=1)
      detail_o=D_DESC;
    else if (desc_o.epoch!=epoch_i || (desc_o.tag=='0) || last_tag_i==32'hffffffff || desc_o.tag!=last_tag_i+1)
      detail_o=D_EPOCH;
    else if (desc_o.wait_tag>last_tag_i) detail_o=D_DEP;
    else if (desc_o.qid!=0 || desc_o.aux0!=0 || desc_o.aux1!=0) detail_o=D_UNSUPPORTED;
    // Capability rejection precedes matrix payload checks: no matrix execution exists.
    else if (desc_o.opcode==MATRIX || desc_o.opcode<1 || desc_o.opcode>4)
      detail_o=D_UNSUPPORTED;
    else if (|(desc_o & ~allowed)) detail_o=D_DESC;
    else if (desc_o.opcode==COPY && ((desc_o.byte_length=='0) || |desc_o.byte_length[63:32]))
      detail_o=D_DESC;
    else if (desc_o.opcode==GATHER &&
      (desc_o.count==0 || desc_o.count>16 || desc_o.max_index==0 || desc_o.max_index>32'h80000000))
      detail_o=D_DESC;
    else if (desc_o.opcode==GATHER &&
      (desc_o.row_bytes==0 || desc_o.stride0<desc_o.row_bytes || desc_o.stride_dst<desc_o.row_bytes)) detail_o=D_BOUNDS;
  end
endmodule
