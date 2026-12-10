/* E54 standalone candidate extension. Original E40 reference remains unchanged.
 * Scalar K32 FP32 reduction, activation scale then weight scale, FP32 outer sum.
 * This is an explicit CPU policy, not TensorCore/GPU bit-exact equivalence.
 */
#include "deepseek_numeric_ref.c"

int nr_dot8_accumulate(const uint8_t *a,const uint8_t *w,const uint8_t *sa,const uint8_t *sw,
                      unsigned n,uint32_t initial,uint32_t *final,uint32_t *trace){
    if(!a||!w||!sa||!sw||!final||!n||n%32||n>20480)return 1;
    for(unsigned i=0;i<n;i++)if((a[i]&127)==127||(w[i]&127)==127)return 1;
    for(unsigned g=0;g<n/32;g++)if(sa[g]==255||sw[g]==255)return 1;
    float total=value(initial),part=0;
    for(unsigned base=0;base<n;base+=32){
#ifndef MUT8_NO_CLEAR
        part=0;
#endif
        for(unsigned i=base;i<base+32;i++)part+=dec(8,a[i])*dec(8,w[i]);
        float scaled=part*dec(80,sa[base/32]);
#ifndef MUT8_NO_WEIGHT_SCALE
        scaled*=dec(80,sw[base/32]);
#endif
        total+=scaled;
#ifdef MUT8_EARLY_BF16
        total=dec(16,enc(16,total));
#endif
        if(trace)trace[base/32]=bits(total);
    }
    *final=bits(total);return 0;
}
int nr_dot8(const uint8_t *a,const uint8_t *w,const uint8_t *sa,const uint8_t *sw,unsigned n,uint16_t *out){
    if(!out)return 1;
    uint32_t final;int rc=nr_dot8_accumulate(a,w,sa,sw,n,0,&final,0);
    if(!rc)*out=(uint16_t)enc(16,value(final));
    return rc;
}
