module r0_axi_bytebuf (
  input logic clk_i,rst_ni,
  input logic put_i,
  input logic [127:0] put_data_i,
  input logic [8:0] put_offset_i,get_offset_i,
  input logic [3:0] put_lane_i,get_lane_i,
  input logic [4:0] put_width_i,get_width_i,
  input logic get_zero_i,index_enable_i,
  input logic [8:0] index_length_i,
  output logic [127:0] get_data_o,
  output logic [15:0] get_strobe_o,
  output logic [511:0] indices_o
);
  logic [2047:0] bytes_q;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) bytes_q<='0;
    else if(put_i) begin
      for(int j=0;j<16;j++)
        if(j<int'(put_width_i) && int'(put_offset_i)+j<256)
          bytes_q[8*(int'(put_offset_i)+j)+:8]<=put_data_i[8*(int'(put_lane_i)+j)+:8];
    end
  end
  always_comb begin
    get_data_o=0;get_strobe_o=0;indices_o=0;
    for(int j=0;j<16;j++)
      if(j<int'(get_width_i) && int'(get_offset_i)+j<256 && int'(get_lane_i)+j<16) begin
        get_strobe_o[int'(get_lane_i)+j]=1;
        get_data_o[8*(int'(get_lane_i)+j)+:8]=get_zero_i ? 8'd0 : bytes_q[8*(int'(get_offset_i)+j)+:8];
      end
`ifdef MUT_AXI_STROBE
    get_strobe_o=16'hffff;
`endif
    for(int j=0;j<64;j++) if(index_enable_i && j<int'(index_length_i)) indices_o[8*j+:8]=bytes_q[8*j+:8];
  end
endmodule
