# E51 steps1-4: generate and validate ONLY. No synthesis, implementation or programming.
# Source in an empty Windows-visible work directory created by prepare_ddr_board.sh.
create_project board_ddr ./board_ddr_proj -part xczu7ev-ffvc1156-2-e
set boards [get_board_parts -quiet *zcu104*]
if {[llength $boards]==0} {error "ZCU104 board preset missing; install/choose the validated board files first"}
set_property board_part [lindex $boards end] [current_project]
set fh [open files.tcl r]
set sources {};set inc_dirs {}
foreach line [split [read $fh] "\n"] {
    if {[string match "read_verilog*" $line]} {lappend sources [file normalize [lindex $line end]]}
    if {[string match "set inc_dirs*" $line]} {eval $line}
}
close $fh
lappend sources [file normalize chip_axi_ddr_board_wrap.v]
add_files -norecurse $sources
set incs {};foreach d $inc_dirs {lappend incs [file normalize $d]}
set_property include_dirs $incs [current_fileset]
set headers {}
foreach d $inc_dirs {foreach h [glob -nocomplain $d/*.svh $d/common_cells/*.svh] {lappend headers $h}}
if {[llength $headers]} {add_files -norecurse $headers;set_property file_type {Verilog Header} [get_files $headers]}
add_files -fileset constrs_1 -norecurse board_ddr.xdc
update_compile_order -fileset sources_1
create_bd_design board_ddr
set ps [create_bd_cell -type ip -vlnv xilinx.com:ip:zynq_ultra_ps_e zynq]
apply_bd_automation -rule xilinx.com:bd_rule:zynq_ultra_ps_e -config {apply_board_preset "1"} $ps
set_property -dict [list \
    CONFIG.PSU__USE__M_AXI_GP0 {1} CONFIG.PSU__USE__M_AXI_GP1 {0} CONFIG.PSU__USE__M_AXI_GP2 {0} \
    CONFIG.PSU__USE__S_AXI_GP0 {0} CONFIG.PSU__USE__S_AXI_GP1 {0} CONFIG.PSU__USE__S_AXI_GP2 {1} \
    CONFIG.PSU__USE__S_AXI_GP3 {0} CONFIG.PSU__USE__S_AXI_GP4 {0} CONFIG.PSU__USE__S_AXI_GP5 {0} CONFIG.PSU__USE__S_AXI_GP6 {0} \
    CONFIG.PSU__SAXIGP2__DATA_WIDTH {128} CONFIG.PSU__USE_DIFF_RW_CLK_GP2 {0} \
    CONFIG.PSU__FPGA_PL0_ENABLE {1} CONFIG.PSU__CRL_APB__PL0_REF_CTRL__FREQMHZ {100} \
    CONFIG.PSU__GPIO_EMIO__PERIPHERAL__ENABLE {1} CONFIG.PSU__GPIO_EMIO__PERIPHERAL__IO {5} \
    CONFIG.PSU__USE__IRQ0 {1}] $ps
set actual [get_property CONFIG.PSU__CRL_APB__PL0_REF_CTRL__ACT_FREQMHZ $ps]
puts "DDR_BOARD_PL0_ACTUAL_MHZ=$actual"
if {abs(double($actual)-100.0)>0.01} {error "Requested100MHz not achieved; PS clock configuration needs review before a build"}
set chip [create_bd_cell -type module -reference chip_axi_ddr_board_wrap chip_ddr]
set ctrl [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect ctrl_ic]
set data [create_bd_cell -type ip -vlnv xilinx.com:ip:smartconnect ddr_ic]
foreach ic [list $ctrl $data] {set_property -dict [list CONFIG.NUM_SI {1} CONFIG.NUM_MI {1}] $ic}
connect_bd_intf_net [get_bd_intf_pins zynq/M_AXI_HPM0_FPD] [get_bd_intf_pins ctrl_ic/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins ctrl_ic/M00_AXI] [get_bd_intf_pins chip_ddr/s_axi]
connect_bd_intf_net [get_bd_intf_pins chip_ddr/m_axi] [get_bd_intf_pins ddr_ic/S00_AXI]
connect_bd_intf_net [get_bd_intf_pins ddr_ic/M00_AXI] [get_bd_intf_pins zynq/S_AXI_HP0_FPD]
set pll [create_bd_cell -type ip -vlnv xilinx.com:ip:clk_wiz pl_clock]
set_property -dict [list CONFIG.PRIM_IN_FREQ {100.000} CONFIG.CLKOUT1_REQUESTED_OUT_FREQ {120.000} CONFIG.RESET_TYPE {ACTIVE_LOW} CONFIG.USE_LOCKED {true}] $pll
connect_bd_net [get_bd_pins zynq/pl_clk0] [get_bd_pins pl_clock/clk_in1]
connect_bd_net [get_bd_pins zynq/pl_resetn0] [get_bd_pins pl_clock/resetn]
set reset [create_bd_cell -type ip -vlnv xilinx.com:ip:proc_sys_reset reset_120]

set zero [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconstant const0]
set_property CONFIG.CONST_VAL {0} $zero
connect_bd_net [get_bd_pins pl_clock/clk_out1] [get_bd_pins chip_ddr/clk] \
    [get_bd_pins ctrl_ic/aclk] [get_bd_pins ddr_ic/aclk] [get_bd_pins reset_120/slowest_sync_clk] \
    [get_bd_pins zynq/maxihpm0_fpd_aclk] [get_bd_pins zynq/saxihp0_fpd_aclk]
connect_bd_net [get_bd_pins zynq/pl_resetn0] [get_bd_pins reset_120/ext_reset_in]
connect_bd_net [get_bd_pins const0/dout] [get_bd_pins reset_120/aux_reset_in] [get_bd_pins reset_120/mb_debug_sys_rst]
connect_bd_net [get_bd_pins pl_clock/locked] [get_bd_pins reset_120/dcm_locked]
connect_bd_net [get_bd_pins reset_120/peripheral_aresetn] [get_bd_pins chip_ddr/rst_n] [get_bd_pins ctrl_ic/aresetn] [get_bd_pins ddr_ic/aresetn]
connect_bd_net [get_bd_pins chip_ddr/done] [get_bd_pins zynq/pl_ps_irq0]
# PS EMIO0=TCK,1=TMS,2=TRSTn,3=TDI; EMIO4=TDO input. No BSCANE2/FPGA TAP.
set gpio_in [create_bd_cell -type ip -vlnv xilinx.com:ip:xlconcat gpio_inputs]
set_property CONFIG.NUM_PORTS {5} $gpio_in
set names {jtag_tck jtag_tms jtag_trst_n jtag_tdi}
for {set i 0} {$i<4} {incr i} {
    set slice [create_bd_cell -type ip -vlnv xilinx.com:ip:xlslice gpio_out_$i]
    set_property -dict [list CONFIG.DIN_WIDTH {5} CONFIG.DIN_FROM $i CONFIG.DIN_TO $i CONFIG.DOUT_WIDTH {1}] $slice
    connect_bd_net [get_bd_pins zynq/emio_gpio_o] [get_bd_pins gpio_out_$i/Din]
    connect_bd_net [get_bd_pins gpio_out_$i/Dout] [get_bd_pins chip_ddr/[lindex $names $i]] [get_bd_pins gpio_inputs/In$i]
}
connect_bd_net [get_bd_pins chip_ddr/jtag_tdo] [get_bd_pins gpio_inputs/In4]
connect_bd_net [get_bd_pins gpio_inputs/dout] [get_bd_pins zynq/emio_gpio_i]
set ctrl_seg [get_bd_addr_segs -of_objects [get_bd_intf_pins chip_ddr/s_axi]]
set data_space [get_bd_addr_spaces -of_objects [get_bd_intf_pins chip_ddr/m_axi]]
set ddr_seg [get_bd_addr_segs -of_objects [get_bd_intf_pins zynq/S_AXI_HP0_FPD] -filter {NAME =~ *DDR_LOW}]
if {[llength $ctrl_seg]!=1 || [llength $data_space]!=1 || [llength $ddr_seg]!=1} {error "Unexpected AXI address objects; do not guess a DDR segment"}
assign_bd_address -offset 0xA0000000 -range 64M -target_address_space [get_bd_addr_spaces zynq/Data] $ctrl_seg
assign_bd_address -offset 0x00000000 -range 2G -target_address_space $data_space $ddr_seg
validate_bd_design
# Validate propagated values rather than attempting to write read-only reset properties.
set reset_high [get_property CONFIG.C_EXT_RESET_HIGH $reset]
set freq [get_property CONFIG.FREQ_HZ [get_bd_pins pl_clock/clk_out1]]
set width [get_property CONFIG.PSU__SAXIGP2__DATA_WIDTH $ps]
puts "DDR_BOARD_RESET_HIGH=$reset_high CLOCK_HZ=$freq HP0_DATA_WIDTH=$width"
if {$reset_high!=0 || $freq!=120000000 || $width!=128} {error "Board reset/clock/HP0 contract mismatch"}
save_bd_design
make_wrapper -files [get_files board_ddr.bd] -top
add_files -norecurse [glob ./board_ddr_proj/board_ddr.gen/sources_1/bd/board_ddr/hdl/board_ddr_wrapper.v]
set_property top board_ddr_wrapper [current_fileset]
update_compile_order -fileset sources_1
puts "DDR_BOARD_BD_VALIDATED_ONLY; no synthesis/implementation/bitstream"
