// E91: FP4 tile DDR -> (R0 DMA) -> SRAM banks -> (real r0_fp4_decoder inside the shell, same SRAM store)
// -> E4M3 tile -> (R0 DMA) -> DDR. C++ is only stimulus and an independent arithmetic oracle.
// The DMA test file is included unchanged (its main() is renamed) to reuse the real-DDR5 driver helpers.
#define main dma_main
#include "deepseek_ddr5_dma.cpp"
#undef main
#include <cmath>

// E2M1 -> E4M3 (bias 7) by arithmetic, not by the RTL table (same oracle as the E89 test).
static uint8_t e4m3(unsigned nib){
 static const double val[8]={0,0.5,1,1.5,2,3,4,6};
 double v=val[nib&7];uint8_t sign=(nib&8)?0x80:0;
 if(v==0)return sign;
 int e=(int)std::floor(std::log2(v));double mant=v/std::ldexp(1.0,e)-1.0;
 return sign|(uint8_t)(((e+7)<<3)|(unsigned)std::lround(mant*8));
}
static unsigned decodes=0,negatives=0,stopTests=0;
static uint64_t decReads=0,decWrites=0;
static uint64_t bankAddr(unsigned b){return SRAM+uint64_t(b==4?5:b)*65536;}
static void faults(const char*where){
 if(d.fabric_fault_o||d.sram_fault_o||d.protocol_fault_o){printf("DETAIL fault at %s\n",where);throw std::runtime_error("protocol fault during decode");}
}
static void loadTile(unsigned k,uint64_t ddrBase){
 for(unsigned b=0;b<4;b++)copy(ddrBase+uint64_t(b)*0x1000,bankAddr(b),4*(k+64));
 copy(ddrBase+0x4000,bankAddr(4),256);
}
// Expected SRAM image after an in-place decode of a k-element tile; derived from the oracle's packed bytes.
static void expectDecoded(unsigned k){
 for(unsigned b=0;b<4;b++){
  std::vector<uint32_t> pk(k/2);
  for(unsigned w=0;w<k/2;w++){uint32_t v=0;for(unsigned j=0;j<4;j++)v|=uint32_t(oracle.at(bankAddr(b)+4*w+j))<<(8*j);pk[w]=v;}
  for(unsigned w=0;w<k/2;w++)for(unsigned j=0;j<4;j++){
   oracle[bankAddr(b)+4*(2*w)+j]=e4m3((pk[w]>>(4*j))&15);
   oracle[bankAddr(b)+4*(2*w+1)+j]=e4m3((pk[w]>>(4*(j+4)))&15);
  }
 }
}
static void waitCycles(unsigned n){for(unsigned i=0;i<n;i++){cycle();faults("wait");}}
// One hand-over: DMA permit off, decoder permit on, start, wait done, hand back. The test owns the order (no lease yet).
static void decodeTile(unsigned k,uint32_t gen,bool allow,uint32_t startGen,bool expectError){
 require(d.fabric_quiet_o&&d.sram_quiet_o&&d.arb_quiet_o&&!d.dma_owned_o&&d.dec_halted_o,"hand-over: DMA/store/decoder not quiet");
 uint32_t r0=d.dec_native_reads_o,w0=d.dec_native_writes_o;
 d.dma_permit_i=0;d.decoder_allow_i=allow;d.arb_generation_i=gen;cycle();
 d.dec_k_i=k;d.dec_generation_i=startGen;d.dec_start_valid_i=1;d.dec_done_ready_i=0;d.eval();
 for(unsigned n=0;;n++){require(n<100,"decoder start ready timeout");if(d.dec_start_ready_o)break;cycle();}
 cycle();d.dec_start_valid_i=0;
 d.dec_generation_i=startGen^0x5a5a; // the live input must not leak into requests of the started tile
 for(unsigned n=0;!d.dec_done_valid_o;n++){require(n<40000,"decoder done timeout");cycle();faults("decode");
  require(!d.dec_halted_o,"decoder halted before done");}
 require(bool(d.dec_done_error_o)==expectError,"decoder done error flag");
 if(!expectError)require(d.dec_done_generation_o==startGen,"done generation");
 d.dec_done_ready_i=1;cycle();d.dec_done_ready_i=0;
 for(unsigned n=0;!d.dec_halted_o;n++){require(n<100,"decoder halted timeout");cycle();}
 d.decoder_allow_i=0;
 for(unsigned n=0;!(d.arb_quiet_o&&d.sram_quiet_o);n++){require(n<100,"store quiet timeout");cycle();}
 uint32_t dr=d.dec_native_reads_o-r0,dw=d.dec_native_writes_o-w0;
 if(expectError){
  require(dw==0,"rejected decode wrote SRAM");++negatives;
 }else{
  require(dr==4*(k/2)&&dw==4*k,"decoder native read/write counts");expectDecoded(k);++decodes;decReads+=dr;decWrites+=dw;
 }
 d.dma_permit_i=1;faults("handback");
}
static void verifyTile(unsigned k){
 for(unsigned b=0;b<4;b++)verifyRange(bankAddr(b),4*(k+64));
 verifyRange(bankAddr(4),256);checkStored();
}
// Soft reset in the middle of a decode: the store may not acknowledge stop before the decoder is halted.
static void stopDuringDecode(unsigned k){
 uint32_t gen=0x77;
 d.dma_permit_i=0;d.decoder_allow_i=1;d.arb_generation_i=gen;cycle();
 d.dec_k_i=k;d.dec_generation_i=gen;d.dec_start_valid_i=1;d.dec_done_ready_i=0;d.eval();
 for(unsigned n=0;;n++){require(n<100,"decoder start ready timeout");if(d.dec_start_ready_o)break;cycle();}
 cycle();d.dec_start_valid_i=0;
 for(unsigned n=0;n<300;n++){cycle();faults("pre-stop");}
 require(!d.dec_halted_o&&!d.dec_done_valid_o,"decode finished before the stop test");
 uint32_t old=d.epoch_o;require(d.reset_ready_o,"soft reset unavailable");
 d.soft_reset_i=1;cycle();d.soft_reset_i=0;
 // Contract of this shell (no lease yet): soft reset completes once the DMA side is quiet; the store stop ACK is not
 // a reset condition. The decoder gets the stop pulse and must halt by itself, never ACK before halted, no faults.
 unsigned haltedAt=0;bool halted=false;
 for(unsigned n=0;n<200;n++){
  cycle();faults("stop");
  if(d.sram_stop_ack_o)require(d.dec_halted_o,"stop ACK before decoder halted");
  require(!d.dec_done_valid_o,"aborted decode reported done");
  if(!halted&&d.dec_halted_o){halted=true;haltedAt=n;}
 }
 require(d.epoch_o==old+1&&!d.dma_owned_o,"reset epoch after decoder stop");
 require(halted,"decoder did not halt after soft reset");
 require(d.arb_quiet_o&&d.sram_quiet_o,"store not quiet after decoder stop");
 printf("INFO stop test: epoch %u->%u decoder halted %u cycles after the reset pulse\n",old,(unsigned)d.epoch_o,haltedAt);
 d.decoder_allow_i=0;d.dma_permit_i=1;tag=0;++resets;++stopTests;
}
int main(int argc,char**argv){
 Verilated::commandArgs(argc,argv);rng=argc>1?std::strtoull(argv[1],nullptr,0):1;uint64_t seed=rng;
 try{
  d.dma_permit_i=1;d.decoder_allow_i=0;d.arb_generation_i=0;d.dec_start_valid_i=0;d.dec_k_i=32;d.dec_generation_i=0;d.dec_done_ready_i=0;
  initialize();d.mem_ready=1;regions();
  initializeRegion(BASE,8192);                // completion() reads BASE while DMA owns the bus
  initializeRegion(BASE+0x2000,0x5000);       // FP4 tile source: 4 banks x 0x1000, scale at +0x4000
  for(unsigned b=0;b<4;b++)initializeRegion(bankAddr(b),8192);
  initializeRegion(bankAddr(4),256);checkStored();
  // 1) positive: whole path DDR -> SRAM -> decoder -> SRAM -> DDR, for several K.
  unsigned gen=0x101;
  for(unsigned k:{32U,96U,512U}){
   loadTile(k,BASE+0x2000);verifyTile(k);
   decodeTile(k,gen,true,gen,false);++gen;
   verifyTile(k);                                   // decoded image through host AXI read and direct peek
   for(unsigned b=0;b<4;b++)copy(bankAddr(b),BASE+0x10000+uint64_t(b)*0x1000,4*(k+64)); // decoded tile back to DDR
   checkStored();
  }
  // 2) negative hand-over: no change to SRAM on rejected decodes.
  loadTile(64,BASE+0x2000);verifyTile(64);
  decodeTile(64,0x201,false,0x201,true);verifyTile(64);   // decoder permit off
  decodeTile(64,0x202,true,0x203,true);verifyTile(64);    // generation mismatch
  decodeTile(48,0x204,true,0x204,true);verifyTile(64);    // K not a multiple of 32
  decodeTile(544,0x205,true,0x205,true);verifyTile(64);   // K > 512
  decodeTile(0,0x206,true,0x206,true);verifyTile(64);     // K == 0
  decodeTile(64,0x207,true,0x207,false);verifyTile(64);   // permit/generation right again: decodes normally
  // 3) soft reset while the decoder is busy, then reload and decode again.
  loadTile(512,BASE+0x2000);stopDuringDecode(512);
  loadTile(512,BASE+0x2000);verifyTile(512);decodeTile(512,0x301,true,0x301,false);verifyTile(512);
  // 4) the DMA path is untouched afterwards.
  copy(BASE+0x2003,bankAddr(1)+0x103,127);checkStored();
  start(descriptor(0,0,0,4));completion(0,0,0);
  require(!d.fabric_fault_o&&!d.sram_fault_o&&!d.protocol_fault_o,"final protocol fault");
  printf("COUNTS seed=%lu decodes=%u negatives=%u stoptests=%u jobs=%u resets=%u decreads=%lu decwrites=%lu stores=%u hostwrites=%u hostreads=%u\n",
         seed,decodes,negatives,stopTests,jobs,resets,decReads,decWrites,stores,writes,reads);
  puts("PASS R0 DDR5 decode joint");return 0;
 }catch(const std::exception&e){printf("FAIL DECODE %s\n",e.what());return 1;}
}
