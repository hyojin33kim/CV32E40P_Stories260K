ENTRY(_start)
SECTIONS {
 . = 0x01000000; .vectors : { *(.vectors) }
 . = 0x01000080; .text : { *(.text.start) *(.text*) *(.rodata*) }
 . = 0x02000000; .data : { *(.sdata*) *(.data*) } .bss : { *(.sbss*) *(.bss*) *(COMMON) }
}
