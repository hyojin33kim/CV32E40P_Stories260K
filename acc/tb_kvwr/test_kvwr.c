// P1 system test (docs/DDR_ARCH_PLAN.md): the CPU stores K and V rows into the DDR window and the accelerator (gemv_acc) reads them right away.
// Decode-like loop: for pos = 0..NPOS-1 the CPU appends one K row and one V row (head_size 8 floats, head-major layout, as the KV cache will be)
// and starts QK (mode A) and AV (mode B) right after the stores, without any delay or fence (nothing but the stores precedes the start). The results must equal the software loops bit for bit; this is only
// true when the store path (axi_ext_wr) and the read hold (axi_ext_rd hold_i) order every store before the accelerator's first read.
// Also: the CPU reads the row back through the CPU read port (same ordering), and element 3 of odd rows is stored as two halfwords (byte enables).
// Results at 0x1aff00: 0 QK mismatching words, 1 AV mismatching words, 2 marker 0x600d600d, 3 iterations, 4 GEMV err bit, 5 CPU read-back mismatches.
#define G ((volatile unsigned*)0x30000000)
#define NPOS 64
#define HS 8
#define KB ((volatile float*)0x0000)         // DDR window: K rows [t][HS]
#define VB ((volatile float*)0x10000)        // V rows [t][HS]
#define Q    ((float*)0x1a0000)
#define ATT  ((float*)0x1a1000)
#define OUTK ((float*)0x1a3000)              // QK result (hardware)
#define OUTV ((float*)0x1a3800)              // AV result (hardware)
#define KREF ((float*)0x1a8000)              // CPU copy of the K rows (reference input)
#define VREF ((float*)0x1a9000)
static unsigned seed = 777u;
static unsigned rnd(void) { seed = seed * 1664525u + 1013904223u; return seed >> 8; }
static float frnd(void) { return (float)((int)(rnd() % 2001) - 1000) / 64.0f; }
static void gemv(unsigned x, unsigned w, unsigned y, int n, int d, int wstride, int jstride) {
    G[2] = x; G[3] = w; G[4] = y; G[5] = n; G[6] = d; G[7] = wstride; G[9] = jstride;
    G[0] = 1;
    while (G[1] & 1) ;
}
static void put(volatile float* dst, float v, int half) {
    union { float f; unsigned u; unsigned short h[2]; } c; c.f = v;
    if (half) { volatile unsigned short* p = (volatile unsigned short*)dst; p[0] = c.h[0]; p[1] = c.h[1]; }
    else *dst = v;
}
void boot(void) {
    volatile unsigned *out = (volatile unsigned*)0x1aff00;
    unsigned bad_k = 0, bad_v = 0, bad_rb = 0, err = 0;
    for (int i = 0; i < HS; i++) Q[i] = frnd();
    for (int pos = 0; pos < NPOS; pos++) {
        // values first (SRAM only), so that nothing but the stores precedes the accelerator start
        float kv[HS], vv[HS];
        for (int i = 0; i < HS; i++) { kv[i] = frnd(); vv[i] = frnd(); KREF[pos * HS + i] = kv[i]; VREF[pos * HS + i] = vv[i]; }
        ATT[pos] = frnd();
        // 1. K row (8 stores into 2 lines), then QK at once. Element 3 of odd rows as two halfwords (byte enables).
        for (int i = 0; i < HS; i++) put(KB + pos * HS + i, kv[i], (pos & 1) && i == 3);
        gemv((unsigned)Q, (unsigned)KB, (unsigned)OUTK, HS, pos + 1, HS * 4, 4);
        // 2. V row, then AV at once
        for (int i = 0; i < HS; i++) put(VB + pos * HS + i, vv[i], (pos & 1) && i == 5);
        gemv((unsigned)ATT, (unsigned)VB, (unsigned)OUTV, pos + 1, HS, 4, HS * 4);
        // 3. one word stored and read back by the CPU at once (CPU read port)
        // byte 0x20000: a region of its own (not K, not V)
        { volatile float* w = KB + 0x8000 + pos; float x = frnd(); *w = x; union { float f; unsigned u; } a, b; a.f = *w; b.f = x; if (a.u != b.u) bad_rb++; }
        // checks (software references)
        for (int t = 0; t <= pos; t++) {
            float s = 0.0f; for (int j = 0; j < HS; j++) s += KREF[t * HS + j] * Q[j];
            union { float f; unsigned u; } a, b; a.f = OUTK[t]; b.f = s; if (a.u != b.u) bad_k++;
        }
        for (int d = 0; d < HS; d++) {
            float s = 0.0f; for (int t = 0; t <= pos; t++) s += ATT[t] * VREF[t * HS + d];
            union { float f; unsigned u; } a, b; a.f = OUTV[d]; b.f = s; if (a.u != b.u) bad_v++;
        }
    }
    err = (G[1] >> 1) & 1;
    out[0] = bad_k; out[1] = bad_v; out[2] = 0x600d600d; out[3] = NPOS; out[4] = err; out[5] = bad_rb;
    *(volatile unsigned*)0x20000000 = 1; for (;;);
}
