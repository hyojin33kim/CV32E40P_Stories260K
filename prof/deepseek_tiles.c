// Synthetic kernel measurements on the existing RTL, not DeepSeek execution.
// Weights/data are injected by deepseek_tiles.py. No RTL changes are required.
#define G ((volatile unsigned*)0x30000000u)
#ifdef PROFILE_P2
#define CFG ((volatile unsigned*)0x213080u)
#define RESULT ((volatile unsigned*)0x213000u)
#define XV 0x210100u
#define YV 0x211000u
#define INDICES ((volatile unsigned*)0x212000u)
#define PACK 0x200000u
#else
#define CFG ((volatile unsigned*)0x12ff80u)
#define RESULT ((volatile unsigned*)0x12ff00u)
#define XV 0x120000u
#define YV 0x121000u
#define INDICES ((volatile unsigned*)0x123000u)
#define PACK 0x100000u
#endif
// W8 LOADS follows the command's external-weight route, so scales must be DDR.
#define SC 0x0f0000u

static inline unsigned cycles(void) {
    unsigned v;
    __asm__ volatile("csrr %0, mcycle" : "=r"(v) :: "memory");
    return v;
}

static unsigned errs, engine_cycles, calls;

static void gemv(unsigned w, unsigned y, unsigned n, unsigned d,
                 unsigned stride, unsigned ctrl) {
#ifdef MUTATE_LENGTH
    n--;
#endif
    G[2]=XV; G[3]=w; G[4]=y; G[5]=n; G[6]=d;
    G[7]=stride; G[9]=4; G[11]=SC;
    G[0]=ctrl;
    while (G[1] & 1) {}
    errs |= G[1];
    engine_cycles += G[8];
    calls++;
}

void boot(void) {
    unsigned kind=CFG[0], fmt=CFG[1], n=CFG[2], d=CFG[3];
    unsigned base=CFG[4], stride=CFG[5];
    unsigned begin=cycles(), packed=0;
    if (kind==0) {
        gemv(base,YV,n,d,stride,fmt ? 3 : 1);
    } else if (kind==1) {
        for (unsigned i=0; i<d; i++) {
            unsigned index=INDICES[i];
#ifdef MUTATE_ADDRESS
            index^=1;
#endif
            gemv(base+index*stride,YV+4*i,n,1,stride,1);
        }
    } else if (kind==4) {
        unsigned chunk=CFG[6];
        if (chunk==0 || chunk>32) {
            errs=2;
        } else for (unsigned first=0; first<d; first+=chunk) {
            unsigned count=d-first<chunk ? d-first : chunk;
            unsigned t=cycles();
            volatile unsigned *dst=(volatile unsigned*)PACK;
            for (unsigned i=0; i<count; i++) {
                unsigned index=INDICES[first+i];
#ifdef MUTATE_ADDRESS
                index^=1;
#endif
                volatile unsigned *src=(volatile unsigned*)(base+index*stride);
                for (unsigned j=0; j<n; j++) dst[i*n+j]=src[j];
            }
#ifdef MUTATE_PACK
            dst[chunk*n]=0;
#endif
            packed+=cycles()-t;
            gemv(PACK,YV+4*first,n,count,n*4,1);
        }
    } else {
        // CPU packing is intentionally serial. It quantifies an existing-path
        // cost, not a DMA/gather accelerator or a proposed DeepSeek datatype.
        volatile unsigned *dst=(volatile unsigned*)PACK;
        for (unsigned i=0; i<d; i++) {
            unsigned index=INDICES[i];
#ifdef MUTATE_ADDRESS
            index^=1;
#endif
            volatile unsigned *src=(volatile unsigned*)(base+index*stride);
            for (unsigned j=0; j<n; j++) dst[i*n+j]=src[j];
        }
        packed=cycles()-begin;
        if (kind==2) gemv(PACK,YV,n,d,n*4,1);
    }
    unsigned total=cycles()-begin;
#ifdef MUTATE_SENTINEL
    ((volatile unsigned*)YV)[d]=0;
#endif
    RESULT[0]=0x600d600d; RESULT[1]=total; RESULT[2]=packed;
    RESULT[3]=engine_cycles; RESULT[4]=calls; RESULT[5]=errs;
    *(volatile unsigned*)0x20000000u=1;
    for (;;) {}
}
