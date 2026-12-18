#include "Vddr5_cpu_fixture.h"
#include "verilated.h"
#include <array>
#include <algorithm>
#include <vector>
#include <map>
#include <cstdio>
#include <cstdlib>
#include <stdexcept>
#include <cstdint>
#include <memory>
static std::unique_ptr<VerilatedContext> context;
static std::unique_ptr<Vddr5_cpu_fixture> dut;
#define d (*dut)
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
static unsigned cq_count=0,irq_edges=0;static bool irq_previous=false;
static void monitorWarm();
static void cycle(){d.eval();monitorWarm();cq_count+=d.cq_valid&&d.cq_ready;irq_edges+=d.irq_o&&!irq_previous;irq_previous=d.irq_o;monitorBackend();for(int i=0;i<64;i++)tick();}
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
#include <functional>
#include <fstream>
#include <iterator>
#include <cstring>
static bool verbose=false;
#define CHECK(c, ...) require(c,"DM abstract access")
static int jt(int tms, int tdi) {
  d.jtag_tms_i = tms; d.jtag_tdi_i = tdi; d.jtag_tck_i = 0;
  cycle(); cycle();
  int tdo = d.jtag_tdo_o;
  d.jtag_tck_i = 1;
  cycle(); cycle();
  d.jtag_tck_i = 0;
  return tdo;
}
static void tap_reset() { for (int i = 0; i < 6; i++) jt(1, 0); jt(0, 0); }       // Test-Logic-Reset, then Run-Test/Idle
static void shift_ir(unsigned v) {
  jt(1, 0); jt(1, 0); jt(0, 0); jt(0, 0);
  for (int i = 0; i < 5; i++) jt(i == 4, (v >> i) & 1);
  jt(1, 0); jt(0, 0);
}
static uint64_t shift_dr(uint64_t v, int n) {
  uint64_t out = 0;
  jt(1, 0); jt(0, 0); jt(0, 0);
  for (int i = 0; i < n; i++) out |= (uint64_t)jt(i == n - 1, (v >> i) & 1) << i;
  jt(1, 0); jt(0, 0);
  return out;
}
static void idle(int n) { for (int i = 0; i < n; i++) jt(0, 0); }
// DMI access: 7-bit address, 32-bit data, 2-bit op (1 read, 2 write); the result of a request comes with the next scan
static bool dmi(int op, unsigned addr, uint32_t data, uint32_t* rd) {
  for (int attempt = 0; attempt < 4; attempt++) {
    shift_ir(0x11);
    shift_dr(((uint64_t)addr << 34) | ((uint64_t)data << 2) | op, 41);
    idle(10 + 40 * attempt);
    uint64_t r = shift_dr(0, 41);
    int st = r & 3;
    if (st == 0) { if (rd) *rd = (uint32_t)(r >> 2); return true; }
    if (st == 3) { shift_ir(0x10); shift_dr(1u << 16, 32); continue; }           // busy: dmireset and retry with more idle cycles
    return false;
  }
  return false;
}
static uint32_t rd(unsigned a) { uint32_t v = 0; if (!dmi(1, a, 0, &v)) { throw std::runtime_error("DMI transaction failed"); printf("FAIL: DMI read 0x%02x\n", a); } return v; }
static void wr(unsigned a, uint32_t v) { if (!dmi(2, a, v, nullptr)) { throw std::runtime_error("DMI transaction failed"); printf("FAIL: DMI write 0x%02x\n", a); } }

