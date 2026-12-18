#include "Vr1_matrix_math.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
static void need(bool b,const std::string&m){if(!b)throw std::runtime_error(m);}
static bool equal32(uint32_t a,uint32_t b){return a==b||((a&0x7fffffff)>0x7f800000&&(b&0x7fffffff)>0x7f800000);}
struct Sim {
 Vr1_matrix_math t;unsigned cycles=0,rng=1;
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void tick(){need(++cycles<20000000,"cycle bound");t.clk_i=0;t.eval();t.clk_i=1;t.eval();t.clk_i=0;t.eval();}
 template<class F>void wait(F f){for(unsigned n=0;n<2000;n++){t.eval();if(f())return;tick();}throw std::runtime_error("progress");}
 void reset(){t.rst_ni=0;t.stop_i=t.start_valid_i=t.op_valid_i=t.result_ready_i=0;tick();tick();t.rst_ni=1;tick();need(t.halted_o,"reset halted");}
 void start(unsigned rows,unsigned k,unsigned final,const std::vector<uint32_t>&seed){
  for(unsigned i=0;i<12;i++)t.job_i[i]=0;
  t.job_i[5]=rows;t.job_i[8]=k;t.job_i[9]=final;t.job_i[10]=0x01010304;t.job_i[11]=1;
  for(unsigned i=0;i<16;i++)t.partial_i[i]=i<rows?seed[i]:0x7fc00000;
  t.start_valid_i=1;wait([&]{return t.start_ready_o;});tick();t.start_valid_i=0;
  for(unsigned i=0;i<12;i++)t.job_i[i]=0xffffffff;
  for(unsigned i=0;i<16;i++)t.partial_i[i]=0xdeadbeef;
 }
};
int main(int argc,char**argv){try{
 need(argc>=2,"fixture argument");std::ifstream f(argv[1]);need(bool(f),"fixture open");unsigned count;f>>count;Sim s;s.reset();unsigned rowsum=0;
 for(unsigned c=0;c<count;c++){
  unsigned rows,k,final;f>>rows>>k>>final;rowsum+=rows;
  auto read=[&](unsigned n){std::vector<uint32_t> a(n);for(auto&v:a)f>>v;return a;};
  auto seed=read(rows),x=read(k),sa=read(k/32),w=read(rows*k),sw=read(rows*k/32),expect=read(rows),bf=read(rows);
  need(bool(f),"fixture truncation");s.start(rows,k,final,seed);
  unsigned banks=(rows+3)/4;
  for(unsigned j=0;j<k;j++)for(unsigned b=0;b<banks;b++){
   for(unsigned d=s.random()%3;d;d--)s.tick();
   // Inactive bytes are don't-care and may change on every accepted packet.
   s.t.k_i=j;s.t.bank_i=b;s.t.mask_i=0;s.t.weight_i=s.random();s.t.wscale_i=s.random();
   for(unsigned l=0;l<4;l++)if(b*4+l<rows){unsigned r=b*4+l;s.t.mask_i|=1<<l;
    s.t.weight_i=(s.t.weight_i&~(255U<<(8*l)))|(w[r*k+j]<<(8*l));
    s.t.wscale_i=(s.t.wscale_i&~(255U<<(8*l)))|(sw[r*(k/32)+j/32]<<(8*l));}
   s.t.x_i=x[j];s.t.xscale_i=sa[j/32];s.t.first32_i=j%32==0;s.t.last32_i=j%32==31;s.t.last_i=j+1==k&&b+1==banks;
   s.t.op_valid_i=1;s.wait([&]{need(!s.t.fault_o,"operand fault case="+std::to_string(c));return s.t.op_ready_o;});s.tick();s.t.op_valid_i=0;
   // Change the live input immediately: engine must use its snapshot.
   s.t.weight_i=s.t.wscale_i=0xffffffff;s.t.x_i=s.t.xscale_i=255;
  }
  s.wait([&]{need(!s.t.fault_o,"result fault");return s.t.result_valid_o;});
  std::array<unsigned,16> held{};
  for(unsigned r=0;r<16;r++){
   unsigned got=s.t.result_partial_o[r];need(equal32(got,r<rows?expect[r]:0),"FP32 case="+std::to_string(c)+" row="+std::to_string(r)+" got="+std::to_string(got)+" expected="+std::to_string(r<rows?expect[r]:0));held[r]=got;
   unsigned h=(s.t.result_bf16_o[r/2]>>(16*(r%2)))&65535,ref=r<rows?bf[r]:0;
   need(h==ref||((h&32767)>32640&&(ref&32767)>32640),"BF16 case="+std::to_string(c));
  }
  for(unsigned n=0;n<5;n++){s.tick();need(s.t.result_valid_o&&!s.t.halted_o,"result hold");for(unsigned r=0;r<16;r++)need(s.t.result_partial_o[r]==held[r],"payload hold");}
  s.t.result_ready_i=1;s.tick();s.t.result_ready_i=0;s.tick();need(s.t.halted_o,"completion halt");
 }
 // Stop with FPU work in flight, restart without resetting and reject bad sequence.
 for(unsigned delay=0;delay<48;delay++){
  s.start(1,32,1,std::vector<uint32_t>{0});s.t.bank_i=0;s.t.mask_i=1;s.t.weight_i=0x38;s.t.wscale_i=127;s.t.x_i=0x38;s.t.xscale_i=127;
  // Reach the final K32 word before sweeping delay: this covers MUL, ADD,
  // both scale multiplications, partial ADD and held arithmetic result.
  for(unsigned j=0;j<32;j++){
   s.t.k_i=j;s.t.first32_i=j==0;s.t.last32_i=s.t.last_i=j==31;s.t.op_valid_i=1;
   s.wait([&]{return s.t.op_ready_o;});s.tick();s.t.op_valid_i=0;
  }
  for(unsigned d=0;d<delay;d++)s.tick();s.t.stop_i=1;s.tick();s.tick();need(s.t.halted_o&&!s.t.result_valid_o&&!s.t.fault_o,"stop flush");s.t.stop_i=0;s.tick();
 }
 for(unsigned kind=0;kind<8;kind++){
  s.start(1,32,1,std::vector<uint32_t>{0});s.t.k_i=0;s.t.bank_i=0;s.t.mask_i=1;s.t.weight_i=0x38;s.t.wscale_i=127;s.t.x_i=0x38;s.t.xscale_i=127;s.t.first32_i=1;s.t.last32_i=s.t.last_i=0;
  if(kind==0)s.t.k_i=1;if(kind==1)s.t.bank_i=1;if(kind==2)s.t.mask_i=3;if(kind==3)s.t.weight_i=0x39;if(kind==4)s.t.wscale_i=255;if(kind==5)s.t.x_i=127;if(kind==6)s.t.xscale_i=255;if(kind==7)s.t.last_i=1;
  s.t.op_valid_i=1;s.tick();s.t.op_valid_i=0;need(s.t.fault_o&&!s.t.result_valid_o,"invalid operand rejected");s.t.stop_i=1;s.tick();s.t.stop_i=0;s.tick();need(s.t.halted_o,"fault clear on stop");
 }
 std::cout<<"PASS arithmetic RTL cases="<<count<<" rows="<<rowsum<<" stop_phases=48 invalid=8 cycles="<<s.cycles<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL arithmetic RTL "<<e.what()<<"\n";return 1;}}
