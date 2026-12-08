module r0_retire_epoch #(
  parameter logic [31:0] INITIAL_EPOCH=1
)(
  input logic clk_i, rst_ni, reset_commit_i,
  input logic emit_i,
  input logic [31:0] tag_i, status_i, detail_i,
  input logic [63:0] bytes_i, fault_i,
  input logic cpl_ready_i,
  output logic cpl_valid_o,
  output logic [511:0] cpl_data_o,
  output logic [31:0] epoch_o, last_tag_o,
  output logic faulted_o, epoch_exhausted_o
);
  import r0_contract_pkg::*;
  always_ff @(posedge clk_i or negedge rst_ni) begin
    if(!rst_ni) begin
      epoch_o<=INITIAL_EPOCH; last_tag_o<=0; faulted_o<=0;
      cpl_valid_o<=0; cpl_data_o<=0; epoch_exhausted_o<=0;
    end else if(reset_commit_i) begin
      cpl_valid_o<=0; cpl_data_o<=0; last_tag_o<=0;
      if(epoch_o==32'hffffffff) begin epoch_exhausted_o<=1; faulted_o<=1; end
      else begin epoch_o<=epoch_o+1; faulted_o<=0; end
    end else begin
`ifndef R0_MUT_CQ
      if(cpl_valid_o && cpl_ready_i) cpl_valid_o<=0;
`else
      if(cpl_valid_o) cpl_valid_o<=0;
`endif
      if(emit_i) begin
        cpl_valid_o<=1;
        cpl_data_o<={224'd0,detail_i,fault_i,bytes_i,32'(status_i==OK),status_i,tag_i,epoch_o};
        if(status_i==OK) last_tag_o<=tag_i;
        else faulted_o<=1;
      end
    end
  end
endmodule
