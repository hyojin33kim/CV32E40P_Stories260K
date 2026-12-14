#include "Vattention_online64.h"
#include "verilated.h"
#include <vector>
#include <array>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <string>
static void need(bool b,const std::string&m){if(!b)throw std::runtime_error(m);}
struct C{unsigned dim,rows,count,scale,sink,den;std::vector<uint32_t>q,kv,idx,result;};
struct Sim{
 Vattention_online64 t;unsigned rng,cycles=0,cursor=0,reads=0,row=0,delay=0,job=0,epoch=1;bool pending=false,holdreq=false,holdrsp=false,error=false,badkv=false,overflow=false,spurious=false;C c;
 explicit Sim(unsigned seed):rng(seed){reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void tick(){
  need(++cycles<200000000,"cycle bound");t.clk_i=0;t.kv_req_ready_i=!pending&&!holdreq&&random()%4;t.kv_rsp_valid_i=0;t.kv_error_i=0;
  if(pending){if(delay)delay--;if(!delay&&!holdrsp){t.kv_rsp_valid_i=1;t.kv_error_i=error;
   for(unsigned j=0;j<256;j++)t.kv_i[j]=0xffffffff;
   for(unsigned j=0;j<c.dim;j++){unsigned shift=(j%2)*16;unsigned v=badkv?0x7f80:overflow?0x7f7f:c.kv[row*c.dim+j];t.kv_i[j/2]=(t.kv_i[j/2]&~(65535U<<shift))|(v<<shift);}
  }}
  if(spurious)t.kv_rsp_valid_i=1;
  t.eval();bool rq=t.kv_req_valid_o&&t.kv_req_ready_i,rs=t.kv_rsp_valid_i&&t.kv_rsp_ready_o;
  if(rq){need(!pending,"multiple native pending");while(cursor<c.count&&c.idx[cursor]==0xffffffff)cursor++;need(cursor<c.count,"masked/tail row requested");need(t.kv_row_o==c.idx[cursor]&&t.kv_row_o<c.rows,"gather index/order");row=t.kv_row_o;cursor++;reads++;}
  t.clk_i=1;t.eval();if(rs)pending=false;if(rq){pending=true;delay=1+random()%7;}t.kv_rsp_valid_i=0;for(unsigned j=0;j<256;j++)t.kv_i[j]=0xffffffff;t.eval();
 }
 template<class F>void wait(F f){for(unsigned z=0;z<20000000;z++){t.eval();if(f())return;tick();}throw std::runtime_error("progress state="+std::to_string(t.state_o));}
 void reset(){t.rst_ni=0;t.start_valid_i=t.stop_i=t.result_ready_i=t.result_discard_i=0;t.kv_rsp_valid_i=0;pending=holdreq=holdrsp=error=badkv=overflow=spurious=false;cursor=reads=0;epoch=1;tick();tick();t.rst_ni=1;tick();}
 void prepare(const C&v){c=v;cursor=reads=0;job++;t.dim_i=c.dim;t.rows_i=c.rows;t.count_i=c.count;t.scale_i=c.scale;t.sink_i=c.sink;t.job_i=job;t.epoch_i=epoch;
  for(unsigned j=0;j<256;j++)t.query_i[j]=0xffffffff;for(unsigned j=0;j<c.dim;j++){unsigned shift=j%2*16;t.query_i[j/2]=(t.query_i[j/2]&~(65535U<<shift))|(c.q[j]<<shift);}
  for(unsigned j=0;j<640;j++)t.indices_i[j]=j<c.count?c.idx[j]:0xffffffff;t.eval();
 }
 void submit(){t.start_valid_i=1;wait([&]{need(!t.start_reject_o,"start rejected");return t.start_ready_o;});tick();t.start_valid_i=0;
  for(unsigned j=0;j<256;j++)t.query_i[j]=0x7f807f80;for(unsigned j=0;j<640;j++)t.indices_i[j]=0xffffffff;t.scale_i=t.sink_i=0x7fc00000;t.job_i=0xdeadbeef;t.epoch_i=0;
 }
 void result_check(){
  need(!t.fault_o&&!t.protocol_fault_o,"result fault");need(t.result_job_o==job&&t.result_epoch_o==epoch,"metadata snapshot");
  need(t.denominator_o==c.den,"FP32 denominator dim="+std::to_string(c.dim)+" count="+std::to_string(c.count)+" got="+std::to_string(t.denominator_o)+" expected="+std::to_string(c.den));
  for(unsigned j=0;j<512;j++){unsigned v=(t.result_o[j/2]>>(j%2*16))&65535;need(v==(j<c.dim?c.result[j]:0),"BF16 output dim="+std::to_string(c.dim)+" count="+std::to_string(c.count)+" j="+std::to_string(j)+" got="+std::to_string(v)+" expected="+std::to_string(j<c.dim?c.result[j]:0));}
 }
 void finish(){wait([&]{need(!t.fault_o&&!t.protocol_fault_o,"unexpected fault");return t.result_valid_o;});need(!pending,"result before read drain");result_check();
  for(unsigned z=0;z<7;z++){tick();need(t.result_valid_o,"result hold");result_check();}
  t.result_ready_i=1;tick();t.result_ready_i=0;
 }
 void run(const C&v){prepare(v);submit();finish();}
};
int main(int argc,char**argv){try{
 need(argc>=2,"fixture argument");std::ifstream f(argv[1]);unsigned n;f>>n;need(bool(f),"fixture open");std::vector<C>cases;
 auto read=[&](unsigned z){std::vector<uint32_t>v(z);for(auto&x:v)f>>x;return v;};
 for(unsigned z=0;z<n;z++){C c;f>>c.dim>>c.rows>>c.count>>c.scale>>c.sink;c.q=read(c.dim);c.kv=read(c.rows*c.dim);c.idx=read(c.count);c.result=read(c.dim);f>>c.den;cases.push_back(c);}need(bool(f),"fixture truncated");
 unsigned seed=argc>2?std::stoul(argv[2]):1;Sim s(seed);for(auto&c:cases)s.run(c);
 // Offered request, pending response, every arithmetic family and held result.
 unsigned stops=0;
 for(unsigned target:{2U,3U,4U,11U,13U,20U,25U,33U,34U}){
  s.reset();s.prepare(cases[1]);s.holdreq=target==2;s.holdrsp=target==3;s.submit();s.wait([&]{return s.t.state_o==target;});unsigned address=s.t.kv_row_o;s.t.stop_i=1;
  if(target==2||target==3||target==34){for(unsigned z=0;z<7;z++){s.tick();need(!s.t.stop_ack_o,"stop before read/result drain");if(target==2)need(s.t.kv_req_valid_o&&s.t.kv_row_o==address,"held request cancelled");if(target==34)need(s.t.result_valid_o&&s.t.result_cancelled_o,"cancelled result hold");}}
  s.holdreq=s.holdrsp=false;
  if(target==34){s.t.result_ready_i=s.t.result_discard_i=1;s.tick();s.t.result_ready_i=s.t.result_discard_i=0;}
  s.wait([&]{return s.t.stop_ack_o;});need(!s.pending&&!s.t.result_valid_o,"stop ACK obligation");s.t.stop_i=0;s.tick();s.tick();s.epoch=2;s.run(cases[1]);stops++;
 }
 for(unsigned kind=0;kind<10;kind++){
  s.reset();s.prepare(cases[1]);if(kind==0)s.t.dim_i=0;if(kind==1)s.t.dim_i=513;if(kind==2)s.t.rows_i=641;if(kind==3)s.t.count_i=641;if(kind==4)s.t.query_i[0]=0x7f80;if(kind==5)s.t.scale_i=0;if(kind==6)s.t.sink_i=0x7f800000;if(kind==7)s.t.indices_i[0]=s.c.rows;if(kind==8)s.t.job_i=0;if(kind==9)s.t.scale_i=0x7f800000;
  s.t.start_valid_i=1;s.t.eval();need(s.t.start_reject_o&&!s.t.start_ready_o,"invalid start admitted");s.tick();need(!s.t.kv_req_valid_o,"invalid start side effect");
 }
 for(unsigned kind=0;kind<3;kind++){
  s.reset();s.prepare(cases[1]);s.error=kind==0;s.badkv=kind==1;s.overflow=kind==2;
  if(kind==2)for(unsigned j=0;j<s.c.dim/2;j++)s.t.query_i[j]=0x7f7f7f7f;
  s.submit();s.wait([&]{return s.t.fault_o;});s.t.stop_i=1;s.wait([&]{return s.t.stop_ack_o;});need(!s.pending&&!s.t.result_valid_o,"fault drain");
 }
 s.reset();s.spurious=true;s.tick();need(s.t.protocol_fault_o&&!s.t.stop_ack_o,"unexpected response not fatal");
 std::cout<<"PASS attention RTL seed="<<seed<<" heads="<<n<<" stop="<<stops<<" invalid=10 native_or_score_fault=3 unsolicited=1 cycles="<<s.cycles<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL attention RTL "<<e.what()<<"\n";return 1;}}
