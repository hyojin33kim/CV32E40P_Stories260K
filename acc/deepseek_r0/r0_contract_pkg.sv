// Standalone transfer control contract. Not connected to the existing SoC.
package r0_contract_pkg;
  localparam logic [31:0] MAGIC = 32'h31415344;
  localparam logic [15:0] COPY=1, GATHER=2, MATRIX=3, FENCE=4;
  localparam logic [1:0] S_COPY=0, S_ZERO=1, S_INDEX=2;
  localparam logic [31:0] OK=0, REJECTED=1, BUS_ERROR=2;
  localparam logic [31:0] D_DESC=1, D_EPOCH=2, D_DEP=3, D_BOUNDS=4,
                          D_INDEX=6, D_UNSUPPORTED=7, D_BUS=8;
  typedef struct packed {
    logic [63:0] aux1;
    logic [63:0] aux0;
    logic [63:0] byte_length;
    logic [31:0] qid;
    logic [31:0] scale_stride;
    logic [15:0] numeric_policy;
    logic [15:0] fmt_dst;
    logic [15:0] fmt1;
    logic [15:0] fmt0;
    logic [31:0] row_bytes;
    logic [31:0] max_index;
    logic [31:0] count;
    logic [31:0] stride_dst;
    logic [31:0] stride1;
    logic [31:0] stride0;
    logic [31:0] n_offset;
    logic [31:0] n_total;
    logic [31:0] cols;
    logic [31:0] rows;
    logic [63:0] index_ptr;
    logic [63:0] partial;
    logic [63:0] dst;
    logic [63:0] scale1;
    logic [63:0] scale0;
    logic [63:0] src1;
    logic [63:0] src0;
    logic [31:0] flags;
    logic [31:0] wait_tag;
    logic [31:0] tag;
    logic [31:0] epoch;
    logic [15:0] opcode;
    logic [15:0] version;
    logic [31:0] magic;
  } desc_t;
  function automatic logic [64:0] end65(input logic [63:0] base, length);
    return {1'b0,base}+{1'b0,length};
  endfunction
  function automatic logic wrap65(input logic [64:0] value);
    return value[64] && (|value[63:0]); // exclusive end 2^64 is legal
  endfunction
endpackage
