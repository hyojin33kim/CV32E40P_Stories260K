// Reuse the E51 real CPU/AXI/DM harness, without altering its source/test.
#define main e51_reference_main
#include "../tb_ddr_board/tb.cpp"
#undef main
static void put(unsigned a,unsigned v){memcpy(mem.data()+a,&v,4);}
static unsigned get(unsigned a){unsigned v;memcpy(&v,mem.data()+a,4);return v;}
static unsigned word(unsigned epoch,unsigned i){return (epoch*1664525u+1013904223u)^(i*0x9e3779b9u);}
int main(int argc,char**argv){if(argc==3 && !strcmp(argv[1],"--e51"))return e51_reference_main(argc-1,argv+1);try{
 Verilated::commandArgs(argc,argv);check(argc==2,"mailbox probe path");
 std::ifstream f(argv[1],std::ios::binary);std::vector<unsigned char> code((std::istreambuf_iterator<char>(f)),{});check(!code.empty(),"nonempty mailbox firmware");
 t.rst_ni=0;t.jtag_trst_ni=0;step(6);t.rst_ni=1;t.jtag_trst_ni=1;step(6);
 check(rd(C+0x3c)==0x44445231,"DDR1 identity");
 for(unsigned i=0;i<code.size();i+=4){unsigned v=0;memcpy(&v,code.data()+i,std::min(size_t(4),code.size()-i));wr(0x1000080+i,v);}
 for(int i=0;i<6;i++)jt(1,0);jt(0,0);dmwrite(0x10,1);
 unsigned cases=0,words_checked=0;
 for(unsigned epoch:{1u,17u,0xffffffffu})for(unsigned n:{1u,7u,64u,512u,5120u}){
  memset(mem.data(),0x6d,mem.size());put(0x1000,0x4d424f58);put(0x1004,epoch);put(0x1008,n);
  for(unsigned i=0;i<n;i++)put(0x2000+4*i,word(epoch,i));
  auto expected=mem;unsigned sum=0;
  for(unsigned i=0;i<n;i++){unsigned v=(word(epoch,i)^epoch^0xa5a5a5a5u)+i;memcpy(expected.data()+0x10000+4*i,&v,4);sum+=v;}
  memcpy(expected.data()+0x1010,&epoch,4);memcpy(expected.data()+0x1014,&sum,4);memcpy(expected.data()+0x1018,&n,4);
  wr(C+16,base);wr(C,1);bool done=false;
  for(unsigned i=0;i<80000;i++){if(rd(C+4)&1){done=true;break;}}
  check(done,"mailbox firmware DONE");check(rd(C+8)==0x77dd0001,"mailbox status");
  wr(C,0);drain();
  check(get(0x1010)==epoch,"mailbox epoch ACK");check(get(0x1014)==sum,"mailbox checksum");check(get(0x1018)==n,"mailbox word count");
  check(mem==expected,"mailbox payload or input/guard memory changed");
  check(rd(C+0x1c)>0&&rd(C+0x14)==0,"CPU-only write/accelerator-read counter scope");
  wr(C+0x5c,1);check(!(rd(C+0x38)&64),"mailbox disarmed");cases++;words_checked+=n;
 }
 for(unsigned n:{0u,5121u,8u}){
  memset(mem.data(),0x6d,mem.size());put(0x1000,n==8?0:0x4d424f58);put(0x1004,9);put(0x1008,n);auto before=mem;
  wr(C+16,base);wr(C,1);bool done=false;for(unsigned i=0;i<80000;i++){if(rd(C+4)&1){done=true;break;}}
  check(done,"invalid mailbox DONE");check(rd(C+8)==0x77dddead,"invalid mailbox rejected");wr(C,0);drain();check(mem==before,"invalid mailbox wrote DDR");wr(C+0x5c,1);cases++;
 }
 printf("PASS ZCU104 mailbox real-RTL cases=%u payload_words=%u checks=%u cycles=%llu; simulated DDR, no physical PHY handoff\n",cases,words_checked,checks,(unsigned long long)cycles);return 0;
}catch(const std::exception&e){fprintf(stderr,"FAIL mailbox %s at cycle %llu\n",e.what(),(unsigned long long)cycles);return 1;}}
