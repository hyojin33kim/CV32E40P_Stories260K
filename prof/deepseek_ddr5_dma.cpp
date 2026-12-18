#include "Vddr5_dma_fixture.h"
#include "verilated.h"
#include <array>
#include <algorithm>
#include <vector>
#include <map>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <cstdint>
static Vddr5_dma_fixture d;
using Word=std::array<uint32_t,4>;
static constexpr uint64_t SRAM=0x400000000ULL;
static constexpr uint64_t BASE=0x100000000ULL, CAP=0x08000000ULL;
static uint64_t ticks=0,rng=1;
static unsigned writes=0,reads=0,rejects=0,stores=0,holdB=0,holdR=0,stallAW=0,stallAR=0,stallW=0;
static std::map<uint64_t,uint8_t> oracle;
static uint64_t random64(){rng^=rng<<13;rng^=rng>>7;rng^=rng<<17;return rng;}
static bool clk(unsigned p,unsigned phase=0){return ((ticks+p-phase)%p)<p/2;}
static void tick(){
 d.sys_clk=clk(64);d.sys2x_clk=clk(32);d.sys4x_clk=clk(16);d.sys4x_ddr_clk=clk(8);
 d.sys4x_180_clk=clk(16,8);d.sys4x_180_ddr_clk=clk(8);d.sys2x_90_clk=clk(32,4);
 d.sys4x_90_clk=clk(16,4);d.sys4x_90_ddr_clk=clk(8,4);d.sys8x_ddr_clk=clk(4);
 d.eval();++ticks;if(Verilated::gotFinish())throw std::runtime_error("DRAM model Finish");
}
static void monitorBackend();
static void cycle(){d.eval();monitorBackend();for(int i=0;i<64;i++)tick();}
static void reset(bool r){d.sys_rst=r;d.sys2x_rst=r;d.sys4x_rst=r;d.sys4x_ddr_rst=r;
 d.sys4x_180_rst=r;d.sys4x_180_ddr_rst=r;d.sys2x_90_rst=r;d.sys4x_90_rst=r;
 d.sys4x_90_ddr_rst=r;d.sys8x_ddr_rst=r;}
