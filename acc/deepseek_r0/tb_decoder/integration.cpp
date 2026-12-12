#include "Vr0_native_decode_top.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <map>
#include <iostream>
#include <fstream>
#include <stdexcept>
#include <algorithm>
static void need(bool v,const std::string&m){if(!v)throw std::runtime_error(m);}
static constexpr uint64_t EXT=0x100000000ULL,LOCAL=0x400000000ULL;
static uint64_t base(unsigned b){return LOCAL+(b==4?5:b)*65536ULL;}
struct Sim{
 Vr0_native_decode_top t;unsigned rng,cycles=0,requests=0,replies=0,ar_count=0,r_count=0;
 std::array<std::vector<uint8_t>,5> mem;std::map<uint64_t,uint8_t> ext;
 bool np=false,ncommit=false,nwrite=false,nerror=false,allow_native=true,allow_ar=true,allow_r=true;
 unsigned nb=0,nword=0,nbe=0,ndata=0,ndelay=0;int error_at=-1,read_error_at=-1;unsigned inject_native=0;
 bool reading=false,rvalid=false;uint64_t ra=0;unsigned rsize=0,rlen=0,ri=0,rdelay=0;
 bool cheld=false,cqheld=false;unsigned cd=0,ce=0;unsigned decode_reads=0,decode_writes=0;std::array<uint32_t,16> cq{};
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192,0xa5);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 void cycle(){
  need(++cycles<50000000,"test cycle bound");t.clk_i=0;
  t.n_req_ready_i=allow_native&&random()%4?31:0;t.n_rsp_valid_i=t.n_error_i=0;for(unsigned b=0;b<5;b++)t.n_rdata_i[b]=0;
  if(np){if(ndelay)ndelay--;if(!ndelay&&allow_native){
   if(!ncommit){if(nwrite)for(unsigned j=0;j<4;j++)if(nbe>>j&1)mem[nb][nword*4+j]=(ndata>>(8*j))&255;ncommit=true;}
   unsigned data=0;for(unsigned j=0;j<4;j++)data|=unsigned(mem[nb][nword*4+j])<<(8*j);
   t.n_rsp_valid_i=1<<nb;t.n_error_i=nerror?(1<<nb):0;t.n_rdata_i[nb]=data;
  }}
  t.m_arready_i=allow_ar&&!reading&&random()%3;t.m_rvalid_i=0;t.m_rresp_i=0;t.m_rid_i=0;t.m_rlast_i=0;
  for(unsigned j=0;j<4;j++)t.m_rdata_i[j]=0xcccccccc;
  if(reading&&!rvalid){if(rdelay)rdelay--;else if(allow_r)rvalid=true;}
  if(rvalid){
   uint64_t a=ra+(uint64_t(ri)<<rsize);unsigned width=1<<rsize,lane=a%16;
   for(unsigned j=0;j<width;j++){need(ext.count(a+j),"external read outside image");unsigned sh=8*((lane+j)%4),idx=(lane+j)/4;t.m_rdata_i[idx]=(t.m_rdata_i[idx]&~(255U<<sh))|(unsigned(ext.at(a+j))<<sh);}
   t.m_rvalid_i=1;t.m_rlast_i=ri==rlen;t.m_rresp_i=int(r_count)==read_error_at?2:0;
  }
  t.n_rsp_valid_i|=inject_native;
  t.eval();
  if(cheld)need(t.c_rsp_valid_o && t.c_rdata_o==cd && t.c_error_o==ce,"consumer response unstable");
  if(cqheld){need(t.cpl_valid_o,"CQ withdrawn");for(unsigned j=0;j<16;j++)need(t.cpl_data_o[j]==cq[j],"CQ payload changed");}
  cheld=t.c_rsp_valid_o&&!t.c_rsp_ready_i;cd=t.c_rdata_o;ce=t.c_error_o;
  cqheld=t.cpl_valid_o&&!t.cpl_ready_i;for(unsigned j=0;j<16;j++)cq[j]=t.cpl_data_o[j];
  if(t.cpl_valid_o)need(!np&&!t.n_req_valid_o&&!reading,"CQ before physical transactions drained");
  if(t.matrix_ready_o)need(t.completed_o==t.accepted_o && !np && !t.cpl_valid_o&&!t.c_req_valid_i,"READY before CQ/native drain");
  if(t.consumer_done_valid_i && (np||t.c_rsp_valid_o||t.c_req_valid_i))need(!t.consumer_done_ready_o,"done acknowledged while native pending");
  if(t.stop_ack_o)need(!np&&!reading&&!t.cpl_valid_o&&!t.c_rsp_valid_o&&!t.c_req_valid_i&&t.consumer_halted_i&&t.lease_state_o==0,"stop ACK before drain/discard");
  bool nr=t.n_req_valid_o&t.n_req_ready_i,ns=t.n_rsp_valid_i&t.n_rsp_ready_o,ar=t.m_arvalid_o&&t.m_arready_i,rs=t.m_rvalid_i&&t.m_rready_o;
  if(nr){if(t.decoder_active_o){if(t.n_write_o)decode_writes++;else decode_reads++;}need(!np,"multiple native outstanding");nb=0;while(!(t.n_req_valid_o>>nb&1))nb++;need(t.n_req_valid_o==(1<<nb),"native not onehot");nword=t.n_word_o;need(nword*4+4<=mem[nb].size(),"native address range");
   nwrite=t.n_write_o;ndata=t.n_wdata_o;nbe=t.n_be_o;nerror=int(requests)==error_at;requests++;
  }
  if(ar){need(!reading,"multiple external reads");ra=t.m_araddr_o;rsize=t.m_arsize_o;rlen=t.m_arlen_o;need(rsize<=4&&rlen<16&&ra%(1<<rsize)==0&&(ra%4096)+((rlen+1)<<rsize)<=4096,"external AXI geometry");need(t.m_arid_o==0&&t.m_arburst_o==1,"external AXI attributes");ar_count++;}
  t.clk_i=1;t.eval();
  if(ns){need(np&&ncommit,"native response without commit");np=false;replies++;}
  if(nr){np=true;ncommit=false;ndelay=1+random()%8;}
  if(rs){r_count++;rvalid=false;if(ri==rlen)reading=false;else{ri++;rdelay=random()%5;}}
  if(ar){reading=true;rvalid=false;ri=0;rdelay=1+random()%6;}
 }
 template<class F>void wait(F f,const std::string&m){for(unsigned c=0;c<50000;c++){t.eval();if(f())return;cycle();}throw std::runtime_error("timeout "+m+" state="+std::to_string(t.lease_state_o));}
 void reset(){
  np=reading=rvalid=false;cheld=cqheld=false;decode_reads=decode_writes=0;requests=replies=ar_count=r_count=0;error_at=read_error_at=-1;inject_native=0;allow_native=allow_ar=allow_r=true;
  t.rst_ni=0;t.tile_start_valid_i=t.cmd_valid_i=t.cpl_ready_i=t.cfg_valid_i=t.stop_i=0;
  t.c_req_valid_i=t.c_rsp_ready_i=0;t.decode_k_i=32;
  t.consumer_done_valid_i=t.consumer_start_valid_i=0;
  t.consumer_halted_i=1;cycle();cycle();t.rst_ni=1;cycle();
  for(auto &bank:mem)std::fill(bank.begin(),bank.end(),0xa5);
 }
 void config(){
  for(unsigned slot=0;slot<6;slot++){
   t.cfg_slot_i=slot;t.cfg_base_i=slot?base(slot-1):EXT;t.cfg_size_i=slot?(slot==5?256:8192):0x100000;t.cfg_read_i=1;t.cfg_write_i=slot!=0;t.cfg_valid_i=1;
   wait([&]{return t.cfg_ready_o;},"cfg");need(!t.cfg_error_o,"region configuration error");cycle();t.cfg_valid_i=0;
  }t.eval();
 }
 void start(unsigned commands,bool compact,unsigned kval=32){
  t.decode_k_i=kval;
  t.tile_commands_i=commands;t.tile_compact_i=compact;for(unsigned j=0;j<4;j++)t.tile_metadata_i[j]=0x71000000+j;
  t.tile_start_valid_i=1;wait([&]{return t.tile_start_ready_o;},"tile start");cycle();t.tile_start_valid_i=0;t.cmd_generation_i=t.generation_o;
  t.c_generation_i=t.consumer_done_generation_i=t.consumer_start_generation_i=t.generation_o;
  for(unsigned j=0;j<4;j++)t.tile_metadata_i[j]=0;t.decode_k_i=0;cycle();need(t.metadata_o[3]==0x71000003,"metadata capture");
 }
 std::array<uint32_t,48> descriptor(uint64_t src,uint64_t dst,unsigned n,unsigned tag){std::array<uint32_t,48>d{};d[0]=0x31415344;d[1]=0x10001;d[2]=t.epoch_o;d[3]=tag;d[4]=tag-1;d[6]=src;d[7]=src>>32;d[14]=dst;d[15]=dst>>32;d[34]=n;return d;}
 void cmd(const std::array<uint32_t,48>&d){for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=d[j];t.cmd_valid_i=1;wait([&]{return t.cmd_ready_o;},"cmd");cycle();t.cmd_valid_i=0;for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=0xdeadbeef;t.eval();}
 void cq_done(unsigned status,unsigned seq){wait([&]{return t.cpl_valid_o;},"CQ");need(t.cpl_data_o[2]==status,"CQ status");for(unsigned c=0;c<7;c++){cycle();need(!t.matrix_ready_o&&t.completed_o==seq-1,"CQ consumption bypass");need(!t.control_error_o,"premature publish/control pulse");}
  t.cpl_ready_i=1;cycle();t.cpl_ready_i=0;t.eval();}
 unsigned word(unsigned bank,unsigned off,bool write=false,unsigned data=0,unsigned be=15,bool error=false){
  t.c_bank_i=bank;t.c_word_i=off;t.c_write_i=write;t.c_wdata_i=data;t.c_be_i=be;t.c_req_valid_i=1;
  wait([&]{return t.c_req_ready_o;},"consumer req");cycle();t.c_req_valid_i=0;
  wait([&]{return t.c_rsp_valid_o;},"consumer response");need(t.c_error_o==error,"client authorization/error");unsigned result=t.c_rdata_o;
  for(unsigned c=0;c<3;c++)cycle();t.c_rsp_ready_i=1;cycle();t.c_rsp_ready_i=0;t.eval();return result;
 }
 void consume(){wait([&]{need(!t.failed_o,"unexpected tile failure");return t.matrix_ready_o;},"matrix ready");t.consumer_start_valid_i=1;wait([&]{return t.consumer_start_ready_o;},"consumer start");cycle();t.consumer_start_valid_i=0;need(t.consumer_active_o,"consumer grant");}
 void stop(){t.stop_i=1;t.consumer_halted_i=1;wait([&]{return t.stop_ack_o;},"stop ACK");need(t.epoch_o==2,"stop epoch");t.stop_i=0;t.decode_k_i=32;for(unsigned c=0;c<8;c++)cycle();need(t.tile_start_ready_o,"stop release");}
 void prepare(unsigned commands=1,bool compact=false){reset();ext.clear();for(unsigned i=0;i<0x1000;i++)ext[EXT+i]=(i*13+7)&255;config();start(commands,compact);}
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1,cases=0;Sim s(seed);
 // Admission rejects invalid compact K before allocating a lease or issuing AXI.
 for(unsigned k:{0U,1U,31U,33U,511U,513U,1023U}){
  s.reset();s.config();s.t.tile_commands_i=1;s.t.tile_compact_i=1;s.t.decode_k_i=k;s.t.tile_start_valid_i=1;
  for(unsigned j=0;j<3;j++){s.cycle();need(s.t.decode_shape_error_o&&!s.t.tile_start_ready_o&&s.t.lease_state_o==0&&!s.requests&&!s.ar_count,"bad shape admitted");}cases++;
 }
 // Compact tile followed by native tile reuses frontend global tag without reset.
 s.prepare(1,true);s.cmd(s.descriptor(EXT,LOCAL,64,1));s.cq_done(0,1);s.consume();
 need(s.decode_reads==64&&s.decode_writes==128,"decoder native issue count");
 s.t.consumer_done_valid_i=1;s.wait([&]{return s.t.consumer_done_ready_o;},"release");s.cycle();s.t.consumer_done_valid_i=0;
 auto oldgen=s.t.generation_o;s.start(1,false,0);need(s.t.generation_o==oldgen+1,"reuse generation");
 s.cmd(s.descriptor(EXT+128,LOCAL,16,2));s.cq_done(0,1);s.consume();need(s.decode_reads==64&&s.decode_writes==128,"native tile decoded");cases++;
 // RTL decoder errors at each of its three native phases poison before READY.
 for(unsigned phase=0;phase<3;phase++){
  s.prepare(1,true);s.cmd(s.descriptor(EXT,LOCAL,64,1));s.cq_done(0,1);
  s.wait([&]{return s.t.decoder_active_o;},"decoder active error");s.error_at=s.requests+phase;
  s.wait([&]{return s.t.failed_o;},"decoder native error poison");need(!s.t.matrix_ready_o,"decoder error READY");
  unsigned at=s.error_at;for(unsigned j=0;j<12;j++)s.cycle();need(s.requests==at+1&&!s.t.matrix_ready_o,"decoder error continuation");s.stop();cases++;
 }
 // Stop at every decoder native phase, while request acceptance or response is blocked.
 for(unsigned phase=0;phase<3;phase++)for(unsigned mode=0;mode<2;mode++){
  s.prepare(1,true);s.cmd(s.descriptor(EXT,LOCAL,64,1));s.cq_done(0,1);s.wait([&]{return s.t.decoder_active_o;},"decoder active stop");
  unsigned before=s.requests;while(s.requests<before+phase)s.cycle();
  if(mode==0){s.wait([&]{return !s.np;},"previous decoder response");s.allow_native=false;s.wait([&]{return s.t.n_req_valid_o;},"held decoder native request");}
  else{s.wait([&]{return s.requests==before+phase+1;},"pending decoder native response");s.allow_native=false;}
  s.t.stop_i=1;for(unsigned j=0;j<25;j++){s.cycle();need(!s.t.stop_ack_o&&s.t.epoch_o==1&&!s.t.matrix_ready_o,"decoder stop early reuse");}
  s.allow_native=true;s.stop();cases++;
 }
 unsigned tiles=0,copies=0;
 if(argc>2){std::ifstream f(argv[2]);need(bool(f),"image fixture missing");char op;unsigned compact=0,k=0,sequence=0;
  while(f>>op){
   if(op=='T'){
    unsigned commands,length;f>>compact>>k>>commands>>length;s.reset();s.ext.clear();
    for(unsigned j=0;j<length;j++){unsigned value;f>>value;s.ext[EXT+j]=value;}
    s.config();s.start(commands,compact,k);sequence=0;tiles++;
   }else if(op=='D'){
    uint64_t src,dst;unsigned length;f>>src>>dst>>length;s.cmd(s.descriptor(src,dst,length,++sequence));s.cq_done(0,sequence);copies++;
   }else if(op=='P'||op=='C'){
    unsigned bank,length;f>>bank>>length;
    for(unsigned j=0;j<length;j++){unsigned value;f>>value;need(s.mem.at(bank).at(j)==value,"image bytes/guard/scale mismatch");
     if(op=='C'&&j%4==0){unsigned word=0;for(unsigned b=0;b<4;b++)word|=unsigned(s.mem[bank][j+b])<<(8*b);need(s.word(bank,j/4)==word,"image consumer data mismatch");}
    }
   }else if(op=='X'){
    // No C++ expansion: the actual RTL must complete before consumer READY.
    s.consume();need(s.decode_reads==(compact?2*k:0)&&s.decode_writes==(compact?4*k:0),"image decoder issue count");
   }else if(op=='E'){
    s.t.consumer_done_valid_i=1;s.wait([&]{return s.t.consumer_done_ready_o;},"image consumer release");s.cycle();s.t.consumer_done_valid_i=0;need(s.t.lease_state_o==0,"image lease not freed");
   }else throw std::runtime_error("unknown image fixture");
   need(bool(f),"truncated image fixture");
  }need(f.eof()&&tiles==12,"image fixture coverage");
 }
 std::cout<<"PASS decode integration seed="<<seed<<" cases="<<cases<<" images="<<tiles<<" descriptors="<<copies<<" actual RTL expansion/CQ/native/consumer/scale/stop\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL decode integration "<<e.what()<<"\n";return 1;}}