enum { DMCONTROL = 0x10, DMSTATUS = 0x11, ABSTRACTCS = 0x16, COMMAND = 0x17, DATA0 = 0x04 };
static bool wait_status(uint32_t mask, uint32_t want, int max_polls) {
  for (int i = 0; i < max_polls; i++) if ((rd(DMSTATUS) & mask) == want) return true;
  return false;
}
// abstract "access register": regno 0x1000+n = x(n), 0x7b0 dcsr, 0x7b1 dpc
static uint32_t reg_read(unsigned regno) {
  wr(COMMAND, 0x00220000u | regno);
  for (int i = 0; i < 50; i++) { uint32_t cs = rd(ABSTRACTCS); if (!(cs & 0x1000)) { CHECK(((cs >> 8) & 7) == 0, "abstract read 0x%x cmderr=%u", regno, (cs >> 8) & 7); break; } }
  return rd(DATA0);
}
static void reg_write(unsigned regno, uint32_t v) {
  wr(DATA0, v);
  wr(COMMAND, 0x00230000u | regno);                                             // transfer + write
  for (int i = 0; i < 50; i++) { uint32_t cs = rd(ABSTRACTCS); if (!(cs & 0x1000)) { CHECK(((cs >> 8) & 7) == 0, "abstract write 0x%x cmderr=%u", regno, (cs >> 8) & 7); break; } }
}


