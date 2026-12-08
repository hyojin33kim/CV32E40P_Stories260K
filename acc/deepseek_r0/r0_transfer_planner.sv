module r0_transfer_planner (
  input logic [63:0] src_i, dst_i, remaining_i,
  input logic zero_i,
  output logic [8:0] length_o
);
  logic [63:0] n;
  always_comb begin
    n=remaining_i;
    if(n>256) n=256;
    if(n>(64'd4096-{52'd0,dst_i[11:0]})) n=64'd4096-{52'd0,dst_i[11:0]};
`ifndef R0_MUT_PAGE
    if(!zero_i && n>(64'd4096-{52'd0,src_i[11:0]})) n=64'd4096-{52'd0,src_i[11:0]};
`endif
    length_o=n[8:0];
  end
endmodule
