#include "Vr0_axi_backend.h"
#include "verilated.h"
#include "axi_memory.hpp"
#include <fstream>
#include <iostream>
struct Test{
 Vr0_axi_backend t;Bus<Vr0_axi_backend>b;unsigned cases=0;
 Test(unsigned seed):b(t,seed){t.clk_i=0;t.rst_ni=0;t.req_valid_i=0;t.rsp_ready_i=0;t.quiesce_i=0;t.bus_isolated_i=0;}
 void reset(){b.clear();t.rst_ni=0;t.req_valid_i=0;t.rsp_ready_i=0;t.quiesce_i=0;t.bus_isolated_i=0;b.cycle();b.cycle();t.rst_ni=1;b.cycle();}
 void start(unsigned kind,uint64_t src,uint64_t dst,unsigned n,unsigned epoch=7){
   t.req_kind_i=kind;t.req_src_i=src;t.req_dst_i=dst;t.req_length_i=n;t.req_epoch_i=epoch;t.req_tag_i=123;t.req_valid_i=1;b.eval();
   need(t.req_ready_o,"service not ready");b.cycle();t.req_valid_i=0;
   t.req_src_i=0xdead;t.req_dst_i=0xbeef;t.req_length_i=0;t.req_epoch_i=2;t.req_tag_i=999;
 }
 void normal(std::istream&f){
   std::string name;unsigned kind,n,err,nw;uint64_t src,dst;
   while(f>>name>>kind>>src>>dst>>n>>err>>nw){
     reset();for(unsigned i=0;i<nw;i++){Want w;f>>w.write>>w.a>>w.size>>w.len>>w.resp>>w.beat;b.expected.push_back(w);}
     need(bool(f),"fixture parse");start(kind,src,dst,n);
     bool found=false;
     for(unsigned c=0;c<5000;c++){
       if(t.rsp_valid_o){found=true;break;}
       need(!t.req_ready_o,"multiple services accepted");b.cycle();
     }
     need(found,name+" response timeout");need(b.expected.empty()&&b.idle(),name+" response before bus obligations complete");
     need(!t.protocol_fault_o,name+" unexpected protocol fault");
     need(bool(t.rsp_error_o)==bool(err),name+" status");need(t.rsp_bytes_o==(err?0:n),name+" byte count");
     need(t.rsp_epoch_o==7&&t.rsp_tag_o==123,name+" request snapshot/echo");
     std::array<uint32_t,16> payload{};for(unsigned i=0;i<16;i++)payload[i]=t.rsp_indices_o[i];
     for(unsigned j=0;j<64;j++){unsigned value=(payload[j/4]>>(8*(j%4)))&255;need(value==((kind==2&&!err&&j<n)?pat(src+j):0),name+" index packing");}
     for(unsigned stall=0;stall<5;stall++){b.cycle();need(t.rsp_valid_o&&!t.req_ready_o&&!t.quiescent_o,name+" response stall");need(t.rsp_error_o==err&&t.rsp_bytes_o==(err?0:n),name+" response changed");for(unsigned i=0;i<16;i++)need(t.rsp_indices_o[i]==payload[i],"response payload changed");}
     if(!err&&kind!=2){for(unsigned i=0;i<n;i++)need(b.read(dst+i)==(kind==1?0:pat(src+i)),name+" memory byte mismatch");need(b.read(dst-1)==pat(dst-1)&&b.read(dst+n)==pat(dst+n),name+" tail guard changed");}
     if(err&&name=="read_error")for(unsigned i=0;i<n;i++)need(b.read(dst+i)==pat(dst+i),"read error wrote destination");
     t.rsp_ready_i=1;b.cycle();t.rsp_ready_i=0;b.cycle();need(!t.rsp_valid_o,"response replay");
     if(!err)need(t.req_ready_o&&t.quiescent_o,"idle after success");else need(!t.req_ready_o,"error did not halt");cases++;
   }
 }
 void base(unsigned rdFault=0,unsigned bid=0){reset();b.expected={{0,0x100000000ULL,4,15,0,0},{1,0x200000000ULL,4,15,0,0}};b.rdFault=rdFault;b.badBid=bid;}
 void release(){
   for(unsigned i=0;i<1000&&!t.quiesce_ack_o;i++)b.cycle();need(t.quiesce_ack_o,"quiesce ACK timeout");
   for(unsigned i=0;i<7;i++){b.cycle();need(t.quiesce_ack_o&&!t.req_ready_o,"ACK not held");}
   t.quiesce_i=0;t.bus_isolated_i=0;t.rsp_ready_i=0;for(unsigned i=0;i<4;i++)b.cycle();need(t.req_ready_o&&!t.quiesce_ack_o&&!t.protocol_fault_o,"quiesce release");
 }
 void protocol(){
   for(unsigned fault=1;fault<=4;fault++){
     base(fault<=3?fault:0,fault==4?1:0);start(0,0x100000000ULL,0x200000000ULL,256);
     for(unsigned i=0;i<1000&&!t.protocol_fault_o;i++)b.cycle();need(t.protocol_fault_o&&t.isolation_req_o,"protocol fault not detected");
     t.quiesce_i=1;t.rsp_ready_i=1;
     for(unsigned i=0;i<80;i++){b.cycle();need(!t.quiesce_ack_o&&!t.rsp_valid_o,"protocol fault reused before isolation");}
     b.isolate();t.bus_isolated_i=1;release();cases++;
   }
   // Early BVALID while AW/W still blocked must latch a fault and keep both VALIDs.
   base();b.stopAW=true;b.stopW=true;start(0,0x100000000ULL,0x200000000ULL,256);
   for(unsigned i=0;i<500&&!t.m_awvalid_o;i++)b.cycle();need(t.m_awvalid_o&&t.m_wvalid_o,"AW/W did not launch independently");
   b.earlyB=true;for(unsigned i=0;i<3;i++)b.cycle();need(t.protocol_fault_o,"early B not flagged");
   t.quiesce_i=1;t.rsp_ready_i=1;b.stopAW=b.stopW=false;
   for(unsigned i=0;i<100;i++)b.cycle();need(!t.quiesce_ack_o,"early B auto-recovered");
   b.isolate();t.bus_isolated_i=1;release();cases++;
   for(unsigned stray=0;stray<2;stray++){
     reset();b.illegalPeer=true;
     if(stray==0){b.reading=true;b.rd={0,0x100000000ULL,4,0,0,0};b.ri=0;b.rdelay=0;}
     else {b.bpending=true;b.bdelay=0;b.wr={1,0x200000000ULL,4,0,0,0};}
     for(unsigned i=0;i<20&&!t.protocol_fault_o;i++)b.cycle();need(t.protocol_fault_o,"unsolicited response not quarantined");
     t.quiesce_i=1;t.rsp_ready_i=1;for(unsigned i=0;i<8;i++){b.cycle();need(!t.quiesce_ack_o,"stray response auto ACK");}
     b.isolate();t.bus_isolated_i=1;release();cases++;
   }
 }
 void quiesce(){
   for(unsigned phase=0;phase<7;phase++){
     base();b.mode=phase==2?2:(phase==3?1:0);
     if(phase==0)b.stopAR=true;
     if(phase==1)b.stopR=true;
     if(phase==2)b.stopAW=true;
     if(phase==3)b.stopW=true;
     if(phase==5)b.stopB=true;
     auto beforeAW=b.aws;
     start(0,0x100000000ULL,0x200000000ULL,256);
     bool hit=false;
     for(unsigned i=0;i<1000;i++){
       if((phase==0&&t.m_arvalid_o)||(phase==1&&b.reading)||(phase==2&&!b.wbeats.empty())||
          (phase==3&&b.aw)||(phase==4&&b.wbeats.size()>=3)||(phase==5&&b.bpending)||(phase==6&&t.rsp_valid_o)){hit=true;break;}
       b.cycle();
     }
     need(hit,"quiesce target not reached");
     auto savedErr=t.rsp_error_o;auto savedBytes=t.rsp_bytes_o;
     t.quiesce_i=1;
     if(phase==6){
       for(unsigned i=0;i<11;i++){b.cycle();need(t.rsp_valid_o&&!t.quiesce_ack_o&&t.rsp_error_o==savedErr&&t.rsp_bytes_o==savedBytes,"response changed/canceled before handshake");}
     }else{
       for(unsigned i=0;i<11;i++){b.cycle();need(!t.quiesce_ack_o,"premature quiesce/timeout ACK");}
     }
     b.stopAR=b.stopAW=b.stopW=b.stopR=b.stopB=false;b.mode=0;t.rsp_ready_i=1;
     release();if(phase<2)need(b.aws==beforeAW,"quiesce issued new write burst");cases++;
   }
   // Quiescing the first narrow read must suppress all later planned bursts.
   reset();b.expected={{0,0x100000001ULL,0,0,0,0}};b.stopR=true;
   auto readBefore=b.ars,writeBefore=b.aws;
   start(0,0x100000001ULL,0x200000001ULL,254);
   for(unsigned i=0;i<100&&!b.reading;i++)b.cycle();need(b.reading,"narrow quiesce target");
   t.quiesce_i=1;t.rsp_ready_i=1;for(unsigned i=0;i<11;i++){b.cycle();need(!t.quiesce_ack_o,"narrow read early ACK");}
   b.stopR=false;release();need(b.ars==readBefore+1&&b.aws==writeBefore,"issued new burst under quiesce");cases++;
   // Permanent peer stall never proves drain; only an external isolation guarantee can end it.
   base();b.stopAR=true;start(0,0x100000000ULL,0x200000000ULL,256);
   for(unsigned i=0;i<50&&!t.m_arvalid_o;i++)b.cycle();t.quiesce_i=1;t.rsp_ready_i=1;
   for(unsigned i=0;i<100;i++){b.cycle();need(!t.quiesce_ack_o&&t.m_arvalid_o,"stalled AR withdrawn/timed out");}
   b.isolate();t.bus_isolated_i=1;release();cases++;
 }
 void ackRace(){
   for(unsigned held=0;held<2;held++)for(unsigned stray=0;stray<2;stray++){
     reset();t.quiesce_i=1;t.rsp_ready_i=1;
     if(held){for(unsigned i=0;i<10&&!t.quiesce_ack_o;i++)b.cycle();need(t.quiesce_ack_o,"idle ACK missing");}
     b.illegalPeer=true;
     if(stray==0){b.reading=true;b.rd={0,0x100000000ULL,4,0,0,0};b.ri=0;b.rdelay=0;}
     else{b.bpending=true;b.bdelay=0;b.wr={1,0x200000000ULL,4,0,0,0};}
     if(held){b.drive();b.eval();need(!t.quiesce_ack_o,"held ACK admitted unregistered response");}
     b.cycle();need(t.protocol_fault_o&&!t.quiesce_ack_o,"quiesce ACK admitted coincident response");
     for(unsigned i=0;i<9;i++){b.cycle();need(!t.quiesce_ack_o,"response race auto-recovered");}
     b.isolate();t.bus_isolated_i=1;release();cases++;
   }
 }
 void zeroEpoch(){
   reset();start(0,0x100000000ULL,0x200000000ULL,16,0);
   for(unsigned i=0;i<30&&!t.rsp_valid_o;i++)b.cycle();
   need(t.rsp_valid_o&&t.rsp_error_o&&t.rsp_bytes_o==0&&t.rsp_epoch_o==0,"zero epoch service accepted");cases++;
 }
};
int main(int argc,char**argv){try{need(argc>=2,"fixture argument");Test x(argc>2?std::stoul(argv[2]):1);std::ifstream f(argv[1]);need(bool(f),"fixture open");x.normal(f);x.protocol();x.quiesce();x.zeroEpoch();x.ackRace();need(x.b.awFirst&&x.b.wFirst,"AW/W order coverage");std::cout<<"PASS AXI backend cases "<<x.cases<<" cycles "<<x.b.clocks<<" AWfirst "<<x.b.awFirst<<" Wfirst "<<x.b.wFirst<<"\n";return 0;}catch(const std::exception&e){std::cerr<<"FAIL AXI backend "<<e.what()<<"\n";return 1;}}
