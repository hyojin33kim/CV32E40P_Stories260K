// Expected RISC-V exception flags (fflags: NV=0x10 DZ=0x08 OF=0x04 UF=0x02 NX=0x01) for the vectors of fpga/xsim/fpu_vectors.py (V-F2).
// usage: fpu_flags_expect vec.hex > expect_flags.hex      (one 2-digit hex per line)
// ADD, SUB, MUL, DIV, SQRT, I2F: the flags of the host's IEEE-754 binary32 arithmetic (x86-64 SSE: round to nearest even, tininess detected after
// rounding, as RISC-V; underflow only when tiny AND inexact). FLT is a signalling compare: NV when either operand is NaN. F2I (rtz): NV for NaN and
// for values outside the int32 range (including +-Inf), NX when an in-range value is not an integer. Operations are done on volatile operands with -O0.
// Build: cc -O0 -frounding-math -msse2 -mfpmath=sse fpu_flags_expect.c -lm
#include <fenv.h>
#include <math.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#pragma STDC FENV_ACCESS ON
static float u2f(uint32_t u) { float f; memcpy(&f, &u, 4); return f; }
static unsigned fl(void) {
    int e = fetestexcept(FE_ALL_EXCEPT); unsigned r = 0;
    if (e & FE_INVALID) r |= 0x10; if (e & FE_DIVBYZERO) r |= 0x08; if (e & FE_OVERFLOW) r |= 0x04; if (e & FE_UNDERFLOW) r |= 0x02; if (e & FE_INEXACT) r |= 0x01;
    return r;
}
int main(int argc, char** argv) {
    FILE* f = fopen(argv[1], "r"); if (!f) return 2;
    unsigned op, a, b, c, fg;
    while (fscanf(f, "%x %x %x %x %x\n", &op, &a, &b, &c, &fg) == 5) {
        volatile float x = u2f(a), y = u2f(b), z = u2f(c), r = 0; volatile int ir; unsigned out = 0;
        feclearexcept(FE_ALL_EXCEPT);
        switch (op & 0x3f) {
            case 0x02: r = y + z; out = fl(); break;
            case 0x12: r = y - z; out = fl(); break;
            case 0x03: r = x * y; out = fl(); break;
            case 0x04: r = x / y; out = fl(); break;
            case 0x05: r = sqrtf(x); out = fl(); break;
            case 0x08: out = (isnan(x) || isnan(y)) ? 0x10 : 0; break;
            case 0x0b: {   // F2I rtz
                if (isnan(x)) out = 0x10;
                else if (x >= 2147483648.0f || x < -2147483648.0f) out = 0x10;
                else if (x != truncf(x)) out = 0x01;
                break; }
            case 0x0c: ir = (int32_t)a; r = (float)ir; out = fl(); break;
            default: fprintf(stderr, "unknown op %x\n", op); return 3;
        }
        (void)r; printf("%02x\n", out);
    }
    return 0;
}
