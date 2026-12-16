// RV32 firmware control plane for the common E86 memory subsystem.
// Boot/data memories remain accessible independently of DDR readiness.
module r0_cpu_control(
input logic clk_i, input logic rst_ni, input logic fetch_enable_i,
input logic boot_load_i,
input logic [11:0] boot_word_i,
input logic [31:0] boot_data_i,
input logic dm_rst_ni,
input logic warm_hold_i,warm_flush_i,
input logic [31:0] warm_count_i,warm_cause_i,
output logic ndmreset_o,bridge_quiet_o,
input logic jtag_tck_i, input logic jtag_tms_i, input logic jtag_trst_ni, input logic jtag_tdi_i,
output logic jtag_tdo_o, output logic debug_halted_o,
output logic [31:0] fw_done_o, output logic [31:0] fw_progress_o, output logic [31:0] cpu_pc_o,
output logic irq_o,
output logic  cmd_valid_i,
input logic  cmd_ready_o,
output logic [1535:0] cmd_data_i,
input logic  cpl_valid_o,
output logic  cpl_ready_i,
input logic [511:0] cpl_data_o,
output logic  cfg_valid_i,
input logic  cfg_ready_o,
input logic  cfg_error_o,
output logic [2:0] cfg_slot_i,
output logic [63:0] cfg_base_i,
output logic [63:0] cfg_size_i,
output logic  cfg_read_i,
output logic  cfg_write_i,
output logic  soft_reset_i,
input logic  reset_ready_o,
input logic  quiesce_o,
input logic [31:0] epoch_o,
input logic  faulted_o,
input logic  epoch_exhausted_o,
input logic  quiesce_ack_o,
input logic  quiescent_o,
input logic  protocol_fault_o,
input logic  isolation_req_o,
input logic mem_ready_i,
input logic  fabric_quiet_o,
input logic  sram_quiet_o,
input logic  sram_stop_ack_o,
input logic  sram_fault_o,
input logic  fabric_fault_o,
input logic  dma_owned_o,
input logic [31:0] dma_ddr_reads_o,
input logic [31:0] dma_ddr_writes_o,
input logic [31:0] dma_sram_reads_o,
input logic [31:0] dma_sram_writes_o,
output logic  h_aw_valid,
input logic  h_aw_ready,
output logic [63:0] h_aw_addr,
output logic [7:0] h_aw_len,
output logic [2:0] h_aw_size,
output logic [1:0] h_aw_burst,
output logic [3:0] h_aw_id,
output logic  h_aw_lock,
output logic  h_ar_valid,
input logic  h_ar_ready,
output logic [63:0] h_ar_addr,
output logic [7:0] h_ar_len,
output logic [2:0] h_ar_size,
output logic [1:0] h_ar_burst,
output logic [3:0] h_ar_id,
output logic  h_ar_lock,
output logic  h_w_valid,
input logic  h_w_ready,
output logic [127:0] h_w_data,
output logic [15:0] h_w_strb,
output logic  h_w_last,
input logic  h_b_valid,
output logic  h_b_ready,
input logic [3:0] h_b_id,
input logic [1:0] h_b_resp,
input logic  h_r_valid,
output logic  h_r_ready,
input logic [127:0] h_r_data,
input logic  h_r_last,
input logic [3:0] h_r_id,
input logic [1:0] h_r_resp
);
localparam logic [31:0] CSR=32'h30010000, DM=32'h1a110000;
logic [31:0] imem[4096],dmem[4096];
logic [1535:0] desc_q;
logic irq_enable_q, cfg_read_q,cfg_write_q,bus_error_q;
logic [2:0] slot_q;
logic [63:0] base_q,size_q;
logic [31:0] irq_vector;
logic core_rst_n,debug_req,ir,ig,iv,dr,dg,dv,dw;
logic [31:0] ia,idata,da,wd,rd;
logic [3:0] be;
logic [31:0] dm_addr,dm_wdata,dm_rdata;
logic [3:0] dm_be;
logic dm_req,dm_we,dm_gnt,dm_rvalid,dm_pending_q,dm_from_data_q;
logic i_dm,d_dm,d_busy_q;
logic [31:0] address_q,write_q;
logic [3:0] be_q;
typedef enum logic[2:0] {IDLE,AW,W,B,AR,R} state_t;
state_t state_q;
assign core_rst_n=rst_ni&&!warm_hold_i;
assign bridge_quiet_o=state_q==IDLE;
assign cpu_pc_o=ia;
assign irq_o=irq_enable_q&&cpl_valid_o&&!warm_hold_i;
`ifdef MUT_CPU_IRQ
assign irq_vector=0;
`else
assign irq_vector={15'd0,irq_o,16'd0};
`endif
cv32e40p_top #(.FPU(1),.FPU_ADDMUL_LAT(4),.FPU_OTHERS_LAT(4)) cpu(
 .clk_i,.rst_ni(core_rst_n),.pulp_clock_en_i(1'b1),.scan_cg_en_i(!core_rst_n),
 .boot_addr_i(32'h01000080),.mtvec_addr_i(32'h01000000),.hart_id_i(32'd0),
 .dm_halt_addr_i(DM+32'h800),.dm_exception_addr_i(DM+32'h810),
 .instr_req_o(ir),.instr_gnt_i(ig),.instr_rvalid_i(iv),.instr_addr_o(ia),.instr_rdata_i(idata),
 .data_req_o(dr),.data_gnt_i(dg),.data_rvalid_i(dv),.data_we_o(dw),.data_be_o(be),
 .data_addr_o(da),.data_wdata_o(wd),.data_rdata_i(rd),
 .irq_i(irq_vector),.irq_ack_o(),.irq_id_o(),.debug_req_i(debug_req),
 .debug_havereset_o(),.debug_running_o(),.debug_halted_o,
 .fetch_enable_i,.core_sleep_o());
assign i_dm=ia[31:12]==DM[31:12];
assign d_dm=da[31:12]==DM[31:12];
assign dm_req=!warm_hold_i&&!dm_pending_q&&((dr&&!d_busy_q&&d_dm)||(ir&&!iv&&i_dm));
assign dm_addr=(dr&&!d_busy_q&&d_dm)?da:ia;
assign dm_we=dr&&!d_busy_q&&d_dm&&dw;
assign dm_be=(dr&&!d_busy_q&&d_dm)?be:4'hf;
assign dm_wdata=wd;
assign ig=!warm_hold_i&&ir&&!iv&&(i_dm ? (dm_req&&dm_gnt&&!(dr&&!d_busy_q&&d_dm)) : 1'b1);
assign dg=!warm_hold_i&&dr&&!d_busy_q&&(d_dm ? dm_req&&dm_gnt : state_q==IDLE);
logic [31:0] local_rdata;
logic local_req,memory_req,csr_req;
assign memory_req=(da[31:20]==12'h100)||(da[31:20]==12'h200);
assign csr_req=da[31:12]==CSR[31:12];
assign local_req=dr&&dg&&!d_dm&&!memory_req;
always_comb begin
 local_rdata=32'hbad00001;
 if(32'(da[31:14])==(32'h02000000>>14))local_rdata=dmem[da[13:2]];
 if(csr_req) begin
  local_rdata=0;
  case(da[11:2])
   10'h001:local_rdata={22'd0,bus_error_q,cfg_error_o,epoch_exhausted_o,protocol_fault_o,fabric_fault_o,sram_fault_o,mem_ready_i,dma_owned_o,cpl_valid_o,cmd_ready_o};
   10'h002:local_rdata=epoch_o;
   10'h003:local_rdata={31'd0,irq_enable_q};
   10'h004:local_rdata=warm_count_i;10'h005:local_rdata=warm_cause_i;
   10'h008:local_rdata={26'd0,cfg_write_q,cfg_read_q,slot_q,1'b0};
   10'h009:local_rdata=base_q[31:0];10'h00a:local_rdata=base_q[63:32];
   10'h00b:local_rdata=size_q[31:0];10'h00c:local_rdata=size_q[63:32];
   10'h010:local_rdata=fw_done_o;10'h011:local_rdata=fw_progress_o;
   default:begin
    if(da[11:2]>=10'h040&&da[11:2]<10'h070)local_rdata=desc_q[32*(int'(da[11:2])-64)+:32];
    if(da[11:2]>=10'h080&&da[11:2]<10'h090)local_rdata=cpl_valid_o ? cpl_data_o[32*(int'(da[11:2])-128)+:32] : 0;
`ifdef MUT_CPU_CQ
    if(da[11:0]==12'h210)local_rdata=32'hffffffff;
`endif
   end
  endcase
 end
end
`ifdef MUT_CPU_DESC
assign cmd_data_i=desc_q^1536'd1;
`else
assign cmd_data_i=desc_q;
`endif
assign cfg_slot_i=slot_q;assign cfg_base_i=base_q;assign cfg_size_i=size_q;
assign cfg_read_i=cfg_read_q;assign cfg_write_i=cfg_write_q;
assign h_aw_valid=state_q==AW;assign h_w_valid=state_q==W;assign h_b_ready=state_q==B;
assign h_ar_valid=state_q==AR;assign h_r_ready=state_q==R;
logic [63:0] mapped_addr;
`ifdef MUT_CPU_ADDR32
assign mapped_addr={32'd0,address_q&32'h000fffff};
`else
assign mapped_addr=(address_q[31:20]==12'h100 ? 64'h100000000 : 64'h400000000)+{44'd0,address_q[19:0]};
`endif
assign h_aw_addr=mapped_addr;assign h_ar_addr=mapped_addr;
assign h_aw_len=0;assign h_ar_len=0;assign h_aw_size=2;assign h_ar_size=2;
assign h_aw_burst=1;assign h_ar_burst=1;assign h_aw_id=0;assign h_ar_id=0;
assign h_aw_lock=0;assign h_ar_lock=0;assign h_w_last=1;
assign h_w_data={96'd0,write_q}<<(32*int'(address_q[3:2]));
assign h_w_strb={12'd0,be_q}<<address_q[3:0];
always_ff @(posedge clk_i) begin
 if(boot_load_i&&!fetch_enable_i)imem[boot_word_i]<=boot_data_i;
end
always_ff @(posedge clk_i or negedge rst_ni) begin
 if(!rst_ni) begin
  iv<=0;idata<=0;dv<=0;rd<=0;d_busy_q<=0;state_q<=IDLE;
  dm_pending_q<=0;dm_from_data_q<=0;
  desc_q<=0;irq_enable_q<=0;cfg_read_q<=0;cfg_write_q<=0;slot_q<=0;base_q<=0;size_q<=0;
  cmd_valid_i<=0;cpl_ready_i<=0;cfg_valid_i<=0;soft_reset_i<=0;
  fw_done_o<=0;fw_progress_o<=0;bus_error_q<=0;address_q<=0;write_q<=0;be_q<=0;
 end else begin
  iv<=0;dv<=0;cpl_ready_i<=0;cfg_valid_i<=0;soft_reset_i<=0;
`ifdef MUT_CPU_DOORBELL
  cmd_valid_i<=0;
`else
  if((cmd_valid_i&&cmd_ready_o)||warm_hold_i)cmd_valid_i<=0;
`endif
  if(dv)d_busy_q<=0;
  if(ir&&ig&&!i_dm)begin
   iv<=1;idata<=32'(ia[31:14])==(32'h01000000>>14) ? imem[ia[13:2]] : 32'h00000013;
  end
  if(dm_req&&dm_gnt)begin dm_pending_q<=1;dm_from_data_q<=dr&&!d_busy_q&&d_dm;end
  if(dm_pending_q&&dm_rvalid)begin
   dm_pending_q<=0;
   if(dm_from_data_q)begin dv<=1;rd<=dm_rdata;end
   else begin iv<=1;idata<=dm_rdata;end
  end
  if(dr&&dg)begin
   d_busy_q<=1;
   if(memory_req&&!d_dm)begin address_q<=da;write_q<=wd;be_q<=be;state_q<=dw?AW:AR;end
  end
  if(local_req) begin
   dv<=1;rd<=local_rdata;
   if(dw)begin
    if(32'(da[31:14])==(32'h02000000>>14))for(int b=0;b<4;b++)if(be[b])dmem[da[13:2]][8*b+:8]<=wd[8*b+:8];
    // Control writes require a complete aligned word; memory supports byte writes.
    if(csr_req&&be==4'hf&&da[1:0]==0)begin
     case(da[11:2])
      10'h000:begin
       `ifdef MUT_CPU_DOORBELL
       if(wd[0]&&cmd_ready_o&&!cmd_valid_i)cmd_valid_i<=1;
`else
       if(wd[0]&&!cmd_valid_i&&!dma_owned_o)cmd_valid_i<=1;
`endif
       if(wd[1]&&cpl_valid_o)cpl_ready_i<=1;
       if(wd[2]&&reset_ready_o)soft_reset_i<=1;
       if(wd[3]&&cfg_ready_o)cfg_valid_i<=1;
       if(wd[8])bus_error_q<=0;
      end
      10'h003:irq_enable_q<=wd[0];
      10'h008:begin slot_q<=wd[3:1];cfg_read_q<=wd[4];cfg_write_q<=wd[5];end
      10'h009:base_q[31:0]<=wd;10'h00a:base_q[63:32]<=wd;
      10'h00b:size_q[31:0]<=wd;10'h00c:size_q[63:32]<=wd;
      10'h010:fw_done_o<=wd;10'h011:fw_progress_o<=wd;
      default:if(da[11:2]>=10'h040&&da[11:2]<10'h070&&!dma_owned_o&&!cmd_valid_i)
       desc_q[32*(int'(da[11:2])-64)+:32]<=wd;
     endcase
    end
   end
  end
  if(warm_hold_i)begin
   iv<=0;dv<=0;cmd_valid_i<=0;cfg_valid_i<=0;cpl_ready_i<=0;soft_reset_i<=0;
   irq_enable_q<=0;dm_pending_q<=0;
  end
`ifdef MUT_WARM_BRIDGE_RESET
  if(warm_hold_i)state_q<=IDLE;
`endif
  case(state_q)
   AW:if(h_aw_ready)state_q<=W;
   W:if(h_w_ready)state_q<=B;
   B:if(h_b_valid)begin state_q<=IDLE;dv<=1;rd<=0;if(h_b_resp!=0)bus_error_q<=1;end
   AR:if(h_ar_ready)state_q<=R;
   R:if(h_r_valid)begin state_q<=IDLE;dv<=1;rd<=h_r_data[32*int'(address_q[3:2])+:32];if(h_r_resp!=0)bus_error_q<=1;end
   default:;
  endcase
  if(warm_flush_i)begin
   iv<=0;dv<=0;rd<=0;d_busy_q<=0;state_q<=IDLE;dm_pending_q<=0;dm_from_data_q<=0;
   desc_q<=0;irq_enable_q<=0;cfg_read_q<=0;cfg_write_q<=0;slot_q<=0;base_q<=0;size_q<=0;
   cmd_valid_i<=0;cpl_ready_i<=0;cfg_valid_i<=0;soft_reset_i<=0;
   fw_done_o<=0;fw_progress_o<=0;bus_error_q<=0;address_q<=0;write_q<=0;be_q<=0;
  end
 end
end
  // system bus access of the Debug Module: not connected to a memory; every access ends with a bus error (sberror), so a debugger that
  // tries it falls back to the program buffer instead of waiting for a response that never comes
  logic        sba_req, sba_rv_q;
  always_ff @(posedge clk_i or negedge dm_rst_ni)
    if (!dm_rst_ni) sba_rv_q <= 1'b0; else sba_rv_q <= sba_req;

  localparam dm::hartinfo_t HARTINFO = '{zero1: '0, nscratch: 4'd2, zero0: '0, dataaccess: 1'b1, datasize: dm::DataCount, dataaddr: dm::DataAddr};
  dm::dmi_req_t  dmi_req;
  dm::dmi_resp_t dmi_resp;
  logic dmi_req_valid, dmi_req_ready, dmi_resp_valid, dmi_resp_ready, dmi_rst_n, dm_active, tdo_oe;
  logic [0:0] dbg_req_v;
  logic sl_rvalid_unused;

  dm_obi_top #(.IdWidth(1), .NrHarts(1), .BusWidth(32), .DmBaseAddress(DM)) debug_module (
      .clk_i, .rst_ni(dm_rst_ni), .testmode_i(1'b0),
      .ndmreset_o, .dmactive_o(dm_active), .debug_req_o(dbg_req_v),
      .unavailable_i(!core_rst_n), .hartinfo_i(HARTINFO),
      .slave_req_i(dm_req), .slave_gnt_o(dm_gnt), .slave_we_i(dm_we), .slave_addr_i(dm_addr), .slave_be_i(dm_be), .slave_wdata_i(dm_wdata),
      .slave_aid_i(1'b0), .slave_rvalid_o(dm_rvalid), .slave_rdata_o(dm_rdata), .slave_rid_o(),
      .master_req_o(sba_req), .master_addr_o(), .master_we_o(), .master_wdata_o(), .master_be_o(),
      .master_gnt_i(1'b1), .master_rvalid_i(sba_rv_q), .master_err_i(1'b1), .master_other_err_i(1'b0), .master_rdata_i('0),
      .dmi_rst_ni(dmi_rst_n), .dmi_req_valid_i(dmi_req_valid), .dmi_req_ready_o(dmi_req_ready), .dmi_req_i(dmi_req),
      .dmi_resp_valid_o(dmi_resp_valid), .dmi_resp_ready_i(dmi_resp_ready), .dmi_resp_o(dmi_resp));
  assign debug_req = dbg_req_v[0];

  dmi_jtag #(.IdcodeValue(32'h00000db3)) i_dmi_jtag (
      .clk_i, .rst_ni(dm_rst_ni), .testmode_i(1'b0), .dmi_rst_no(dmi_rst_n),
      .dmi_req_o(dmi_req), .dmi_req_valid_o(dmi_req_valid), .dmi_req_ready_i(dmi_req_ready),
      .dmi_resp_i(dmi_resp), .dmi_resp_ready_o(dmi_resp_ready), .dmi_resp_valid_i(dmi_resp_valid),
      .tck_i(jtag_tck_i), .tms_i(jtag_tms_i), .trst_ni(jtag_trst_ni), .td_i(jtag_tdi_i), .td_o(jtag_tdo_o), .tdo_oe_o(tdo_oe));

endmodule
