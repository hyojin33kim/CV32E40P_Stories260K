#include "Vr0_top.h"
#include "verilated.h"
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <map>
#include <random>
#include <stdexcept>
#include <string>
#include <vector>
struct Req { uint32_t kind; uint64_t src,dst; unsigned n; bool operator==(const Req&o)const{return kind==o.kind&&src==o.src&&dst==o.dst&&n==o.n;} };
struct Check {uint64_t a,n,h;};
struct Case {std::string name;std::array<uint32_t,48>d;std::array<uint32_t,16>cq;std::vector<int32_t>ids;std::vector<Req>req;int fault,mode;std::vector<Check>checks;};
static void must(bool x,const std::string&s){if(!x)throw std::runtime_error(s);}
static uint8_t pattern(uint64_t a){return ((a*13)^(a>>8)^0x5a)&255;}
struct TB {
 Vr0_top t;std::mt19937 rng;std::map<uint64_t,uint8_t> mem;uint64_t cycles=0;unsigned tests=0;
 TB(unsigned seed):rng(seed){t.clk_i=0;t.rst_ni=0;t.cmd_valid_i=0;t.cpl_ready_i=0;t.cfg_valid_i=0;t.soft_reset_i=0;t.quiesce_ack_i=0;t.backend_quiescent_i=1;t.req_ready_i=0;t.rsp_valid_i=0;t.rsp_error_i=0;}
 void eval(){t.clk_i=0;t.eval();}
 void tick(){eval();t.clk_i=1;t.eval();cycles++;t.clk_i=0;t.eval();}
 void reset(){t.rst_ni=0;t.cmd_valid_i=0;t.cpl_ready_i=0;t.cfg_valid_i=0;t.soft_reset_i=0;t.quiesce_ack_i=0;t.backend_quiescent_i=1;t.req_ready_i=0;t.rsp_valid_i=0;tick();tick();t.rst_ni=1;tick();mem.clear();}
 void cfg(unsigned slot,uint64_t base,uint64_t size,bool rd,bool wr,bool bad=false){t.cfg_slot_i=slot;t.cfg_base_i=base;t.cfg_size_i=size;t.cfg_read_i=rd;t.cfg_write_i=wr;t.cfg_valid_i=1;eval();must(t.cfg_ready_o,"cfg ready");must(bool(t.cfg_error_o)==bad,"cfg error");tick();t.cfg_valid_i=0;eval();}
 void regions(){cfg(0,0x100000000ULL,0x100000,1,0);cfg(1,0x200000000ULL,0x100000,1,1);cfg(2,0x300000000ULL,0x10000,1,0);cfg(3,0x10000000000ULL,1ULL<<42,1,0);cfg(4,0xffffffffffff0000ULL,65536,1,0);}
 uint8_t read(uint64_t a){auto i=mem.find(a);return i==mem.end()?pattern(a):i->second;}
 Req request(){return {t.req_kind_o,t.req_src_o,t.req_dst_o,t.req_length_o};}
 void start(const std::array<uint32_t,48>&d){for(unsigned i=0;i<48;i++)t.cmd_data_i[i]=d[i];t.cmd_valid_i=1;eval();must(t.cmd_ready_o,"command ready");tick();t.cmd_valid_i=0;for(unsigned i=0;i<48;i++)t.cmd_data_i[i]=rng();}
 void run(const Case&c){
   reset();regions();
   uint64_t index=uint64_t(c.d[18])|(uint64_t(c.d[19])<<32);
   for(unsigned i=0;i<c.ids.size();i++)for(unsigned b=0;b<4;b++)mem[index+i*4+b]=(uint32_t(c.ids[i])>>(8*b))&255;
   start(c.d);size_t q=0;bool pending=false,held=false;Req active{},hold{};unsigned delay=0;std::array<uint32_t,16> heldcq{};
   for(unsigned step=0;step<100000;step++){
     t.req_ready_i=(rng()%4)!=0;t.rsp_valid_i=0;t.cpl_ready_i=0;
     t.backend_quiescent_i=!pending;
     // A producer may offer a second descriptor while busy; it must never be accepted.
     t.cmd_valid_i=1;
     auto drive_response=[&](const Req&r,size_t ordinal){
       t.rsp_valid_i=1;t.rsp_epoch_i=t.epoch_o;t.rsp_tag_i=uint32_t(ordinal);t.rsp_error_i=0;t.rsp_bytes_i=r.n;
       for(unsigned i=0;i<16;i++)t.rsp_indices_i[i]=0;
       for(unsigned b=0;b<r.n && r.kind==2;b++)t.rsp_indices_i[b/4]|=uint32_t(read(r.src+b))<<(8*(b%4));
       if(int(ordinal)==c.fault){
         if(c.mode==1)t.rsp_error_i=1;
         if(c.mode==2)t.rsp_tag_i++;
         if(c.mode==3)t.rsp_epoch_i++;
         if(c.mode==4)t.rsp_bytes_i--;
       }
     };
     if(pending){
       must(!t.req_valid_o,"more than one outstanding");
       if(delay)delay--;else drive_response(active,q-1);
     }
     eval();must(!t.cmd_ready_o,"busy accepted second command");must(!t.cfg_ready_o,"busy config enabled");
     if(held)must(t.req_valid_o && request()==hold,"request unstable while stalled");
     bool rh=t.req_valid_o&&t.req_ready_i,sh=t.rsp_valid_i&&t.rsp_ready_o;
     if(t.req_valid_o){
       must(!pending,"second outstanding");must(q<c.req.size(),"unexpected request");
       auto r=request();must(r==c.req[q],"request mismatch at "+std::to_string(q));
       must(t.req_epoch_o==1 && t.req_tag_o==q,"request epoch/tag");
       must(r.n>0&&r.n<=256,"length range");
       must((r.dst&4095)+r.n<=4096 && (r.kind==1||(r.src&4095)+r.n<=4096),"4KiB crossing");
       hold=r;
     }
     bool immediate=rh && (rng()%2==0);
     if(immediate){
       drive_response(request(),q);eval();
       must(!t.rsp_ready_o,"response handshake before request registered");
       // Producer holds the exact same response through the next WAIT cycle.
     }
     held=t.req_valid_o&&!t.req_ready_i;
     if(sh){
       if(int(q-1)!=c.fault && active.kind!=2)for(unsigned i=0;i<active.n;i++)mem[active.dst+i]=active.kind==1?0:read(active.src+i);
       pending=false;
     }
     if(rh){active=request();pending=true;delay=immediate ? 0 : 1+rng()%8;q++;}
     if(t.cpl_valid_o){
       must(!pending && q==c.req.size(),"completion before all expected responses");
       for(unsigned i=0;i<16;i++){must(t.cpl_data_o[i]==c.cq[i],"completion mismatch word "+std::to_string(i)+" got "+std::to_string(t.cpl_data_o[i])+" expected "+std::to_string(c.cq[i]));heldcq[i]=t.cpl_data_o[i];}
       for(unsigned k=0;k<19;k++){tick();must(t.cpl_valid_o&&!t.cmd_ready_o,"CQ dropped during stall");for(unsigned i=0;i<16;i++)must(t.cpl_data_o[i]==heldcq[i],"CQ data unstable");}
       t.cmd_valid_i=0;t.cpl_ready_i=1;tick();t.cpl_ready_i=0;tick();
       must(!t.cpl_valid_o,"CQ replay");must(bool(t.faulted_o)==bool(c.cq[2]),"fault latch");
       for(auto check:c.checks){uint64_t h=14695981039346656037ULL;for(uint64_t i=0;i<check.n;i++)h=(h^read(check.a+i))*1099511628211ULL;must(h==check.h,"destination bytes/sentinel mismatch");}
       tests++;return;
     }
     tick();
   }
   throw std::runtime_error("timeout");
 }
 std::array<uint32_t,48> copycmd(uint32_t tag=1,uint32_t epoch=1){std::array<uint32_t,48>d{};d[0]=0x31415344;d[1]=0x00010001;d[2]=epoch;d[3]=tag;d[6]=4093;d[7]=1;d[14]=4087;d[15]=2;d[34]=529;return d;}
 void extra(){
   reset();regions();cfg(0,0x200000000ULL,0x100000,1,0,true);cfg(5,0x100000010ULL,64,1,1,true);cfg(5,~uint64_t(0)-3,8,1,0,true);cfg(5,10,0,1,0,true);
   // Atomic soft reset must not advance epoch without the backend's no-late-write ACK.
   start(copycmd());t.req_ready_i=1;
   for(unsigned k=0;k<100 && !t.req_valid_o;k++)tick();must(t.req_valid_o,"reset test request");
   Req old=request();uint32_t oldtag=t.req_tag_o;tick();t.req_ready_i=0;t.backend_quiescent_i=0;
   t.soft_reset_i=1;tick();t.soft_reset_i=0;
   for(unsigned k=0;k<13;k++){tick();must(t.quiesce_o&&t.epoch_o==1&&!t.cmd_ready_o&&!t.cpl_valid_o&&!t.cfg_ready_o,"reset before drain ACK");}
   // A late old-epoch write is legal before ACK; command/config must still be blocked.
   for(unsigned i=0;i<old.n;i++)mem[old.dst+i]=read(old.src+i);
   t.rsp_valid_i=1;t.rsp_epoch_i=1;t.rsp_tag_i=oldtag;t.rsp_error_i=0;t.rsp_bytes_i=old.n;
   tick();t.rsp_valid_i=0;must(t.epoch_o==1&&t.quiesce_o,"late response reused context");
   t.backend_quiescent_i=1;t.quiesce_ack_i=1;tick();t.quiesce_ack_i=0;eval();
   must(t.epoch_o==2&&t.cmd_ready_o&&!t.cpl_valid_o&&!t.faulted_o,"reset ACK recovery");tests++;
   // A fence must wait for backend visibility even with no command outstanding.
   reset();regions();auto f=copycmd();for(auto &v:f)v=0;f[0]=0x31415344;f[1]=0x00040001;f[2]=1;f[3]=1;
   start(f);t.backend_quiescent_i=0;for(unsigned k=0;k<20;k++){tick();must(!t.cpl_valid_o&&!t.req_valid_o,"fence early publication");}
   t.backend_quiescent_i=1;for(unsigned k=0;k<10&&!t.cpl_valid_o;k++)tick();must(t.cpl_valid_o&&t.cpl_data_o[2]==0,"fence completion");
   t.cpl_ready_i=1;tick();t.cpl_ready_i=0;tick();
   // Sequential tag/dependency succeeds, duplicate tag then poisons queue.
   f[3]=2;f[4]=1;start(f);for(unsigned k=0;k<10&&!t.cpl_valid_o;k++)tick();must(t.cpl_valid_o&&t.cpl_data_o[2]==0,"retired dependency rejected");
   t.cpl_ready_i=1;tick();t.cpl_ready_i=0;tick();start(f);for(unsigned k=0;k<10&&!t.cpl_valid_o;k++)tick();must(t.cpl_valid_o&&t.cpl_data_o[8]==2&&t.faulted_o,"duplicate tag accepted");tests+=3;
   // Config remains frozen during pending CQ. Reset clears a stalled CQ only at ACK.
   t.cfg_valid_i=1;eval();must(!t.cfg_ready_o,"CQ config changed");t.cfg_valid_i=0;
   t.soft_reset_i=1;tick();t.soft_reset_i=0;
   for(unsigned i=0;i<9;i++){tick();must(t.epoch_o==1&&t.quiesce_o&&!t.cmd_ready_o,"stalled CQ reset early");}
   t.quiesce_ack_i=1;tick();t.quiesce_ack_i=0;eval();must(t.epoch_o==2&&!t.cpl_valid_o&&!t.faulted_o&&t.cmd_ready_o,"stalled CQ reset recovery");tests++;
   // Region permission update is effective, and rejected config must leave old regions intact.
   reset();regions();cfg(0,0x100000000ULL,0x100000,0,0);start(copycmd());
   for(unsigned k=0;k<10&&!t.cpl_valid_o;k++)tick();must(t.cpl_valid_o&&t.cpl_data_o[8]==4&&!t.req_valid_o,"disabled read permission ignored");tests++;
 }
};
int main(int argc,char**argv){try{
 must(argc>=2,"usage vectors [seed]");
 if(std::string(argv[1])=="--wrap"){
   TB tb(1);tb.reset();tb.regions();must(tb.t.epoch_o==0xffffffffU,"wrap initial epoch");
   tb.t.soft_reset_i=1;tb.tick();tb.t.soft_reset_i=0;
   for(unsigned i=0;i<7;i++){tb.tick();must(tb.t.epoch_o==0xffffffffU && tb.t.quiesce_o,"wrap advanced before ACK");}
   tb.t.quiesce_ack_i=1;tb.tick();tb.t.quiesce_ack_i=0;tb.tick();
   must(tb.t.epoch_o==0xffffffffU&&tb.t.epoch_exhausted_o&&tb.t.faulted_o&&!tb.t.cmd_ready_o&&!tb.t.reset_ready_o,"epoch wrapped/reused");
   std::cout<<"PASS transfer-control epoch wrap rejected after quiesce ACK\n";return 0;
 }
 std::ifstream f(argv[1]);must(bool(f),"fixture open");unsigned n;f>>n;std::vector<Case>cases;
 for(unsigned i=0;i<n;i++){Case c;f>>c.name;for(auto&v:c.d)f>>v;unsigned ni;f>>ni;for(unsigned j=0;j<ni;j++){int32_t x;f>>x;c.ids.push_back(x);}unsigned nr;f>>nr>>c.fault>>c.mode;for(unsigned j=0;j<nr;j++){Req r;f>>r.kind>>r.src>>r.dst>>r.n;c.req.push_back(r);}for(auto&v:c.cq)f>>v;unsigned nc;f>>nc;for(unsigned j=0;j<nc;j++){Check v;f>>v.a>>v.n>>v.h;c.checks.push_back(v);}must(bool(f),"fixture parse");cases.push_back(c);}
 TB tb(argc>2?std::stoul(argv[2]):1);
 for(auto&c:cases){try{tb.run(c);}catch(const std::exception&e){throw std::runtime_error(c.name+": "+e.what());}}
 tb.extra();std::cout<<"PASS transfer-control seed "<<(argc>2?argv[2]:"1")<<" cases "<<tb.tests<<" cycles "<<tb.cycles<<"\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL transfer-control "<<e.what()<<"\n";return 1;}}
