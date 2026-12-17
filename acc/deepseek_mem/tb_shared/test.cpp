// E89: real FP4 decoder + real AXI bridge + real arbiter + real generic SRAM. C++ is only stimulus and oracle.
#include "Vshared_decode_top.h"
#include "verilated.h"
#include <array>
#include <cmath>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
static uint64_t base(unsigned b){return 0x400000000ULL+(b==4?5:b)*65536ULL;}
// Independent oracle: E2M1 value -> E4M3 (bias 7) by arithmetic, not by the RTL table.
static uint8_t e4m3(unsigned nib){
 static const double val[8]={0,0.5,1,1.5,2,3,4,6};
 double v=val[nib&7];uint8_t sign=(nib&8)?0x80:0;
 if(v==0)return sign;
 int e=(int)std::floor(std::log2(v));double mant=v/std::ldexp(1.0,e)-1.0;
 return sign|(uint8_t)(((e+7)<<3)|(unsigned)std::lround(mant*8));
}
struct Sim{
 Vshared_decode_top t;std::mt19937 rng;unsigned cycles=0,decodes=0,axi_bursts=0,consumer_reads=0,stops=0,concurrent_reads=0;
 uint64_t dec_words=0;
 std::array<std::vector<uint32_t>,5> mem; // oracle of what the SRAM must hold
 explicit Sim(unsigned seed):rng(seed){
  for(unsigned b=0;b<5;b++)mem[b].assign(b==4?64:2048,0);
  t.clk_i=0;t.rst_ni=0;t.dma_permit_i=1;t.decoder_allow_i=1;t.consumer_allow_i=0;t.arb_generation_i=7;
  t.stop_i=t.master_quiet_i=0;t.s_awvalid_i=t.s_arvalid_i=t.s_wvalid_i=t.s_bready_i=t.s_rready_i=0;
  t.s_awburst_i=t.s_arburst_i=1;t.s_awid_i=t.s_arid_i=0;t.s_awsize_i=t.s_arsize_i=4;t.s_wlast_i=0;t.s_wstrb_i=0xffff;
  t.dec_start_valid_i=0;t.dec_k_i=32;t.dec_generation_i=7;t.dec_done_ready_i=0;t.consumer_halted_i=1;
  t.c_req_valid_i=0;t.c_bank_i=0;t.c_word_i=0;t.c_write_i=0;t.c_rsp_ready_i=0;
  tick();tick();t.rst_ni=1;tick();}
 void tick(){
  t.clk_i=0;t.eval();t.clk_i=1;t.eval();t.clk_i=0;t.eval();need(++cycles<4000000,"progress bound");
  need(!t.protocol_fault_o,"protocol fault");
  need(!(t.quiet_o&&!t.arb_quiet_o),"store quiet while arbiter busy");
  need(!t.stop_ack_o||(t.dec_halted_o&&t.arb_quiet_o),"stop ACK before decoder halted/arbiter quiet");
 }
 template<class F>void wait(F f,const char*m,unsigned bound=20000){unsigned s=cycles;while(!f()){need(cycles-s<bound,m);tick();}}
 // ---- AXI (DMA/host) ----
 void axi_write(unsigned bank,unsigned word,const std::vector<uint32_t>&d,unsigned expect=0){
  for(size_t pos=0;pos<d.size();){
   size_t beats=std::min<size_t>(16,(d.size()-pos)/4);need(beats>0,"burst size");
   uint64_t a=base(bank)+4ULL*(word+pos);need((a&15)==0&&(a&4095)+beats*16<=4096,"burst geometry");
   t.s_awaddr_i=a;t.s_awlen_i=beats-1;t.s_awsize_i=4;t.s_awvalid_i=1;t.eval();
   wait([&]{return t.s_awready_o;},"AWREADY");tick();t.s_awvalid_i=0;
   for(size_t b=0;b<beats;b++){
    for(unsigned j=0;j<4;j++)t.s_wdata_i[j]=d[pos+4*b+j];
    t.s_wstrb_i=0xffff;t.s_wlast_i=b+1==beats;t.s_wvalid_i=1;t.eval();
    wait([&]{return t.s_wready_o;},"WREADY");tick();t.s_wvalid_i=0;t.eval();
   }
   wait([&]{return t.s_bvalid_o;},"BVALID");need(t.s_bresp_o==expect,"write response");
   t.s_bready_i=1;tick();t.s_bready_i=0;t.eval();axi_bursts++;
   if(expect==0)for(size_t i=0;i<beats*4;i++)mem[bank][word+pos+i]=d[pos+i];
   pos+=beats*4;
  }
 }
 std::vector<uint32_t> axi_read(unsigned bank,unsigned word,unsigned count){
  std::vector<uint32_t> out;
  for(unsigned pos=0;pos<count;){
   unsigned beats=std::min(16U,(count-pos)/4);need(beats>0,"read burst size");
   t.s_araddr_i=base(bank)+4ULL*(word+pos);t.s_arlen_i=beats-1;t.s_arsize_i=4;t.s_arvalid_i=1;t.eval();
   wait([&]{return t.s_arready_o;},"ARREADY");tick();t.s_arvalid_i=0;t.eval();
   for(unsigned b=0;b<beats;b++){
    wait([&]{return t.s_rvalid_o;},"RVALID");need(t.s_rresp_o==0&&bool(t.s_rlast_o)==(b+1==beats),"read response");
    for(unsigned j=0;j<4;j++)out.push_back(t.s_rdata_o[j]);
    t.s_rready_i=1;tick();t.s_rready_i=0;t.eval();
   }
   axi_bursts++;pos+=beats*4;
  }
  return out;
 }
 // ---- tile image ----
 // Fill [0,k/2) packed words and sentinel words [k,k+64) in every weight bank, scale bank 0..63.
 std::array<std::vector<uint32_t>,4> packed;
 void fill(unsigned k){
  for(unsigned b=0;b<4;b++){
   std::vector<uint32_t> img(k+64);
   for(unsigned w=0;w<k+64;w++)img[w]=rng();
   packed[b].assign(img.begin(),img.begin()+k/2);
   axi_write(b,0,img);
  }
  std::vector<uint32_t> sc(64);for(auto&x:sc)x=rng();axi_write(4,0,sc);
 }
 void expect_decoded(unsigned k){
  for(unsigned b=0;b<4;b++)for(unsigned w=0;w<k/2;w++){
   uint32_t lo=0,hi=0;
   for(unsigned j=0;j<4;j++){lo|=uint32_t(e4m3((packed[b][w]>>(4*j))&15))<<(8*j);hi|=uint32_t(e4m3((packed[b][w]>>(4*(j+4)))&15))<<(8*j);}
   mem[b][2*w]=lo;mem[b][2*w+1]=hi;
  }
 }
 void check_mem(unsigned k){
  for(unsigned b=0;b<4;b++){auto r=axi_read(b,0,k+64);for(unsigned w=0;w<k+64;w++)need(r[w]==mem[b][w],"SRAM content vs oracle");}
  auto s=axi_read(4,0,64);for(unsigned w=0;w<64;w++)need(s[w]==mem[4][w],"scale bank changed");
 }
 // ---- decoder ----
 void start(unsigned k,unsigned gen){
  t.dec_k_i=k;t.dec_generation_i=gen;t.dec_start_valid_i=1;t.eval();
  wait([&]{return t.dec_start_ready_o;},"decoder start ready");tick();t.dec_start_valid_i=0;t.eval();
 }
 void finish(bool expect_error){
  wait([&]{return t.dec_done_valid_o;},"decoder done",400000);need(bool(t.dec_done_error_o)==expect_error,"decoder done error flag");
  t.dec_done_ready_i=1;tick();t.dec_done_ready_i=0;t.eval();wait([&]{return t.dec_halted_o;},"decoder halted");
 }
 void decode(unsigned k,bool concurrent_scale_reads=false){
  uint32_t r0=t.dec_reads_o,w0=t.dec_writes_o;start(k,t.arb_generation_i);
  t.dec_generation_i=99; // live input must not leak into requests of the started tile
  if(concurrent_scale_reads){
   while(!t.dec_done_valid_o){auto s=axi_read(4,0,16);for(unsigned i=0;i<16;i++)need(s[i]==mem[4][i],"scale read during decode");concurrent_reads++;}
  }
  finish(false);t.dec_generation_i=t.arb_generation_i;expect_decoded(k);
  need(t.dec_reads_o-r0==4*(k/2)&&t.dec_writes_o-w0==4*k,"decoder native request count");dec_words+=4*k;decodes++;
 }
 // ---- consumer (testbench-driven client port; real consumer arrives later) ----
 std::pair<uint32_t,bool> c_op(unsigned bank,unsigned word,bool write,unsigned hold){
  t.c_bank_i=bank;t.c_word_i=word;t.c_write_i=write;t.c_req_valid_i=1;t.eval();
  wait([&]{return t.c_req_ready_o;},"consumer ready");tick();t.c_req_valid_i=0;t.eval();
  wait([&]{return t.c_rsp_valid_o;},"consumer response");
  uint32_t v=t.c_rdata_o;bool e=t.c_error_o;
  need(!t.arb_quiet_o&&!t.quiet_o,"held consumer response must not be quiet");
  for(unsigned i=0;i<hold;i++){need(!t.arb_quiet_o,"held consumer response must not be quiet");tick();need(t.c_rsp_valid_o&&t.c_rdata_o==v&&bool(t.c_error_o)==e,"consumer response held");}
  t.c_rsp_ready_i=1;tick();t.c_rsp_ready_i=0;t.eval();consumer_reads++;return {v,e};
 }
};
int main(int argc,char**argv){try{
 Verilated::commandArgs(argc,argv);unsigned seed=argc>1?std::stoul(argv[1]):1;Sim s(seed);
 // 1. Decode at several K with DMA fill/readback; scale bank never touched.
 for(unsigned k:{32U,64U,96U,512U}){s.fill(k);s.decode(k,k==64);s.check_mem(k);}
 // 2. Wrong generation at the arbiter: decoder sees an error before any write; memory unchanged.
 s.fill(64);s.t.arb_generation_i=8;s.t.dec_generation_i=7;
 {uint32_t w0=s.t.dec_writes_o;s.start(64,7);s.finish(true);need(s.t.dec_writes_o==w0,"generation mismatch wrote");}
 s.t.arb_generation_i=7;s.check_mem(64);
 // 3. Decoder not permitted: same.
 s.t.decoder_allow_i=0;
 {uint32_t w0=s.t.dec_writes_o;s.start(64,7);s.finish(true);need(s.t.dec_writes_o==w0,"unpermitted decoder wrote");}
 s.t.decoder_allow_i=1;s.check_mem(64);
 // 4. DMA without permit during decode: SLVERR, memory unchanged, decode unaffected.
 s.fill(64);s.start(64,7);s.t.dma_permit_i=0;
 {std::vector<uint32_t> junk(16);for(auto&x:junk)x=s.rng();s.axi_write(4,0,junk,2);}
 s.finish(false);s.t.dma_permit_i=1;s.expect_decoded(64);s.decodes++;s.check_mem(64);
 // 5. Consumer client reads decoded weights through the arbiter; read-only, permit and range guarded.
 s.t.consumer_allow_i=1;
 for(unsigned b=0;b<4;b++)for(unsigned w=0;w<64;w++){auto r=s.c_op(b,w,false,s.rng()%4);need(!r.second&&r.first==s.mem[b][w],"consumer read data");}
 {auto r=s.c_op(4,5,false,1);need(!r.second&&r.first==s.mem[4][5],"consumer scale read");}
 {auto r=s.c_op(0,3,true,0);need(r.second,"consumer write not rejected");}
 {auto r=s.c_op(4,64,false,0);need(r.second,"consumer scale range not rejected");}
 s.t.consumer_allow_i=0;
 {auto r=s.c_op(0,3,false,0);need(r.second,"unpermitted consumer not rejected");}
 s.check_mem(64);
 // 6. STOP at random points of a long decode: no ACK before decoder halted and arbiter quiet; restart works.
 for(unsigned n=0;n<4;n++){
  s.fill(512);s.start(512,7);unsigned run=10+s.rng()%400;for(unsigned c=0;c<run;c++)s.tick();
  need(!s.t.dec_halted_o,"decoder finished before STOP");
  s.t.stop_i=1;s.t.master_quiet_i=1;s.t.eval();
  s.wait([&]{return s.t.stop_ack_o;},"STOP ACK");need(s.t.dec_halted_o&&s.t.arb_quiet_o,"STOP ACK state");
  s.t.stop_i=0;s.t.master_quiet_i=0;s.t.eval();s.stops++;
  s.wait([&]{return s.t.dec_halted_o;},"decoder idle after stop");
 }
 s.fill(64);s.decode(64);s.check_mem(64);
 std::cout<<"PASS shared SRAM decode seed="<<seed<<" decodes="<<s.decodes<<" decoder_words="<<s.dec_words
  <<" axi_bursts="<<s.axi_bursts<<" consumer_ops="<<s.consumer_reads<<" concurrent_scale_reads="<<s.concurrent_reads
  <<" stops="<<s.stops<<" cycles="<<s.cycles<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL shared SRAM decode "<<e.what()<<"\n";return 1;}}
