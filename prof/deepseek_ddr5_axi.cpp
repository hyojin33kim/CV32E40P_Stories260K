#include "Vddr5_axi_fixture.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <map>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <cstdint>
static Vddr5_axi_fixture d;
using Word=std::array<uint32_t,4>;
static constexpr uint64_t BASE=0x100000000ULL, CAP=0x08000000ULL;
static uint64_t ticks=0,rng=1;
static unsigned writes=0,reads=0,rejects=0,stores=0,holdB=0,holdR=0,stallAW=0,stallAR=0,stallW=0;
static std::map<uint64_t,uint8_t> oracle;
static uint64_t random64(){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;return rng;}
static bool clk(unsigned p,unsigned phase=0){return ((ticks+p-phase)%p)<p/2;}
static void tick(){
 d.sys_clk=clk(64);d.sys2x_clk=clk(32);d.sys4x_clk=clk(16);d.sys4x_ddr_clk=clk(8);
 d.sys4x_180_clk=clk(16,8);d.sys4x_180_ddr_clk=clk(8);d.sys2x_90_clk=clk(32,4);
 d.sys4x_90_clk=clk(16,4);d.sys4x_90_ddr_clk=clk(8,4);d.sys8x_ddr_clk=clk(4);
 d.eval();++ticks;if(Verilated::gotFinish())throw std::runtime_error("DRAM model Finish");
}
static void monitorBackend();
static void cycle(){d.eval();monitorBackend();for(int i=0;i<64;i++)tick();}
static void reset(bool r){d.sys_rst=r;d.sys2x_rst=r;d.sys4x_rst=r;d.sys4x_ddr_rst=r;
 d.sys4x_180_rst=r;d.sys4x_180_ddr_rst=r;d.sys2x_90_rst=r;d.sys4x_90_rst=r;
 d.sys4x_90_ddr_rst=r;d.sys8x_ddr_rst=r;}
