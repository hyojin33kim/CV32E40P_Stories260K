#include "Vr0_native_bank_joint.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <iostream>
#include <stdexcept>
#include <cstdint>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
static constexpr uint64_t BASE=0x400000000ULL;
struct Sim{
 Vr0_native_bank_joint t;std::array<std::vector<uint8_t>,5> mem;unsigned rng,requests=0,responses=0,writes=0;int error_at=-1;
 bool pending=false,committed=false,write=false,error=false,allow=true;unsigned bank=0,word=0,data=0,be=0,delay=0;
 Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void cycle(){
  t.clk_i=0;t.n_req_ready_i=random()%3?31:0;t.n_rsp_valid_i=0;t.n_error_i=0;for(unsigned b=0;b<5;b++)t.n_rdata_i[b]=0;
  if(pending){if(delay)delay--;if(!delay&&allow){
   if(!committed){if(write)for(unsigned j=0;j<4;j++)if(be>>j&1)mem[bank][word*4+j]=(data>>(8*j))&255;committed=true;}
   unsigned value=0;for(unsigned j=0;j<4;j++)value|=unsigned(mem[bank][word*4+j])<<(8*j);
   t.n_rdata_i[bank]=value;t.n_rsp_valid_i=1<<bank;t.n_error_i=error?(1<<bank):0;
  }}t.eval();
  need(!t.native_fault_o && !t.protocol_fault_o,"joint protocol fault");
  if(t.rsp_valid_o)need(!pending && !t.n_req_valid_o && requests==responses,"R0 completion before native commit");
  bool rq=t.n_req_valid_o&t.n_req_ready_i,rs=t.n_rsp_valid_i&t.n_rsp_ready_o;
  if(rq){need(!pending,"joint multiple native outstanding");bank=0;while(!(t.n_req_valid_o>>bank&1))bank++;
   word=t.n_word_o;need(word*4+4<=mem[bank].size(),"joint native range");write=t.n_write_o;data=t.n_wdata_o;be=t.n_be_o;error=int(requests)==error_at;requests++;if(write)writes++;
  }
  t.clk_i=1;t.eval();
  if(rs){need(pending,"joint unsolicited response");pending=false;responses++;}
  if(rq){pending=true;committed=false;delay=1+random()%9;}
 }
 template<class F>void wait(F fn,const char*m){for(unsigned c=0;c<30000;c++){t.eval();if(fn())return;cycle();}throw std::runtime_error(m);}
 void reset(){pending=false;requests=responses=writes=0;error_at=-1;allow=true;
  t.rst_ni=0;t.req_valid_i=t.rsp_ready_i=t.quiesce_i=t.bus_isolated_i=0;t.dma_permit_i=1;cycle();cycle();t.rst_ni=1;cycle();
  for(unsigned b=0;b<5;b++)for(unsigned j=0;j<mem[b].size();j++)mem[b][j]=(j*13+b*31)&255;
 }
 void start(unsigned kind,uint64_t src,uint64_t dst,unsigned n){t.req_kind_i=kind;t.req_src_i=src;t.req_dst_i=dst;t.req_length_i=n;t.req_epoch_i=7;t.req_tag_i=123;t.req_valid_i=1;
  wait([&]{return t.req_ready_o;},"joint req timeout");cycle();t.req_valid_i=0;t.req_src_i=0xdead;t.req_dst_i=0xbeef;t.eval();}
 void done(bool error,unsigned n){wait([&]{return t.rsp_valid_o;},"joint response timeout");need(t.rsp_error_o==error && t.rsp_bytes_o==(error?0:n) && t.rsp_epoch_o==7 && t.rsp_tag_o==123,"joint completion fields");
  for(unsigned c=0;c<5;c++){cycle();need(t.rsp_valid_o,"joint response unstable");}
  t.rsp_ready_i=1;cycle();t.rsp_ready_i=0;t.eval();}
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1;Sim s(seed);unsigned cases=0;
 for(unsigned src=0;src<16;src++)for(unsigned dst=0;dst<16;dst++)for(unsigned n:{1U,3U,16U,31U,64U,127U,256U}){
  s.reset();auto expected=s.mem[1];for(unsigned j=0;j<n;j++)expected[dst+j]=s.mem[0][src+j];
  s.start(0,BASE+src,BASE+65536+dst,n);s.done(false,n);need(s.mem[1]==expected,"joint COPY bytes/guards");cases++;
 }
 for(unsigned fault:{0U,20U,40U}){
  s.reset();s.error_at=fault;s.start(0,BASE,BASE+65536,128);s.done(true,128);need(s.requests==fault+1,"joint native after error");cases++;
 }
 s.reset();s.start(0,BASE,BASE+5*65536+240,32);s.done(true,32);need(!s.writes,"joint DECERR write");cases++;
 s.reset();s.t.dma_permit_i=0;s.start(0,BASE,BASE+65536,32);s.done(true,32);need(!s.requests,"joint owner bypass");cases++;
 s.reset();s.start(1,0,BASE+65536+1,31);s.done(false,31);for(unsigned j=1;j<=31;j++)need(s.mem[1][j]==0,"joint ZERO bytes");cases++;
 // Stop while local write is accepted; R0 must finish this offered burst.
 s.reset();s.start(0,BASE,BASE+65536,128);
 s.wait([&]{return s.writes>0;},"joint no write");s.allow=false;s.t.quiesce_i=1;
 for(unsigned c=0;c<25;c++){s.cycle();need(!s.t.native_stop_ack_o && !s.t.quiesce_ack_o,"joint early drain ACK");}
 s.allow=true;s.done(true,128);s.wait([&]{return s.t.native_stop_ack_o && s.t.quiesce_ack_o;},"joint stop drain timeout");cases++;
 std::cout<<"PASS R0+native bridge seed="<<seed<<" cases="<<cases<<" COPY align16x16 lengths7 native_error3 ZERO/owner/DECERR/stop\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL R0+native bridge "<<e.what()<<"\n";return 1;}}
