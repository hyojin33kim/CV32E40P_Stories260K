#include "Vr1_dense_consumer.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
static void need(bool b,const std::string&m){if(!b)throw std::runtime_error(m);}
static bool eq(uint32_t a,uint32_t b){return a==b||((a&0x7fffffff)>0x7f800000&&(b&0x7fffffff)>0x7f800000);}
struct C{unsigned fmt,rows,k,last,ms,n,off,gen;std::vector<uint32_t>seed,x,sa,expected,bf;std::vector<std::array<unsigned,3>> memory;};
struct Sim{
 Vr1_dense_consumer t;unsigned rng,cycles=0,reads=0,epoch=1;bool pending=false,holdreq=false,holdrsp=false,injecterror=false;unsigned bank=0,word=0,delay=0;
 std::array<std::array<uint32_t,2048>,5>mem{};C c;
 explicit Sim(unsigned seed):rng(seed){reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void tick(){
  need(++cycles<30000000,"cycle bound");t.clk_i=0;t.req_ready_i=!holdreq&&!pending&&(random()%4!=0);t.rsp_valid_i=0;t.rsp_error_i=0;
  if(pending){if(delay)delay--;if(!delay&&!holdrsp){t.rsp_valid_i=1;t.rsp_data_i=mem[bank][word];t.rsp_error_i=injecterror;}}
  t.eval();bool rq=t.req_valid_o&&t.req_ready_i,rs=t.rsp_valid_i&&t.rsp_ready_o;
  if(rq){need(!pending,"multiple native pending");unsigned scales=c.fmt==0?(c.k/32+3)/4:0,groups=c.fmt==0?(c.rows+3)/4:(c.rows+1)/2,eb,ew;
   if(reads<scales){eb=4;ew=reads;}else{unsigned p=reads-scales,j=p/groups,g=p%groups;eb=g%4;ew=j+(c.fmt!=0&&g>=4?512:0);}
   need(t.req_bank_o==eb&&t.req_word_o==ew,"native bank/scale plan");bank=t.req_bank_o;word=t.req_word_o;reads++;
  }
  t.clk_i=1;t.eval();if(rs)pending=false;if(rq){pending=true;delay=1+random()%5;}t.rsp_valid_i=0;t.eval();
 }
 template<class F>void wait(F f){for(unsigned z=0;z<1000000;z++){t.eval();if(f())return;tick();}throw std::runtime_error("progress state="+std::to_string(t.state_o));}
 void reset(){t.rst_ni=0;t.stop_i=t.start_valid_i=t.result_ready_i=t.result_discard_i=0;t.rsp_valid_i=0;pending=holdreq=holdrsp=injecterror=false;reads=0;epoch=1;tick();tick();t.rst_ni=1;tick();}
 void prepare(const C&v){c=v;reads=0;for(auto&b:mem)b.fill(0xffffffff);for(auto r:c.memory)mem[r[0]][r[1]]=r[2];
  t.format_i=c.fmt;t.rows_i=c.rows;t.k_i=c.k;t.final_i=c.last;t.job_i=7;t.epoch_i=epoch;t.generation_i=c.gen;t.m_total_i=c.ms+c.rows;t.m_start_i=c.ms;t.n_total_i=c.n;t.k_offset_i=c.off;
  for(unsigned j=0;j<512;j++)t.activation_i[j]=0xffffffff;
  unsigned bits=c.fmt==0?8:c.fmt==1?16:32;
  for(unsigned j=0;j<c.k;j++){unsigned b=j*bits,w=b/32,s=b%32,mask=bits==32?0xffffffff:((1U<<bits)-1);t.activation_i[w]=(t.activation_i[w]&~(mask<<s))|(c.x[j]<<s);}
  for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0xffffffff;
  for(unsigned j=0;j<c.k/32;j++){unsigned s=j%4*8;t.activation_scale_i[j/4]=(t.activation_scale_i[j/4]&~(255U<<s))|(c.sa[j]<<s);}
  for(unsigned j=0;j<16;j++)t.partial_i[j]=j<c.rows?c.seed[j]:0;t.eval();
 }
 void submit(){t.start_valid_i=1;wait([&]{need(!t.start_reject_o,"job rejected");return t.start_ready_o;});tick();t.start_valid_i=0;
  for(unsigned j=0;j<512;j++)t.activation_i[j]=0x7fffffff;for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0xffffffff;for(unsigned j=0;j<16;j++)t.partial_i[j]=0xdeadbeef;
 }
 void finish(){wait([&]{need(!t.fault_o&&!t.protocol_fault_o,"unexpected fault");return t.result_valid_o;});
  need(!pending,"result before read drain");need(!t.checkpoint_valid_o,"checkpoint before commit");std::array<unsigned,16>held{};
  for(unsigned r=0;r<16;r++){unsigned ref=r<c.rows?c.expected[r]:0;need(eq(t.result_partial_o[r],ref),"FP32 fmt="+std::to_string(c.fmt)+" n="+std::to_string(c.n)+" off="+std::to_string(c.off)+" row="+std::to_string(r));held[r]=t.result_partial_o[r];unsigned h=(t.result_bf16_o[r/2]>>(16*(r%2)))&65535;need(h==(r<c.rows?c.bf[r]:0),"BF16/router output");}
  for(unsigned z=0;z<9;z++){tick();need(t.result_valid_o,"result hold");for(unsigned r=0;r<16;r++)need(t.result_partial_o[r]==held[r],"result payload hold");}
  t.result_ready_i=1;tick();t.result_ready_i=0;need(t.checkpoint_valid_o==!c.last,"checkpoint commit");
 }
 void run(const C&v){prepare(v);submit();finish();}
};
int main(int argc,char**argv){try{
 need(argc>=2,"fixture argument");std::ifstream f(argv[1]);unsigned n;f>>n;need(bool(f),"fixture open");std::vector<C>cases;
 auto read=[&](unsigned count){std::vector<uint32_t>v(count);for(auto&x:v)f>>x;return v;};
 for(unsigned z=0;z<n;z++){C c;f>>c.fmt>>c.rows>>c.k>>c.last>>c.ms>>c.n>>c.off>>c.gen;c.seed=read(c.rows);c.x=read(c.k);c.sa=read(c.k/32);unsigned m;f>>m;for(unsigned j=0;j<m;j++){std::array<unsigned,3>r;f>>r[0]>>r[1]>>r[2];c.memory.push_back(r);}c.expected=read(c.rows);c.bf=read(c.rows);cases.push_back(c);}need(bool(f),"fixture truncated");
 unsigned seed=argc>2?std::stoul(argv[2]):1;Sim s(seed);for(auto&c:cases)s.run(c);
 for(unsigned which=0;which<3;which++){
  s.reset();s.prepare(cases[0]);s.holdreq=which==0;s.submit();
  if(which==0)s.wait([&]{return s.t.req_valid_o;});
  if(which==1){s.holdrsp=true;s.wait([&]{return s.pending;});}
  if(which==2)s.wait([&]{return s.t.result_valid_o;});
  unsigned bank=s.t.req_bank_o,word=s.t.req_word_o;s.t.stop_i=1;
  for(unsigned z=0;z<7;z++){s.tick();need(!s.t.stop_ack_o,"stop before native/result drain");if(which==0)need(s.t.req_valid_o&&s.t.req_bank_o==bank&&s.t.req_word_o==word,"held native request cancelled");if(which==2)need(s.t.result_valid_o&&s.t.result_cancelled_o,"cancelled result hold");}
  s.holdreq=s.holdrsp=false;if(which==2){s.t.result_ready_i=s.t.result_discard_i=1;s.tick();s.t.result_ready_i=s.t.result_discard_i=0;}
  s.wait([&]{return s.t.stop_ack_o;});need(!s.pending&&!s.t.checkpoint_valid_o,"stop ACK obligations");s.t.stop_i=0;s.tick();s.tick();s.epoch=2;s.run(cases[0]);
 }
 for(unsigned kind=0;kind<8;kind++){
  s.reset();s.prepare(cases[0]);if(kind==0)s.t.format_i=3;if(kind==1)s.t.rows_i=17;if(kind==2)s.t.k_i=31;if(kind==3)s.t.job_i=0;if(kind==4)s.t.epoch_i=0;if(kind==5)s.t.activation_i[0]=127;if(kind==6)s.t.activation_scale_i[0]=255;if(kind==7)s.t.m_start_i=1;
  s.t.start_valid_i=1;s.t.eval();need(s.t.start_reject_o&&!s.t.start_ready_o,"invalid start admitted");s.tick();need(!s.t.req_valid_o,"invalid start side effect");
 }
 for(unsigned kind=0;kind<3;kind++){
  s.reset();s.prepare(cases[0]);if(kind==0)s.injecterror=true;
  if(kind==1)s.mem[4][0]=(s.mem[4][0]&0xffffff00)|255;
  if(kind==2)s.mem[0][0]=(s.mem[0][0]&0xffffff00)|127;
  s.submit();s.wait([&]{return s.t.fault_o;});s.t.stop_i=1;s.wait([&]{return s.t.stop_ack_o;});need(!s.t.result_valid_o&&!s.pending,"native error drain");
 }
 // Checkpoint identity and exact FP32 seed are checked before any native read.
 for(unsigned i=0;i+1<cases.size();i++)if(!cases[i].last){s.reset();s.run(cases[i]);s.prepare(cases[i+1]);s.t.partial_i[0]^=1;s.t.start_valid_i=1;s.t.eval();need(s.t.start_reject_o&&!s.t.req_valid_o,"checkpoint mismatch admitted");break;}
 std::cout<<"PASS dense RTL seed="<<seed<<" tiles="<<n<<" stop=3 invalid=8 checkpoint/native-error checks cycles="<<s.cycles<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL dense RTL "<<e.what()<<"\n";return 1;}}