static void require(bool ok,const char*msg){if(!ok)throw std::runtime_error(msg);}
static Word getWord(const VlWide<4>&v){return {v[0],v[1],v[2],v[3]};}
static void monitorBackend(){
 static bool aw=false,w=false,ar=false;static Word wd{};
 static uint64_t aa=0,ra=0;static unsigned al=0,as=0,ai=0,rl=0,rs=0,ri=0,strb=0;static bool last=false;
 if(aw)require(d.tap_aw_valid&&d.tap_aw_addr==aa&&d.tap_aw_len==al&&d.tap_aw_size==as&&d.tap_aw_id==ai,"backend AW held changed");
 if(ar)require(d.tap_ar_valid&&d.tap_ar_addr==ra&&d.tap_ar_len==rl&&d.tap_ar_size==rs&&d.tap_ar_id==ri,"backend AR held changed");
 if(w)require(d.tap_w_valid&&getWord(d.tap_w_data)==wd&&d.tap_w_strb==strb&&bool(d.tap_w_last)==last,"backend W held changed");
 aw=d.tap_aw_valid&&!d.tap_aw_ready;w=d.tap_w_valid&&!d.tap_w_ready;ar=d.tap_ar_valid&&!d.tap_ar_ready;
 aa=d.tap_aw_addr;al=d.tap_aw_len;as=d.tap_aw_size;ai=d.tap_aw_id;
 ra=d.tap_ar_addr;rl=d.tap_ar_len;rs=d.tap_ar_size;ri=d.tap_ar_id;
 wd=getWord(d.tap_w_data);strb=d.tap_w_strb;last=d.tap_w_last;
}
static void setWord(VlWide<4>&v,const Word&w){for(int i=0;i<4;i++)v[i]=w[i];}
static uint8_t byte(const Word&w,unsigned b){return (w[b/4]>>(8*(b%4)))&255;}
static Word randomWord(){return {uint32_t(random64()),uint32_t(random64()),uint32_t(random64()),uint32_t(random64())};}
static void initialize(){
    d.cfg_phy_dq_dqs_ratio=8; d.cfg_dfii_control=32;
    reset(true); d.cfg_phy_rst=1;
    for(int i=0;i<32;i++) cycle();
    reset(false); d.cfg_phy_enable_fifos=1; d.cfg_phy_rst=0;
    // Actual DFII command-injector sequence: RESET low, CS low >= tINIT2,
    // then RESET high. DRAM MR/training remain pre-initialized in this fixture.
    d.cfg_init_phase_addr=15;
    d.cfg_init_command_storage=(1<<14)|31;
    d.cfg_init_store_continuous_cmd=1; cycle();
    d.cfg_init_store_continuous_cmd=0; cycle();
    d.cfg_init_issue_command=1; cycle();
    d.cfg_init_issue_command=0;
    for(int i=0;i<128;i++) cycle();
    d.cfg_phy_reset_release=1;
    for(int i=0;i<384;i++) cycle();
    d.cfg_dfii_control=40;
    for(int i=0;i<32;i++) cycle();
    d.cfg_init_command_storage=31;
    d.cfg_init_store_continuous_cmd=1; cycle();
    d.cfg_init_store_continuous_cmd=0; cycle();
    d.cfg_init_issue_command=1; cycle();
    d.cfg_init_issue_command=0;
    for(int i=0;i<32;i++) cycle();
    d.cfg_dfii_control=9;
    for(int i=0;i<128;i++) cycle();
    d.cfg_phy_dly_sel=3;
    d.cfg_phy_dly_sel=3;
    d.cfg_phy_ck_wdly_inc=1;cycle();d.cfg_phy_ck_wdly_inc=0;
    for(int i=0;i<32;i++)cycle();
}
struct Request {uint64_t addr;unsigned len=0,size=4,burst=1,id=5,lock=0;};
struct Beat{Word data;uint16_t strb;bool last;};
static unsigned laneMask(uint64_t addr,unsigned size){return ((1U<<(1U<<size))-1)<<(addr&15);}
static std::vector<Beat> payload(const Request&q,bool partial=false){
 std::vector<Beat> v;for(unsigned i=0;i<=q.len;i++){
  unsigned mask=q.size<=4?laneMask(q.addr+(uint64_t(i)<<q.size),q.size)&65535:65535;
  if(partial) mask&=unsigned(random64());
  v.push_back({randomWord(),uint16_t(mask),i==q.len});
 }return v;
}
static void write(const Request&q,const std::vector<Beat>&v,unsigned resp=0,unsigned order=0,unsigned admissionDelay=0){
 require(v.size()==q.len+1,"test write length");
 unsigned w=0;bool aw=false,offered=false,bseen=false;unsigned wait=0;unsigned hold=17;
 uint32_t ba=d.mon_aw_count,bw=d.mon_w_count;
 d.s_b_ready=0;d.s_aw_valid=0;d.s_w_valid=0;
 d.s_aw_addr=q.addr;d.s_aw_len=q.len;d.s_aw_size=q.size;d.s_aw_burst=q.burst;d.s_aw_id=q.id;d.s_aw_lock=q.lock;
 unsigned savedId=0,savedResp=0;
 for(unsigned n=0;n<50000;n++){
  d.mem_ready=n>=admissionDelay;
  if(!aw && (order!=1 || w==v.size())) d.s_aw_valid=1;
  if(w<v.size() && !offered && (order!=2 || aw) && (random64()%4)){
   offered=true;d.s_w_valid=1;setWord(d.s_w_data,v[w].data);d.s_w_strb=v[w].strb;d.s_w_last=v[w].last;
  }
  d.eval();
  bool ah=d.s_aw_valid&&d.s_aw_ready,wh=d.s_w_valid&&d.s_w_ready;
  stallAW+=d.s_aw_valid&&!d.s_aw_ready;stallW+=d.s_w_valid&&!d.s_w_ready;
  stallAR+=d.s_ar_valid&&!d.s_ar_ready;
  require(d.mon_reserved_reads<=4,"read credit overflow");
  if(bseen){require(d.s_b_valid,"BVALID withdrawn");require(d.s_b_id==savedId&&d.s_b_resp==savedResp,"held B changed");}
  if(d.s_b_valid){
   if(!bseen){savedId=d.s_b_id;savedResp=d.s_b_resp;bseen=true;}
   if(wait++<hold){++holdB;require(!d.s_aw_ready&&!d.s_ar_ready,"new address accepted during held B");}
   else d.s_b_ready=1;
  }
  bool bh=d.s_b_valid&&d.s_b_ready;cycle();
  if(ah){aw=true;d.s_aw_valid=0;d.s_aw_addr=~q.addr;d.s_aw_id=q.id^15;}
  if(wh){++w;offered=false;d.s_w_valid=0;}
  if(bh){
   d.s_b_ready=0;require(aw&&w==v.size(),"premature B");require(savedId==q.id,"B ID");
   if(savedResp!=resp){printf("DETAIL B addr=%016lx got=%u expected=%u\n",q.addr,savedResp,resp);throw std::runtime_error("B response");}
   require(d.mon_aw_count-ba==(resp==0?1U:0U),"rejected write forwarded AW");
   require(d.mon_w_count-bw==(resp==0?v.size():0U),"rejected write forwarded W");
   if(resp==0){for(unsigned i=0;i<v.size();i++)for(unsigned b=0;b<16;b++)if(v[i].strb&(1<<b))
    oracle[((q.addr+(uint64_t(i)<<q.size))&~15ULL)+b]=byte(v[i].data,b);}
   ++writes;if(resp)++rejects;return;
  }
 }
 throw std::runtime_error("AXI write timeout");
}
static void read(const Request&q,unsigned resp=0,unsigned admissionDelay=0){
 d.s_ar_addr=q.addr;d.s_ar_len=q.len;d.s_ar_size=q.size;d.s_ar_burst=q.burst;d.s_ar_id=q.id;d.s_ar_lock=q.lock;
 d.s_ar_valid=1;d.s_r_ready=0;bool ar=false,held=false;unsigned i=0,wait=0;
 Word previous{};unsigned previousResp=0,previousId=0;bool previousLast=false;uint32_t count=d.mon_ar_count;
 for(unsigned n=0;n<50000;n++){
  d.mem_ready=n>=admissionDelay;
  d.eval();bool ah=d.s_ar_valid&&d.s_ar_ready;stallAR+=d.s_ar_valid&&!d.s_ar_ready;
  require(d.mon_reserved_reads<=4,"read credit overflow");
  if(held){require(d.s_r_valid,"RVALID withdrawn");require(getWord(d.s_r_data)==previous&&d.s_r_resp==previousResp&&d.s_r_id==previousId&&bool(d.s_r_last)==previousLast,"held R changed");}
  if(d.s_r_valid){
   if(!held){previous=getWord(d.s_r_data);previousResp=d.s_r_resp;previousId=d.s_r_id;previousLast=d.s_r_last;held=true;wait=0;}
   d.s_r_ready=wait++>=((i%3)==0?40U:3U) && random64()%3;
   if(!d.s_r_ready)++holdR;
  }
  bool rh=d.s_r_valid&&d.s_r_ready;
  if(rh){
   require(d.s_r_id==q.id,"R ID");require(d.s_r_resp==resp,"R response");require(bool(d.s_r_last)==(i==q.len),"R last");
   Word got=getWord(d.s_r_data);
   if(resp)require(got==Word{},"error read data nonzero");
   else {uint64_t a=q.addr+(uint64_t(i)<<q.size);for(unsigned b=0;b<(1U<<q.size);b++){
    unsigned lane=(a&15)+b;auto expected=oracle.find(a+b);require(expected!=oracle.end(),"test uninitialized byte");
    if(byte(got,lane)!=expected->second){printf("DETAIL R addr=%016lx lane=%u got=%02x expected=%02x beat=%u\n",a,lane,byte(got,lane),expected->second,i);throw std::runtime_error("R data mismatch");}
   }}
  }
  cycle();if(ah){ar=true;d.s_ar_valid=0;d.s_ar_addr=~q.addr;d.s_ar_id=q.id^15;}
  if(rh){held=false;d.s_r_ready=0;if(i++==q.len){require(ar,"R before AR");require(d.mon_ar_count-count==(resp==0?1U:0U),"rejected read forwarded AR");++reads;if(resp)++rejects;return;}}
 }
 throw std::runtime_error("AXI read timeout");
}
static void checkStored(){
 for(int i=0;i<256;i++)cycle();
 for(auto entry:oracle){uint64_t off=entry.first-BASE;d.peek_bank=(off>>10)&31;d.peek_addr=((off>>15)<<10)|(off&1023);d.eval();
  if(d.peek_data!=entry.second){printf("DETAIL STORE addr=%016lx got=%02x expected=%02x\n",entry.first,unsigned(d.peek_data),entry.second);throw std::runtime_error("model stored byte mismatch");}++stores;
 }
}
int main(int argc,char**argv){
 Verilated::commandArgs(argc,argv);rng=argc>1?std::strtoull(argv[1],nullptr,0):1;uint64_t seed=rng;
 try{
  initialize();d.mem_ready=1;
  Request q{BASE};
  // Hold a concurrent AR while AW wins arbitration; preserve AR until accepted.
  d.s_ar_valid=1;d.s_ar_addr=q.addr;d.s_ar_len=q.len;d.s_ar_size=q.size;
  d.s_ar_burst=q.burst;d.s_ar_id=q.id;d.s_ar_lock=q.lock;
  write(q,payload(q),0,0,8);read(q,0,8);checkStored();
  for(unsigned len: {1U,3U,7U,15U}){Request a{BASE+0x100+len*256,len,4,1,len&15};write(a,payload(a),0,len%3);read(a);}
  checkStored();
  for(unsigned sz=0;sz<=4;sz++){Request a{BASE+0x3000+sz*256,15,sz,1,sz};write(a,payload(a),0,2);read(a);write(a,payload(a,true),0,1);read(a);}
  for(unsigned bank=0;bank<32;bank++){Request a{BASE+0x10000+bank*1024,3,4,1,bank&15};write(a,payload(a),0,bank%3);read(a);}
  for(unsigned k=0;k<32;k++){Request a{BASE+(random64()&0x7ffff00),unsigned(random64()&15),4,1,unsigned(random64()&15)};
   write(a,payload(a),0,k%3);read(a);write(a,payload(a,true),0,(k+1)%3);read(a);}
  checkStored();
  Request hi{BASE+CAP-256,15,4,1,15};write(hi,payload(hi),0,1);read(hi);checkStored();
  Request lastByte{BASE+CAP-1,0,0};write(lastByte,payload(lastByte));read(lastByte);checkStored();
  std::vector<Request> bad={{BASE-16},{BASE+CAP},{0},{0x200000000ULL},{~0ULL-15,1},
    {BASE+CAP-16,1},{BASE+4096-16,1},{BASE+1},{BASE,0,5},{BASE,16},{BASE,0,4,0},{BASE,0,4,2},{BASE,0,4,1,2,1}};
  for(unsigned k=0;k<bad.size();k++){auto a=bad[k];unsigned expected=(k<6)?3:2;write(a,payload(a),expected,2);read(a,expected);checkStored();}
  Request oversized{BASE,255,0};write(oversized,payload(oversized),2,2);read(oversized,2);
  Request a{BASE+0x5000,3};write(a,payload(a));
  auto early=payload(a);early[0].last=true;write(a,early,2,2);read(a);checkStored();
  auto missing=payload(a);missing.back().last=false;write(a,missing,2,2);read(a);checkStored();
  Request sentinel{BASE+0x6000,3};write(sentinel,payload(sentinel));read(sentinel);
  Request narrow{BASE+0x6000,3,0};auto invalid=payload(narrow);invalid[1].strb=0xffff;write(narrow,invalid,2,2);checkStored();
  require(d.mon_peak_reads==4 && d.mon_reserved_reads==0,"read credits not exercised/drained");
  require(stallAW>0&&stallAR>0&&stallW>0&&d.mon_backend_w_stall>0,"backpressure not exercised");
  printf("COUNTS seed=%lu writes=%u reads=%u rejects=%u stores=%u heldB=%u heldR=%u awstall=%u arstall=%u wstall=%u backend_wstall=%u peak_reads=%u\n",seed,writes,reads,rejects,stores,holdB,holdR,stallAW,stallAR,stallW,unsigned(d.mon_backend_w_stall),unsigned(d.mon_peak_reads));
  puts("PASS DDR5 AXI128 guard and backpressure");return 0;
 }catch(const std::exception&e){printf("FAIL %s\n",e.what());return 1;}
}
