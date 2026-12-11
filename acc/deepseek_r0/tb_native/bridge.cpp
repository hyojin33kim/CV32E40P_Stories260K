#include "Vr0_native_bank_bridge.h"
#include "verilated.h"
#include <array>
#include <algorithm>
#include <cstdint>
#include <iostream>
#include <fstream>
#include <stdexcept>
#include <string>
#include <vector>
static void need(bool ok,const std::string& why){if(!ok)throw std::runtime_error(why);}
static constexpr uint64_t BASE=0x400000000ULL;
static uint64_t base(unsigned bank){return BASE+(bank==4?5:bank)*65536ULL;}
struct Sim {
 Vr0_native_bank_bridge t;
 std::array<std::vector<uint8_t>,5> mem;
 uint32_t rng;unsigned cycles=0,requests=0,responses=0,writes=0,reads=0;
 int error_at=-1;bool allow_req=true,allow_rsp=true,inject=false;
 struct Pending{bool valid=false,write=false,committed=false,error=false;unsigned bank=0,word=0,be=0,data=0,delay=0;} p;
 bool bh=false,rh=false,nh=false;unsigned oldb=0,oldresp=0,oldlast=0,oldbank=0,oldword=0,oldbe=0,oldwrite=0,olddata=0;
 std::array<uint32_t,4> oldr{};
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192,0xa5);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void cycle(){
  need(++cycles<20000000,"test cycle bound");t.clk_i=0;
  t.n_req_ready_i=allow_req && random()%4!=0 ? 31:0;t.n_rsp_valid_i=0;t.n_error_i=0;
  for(unsigned b=0;b<5;b++)t.n_rdata_i[b]=0;
  if(p.valid){
   if(p.delay)p.delay--;
   if(!p.delay && allow_rsp){
    if(!p.committed){
     if(p.write)for(unsigned j=0;j<4;j++)if((p.be>>j)&1)mem[p.bank][p.word*4+j]=(p.data>>(8*j))&255;
     p.committed=true;
    }
    unsigned data=0;for(unsigned j=0;j<4;j++)data|=unsigned(mem[p.bank][p.word*4+j])<<(8*j);
    t.n_rsp_valid_i=1<<p.bank;t.n_error_i=p.error?(1<<p.bank):0;t.n_rdata_i[p.bank]=data;
   }
  }
  if(inject)t.n_rsp_valid_i|=16;
  t.eval();
  if(bh)need(t.s_bvalid_o && t.s_bresp_o==oldb,"held B changed");
  if(rh){need(t.s_rvalid_o && t.s_rresp_o==oldresp && t.s_rlast_o==oldlast,"held R changed");for(unsigned j=0;j<4;j++)need(t.s_rdata_o[j]==oldr[j],"held R data changed");}
  if(nh)need(t.n_req_valid_o==oldbank && t.n_word_o==oldword && t.n_be_o==oldbe && t.n_write_o==oldwrite && t.n_wdata_o==olddata,"native stalled request changed");
  bh=t.s_bvalid_o && !t.s_bready_i;oldb=t.s_bresp_o;
  rh=t.s_rvalid_o && !t.s_rready_i;oldresp=t.s_rresp_o;oldlast=t.s_rlast_o;for(unsigned j=0;j<4;j++)oldr[j]=t.s_rdata_o[j];
  nh=t.n_req_valid_o && !(t.n_req_valid_o&t.n_req_ready_i);oldbank=t.n_req_valid_o;oldword=t.n_word_o;oldbe=t.n_be_o;oldwrite=t.n_write_o;olddata=t.n_wdata_o;
  if(t.s_bvalid_o)need(!p.valid && !t.n_req_valid_o && requests==responses,"B before native commit response");
  if(t.stop_ack_o)need(!p.valid && requests==responses && !t.s_bvalid_o && !t.s_rvalid_o && !t.s_awvalid_i && !t.s_arvalid_i && !t.s_wvalid_i && t.decoder_quiet_i && t.consumer_quiet_i,"unsafe stop ACK");
  bool req=t.n_req_valid_o&t.n_req_ready_i;bool rsp=t.n_rsp_valid_i&t.n_rsp_ready_o;
  Pending next;
  if(req){
   need(!p.valid,"multiple native outstanding");unsigned bank=0;while(!(t.n_req_valid_o&(1<<bank)))bank++;
   need(t.n_req_valid_o==(1<<bank),"native endpoint not onehot");
   need(t.n_word_o*4+4<=mem[bank].size(),"native word out of range");
   next.valid=true;next.bank=bank;next.word=t.n_word_o;next.be=t.n_be_o;next.write=t.n_write_o;next.data=t.n_wdata_o;next.delay=1+random()%7;
   next.error=int(requests)==error_at;requests++;if(next.write)writes++;else reads++;
  }
  t.clk_i=1;t.eval();
  if(rsp){need(p.valid && p.committed,"untracked native response");p.valid=false;responses++;}
  if(req)p=next;
 }
 void reset(){
  p={};bh=rh=nh=false;requests=responses=writes=reads=0;error_at=-1;allow_req=allow_rsp=true;inject=false;
  t.rst_ni=0;t.dma_permit_i=1;t.stop_i=0;t.master_quiet_i=t.decoder_quiet_i=t.consumer_quiet_i=1;
  t.s_awvalid_i=t.s_arvalid_i=t.s_wvalid_i=t.s_bready_i=t.s_rready_i=0;
  t.s_awburst_i=t.s_arburst_i=1;t.s_awid_i=t.s_arid_i=0;
  cycle();cycle();t.rst_ni=1;cycle();
 }
 template<class F>void wait(F f,const std::string& why){for(unsigned c=0;c<20000;c++){t.eval();if(f())return;cycle();}throw std::runtime_error("timeout "+why);}
 void aw(uint64_t a,unsigned size,unsigned beats){
  t.s_awaddr_i=a;t.s_awsize_i=size;t.s_awlen_i=beats-1;t.s_awvalid_i=1;t.eval();
  wait([&]{return t.s_awready_o;},"AW");cycle();t.s_awvalid_i=0;t.s_awaddr_i=0xdead;t.eval();
 }
 void w(uint64_t a,unsigned size,uint16_t strobe,unsigned beat,unsigned beats,const std::vector<uint8_t>&data){
  for(unsigned j=0;j<4;j++)t.s_wdata_i[j]=0;
  unsigned lane=a%16,width=1<<size;
  for(unsigned j=0;j<width;j++)t.s_wdata_i[(lane+j)/4]|=unsigned(data[j])<<(8*((lane+j)%4));
  t.s_wstrb_i=strobe;t.s_wlast_i=beat+1==beats;t.s_wvalid_i=1;t.eval();
  wait([&]{return t.s_wready_o;},"W");cycle();t.s_wvalid_i=0;t.eval();
 }
 unsigned b(){wait([&]{return t.s_bvalid_o;},"B");unsigned status=t.s_bresp_o;for(unsigned c=0;c<4;c++)cycle();t.s_bready_i=1;cycle();t.s_bready_i=0;t.eval();need(t.quiet_o,"B retirement not quiet");return status;}
 void ar(uint64_t a,unsigned size,unsigned beats){t.s_araddr_i=a;t.s_arsize_i=size;t.s_arlen_i=beats-1;t.s_arvalid_i=1;t.eval();wait([&]{return t.s_arready_o;},"AR");cycle();t.s_arvalid_i=0;t.s_araddr_i=0xbeef;t.eval();}
 std::vector<uint8_t> r(uint64_t a,unsigned size,unsigned status,bool last){
  wait([&]{return t.s_rvalid_o;},"R");need(t.s_rresp_o==status && t.s_rlast_o==last,"R status/last");std::vector<uint8_t> result;
  for(unsigned j=0;j<(1U<<size);j++){unsigned lane=(a%16)+j;result.push_back((t.s_rdata_o[lane/4]>>(8*(lane%4)))&255);}
  for(unsigned c=0;c<4;c++)cycle();t.s_rready_i=1;cycle();t.s_rready_i=0;t.eval();return result;
 }
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1;Sim s(seed);unsigned cases=0;
 for(unsigned bank=0;bank<5;bank++)for(unsigned size=0;size<=4;size++)for(unsigned lane=0;lane<16;lane+=1<<size)for(unsigned kind=0;kind<3;kind++){
  s.reset();uint64_t a=base(bank)+32+lane;unsigned mask=((1U<<(1<<size))-1)<<lane;
  unsigned strobe=kind==0?0:kind==1?mask:mask&0x5555;
  std::vector<uint8_t> data(1<<size);for(unsigned j=0;j<data.size();j++)data[j]=(cases*13+j*7)&255;
  auto expected=s.mem[bank];for(unsigned j=0;j<data.size();j++)if(strobe>>(lane+j)&1)expected[32+lane+j]=data[j];
  need(!s.t.s_wready_o,"W accepted before AW");s.aw(a,size,1);s.w(a,size,strobe,0,1,data);need(s.b()==0,"valid write status");need(s.mem[bank]==expected,"byte enable or guard mismatch");
  s.ar(a,size,1);auto got=s.r(a,size,0,true);for(unsigned j=0;j<data.size();j++)need(got[j]==expected[32+lane+j],"read lane mismatch");cases++;
 }
 for(unsigned bank=0;bank<5;bank++)for(unsigned size=0;size<5;size++)for(unsigned beats:{2U,3U,16U}){
  s.reset();uint64_t a=base(bank);auto expected=s.mem[bank];s.aw(a,size,beats);
  for(unsigned beat=0;beat<beats;beat++){uint64_t p=a+(beat<<size);unsigned lane=p%16,mask=((1U<<(1<<size))-1)<<lane;std::vector<uint8_t> data(1<<size);
   for(unsigned j=0;j<data.size();j++){data[j]=(beat*31+j*3)&255;expected[beat*(1<<size)+j]=data[j];}s.w(p,size,mask,beat,beats,data);}
  need(s.b()==0 && s.mem[bank]==expected,"burst write payload");s.ar(a,size,beats);
  for(unsigned beat=0;beat<beats;beat++){auto got=s.r(a+(beat<<size),size,0,beat+1==beats);for(unsigned j=0;j<got.size();j++)need(got[j]==expected[beat*(1<<size)+j],"burst read payload");}cases++;
 }
 // Whole-span preflight rejects native window holes, scale overrun and low32 alias.
 for(uint64_t a:{BASE+8192,base(4)+240,uint64_t(0)}){
  s.reset();s.aw(a,4,2);for(unsigned i=0;i<2;i++)s.w(a+16*i,4,65535,i,2,std::vector<uint8_t>(16));need(s.b()==3 && !s.requests,"DECERR wrote native memory");
  s.ar(a,4,2);s.r(a,4,3,false);s.r(a+16,4,3,true);need(!s.requests,"DECERR native read");cases++;
 }
 for(unsigned fault:{0U,2U,3U}){
  s.reset();s.error_at=fault;s.aw(BASE,4,3);for(unsigned i=0;i<3;i++)s.w(BASE+16*i,4,65535,i,3,std::vector<uint8_t>(16));need(s.b()==2,"native write error lost");need(s.requests==fault+1,"native writes after error");cases++;
  s.reset();s.error_at=fault;s.ar(BASE,4,3);for(unsigned i=0;i<3;i++)s.r(BASE+16*i,4,2,i==2);need(s.requests==fault+1,"native reads after error");cases++;
 }
 s.reset();s.t.dma_permit_i=0;s.aw(BASE,4,1);s.w(BASE,4,65535,0,1,std::vector<uint8_t>(16));need(s.b()==2 && !s.requests,"owner bypass");cases++;
 // IDLE plus a currently offered AXI is not safe for publish/lease reuse.
 s.reset();s.t.s_awvalid_i=1;s.t.eval();need(!s.t.quiet_o,"quiet admitted live VALID");
 s.t.s_awvalid_i=0;s.t.s_arvalid_i=1;s.t.eval();need(!s.t.quiet_o,"quiet admitted live VALID");
 s.t.s_arvalid_i=0;s.t.s_wvalid_i=1;s.t.eval();need(!s.t.quiet_o,"quiet admitted live VALID");s.t.s_wvalid_i=0;s.t.eval();cases++;
 // Stop with an AW offered before acceptance must keep forward progress.
 s.reset();s.t.stop_i=1;s.t.master_quiet_i=0;s.aw(BASE,4,1);s.allow_rsp=false;
 s.w(BASE,4,65535,0,1,std::vector<uint8_t>(16));s.wait([&]{return s.p.valid;},"native pending");
 s.t.master_quiet_i=1;for(unsigned c=0;c<30;c++){s.cycle();need(!s.t.stop_ack_o && !s.t.s_bvalid_o,"ACK/B while native pending");}
 s.allow_rsp=true;s.wait([&]{return s.t.s_bvalid_o;},"stop B");need(!s.t.stop_ack_o,"ACK before held B");need(s.b()==0,"stop write failed");s.t.eval();need(s.t.stop_ack_o,"drained stop not ACK");cases++;
 s.reset();s.ar(BASE,4,1);s.t.stop_i=1;s.wait([&]{return s.t.s_rvalid_o;},"stop R");need(!s.t.stop_ack_o,"ACK before held R");s.r(BASE,4,0,true);need(s.t.stop_ack_o,"stop R not drained");cases++;
 s.reset();s.t.stop_i=1;s.t.decoder_quiet_i=0;s.t.eval();need(!s.t.stop_ack_o,"decoder active ACK");s.t.decoder_quiet_i=1;s.t.consumer_quiet_i=0;s.t.eval();need(!s.t.stop_ack_o,"consumer active ACK");cases++;
 // Framing/protocol faults are sticky and cannot be cleared by idle or timeout.
 for(unsigned fault=0;fault<7;fault++){
  s.reset();
  if(fault==0){s.aw(BASE,0,2);s.w(BASE,0,1,0,1,std::vector<uint8_t>(1));}
  if(fault==1){s.aw(BASE,0,1);s.w(BASE,0,2,0,1,std::vector<uint8_t>(1));}
  if(fault==2){s.t.s_awid_i=1;s.aw(BASE,2,1);}
  if(fault==3){s.aw(BASE+1,2,1);}
  if(fault==4){s.aw(BASE+4080,4,2);}
  if(fault==5){s.inject=true;s.cycle();s.inject=false;}
  if(fault==6){s.t.stop_i=1;s.t.s_arvalid_i=1;s.cycle();s.t.s_arvalid_i=0;}
  s.t.stop_i=1;for(unsigned c=0;c<20;c++)s.cycle();need(s.t.protocol_fault_o && !s.t.stop_ack_o && !s.t.s_awready_o,"protocol fault reused without isolation");cases++;
 }
 unsigned image_tiles=0,image_bursts=0;
 if(argc>2){std::ifstream f(argv[2]);need(bool(f),"image fixture missing");char op;
  while(f>>op){
   if(op=='T'){s.reset();for(auto &bank:s.mem)std::fill(bank.begin(),bank.end(),0xa5);image_tiles++;}
   else if(op=='W'){
    uint64_t a;unsigned size,beats;f>>a>>size>>beats;s.aw(a,size,beats);
    for(unsigned beat=0;beat<beats;beat++){std::vector<uint8_t> bytes(1<<size);for(auto &v:bytes){unsigned x;f>>x;v=x;}unsigned lane=(a+(beat<<size))%16,mask=((1U<<(1<<size))-1)<<lane;
     s.w(a+(beat<<size),size,mask,beat,beats,bytes);}
    need(s.b()==0,"image COPY bridge status");image_bursts++;
   }else if(op=='C'){
    unsigned bank,offset,length;f>>bank>>offset>>length;
    for(unsigned j=0;j<length;j++){unsigned x;f>>x;need(s.mem.at(bank).at(offset+j)==x,"image SRAM payload/guard");}
   }else throw std::runtime_error("unknown image fixture record");
   need(bool(f),"image fixture truncated");
  }
  need(f.eof() && image_tiles==12 && image_bursts==460,"image fixture coverage");
 }
 std::cout<<"PASS native images seed="<<seed<<" tiles="<<image_tiles<<" bursts="<<image_bursts<<" packed/native bytes and guard oracle\n";
 std::cout<<"PASS native bridge seed="<<seed<<" cases="<<cases<<" lane_strobes=465 bursts=75 native_errors=6 stop/protocol/held checks\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL native bridge "<<e.what()<<"\n";return 1;}}
