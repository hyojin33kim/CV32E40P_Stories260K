/* DDR layout (docs/DDR_ARCH_PLAN.md P2): the external DDR window is 0 .. 0x200000 (weights, KV cache), the SRAM is 128 KiB at 0x200000 .. 0x220000:
   scratch and control block 0x200000 .. 0x210000, RoPE table 0x210000 .. 0x214000, rodata/data/bss/stack 0x214000 .. 0x220000. Build with -DSB=0x200000 -DKV_DDR. */
ENTRY(_start)
MEMORY { INST (rx) : ORIGIN = 0x01000080, LENGTH = 16K-128
 CTRL (rw) : ORIGIN = 0x00214000, LENGTH = 48K }
SECTIONS {
 .text : { *(.text.start) *(.text*) } > INST
 .rodata : { *(.rodata*) *(.srodata*) } > CTRL
 .data : { *(.data*) *(.sdata*) } > CTRL
 .bss (NOLOAD) : { . = ALIGN(4); __bss_start = .; *(.bss*) *(.sbss*) *(COMMON) . = ALIGN(4); __bss_end = .; } > CTRL
 __stack_top = ORIGIN(CTRL)+LENGTH(CTRL);
 ASSERT(__bss_end <= __stack_top-4096, "control SRAM overflow")
}