static unsigned warm_checks=0;
static void monitorWarm(){
 static bool aw=false,ar=false,busy=false;static uint64_t aa=0,ra=0;static uint32_t epoch=0,count=0;
 if(d.sys_rst){aw=ar=busy=false;return;}
 if(aw)require(d.probe_host_aw_valid&&d.probe_host_aw_addr==aa,"CPU AW withdrawn across warm reset");
 if(ar)require(d.probe_host_ar_valid&&d.probe_host_ar_addr==ra,"CPU AR withdrawn across warm reset");
 aw=d.probe_host_aw_valid&&!d.probe_host_aw_ready;ar=d.probe_host_ar_valid&&!d.probe_host_ar_ready;
 aa=d.probe_host_aw_addr;ra=d.probe_host_ar_addr;
 if(d.warm_reset_busy_o&&!busy){epoch=d.observe_epoch_o;count=d.warm_reset_count_o;}
 busy=d.warm_reset_busy_o;
 if(d.warm_reset_ack_o){
  require(d.probe_cpu_held&&d.probe_bridge_quiet&&d.probe_fabric_quiet&&d.probe_sram_quiet&&d.probe_r0_quiet&&!d.observe_dma_owned_o,"ACK before drain");
  require(d.observe_epoch_o==epoch+1&&d.warm_reset_count_o==count+1,"warm reset epoch/count lineage");
  require(!d.cq_valid&&!d.irq_o,"stale CQ/IRQ at reset ACK");
  require(d.probe_desc_magic==0&&d.fw_done_o==0&&d.fw_progress_o==0,"control staging not cleared");++warm_checks;
 }
 require(!d.observe_protocol_fault_o&&!d.observe_fabric_fault_o&&!d.observe_sram_fault_o,"warm reset fabric fault");
}
static unsigned sramByte(unsigned off){d.sram_peek_bank=0;d.sram_peek_word=off/4;d.eval();return (d.sram_peek_data>>(8*(off%4)))&255;}
static unsigned dramByte(unsigned off){d.peek_bank=(off>>10)&31;d.peek_addr=((off>>15)<<10)|(off&1023);d.eval();return d.peek_data;}
static unsigned pattern(unsigned base,unsigned i){return ((base+i/4)>>(8*(i%4)))&255;}
static unsigned byte_checks=0;
static void checkRanges(unsigned sramPrefix,unsigned ddrPrefix){
 for(unsigned i=0;i<512;i++){
  require(sramByte(i)==pattern(i<sramPrefix?0x12340000:0xa5a50000,i),"cancelled SRAM prefix mismatch");
  require(dramByte(4096+i)==pattern(i<ddrPrefix?0x12340000:0xbeef0000,i),"cancelled DDR prefix mismatch");byte_checks+=2;
 }
}
static void waitUntil(const std::function<bool()>&condition,unsigned limit,const char*msg,bool randomReady=false){
 for(unsigned n=0;n<limit;n++){d.eval();if(condition())return;if(randomReady)d.mem_ready=random64()%8!=0;cycle();}throw std::runtime_error(msg);
}
static unsigned runCase(const std::string&name,const std::vector<unsigned char>&img){
 dut.reset();dut=std::make_unique<Vddr5_cpu_fixture>(context.get());ticks=0;cq_count=irq_edges=0;irq_previous=false;
 d.fetch_enable_i=0;d.dm_rst_ni=0;d.jtag_trst_ni=0;d.boot_load_i=0;d.mem_ready=0;d.allow_b=1;d.allow_r=1;d.warm_reset_req_i=0;
 initialize();d.dm_rst_ni=1;d.jtag_trst_ni=1;
 for(unsigned a=0;a<img.size();a+=4){uint32_t word=0;for(unsigned b=0;b<4&&a+b<img.size();b++)word|=uint32_t(img[a+b])<<(8*b);
 d.boot_word_i=a/4;d.boot_data_i=word;d.boot_load_i=1;cycle();}d.boot_load_i=0;d.fetch_enable_i=1;
 waitUntil([]{return d.fw_progress_o==1;},10000,"boot before ready");
 tap_reset();shift_ir(1);require(uint32_t(shift_dr(0,32))==0xdb3,"JTAG IDCODE");wr(DMCONTROL,1);
 bool baseline=name=="baseline",dm=name=="dm_read",combined=name=="combined",pulse=name=="pulse";
 unsigned oldEpoch=d.observe_epoch_o;
 if(!baseline){
  if(name!="idle"){
   d.mem_ready=1;
   if(name=="cpu_b")d.allow_b=0;
   if(name=="read_r"||dm||combined||pulse)d.allow_r=0;
   if(name=="cpu_aw"){
    waitUntil([]{return d.probe_host_aw_valid;},100000,"CPU AW not offered",true);d.mem_ready=0;d.eval();
   }else if(name=="cpu_b"){
    waitUntil([]{return d.probe_ddr_b_pending;},100000,"CPU B not pending");
   }else if(name=="cpu_ar"){
    waitUntil([]{return d.probe_host_ar_valid;},100000,"CPU AR not offered",true);d.mem_ready=0;d.eval();
   }else if(name=="pending_cmd"){
    waitUntil([]{return d.probe_cmd_valid;},100000,"descriptor not pending",true);d.mem_ready=0;d.eval();require(!d.observe_dma_owned_o,"pending command already admitted");
   }else if(name=="read_ar"){
    waitUntil([]{return d.observe_dma_owned_o;},100000,"DMA not admitted",true);d.mem_ready=0;
    waitUntil([]{return d.probe_dma_ar_valid&&!d.probe_dma_ar_ready;},10000,"DMA AR not stalled");
   }else if(name=="read_r"||dm||combined||pulse){
    waitUntil([]{return d.probe_ddr_r_pending;},100000,"DMA R not pending",true);
   }else if(name=="sram_w"){
    waitUntil([]{return d.observe_dma_sram_writes_o==1;},100000,"SRAM AW not accepted",true);
   }else if(name=="ddr_b"){
    waitUntil([]{return d.observe_dma_ddr_writes_o==1;},100000,"DMA DDR AW not accepted",true);d.allow_b=0;
    waitUntil([]{return d.probe_ddr_b_pending;},10000,"DMA B not pending");
   }else if(name=="cq"){
    waitUntil([]{return d.cq_valid;},100000,"CQ not held",true);
   }else throw std::runtime_error("unknown test case");
  }
  oldEpoch=d.observe_epoch_o;
  if(dm)wr(DMCONTROL,3);else{d.warm_reset_req_i=1;cycle();if(combined)wr(DMCONTROL,3);}
  require(d.warm_reset_busy_o,"reset request not captured");
  if(pulse){d.warm_reset_req_i=0;cycle();require(d.warm_reset_busy_o,"pulse reset was lost");}
  bool stalled=name=="cpu_aw"||name=="cpu_b"||name=="cpu_ar"||name=="read_ar"||name=="read_r"||name=="ddr_b"||dm||combined||pulse;
  if(stalled)for(unsigned i=0;i<24;i++){cycle();require(!d.warm_reset_ack_o,"ACK before blocked obligation drained");}
  d.mem_ready=1;d.allow_b=1;d.allow_r=1;
  waitUntil([]{return d.warm_reset_ack_o;},10000,"warm reset completion missing");cycle();
  require(d.observe_epoch_o==oldEpoch+1&&d.warm_reset_count_o==1,"wrong reset epoch/count");
  require(d.warm_reset_cause_o==(combined?3U:dm?1U:2U),"reset cause mismatch");
  if(name=="cpu_aw"||name=="cpu_b")for(unsigned i=0;i<4;i++){require(dramByte(i)==pattern(0x12340000,i),"accepted CPU write lost");++byte_checks;}
  else if(name!="idle")checkRanges(name=="sram_w"?256:(name=="cq"||name=="ddr_b"||name=="cpu_ar")?512:0,name=="ddr_b"?256:name=="cpu_ar"?512:0);
  if(!pulse)for(unsigned i=0;i<17;i++){cycle();require(d.warm_reset_ack_o&&d.probe_cpu_held&&d.warm_reset_count_o==1,"held request repeated reset");}
  d.warm_reset_req_i=0;if(dm||combined)wr(DMCONTROL,1);
  waitUntil([]{return !d.warm_reset_busy_o;},10000,"CPU not released after reset");
 }
 d.mem_ready=1;
 waitUntil([&]{return d.fw_done_o!=0;},300000,"firmware did not finish",true);
 if(d.fw_done_o!=(0x600d0088U^(baseline?0U:1U))){printf("DETAIL case=%s FW=%08x progress=%u pc=%08x epoch=%u\n",name.c_str(),unsigned(d.fw_done_o),unsigned(d.fw_progress_o),unsigned(d.cpu_pc_o),unsigned(d.observe_epoch_o));throw std::runtime_error("reboot firmware completion");}
 require(d.observe_epoch_o==oldEpoch+(baseline?1U:2U),"postboot epoch lineage");require(!d.observe_dma_owned_o,"postboot DMA still owned");
 for(unsigned i=0;i<512;i++){require(dramByte(4096+i)==pattern(0x12340000,i),"reboot DDR byte mismatch");++byte_checks;}
 for(unsigned i=0;i<32;i++){require(sramByte(1024+i)==pattern(0x12340020,i),"reboot SRAM byte mismatch");++byte_checks;}
 wr(DMCONTROL,0x80000001);require(wait_status(1<<9,1<<9,100),"post-reset DM halt failed");uint32_t pc=reg_read(0x7b1);require(pc>=0x01000000&&pc<0x01004000,"post-reset DPC");
 wr(DMCONTROL,0x40000001);require(wait_status(1<<17,1<<17,100),"post-reset DM resume failed");wr(DMCONTROL,1);
 printf("CASE name=%s warm=%u cause=%u epoch=%u cq=%u irq=%u\n",name.c_str(),unsigned(d.warm_reset_count_o),unsigned(d.warm_reset_cause_o),unsigned(d.observe_epoch_o),cq_count,irq_edges);return baseline?0:1;
}
int main(int argc,char**argv){try{
 context=std::make_unique<VerilatedContext>();context->threads(1);context->commandArgs(argc,argv);require(argc>=2,"firmware missing");rng=argc>2?std::strtoull(argv[2],nullptr,0):1;uint64_t seed=rng;
 std::ifstream f(argv[1],std::ios::binary);std::vector<unsigned char> img((std::istreambuf_iterator<char>(f)),{});require(img.size()>128&&img.size()<=16384,"firmware size");
 std::vector<std::string> cases={"baseline","idle","pending_cmd","read_ar","read_r","sram_w","ddr_b","cq","cpu_aw","cpu_b","cpu_ar","dm_read","combined","pulse"};
 if(argc>3)cases={argv[3]};unsigned resets=0;for(auto&name:cases)resets+=runCase(name,img);
 printf("COUNTS seed=%lu cases=%zu warm_resets=%u byte_checks=%u ack_checks=%u\n",seed,cases.size(),resets,byte_checks,warm_checks);printf("PASS warm reset DDR5 CPU DMA joint\n");dut.reset();context.reset();return 0;
}catch(const std::exception&e){printf("FAIL RESET %s\n",e.what());dut.reset();context.reset();return 1;}}
