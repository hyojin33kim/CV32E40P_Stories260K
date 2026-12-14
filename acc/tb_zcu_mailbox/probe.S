// PS publishes an owned DDR mailbox; real RV32 CPU transforms opaque u32 words.
// DONE is followed by host STOP/drain/invalidate; this is not PHY switching.
.section .text
.globl _start
_start:
  li s0, 0x1000
  lw t0, 0(s0)
  li t1, 0x4d424f58
  bne t0, t1, bad
  lw s1, 4(s0)
  lw s2, 8(s0)
  beqz s2, bad
#ifndef MUT_MAILBOX_BOUND
  li t1, 5120
  bltu t1, s2, bad
#endif
  li s3, 0x2000
  li s4, 0x10000
  li s5, 0xa5a5a5a5
  li s6, 0
  li s7, 0
loop:
  lw t0, 0(s3)
#ifndef MUT_MAILBOX_XOR
  xor t0, t0, s1
#endif
  xor t0, t0, s5
  add t0, t0, s6
#ifdef MUT_MAILBOX_OUT
  sw t0, 0(s3)
#else
  sw t0, 0(s4)
#endif
  add s7, s7, t0
#ifdef MUT_MAILBOX_STRIDE
  addi s3, s3, 8
#else
  addi s3, s3, 4
#endif
  addi s4, s4, 4
  addi s6, s6, 1
  bltu s6, s2, loop
  sw s7, 20(s0)
  sw s6, 24(s0)
  fence rw,rw
#ifdef MUT_MAILBOX_ACK
  addi s1, s1, 1
#endif
  sw s1, 16(s0)
  fence rw,rw
  li t0, 0x77dd0001
  j done
bad:
  li t0, 0x77dddead
done:
  li t1, 0x20000000
  sw t0, 0(t1)
1:j 1b
