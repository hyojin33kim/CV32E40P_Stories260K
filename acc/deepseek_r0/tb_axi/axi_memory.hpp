#pragma once
#include <array>
#include <cstdint>
#include <deque>
#include <map>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
static void need(bool ok,const std::string&s){if(!ok)throw std::runtime_error(s);}
static uint8_t pat(uint64_t a){return ((a*13)^(a>>8)^0x5a)&255;}
struct Want{unsigned write;uint64_t a;unsigned size,len,resp,beat;};
struct WB{std::array<uint32_t,4>d;unsigned strb,last;};
static bool operator==(const Want&a,const Want&b){return a.write==b.write&&a.a==b.a&&a.size==b.size&&a.len==b.len;}
template<class T> struct Bus{
 T&t;std::mt19937 rng;std::map<uint64_t,uint8_t> mem;std::deque<Want> expected;
 bool reading=false,aw=false,bpending=false,rhold=false,bhold=false,earlyB=false;
 Want rd{},wr{};unsigned ri=0,rdelay=0,bdelay=0;
 std::vector<WB> wbeats;
 bool arheld=false,awheld=false,wheld=false;
 Want arprev{},awprev{};WB wprev{};
 unsigned mode=0,rdFault=0,badBid=0;bool stopAR=false,stopAW=false,stopW=false,stopR=false,stopB=false;
 bool illegalPeer=false;bool activeRead=false,activeWrite=false;uint64_t clocks=0,ars=0,aws=0,ws=0,rs=0,bs=0;
 unsigned awFirst=0,wFirst=0;
 Bus(T&x,unsigned seed):t(x),rng(seed){}
 uint8_t read(uint64_t a){auto it=mem.find(a);return it==mem.end()?pat(a):it->second;}
 uint64_t digest(uint64_t a,uint64_t n){uint64_t h=14695981039346656037ULL;for(uint64_t i=0;i<n;i++)h=(h^read(a+i))*1099511628211ULL;return h;}
 bool idle(){return !reading&&!aw&&!bpending&&!rhold&&!bhold&&wbeats.empty();}
 void clear(){mem.clear();expected.clear();reading=aw=bpending=rhold=bhold=earlyB=false;wbeats.clear();arheld=awheld=wheld=false;mode=rdFault=badBid=0;stopAR=stopAW=stopW=stopR=stopB=false;illegalPeer=false;activeRead=activeWrite=false;}
 void isolate(){expected.clear();reading=aw=bpending=rhold=bhold=earlyB=false;wbeats.clear();arheld=awheld=wheld=false;}
 void eval(){t.clk_i=0;t.eval();}
 Want ar(){return {0,t.m_araddr_o,t.m_arsize_o,t.m_arlen_o,0,0};}
 Want ah(){return {1,t.m_awaddr_o,t.m_awsize_o,t.m_awlen_o,0,0};}
 WB wh(){WB b{};for(unsigned i=0;i<4;i++)b.d[i]=t.m_wdata_o[i];b.strb=t.m_wstrb_o;b.last=t.m_wlast_o;return b;}
 static bool same(const WB&a,const WB&b){return a.d==b.d&&a.strb==b.strb&&a.last==b.last;}
 void header(const Want&x){need(x.size<=4&&x.len<16,"AXI size/len");uint64_t width=1ULL<<x.size;need(x.a%width==0,"AXI address alignment");need((x.a&4095)+(x.len+1)*width<=4096,"AXI4KiB crossing");}
 void drive(){
   t.m_arready_i=!stopAR&&(rng()%4!=0);t.m_awready_i=!stopAW&&(rng()%4!=0);t.m_wready_i=!stopW&&(rng()%4!=0);
   if(mode==1)t.m_wready_i=t.m_wready_i&&aw;
   if(mode==2)t.m_awready_i=t.m_awready_i&&!wbeats.empty();
   t.m_rvalid_i=0;t.m_bvalid_i=0;t.m_bresp_i=0;t.m_bid_i=0;t.m_rid_i=0;t.m_rlast_i=0;t.m_rresp_i=0;
   for(unsigned i=0;i<4;i++)t.m_rdata_i[i]=0xa7a7a7a7U;
   if(reading&&!rhold){if(rdelay)rdelay--;else if(!stopR)rhold=true;}
   if(rhold){
     t.m_rvalid_i=1;uint64_t a=rd.a+(uint64_t(ri)<<rd.size);unsigned width=1U<<rd.size;
     for(unsigned j=0;j<width;j++){unsigned lane=(a&15)+j;uint32_t mask=255U<<(8*(lane%4));t.m_rdata_i[lane/4]=(t.m_rdata_i[lane/4]&~mask)|(uint32_t(read(a+j))<<(8*(lane%4)));}
     t.m_rlast_i=ri==rd.len;t.m_rresp_i=(ri==rd.beat)?rd.resp:0;
     if(rdFault==1&&ri==0)t.m_rlast_i=1;
     if(rdFault==2&&ri==rd.len)t.m_rlast_i=0;
     if(rdFault==3&&ri==0)t.m_rid_i=1;
   }
   if(bpending&&!bhold){if(bdelay)bdelay--;else if(!stopB)bhold=true;}
   if(bhold||earlyB){t.m_bvalid_i=1;t.m_bresp_i=wr.resp;t.m_bid_i=badBid;}
 }
 void cycle(){
   if(t.bus_isolated_i){
     t.m_arready_i=t.m_awready_i=t.m_wready_i=0;t.m_rvalid_i=t.m_bvalid_i=0;
     arheld=awheld=wheld=false;eval();t.clk_i=1;t.eval();clocks++;t.clk_i=0;t.eval();return;
   }
   drive();eval();
   if(arheld)need(t.m_arvalid_o&&ar()==arprev,"ARVALID/header withdrawn while stalled");
   if(awheld)need(t.m_awvalid_o&&ah()==awprev,"AWVALID/header withdrawn while stalled");
   if(wheld)need(t.m_wvalid_o&&same(wh(),wprev),"WVALID/data changed while stalled");
   if(t.m_arvalid_o){header(ar());need(!expected.empty()&&ar()==expected.front(),"AR oracle mismatch/overfetch");need(t.m_arid_o==0&&t.m_arburst_o==1&&t.m_arcache_o==0&&t.m_arprot_o==0&&!t.m_arlock_o,"AR attributes");}
   if(t.m_awvalid_o){header(ah());need(!expected.empty()&&ah()==expected.front(),"AW oracle mismatch");need(t.m_awid_o==0&&t.m_awburst_o==1&&t.m_awcache_o==0&&t.m_awprot_o==0&&!t.m_awlock_o,"AW attributes");}
   if(t.m_wvalid_o){
     need(!expected.empty()&&expected.front().write,"unexpected W");auto x=expected.front();unsigned i=wbeats.size();need(i<=x.len,"too many W");
     unsigned width=1U<<x.size,lane=(x.a+(uint64_t(i)<<x.size))&15;
     need(t.m_wstrb_o==(((1U<<width)-1)<<lane),"WSTRB oracle mismatch");need(bool(t.m_wlast_o)==(i==x.len),"WLAST mismatch");
   }
   bool arh=t.m_arvalid_o&&t.m_arready_i,awh=t.m_awvalid_o&&t.m_awready_i,whs=t.m_wvalid_o&&t.m_wready_i;
   bool rh=t.m_rvalid_i&&t.m_rready_o,bh=t.m_bvalid_i&&t.m_bready_o;
   Want arsnap=ar(),awsnap=ah();WB w=wh();
   arheld=t.m_arvalid_o&&!t.m_arready_i;awheld=t.m_awvalid_o&&!t.m_awready_i;wheld=t.m_wvalid_o&&!t.m_wready_i;
   arprev=arsnap;awprev=awsnap;wprev=w;
   t.clk_i=1;t.eval();clocks++;t.clk_i=0;t.eval();
   if(rh){need(reading,"unexpected R acceptance");rs++;rhold=false;if(ri==rd.len){reading=false;}else{ri++;rdelay=rng()%4;}}
   if(bh){need(bpending||earlyB,"unexpected B acceptance");bs++;bpending=bhold=earlyB=false;aw=false;wbeats.clear();if(!illegalPeer){need(!expected.empty()&&expected.front().write,"B without expected write");expected.pop_front();}}
   if(arh){need(!reading&&!aw&&wbeats.empty(),"multiple AXI bursts");rd=expected.front();expected.pop_front();reading=true;ri=0;rdelay=rng()%4;ars++;}
   if(awh){need(!aw&&!reading,"duplicate AW or read/write overlap");wr=expected.front();aw=true;aws++;if(wbeats.empty())awFirst++;}
   if(whs){if(!aw&&wbeats.empty())wFirst++;wbeats.push_back(w);ws++;}
   if(aw&&!bpending&&wbeats.size()==wr.len+1){
     for(unsigned i=0;i<wbeats.size();i++){
       uint64_t a=wr.a+(uint64_t(i)<<wr.size);auto &b=wbeats[i];
       for(unsigned lane=0;lane<16;lane++)if(b.strb>>lane&1)mem[(a&~uint64_t(15))+lane]=(b.d[lane/4]>>(8*(lane%4)))&255;
     }
     bpending=true;bdelay=1+rng()%5;
   }
 }
};
