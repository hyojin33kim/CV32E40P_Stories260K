// Generic native SRAM endpoint. No array reset/preload or FPGA primitive.
// Hard reset may clear an outstanding response: caller must first isolate/drain.
// READ_LATENCY is request-acceptance to response-valid cycles, including writes.
module sram_word_port #(
 parameter int WORDS=2048,
 parameter int ADDR_W=11,
 parameter int READ_LATENCY=1
)(
 input logic clk_i,rst_ni,
 input logic req_valid_i,
 output logic req_ready_o,
 input logic [ADDR_W-1:0] req_word_i,
 input logic req_write_i,
 input logic [31:0] req_wdata_i,
 input logic [3:0] req_be_i,
 output logic rsp_valid_o,
 input logic rsp_ready_i,
 output logic [31:0] rsp_rdata_o,
 output logic rsp_error_o,
 output logic busy_o
);
 localparam int INDEX_W=WORDS>1 ? $clog2(WORDS) : 1;
 logic [31:0] memory[WORDS];
 logic busy_q,error_q;
 logic [31:0] read_q;
 int unsigned wait_q;
 logic fire,in_range;
 assign req_ready_o=rst_ni&&!busy_q;
 assign fire=req_valid_i&&req_ready_o;
`ifdef MUT_SRAM_GUARD
 assign in_range=32'(req_word_i)<=WORDS;
`else
 assign in_range=32'(req_word_i)<WORDS;
`endif
 assign rsp_valid_o=busy_q&&wait_q==0;
 assign rsp_rdata_o=read_q;
 assign rsp_error_o=error_q;
 assign busy_o=busy_q;
 // Byte writes commit at acceptance. The completion is delayed and held.
 always_ff @(posedge clk_i)begin
  if(fire&&in_range&&req_write_i)
   for(int b=0;b<4;b++)begin
`ifdef MUT_SRAM_BE
    if(req_be_i[(b+1)%4])memory[req_word_i[INDEX_W-1:0]][b*8+:8]<=req_wdata_i[b*8+:8];
`else
    if(req_be_i[b])memory[req_word_i[INDEX_W-1:0]][b*8+:8]<=req_wdata_i[b*8+:8];
`endif
   end
 end
 always_ff @(posedge clk_i or negedge rst_ni)begin
  if(!rst_ni)begin busy_q<=0;wait_q<=0;read_q<=0;error_q<=0;end
  else begin
   if(fire)begin
    busy_q<=1;wait_q<=32'(READ_LATENCY-1);error_q<=!in_range;
    read_q<=in_range&&!req_write_i ? memory[req_word_i[INDEX_W-1:0]] : 0;
   end else if(busy_q)begin
    if(wait_q!=0)wait_q<=wait_q-1;
`ifdef MUT_SRAM_HOLD
    else if(!rsp_ready_i)busy_q<=0;
`else
    else if(rsp_ready_i)busy_q<=0;
`endif
   end
  end
 end
 initial begin
  if(WORDS<1 || ADDR_W<INDEX_W || READ_LATENCY<1)$fatal(1,"invalid SRAM endpoint parameters");
 end
endmodule
