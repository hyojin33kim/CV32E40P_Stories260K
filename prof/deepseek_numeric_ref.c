/* Native candidate oracle. RNE/SAT policy; not a GPU bit-exact claim. */
#include <stdint.h>
#include <string.h>
#include <math.h>
#include <float.h>
#include <fenv.h>
static uint32_t bits(float x){uint32_t u;memcpy(&u,&x,4);return u;}
static float value(uint32_t u){float x;memcpy(&x,&u,4);return x;}
int nr_init(void){return sizeof(float)!=4||FLT_MANT_DIG!=24||FLT_EVAL_METHOD!=0||fesetround(FE_TONEAREST);}
static uint32_t rshift_rne(uint32_t n,unsigned s){
    if(!s)return n;
    if(s>=32)return 0;
    uint32_t q=n>>s,r=n&((1u<<s)-1),half=1u<<(s-1);
#ifdef MUTATE_TIE
    return q+(r>=half);
#else
    return q+(r>half||(r==half&&(q&1)));
#endif
}
uint32_t nr_decode(unsigned fmt,unsigned c){
    if(fmt==16)return (c&65535u)<<16;
    if(fmt==80){
        if(c>255)return 0x7fc00000;
        if(c==255)return 0x7fc00000;
#ifdef MUTATE_SCALE_BIAS
        return bits(ldexpf(1,(int)c-126));
#else
        return bits(ldexpf(1,(int)c-127));
#endif
    }
    unsigned sign=fmt==4?(c&8)<<28:(c&128)<<24;
    if(fmt==4){
        c&=7;unsigned e=c>>1,m=c&1;
        float x=e?ldexpf((float)(2+m),(int)e-2):0.5f*m;
        return bits(x)|sign;
    }
    if(fmt==8){
        c&=127;if(c==127)return sign|0x7fc00000;
        unsigned e=c>>3,m=c&7;
        return bits(e?ldexpf((float)(8+m),(int)e-10):ldexpf((float)m,-9))|sign;
    }
    return 0x7fc00000;
}
int nr_encode(unsigned fmt,uint32_t u,uint32_t*out){
    unsigned a=u&0x7fffffffu,e=a>>23,m=a&0x7fffff;
    if(fmt==16){
        if(e==255&&m){*out=(u>>16)|0x40;return 0;}
        *out=(u+0x7fff+((u>>16)&1))>>16;return 0;
    }
    if(fmt==80){
        int exp;
        if(!a||(u>>31)||e==255)return 1;
        if(e){if(m)return 1;exp=(int)e-127;}
        else{if(a&(a-1))return 1;exp=-149;while(a>1){exp++;a>>=1;}}
        if(exp< -127||exp>127)return 1;
        *out=(unsigned)(exp+127);return 0;
    }
    if(fmt!=4&&fmt!=8)return 1;
    unsigned sign=(u>>31)<<(fmt==4?3:7);
#ifdef MUTATE_ZERO
    if(!a)sign=0;
#endif
    if(e==255&&m){if(fmt==4)return 1;*out=sign|127;return 0;}
    float x=value(a);unsigned mb=fmt==4?1:3,bias=fmt==4?1:7,maximum=fmt==4?7:126;
    if(x>=value(nr_decode(fmt,maximum))){*out=sign|maximum;return 0;}
    if(!a){*out=sign;return 0;}
    int E=e?(int)e-127:-126,minimum=1-(int)bias;
    unsigned sig=m|(e?0x800000u:0);
    int step=(E<minimum?minimum:E)-(int)mb;
    unsigned q=rshift_rne(sig,(unsigned)(step-(E-23)));
    unsigned code;
    if(E<minimum)code=q;
    else{
        unsigned exp=(unsigned)(E+(int)bias);
        if(q==(1u<<(mb+1))){q>>=1;exp++;}
        code=(exp<<mb)|(q-(1u<<mb));
    }
    *out=sign|(code>maximum?maximum:code);return 0;
}
static unsigned enc(unsigned fmt,float x){uint32_t out=0;nr_encode(fmt,bits(x),&out);return out;}
static float dec(unsigned fmt,unsigned c){return value(nr_decode(fmt,c));}
static uint8_t powceil(float x){
    uint32_t u=bits(x);return (uint8_t)((u>>23)+((u&0x7fffff)!=0));
}
int nr_quant(const uint16_t*x,unsigned n,unsigned mode,uint8_t*codes,uint8_t*scales,uint16_t*dequant){
    unsigned group=mode==2?16:32,fmt=mode==0?8:4;
    if(mode>2||!n||n>20480||n%group)return 1;
    for(unsigned i=0;i<n;i++)if(!isfinite(dec(16,x[i])))return 1;
    for(unsigned base=0;base<n;base+=group){
        float a=0;for(unsigned i=base;i<base+group;i++)a=fmaxf(a,fabsf(dec(16,x[i])));
        float scale;unsigned scfmt=mode==2?8:80;
        if(mode==2){
            a=fmaxf(a,6.0f*0x1p-9f);
            if(a/6.0f>448.0f)return 2; /* unvalidated scale overflow excluded */
            scales[base/group]=(uint8_t)enc(8,a/6.0f);
        }else{
            float floor=mode==0?1e-4f:6.0f*0x1p-126f;
#ifdef MUTATE_FLOOR
            floor=0;
#endif
            a=fmaxf(a,floor);
            float inv=mode==0?1.0f/448.0f:1.0f/6.0f;
            scales[base/group]=powceil(a*inv);
        }
        scale=dec(scfmt,scales[base/group]);
        for(unsigned i=base;i<base+group;i++){
            float y=dec(16,x[i])/scale;
            float mx=fmt==4?6.0f:448.0f;y=fminf(mx,fmaxf(-mx,y));
            codes[i]=(uint8_t)enc(fmt,y);
            dequant[i]=(uint16_t)enc(16,dec(fmt,codes[i])*scale);
        }
    }
    return 0;
}
int nr_pack4(const uint8_t*x,unsigned n,uint8_t*out){
    if(n%2)return 1;
    for(unsigned i=0;i<n;i++)if(x[i]>15)return 1;
    for(unsigned i=0;i<n;i+=2){
#ifdef MUTATE_NIBBLE
        out[i/2]=(x[i]<<4)|x[i+1];
#else
        out[i/2]=x[i]|(x[i+1]<<4);
#endif
    }return 0;
}
/* Explicit scalar block32 dot order, not Tensor Core reduction order. */
int nr_dot(const uint8_t*a,const uint8_t*w,const uint8_t*sa,const uint8_t*sw,unsigned n,uint16_t*out){
    if(!n||n%32||n>20480)return 1;
    for(unsigned i=0;i<n;i++)if((a[i]&127)==127||w[i]>15)return 1;
    float total=0;
    for(unsigned base=0;base<n;base+=32){
        if(sa[base/32]==255||sw[base/32]==255)return 1;
        float part=0;
        for(unsigned i=base;i<base+32;i++)part+=dec(8,a[i])*dec(4,w[i]);
        float scaled=part*dec(80,sa[base/32]);
#ifndef MUTATE_WEIGHT_SCALE
        scaled*=dec(80,sw[base/32]);
#endif
        total+=scaled;
    }
    *out=(uint16_t)enc(16,total);return 0;
}
/* Online64 + BF16 probability + sink. Host expf and serial reductions are choices. */
int nr_attention(const uint16_t*q,const uint16_t*kv,const int32_t*idx,const float*sink,
                 unsigned heads,unsigned rows,unsigned count,unsigned dim,uint16_t*out,float*den){
    if(!heads||heads>64||!rows||rows>640||count>640||!dim||dim>512)return 1;
    for(unsigned i=0;i<heads*dim;i++)if(!isfinite(dec(16,q[i])))return 1;
    for(unsigned i=0;i<rows*dim;i++)if(!isfinite(dec(16,kv[i])))return 1;
    for(unsigned i=0;i<count;i++)if(idx[i]< -1||idx[i]>=(int32_t)rows)return 1;
    for(unsigned h=0;h<heads;h++){
        if(!isfinite(sink[h]))return 1;
        float acc[512]={0},mx=-1e30f,sum=0,scale=1.0f/sqrtf((float)dim);
        for(unsigned base=0;base<count;base+=64){
            float scores[64],p[64],next=mx;
            for(unsigned i=0;i<64;i++){
                int row=base+i<count?idx[base+i]:-1;scores[i]=-INFINITY;
                if(row>=0){
                    float dot=0;for(unsigned j=0;j<dim;j++)dot+=dec(16,q[h*dim+j])*dec(16,kv[row*dim+j]);
                    scores[i]=dot*scale;if(!isfinite(scores[i]))return 2;
                }
                next=fmaxf(next,scores[i]);
            }
            float alpha=expf(mx-next),psum=0;
            for(unsigned i=0;i<64;i++){p[i]=expf(scores[i]-next);psum+=p[i];}
#ifdef MUTATE_RESCALE
            alpha=1;
#endif
            sum=sum*alpha+psum;
            for(unsigned j=0;j<dim;j++)acc[j]*=alpha;
            for(unsigned i=0;i<64;i++){
                int row=base+i<count?idx[base+i]:-1;
                if(row>=0){
                    float prob=dec(16,enc(16,p[i]));
#ifdef MUTATE_PROB
                    prob=p[i];
#endif
                    for(unsigned j=0;j<dim;j++)acc[j]+=prob*dec(16,kv[row*dim+j]);
                }
            }
            mx=next;
        }
#ifndef MUTATE_SINK
        sum+=expf(sink[h]-mx);
#endif
        den[h]=sum;
        for(unsigned j=0;j<dim;j++)out[h*dim+j]=(uint16_t)enc(16,acc[j]/sum);
    }
    return 0;
}
