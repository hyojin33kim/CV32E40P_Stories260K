module r0_axi_drain (
  input logic clk_i,rst_ni,quiesce_i,
  input logic read_busy_i,write_busy_i,service_active_i,response_pending_i,protocol_fault_i,
  input logic response_seen_i,
  output logic ack_o
);
  logic ack_q,safe;
  logic quiet;
`ifdef MUT_AXI_ACKRACE
  assign quiet=1;
`else
  // Include current bus VALIDs: a new fault must block reuse before its sticky bit clocks in.
  assign quiet=!response_seen_i;
`endif
  assign safe=!read_busy_i && !write_busy_i && !service_active_i && !response_pending_i && !protocol_fault_i && quiet;
`ifdef MUT_AXI_DRAIN
  assign ack_o=quiesce_i;
`else
  assign ack_o=ack_q && safe;
`endif
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) ack_q<=0;
    else if(!quiesce_i) ack_q<=0;
    else if(safe) ack_q<=1;
  end
endmodule