static void require(bool ok,const char*msg){if(!ok)throw std::runtime_error(msg);}
static Word getWord(const VlWide<4>&v){return {v[0],v[1],v[2],v[3]};}
static void monitorBackend(){
 static bool aw=false,w=false,ar=false;static Word wd{};
 static uint64_t aa=0,ra=0;static unsigned al=0,as=0,ai=0,rl=0,rs=0,ri=0,strb=0;static bool last=false;
 if(aw)require(d.tap_aw_valid&&d.tap_aw_addr==aa&&d.tap_aw_len==al&&d.tap_aw_size==as&&d.tap_aw_id==ai,"backend AW held changed");
 if(ar)require(d.tap_ar_valid&&d.tap_ar_addr==ra&&d.tap_ar_len==rl&&d.tap_ar_size==rs&&d.tap_ar_id==ri,"backend AR held changed");
 if(w)require(d.tap_w_valid&&getWord(d.tap_w_data)==wd&&d.tap_w_strb==strb&&bool(d.tap_w_last)==last,"backend W held changed");
 aw=d.tap_aw_valid&&!d.tap_aw_ready;w=d.tap_w_valid&&!d.tap_w_ready;ar=d.tap_ar_valid&&!d.tap_ar_ready;
 aa=d.tap_aw_addr;al=d.tap_aw_len;as=d.tap_aw_size;ai=d.tap_aw_id;
 ra=d.tap_ar_addr;rl=d.tap_ar_len;rs=d.tap_ar_size;ri=d.tap_ar_id;
 wd=getWord(d.tap_w_data);strb=d.tap_w_strb;last=d.tap_w_last;
}
static void setWord(VlWide<4>&v,const Word&w){for(int i=0;i<4;i++)v[i]=w[i];}
static uint8_t byte(const Word&w,unsigned b){return (w[b/4]>>(8*(b%4)))&255;}
static Word randomWord(){return {uint32_t(random64()),uint32_t(random64()),uint32_t(random64()),uint32_t(random64())};}
static void initialize(){
    d.cfg_phy_dq_dqs_ratio=8; d.cfg_dfii_control=32;
    reset(true); d.cfg_phy_rst=1;
    for(int i=0;i<32;i++) cycle();
    reset(false); d.cfg_phy_enable_fifos=1; d.cfg_phy_rst=0;
    // Actual DFII command-injector sequence: RESET low, CS low >= tINIT2,
    // then RESET high. DRAM MR/training remain pre-initialized in this fixture.
    d.cfg_init_phase_addr=15;
    d.cfg_init_command_storage=(1<<14)|31;
    d.cfg_init_store_continuous_cmd=1; cycle();
    d.cfg_init_store_continuous_cmd=0; cycle();
    d.cfg_init_issue_command=1; cycle();
    d.cfg_init_issue_command=0;
    for(int i=0;i<128;i++) cycle();
    d.cfg_phy_reset_release=1;
    for(int i=0;i<384;i++) cycle();
    d.cfg_dfii_control=40;
    for(int i=0;i<32;i++) cycle();
    d.cfg_init_command_storage=31;
    d.cfg_init_store_continuous_cmd=1; cycle();
    d.cfg_init_store_continuous_cmd=0; cycle();
    d.cfg_init_issue_command=1; cycle();
    d.cfg_init_issue_command=0;
    for(int i=0;i<32;i++) cycle();
    d.cfg_dfii_control=9;
    for(int i=0;i<128;i++) cycle();
    d.cfg_phy_dly_sel=3;
    d.cfg_phy_dly_sel=3;
    d.cfg_phy_ck_wdly_inc=1;cycle();d.cfg_phy_ck_wdly_inc=0;
    for(int i=0;i<32;i++)cycle();
}
struct Request {uint64_t addr;unsigned len=0,size=4,burst=1,id=0,lock=0;};
struct Beat{Word data;uint16_t strb;bool last;};
static unsigned laneMask(uint64_t addr,unsigned size){return ((1U<<(1U<<size))-1)<<(addr&15);}
static std::vector<Beat> payload(const Request&q,bool partial=false){
 std::vector<Beat> v;for(unsigned i=0;i<=q.len;i++){
  unsigned mask=q.size<=4?laneMask(q.addr+(uint64_t(i)<<q.size),q.size)&65535:65535;
  if(partial) mask&=unsigned(random64());
  v.push_back({randomWord(),uint16_t(mask),i==q.len});
 }return v;
}
static void write(const Request&q,const std::vector<Beat>&v,unsigned resp=0,unsigned order=0,unsigned admissionDelay=0){
 require(v.size()==q.len+1,"test write length");
 unsigned w=0;bool aw=false,offered=false,bseen=false;unsigned wait=0;unsigned hold=17;
 uint32_t ba=d.mon_aw_count,bw=d.mon_w_count;
 d.s_b_ready=0;d.s_aw_valid=0;d.s_w_valid=0;
 d.s_aw_addr=q.addr;d.s_aw_len=q.len;d.s_aw_size=q.size;d.s_aw_burst=q.burst;d.s_aw_id=q.id;d.s_aw_lock=q.lock;
 unsigned savedId=0,savedResp=0;
 for(unsigned n=0;n<50000;n++){
  d.mem_ready=n>=admissionDelay;
  if(!aw && (order!=1 || w==v.size())) d.s_aw_valid=1;
  if(w<v.size() && !offered && (order!=2 || aw) && (random64()%4)){
   offered=true;d.s_w_valid=1;setWord(d.s_w_data,v[w].data);d.s_w_strb=v[w].strb;d.s_w_last=v[w].last;
  }
  d.eval();
  bool ah=d.s_aw_valid&&d.s_aw_ready,wh=d.s_w_valid&&d.s_w_ready;
  stallAW+=d.s_aw_valid&&!d.s_aw_ready;stallW+=d.s_w_valid&&!d.s_w_ready;
  stallAR+=d.s_ar_valid&&!d.s_ar_ready;
  require(d.mon_reserved_reads<=4,"read credit overflow");
  if(bseen){require(d.s_b_valid,"BVALID withdrawn");require(d.s_b_id==savedId&&d.s_b_resp==savedResp,"held B changed");}
  if(d.s_b_valid){
   if(!bseen){savedId=d.s_b_id;savedResp=d.s_b_resp;bseen=true;}
   if(wait++<hold){++holdB;require(!d.s_aw_ready&&!d.s_ar_ready,"new address accepted during held B");}
   else d.s_b_ready=1;
  }
  bool bh=d.s_b_valid&&d.s_b_ready;cycle();
  if(ah){aw=true;d.s_aw_valid=0;d.s_aw_addr=~q.addr;d.s_aw_id=q.id^15;}
  if(wh){++w;offered=false;d.s_w_valid=0;}
  if(bh){
   d.s_b_ready=0;require(aw&&w==v.size(),"premature B");require(savedId==q.id,"B ID");
   if(savedResp!=resp){printf("DETAIL B addr=%016lx got=%u expected=%u\n",q.addr,savedResp,resp);throw std::runtime_error("B response");}
   if(q.addr>=BASE&&q.addr<BASE+CAP)require(d.mon_aw_count-ba==(resp==0?1U:0U),"rejected write forwarded AW");
   if(q.addr>=BASE&&q.addr<BASE+CAP)require(d.mon_w_count-bw==(resp==0?v.size():0U),"rejected write forwarded W");
   if(resp==0){for(unsigned i=0;i<v.size();i++)for(unsigned b=0;b<16;b++)if(v[i].strb&(1<<b))
    oracle[((q.addr+(uint64_t(i)<<q.size))&~15ULL)+b]=byte(v[i].data,b);}
   ++writes;if(resp)++rejects;return;
  }
 }
 throw std::runtime_error("AXI write timeout");
}
static void read(const Request&q,unsigned resp=0,unsigned admissionDelay=0){
 d.s_ar_addr=q.addr;d.s_ar_len=q.len;d.s_ar_size=q.size;d.s_ar_burst=q.burst;d.s_ar_id=q.id;d.s_ar_lock=q.lock;
 d.s_ar_valid=1;d.s_r_ready=0;bool ar=false,held=false;unsigned i=0,wait=0;
 Word previous{};unsigned previousResp=0,previousId=0;bool previousLast=false;uint32_t count=d.mon_ar_count;
 for(unsigned n=0;n<50000;n++){
  d.mem_ready=n>=admissionDelay;
  d.eval();bool ah=d.s_ar_valid&&d.s_ar_ready;stallAR+=d.s_ar_valid&&!d.s_ar_ready;
  require(d.mon_reserved_reads<=4,"read credit overflow");
  if(held){require(d.s_r_valid,"RVALID withdrawn");require(getWord(d.s_r_data)==previous&&d.s_r_resp==previousResp&&d.s_r_id==previousId&&bool(d.s_r_last)==previousLast,"held R changed");}
  if(d.s_r_valid){
   if(!held){previous=getWord(d.s_r_data);previousResp=d.s_r_resp;previousId=d.s_r_id;previousLast=d.s_r_last;held=true;wait=0;}
   d.s_r_ready=wait++>=((i%3)==0?40U:3U) && random64()%3;
   if(!d.s_r_ready)++holdR;
  }
  bool rh=d.s_r_valid&&d.s_r_ready;
  if(rh){
   require(d.s_r_id==q.id,"R ID");require(d.s_r_resp==resp,"R response");require(bool(d.s_r_last)==(i==q.len),"R last");
   Word got=getWord(d.s_r_data);
   if(resp)require(got==Word{},"error read data nonzero");
   else {uint64_t a=q.addr+(uint64_t(i)<<q.size);for(unsigned b=0;b<(1U<<q.size);b++){
    unsigned lane=(a&15)+b;auto expected=oracle.find(a+b);require(expected!=oracle.end(),"test uninitialized byte");
    if(byte(got,lane)!=expected->second){printf("DETAIL R addr=%016lx lane=%u got=%02x expected=%02x beat=%u\n",a,lane,byte(got,lane),expected->second,i);throw std::runtime_error("R data mismatch");}
   }}
  }
  cycle();if(ah){ar=true;d.s_ar_valid=0;d.s_ar_addr=~q.addr;d.s_ar_id=q.id^15;}
  if(rh){held=false;d.s_r_ready=0;if(i++==q.len){require(ar,"R before AR");if(q.addr>=BASE&&q.addr<BASE+CAP)require(d.mon_ar_count-count==(resp==0?1U:0U),"rejected read forwarded AR");++reads;if(resp)++rejects;return;}}
 }
 throw std::runtime_error("AXI read timeout");
}
static void checkStored(){
 for(int i=0;i<256;i++)cycle();
 for(auto entry:oracle){
  unsigned actual;
  if(entry.first>=BASE&&entry.first<BASE+CAP){uint64_t off=entry.first-BASE;
   d.peek_bank=(off>>10)&31;d.peek_addr=((off>>15)<<10)|(off&1023);d.eval();actual=d.peek_data;
  }else {uint64_t off=entry.first-SRAM;unsigned bank=off>>16;d.sram_peek_bank=bank==5?4:bank;
   d.sram_peek_word=(off&65535)>>2;d.eval();actual=(d.sram_peek_data>>(8*(off&3)))&255;}
  if(actual!=entry.second){printf("DETAIL STORE addr=%016lx got=%02x expected=%02x\n",entry.first,actual,entry.second);throw std::runtime_error("model stored byte mismatch");}++stores;

 }
}
static unsigned jobs=0,tag=0,errors=0,cqHolds=0,resets=0;
static void cfg(unsigned slot,uint64_t base,uint64_t n,bool rd,bool wr){
 d.cfg_slot_i=slot;d.cfg_base_i=base;d.cfg_size_i=n;d.cfg_read_i=rd;d.cfg_write_i=wr;d.cfg_valid_i=1;d.eval();
 for(unsigned i=0;i<1000;i++){if(d.cfg_ready_o){require(!d.cfg_error_o,"region config error");cycle();d.cfg_valid_i=0;return;}cycle();}
 throw std::runtime_error("region config timeout");
}
static void regions(){cfg(0,BASE,CAP,1,1);cfg(1,SRAM,0x60000,1,1);cfg(2,BASE+CAP,0x10000,1,1);}
static std::array<uint32_t,48> descriptor(uint64_t src,uint64_t dst,unsigned n,unsigned op=1){
 std::array<uint32_t,48> v{};v[0]=0x31415344;v[1]=(op<<16)|1;v[2]=d.epoch_o;v[3]=++tag;
 if(op==1){v[6]=src;v[7]=src>>32;v[14]=dst;v[15]=dst>>32;v[34]=n;}
 return v;
}
static void start(const std::array<uint32_t,48>&v){
 for(unsigned i=0;i<48;i++)d.cmd_data_i[i]=v[i];d.cmd_valid_i=1;d.eval();
 for(unsigned i=0;i<10000;i++){
  if(d.cmd_ready_o){cycle();d.cmd_valid_i=0;for(unsigned j=0;j<48;j++)d.cmd_data_i[j]=random64();return;}cycle();
 }
 throw std::runtime_error("command admission timeout");
}
static void resetR0(bool queuedHost=false){
 uint32_t old=d.epoch_o;require(d.reset_ready_o,"soft reset unavailable");d.soft_reset_i=1;cycle();d.soft_reset_i=0;
 for(unsigned n=0;n<20000;n++){cycle();require(!d.fabric_fault_o&&!d.sram_fault_o&&!d.protocol_fault_o,"reset protocol fault");
  if(d.epoch_o!=old&&!d.dma_owned_o&&(queuedHost||d.cmd_ready_o)){require(d.epoch_o==old+1&&!d.cpl_valid_o,"reset lineage");tag=0;++resets;return;}}
 throw std::runtime_error("soft reset/drain timeout");
}
static void completion(unsigned status,unsigned bytes,unsigned detail,bool denyAfterWrite=false,uint32_t priorWrites=0){
 d.cpl_ready_i=0;
 for(unsigned i=0;i<100000&&!d.cpl_valid_o;i++){
  if(denyAfterWrite&&d.dma_sram_writes_o>priorWrites)d.dma_permit_i=0;
  cycle();require(!d.fabric_fault_o&&!d.sram_fault_o&&!d.protocol_fault_o,"DMA protocol fault");
 }
 require(d.cpl_valid_o,"completion timeout");
 if(d.cpl_data_o[2]!=status||d.cpl_data_o[4]!=bytes){printf("DETAIL CQ status=%u bytes=%u expected=%u/%u\n",d.cpl_data_o[2],d.cpl_data_o[4],status,bytes);throw std::runtime_error("CQ status/bytes");}
 require(d.cpl_data_o[0]==d.epoch_o&&d.cpl_data_o[1]==tag&&d.cpl_data_o[3]==(status==0)&&d.cpl_data_o[5]==0&&d.cpl_data_o[8]==detail,"CQ lineage/detail");
 require(d.fabric_quiet_o&&d.sram_quiet_o,"CQ before fabric/store drain");
 // Offer a real host read while DMA still owns the bus; keep it until accepted.
 d.s_ar_addr=BASE;d.s_ar_len=0;d.s_ar_size=4;d.s_ar_burst=1;d.s_ar_id=0;d.s_ar_lock=0;d.s_ar_valid=1;
 std::array<uint32_t,16> saved{};for(unsigned i=0;i<16;i++)saved[i]=d.cpl_data_o[i];
 for(unsigned hold=0;hold<17;hold++){
  cycle();require(d.cpl_valid_o&&!d.cmd_ready_o&&!d.cfg_ready_o&&d.dma_owned_o,"CQ hold or ownership");
  require(!d.s_aw_ready&&!d.s_ar_ready&&!d.s_w_ready,"host admitted during DMA ownership");
  for(unsigned i=0;i<16;i++)require(d.cpl_data_o[i]==saved[i],"CQ held payload changed");++cqHolds;
 }
 d.cpl_ready_i=1;cycle();d.cpl_ready_i=0;++jobs;
 if(status){++errors;resetR0(true);}
 // The still-valid request is consumed only after retirement/reset releases DMA.
 read(Request{BASE,0,4,1,0});
 for(unsigned i=0;i<100&&!d.cmd_ready_o;i++)cycle();
 require(!d.dma_owned_o&&d.cmd_ready_o,"ownership did not retire");
 d.dma_permit_i=1;
}
static void expectCopy(uint64_t src,uint64_t dst,unsigned n){
 std::vector<uint8_t> bytes;for(unsigned i=0;i<n;i++){auto p=oracle.find(src+i);require(p!=oracle.end(),"copy oracle source");bytes.push_back(p->second);}
 for(unsigned i=0;i<n;i++)oracle[dst+i]=bytes[i];
}
static bool knownWord(uint64_t a){for(unsigned b=0;b<16;b++)if(!oracle.count(a+b))return false;return true;}
static void verifyRange(uint64_t a,unsigned n){
 uint64_t first=(a&~15ULL)-16,finish=((a+n+15)&~15ULL)+16;
 while(first<finish){if(!knownWord(first)){first+=16;continue;}
  unsigned beats=1;while(beats<16 && first+beats*16<finish && ((first&4095)+beats*16)<4096 && knownWord(first+beats*16))++beats;
  read(Request{first,beats-1,4,1,0});first+=beats*16;}
}
static void copy(uint64_t src,uint64_t dst,unsigned n){
 auto v=descriptor(src,dst,n);expectCopy(src,dst,n);start(v);completion(0,n,0);verifyRange(dst,n);
}
static void initializeRegion(uint64_t a,unsigned n){
 for(unsigned i=0;i<n;){unsigned beats=std::min<unsigned>(16,(n-i)/16);Request q{a+i,beats-1,4,1,0};write(q,payload(q),0,2);i+=beats*16;}
}
int main(int argc,char**argv){
 Verilated::commandArgs(argc,argv);rng=argc>1?std::strtoull(argv[1],nullptr,0):1;uint64_t seed=rng;
 try{
  d.dma_permit_i=1;initialize();d.mem_ready=1;regions();
  initializeRegion(BASE,8192);initializeRegion(BASE+0x10000,8192);
  initializeRegion(BASE+CAP-256,256);
  for(unsigned b=0;b<4;b++)initializeRegion(SRAM+uint64_t(b)*65536,8192);
  initializeRegion(SRAM+5*65536,256);checkStored();
  copy(BASE+0x301,SRAM+0x305,127);checkStored();
  copy(SRAM+0x305,BASE+0x10307,127);checkStored();
  for(unsigned align=0;align<16;align++)for(unsigned n:{1U,3U,16U,31U,127U,256U,257U,512U}){
   uint64_t local=SRAM+(align%4)*65536+0x300+(15-align);
   copy(BASE+0x300+align,local,n);
   copy(local,BASE+0x10300+((align*7)&15),n);
  }
  copy(BASE+0xfec,SRAM+0xfdf,512);
  copy(SRAM+0xfdf,BASE+0x10fed,512);
  copy(BASE+CAP-1,SRAM+3*65536+8191,1);
  copy(BASE+0x100,SRAM+5*65536,256);
  copy(SRAM+5*65536+255,BASE+CAP-1,1);
  checkStored();
  // GATHER index traffic and ZERO rows also use the real transport.
  Request index{BASE+0x1800};std::vector<Beat> table={{{0xffffffffU,1,0,0xffffffffU},65535,true}};
  write(index,table);
  auto gather=descriptor(0,0,0,2);gather[5]=1;
  uint64_t source=BASE+0x200,dest=SRAM+65536+0x1400,indices=BASE+0x1800;
  gather[6]=source;gather[7]=source>>32;gather[14]=dest;gather[15]=dest>>32;
  gather[18]=indices;gather[19]=indices>>32;gather[24]=32;gather[26]=32;gather[27]=4;gather[28]=2;gather[29]=16;
  for(unsigned row=0;row<4;row++)for(unsigned b=0;b<16;b++)oracle[dest+row*32+b]=(row==0||row==3)?0:oracle.at(source+(row==1?32:0)+b);
  start(gather);completion(0,64,0);verifyRange(dest,112);checkStored();
  uint32_t ddrr=d.dma_ddr_reads_o,ddrw=d.dma_ddr_writes_o,sr=d.dma_sram_reads_o,sw=d.dma_sram_writes_o;
  start(descriptor(0,0,0,4));completion(0,0,0);
  require(d.dma_ddr_reads_o==ddrr&&d.dma_ddr_writes_o==ddrw&&d.dma_sram_reads_o==sr&&d.dma_sram_writes_o==sw,"FENCE issued memory traffic");
  // Region accepts this address; the physical DDR guard must return DECERR.
  sw=d.dma_sram_writes_o;uint32_t forwarded=d.mon_ar_count;
  start(descriptor(BASE+CAP,SRAM+0x1800,16));completion(2,0,8);
  require(d.dma_sram_writes_o==sw&&d.mon_ar_count==forwarded+1,"DDR read error forwarded or caused destination write (one host read expected)");checkStored();
  start(descriptor(BASE+0x200,SRAM+4*65536,16));completion(2,0,8);checkStored();
  d.dma_permit_i=0;start(descriptor(BASE+0x200,SRAM+0x1800,32));completion(2,0,8);checkStored();
  // Permission snapshot finishes an accepted burst, then denies the next segment.
  sw=d.dma_sram_writes_o;expectCopy(BASE+0x400,SRAM+0x800,256);
  start(descriptor(BASE+0x400,SRAM+0x800,512));completion(2,256,8,true,sw);checkStored();
  // Bad index must be rejected before any destination row is written.
  table[0].data={2,0,0,0};write(index,table);sw=d.dma_sram_writes_o;
  gather[2]=d.epoch_o;gather[3]=++tag;start(gather);completion(1,0,6);
  require(d.dma_sram_writes_o==sw,"invalid GATHER index wrote destination");checkStored();
  // An offered AR under backpressure remains an obligation across soft reset.
  uint32_t old=d.epoch_o;sw=d.dma_sram_writes_o;
  start(descriptor(BASE+0x200,SRAM+0x1800,256));d.mem_ready=0;
  for(unsigned n=0;n<500&&!d.dma_owned_o;n++)cycle();
  for(unsigned n=0;n<50;n++)cycle();
  require(!d.fabric_quiet_o,"reset test did not hold offered AXI");
  d.soft_reset_i=1;cycle();d.soft_reset_i=0;
  for(unsigned n=0;n<20;n++){cycle();require(d.epoch_o==old&&d.quiesce_o&&!d.quiesce_ack_o,"early reset/drain ACK");}
  d.mem_ready=1;
  for(unsigned n=0;n<20000&&(d.epoch_o==old||d.dma_owned_o);n++)cycle();
  require(d.epoch_o==old+1&&!d.dma_owned_o&&!d.cpl_valid_o&&d.dma_sram_writes_o==sw,"read drain/reset lineage");tag=0;++resets;checkStored();
  // Accepted SRAM writes finish before reset/epoch reuse, with no second segment.
  old=d.epoch_o;sw=d.dma_sram_writes_o;start(descriptor(BASE+0x400,SRAM+0x1000,512));
  for(unsigned n=0;n<20000&&d.dma_sram_writes_o==sw;n++)cycle();
  require(d.dma_sram_writes_o==sw+1,"no accepted SRAM write for reset test");
  d.soft_reset_i=1;cycle();d.soft_reset_i=0;
  for(unsigned n=0;n<20;n++){cycle();require(d.epoch_o==old&&!d.quiesce_ack_o&&!d.sram_stop_ack_o,"SRAM early drain ACK");}
  bool storeAck=false;
  for(unsigned n=0;n<20000&&(d.epoch_o==old||d.dma_owned_o);n++){cycle();storeAck|=d.sram_stop_ack_o;}
  require(d.epoch_o==old+1&&!d.dma_owned_o&&!d.cpl_valid_o&&storeAck&&d.dma_sram_writes_o==sw+1,"write drain/reset lineage");
  expectCopy(BASE+0x400,SRAM+0x1000,256);tag=0;++resets;checkStored();
  start(descriptor(0,0,0,4));completion(0,0,0);
  require(d.dma_ddr_reads_o>0&&d.dma_ddr_writes_o>0&&d.dma_sram_reads_o>0&&d.dma_sram_writes_o>0,"missing physical DMA path");
  require(!d.fabric_fault_o&&!d.sram_fault_o&&!d.protocol_fault_o,"final protocol fault");
  printf("COUNTS seed=%lu jobs=%u errors=%u resets=%u cqholds=%u hostwrites=%u hostreads=%u stores=%u dma_ddrr=%u dma_ddrw=%u dma_sramr=%u dma_sramw=%u\n",seed,jobs,errors,resets,cqHolds,writes,reads,stores,unsigned(d.dma_ddr_reads_o),unsigned(d.dma_ddr_writes_o),unsigned(d.dma_sram_reads_o),unsigned(d.dma_sram_writes_o));
  puts("PASS R0 DMA DDR5 SRAM joint");return 0;
 }catch(const std::exception&e){printf("FAIL DMA %s\n",e.what());return 1;}
}
