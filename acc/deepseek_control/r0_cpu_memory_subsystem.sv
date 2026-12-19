// Common CPU/DM + R0 + generic SRAM top. DDR AXI backend is external.
module r0_cpu_memory_subsystem(
input logic  clk_i,
input logic  rst_ni,
input logic warm_reset_req_i,
output logic warm_reset_busy_o,output logic warm_reset_ack_o,
output logic [31:0] warm_reset_count_o,output logic [31:0] warm_reset_cause_o,
input logic  bus_isolated_i,
input logic  mem_ready_i,
input logic  dma_permit_i,
output logic  d_aw_valid,
input logic  d_aw_ready,
output logic [63:0] d_aw_addr,
output logic [7:0] d_aw_len,
output logic [2:0] d_aw_size,
output logic [1:0] d_aw_burst,
output logic [3:0] d_aw_id,
output logic  d_aw_lock,
output logic  d_ar_valid,
input logic  d_ar_ready,
output logic [63:0] d_ar_addr,
output logic [7:0] d_ar_len,
output logic [2:0] d_ar_size,
output logic [1:0] d_ar_burst,
output logic [3:0] d_ar_id,
output logic  d_ar_lock,
output logic  d_w_valid,
input logic  d_w_ready,
output logic [127:0] d_w_data,
output logic [15:0] d_w_strb,
output logic  d_w_last,
input logic  d_b_valid,
output logic  d_b_ready,
input logic [3:0] d_b_id,
input logic [1:0] d_b_resp,
input logic  d_r_valid,
output logic  d_r_ready,
input logic [127:0] d_r_data,
input logic  d_r_last,
input logic [3:0] d_r_id,
input logic [1:0] d_r_resp,
input logic  fetch_enable_i,
input logic  boot_load_i,
input logic [11:0] boot_word_i,
input logic [31:0] boot_data_i,
input logic  dm_rst_ni,
input logic  jtag_tck_i,
input logic  jtag_tms_i,
input logic  jtag_trst_ni,
input logic  jtag_tdi_i,
output logic  jtag_tdo_o,
output logic  debug_halted_o,
output logic [31:0] fw_done_o,
output logic [31:0] fw_progress_o,
output logic [31:0] cpu_pc_o,
output logic  irq_o,
output logic [31:0] epoch_o,
output logic  protocol_fault_o,
output logic  sram_fault_o,
output logic  fabric_fault_o,
output logic  dma_owned_o,
output logic [31:0] dma_ddr_reads_o,
output logic [31:0] dma_ddr_writes_o,
output logic [31:0] dma_sram_reads_o,
output logic [31:0] dma_sram_writes_o
);
logic  cmd_valid_i;
logic  cmd_ready_o;
logic [1535:0] cmd_data_i;
logic  cpl_valid_o;
logic  cpl_ready_i;
logic [511:0] cpl_data_o;
logic  cfg_valid_i;
logic  cfg_ready_o;
logic  cfg_error_o;
logic [2:0] cfg_slot_i;
logic [63:0] cfg_base_i;
logic [63:0] cfg_size_i;
logic  cfg_read_i;
logic  cfg_write_i;
logic  soft_reset_i;
logic  reset_ready_o;
logic  quiesce_o;
logic  faulted_o;
logic  epoch_exhausted_o;
logic  quiesce_ack_o;
logic  quiescent_o;
logic  isolation_req_o;
logic  fabric_quiet_o;
logic  sram_quiet_o;
logic  sram_stop_ack_o;
logic  h_aw_valid;
logic  h_aw_ready;
logic [63:0] h_aw_addr;
logic [7:0] h_aw_len;
logic [2:0] h_aw_size;
logic [1:0] h_aw_burst;
logic [3:0] h_aw_id;
logic  h_aw_lock;
logic  h_ar_valid;
logic  h_ar_ready;
logic [63:0] h_ar_addr;
logic [7:0] h_ar_len;
logic [2:0] h_ar_size;
logic [1:0] h_ar_burst;
logic [3:0] h_ar_id;
logic  h_ar_lock;
logic  h_w_valid;
logic  h_w_ready;
logic [127:0] h_w_data;
logic [15:0] h_w_strb;
logic  h_w_last;
logic  h_b_valid;
logic  h_b_ready;
logic [3:0] h_b_id;
logic [1:0] h_b_resp;
logic  h_r_valid;
logic  h_r_ready;
logic [127:0] h_r_data;
logic  h_r_last;
logic [3:0] h_r_id;
logic [1:0] h_r_resp;
logic dm_reset_req,bridge_quiet,warm_block,warm_flush,warm_soft;
logic control_soft;
r0_warm_reset warm_reset(
 .clk_i,.rst_ni,.dm_req_i(dm_reset_req),.global_req_i(warm_reset_req_i),
 .reset_ready_i(reset_ready_o),.epoch_i(epoch_o),.r0_quiet_i(quiescent_o),
 .fabric_quiet_i(fabric_quiet_o),.sram_quiet_i(sram_quiet_o),.bridge_quiet_i(bridge_quiet),
 .dma_owned_i(dma_owned_o),.protocol_fault_i(protocol_fault_o),.fabric_fault_i(fabric_fault_o),
 .sram_fault_i(sram_fault_o),.epoch_exhausted_i(epoch_exhausted_o),
 .block_o(warm_block),.flush_o(warm_flush),.soft_reset_o(warm_soft),
 .busy_o(warm_reset_busy_o),.ack_o(warm_reset_ack_o),.count_o(warm_reset_count_o),.cause_o(warm_reset_cause_o));
