/* Unchunked reference: original QK/AV order and E33 Option A semantics. */
#include "deepseek_attention_contract.h"
#include "../opta/exp2q.h"
int main(int argc,char**argv) {
    int rc=load_fixture(argc,argv);if(rc)return rc;
    unsigned heads=cfg[1],rows=cfg[2];float scores[AC_ROWS];
    for(unsigned h=0;h<heads;h++) {
        for(unsigned i=0;i<rows;i++) {
            float s=0;
            for(unsigned j=0;j<AC_DIM;j++)s+=query[h][j]*kv[i][j];
            scores[i]=s;
        }
        float mx=scores[0],lane[4]={0,0,0,0};
        for(unsigned i=1;i<rows;i++)if(scores[i]>mx)mx=scores[i];
        for(unsigned i=0;i<rows;i++) {
            scores[i]=exp2q((scores[i]-mx)*AC_SCALE);
            lane[i&3]+=scores[i];
        }
        sumout[h]=(lane[0]+lane[1])+(lane[2]+lane[3]);
        for(unsigned i=0;i<rows;i++)for(unsigned j=0;j<AC_DIM;j++)output[h][j]+=scores[i]*kv[i][j];
        for(unsigned j=0;j<AC_DIM;j++)output[h][j]/=sumout[h];
    }
    return save_result(argv);
}
