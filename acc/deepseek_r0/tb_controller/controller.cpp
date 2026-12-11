#include "Vr0_native_controller.h"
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
 Vr0_native_controller t;unsigned rng,cycles=0,requests=0,replies=0,ar_count=0,r_count=0;
 std::array<std::vector<uint8_t>,5> mem;std::map<uint64_t,uint8_t> ext;
 bool np=false,ncommit=false,nwrite=false,nerror=false,allow_native=true,allow_ar=true,allow_r=true;
 unsigned nb=0,nword=0,nbe=0,ndata=0,ndelay=0;int error_at=-1,read_error_at=-1;unsigned inject_native=0;
 bool reading=false,rvalid=false;uint64_t ra=0;unsigned rsize=0,rlen=0,ri=0,rdelay=0;
 bool xheld=false,cheld=false,cqheld=false,xflight=false,cflight=false;unsigned xd=0,cd=0,xe=0,ce=0;std::array<uint32_t,16> cq{};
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
  if(cflight&&!xflight)need(!t.x_rsp_valid_o,"native response wrong client");
  if(xflight&&!cflight)need(!t.c_rsp_valid_o,"native response wrong client");
  if(xheld)need(t.x_rsp_valid_o && t.x_rdata_o==xd && t.x_error_o==xe,"decoder response unstable");
  if(cheld)need(t.c_rsp_valid_o && t.c_rdata_o==cd && t.c_error_o==ce,"consumer response unstable");
  if(cqheld){need(t.cpl_valid_o,"CQ withdrawn");for(unsigned j=0;j<16;j++)need(t.cpl_data_o[j]==cq[j],"CQ payload changed");}
  xheld=t.x_rsp_valid_o&&!t.x_rsp_ready_i;xd=t.x_rdata_o;xe=t.x_error_o;
  cheld=t.c_rsp_valid_o&&!t.c_rsp_ready_i;cd=t.c_rdata_o;ce=t.c_error_o;
  cqheld=t.cpl_valid_o&&!t.cpl_ready_i;for(unsigned j=0;j<16;j++)cq[j]=t.cpl_data_o[j];
  if(t.cpl_valid_o)need(!np&&!t.n_req_valid_o&&!reading,"CQ before physical transactions drained");
  if(t.matrix_ready_o)need(t.completed_o==t.accepted_o && !np && !t.cpl_valid_o&&!t.x_req_valid_i&&!t.c_req_valid_i,"READY before CQ/native drain");
  if(t.consumer_done_valid_i && (np||t.c_rsp_valid_o||t.c_req_valid_i))need(!t.consumer_done_ready_o,"done acknowledged while native pending");
  if(t.stop_ack_o)need(!np&&!reading&&!t.cpl_valid_o&&!t.x_rsp_valid_o&&!t.c_rsp_valid_o&&!t.x_req_valid_i&&!t.c_req_valid_i&&t.decoder_halted_i&&t.consumer_halted_i&&t.lease_state_o==0,"stop ACK before drain/discard");
  bool nr=t.n_req_valid_o&t.n_req_ready_i,ns=t.n_rsp_valid_i&t.n_rsp_ready_o,ar=t.m_arvalid_o&&t.m_arready_i,rs=t.m_rvalid_i&&t.m_rready_o;
  if(nr){need(!np,"multiple native outstanding");nb=0;while(!(t.n_req_valid_o>>nb&1))nb++;need(t.n_req_valid_o==(1<<nb),"native not onehot");nword=t.n_word_o;need(nword*4+4<=mem[nb].size(),"native address range");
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
  np=reading=rvalid=false;xheld=cheld=cqheld=xflight=cflight=false;requests=replies=ar_count=r_count=0;error_at=read_error_at=-1;inject_native=0;allow_native=allow_ar=allow_r=true;
  t.rst_ni=0;t.tile_start_valid_i=t.cmd_valid_i=t.cpl_ready_i=t.cfg_valid_i=t.stop_i=0;
  t.x_req_valid_i=t.c_req_valid_i=t.x_rsp_ready_i=t.c_rsp_ready_i=0;
  t.decoder_done_valid_i=t.consumer_done_valid_i=t.consumer_start_valid_i=0;t.decoder_done_error_i=0;
  t.decoder_halted_i=t.consumer_halted_i=1;cycle();cycle();t.rst_ni=1;cycle();
  for(auto &bank:mem)std::fill(bank.begin(),bank.end(),0xa5);
 }
 void config(){
  for(unsigned slot=0;slot<6;slot++){
   t.cfg_slot_i=slot;t.cfg_base_i=slot?base(slot-1):EXT;t.cfg_size_i=slot?(slot==5?256:8192):0x100000;t.cfg_read_i=1;t.cfg_write_i=slot!=0;t.cfg_valid_i=1;
   wait([&]{return t.cfg_ready_o;},"cfg");need(!t.cfg_error_o,"region configuration error");cycle();t.cfg_valid_i=0;
  }t.eval();
 }
 void start(unsigned commands,bool compact){
  t.tile_commands_i=commands;t.tile_compact_i=compact;for(unsigned j=0;j<4;j++)t.tile_metadata_i[j]=0x71000000+j;
  t.tile_start_valid_i=1;wait([&]{return t.tile_start_ready_o;},"tile start");cycle();t.tile_start_valid_i=0;t.cmd_generation_i=t.generation_o;
  t.x_generation_i=t.c_generation_i=t.decoder_done_generation_i=t.consumer_done_generation_i=t.consumer_start_generation_i=t.generation_o;
  for(unsigned j=0;j<4;j++)t.tile_metadata_i[j]=0;cycle();need(t.metadata_o[3]==0x71000003,"metadata capture");
 }
 std::array<uint32_t,48> descriptor(uint64_t src,uint64_t dst,unsigned n,unsigned tag){std::array<uint32_t,48>d{};d[0]=0x31415344;d[1]=0x10001;d[2]=t.epoch_o;d[3]=tag;d[4]=tag-1;d[6]=src;d[7]=src>>32;d[14]=dst;d[15]=dst>>32;d[34]=n;return d;}
 void cmd(const std::array<uint32_t,48>&d){for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=d[j];t.cmd_valid_i=1;wait([&]{return t.cmd_ready_o;},"cmd");cycle();t.cmd_valid_i=0;for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=0xdeadbeef;t.eval();}
 void cq_done(unsigned status,unsigned seq){wait([&]{return t.cpl_valid_o;},"CQ");need(t.cpl_data_o[2]==status,"CQ status");for(unsigned c=0;c<7;c++){cycle();need(!t.matrix_ready_o&&t.completed_o==seq-1,"CQ consumption bypass");need(!t.control_error_o,"premature publish/control pulse");}
  t.cpl_ready_i=1;cycle();t.cpl_ready_i=0;t.eval();}
 unsigned word(bool decoder,unsigned bank,unsigned off,bool write=false,unsigned data=0,unsigned be=15,bool error=false){
  if(decoder)xflight=true;else cflight=true;
  if(decoder){t.x_bank_i=bank;t.x_word_i=off;t.x_write_i=write;t.x_wdata_i=data;t.x_be_i=be;t.x_req_valid_i=1;wait([&]{return t.x_req_ready_o;},"decoder req");cycle();t.x_req_valid_i=0;}
  else{t.c_bank_i=bank;t.c_word_i=off;t.c_write_i=write;t.c_wdata_i=data;t.c_be_i=be;t.c_req_valid_i=1;wait([&]{return t.c_req_ready_o;},"consumer req");cycle();t.c_req_valid_i=0;}
  wait([&]{return decoder?t.x_rsp_valid_o:t.c_rsp_valid_o;},"client response");need((decoder?t.x_error_o:t.c_error_o)==error,"client authorization/error");unsigned result=decoder?t.x_rdata_o:t.c_rdata_o;
  for(unsigned c=0;c<3;c++)cycle();if(decoder)t.x_rsp_ready_i=1;else t.c_rsp_ready_i=1;cycle();t.x_rsp_ready_i=t.c_rsp_ready_i=0;xflight=cflight=false;t.eval();return result;
 }
 void consume(){wait([&]{return t.matrix_ready_o;},"matrix ready");t.consumer_start_valid_i=1;wait([&]{return t.consumer_start_ready_o;},"consumer start");cycle();t.consumer_start_valid_i=0;need(t.consumer_active_o,"consumer grant");}
 void stop(){t.stop_i=1;t.decoder_halted_i=t.consumer_halted_i=1;wait([&]{return t.stop_ack_o;},"stop ACK");need(t.epoch_o==2,"stop epoch");t.stop_i=0;for(unsigned c=0;c<8;c++)cycle();need(t.tile_start_ready_o,"stop release");}
 void prepare(unsigned commands=1,bool compact=false){reset();ext.clear();for(unsigned i=0;i<0x1000;i++)ext[EXT+i]=(i*13+7)&255;config();start(commands,compact);}
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1;Sim s(seed);unsigned cases=0;
 for(unsigned src=0;src<16;src++)for(unsigned dst=0;dst<16;dst++)for(unsigned n:{1U,3U,16U,31U,127U,256U}){
  s.prepare();auto expected=s.mem[0];for(unsigned j=0;j<n;j++)expected[dst+j]=s.ext[EXT+src+j];s.cmd(s.descriptor(EXT+src,LOCAL+dst,n,1));s.cq_done(0,1);s.consume();need(s.mem[0]==expected,"COPY byte/guard mismatch");
  s.t.consumer_done_valid_i=1;s.wait([&]{return s.t.consumer_done_ready_o;},"done");s.cycle();s.t.consumer_done_valid_i=0;need(s.t.lease_state_o==0,"consumer release");cases++;
 }
 // Decoder and consumer native ports enforce ownership/token/read-only/scale.
 s.prepare(1,true);s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(0,1);
 s.wait([&]{return s.t.decoder_active_o;},"decoder automatic claim");need(!s.t.matrix_ready_o,"compact bypass decode");
 unsigned req=s.requests;
 s.t.x_generation_i++;s.word(true,0,0,false,0,15,true);need(s.requests==req,"stale decoder touched SRAM");s.t.x_generation_i=s.t.generation_o;
 s.word(true,5,0,false,0,15,true);s.word(true,4,64,false,0,15,true);
 s.word(true,4,0,true,0,15,true);need(s.requests==req,"decoder scale write");
 s.word(true,0,0,true,0x12345678,5);need(s.mem[0][0]==0x78&&s.mem[0][2]==0x34,"decoder byte enables");
 s.t.decoder_done_generation_i++;s.t.decoder_done_valid_i=1;s.t.eval();need(!s.t.decoder_done_ready_o,"stale decoder done");s.t.decoder_done_generation_i=s.t.generation_o;
 s.wait([&]{return s.t.decoder_done_ready_o;},"decoder done");s.cycle();s.t.decoder_done_valid_i=0;s.consume();
 req=s.requests;s.t.c_generation_i++;s.word(false,0,0,false,0,15,true);need(s.requests==req,"stale consumer touched SRAM");s.t.c_generation_i=s.t.generation_o;
 s.word(false,5,0,false,0,15,true);s.word(false,4,64,false,0,15,true);
 s.word(false,0,0,true,0,15,true);need(s.requests==req,"consumer write touched SRAM");
 s.word(true,0,0,false,0,15,true);need(s.requests==req,"inactive decoder touched SRAM");
 unsigned expected=0;for(unsigned j=0;j<4;j++)expected|=unsigned(s.mem[0][j])<<(8*j);
 need(s.word(false,0,0)==expected,"consumer read data mismatch");
 s.t.consumer_done_generation_i++;s.t.consumer_done_valid_i=1;s.t.eval();need(!s.t.consumer_done_ready_o,"stale consumer done");s.t.consumer_done_generation_i=s.t.generation_o;
 s.wait([&]{return s.t.consumer_done_ready_o;},"consumer done token");s.cycle();s.t.consumer_done_valid_i=0;need(s.t.lease_state_o==0,"native role release");cases++;
 // Held consumer response and concurrently offered request block done acceptance.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(0,1);s.consume();s.t.consumer_halted_i=0;
 s.t.c_bank_i=0;s.t.c_word_i=0;s.t.c_write_i=0;s.t.c_req_valid_i=1;s.t.consumer_done_valid_i=1;s.cflight=true;
 s.wait([&]{return s.t.c_req_ready_o;},"concurrent done/request");s.cycle();s.t.c_req_valid_i=0;
 s.wait([&]{return s.t.c_rsp_valid_o;},"held client response");for(unsigned i=0;i<9;i++)s.cycle();
 s.t.c_rsp_ready_i=1;s.cycle();s.t.c_rsp_ready_i=0;s.cflight=false;s.wait([&]{return s.t.consumer_done_ready_o;},"done after response");s.cycle();s.t.consumer_done_valid_i=0;need(s.t.lease_state_o==0,"done after response did not release");cases++;
 // External read error -> real frontend BUS_ERROR CQ; failed completion is never credited.
 s.prepare();s.read_error_at=0;s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(2,1);for(unsigned i=0;i<5;i++)s.cycle();need(s.t.completed_o==0 && s.t.failed_o && !s.t.matrix_ready_o,"failed CQ credited");s.stop();cases++;
 // Native errors may commit a partial word; poison before any READY and drain CQ.
 for(unsigned fault:{0U,15U,31U}){
  s.prepare();s.error_at=fault;s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(2,1);need(s.requests==fault+1&&s.t.failed_o&&!s.t.matrix_ready_o,"native error did not poison");s.stop();cases++;
 }
 // Rejected descriptors from the actual frontend also poison the tile.
 s.prepare();auto bad=s.descriptor(EXT,LOCAL,16,1);bad[0]=0;s.cmd(bad);s.cq_done(1,1);need(s.t.failed_o&&!s.requests&&!s.ar_count,"frontend rejection side effects");s.stop();cases++;
 // Route/token admission rejects do not issue a descriptor or AXI.
 s.prepare();for(unsigned kind=0;kind<4;kind++){
  auto d=s.descriptor(kind==0?LOCAL:EXT,kind==1?LOCAL+8192:LOCAL,16,1);if(kind==2)d[1]=0x20001;
  for(unsigned j=0;j<48;j++)s.t.cmd_data_i[j]=d[j];s.t.cmd_generation_i=s.t.generation_o+(kind==3);s.t.cmd_valid_i=1;s.t.eval();need(s.t.cmd_reject_o&&!s.t.cmd_ready_o,"unsafe route/token admitted");s.cycle();s.t.cmd_valid_i=0;
 }need(!s.requests&&!s.ar_count&&!s.t.accepted_o,"admission reject touched memory");s.t.cmd_generation_i=s.t.generation_o;s.stop();cases++;
 // Held CQ must be consumed before stop may advance epoch/discard.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,128,1));s.wait([&]{return s.t.cpl_valid_o;},"stop held CQ");s.t.stop_i=1;
 for(unsigned i=0;i<20;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o,"epoch advanced before CQ drain");}
 s.t.cpl_ready_i=1;s.cycle();s.t.cpl_ready_i=0;s.stop();cases++;
 // Stop while DMA native response is indefinitely stalled; no timeout reuse.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,128,1));s.wait([&]{return s.np;},"stop native pending");s.allow_native=false;s.t.stop_i=1;
 for(unsigned i=0;i<25;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o,"epoch advanced before native drain");}
 s.allow_native=true;s.stop();cases++;
 // Stop during external AR stall: offered AR must remain and drain after release.
 s.prepare();s.allow_ar=false;s.cmd(s.descriptor(EXT,LOCAL,128,1));s.wait([&]{return s.t.m_arvalid_o;},"stop AR offer");s.t.stop_i=1;
 for(unsigned i=0;i<15;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o&&s.t.m_arvalid_o,"stalled AR withdrawn/reused");}
 s.allow_ar=true;s.stop();cases++;
 // Stop during consumer response, then halted/live request ACK race.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(0,1);s.consume();s.t.consumer_halted_i=0;
 s.t.c_bank_i=0;s.t.c_word_i=0;s.t.c_write_i=0;s.t.c_req_valid_i=1;s.cflight=true;s.wait([&]{return s.t.c_req_ready_o;},"stop consumer req");s.cycle();s.t.c_req_valid_i=0;
 s.wait([&]{return s.t.c_rsp_valid_o;},"stop consumer response");s.t.stop_i=1;s.t.consumer_halted_i=1;
 for(unsigned i=0;i<20;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o,"epoch advanced before client drain");}
 s.t.c_rsp_ready_i=1;s.cycle();s.t.c_rsp_ready_i=0;s.cflight=false;s.stop();cases++;
 // Decoder/consumer native error cannot be hidden by done or cause reuse.
 for(bool decoder:{true,false}){
  s.prepare(1,decoder);s.cmd(s.descriptor(EXT,LOCAL,128,1));s.cq_done(0,1);
  if(decoder)s.wait([&]{return s.t.decoder_active_o;},"error decoder active");else s.consume();
  s.error_at=s.requests;s.word(decoder,0,0,false,0,15,true);need(s.t.failed_o&&!s.t.matrix_ready_o,"client native error not poisoned");s.stop();cases++;
 }
 // Reuse without a frontend reset: lease sequence resets, global CQ tag continues.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,16,1));s.cq_done(0,1);s.consume();unsigned oldgen=s.t.generation_o;
 s.t.consumer_done_valid_i=1;s.wait([&]{return s.t.consumer_done_ready_o;},"reuse release");s.cycle();s.t.consumer_done_valid_i=0;
 s.start(1,false);need(s.t.generation_o==oldgen+1&&s.t.epoch_o==1,"reuse generation/epoch");s.cmd(s.descriptor(EXT+32,LOCAL,16,2));s.cq_done(0,1);s.consume();cases++;
 // A stopped engine may take time to report halted, even with no native requests.
 s.prepare();s.cmd(s.descriptor(EXT,LOCAL,16,1));s.cq_done(0,1);s.consume();s.t.consumer_halted_i=0;s.t.stop_i=1;
 for(unsigned i=0;i<20;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o,"epoch advanced before client halted");}
 s.stop();cases++;
 // Any new native request after halted+ACK is an isolation-requiring fault.
 s.prepare();s.t.stop_i=1;s.wait([&]{return s.t.stop_ack_o;},"late request stop");s.t.c_req_valid_i=1;s.t.eval();need(!s.t.stop_ack_o&&s.t.protocol_fault_o,"late request reused ACK");
 s.cycle();s.t.c_req_valid_i=0;s.cycle();need(s.t.protocol_fault_o,"late client fault not sticky");cases++;
 // Stop cancels a host descriptor that has never crossed ready/valid.
 s.prepare();auto offered=s.descriptor(EXT,LOCAL,16,1);for(unsigned j=0;j<48;j++)s.t.cmd_data_i[j]=offered[j];s.t.cmd_valid_i=1;s.t.stop_i=1;
 s.wait([&]{return s.t.stop_ack_o;},"unaccepted command cancel");need(!s.t.accepted_o&&!s.ar_count&&!s.requests,"unaccepted command had side effect");s.t.cmd_valid_i=0;s.stop();cases++;
 // Unsolicited and wrong-endpoint macro responses require external isolation.
 for(unsigned kind=0;kind<2;kind++){
  s.prepare();
  if(kind){s.cmd(s.descriptor(EXT,LOCAL,128,1));s.wait([&]{return s.np;},"wrong endpoint pending");s.allow_native=false;}
  s.inject_native=16;s.cycle();s.inject_native=0;need(s.t.protocol_fault_o,"native unsolicited/wrong endpoint not fatal");s.t.stop_i=1;
  for(unsigned i=0;i<16;i++){s.cycle();need(s.t.epoch_o==1&&!s.t.stop_ack_o,"native protocol fault reused epoch");}cases++;
 }
 unsigned tiles=0,copies=0;
 if(argc>2){std::ifstream f(argv[2]);need(bool(f),"image fixture missing");char op;unsigned compact=0,k=0,sequence=0;
  while(f>>op){
   if(op=='T'){
    unsigned commands,length;f>>compact>>k>>commands>>length;s.reset();s.ext.clear();
    for(unsigned j=0;j<length;j++){unsigned value;f>>value;s.ext[EXT+j]=value;}
    s.config();s.start(commands,compact);sequence=0;tiles++;
   }else if(op=='D'){
    uint64_t src,dst;unsigned length;f>>src>>dst>>length;s.cmd(s.descriptor(src,dst,length,++sequence));s.cq_done(0,sequence);copies++;
   }else if(op=='P'||op=='C'){
    unsigned bank,length;f>>bank>>length;
    for(unsigned j=0;j<length;j++){unsigned value;f>>value;need(s.mem.at(bank).at(j)==value,"image physical bytes/guard mismatch");
     if(op=='C'&&j%4==0){unsigned word=0;for(unsigned b=0;b<4;b++)word|=unsigned(s.mem[bank][j+b])<<(8*b);need(s.word(false,bank,j/4)==word,"image consumer data mismatch");}
    }
   }else if(op=='X'){
    if(compact){
     s.wait([&]{return s.t.decoder_active_o;},"image decoder active");s.t.decoder_halted_i=0;
     const unsigned lut[16]={0,48,56,60,64,68,72,76,128,176,184,188,192,196,200,204};
     for(unsigned bank=0;bank<4;bank++)for(int off=int(k*2)-4;off>=0;off-=4){unsigned packed=s.word(true,bank,off/4);unsigned lo=0,hi=0;
      for(unsigned b=0;b<4;b++){lo|=lut[(packed>>(4*b))&15]<<(8*b);hi|=lut[(packed>>(4*(b+4)))&15]<<(8*b);}
      s.word(true,bank,(off*2)/4,true,lo);s.word(true,bank,(off*2+4)/4,true,hi);
     }
     s.t.decoder_done_valid_i=1;s.wait([&]{return s.t.decoder_done_ready_o;},"image decoder done");s.cycle();s.t.decoder_done_valid_i=0;s.t.decoder_halted_i=1;
    }
    s.consume();
   }else if(op=='E'){
    s.t.consumer_done_valid_i=1;s.wait([&]{return s.t.consumer_done_ready_o;},"image consumer release");s.cycle();s.t.consumer_done_valid_i=0;need(s.t.lease_state_o==0,"image lease not freed");
   }else throw std::runtime_error("unknown image fixture");
   need(bool(f),"truncated image fixture");
  }need(f.eof()&&tiles==12,"image fixture coverage");
 }
 std::cout<<"PASS controller images seed="<<seed<<" tiles="<<tiles<<" descriptors="<<copies<<" CQ/decoder-native/consumer-native/guards\n";
 std::cout<<"PASS controller seed="<<seed<<" cases="<<cases<<"\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL controller "<<e.what()<<"\n";return 1;}}
