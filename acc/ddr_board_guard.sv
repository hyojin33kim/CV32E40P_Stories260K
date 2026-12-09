// CPU lifecycle only: this block never resets the AXI masters on RUN/ndmreset.
// System reset requires an already-quiescent/isolated external AXI fabric.
module ddr_board_guard (
  input logic clk_i,rst_ni,
  input logic ctrl_write_i,ctrl_run_i,
  input logic base_valid_i,bus_busy_i,bus_error_i,ndmreset_i,
  output logic run_o,core_reset_no,hold_o,stopped_o,start_o,reject_o
);
  always_comb begin
    reject_o=ctrl_write_i && ctrl_run_i &&
      (!base_valid_i || bus_busy_i || bus_error_i || run_o || ndmreset_i || hold_o);
`ifdef MUT_BOARD_START
    reject_o=0;
`endif
    start_o=ctrl_write_i && ctrl_run_i && !reject_o;
    core_reset_no=rst_ni && run_o && !ndmreset_i && !hold_o && !bus_error_i;
    stopped_o=!run_o && !bus_busy_i && !ndmreset_i && !hold_o;
  end
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin run_o<=0;hold_o<=0;end
    else begin
      if(bus_error_i || (ctrl_write_i && !ctrl_run_i)) run_o<=0;
      else if(start_o) run_o<=1;
      if(ndmreset_i) hold_o<=1;
      else if(!bus_busy_i) hold_o<=0;
    end
  end
endmodule
