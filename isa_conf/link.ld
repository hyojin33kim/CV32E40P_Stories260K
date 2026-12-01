/* riscv-arch-test image for sim.cpp: code at 0x01000080 (the CPU boot address), data and signature below 2 MiB so that the 2 MiB dump contains them */
OUTPUT_ARCH( "riscv" )
ENTRY(rvtest_entry_point)
SECTIONS
{
  . = 0x01000080;
  .text.init : { *(.text.init) }
  . = ALIGN(0x100);
  .text : { *(.text) }
  _etext = .;
  . = 0x00100000;
  .tohost : { *(.tohost) }
  . = ALIGN(0x1000);
  .data : { *(.data) }
  .data.string : { *(.data.string) }
  _edata = .;
  .bss : { *(.bss) }
  _end = .;
}
