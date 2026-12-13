#include "Vr1_consumer_top.h"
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
 Vr1_consumer_top t;unsigned rng,cycles=0,requests=0,replies=0,ar_count=0,r_count=0;
 std::array<std::vector<uint8_t>,5> mem;std::map<uint64_t,uint8_t> ext;
 bool np=false,ncommit=false,nwrite=false,nerror=false,allow_native=true,allow_ar=true,allow_r=true;
 unsigned nb=0,nword=0,nbe=0,ndata=0,ndelay=0;int error_at=-1,read_error_at=-1;unsigned inject_native=0;
 bool reading=false,rvalid=false;uint64_t ra=0;unsigned rsize=0,rlen=0,ri=0,rdelay=0;
 bool cqheld=false;unsigned decode_reads=0,decode_writes=0;std::array<uint32_t,16> cq{};
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192,0xa5);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 bool force_start_ready=false,inject_math_result=false,mock_active=false,mvalid=false,allow_start=true,allow_op=true,allow_result=true,allow_halt=true;
 unsigned stop_acks=0,md=0,ops=0,creads=0,jobs=0,rows=1,kvalid=32,ntotal=32,offset=0,mstart=0,mtotal=1,next_tag=1;
 bool final_tile=true,check_payload=true;
 std::array<unsigned,12> expected_job{};
 std::array<unsigned,16> expected_seed{},answer{};
 std::array<unsigned,16> bfanswer{};
 std::array<uint8_t,512> xvalues{};std::array<uint8_t,16> savalues{};
 bool hs_start=false,hs_op=false,hs_res=false,stopping=false,rheld=false,opheld=false,startheld=false;
 std::array<unsigned,36> rh{};
 std::array<unsigned,9> oh{};
 std::array<unsigned,28> sh{};
 unsigned reset_epoch=1;
 std::array<unsigned,9> opdata(){return {t.math_k_o,t.math_bank_o,t.math_mask_o,t.math_weight_o,t.math_wscale_o,t.math_x_o,t.math_xscale_o,t.math_first32_o|(t.math_last32_o<<1),t.math_last_o};}
 std::array<unsigned,36> resultdata(){std::array<unsigned,36>a{};for(unsigned j=0;j<12;j++)a[j]=t.result_job_o[j];for(unsigned j=0;j<16;j++)a[12+j]=t.result_partial_o[j];for(unsigned j=0;j<8;j++)a[28+j]=t.result_bf16_o[j];return a;}
 std::array<unsigned,28> startdata(){std::array<unsigned,28>a{};for(unsigned j=0;j<12;j++)a[j]=t.math_job_o[j];for(unsigned j=0;j<16;j++)a[12+j]=t.math_partial_o[j];return a;}
 void reset_math(){
  force_start_ready=inject_math_result=mock_active=mvalid=rheld=opheld=startheld=false;allow_start=allow_op=allow_result=allow_halt=true;stop_acks=md=ops=creads=jobs=0;next_tag=1;check_payload=true;
  t.job_valid_i=t.result_ready_i=t.result_discard_i=t.math_result_valid_i=t.math_fault_i=0;t.math_halted_i=1;
  t.math_start_ready_i=t.math_op_ready_i=0;for(unsigned j=0;j<16;j++)t.partial_i[j]=0;
  expected_seed.fill(0);reset_epoch=1;
 }
 void math_drive(){
  t.math_start_ready_i=allow_start&&(force_start_ready||random()%3);t.math_op_ready_i=allow_op&&random()%3;
  t.math_halted_i=allow_halt&&!mock_active&&!mvalid;
  if(mock_active&&ops==kvalid*((rows+3)/4)&&!mvalid){if(md)md--;else if(allow_result)mvalid=true;}
  t.math_result_valid_i=mvalid||inject_math_result;
  for(unsigned j=0;j<16;j++)t.math_result_partial_i[j]=answer[j];
  for(unsigned j=0;j<8;j++)t.math_result_bf16_i[j]=bfanswer[2*j]|(bfanswer[2*j+1]<<16);
 }
 void math_capture(){
  if(!t.consumer_protocol_fault_o){
   if(rheld)need(t.result_valid_o&&resultdata()==rh,"result hold");
   if(opheld)need(t.math_op_valid_o&&opdata()==oh,"math operand hold");
   if(startheld)need(t.math_start_valid_o&&startdata()==sh,"math start hold");
  }
  rheld=t.result_valid_o&&!t.result_ready_i;rh=resultdata();
  opheld=t.math_op_valid_o&&!t.math_op_ready_i;oh=opdata();
  startheld=t.math_start_valid_o&&!t.math_start_ready_i;sh=startdata();
  if(t.result_valid_o&&!t.result_ready_i&&!t.math_stop_o)need(t.consumer_active_o&&t.consumer_state_o==9,"result lease released");
  if(t.stop_ack_o)stop_acks++;
  hs_start=t.math_start_valid_o&&t.math_start_ready_i;hs_op=t.math_op_valid_o&&t.math_op_ready_i;hs_res=t.math_result_valid_i&&t.math_result_ready_o;stopping=t.math_stop_o;
  if(hs_start){need(!mock_active,"multiple math starts");if(check_payload){for(unsigned j=0;j<12;j++)need(t.math_job_o[j]==expected_job[j],"job snapshot");for(unsigned j=0;j<16;j++)need(t.math_partial_o[j]==expected_seed[j],"partial seed snapshot");}}
  if(hs_op&&!stopping&&check_payload){
   unsigned banks=(rows+3)/4,j=ops/banks,b=ops%banks,mask=(1U<<std::min(4U,rows-b*4))-1;
   need(t.math_k_o==j&&t.math_bank_o==b&&t.math_mask_o==mask,"math lane/sequence");unsigned w=0,sc=0;
   for(unsigned lane=0;lane<4;lane++){w|=unsigned(mem[b][j*4+lane])<<(lane*8);if(mask>>lane&1)sc|=unsigned(mem[4][(b*4+lane)*16+j/32])<<(lane*8);}
   need(t.math_weight_o==w&&t.math_wscale_o==sc,"math weight/row scale");
   need(t.math_x_o==xvalues[j]&&t.math_xscale_o==savalues[j/32],"activation snapshot");
   need(t.math_first32_o==(j%32==0)&&t.math_last32_o==(j%32==31)&&t.math_last_o==(ops+1==kvalid*banks),"K32/tile boundary");
  }
 }
 void math_post(){
  if(hs_start){mock_active=true;ops=0;jobs++;md=3+random()%6;for(unsigned j=0;j<16;j++){answer[j]=0x3f800001U^(expected_seed[j]&0x007fffffU)^(jobs*17+j*257);bfanswer[j]=0x3f00+jobs+j;}}
  if(hs_op)ops++;
  if(hs_res){mvalid=false;mock_active=false;t.math_result_valid_i=0;}
  if(stopping&&mock_active&&!mvalid&&!t.math_op_valid_o&&!t.math_start_valid_o)mock_active=false;
  if(t.stop_ack_o)t.math_fault_i=0;
 }
 void native_check(unsigned bank,unsigned word,bool write){
  need(!write,"consumer native write");
  unsigned sw=(kvalid/32+3)/4,scales=rows*sw,banks=(rows+3)/4,b,w;
  if(creads<scales){b=4;w=(creads/sw)*4+creads%sw;}else{unsigned z=creads-scales;b=z%banks;w=z/banks;}
  need(bank==b&&word==w,"native consumer plan");creads++;
 }
 void load(unsigned rows_in,unsigned total,unsigned off=0,bool compact=false,unsigned ms=0){
  rows=rows_in;kvalid=std::min(512U,total-off);ntotal=total;offset=off;final_tile=off+kvalid==total;mstart=ms;mtotal=ms+rows;
  ext.clear();unsigned bytes=compact?2*kvalid:4*kvalid;
  static const unsigned lut[16]={0,48,56,60,64,68,72,76,128,176,184,188,192,196,200,204};
  for(unsigned b=0;b<4;b++)for(unsigned j=0;j<bytes;j++)ext[EXT+b*4096+j]=compact?((b+j*3)&15)|(((b*5+j*7+1)&15)<<4):lut[(b*3+j*5)&15];
  for(unsigned j=0;j<256;j++)ext[EXT+0x10000+j]=120+((j/16)*3+j%16)%12;
  start(5,compact,kvalid);
  for(unsigned b=0;b<5;b++){auto d=descriptor(EXT+(b==4?0x10000:b*4096),base(b),b==4?256:bytes,next_tag++);cmd(d);cq_done(0,b+1);}
  wait([&]{return t.matrix_ready_o;},"loaded tile READY");
  creads=0;ops=0;
 }
 void setup(unsigned r,unsigned n,unsigned off=0,bool compact=false,unsigned ms=0){reset();config();load(r,n,off,compact,ms);}
 void job(){
  expected_job={7,t.epoch_o,t.generation_o,mtotal,mstart,rows,ntotal,offset,kvalid,final_tile?1U:0U,0x01010304,1};
  for(unsigned j=0;j<12;j++)t.job_data_i[j]=expected_job[j];
  for(unsigned j=0;j<512;j++)xvalues[j]=j<kvalid?unsigned(j*7)%126:127; // finite E4M3
  for(unsigned j=0;j<128;j++){unsigned w=0;for(unsigned k=0;k<4;k++)w|=unsigned(xvalues[j*4+k])<<(8*k);t.activation_i[j]=w;}
  for(unsigned j=0;j<16;j++)savalues[j]=j<kvalid/32?121+j%10:255;
  for(unsigned j=0;j<4;j++){unsigned w=0;for(unsigned k=0;k<4;k++)w|=unsigned(savalues[j*4+k])<<(8*k);t.activation_scale_i[j]=w;}
  for(unsigned j=0;j<16;j++)t.partial_i[j]=expected_seed[j];
 }
 void submit(){job();t.job_valid_i=1;wait([&]{return t.job_ready_o;},"consumer job admit");cycle();t.job_valid_i=0;for(unsigned j=0;j<12;j++)t.job_data_i[j]=0xdeadbeef;for(unsigned j=0;j<128;j++)t.activation_i[j]=0x7f7f7f7f;for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0xffffffff;}
 void finish(){
  wait([&]{need(!t.failed_o&&!t.protocol_fault_o,"unexpected consumer fault state="+std::to_string(t.consumer_state_o)+" fault="+std::to_string(t.consumer_fault_o)+" proto="+std::to_string(t.protocol_fault_o));return t.result_valid_o;},"consumer result");
  need(creads==rows*((kvalid/32+3)/4)+kvalid*((rows+3)/4),"consumer read count");
  for(unsigned j=0;j<16;j++)need(t.result_partial_o[j]==(j<rows?answer[j]:0),"partial result/mask bits");
  for(unsigned j=0;j<8;j++){unsigned v=(2*j<rows&&final_tile?bfanswer[2*j]:0)|(2*j+1<rows&&final_tile?bfanswer[2*j+1]<<16:0);need(t.result_bf16_o[j]==v,"BF16 final/mask");}
  need(!t.checkpoint_valid_o,"checkpoint exposed before lease completion");
  for(unsigned j=0;j<7;j++){cycle();need(t.result_valid_o&&t.consumer_active_o,"result lease released");}
  for(unsigned j=0;j<16;j++)expected_seed[j]=j<rows?answer[j]:0;
  t.result_ready_i=1;cycle();t.result_ready_i=0;wait([&]{return t.consumer_state_o==0&&t.lease_state_o==0;},"consumer done release");
  need(t.checkpoint_valid_o==!final_tile,"checkpoint commit/final");if(final_tile)expected_seed.fill(0);
 }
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
  math_drive();t.eval();math_capture();
  if(cqheld){need(t.cpl_valid_o,"CQ withdrawn");for(unsigned j=0;j<16;j++)need(t.cpl_data_o[j]==cq[j],"CQ payload changed");}
  cqheld=t.cpl_valid_o&&!t.cpl_ready_i;for(unsigned j=0;j<16;j++)cq[j]=t.cpl_data_o[j];
  if(t.cpl_valid_o)need(!np&&!t.n_req_valid_o&&!reading,"CQ before physical transactions drained");
  if(t.matrix_ready_o)need(t.completed_o==t.accepted_o && !np && !t.cpl_valid_o,"READY before CQ/native drain");
  if(t.stop_ack_o)need(!np&&!reading&&!t.cpl_valid_o&&t.lease_state_o==0,"stop ACK before drain/discard");
  bool nr=t.n_req_valid_o&t.n_req_ready_i,ns=t.n_rsp_valid_i&t.n_rsp_ready_o,ar=t.m_arvalid_o&&t.m_arready_i,rs=t.m_rvalid_i&&t.m_rready_o;
  if(nr){if(t.decoder_active_o){if(t.n_write_o)decode_writes++;else decode_reads++;}need(!np,"multiple native outstanding");nb=0;while(!(t.n_req_valid_o>>nb&1))nb++;need(t.n_req_valid_o==(1<<nb),"native not onehot");nword=t.n_word_o;need(nword*4+4<=mem[nb].size(),"native address range");
   if(t.consumer_active_o)native_check(nb,nword,t.n_write_o);
   nwrite=t.n_write_o;ndata=t.n_wdata_o;nbe=t.n_be_o;nerror=int(requests)==error_at;requests++;
  }
  if(ar){need(!reading,"multiple external reads");ra=t.m_araddr_o;rsize=t.m_arsize_o;rlen=t.m_arlen_o;need(rsize<=4&&rlen<16&&ra%(1<<rsize)==0&&(ra%4096)+((rlen+1)<<rsize)<=4096,"external AXI geometry");need(t.m_arid_o==0&&t.m_arburst_o==1,"external AXI attributes");ar_count++;}
  t.clk_i=1;t.eval();math_post();
  if(ns){need(np&&ncommit,"native response without commit");np=false;replies++;t.n_rsp_valid_i&=~(1U<<nb);}
  if(nr){np=true;ncommit=false;ndelay=1+random()%8;}
  if(rs){r_count++;rvalid=false;if(ri==rlen)reading=false;else{ri++;rdelay=random()%5;}}
  if(ar){reading=true;rvalid=false;ri=0;rdelay=1+random()%6;}
  t.eval();
 }
 template<class F>void wait(F f,const std::string&m){for(unsigned c=0;c<50000;c++){t.eval();if(f())return;cycle();}throw std::runtime_error("timeout "+m+" state="+std::to_string(t.lease_state_o));}
 void reset(){
  np=reading=rvalid=false;cqheld=false;decode_reads=decode_writes=0;requests=replies=ar_count=r_count=0;error_at=read_error_at=-1;inject_native=0;allow_native=allow_ar=allow_r=true;
  t.rst_ni=0;t.tile_start_valid_i=t.cmd_valid_i=t.cpl_ready_i=t.cfg_valid_i=t.stop_i=0;
  t.decode_k_i=32;
  reset_math();
  cycle();cycle();t.rst_ni=1;cycle();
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
  for(unsigned j=0;j<4;j++)t.tile_metadata_i[j]=0;t.decode_k_i=0;cycle();need(t.metadata_o[3]==0x71000003,"metadata capture");
 }
 std::array<uint32_t,48> descriptor(uint64_t src,uint64_t dst,unsigned n,unsigned tag){std::array<uint32_t,48>d{};d[0]=0x31415344;d[1]=0x10001;d[2]=t.epoch_o;d[3]=tag;d[4]=tag-1;d[6]=src;d[7]=src>>32;d[14]=dst;d[15]=dst>>32;d[34]=n;return d;}
 void cmd(const std::array<uint32_t,48>&d){for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=d[j];t.cmd_valid_i=1;wait([&]{return t.cmd_ready_o;},"cmd");cycle();t.cmd_valid_i=0;for(unsigned j=0;j<48;j++)t.cmd_data_i[j]=0xdeadbeef;t.eval();}
 void cq_done(unsigned status,unsigned seq){wait([&]{return t.cpl_valid_o;},"CQ");need(t.cpl_data_o[2]==status,"CQ status");for(unsigned c=0;c<7;c++){cycle();need(!t.matrix_ready_o&&t.completed_o==seq-1,"CQ consumption bypass");need(!t.control_error_o,"premature publish/control pulse");}
  t.cpl_ready_i=1;cycle();t.cpl_ready_i=0;t.eval();}
 void stop(){t.stop_i=1;wait([&]{return t.stop_ack_o;},"stop ACK");need(t.epoch_o==2,"stop epoch");t.stop_i=0;t.decode_k_i=32;for(unsigned c=0;c<8;c++)cycle();need(t.tile_start_ready_o,"stop release");}
 void prepare(unsigned commands=1,bool compact=false){reset();ext.clear();for(unsigned i=0;i<0x1000;i++)ext[EXT+i]=(i*13+7)&255;config();start(commands,compact);}
};
int main(int argc,char**argv){try{
 unsigned seed=argc>1?std::stoul(argv[1]):1,cases=0,tiles=0;Sim s(seed);
 // Full/tail jobs and FP32 checkpoint identity across different lease generations.
 for(auto shape:std::array<std::array<unsigned,3>,5>{{{{16,32,0}},{{16,512,0}},{{3,640,16}},{{1,1280,0}},{{7,1024,0}}}}){
  s.reset();s.config();for(unsigned off=0;off<shape[1];off+=512){s.load(shape[0],shape[1],off,(off/512)%2==0,shape[2]);if(shape[0]%4)s.mem[(shape[0]-1)/4][shape[0]%4]=127;auto before=s.mem;s.submit();s.finish();need(s.mem==before,"consumer changed native bytes");tiles++;}cases++;
 }
 // Every permitted K32 tail, including partially valid scale words and NaN padding.
 for(unsigned k=32;k<=512;k+=32){
  s.setup(1,k,0,(k/32)%2==1);for(unsigned g=k/32;g<16;g++)s.mem[4][g]=255;s.mem[0][1]=127;
  auto before=s.mem;s.submit();s.finish();need(s.mem==before,"tail consumer changed bytes");cases++;tiles++;
 }
 // Invalid fields and input formats cannot acquire the consumer lease.
 s.setup(1,32);s.job();auto good=s.expected_job;
 for(unsigned kind=0;kind<18;kind++){
  s.job();switch(kind){
   case 0:s.t.job_data_i[0]=0;break;case 1:s.t.job_data_i[1]++;break;case 2:s.t.job_data_i[2]++;break;
   case 3:s.t.job_data_i[3]=0;break;case 4:s.t.job_data_i[4]=1;break;case 5:s.t.job_data_i[5]=2;break;
   case 6:s.t.job_data_i[6]=31;break;case 7:s.t.job_data_i[7]=32;break;case 8:s.t.job_data_i[8]=64;break;
   case 9:s.t.job_data_i[9]=0;break;case 10:s.t.job_data_i[10]^=1;break;case 11:s.t.job_data_i[11]=2;break;
   case 12:s.t.activation_i[0]=127;break;case 13:s.t.activation_scale_i[0]=255;break;case 14:s.t.partial_i[0]=1;break;
   case 15:s.t.job_data_i[9]=3;break;case 16:s.t.job_data_i[6]=20481;break;default:s.t.job_data_i[3]=129281;
  }
  s.t.job_valid_i=1;for(unsigned j=0;j<3;j++){s.cycle();need(s.t.job_reject_o&&!s.t.job_ready_o&&!s.t.consumer_active_o&&!s.creads,"invalid job admitted");}s.t.job_valid_i=0;cases++;
 }
 // Lineage rejects stale/mismatched seeds, identity, offset and generation.
 s.setup(3,640);s.submit();s.finish();s.load(3,640,512);
 for(unsigned kind=0;kind<5;kind++){s.job();if(kind==0)s.t.partial_i[0]^=1;if(kind==1)s.t.job_data_i[0]++;if(kind==2)s.t.job_data_i[7]=0;if(kind==3)s.t.job_data_i[2]--;if(kind==4)s.t.job_data_i[4]=16;
  s.t.job_valid_i=1;s.t.eval();need(s.t.job_reject_o&&!s.t.job_ready_o,"checkpoint lineage admitted");s.cycle();s.t.job_valid_i=0;cases++;}
 s.submit();s.finish();
 // Stop at each control phase, including arithmetic and held host result.
 for(unsigned target:{1U,2U,3U,4U,5U,6U,7U,8U,9U}){
  s.setup(1,32);if(target==2)s.allow_start=false;if(target==7)s.allow_op=false;if(target==8)s.allow_result=false;
  s.submit();s.wait([&]{return s.t.consumer_state_o==target;},"target control state");
  if(target==3||target==5){s.allow_native=false;s.wait([&]{return s.t.n_req_valid_o;},"held native offer");}
  if(target==4||target==6){s.wait([&]{return s.np;},"held native response");s.allow_native=false;}
  s.allow_halt=false;s.t.stop_i=1;
  for(unsigned j=0;j<11;j++){s.cycle();need(!s.t.stop_ack_o&&s.t.epoch_o==1,"stop before math/native/result drain");}
  s.allow_start=s.allow_op=s.allow_result=s.allow_native=true;s.allow_halt=true;
  if(target==9){for(unsigned j=0;j<5;j++){s.cycle();need(s.t.result_valid_o&&!s.t.stop_ack_o,"cancelled result withdrawn/released");}s.t.result_ready_i=s.t.result_discard_i=1;s.cycle();s.t.result_ready_i=s.t.result_discard_i=0;}
  s.stop();need(!s.t.checkpoint_valid_o,"stop reused checkpoint");cases++;
 }
 // Native response errors, bad scale/expanded code, and arithmetic fault use the real stop adapter.
 for(unsigned kind=0;kind<7;kind++){
  s.setup(1,32);if(kind>=5)s.allow_start=false;if(kind==0)s.error_at=s.requests;if(kind==1)s.error_at=s.requests+1;if(kind==2)s.mem[4][0]=255;if(kind==3)s.mem[0][0]=127;
  s.submit();if(kind==4){s.wait([&]{return s.t.consumer_state_o==7;},"math fault phase");s.t.math_fault_i=1;}
  if(kind>=5){
   s.wait([&]{return s.t.consumer_state_o==2;},"math start fault phase");s.t.math_fault_i=1;
   if(kind==6){s.allow_start=true;s.force_start_ready=true;}
   s.cycle();s.t.math_fault_i=0;s.force_start_ready=false;s.allow_start=true;
   need(s.t.consumer_fault_o,"math start fault pulse lost");
  }
  s.wait([&]{return s.t.consumer_fault_o;},"consumer fault report");need(!s.t.result_valid_o,"fault produced success result");
  for(unsigned z=0;z<12;z++)s.cycle();need(s.t.epoch_o==2||s.t.lease_state_o==6,"fault stop adapter");
  s.wait([&]{return s.stop_acks!=0;},"automatic fault stop ACK");s.t.math_fault_i=0;for(unsigned j=0;j<10;j++)s.cycle();need(s.t.epoch_o==2&&s.t.consumer_state_o==0&&!s.t.checkpoint_valid_o,"fault stop rearm");if(kind==4){s.next_tag=1;s.load(1,32,0,true);s.submit();s.finish();need(s.t.epoch_o==2,"recovery epoch");tiles++;}cases++;
 }
 // A cancelled success result cannot be accepted as a normal commit.
 s.setup(1,32);s.submit();s.wait([&]{return s.t.result_valid_o;},"cancel result");s.t.stop_i=1;s.cycle();s.t.result_ready_i=1;s.t.eval();s.cycle();need(s.t.consumer_protocol_fault_o&&!s.t.stop_ack_o,"cancelled result committed");cases++;
 // Late math response after ACK blocks ACK immediately and requires isolation/reset.
 s.reset();s.t.stop_i=1;s.wait([&]{return s.t.stop_ack_o;},"idle stop ACK");s.t.math_result_valid_i=1;s.t.eval();need(s.t.consumer_protocol_fault_o&&!s.t.stop_ack_o,"late math response reused ACK");s.inject_math_result=true;s.cycle();s.inject_math_result=false;s.cycle();need(s.t.consumer_protocol_fault_o&&!s.t.stop_ack_o,"late math fault not sticky");cases++;
 std::cout<<"PASS consumer integration seed="<<seed<<" cases="<<cases<<" tiles="<<tiles<<" real loader/decoder/native/control; arithmetic is opaque mock\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL consumer integration "<<e.what()<<"\n";return 1;}}
