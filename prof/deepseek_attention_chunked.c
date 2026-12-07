/* Chunked state contract, not RTL or a memory/timing model. */
#include "deepseek_attention_contract.h"
#include "../opta/exp2q.h"
struct state {uint32_t phase,next;float maximum,lane[4],av[AC_DIM];};
static __attribute__((noinline)) int checkpoint(struct state *s,unsigned phase,unsigned next) {
    volatile struct {uint32_t before;unsigned char bytes[sizeof(struct state)];uint32_t after;} blob;
    blob.before=0x13579bdf;blob.after=0x2468ace0;
    s->phase=phase;s->next=next;
    for(unsigned i=0;i<sizeof(*s);i++)blob.bytes[i]=((unsigned char*)s)[i];
    memset(s,0xa5,sizeof(*s));
    for(unsigned i=0;i<sizeof(*s);i++)((unsigned char*)s)[i]=blob.bytes[i];
#ifdef MUTATE_STATE
    s->next++;
#endif
#ifdef MUTATE_GUARD
    blob.after=0;
#endif
    return s->phase!=phase||s->next!=next||blob.before!=0x13579bdf||blob.after!=0x2468ace0;
}
int main(int argc,char**argv) {
    int rc=load_fixture(argc,argv);if(rc)return rc;
    const unsigned heads=cfg[1],rows=cfg[2],chunk=cfg[3];
    float raw[AC_ROWS],prob[AC_ROWS];
    for(unsigned head=0;head<heads;head++) {
        struct state st={0};
        /* QK features retain their original within-row accumulation order. */
        for(unsigned base=0;base<rows;base+=chunk) {
            unsigned end=base+chunk<rows?base+chunk:rows;
            for(unsigned i=base;i<end;i++) {
                float s=0;
                for(unsigned j=0;j<AC_DIM;j++)s+=query[head][j]*kv[i][j];
                raw[i]=s;
            }
        }
        st.maximum=raw[0];
        st.next=0;
        while(st.next<rows) {
            unsigned base=st.next;
            unsigned end=base+chunk<rows?base+chunk:rows;
            for(unsigned i=base;i<end;i++)if(raw[i]>st.maximum)st.maximum=raw[i];
            if(checkpoint(&st,1,end))return 3;
        }
        /* One global max; sum lanes use the original position modulo four. */
        st.next=0;
        while(st.next<rows) {
            unsigned base=st.next;
            unsigned end=base+chunk<rows?base+chunk:rows;
            float mx=st.maximum;
#ifdef MUTATE_MAX
            mx=raw[base];for(unsigned i=base;i<end;i++)if(raw[i]>mx)mx=raw[i];
#endif
#ifdef MUTATE_SUM
            memset(st.lane,0,sizeof st.lane);
#endif
            for(unsigned i=base;i<end;i++) {
                float scale=AC_SCALE;
#ifdef MUTATE_SCALE
                scale*=8.0f;
#endif
                prob[i]=exp2q((raw[i]-mx)*scale);
                unsigned lane=i&3;
#ifdef MUTATE_LANE
                lane=(i-base)&3;
#endif
                st.lane[lane]+=prob[i];
            }
            if(checkpoint(&st,2,end))return 3;
        }
        float total=(st.lane[0]+st.lane[1])+(st.lane[2]+st.lane[3]);
        sumout[head]=total;
        st.next=0;
        while(st.next<rows) {
            unsigned base=st.next;
            unsigned end=base+chunk<rows?base+chunk:rows;
#ifdef MUTATE_AV
            memset(st.av,0,sizeof st.av);
#endif
#ifdef MUTATE_MERGE
            float part[AC_DIM]={0};
            for(unsigned i=base;i<end;i++)for(unsigned j=0;j<AC_DIM;j++)part[j]+=prob[i]*kv[i][j];
            for(unsigned j=0;j<AC_DIM;j++)st.av[j]+=part[j];
#else
            for(unsigned i=base;i<end;i++)for(unsigned j=0;j<AC_DIM;j++)st.av[j]+=prob[i]*kv[i][j];
#endif
#ifdef MUTATE_NORMALIZE
            for(unsigned j=0;j<AC_DIM;j++)st.av[j]/=total;
#endif
            if(checkpoint(&st,3,end))return 3;
        }
        for(unsigned j=0;j<AC_DIM;j++)output[head][j]=st.av[j]/total;
    }
    return save_result(argv);
}
