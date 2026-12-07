#ifndef DEEPSEEK_ATTENTION_CONTRACT_H
#define DEEPSEEK_ATTENTION_CONTRACT_H
/* Native host fixture I/O only. The reference and chunk algorithms are separate. */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <float.h>
#include <fenv.h>
#define AC_DIM 512u
#define AC_HEADS 64u
#define AC_ROWS 640u
#define AC_MAGIC 0x41434331u
#define AC_SCALE 0x1.0527dcp-4f
static float query[AC_HEADS][AC_DIM],kv[AC_ROWS][AC_DIM];
static float output[AC_HEADS][AC_DIM],sumout[AC_HEADS];
static uint32_t cfg[4];
static int load_fixture(int argc,char**argv) {
    if(argc!=3||sizeof(float)!=4||FLT_RADIX!=2||FLT_MANT_DIG!=24||FLT_EVAL_METHOD!=0||fesetround(FE_TONEAREST))return 2;
    FILE*f=fopen(argv[1],"rb");if(!f)return 2;
    if(fread(cfg,4,4,f)!=4||cfg[0]!=AC_MAGIC||!cfg[1]||cfg[1]>AC_HEADS||
       !cfg[2]||cfg[2]>AC_ROWS||!cfg[3]||cfg[3]>512){fclose(f);return 2;}
    unsigned h=cfg[1],s=cfg[2];
    if(fread(query,4,h*AC_DIM,f)!=h*AC_DIM||fread(kv,4,s*AC_DIM,f)!=s*AC_DIM||fgetc(f)!=EOF){fclose(f);return 2;}
    fclose(f);
    for(unsigned i=0;i<h*AC_DIM;i++)if(!isfinite(((float*)query)[i]))return 2;
    for(unsigned i=0;i<s*AC_DIM;i++)if(!isfinite(((float*)kv)[i]))return 2;
    return 0;
}
static int save_result(char**argv) {
    for(unsigned h=0;h<cfg[1];h++) {
        if(!isfinite(sumout[h])||sumout[h]<=0)return 3;
        for(unsigned j=0;j<AC_DIM;j++)if(!isfinite(output[h][j]))return 3;
    }
    FILE*f=fopen(argv[2],"wb");if(!f)return 2;
    int bad=fwrite(output,4,cfg[1]*AC_DIM,f)!=cfg[1]*AC_DIM||fwrite(sumout,4,cfg[1],f)!=cfg[1];
    if(fclose(f))bad=1;
    return bad?2:0;
}
#endif
