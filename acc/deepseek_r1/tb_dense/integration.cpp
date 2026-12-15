#include "Vr1_dense_top.h"
#include "verilated.h"
#include <array>
#include <vector>
#include <map>
#include <iostream>
#include <fstream>
#include <stdexcept>
#include <algorithm>
extern "C" {
int nr_init(void);
int mf_dot(unsigned,const void*,const void*,const uint8_t*,const uint8_t*,unsigned,uint32_t,unsigned,uint32_t*,uint32_t*);
}
static void need(bool v,const std::string&m){if(!v)throw std::runtime_error(m);}
static constexpr uint64_t EXT=0x100000000ULL,LOCAL=0x400000000ULL;
static uint64_t base(unsigned b){return LOCAL+(b==4?5:b)*65536ULL;}
struct C{unsigned fmt,rows,k,last,ms,n,off,gen;std::vector<uint32_t>seed,x,sa,expected,bf;std::vector<std::array<unsigned,3>>memory;};
struct Sim{
 Vr1_dense_top t;unsigned rng,cycles=0,requests=0,replies=0,ar_count=0,r_count=0;
 std::array<std::vector<uint8_t>,5> mem;std::map<uint64_t,uint8_t> ext;
 bool np=false,ncommit=false,nwrite=false,nerror=false,allow_native=true,allow_ar=true,allow_r=true;
 unsigned nb=0,nword=0,nbe=0,ndata=0,ndelay=0;int error_at=-1,read_error_at=-1;unsigned inject_native=0;
 bool reading=false,rvalid=false;uint64_t ra=0;unsigned rsize=0,rlen=0,ri=0,rdelay=0;
 bool cqheld=false;unsigned decode_reads=0,decode_writes=0;std::array<uint32_t,16> cq{};
 explicit Sim(unsigned seed):rng(seed){for(unsigned b=0;b<5;b++)mem[b].resize(b==4?256:8192,0xa5);reset();}
 unsigned random(){rng^=rng<<13;rng^=rng>>17;rng^=rng<<5;return rng;}
 unsigned stop_acks=0,creads=0,rows=1,kvalid=32,ntotal=32,offset=0,mstart=0,mtotal=1,next_tag=1;
 bool final_tile=true;
 std::array<unsigned,12> expected_job{};
 std::array<unsigned,16> expected_seed{},answer{},bfanswer{};
 std::array<uint8_t,512> xvalues{};std::array<uint8_t,16> savalues{};
 void reset_math(){t.job_valid_i=t.result_ready_i=t.result_discard_i=0;for(unsigned j=0;j<16;j++)t.partial_i[j]=0;expected_seed.fill(0);stop_acks=0;next_tag=1;}
 C fixture;unsigned fmt=0;
 void native_check(unsigned bank,unsigned word,bool write){
  need(!write,"consumer native write");unsigned scales=fmt==0?(kvalid/32+3)/4:0,groups=fmt==0?(rows+3)/4:(rows+1)/2,b,w;
  if(creads<scales){b=4;w=creads;}else{unsigned p=creads-scales;b=(p%groups)%4;w=p/groups+(fmt!=0&&p%groups>=4?512:0);}
  need(bank==b&&word==w,"native consumer plan");creads++;
 }
 void load(const C&v){
  fixture=v;fmt=v.fmt;rows=v.rows;kvalid=v.k;ntotal=v.n;offset=v.off;final_tile=v.last;mstart=v.ms;mtotal=v.ms+v.rows;
  ext.clear();std::array<unsigned,5>bytes{};bytes.fill(4);bytes[4]=256;
  for(auto rec:v.memory)bytes[rec[0]]=std::max(bytes[rec[0]],(rec[1]+1)*4);
  for(unsigned b=0;b<5;b++)for(unsigned j=0;j<bytes[b];j++)ext[EXT+(b==4?0x10000:b*4096)+j]=255;
  for(auto rec:v.memory)for(unsigned j=0;j<4;j++)ext[EXT+(rec[0]==4?0x10000:rec[0]*4096)+rec[1]*4+j]=(rec[2]>>(8*j))&255;
  start(5,false,kvalid);
  for(unsigned b=0;b<5;b++){auto d=descriptor(EXT+(b==4?0x10000:b*4096),base(b),bytes[b],next_tag++);cmd(d);cq_done(0,b+1);}
  wait([&]{return t.matrix_ready_o;},"loaded dense READY");creads=0;expected_seed.fill(0);answer.fill(0);bfanswer.fill(0);
  for(unsigned r=0;r<rows;r++){expected_seed[r]=v.seed[r];answer[r]=v.expected[r];bfanswer[r]=v.bf[r];}
 }
 void job(){
  static const unsigned format[3]={0x02010303,0x03020210,0x03020220};
  expected_job={7,t.epoch_o,t.generation_o,mtotal,mstart,rows,ntotal,offset,kvalid,final_tile?1U:0U,format[fmt],2};
  for(unsigned j=0;j<12;j++)t.job_data_i[j]=expected_job[j];
  for(unsigned j=0;j<512;j++)t.activation_i[j]=0xffffffff;
  unsigned bits=fmt==0?8:fmt==1?16:32;
  for(unsigned j=0;j<kvalid;j++){unsigned p=j*bits,s=p%32,mask=bits==32?0xffffffff:((1U<<bits)-1);t.activation_i[p/32]=(t.activation_i[p/32]&~(mask<<s))|(fixture.x[j]<<s);}
  for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0xffffffff;
  for(unsigned j=0;j<kvalid/32;j++){unsigned sh=j%4*8;t.activation_scale_i[j/4]=(t.activation_scale_i[j/4]&~(255U<<sh))|(fixture.sa[j]<<sh);}
  for(unsigned j=0;j<16;j++)t.partial_i[j]=expected_seed[j];
 }
 void submit(){job();t.job_valid_i=1;wait([&]{return t.job_ready_o;},"consumer job admit");cycle();t.job_valid_i=0;for(unsigned j=0;j<12;j++)t.job_data_i[j]=0xdeadbeef;for(unsigned j=0;j<512;j++)t.activation_i[j]=0x7f7f7f7f;for(unsigned j=0;j<4;j++)t.activation_scale_i[j]=0xffffffff;}
 void finish(){
  wait([&]{need(!t.failed_o&&!t.protocol_fault_o,"unexpected consumer fault state="+std::to_string(t.consumer_state_o)+" fault="+std::to_string(t.consumer_fault_o)+" proto="+std::to_string(t.protocol_fault_o));return t.result_valid_o;},"consumer result");
  need(creads==(fmt==0?(kvalid/32+3)/4:0)+kvalid*(fmt==0?(rows+3)/4:(rows+1)/2),"consumer read count");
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
  t.eval();if(t.stop_ack_o)stop_acks++;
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
  t.clk_i=1;t.eval();
  if(ns){need(np&&ncommit,"native response without commit");np=false;replies++;t.n_rsp_valid_i&=~(1U<<nb);}
  if(nr){np=true;ncommit=false;ndelay=1+random()%8;}
  if(rs){r_count++;rvalid=false;if(ri==rlen)reading=false;else{ri++;rdelay=random()%5;}}
  if(ar){reading=true;rvalid=false;ri=0;rdelay=1+random()%6;}
  t.eval();
 }
 template<class F>void wait(F f,const std::string&m){for(unsigned c=0;c<1500000;c++){t.eval();if(f())return;cycle();}throw std::runtime_error("timeout "+m+" state="+std::to_string(t.lease_state_o));}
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
 need(argc>=2,"fixture argument");std::ifstream f(argv[1]);unsigned n;f>>n;need(bool(f),"fixture open");std::vector<C>cases;
 auto read=[&](unsigned count){std::vector<uint32_t>v(count);for(auto&x:v)f>>x;return v;};
 for(unsigned z=0;z<n;z++){C c;f>>c.fmt>>c.rows>>c.k>>c.last>>c.ms>>c.n>>c.off>>c.gen;c.seed=read(c.rows);c.x=read(c.k);c.sa=read(c.k/32);unsigned m;f>>m;for(unsigned j=0;j<m;j++){std::array<unsigned,3>r;f>>r[0]>>r[1]>>r[2];c.memory.push_back(r);}c.expected=read(c.rows);c.bf=read(c.rows);cases.push_back(c);}need(bool(f),"fixture truncated");
 unsigned seed=argc>2?std::stoul(argv[2]):1;Sim s(seed);s.config();
 for(auto&c:cases){s.load(c);s.submit();s.finish();}
 s.reset();s.config();s.load(cases[0]);
 for(unsigned kind=0;kind<4;kind++){
  s.job();if(kind==0)s.t.job_data_i[5]|=0x10000;if(kind==1)s.t.job_data_i[8]|=0x10000;if(kind==2)s.t.job_data_i[1]++;if(kind==3)s.t.job_data_i[11]=1;
  s.t.job_valid_i=1;s.cycle();need(s.t.job_reject_o&&!s.t.job_ready_o&&!s.t.consumer_active_o&&!s.creads,"dense wrapper job guard");s.t.job_valid_i=0;
 }
 s.submit();s.wait([&]{return s.t.result_valid_o;},"held dense result");s.t.stop_i=1;for(unsigned j=0;j<7;j++){s.cycle();need(s.t.result_valid_o&&!s.t.stop_ack_o,"dense wrapper cancelled result hold");}
 s.t.result_ready_i=s.t.result_discard_i=1;s.cycle();s.t.result_ready_i=s.t.result_discard_i=0;s.stop();s.next_tag=1;s.load(cases[0]);s.submit();s.finish();need(s.t.epoch_o==2,"dense wrapper stop epoch");
 s.reset();s.config();s.load(cases[0]);s.error_at=s.requests;s.submit();s.wait([&]{return s.t.consumer_fault_o;},"dense wrapper native fault");s.wait([&]{return s.stop_acks!=0;},"dense wrapper fault stop ACK");for(unsigned j=0;j<10;j++)s.cycle();need(s.t.epoch_o==2&&s.t.consumer_state_o==0&&!s.t.checkpoint_valid_o,"dense wrapper fault rearm");s.next_tag=1;s.load(cases[0]);s.submit();s.finish();
 std::cout<<"PASS dense R0 integration seed="<<seed<<" tiles="<<n<<" guard=4 stop_recovery=2 actual AXI/CQ/native/lease/math cycles="<<s.cycles<<"\n";return 0;
}catch(const std::exception&e){std::cerr<<"FAIL dense R0 integration "<<e.what()<<"\n";return 1;}}
