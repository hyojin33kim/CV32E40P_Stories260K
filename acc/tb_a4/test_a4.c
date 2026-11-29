// V-A4: register interface boundaries of gemv_acc (0x3000_0000) and vfu (0x3000_0040) on the SoC sim.
// Designed behaviour (RTL: every register write and every start is handled only in state IDLE): writes while busy are ignored, a second start while
// busy is ignored, a CTRL value without the start bit does not start, writes to unused offsets change nothing.
// Scenario (ctrl word 0x1afff0), each one first runs the command once undisturbed (calibration: cycles c0) and then the scenario run:
//   1 GEMV: while busy write X_ADDR, W_ADDR, N, D, W_STRIDE, J_STRIDE and start again   -> result and cycles equal the calibration run
//   2 GEMV: idle CTRL writes without start (0x0, 0x2, 0x4, 0x6, 0x8, 0xfffffff0)         -> not busy, result buffer untouched, then a normal run is right
//   3 GEMV: idle writes to read-only and unused offsets (0x20, 0x28, 0x30, 0x34, 0x38, 0x3c) -> no effect on the next run
//   4 VFU : while busy write A_ADDR, B_ADDR, N, SCALAR and start again                    -> result and cycles equal the calibration run
//   5 VFU : idle CTRL writes with cmd bits 0 (0x0, 0x8, 0x10, 0xfffffff8)                 -> not busy, buffer untouched, then a normal run is right
//   6 VFU : idle writes to read-only and unused offsets (0x18, 0x1c, 0x20, 0x30, 0x38, 0x3c) -> no effect on the next run
// Not tested: accesses outside the 0x80-byte MMIO window go to the external data port (the Verilator sim stops on an unmapped address).
// Results at 0x1aff00: 0 scenario, 1 mismatching result words, 2 calibration cycles, 3 scenario cycles, 4 marker 0x600d600d,
//   5 busy seen after a non-start write (must be 0), 6 words of the untouched buffer that changed (must be 0), 7 register read-back mismatches (must be 0), 8 error bits.
#define G ((volatile unsigned*)0x30000000)
#define V ((volatile unsigned*)0x30000040)
static inline unsigned cyc(void) { unsigned v; __asm__ volatile("csrr %0, mcycle" : "=r"(v) :: "memory"); return v; }
#define GN 64
#define GD 16
#define VN 64
#define MAT  ((float*)0x000000)     // GD x GN floats
#define XV   ((float*)0x050000)
#define YHW  ((float*)0x052000)
#define YSW  ((float*)0x053000)
#define VBUF ((float*)0x060000)     // VN floats, divided in place by VS
#define VSW  ((float*)0x061000)
#define VIN  ((float*)0x062000)
#define VS   3.0f
#define SENT 0xdeadbeefu
static unsigned seed = 4242u;
static unsigned rnd(void) { seed = seed * 1664525u + 1013904223u; return seed >> 8; }
static float frnd(void) { return (float)((int)(rnd() % 2001) - 1000) / 64.0f; }
static unsigned wait_busy(volatile unsigned* r) { unsigned n = 0; while (r[1] & 1) { if (++n > 200000) return 1; } return 0; }
static void gemv_setup(void) { G[2] = (unsigned)XV; G[3] = (unsigned)MAT; G[4] = (unsigned)YHW; G[5] = GN; G[6] = GD; G[7] = GN * 4; G[9] = 4; }
static void vfu_setup(void) { union { float f; unsigned u; } c = { VS }; V[2] = (unsigned)VBUF; V[3] = 0; V[4] = VN; V[5] = c.u; }
static void fill_y(void) { for (int i = 0; i < GD; i++) ((volatile unsigned*)YHW)[i] = SENT; }
static unsigned cmp_gemv(void) { unsigned bad = 0; for (int i = 0; i < GD; i++) { union { float f; unsigned u; } a, b; a.f = YHW[i]; b.f = YSW[i]; if (a.u != b.u) bad++; } return bad; }
static unsigned cmp_vfu(void) { unsigned bad = 0; for (int i = 0; i < VN; i++) { union { float f; unsigned u; } a, b; a.f = VBUF[i]; b.f = VSW[i]; if (a.u != b.u) bad++; } return bad; }
static unsigned changed_y(void) { unsigned n = 0; for (int i = 0; i < GD; i++) if (((volatile unsigned*)YHW)[i] != SENT) n++; return n; }
static unsigned changed_v(void) { unsigned n = 0; for (int i = 0; i < VN; i++) { union { float f; unsigned u; } a, b; a.f = VBUF[i]; b.f = VIN[i]; if (a.u != b.u) n++; } return n; }
static void vfu_restore(void) { for (int i = 0; i < VN; i++) VBUF[i] = VIN[i]; }

