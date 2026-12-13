#include "Vr1_consumer_control.h"
#include "verilated.h"
#include <iostream>
#include <stdexcept>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
struct Sim{
 Vr1_consumer_control t;
 void cycle(){t.clk_i=0;t.eval();t.clk_i=1;t.eval();}
 template<class F>void wait(F f){for(unsigned j=0;j<10000;j++){t.eval();if(f())return;cycle();}throw std::runtime_error("unit progress bound");}
 void init(){
  t.rst_ni=0;t.cancel_i=t.host_stop_i=t.stop_ack_i=0;t.lease_ready_i=t.lease_active_i=1;t.lease_epoch_i=t.lease_generation_i=1;
  t.job_valid_i=0;t.consumer_start_ready_i=t.consumer_done_ready_i=1;t.req_ready_i=t.rsp_valid_i=t.rsp_error_i=0;
  t.math_start_ready_i=t.math_op_ready_i=1;t.math_result_valid_i=t.math_fault_i=0;t.math_halted_i=1;
  t.result_ready_i=t.result_discard_i=0;
  for(unsigned j=0;j<12;j++)t.job_data_i[j]=0;
  unsigned meta[12]={7,1,1,1,0,1,32,0,32,1,0x01010304,1};for(unsigned j=0;j<12;j++)t.job_data_i[j]=meta[j];
  for(unsigned j=0;j<128;j++)t.activation_i[j]=0x38383838;
  for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0x7f7f7f7f;
  for(unsigned j=0;j<16;j++){t.partial_i[j]=0;t.math_result_partial_i[j]=0x3f800001+j;}
  for(unsigned j=0;j<8;j++)t.math_result_bf16_i[j]=0x3f013f00+j;
  cycle();cycle();t.rst_ni=1;cycle();
 }
 void admit(){t.job_valid_i=1;wait([&]{return t.job_ready_o;});cycle();t.job_valid_i=0;}
 void stopped(){wait([&]{return t.halted_o;});need(!t.checkpoint_valid_o,"stop checkpoint valid");t.stop_ack_i=1;cycle();t.stop_ack_i=t.cancel_i=t.host_stop_i=0;cycle();need(t.state_o==0,"stop rearm");}
 void reply(){t.req_ready_i=1;wait([&]{return t.req_valid_o;});cycle();t.req_ready_i=0;t.rsp_data_i=t.state_o==4?0x7f7f7f7f:0x38383838;t.rsp_valid_i=1;cycle();t.rsp_valid_i=0;}
};
int main(){try{Sim s;unsigned cases=0;
 // Offered native VALID must survive cancel and response drain, even with ready low.
 s.init();s.admit();s.wait([&]{return s.t.req_valid_o;});unsigned bank=s.t.req_bank_o,word=s.t.req_word_o;
 s.t.cancel_i=1;for(unsigned j=0;j<7;j++){s.cycle();need(s.t.req_valid_o&&s.t.req_bank_o==bank&&s.t.req_word_o==word&&!s.t.halted_o,"native request hold");}
 s.t.req_ready_i=1;s.cycle();s.t.req_ready_i=0;for(unsigned j=0;j<4;j++){s.cycle();need(!s.t.halted_o,"native response drain");}
 s.t.rsp_valid_i=1;s.t.rsp_data_i=0;s.cycle();s.t.rsp_valid_i=0;s.stopped();cases++;
 // A held math start is not silently withdrawn by stop.
 s.init();s.t.math_start_ready_i=0;s.admit();s.wait([&]{return s.t.math_start_valid_o;});s.t.cancel_i=1;
 for(unsigned j=0;j<5;j++){s.cycle();need(s.t.math_start_valid_o&&!s.t.halted_o,"math start hold");}
 s.t.math_start_ready_i=1;s.cycle();s.stopped();cases++;
 // Held math operand must drain too; no native work may follow it after stop.
 s.init();s.t.math_op_ready_i=0;s.admit();s.reply();s.reply();s.wait([&]{return s.t.math_op_valid_o;});s.t.cancel_i=1;
 for(unsigned j=0;j<5;j++){s.cycle();need(s.t.math_op_valid_o&&s.t.math_weight_o==0x38383838&&!s.t.halted_o,"math operand hold");}
 s.t.math_op_ready_i=1;s.cycle();s.stopped();cases++;
 // Held result prevents done and stop ACK until explicit discard.
 s.init();s.admit();for(unsigned n=0;n<33;n++)s.reply();s.wait([&]{return s.t.state_o==8;});
 s.t.math_result_valid_i=1;s.cycle();s.t.math_result_valid_i=0;s.t.cancel_i=1;
 for(unsigned j=0;j<8;j++){s.cycle();need(s.t.result_valid_o&&!s.t.consumer_done_valid_o&&!s.t.halted_o,"held result premature release");need(s.t.result_partial_o[0]==0x3f800001,"result hold bits");}
 s.t.result_ready_i=s.t.result_discard_i=1;s.cycle();s.t.result_ready_i=s.t.result_discard_i=0;s.stopped();cases++;
 // A consumed result still holds done/generation until the controller accepts it.
 s.init();s.t.consumer_done_ready_i=0;s.admit();for(unsigned n=0;n<33;n++)s.reply();s.wait([&]{return s.t.state_o==8;});
 s.t.math_result_valid_i=1;s.cycle();s.t.math_result_valid_i=0;s.t.result_ready_i=1;s.cycle();s.t.result_ready_i=0;
 s.t.job_valid_i=1;for(unsigned j=0;j<9;j++){s.cycle();need(s.t.consumer_done_valid_o&&s.t.consumer_generation_o==1&&!s.t.job_ready_o&&!s.t.halted_o,"done held until controller ready");}
 s.t.job_valid_i=0;s.t.consumer_done_ready_i=1;s.cycle();need(s.t.state_o==0,"done completion");cases++;
 std::cout<<"PASS consumer unit cases="<<cases<<" native/math/result held stop drain\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL consumer unit "<<e.what()<<"\n";return 1;}}
