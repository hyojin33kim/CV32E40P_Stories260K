# Generated only for board_ddr. Real TAP TCK is bit-banged through PS EMIO, max1MHz.
# Fail instead of silently passing an unconstrained/renamed debug clock.
set tap_pins [get_pins -hierarchical -filter {REF_PIN_NAME == jtag_tck && NAME =~ *chip_ddr*}]
if {[llength $tap_pins] != 1} {error "Expected one retained DDR wrapper JTAG clock pin; inspect synthesized hierarchy"}
create_clock -name ddr_jtag_tck -period 1000.0 $tap_pins
set functional_clocks [remove_from_collection [get_clocks] [get_clocks ddr_jtag_tck]]
if {[llength $functional_clocks] == 0} {error "PS/PL functional clock constraint missing"}
set_clock_groups -asynchronous -group [get_clocks ddr_jtag_tck] -group $functional_clocks
