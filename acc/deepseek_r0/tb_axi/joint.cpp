#include "Vr0_transfer_axi_top.h"
#include "verilated.h"
#include "axi_memory.hpp"
#include <fstream>
#include <iostream>
struct Check{uint64_t a,n,h;};
struct Joint{
 Vr0_transfer_axi_top t;Bus<Vr0_transfer_axi_top>b;unsigned cases=0;
 Joint(unsigned seed):b(t,seed){t.clk_i=0;t.rst_ni=0;t.cmd_valid_i=0;t.cpl_ready_i=0;t.cfg_valid_i=0;t.soft_reset_i=0;t.bus_isolated_i=0;}
 void reset(){b.clear();t.rst_ni=0;t.cmd_valid_i=0;t.cpl_ready_i=0;t.cfg_valid_i=0;t.soft_reset_i=0;t.bus_isolated_i=0;b.cycle();b.cycle();t.rst_ni=1;b.cycle();}
 void cfg(unsigned slot,uint64_t base,uint64_t size,bool rd,bool wr){t.cfg_slot_i=slot;t.cfg_base_i=base;t.cfg_size_i=size;t.cfg_read_i=rd;t.cfg_write_i=wr;t.cfg_valid_i=1;b.eval();need(t.cfg_ready_o&&!t.cfg_error_o,"joint region config");b.cycle();t.cfg_valid_i=0;}
 void regions(){cfg(0,0x100000000ULL,0x100000,1,0);cfg(1,0x200000000ULL,0x100000,1,1);cfg(2,0x300000000ULL,0x10000,1,0);cfg(3,0x10000000000ULL,1ULL<<42,1,0);cfg(4,0xffffffffffff0000ULL,65536,1,0);}
 void start(const std::array<uint32_t,48>&d){for(unsigned i=0;i<48;i++)t.cmd_data_i[i]=d[i];t.cmd_valid_i=1;b.eval();need(t.cmd_ready_o,"joint command not ready");b.cycle();t.cmd_valid_i=0;for(unsigned i=0;i<48;i++)t.cmd_data_i[i]=b.rng();}
 std::array<uint32_t,48> cmd(unsigned op=1,unsigned epoch=1){std::array<uint32_t,48>d{};d[0]=0x31415344;d[1]=(op<<16)|1;d[2]=epoch;d[3]=1;if(op==1){d[7]=1;d[15]=2;d[34]=256;}return d;}
 void waitCQ(){for(unsigned c=0;c<10000&&!t.cpl_valid_o;c++)b.cycle();need(t.cpl_valid_o,"joint completion timeout");}
 void vectors(std::istream&f){
   unsigned total;f>>total;
   for(unsigned index=0;index<total;index++){
     std::string name;f>>name;std::array<uint32_t,48>d{};for(auto&x:d)f>>x;
     unsigned ni;f>>ni;std::vector<int32_t> ids(ni);for(auto&x:ids)f>>x;
     reset();regions();uint64_t ip=uint64_t(d[18])|(uint64_t(d[19])<<32);
     for(unsigned i=0;i<ids.size();i++)for(unsigned j=0;j<4;j++)b.mem[ip+i*4+j]=(uint32_t(ids[i])>>(8*j))&255;
     unsigned nw;f>>nw;for(unsigned i=0;i<nw;i++){Want w;f>>w.write>>w.a>>w.size>>w.len>>w.resp>>w.beat;b.expected.push_back(w);}
     std::array<uint32_t,16>cq{};for(auto&x:cq)f>>x;
     unsigned nc;f>>nc;std::vector<Check>checks(nc);for(auto&c:checks)f>>c.a>>c.n>>c.h;need(bool(f),"joint fixture parse");
     start(d);waitCQ();need(!t.protocol_fault_o,name+" unexpected bus protocol fault");need(b.expected.empty()&&b.idle(),name+" completion before all AXI obligations");
     for(unsigned i=0;i<16;i++)need(t.cpl_data_o[i]==cq[i],name+" CQ word "+std::to_string(i)+" got "+std::to_string(t.cpl_data_o[i])+" expected "+std::to_string(cq[i]));
     t.cmd_valid_i=1;for(unsigned stall=0;stall<13;stall++){b.cycle();need(t.cpl_valid_o&&!t.cmd_ready_o&&!t.cfg_ready_o,"joint CQ stall");for(unsigned i=0;i<16;i++)need(t.cpl_data_o[i]==cq[i],"joint CQ unstable");}
     t.cmd_valid_i=0;t.cpl_ready_i=1;b.cycle();t.cpl_ready_i=0;b.cycle();
     need(!t.cpl_valid_o&&bool(t.faulted_o)==bool(cq[2]),name+" CQ/fault retirement");
     for(auto&c:checks)need(b.digest(c.a,c.n)==c.h,name+" final memory/destination sentinel mismatch");cases++;
   }
 }
 void resets(){
   for(unsigned phase=0;phase<3;phase++){
     reset();regions();b.expected={{0,0x100000000ULL,4,15,0,0},{1,0x200000000ULL,4,15,0,0}};
     if(phase==0)b.stopAR=true;
     if(phase==1)b.stopAW=true;
     if(phase==2)b.stopB=true;
     auto writeBefore=b.aws;
     start(cmd());bool hit=false;
     for(unsigned i=0;i<1000;i++){
       if((phase==0&&t.m_arvalid_o)||(phase==1&&!b.wbeats.empty())||(phase==2&&b.bpending)){hit=true;break;}b.cycle();
     }
     need(hit,"joint reset target not reached");t.soft_reset_i=1;b.cycle();t.soft_reset_i=0;
     for(unsigned i=0;i<17;i++){b.cycle();need(t.epoch_o==1&&t.quiesce_o&&!t.cmd_ready_o&&!t.cfg_ready_o&&!t.cpl_valid_o,"joint reset before bus drain");}
     b.stopAR=b.stopAW=b.stopB=false;
     for(unsigned i=0;i<1000&&t.epoch_o==1;i++)b.cycle();need(t.epoch_o==2&&!t.cpl_valid_o,"joint reset did not advance after drain");
     need(b.idle(),"joint reset reused while bus pending");if(phase==0)need(b.aws==writeBefore,"joint reset issued new write");
     b.expected.clear();for(unsigned i=0;i<4;i++)b.cycle();start(cmd(4,2));waitCQ();need(t.cpl_data_o[0]==2&&t.cpl_data_o[2]==0,"new epoch fence failed");cases++;
   }
   reset();regions();b.expected={{0,0x100000000ULL,4,15,0,0},{1,0x200000000ULL,4,15,0,0}};b.rdFault=3;start(cmd());
   for(unsigned i=0;i<1000&&!t.protocol_fault_o;i++)b.cycle();need(t.protocol_fault_o,"joint wrong RID not flagged");
   t.soft_reset_i=1;b.cycle();t.soft_reset_i=0;
   for(unsigned i=0;i<60;i++){b.cycle();need(t.epoch_o==1&&!t.quiesce_ack_o,"joint protocol fault reused without isolation");}
   b.isolate();t.bus_isolated_i=1;for(unsigned i=0;i<40&&t.epoch_o==1;i++)b.cycle();need(t.epoch_o==2,"joint isolation did not release reset");
   t.bus_isolated_i=0;for(unsigned i=0;i<4;i++)b.cycle();need(!t.protocol_fault_o&&t.cmd_ready_o,"joint isolation recovery");cases++;
   // A response racing an idle reset must block the frontend epoch before sticky fault registers update.
   reset();regions();b.illegalPeer=true;b.reading=true;b.rd={0,0x100000000ULL,4,0,0,0};b.ri=0;b.rdelay=0;
   t.soft_reset_i=1;b.cycle();t.soft_reset_i=0;
   for(unsigned i=0;i<12;i++){b.cycle();need(t.epoch_o==1&&!t.quiesce_ack_o,"joint response/reset race reused epoch");}
   b.isolate();t.bus_isolated_i=1;for(unsigned i=0;i<40&&t.epoch_o==1;i++)b.cycle();need(t.epoch_o==2,"joint race isolation recovery");
   t.bus_isolated_i=0;for(unsigned i=0;i<4;i++)b.cycle();cases++;
   reset();regions();start(cmd(4));waitCQ();t.soft_reset_i=1;b.cycle();t.soft_reset_i=0;
   for(unsigned i=0;i<20&&t.epoch_o==1;i++)b.cycle();need(t.epoch_o==2&&!t.cpl_valid_o,"joint stalled CQ reset");cases++;
 }
};
int main(int argc,char**argv){try{need(argc>=2,"joint fixture argument");Joint x(argc>2?std::stoul(argv[2]):1);std::ifstream f(argv[1]);need(bool(f),"joint fixture open");x.vectors(f);x.resets();std::cout<<"PASS AXI joint cases "<<x.cases<<" cycles "<<x.b.clocks<<"\n";return 0;}catch(const std::exception&e){std::cerr<<"FAIL AXI joint "<<e.what()<<"\n";return 1;}}
