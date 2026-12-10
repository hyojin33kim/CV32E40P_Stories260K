# Run in a NEW directory prepared by prepare_ddr_board.sh.
# Usage: vivado -mode batch -source synth_board_ddr.tcl -tclargs synth|route
# Single-process flow: no concurrent per-IP synthesis runs, no bitstream/programming.
set stage [lindex $argv 0]
if {$stage ni {synth route}} {error "Expected stage synth or route"}
set_param general.maxThreads 2
source build_board_ddr.tcl
set_property synth_checkpoint_mode None [get_files board_ddr.bd]
generate_target all [get_files board_ddr.bd]
file mkdir out
synth_design -top board_ddr_wrapper -part xczu7ev-ffvc1156-2-e -include_dirs $incs -flatten_hierarchy rebuilt
write_checkpoint -force out/post_synth.dcp
report_utilization -file out/util_synth.rpt
report_utilization -hierarchical -hierarchical_depth 4 -file out/util_synth_hier.rpt
report_timing_summary -report_unconstrained -max_paths 10 -file out/timing_synth.rpt
report_clocks -file out/clocks_synth.rpt
check_timing -verbose -file out/check_timing_synth.rpt
report_drc -file out/drc_synth.rpt
# Fail closed if the retained wrapper/debug constraint or functional clock disappeared.
if {[llength [get_clocks -quiet ddr_jtag_tck]] != 1} {error "DDR TAP clock missing"}
set functional120 {}
foreach clk [get_clocks] {
    if {abs(double([get_property PERIOD $clk])-8.333333)<0.01} {lappend functional120 $clk}
}
if {[llength $functional120] == 0} {error "120MHz functional clock missing"}
set tap_cells [get_cells -hierarchical -filter {REF_NAME == dmi_jtag_tap}]
if {[llength $tap_cells] != 1} {error "Expected one synthesized pin TAP"}
puts "DDR_BOARD_SYNTH_COMPLETE; physical timing closure not established"
if {$stage eq "route"} {
    opt_design
    place_design
    phys_opt_design
    route_design
    write_checkpoint -force out/post_route.dcp
    report_timing_summary -report_unconstrained -max_paths 10 -file out/timing_route.rpt
    report_utilization -file out/util_route.rpt
    report_clocks -file out/clocks_route.rpt
    check_timing -verbose -file out/check_timing_route.rpt
    report_drc -file out/drc_route.rpt
    puts "DDR_BOARD_ROUTE_COMPLETE; review timing/DRC before claiming closure"
}
exit
