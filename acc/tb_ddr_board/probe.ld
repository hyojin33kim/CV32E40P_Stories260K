ENTRY(_start)
SECTIONS { . = 0x01000080; .text : { *(.text*) } }
