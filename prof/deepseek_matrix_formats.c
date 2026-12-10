/* E58 standalone scalar candidates. Not original GPU numeric policies. */
#include "deepseek_fp8_ref.c"

/* fmt: 0 FP8xpacked-FP4, 1 FP8xFP8, 2 BF16, 3 FP32,
 * 4 FP32 activation/BF16 stored weight (router, decode in registers).
 * out_bits=16 or 32. Quantized paths reset their raw dot every K32;
 * other paths preserve serial accumulation across K512 checkpoints. */
int mf_dot(unsigned fmt,const void *xp,const void *wp,const uint8_t *sa,
           const uint8_t *sw,unsigned n,uint32_t initial,unsigned out_bits,
           uint32_t *final,uint32_t *out){
    if(fmt>4||!xp||!wp||!final||!out||!n||n%32||n>20480||
       (out_bits!=16&&out_bits!=32))return 1;
    const uint8_t *x=xp,*w=wp;
    if(fmt<2&&(!sa||!sw))return 1;
    for(unsigned i=0;i<n;i++){
        uint16_t h;uint32_t u;
        if(fmt<2){
            if((x[i]&127)==127||(fmt==1&&(w[i]&127)==127))return 1;
        }else{
            if(fmt==2){memcpy(&h,x+2*i,2);u=(uint32_t)h<<16;}
            else memcpy(&u,x+4*i,4);
            if(!isfinite(value(u)))return 1;
            if(fmt==3)memcpy(&u,w+4*i,4);
            else {memcpy(&h,w+2*i,2);u=(uint32_t)h<<16;}
            if(!isfinite(value(u)))return 1;
        }
    }
    if(fmt<2)for(unsigned i=0;i<n/32;i++)if(sa[i]==255||sw[i]==255)return 1;
    float total=value(initial);
    for(unsigned base=0;base<n;base+=32){
        float part=0;
        for(unsigned i=base;i<base+32;i++){
            float a,b;uint16_t h;uint32_t u;
            if(fmt<2){
                a=dec(8,x[i]);
                unsigned c=fmt==0?(w[i/2]>>(4*(i%2)))&15:w[i];
#ifdef MUT_FMT_NIBBLE
                if(fmt==0)c=(w[i/2]>>(4*(1-i%2)))&15;
#endif
                b=dec(fmt==0?4:8,c);
            }else{
                if(fmt==2){memcpy(&h,x+2*i,2);a=dec(16,h);}
                else {memcpy(&u,x+4*i,4);a=value(u);}
                if(fmt==3){memcpy(&u,w+4*i,4);b=value(u);}
                else {memcpy(&h,w+2*i,2);b=dec(16,h);}
            }
            if(fmt<2)part+=a*b;
            else total+=a*b;
        }
        if(fmt<2){
            part*=dec(80,sa[base/32]);
#ifndef MUT_FMT_SCALE
            part*=dec(80,sw[base/32]);
#endif
            total+=part;
        }
#ifdef MUT_FMT_CHECKPOINT
        total=dec(16,enc(16,total));
#endif
    }
    *final=bits(total);*out=out_bits==32?bits(total):enc(16,total);return 0;
}
