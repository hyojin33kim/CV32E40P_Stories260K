#include "Vnative_weight_sram.h"
#include "verilated.h"
#include <array>
#include <iostream>
#include <random>
#include <stdexcept>
#include <string>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
struct Sim{
 Vnative_weight_sram t;unsigned cycles=0,transactions=0;int latency;
 explicit Sim(int l):latency(l){t.clk_i=0;t.rst_ni=0;t.req_valid_i=0;t.rsp_ready_i=0;tick();tick();t.rst_ni=1;tick();}
 void tick(){t.clk_i=0;t.eval();t.clk_i=1;t.eval();t.clk_i=0;t.eval();need(++cycles<100000,"progress bound");}
 std::pair<unsigned,bool> op(unsigned b,unsigned word,bool wr,unsigned data,unsigned be,unsigned hold=0){
  need(t.quiet_o,"not quiet before operation");
  t.req_valid_i=1U<<b;t.req_word_i=word;t.req_write_i=wr;t.req_wdata_i=data;t.req_be_i=be;t.eval();
  need(!t.quiet_o,"offered request quiet");need(t.req_ready_o>>b&1,"request ready");
  tick();t.req_valid_i=0;t.eval();
  for(int elapsed=1;elapsed<latency;elapsed++){need(!t.rsp_valid_o,"response latency");tick();}
  need(t.rsp_valid_o==1U<<b,"response endpoint/latency");
  unsigned value=t.rsp_rdata_o[b];bool error=t.rsp_error_o>>b&1;
  for(unsigned c=0;c<hold;c++){
   // Vary idle payloads; no new VALID is offered or withdrawn under backpressure.
   t.req_valid_i=0;t.req_word_i=0;t.req_write_i=1;t.req_wdata_i=~data;t.req_be_i=15;t.eval();
   need(!(t.req_ready_o>>b&1),"accepted request before response consumed");tick();
   need(t.rsp_valid_o==1U<<b&&t.rsp_rdata_o[b]==value&&bool(t.rsp_error_o>>b&1)==error,"response hold");
  }
  t.req_valid_i=0;t.rsp_ready_i=1U<<b;tick();t.rsp_ready_i=0;t.eval();need(t.quiet_o,"not quiet after response");transactions++;
  return {value,error};
 }
};
int main(int argc,char**argv){try{
 Verilated::commandArgs(argc,argv);int latency=argc>1?std::stoi(argv[1]):1;unsigned seed=argc>2?std::stoul(argv[2]):1;
 Sim s(latency);std::mt19937 rng(seed);std::array<std::array<unsigned,2048>,5> model{};
 for(unsigned b=0;b<5;b++)for(unsigned w: {0U,1U,b==4?63U:2047U}){
  unsigned data=rng();need(!s.op(b,w,true,data,15,3).second,"valid write error");model[b][w]=data;
 }
 // Random partial byte updates at initialized words, then independent full-word oracle readback.
 for(unsigned i=0;i<400;i++){
  unsigned b=rng()%5,choice=rng()%3,w=choice==2?(b==4?63:2047):choice,data=rng(),be=rng()%16;
  need(!s.op(b,w,true,data,be,i%5).second,"write error");
  for(unsigned j=0;j<4;j++)if(be>>j&1)model[b][w]=(model[b][w]&~(255U<<(8*j)))|(data&(255U<<(8*j)));
  auto r=s.op(b,w,false,0,15,i%7);need(!r.second&&r.first==model[b][w],"byte enable/read data");
 }
 for(unsigned w: {64U,127U,2047U}){
  need(s.op(4,w,true,0x12345678,15,4).second,"scale address guard");
  need(s.op(4,w,false,0,15,4).second,"scale read guard");
 }
 for(unsigned b=0;b<5;b++)need(s.op(b,0,false,0,15).first==model[b][0],"invalid write alias/bank isolation");
 // Independently held responses across all banks, consumed in reverse order.
 for(unsigned b=0;b<5;b++){
  s.t.req_valid_i=1U<<b;s.t.req_word_i=0;s.t.req_write_i=0;s.t.req_be_i=0;s.t.eval();
  need(s.t.req_ready_o>>b&1,"independent bank blocked");s.tick();
 }
 s.t.req_valid_i=0;for(int c=0;c<latency+1;c++)s.tick();
 need(s.t.rsp_valid_o==31&&!s.t.quiet_o,"parallel bank completions");
 for(unsigned b=0;b<5;b++)need(!(s.t.rsp_error_o>>b&1)&&s.t.rsp_rdata_o[b]==model[b][0],"parallel bank data");
 for(unsigned b=5;b>0;b--){s.t.rsp_ready_i=1U<<(b-1);s.tick();need(s.t.rsp_valid_o==((1U<<(b-1))-1),"independent response retirement");}
 s.t.rsp_ready_i=0;s.t.eval();need(s.t.quiet_o,"parallel drain quiet");s.transactions+=5;
 // Reset only when drained; array contents must survive controller reset.
 s.t.rst_ni=0;s.tick();s.t.rst_ni=1;s.tick();
 for(unsigned b=0;b<5;b++)need(s.op(b,0,false,0,15).first==model[b][0],"reset changed memory contents");
 s.t.req_valid_i=3;s.t.eval();need(s.t.protocol_fault_o&&!s.t.req_ready_o&&!s.t.quiet_o,"multihot guard");
 s.tick();s.t.req_valid_i=0;s.t.eval();need(s.t.protocol_fault_o&&!s.t.quiet_o,"sticky protocol fault");
 std::cout<<"PASS native SRAM latency="<<latency<<" seed="<<seed<<" transactions="<<s.transactions<<" cycles="<<s.cycles<<" byte/hold/guard/parallel/reset/multihot\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL native SRAM "<<e.what()<<"\n";return 1;}}