assign soft_reset_i=warm_soft||(control_soft&&!warm_block);
r0_ddr_sram_subsystem memory(
.clk_i(clk_i),
.rst_ni(rst_ni),
.cmd_valid_i(cmd_valid_i&&!warm_block),
.cmd_ready_o(cmd_ready_o),
.cmd_data_i(cmd_data_i),
.cpl_valid_o(cpl_valid_o),
.cpl_ready_i(cpl_ready_i&&!warm_block),
.cpl_data_o(cpl_data_o),
.cfg_valid_i(cfg_valid_i&&!warm_block),
.cfg_ready_o(cfg_ready_o),
.cfg_error_o(cfg_error_o),
.cfg_slot_i(cfg_slot_i),
.cfg_base_i(cfg_base_i),
.cfg_size_i(cfg_size_i),
.cfg_read_i(cfg_read_i),
.cfg_write_i(cfg_write_i),
.soft_reset_i(soft_reset_i),
.reset_ready_o(reset_ready_o),
.quiesce_o(quiesce_o),
.epoch_o(epoch_o),
.faulted_o(faulted_o),
.epoch_exhausted_o(epoch_exhausted_o),
.quiesce_ack_o(quiesce_ack_o),
.quiescent_o(quiescent_o),
.protocol_fault_o(protocol_fault_o),
.isolation_req_o(isolation_req_o),
.bus_isolated_i(bus_isolated_i),
.mem_ready_i(mem_ready_i),
.dma_permit_i(dma_permit_i),
.fabric_quiet_o(fabric_quiet_o),
.sram_quiet_o(sram_quiet_o),
.sram_stop_ack_o(sram_stop_ack_o),
.sram_fault_o(sram_fault_o),
.fabric_fault_o(fabric_fault_o),
.dma_owned_o(dma_owned_o),
.dma_ddr_reads_o(dma_ddr_reads_o),
.dma_ddr_writes_o(dma_ddr_writes_o),
.dma_sram_reads_o(dma_sram_reads_o),
.dma_sram_writes_o(dma_sram_writes_o),
.h_aw_valid(h_aw_valid),
.h_aw_ready(h_aw_ready),
.h_aw_addr(h_aw_addr),
.h_aw_len(h_aw_len),
.h_aw_size(h_aw_size),
.h_aw_burst(h_aw_burst),
.h_aw_id(h_aw_id),
.h_aw_lock(h_aw_lock),
.h_ar_valid(h_ar_valid),
.h_ar_ready(h_ar_ready),
.h_ar_addr(h_ar_addr),
.h_ar_len(h_ar_len),
.h_ar_size(h_ar_size),
.h_ar_burst(h_ar_burst),
.h_ar_id(h_ar_id),
.h_ar_lock(h_ar_lock),
.h_w_valid(h_w_valid),
.h_w_ready(h_w_ready),
.h_w_data(h_w_data),
.h_w_strb(h_w_strb),
.h_w_last(h_w_last),
.h_b_valid(h_b_valid),
.h_b_ready(h_b_ready),
.h_b_id(h_b_id),
.h_b_resp(h_b_resp),
.h_r_valid(h_r_valid),
.h_r_ready(h_r_ready),
.h_r_data(h_r_data),
.h_r_last(h_r_last),
.h_r_id(h_r_id),
.h_r_resp(h_r_resp),
.d_aw_valid(d_aw_valid),
.d_aw_ready(d_aw_ready),
.d_aw_addr(d_aw_addr),
.d_aw_len(d_aw_len),
.d_aw_size(d_aw_size),
.d_aw_burst(d_aw_burst),
.d_aw_id(d_aw_id),
.d_aw_lock(d_aw_lock),
.d_ar_valid(d_ar_valid),
.d_ar_ready(d_ar_ready),
.d_ar_addr(d_ar_addr),
.d_ar_len(d_ar_len),
.d_ar_size(d_ar_size),
.d_ar_burst(d_ar_burst),
.d_ar_id(d_ar_id),
.d_ar_lock(d_ar_lock),
.d_w_valid(d_w_valid),
.d_w_ready(d_w_ready),
.d_w_data(d_w_data),
.d_w_strb(d_w_strb),
.d_w_last(d_w_last),
.d_b_valid(d_b_valid),
.d_b_ready(d_b_ready),
.d_b_id(d_b_id),
.d_b_resp(d_b_resp),
.d_r_valid(d_r_valid),
.d_r_ready(d_r_ready),
.d_r_data(d_r_data),
.d_r_last(d_r_last),
.d_r_id(d_r_id),
.d_r_resp(d_r_resp),
// E91 decoder client: not used by the CPU subsystem (idle, as before E91).
.decoder_allow_i(1'b0),.arb_generation_i(32'd0),.dec_start_valid_i(1'b0),.dec_start_ready_o(),
.dec_k_i(10'd0),.dec_generation_i(32'd0),.dec_done_valid_o(),.dec_done_ready_i(1'b0),.dec_done_error_o(),
.dec_done_generation_o(),.dec_halted_o(),.arb_quiet_o(),.dec_native_reads_o(),.dec_native_writes_o()
);
r0_cpu_control control(
.warm_hold_i(warm_block),.warm_flush_i(warm_flush),.warm_count_i(warm_reset_count_o),.warm_cause_i(warm_reset_cause_o),
.ndmreset_o(dm_reset_req),.bridge_quiet_o(bridge_quiet),
.clk_i(clk_i),
.rst_ni(rst_ni),
.fetch_enable_i(fetch_enable_i),
.boot_load_i(boot_load_i),
.boot_word_i(boot_word_i),
.boot_data_i(boot_data_i),
.dm_rst_ni(dm_rst_ni),
.jtag_tck_i(jtag_tck_i),
.jtag_tms_i(jtag_tms_i),
.jtag_trst_ni(jtag_trst_ni),
.jtag_tdi_i(jtag_tdi_i),
.jtag_tdo_o(jtag_tdo_o),
.debug_halted_o(debug_halted_o),
.fw_done_o(fw_done_o),
.fw_progress_o(fw_progress_o),
.cpu_pc_o(cpu_pc_o),
.irq_o(irq_o),
.cmd_valid_i(cmd_valid_i),
.cmd_ready_o(cmd_ready_o),
.cmd_data_i(cmd_data_i),
.cpl_valid_o(cpl_valid_o),
.cpl_ready_i(cpl_ready_i),
.cpl_data_o(cpl_data_o),
.cfg_valid_i(cfg_valid_i),
.cfg_ready_o(cfg_ready_o),
.cfg_error_o(cfg_error_o),
.cfg_slot_i(cfg_slot_i),
.cfg_base_i(cfg_base_i),
.cfg_size_i(cfg_size_i),
.cfg_read_i(cfg_read_i),
.cfg_write_i(cfg_write_i),
.soft_reset_i(control_soft),
.reset_ready_o(reset_ready_o),
.quiesce_o(quiesce_o),
.epoch_o(epoch_o),
.faulted_o(faulted_o),
.epoch_exhausted_o(epoch_exhausted_o),
.quiesce_ack_o(quiesce_ack_o),
.quiescent_o(quiescent_o),
.protocol_fault_o(protocol_fault_o),
.isolation_req_o(isolation_req_o),
.mem_ready_i(mem_ready_i),
.fabric_quiet_o(fabric_quiet_o),
.sram_quiet_o(sram_quiet_o),
.sram_stop_ack_o(sram_stop_ack_o),
.sram_fault_o(sram_fault_o),
.fabric_fault_o(fabric_fault_o),
.dma_owned_o(dma_owned_o),
.dma_ddr_reads_o(dma_ddr_reads_o),
.dma_ddr_writes_o(dma_ddr_writes_o),
.dma_sram_reads_o(dma_sram_reads_o),
.dma_sram_writes_o(dma_sram_writes_o),
.h_aw_valid(h_aw_valid),
.h_aw_ready(h_aw_ready),
.h_aw_addr(h_aw_addr),
.h_aw_len(h_aw_len),
.h_aw_size(h_aw_size),
.h_aw_burst(h_aw_burst),
.h_aw_id(h_aw_id),
.h_aw_lock(h_aw_lock),
.h_ar_valid(h_ar_valid),
.h_ar_ready(h_ar_ready),
.h_ar_addr(h_ar_addr),
.h_ar_len(h_ar_len),
.h_ar_size(h_ar_size),
.h_ar_burst(h_ar_burst),
.h_ar_id(h_ar_id),
.h_ar_lock(h_ar_lock),
.h_w_valid(h_w_valid),
.h_w_ready(h_w_ready),
.h_w_data(h_w_data),
.h_w_strb(h_w_strb),
.h_w_last(h_w_last),
.h_b_valid(h_b_valid),
.h_b_ready(h_b_ready),
.h_b_id(h_b_id),
.h_b_resp(h_b_resp),
.h_r_valid(h_r_valid),
.h_r_ready(h_r_ready),
.h_r_data(h_r_data),
.h_r_last(h_r_last),
.h_r_id(h_r_id),
.h_r_resp(h_r_resp)
);
endmodule
