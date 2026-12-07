// Independent host reference, original position order, no packing/spill logic.
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include "deepseek_heads.h"
#include "../opta/exp2q.h"
static void read_at(FILE*f,unsigned address,void*dst,size_t n) {
    if(fseek(f,address,SEEK_SET)||fread(dst,1,n,f)!=n)exit(2);
}
static float kv[256][HN],q[16][HN],out[16][HN],sums[16],scores[HDMAX];
static unsigned indices[HDMAX];
int main(int argc,char**argv) {
    if(argc!=3)return 2;
    FILE*f=fopen(argv[1],"rb");if(!f)return 2;
    unsigned cfg[5];read_at(f,HCFG,cfg,sizeof cfg);
    unsigned heads=cfg[0],d=cfg[1];if(heads>16||!heads||!d||d>HDMAX)return 2;
    read_at(f,HKV,kv,sizeof kv);read_at(f,HQDDR,q,heads*HN*4);read_at(f,HIDX,indices,d*4);fclose(f);
    for(unsigned h=0;h<heads;h++) {
        for(unsigned i=0;i<d;i++) {
            float v=0.0f;
            for(unsigned j=0;j<HN;j++)v+=q[h][j]*kv[indices[i]][j];
            scores[i]=v;
        }
        float max=scores[0],part[4]={0,0,0,0};
        for(unsigned i=1;i<d;i++)if(scores[i]>max)max=scores[i];
        for(unsigned i=0;i<d;i++) {
            scores[i]=exp2q((scores[i]-max)*K512);
            part[i&3]+=scores[i];
        }
        float sum=(part[0]+part[1])+(part[2]+part[3]);sums[h]=sum;
        for(unsigned i=0;i<d;i++)for(unsigned j=0;j<HN;j++)out[h][j]+=scores[i]*kv[indices[i]][j];
        for(unsigned j=0;j<HN;j++)out[h][j]/=sum;
    }
    f=fopen(argv[2],"wb");if(!f)return 2;
    if(fwrite(out,4,heads*HN,f)!=heads*HN||fwrite(sums,4,heads,f)!=heads)return 2;
    return fclose(f)!=0;
}
