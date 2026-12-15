// E68/E79 logical 4x8KiB weight + 256B scale endpoint. Same clock only.
// A generic inference backend, not an ASIC macro/ECC implementation.
module native_weight_sram #(parameter int READ_LATENCY=1)(
 input logic clk_i,rst_ni,
 input logic [4:0] req_valid_i,
 output logic [4:0] req_ready_o,
 input logic [10:0] req_word_i,
 input logic req_write_i,
 input logic [31:0] req_wdata_i,
 input logic [3:0] req_be_i,
 output logic [4:0] rsp_valid_o,
 input logic [4:0] rsp_ready_i,
 output logic [4:0][31:0] rsp_rdata_o,
 output logic [4:0] rsp_error_o,
 output logic quiet_o,protocol_fault_o
);
 logic [4:0] ready,busy;
 logic invalid_request,fault_q;
 assign invalid_request=(req_valid_i&(req_valid_i-5'd1))!=0;
 assign protocol_fault_o=fault_q||invalid_request;
 assign req_ready_o=ready&{5{!protocol_fault_o}};
 assign quiet_o=!(|busy)&&!(|req_valid_i)&&!protocol_fault_o;
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)fault_q<=0;else if(invalid_request)fault_q<=1;
 end
 for(genvar bank=0;bank<5;bank++)begin:g_bank
  sram_word_port #(.WORDS(bank==4 ? 64 : 2048),.READ_LATENCY(READ_LATENCY)) storage(
   .clk_i,.rst_ni,.req_valid_i(req_valid_i[bank]&&!protocol_fault_o),.req_ready_o(ready[bank]),
   .req_word_i,.req_write_i,.req_wdata_i,.req_be_i,
   .rsp_valid_o(rsp_valid_o[bank]),.rsp_ready_i(rsp_ready_i[bank]),
   .rsp_rdata_o(rsp_rdata_o[bank]),.rsp_error_o(rsp_error_o[bank]),.busy_o(busy[bank]));
 end
endmodule