void boot(void) {
    volatile unsigned *out = (volatile unsigned*)0x1aff00;
    unsigned sc = *(volatile unsigned*)0x1afff0;
    unsigned bad = 0, c0 = 0, c1 = 0, busy_seen = 0, untouched = 0, rb = 0, errs = 0, t0, t1, to = 0;
    for (int i = 0; i < GD * GN; i++) MAT[i] = frnd();
    for (int j = 0; j < GN; j++) XV[j] = frnd();
    for (int i = 0; i < GD; i++) { float s = 0.0f; for (int j = 0; j < GN; j++) s += MAT[i * GN + j] * XV[j]; YSW[i] = s; }
    for (int i = 0; i < VN; i++) { VIN[i] = frnd(); VBUF[i] = VIN[i]; VSW[i] = VIN[i] / VS; }
    if (sc <= 3) {
        // calibration run, undisturbed
        fill_y(); gemv_setup(); t0 = cyc(); G[0] = 1; to |= wait_busy(G); t1 = cyc(); c0 = t1 - t0;
        if (cmp_gemv() != 0) to |= 2;
        fill_y(); gemv_setup();
        if (sc == 1) {
            t0 = cyc(); G[0] = 1;
            G[2] = 0x058000; G[3] = 0x010000; G[5] = 8; G[6] = 2; G[7] = 0x10; G[9] = 8;   // while busy: must be ignored
            G[0] = 1;                                                                       // second start while busy: must be ignored
            to |= wait_busy(G); t1 = cyc(); c1 = t1 - t0;
            if (G[2] != (unsigned)XV || G[3] != (unsigned)MAT || G[5] != GN || G[6] != GD || G[7] != GN * 4 || G[9] != 4) rb++;
            bad = cmp_gemv();
        } else if (sc == 2) {
            unsigned vals[6] = { 0x0, 0x2, 0x4, 0x6, 0x8, 0xfffffff0u };
            for (int k = 0; k < 6; k++) { G[0] = vals[k]; if (G[1] & 1) busy_seen++; }
            for (volatile int d = 0; d < 300; d++) ;
            if (G[1] & 1) busy_seen++;
            untouched = changed_y();
            t0 = cyc(); G[0] = 1; to |= wait_busy(G); t1 = cyc(); c1 = t1 - t0; bad = cmp_gemv();
        } else {
            unsigned offs[6] = { 0x20, 0x28, 0x30, 0x34, 0x38, 0x3c };   // read-only and unused registers inside the 0x40-byte window
            for (int k = 0; k < 6; k++) *(volatile unsigned*)(0x30000000 + offs[k]) = 0x13572468u + k;
            if (G[1] & 1) busy_seen++;
            untouched = changed_y();
            t0 = cyc(); G[0] = 1; to |= wait_busy(G); t1 = cyc(); c1 = t1 - t0; bad = cmp_gemv();
        }
        errs = (G[1] >> 1) & 1;
    } else {
        // VFU cmd 3: a[i] /= scalar, in place
        vfu_setup(); t0 = cyc(); V[0] = 3; to |= wait_busy(V); t1 = cyc(); c0 = t1 - t0;
        if (cmp_vfu() != 0) to |= 2;
        vfu_restore(); vfu_setup();
        if (sc == 4) {
            t0 = cyc(); V[0] = 3;
            { union { float f; unsigned u; } c = { 7.0f }; V[2] = 0x070000; V[3] = 0x071000; V[4] = 8; V[5] = c.u; }   // while busy: must be ignored
            V[0] = 3;                                                                                               // second start while busy: must be ignored
            to |= wait_busy(V); t1 = cyc(); c1 = t1 - t0;
            union { float f; unsigned u; } cs = { VS };
            if (V[2] != (unsigned)VBUF || V[4] != VN || V[5] != cs.u) rb++;
            bad = cmp_vfu();
        } else if (sc == 5) {
            unsigned vals[4] = { 0x0, 0x8, 0x10, 0xfffffff8u };
            for (int k = 0; k < 4; k++) { V[0] = vals[k]; if (V[1] & 1) busy_seen++; }
            for (volatile int d = 0; d < 300; d++) ;
            if (V[1] & 1) busy_seen++;
            untouched = changed_v();
            t0 = cyc(); V[0] = 3; to |= wait_busy(V); t1 = cyc(); c1 = t1 - t0; bad = cmp_vfu();
        } else {
            unsigned offs[6] = { 0x18, 0x1c, 0x20, 0x30, 0x38, 0x3c };   // read-only and unused registers inside the 0x40-byte window
            for (int k = 0; k < 6; k++) *(volatile unsigned*)(0x30000040 + offs[k]) = 0x13572468u + k;
            if (V[1] & 1) busy_seen++;
            untouched = changed_v();
            t0 = cyc(); V[0] = 3; to |= wait_busy(V); t1 = cyc(); c1 = t1 - t0; bad = cmp_vfu();
        }
        errs = (V[1] >> 1) & 1;
    }
    out[0] = sc; out[1] = bad | (to ? 0x80000000u : 0); out[2] = c0; out[3] = c1; out[4] = 0x600d600d;
    out[5] = busy_seen; out[6] = untouched; out[7] = rb; out[8] = errs;
    *(volatile unsigned*)0x20000000 = 1; for (;;);
}
