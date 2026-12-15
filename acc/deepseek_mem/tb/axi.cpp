#include "Vnative_weight_store.h"
#include "verilated.h"
#include <array>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
static uint64_t base(unsigned b){return 0x400000000ULL+(b==4?5:b)*65536ULL;}
struct Sim{
 Vnative_weight_store t;unsigned cycles=0,writes=0,reads=0;std::mt19937 rng;
 std::array<std::vector<unsigned char>,5> bytes;
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)bytes[b].resize(b==4?256:8192);
  t.clk_i=0;t.rst_ni=0;t.dma_permit_i=1;t.decoder_quiet_i=t.consumer_quiet_i=1;
  t.stop_i=t.master_quiet_i=t.s_awvalid_i=t.s_wvalid_i=t.s_arvalid_i=t.s_bready_i=t.s_rready_i=0;
  t.s_awburst_i=t.s_arburst_i=1;t.s_awid_i=t.s_arid_i=0;tick();tick();t.rst_ni=1;tick();}
 void tick(){t.clk_i=0;t.eval();t.clk_i=1;t.eval();t.clk_i=0;t.eval();need(++cycles<200000,"progress bound");}
 template<class F>void wait(F f){unsigned start=cycles;while(!f()){need(cycles-start<10000,"AXI progress");tick();}}
 void write(unsigned bank,unsigned off,unsigned size,unsigned beats,unsigned expected=0,uint64_t override_addr=~0ULL,bool stopping=false){
  uint64_t address=override_addr==~0ULL?base(bank)+off:override_addr;
  t.s_awaddr_i=address;t.s_awsize_i=size;t.s_awlen_i=beats-1;
  // W may be offered before AW; no write may complete before its address.
  t.s_wvalid_i=1;for(unsigned i=0;i<4;i++)t.s_wdata_i[i]=rng();
  unsigned first_lane=address%16,first_legal=((1U<<(1U<<size))-1)<<first_lane;
  t.s_wstrb_i=writes%3==0?first_legal:(rng()&first_legal);t.s_wlast_i=beats==1;
  for(unsigned i=0;i<3;i++){tick();need(!t.s_wready_o&&!t.s_bvalid_o,"W before AW");}
  t.s_awvalid_i=1;t.eval();wait([&]{return t.s_awready_o;});tick();t.s_awvalid_i=0;
  for(unsigned beat=0;beat<beats;beat++){
   unsigned lane=(address+(uint64_t(beat)<<size))%16,legal=((1U<<(1U<<size))-1)<<lane;
   if(beat!=0){t.s_wstrb_i=writes%3==0?legal:(rng()&legal);for(unsigned j=0;j<4;j++)t.s_wdata_i[j]=rng();}
   t.s_wlast_i=beat+1==beats;
   t.s_wvalid_i=1;t.eval();wait([&]{return t.s_wready_o;});
   if(expected==0)for(unsigned j=0;j<(1U<<size);j++)if(t.s_wstrb_i>>(lane+j)&1)
    bytes[bank][off+(beat<<size)+j]=(t.s_wdata_i[(lane+j)/4]>>(8*((lane+j)%4)))&255;
   tick();t.s_wvalid_i=0;t.eval();
  }
  wait([&]{return t.s_bvalid_o;});need(t.s_bresp_o==expected&&t.s_bid_o==0,"write response/guard");
  if(stopping){t.stop_i=t.master_quiet_i=1;t.eval();}
  for(unsigned i=0;i<7;i++){tick();need(t.s_bvalid_o&&t.s_bresp_o==expected&&!t.quiet_o&&!t.stop_ack_o,"held B/stop ACK");}
  t.s_bready_i=1;tick();t.s_bready_i=0;t.eval();writes++;
  if(stopping){need(t.stop_ack_o,"drained STOP");t.stop_i=t.master_quiet_i=0;t.eval();}
 }
 void read(unsigned bank,unsigned off,unsigned size,unsigned beats,unsigned expected=0,uint64_t override_addr=~0ULL){
  uint64_t address=override_addr==~0ULL?base(bank)+off:override_addr;
  t.s_araddr_i=address;t.s_arsize_i=size;t.s_arlen_i=beats-1;t.s_arvalid_i=1;t.eval();
  wait([&]{return t.s_arready_o;});tick();t.s_arvalid_i=0;t.eval();
  for(unsigned beat=0;beat<beats;beat++){
   wait([&]{return t.s_rvalid_o;});need(t.s_rresp_o==expected&&t.s_rid_o==0&&bool(t.s_rlast_o)==(beat+1==beats),"read response/guard");
   std::array<unsigned,4> saved{};for(unsigned j=0;j<4;j++)saved[j]=t.s_rdata_o[j];
   unsigned lane=(address+(uint64_t(beat)<<size))%16;
   if(expected==0)for(unsigned j=0;j<(1U<<size);j++)need(((saved[(lane+j)/4]>>(8*((lane+j)%4)))&255)==bytes[bank][off+(beat<<size)+j],"SRAM readback");
   for(unsigned i=0;i<3;i++){tick();need(t.s_rvalid_o&&t.s_rresp_o==expected,"held R");for(unsigned j=0;j<4;j++)need(t.s_rdata_o[j]==saved[j],"held R data");}
   t.s_rready_i=1;tick();t.s_rready_i=0;t.eval();
  }reads++;
 }
};
int main(int argc,char**argv){try{
 Verilated::commandArgs(argc,argv);unsigned seed=argc>1?std::stoul(argv[1]):1;Sim s(seed);
 for(unsigned b=0;b<5;b++){
  // First write uses full strobes to initialize all subsequently observed bytes.
  s.writes=(s.writes+2)/3*3;s.write(b,0,4,16);s.read(b,0,4,16);
  for(unsigned size=0;size<5;size++)for(unsigned k=0;k<4;k++){
   unsigned off=32+(k<<size);s.write(b,off,size,1);s.read(b,off,size,1);
  }
  unsigned end=b==4?240:8176;s.writes=(s.writes+2)/3*3;s.write(b,end,4,1,0,~0ULL,true);s.read(b,end,4,1);
 }
 s.write(4,240,4,2,3);s.read(4,240,4,2,3);s.read(4,240,4,1);
 s.write(0,0,2,1,3,base(0)&0xffffffffULL);s.read(0,0,2,1,3,base(0)&0xffffffffULL);s.read(0,0,2,1);
 s.t.dma_permit_i=0;s.write(0,0,2,1,2);s.read(0,0,2,1,2);s.t.dma_permit_i=1;s.read(0,0,2,1);
 s.t.master_quiet_i=s.t.stop_i=1;s.t.eval();need(s.t.stop_ack_o&&!s.t.protocol_fault_o,"final drain");
 std::cout<<"PASS native SRAM AXI seed="<<seed<<" reads="<<s.reads<<" cycles="<<s.cycles<<" SIZE0..4 burst16 byte/guard/permit/heldR/heldB/STOP\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL native SRAM AXI "<<e.what()<<"\n";return 1;}}
