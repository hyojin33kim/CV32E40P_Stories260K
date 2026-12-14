// Dedicated unit. Caller owns one request at a time; no externally visible stores.
module r1_fp32_unit (
 input logic clk_i,rst_ni,flush_i,
 input logic valid_i,
 output logic ready_o,
 input logic [1:0] op_i, // 0 multiply, 1 add, 2 subtract
 input logic [31:0] a_i,b_i,
 output logic valid_o,
 output logic [31:0] result_o
);
 logic [2:0][31:0] operands;
 always_comb begin
  operands='0;
  if(op_i==0)begin operands[0]=a_i;operands[1]=b_i;end
  else begin operands[1]=a_i;operands[2]=b_i;end
 end
 fpnew_fma #(.FpFormat(fpnew_pkg::FP32),.NumPipeRegs(2),.PipeConfig(fpnew_pkg::DISTRIBUTED)) fpu(
  .clk_i,.rst_ni,.operands_i(operands),.is_boxed_i(3'b111),.rnd_mode_i(fpnew_pkg::RNE),
  .op_i(op_i==0 ? fpnew_pkg::MUL : fpnew_pkg::ADD),.op_mod_i(op_i==2),
  .tag_i(1'b0),.mask_i(1'b1),.aux_i(1'b0),.in_valid_i(valid_i && !flush_i),.in_ready_o(ready_o),
  .flush_i,.result_o,.status_o(),.extension_bit_o(),.tag_o(),.mask_o(),.aux_o(),
  .out_valid_o(valid_o),.out_ready_i(1'b1),.busy_o(),.reg_ena_i(2'b0));
endmodule
