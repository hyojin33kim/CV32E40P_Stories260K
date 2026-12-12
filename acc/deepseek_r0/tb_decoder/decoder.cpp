#include "Vr0_fp4_decoder.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <cmath>
#include <iostream>
#include <stdexcept>
#include <tuple>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
// Independent value-based E2M1 -> E4M3 oracle, including negative zero.
static unsigned oracle(unsigned code){
 unsigned a=code&7;double v=a<2?a*0.5:std::ldexp(1.0+(a&1)*0.5,int(a/2)-1);
 for(unsigned b=0;b<127;b++){unsigned e=b>>3,m=b&7;double f=e?std::ldexp(1.0+m/8.0,int(e)-7):std::ldexp(double(m),-9);
  if(v==f)return b|((code&8)<<4);
 }throw std::runtime_error("oracle not exact");
}
struct Sim{
 Vr0_fp4_decoder t;unsigned rng,cycles=0,requests=0,replies=0,k=0;int fail_at=-1;
 bool pending=false,ready=true,respond=true,reqheld=false,doneheld=false;unsigned delay=0;
 unsigned bank=0,word=0,data=0,be=0;bool write=false,error=false;
 std::array<std::vector<unsigned char>,5> mem,expected;
 using Req=std::tuple<unsigned,unsigned,unsigned,unsigned,unsigned,unsigned>;
 Req held{};unsigned donegen=0,doneerr=0;
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 Req req(){return {t.req_bank_o,t.req_word_o,t.req_write_o,t.req_wdata_o,t.req_be_o,t.req_generation_o};}
 void cycle(){
  need(++cycles<30000000,"cycle limit");t.clk_i=0;t.req_ready_i=ready&&random()%4;t.rsp_valid_i=0;t.rsp_error_i=0;
  if(pending){if(delay)delay--;if(!delay&&respond){
    t.rsp_valid_i=1;t.rsp_error_i=error;t.rsp_rdata_i=0;
    for(unsigned j=0;j<4;j++)t.rsp_rdata_i|=unsigned(mem[bank][word*4+j])<<(8*j);
  }}
  t.eval();
  if(reqheld)need(t.req_valid_o&&req()==held,"request hold");
  if(doneheld)need(t.done_valid_o&&t.done_generation_o==donegen&&t.done_error_o==doneerr,"done hold");
  reqheld=t.req_valid_o&&!t.req_ready_i;held=req();
  doneheld=t.done_valid_o&&!t.done_ready_i&&!t.stop_i;donegen=t.done_generation_o;doneerr=t.done_error_o;
  if(t.done_valid_o)need(!pending&&!t.req_valid_o,"early done");
  if(t.halted_o)need(!pending&&!t.req_valid_o,"early halted");
  bool rq=t.req_valid_o&&t.req_ready_i,rs=t.rsp_valid_i&&t.rsp_ready_o;
  if(rq){need(!pending,"multiple requests");std::tie(bank,word,write,data,be,std::ignore)=req();
    need(bank<4&&word<k,"bank/scale access");need(t.req_generation_o==0x12345678,"generation snapshot");need(be==15,"write enables");
    error=int(requests)==fail_at;requests++;
    if(write)for(unsigned j=0;j<4;j++)if(be>>j&1)mem[bank][word*4+j]=(data>>(8*j))&255;
  }
  t.clk_i=1;t.eval();
  if(rs){pending=false;replies++;}
  if(rq){pending=true;delay=1+random()%8;}
 }
 template<class F>void wait(F f,const char*m){for(unsigned n=0;n<120000;n++){t.eval();if(f())return;cycle();}throw std::runtime_error(m);}
 void reset(){pending=reqheld=doneheld=false;ready=respond=true;requests=replies=0;fail_at=-1;
  t.rst_ni=0;t.stop_i=t.start_valid_i=t.done_ready_i=0;cycle();cycle();t.rst_ni=1;cycle();}
 void init(unsigned kval,unsigned pattern){reset();k=kval;
  for(auto&b:mem)for(auto&x:b)x=0xa5;
  for(unsigned b=0;b<4;b++)for(unsigned j=0;j<k*2;j++)mem[b][j]=pattern==0?unsigned((j*2+ b*3)&15)|(((j*2+1+b*3)&15)<<4):random();
  expected=mem;
  for(unsigned b=0;b<4;b++)for(unsigned j=0;j<k*4;j++)expected[b][j]=oracle((mem[b][j/2]>>(4*(j%2)))&15);
 }
 void start(unsigned kval){t.valid_k_i=kval;t.generation_i=0x12345678;t.start_valid_i=1;wait([&]{return t.start_ready_o;},"start timeout");cycle();t.start_valid_i=0;t.valid_k_i=0;t.generation_i=0;}
 void finish(){wait([&]{return t.done_valid_o;},"done timeout");need(!t.done_error_o,"unexpected error");need(requests==6*k&&requests==replies,"transaction count/tail");
  need(mem==expected,"expanded bytes/guard/scale");for(unsigned j=0;j<9;j++)cycle();t.done_ready_i=1;cycle();t.done_ready_i=0;need(t.halted_o,"done retire");}
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1,cases=0;Sim s(seed);
 for(unsigned k=32;k<=512;k+=32)for(unsigned p=0;p<2;p++){s.init(k,p);s.start(k);s.finish();cases++;}
 for(unsigned k:{0U,1U,31U,33U,511U,513U,1023U}){s.init(32,0);s.start(k);s.wait([&]{return s.t.done_valid_o;},"bad K done");need(s.t.done_error_o&&!s.requests,"invalid K accessed memory");for(unsigned j=0;j<5;j++)s.cycle();cases++;}
 // Error at first/middle/final transaction, read/low-write/high-write phases.
 for(unsigned fault:{0U,1U,2U,95U,96U,189U,190U,191U}){
  s.init(32,1);s.fail_at=fault;s.start(32);s.wait([&]{return s.t.done_valid_o;},"error done");need(s.t.done_error_o&&s.requests==fault+1&&s.requests==s.replies,"error continuation");cases++;
 }
 // Stop with a held offered request, or a pending response, in all three phases.
 for(unsigned phase=0;phase<3;phase++)for(unsigned mode=0;mode<2;mode++){
  s.init(32,1);s.start(32);
  while(s.requests<phase)s.cycle();
  if(mode==0){s.ready=false;s.wait([&]{return s.t.req_valid_o;},"offered request");s.cycle();}
  else{s.wait([&]{return s.requests==phase+1;},"accepted request");s.respond=false;}
  s.t.stop_i=1;s.doneheld=false;unsigned before=s.requests;
  for(unsigned j=0;j<17;j++){s.cycle();need(!s.t.halted_o&&!s.t.done_valid_o,"stop before outstanding drain");}
  s.ready=s.respond=true;s.wait([&]{return s.t.halted_o;},"stop drain");need(s.requests==before+(mode==0)&&s.requests==s.replies,"stop issued extra work");
  for(unsigned j=0;j<5;j++)s.cycle();s.t.stop_i=0;s.cycle();s.init(32,0);s.start(32);s.finish();cases++;
 }
 // Stop while done is held: cancellation has no transactions and no held completion.
 s.init(32,1);s.start(32);s.wait([&]{return s.t.done_valid_o;},"held done stop");s.t.stop_i=1;s.doneheld=false;s.cycle();need(s.t.halted_o&&!s.t.done_valid_o,"held done cancellation");cases++;
 std::cout<<"PASS decoder seed="<<seed<<" cases="<<cases<<" K32..512/all16codes/signed-zero/tail/guard/scale/error/stop/hold\n";
 return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL decoder "<<e.what()<<"\n";return 1;}}
