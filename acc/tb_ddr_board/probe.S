// Minimal RV32 CPU -> DDR write/read -> local SRAM result -> DONE.
// Registers/addresses deliberately avoid model constants and use the P2 2MiB/128KiB map.
.section .text
.globl _start
_start:
  li t0, 0x100
  li t1, 0x12345678
  sw t1, 0(t0)
  lw t2, 0(t0)
  li t3, 0x00200100
  sw t2, 0(t3)
  li t4, 0x20000000
  sw t2, 0(t4)
1: j 1b
