#include "deepseek_heads.h"
#define G ((volatile unsigned*)0x30000000u)
#define V ((volatile unsigned*)0x30000040u)
#define CFG ((volatile unsigned*)HCFG)
#define IDX ((volatile unsigned*)HIDX)
#define SCO ((float*)HSCORE)
#define ACC ((float*)HACC)
#define SUM ((float*)HSUM)
#define Q ((float*)HQ)
#define PACK ((float*)HPACK)

static unsigned errors,gbusy,vbusy,gcalls,vcalls;
static unsigned query_c,pack_c,qk_c,soft_c,av_c,sw_c,sr_c,norm_c,out_c;
static volatile unsigned drain;
static inline unsigned cyc(void) {
    unsigned v; __asm__ volatile("csrr %0, mcycle":"=r"(v)::"memory");return v;
}
static void flush(unsigned address) { drain=*(volatile unsigned*)address; }
static void gemv(unsigned x,unsigned w,unsigned y,unsigned d) {
    G[2]=x;G[3]=w;G[4]=y;G[5]=HN;G[6]=d;G[7]=HN*4;G[9]=4;G[0]=1;
    while(G[1]&1){} errors|=G[1];gbusy+=G[8];gcalls++;
}
static float vfu(unsigned op,unsigned a,unsigned n,float scalar) {
    union {float f;unsigned u;} v={scalar};
    V[2]=a;V[3]=0;V[4]=n;V[5]=v.u;V[0]=op;
    while(V[1]&1){} errors|=V[1];vbusy+=V[6];vcalls++;v.u=V[7];return v.f;
}
static unsigned index_at(unsigned i) {
    unsigned r=IDX[i];
#ifdef MUTATE_KV
    r^=1;
#endif
    return r;
}
static void pack(unsigned first,unsigned count) {
    unsigned t=cyc();
    volatile unsigned *dst=(volatile unsigned*)HPACK;
    for(unsigned i=0;i<count;i++) {
        volatile unsigned *src=(volatile unsigned*)(HKV+index_at(first+i)*HN*4);
        for(unsigned j=0;j<HN;j++)dst[i*HN+j]=src[j];
    }
    pack_c+=cyc()-t;
}
static void av_row(unsigned h,unsigned i,const volatile float *row) {
    float p=SCO[h*HSSTRIDE+i];
    for(unsigned j=0;j<HN;j++) ACC[h*HN+j]+=p*row[j];
}

void boot(void) {
    unsigned total_h=CFG[0],d=CFG[1],group=CFG[2],packed=CFG[3],spill=CFG[4];
    unsigned start=cyc();
    if(!total_h||total_h>16||!group||group>16||total_h%group||!d||d>HDMAX)errors=2;
    else for(unsigned first_h=0;first_h<total_h;first_h+=group) {
        unsigned t=cyc();
        for(unsigned h=0;h<group;h++) {
            unsigned source=first_h+h;
#ifdef MUTATE_HEAD
            source^=1;
#endif
            volatile unsigned *src=(volatile unsigned*)(HQDDR+source*HN*4);
            unsigned *dst=(unsigned*)(HQ+h*HN*4);
            for(unsigned j=0;j<HN;j++)dst[j]=src[j];
        }
        query_c+=cyc()-t;
        if(!packed) {
            t=cyc();
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<d;i++)
                gemv(HQ+h*HN*4,HKV+index_at(i)*HN*4,HSCORE+(h*HSSTRIDE+i)*4,1);
            qk_c+=cyc()-t;
        } else for(unsigned first=0;first<d;first+=HT) {
            unsigned count=d-first<HT?d-first:HT;
            pack(first,count);t=cyc();
            for(unsigned h=0;h<group;h++)
                gemv(HQ+h*HN*4,HPACK,HSCORE+(h*HSSTRIDE+first)*4,count);
            qk_c+=cyc()-t;
        }
        if(spill) {
            t=cyc();
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<d;i++)
                ((volatile unsigned*)HSPILL)[(first_h+h)*d+i]=((unsigned*)HSCORE)[h*HSSTRIDE+i];
            flush(HSPILL+((first_h+group)*d-1)*4);sw_c+=cyc()-t;
            t=cyc();
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<d;i++)
                ((volatile unsigned*)HSCORE)[h*HSSTRIDE+i]=0;
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<d;i++) {
                unsigned k=i;
#ifdef MUTATE_SPILL
                k^=1;
#endif
                ((unsigned*)HSCORE)[h*HSSTRIDE+i]=((volatile unsigned*)HSPILL)[(first_h+h)*d+k];
            }
            sr_c+=cyc()-t;
        }
        t=cyc();
        for(unsigned h=0;h<group;h++) {
            float k=K512;
#ifdef MUTATE_SCALE
            k*=8.0f;
#endif
            SUM[h]=vfu(6,HSCORE+h*HSSTRIDE*4,d,k);
        }
        soft_c+=cyc()-t;
        for(unsigned h=0;h<group;h++)for(unsigned j=0;j<HN;j++)ACC[h*HN+j]=0.0f;
        if(!packed) {
            t=cyc();
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<d;i++)
                av_row(h,i,(const float*)(HKV+index_at(i)*HN*4));
            av_c+=cyc()-t;
        } else for(unsigned first=0;first<d;first+=HT) {
            unsigned count=d-first<HT?d-first:HT;
            pack(first,count);t=cyc();
            for(unsigned h=0;h<group;h++)for(unsigned i=0;i<count;i++)av_row(h,first+i,PACK+i*HN);
            av_c+=cyc()-t;
        }
        t=cyc();
        for(unsigned h=0;h<group;h++)vfu(3,HACC+h*HN*4,HN,SUM[h]);
        norm_c+=cyc()-t;
#ifdef MUTATE_GUARD
        ((volatile unsigned*)HACC)[group*HN]=0;
#endif
        t=cyc();
        for(unsigned h=0;h<group;h++) {
            for(unsigned j=0;j<HN;j++)((volatile unsigned*)HOUT)[(first_h+h)*HN+j]=((unsigned*)HACC)[h*HN+j];
            ((volatile unsigned*)HSUMOUT)[first_h+h]=((unsigned*)HSUM)[h];
        }
        flush(HSUMOUT+(first_h+group-1)*4);out_c+=cyc()-t;
    }
    volatile unsigned *r=(volatile unsigned*)HRES;
    r[0]=0x600d600d;r[1]=cyc()-start;r[2]=query_c;r[3]=pack_c;r[4]=qk_c;
    r[5]=soft_c;r[6]=av_c;r[7]=sw_c;r[8]=sr_c;r[9]=norm_c;r[10]=out_c;
    r[11]=gbusy;r[12]=vbusy;r[13]=gcalls;r[14]=vcalls;r[15]=errors;
    *(volatile unsigned*)0x20000000u=1;for(;;){}
}
