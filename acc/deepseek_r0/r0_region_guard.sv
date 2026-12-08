module r0_region_guard (
  input r0_contract_pkg::desc_t desc_i,
  input logic [7:0][63:0] base_i, size_i,
  input logic [7:0] read_i, write_i,
  output logic valid_o
);
  import r0_contract_pkg::*;
  logic [63:0] slen, dlen, ilen;
  logic [64:0] se, de, ie;
  function automatic logic span_ok(input logic [63:0] addr, length, input logic wr);
    logic [64:0] finish;
    integer hits;
    finish=end65(addr,length); hits=0;
    for (int i=0;i<8;i++) begin
      if (length!=0 && !wrap65(finish) && size_i[i]!=0 &&
          !wrap65(end65(base_i[i],size_i[i])) &&
          addr>=base_i[i] && finish<=end65(base_i[i],size_i[i]) &&
          (wr ? write_i[i] : read_i[i])) hits++;
    end
    return hits==1;
  endfunction
  always_comb begin
    slen=desc_i.byte_length; dlen=slen; ilen=0;
    if (desc_i.opcode==GATHER) begin
      slen=64'(desc_i.max_index-1)*64'(desc_i.stride0)+64'(desc_i.row_bytes);
      dlen=64'(desc_i.count-1)*64'(desc_i.stride_dst)+64'(desc_i.row_bytes);
      ilen=64'(desc_i.count)*4;
    end
    se=end65(desc_i.src0,slen); de=end65(desc_i.dst,dlen); ie=end65(desc_i.index_ptr,ilen);
    valid_o=1;
    if (desc_i.opcode==COPY || desc_i.opcode==GATHER) begin
      valid_o=span_ok(desc_i.src0,slen,0) && span_ok(desc_i.dst,dlen,1) &&
        !({1'b0,desc_i.src0}<de && {1'b0,desc_i.dst}<se);
      if (desc_i.opcode==GATHER)
        valid_o=valid_o && span_ok(desc_i.index_ptr,ilen,0) &&
          !({1'b0,desc_i.index_ptr}<de && {1'b0,desc_i.dst}<ie);
    end
  end
endmodule
