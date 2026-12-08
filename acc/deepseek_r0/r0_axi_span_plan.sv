module r0_axi_span_plan (
  input logic [63:0] address_i,
  input logic [8:0] remaining_i,
  output logic [2:0] size_o,
  output logic [7:0] len_o,
  output logic [8:0] bytes_o
);
  always_comb begin
    size_o=0;len_o=0;bytes_o=1;
    if(address_i[3:0]==0 && remaining_i>=16) begin
      size_o=4;len_o=8'((remaining_i>>4)-9'd1);bytes_o=(remaining_i>>4)<<4;
    end else begin
      for(int s=1;s<4;s++)
        if((address_i & ((64'd1<<s)-1))==0 && remaining_i>=(9'd1<<s)) size_o=3'(s);
`ifdef MUT_AXI_OVERFETCH
      size_o=4;
`endif
      bytes_o=9'd1<<size_o;
    end
  end
endmodule
