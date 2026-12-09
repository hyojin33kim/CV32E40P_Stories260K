// Real CPU, SRAM and pin-level DM; subordinate model deliberately stalls each AXI phase.
#include "Vchip_axi_ddr_board_top.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <vector>
#include <deque>
#include <stdexcept>
static Vchip_axi_ddr_board_top t;
static uint64_t cycles=0;
static unsigned checks=0;
static void check(bool v,const char* s){++checks;if(!v)throw std::runtime_error(s);}
static unsigned base=0x40000000,C=0x2000000;
static std::vector<unsigned char> mem(0x200000);
struct R {unsigned a,n,i;};
static std::deque<R> rq;
static bool have_aw=false,have_w=false,bpending=false;
static unsigned aw,ws,wd[4];
static int stall=0; //1 AR,2 AW,3 W,4 B,5 R
static void tick(){
 t.clk_i=0;
 t.m_axi_arready=stall!=1 && rq.size()<8;
 t.m_axi_awready=stall!=2 && !have_aw && !bpending;
 t.m_axi_wready=stall!=3 && !have_w && !bpending;
 t.m_axi_bvalid=bpending && stall!=4;t.m_axi_bresp=0;
 t.m_axi_rvalid=!rq.empty() && stall!=5;t.m_axi_rresp=0;t.m_axi_rlast=0;
 if(t.m_axi_rvalid){auto &r=rq.front();check(r.a>=base && uint64_t(r.a)+16*r.n<=uint64_t(base)+mem.size(),"AR range");memcpy(&t.m_axi_rdata,mem.data()+r.a-base+16*r.i,16);t.m_axi_rlast=r.i+1==r.n;}
 t.eval();
 bool ar=t.m_axi_arvalid&&t.m_axi_arready,rv=t.m_axi_rvalid&&t.m_axi_rready;
 bool av=t.m_axi_awvalid&&t.m_axi_awready,wv=t.m_axi_wvalid&&t.m_axi_wready,bv=t.m_axi_bvalid&&t.m_axi_bready;
 unsigned aa=t.m_axi_araddr,an=t.m_axi_arlen+1;
 if(av){check(t.m_axi_awlen==0&&t.m_axi_awsize==4,"write geometry");aw=t.m_axi_awaddr;have_aw=true;}
 if(wv){check(t.m_axi_wlast,"WLAST");memcpy(wd,&t.m_axi_wdata,16);ws=t.m_axi_wstrb;have_w=true;}
 t.clk_i=1;t.eval();t.clk_i=0;t.eval();++cycles;
 if(rv){if(++rq.front().i==rq.front().n)rq.pop_front();}
 if(ar)rq.push_back({aa,an,0});
 if(bv){check(aw>=base&&uint64_t(aw)+16<=uint64_t(base)+mem.size(),"AW range");for(unsigned i=0;i<16;i++)if(ws>>i&1)mem[aw-base+i]=((unsigned char*)wd)[i];bpending=false;have_aw=have_w=false;}
 else if(have_aw&&have_w)bpending=true;
 if(cycles>2000000)throw std::runtime_error("simulation progress bound");
}
static void step(unsigned n){while(n--)tick();}
static unsigned wr(unsigned a,unsigned v,unsigned expected=0,unsigned strb=15){
 t.s_axi_awaddr=a;t.s_axi_wdata=v;t.s_axi_wstrb=strb;t.s_axi_awvalid=1;t.s_axi_wvalid=0;
 step(2); // AW precedes W, valid must be retained by initiator.
 t.s_axi_wvalid=1;
 for(unsigned n=0;;n++){t.eval();if(t.s_axi_awready&&t.s_axi_wready){tick();break;}check(n<50,"AXIL write acceptance");tick();}
 t.s_axi_awvalid=t.s_axi_wvalid=0;t.s_axi_bready=0;
 for(unsigned n=0;!t.s_axi_bvalid;n++){check(n<50,"AXIL B response");tick();}
 unsigned resp=t.s_axi_bresp;check(resp==expected,"AXIL BRESP");step(2);check(t.s_axi_bvalid&&t.s_axi_bresp==resp,"B stable under stall");t.s_axi_bready=1;tick();t.s_axi_bready=0;return resp;
}
static unsigned rd(unsigned a,unsigned expected=0){
 t.s_axi_araddr=a;t.s_axi_arvalid=1;t.s_axi_rready=0;
 for(unsigned n=0;;n++){t.eval();if(t.s_axi_arready){tick();break;}check(n<50,"AXIL read acceptance");tick();}
 t.s_axi_arvalid=0;
 for(unsigned n=0;!t.s_axi_rvalid;n++){check(n<50,"AXIL R response");tick();}
 unsigned v=t.s_axi_rdata;check(t.s_axi_rresp==expected,"AXIL RRESP");step(2);check(t.s_axi_rvalid&&t.s_axi_rdata==v,"R stable under stall");t.s_axi_rready=1;tick();t.s_axi_rready=0;return v;
}
static int jt(int ms,int di){t.jtag_tms_i=ms;t.jtag_tdi_i=di;t.jtag_tck_i=0;step(2);int v=t.jtag_tdo_o;t.jtag_tck_i=1;step(2);t.jtag_tck_i=0;return v;}
static void ir(unsigned v){jt(1,0);jt(1,0);jt(0,0);jt(0,0);for(int i=0;i<5;i++)jt(i==4,v>>i&1);jt(1,0);jt(0,0);}
static uint64_t dr(uint64_t v,int n){uint64_t o=0;jt(1,0);jt(0,0);jt(0,0);for(int i=0;i<n;i++)o|=uint64_t(jt(i==n-1,v>>i&1))<<i;jt(1,0);jt(0,0);return o;}
static void dmwrite(unsigned a,unsigned v){ir(0x11);dr(uint64_t(a)<<34|uint64_t(v)<<2|2,41);for(int i=0;i<30;i++)jt(0,0);check((dr(0,41)&3)==0,"DMI write status");}
static void drain(){stall=0;for(unsigned i=0;i<500;i++){if(!(rd(C+0x38)&0x39))return;}throw std::runtime_error("drain not complete");}
int main(int argc,char**argv){try{
 Verilated::commandArgs(argc,argv);check(argc==2,"probe path");std::ifstream f(argv[1],std::ios::binary);std::vector<unsigned char> code((std::istreambuf_iterator<char>(f)),{});check(!code.empty(),"probe nonempty");
 t.rst_ni=0;t.jtag_trst_ni=0;step(6);t.rst_ni=1;t.jtag_trst_ni=1;step(6);
 check(rd(C+0x3c)==0x44445231,"DDR1 ID");check(rd(C+0x40)==0x200000&&rd(C+0x44)==0x20000,"P2 geometry");check(rd(C+0x4c)&1,"DM present");check(rd(C+0x54)==0x80000000,"low DDR limit");
 wr(C,1,2);wr(C+16,base+1,2);wr(C+16,0x7ffff000,2);wr(C+16,base,2,1);rd(C+1,2);wr(C+0x60,0,2);
 for(unsigned i=0;i<code.size();i+=4){unsigned v=0;memcpy(&v,code.data()+i,std::min(size_t(4),code.size()-i));wr(0x1000080+i,v);}
 wr(0x200100,0xfeedbeef);check(rd(0x200100)==0xfeedbeef,"loader map");
 for(int i=0;i<6;i++)jt(1,0);jt(0,0);ir(1);check(uint32_t(dr(0,32))==0x00000db3,"real TAP IDCODE");dmwrite(0x10,1);
 for(int mode=1;mode<=6;mode++){
  stall=mode==6?1:mode;wr(C+16,base);wr(C,1);
  bool hit=false;for(unsigned i=0;i<2000;i++){tick();if((stall==1&&t.m_axi_arvalid)||(stall==2&&t.m_axi_awvalid)||(stall==3&&t.m_axi_wvalid)||(stall==4&&bpending)||(stall==5&&!rq.empty())){hit=true;break;}}check(hit,"target phase reached");
  if(mode==6){dmwrite(0x10,3);check(rd(C+0x38)&16,"ndmreset observed");dmwrite(0x10,1);check((rd(C+0x38)&0x28)==0x20,"DM release holds CPU until drain");}
  wr(C,0);unsigned bus=rd(C+0x38);check((bus&9)==1,"STOP drains without core execution");
  if(stall==1)check(t.m_axi_arvalid,"AR retained across stop");if(stall==2)check(t.m_axi_awvalid,"AW retained across stop");if(stall==3)check(t.m_axi_wvalid,"W retained across stop");
  wr(C,1,2);wr(C+16,base+4096,2);wr(C+0x5c,1,2);wr(0x200100,0,2);rd(0x200100,2);
  drain();wr(C+0x5c,1);check(!(rd(C+0x38)&64),"DISARM clears ownership");
 }
 wr(C+16,base);wr(C,1);bool done=false;for(unsigned i=0;i<3000;i++){if(rd(C+4)&1){done=true;break;}}check(done,"CPU probe DONE");check(rd(C+8)==0x12345678,"CPU DDR load result");wr(C,0);drain();check(rd(0x200100)==0x12345678,"DM wrapper P2 SRAM map");unsigned v;memcpy(&v,mem.data()+0x100,4);check(v==0x12345678,"DDR store bytes");wr(C+0x5c,1);
 printf("PASS DDR board CPU/DM/AR-AW-W-B-R STOP/drain/ownership checks=%u cycles=%llu\n",checks,(unsigned long long)cycles);return 0;
 }catch(const std::exception&e){fprintf(stderr,"FAIL %s at cycle %llu\n",e.what(),(unsigned long long)cycles);return 1;}}
