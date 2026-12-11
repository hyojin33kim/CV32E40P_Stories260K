#include "Vr0_native_tile_lease.h"
#include "verilated.h"
#include <iostream>
#include <stdexcept>
static void need(bool v,const char*m){if(!v)throw std::runtime_error(m);}
struct Sim {
 Vr0_native_tile_lease t;unsigned checks=0;
 Sim(){t.rst_ni=0;tick();tick();t.rst_ni=1;t.bridge_quiet_i=1;tick();}
 void tick(){t.clk_i=0;t.eval();t.clk_i=1;t.eval();}
 void clear(){t.start_valid_i=t.cq_valid_i=t.publish_i=t.decoder_start_i=t.decoder_done_i=t.consumer_start_i=t.consumer_done_i=t.discard_i=0;}
 void check(bool v,const char*m){checks++;need(v,m);}
 void start(bool compact){t.start_epoch_i=7;t.start_commands_i=2;t.start_compact_i=compact;for(unsigned i=0;i<4;i++)t.start_metadata_i[i]=0x12340000+i;
  t.start_valid_i=1;tick();clear();check(t.dma_permit_o && !t.ctrl_error_o,"start lease");for(unsigned i=0;i<4;i++)t.start_metadata_i[i]=0;tick();check(t.metadata_o[3]==0x12340003,"metadata not captured");t.client_generation_i=t.generation_o;}
 void cq(unsigned epoch,unsigned gen,unsigned seq,bool good,bool accepted){t.cq_epoch_i=epoch;t.cq_generation_i=gen;t.cq_sequence_i=seq;t.cq_ok_i=good;t.cq_valid_i=1;tick();clear();check(bool(t.ctrl_error_o)!=accepted,"CQ stale/order rejection");}
};
int main(){try{
 Sim s;s.start(true);unsigned g=s.t.generation_o;
 s.t.publish_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && !s.t.tile_ready_o,"publish before CQ");
 s.cq(8,g,1,true,false);s.cq(7,g+1,1,true,false);s.cq(7,g,2,true,false);s.cq(7,g,1,true,true);s.cq(7,g,1,true,false);s.cq(7,g,2,true,true);
 s.t.native_pending_i=1;s.t.publish_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && !s.t.tile_ready_o,"pending publish");s.t.native_pending_i=0;
 s.t.bridge_quiet_i=0;s.t.publish_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o,"bridge busy publish");s.t.bridge_quiet_i=1;
 s.t.publish_i=1;s.tick();s.clear();s.check(!s.t.tile_ready_o,"decode gate bypass");
 s.t.consumer_start_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && !s.t.consumer_permit_o,"consumer before decode");
 s.t.client_generation_i=g+1;s.t.decoder_start_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o,"stale decoder start");
 s.t.client_generation_i=g;s.t.decoder_start_i=1;s.tick();s.clear();s.check(s.t.decoder_permit_o,"decoder grant");
 s.t.native_pending_i=1;s.t.decoder_done_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && !s.t.tile_ready_o,"decode pending");
 s.t.native_pending_i=0;s.t.decoder_done_i=1;s.tick();s.clear();s.check(s.t.tile_ready_o,"decode done");
 s.t.consumer_start_i=1;s.tick();s.clear();s.check(s.t.consumer_permit_o && !s.t.dma_permit_o,"consumer exclusive");
 s.t.start_valid_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && s.t.consumer_permit_o,"bank reuse active consumer");
 s.t.native_pending_i=1;s.t.consumer_done_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o && s.t.consumer_permit_o,"consumer pending release");
 s.t.native_pending_i=0;s.t.consumer_done_i=1;s.tick();s.clear();s.check(s.t.start_ready_o,"consumer release");
 s.start(false);s.check(s.t.generation_o==g+1,"generation reuse");s.cq(7,g,1,true,false);g=s.t.generation_o;
 s.cq(7,g,1,false,true);s.t.publish_i=1;s.tick();s.clear();s.check(s.t.failed_o && s.t.ctrl_error_o && !s.t.dma_permit_o && !s.t.tile_ready_o,"failed CQ publish");
 s.t.stop_i=1;s.tick();s.t.discard_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o,"discard before drain");
 s.t.drain_ack_i=1;s.t.native_pending_i=1;s.t.discard_i=1;s.tick();s.clear();s.check(s.t.ctrl_error_o,"discard native pending");
 s.t.native_pending_i=0;s.t.discard_i=1;s.tick();s.clear();s.t.stop_i=0;s.tick();s.check(s.t.start_ready_o,"stop drained discard");
 s.start(false);g=s.t.generation_o;s.cq(7,g,1,true,true);s.cq(7,g,2,true,true);s.t.publish_i=1;s.tick();s.clear();s.check(s.t.tile_ready_o,"noncompact READY");
 s.t.consumer_start_i=1;s.tick();s.clear();s.t.stop_i=1;s.tick();s.check(!s.t.consumer_permit_o && !s.t.tile_ready_o,"stop consumer grant");
 std::cout<<"PASS tile lease checks="<<s.checks<<" epoch/generation/CQ/decode/commit/stop/release\n";return 0;
 }catch(const std::exception&e){std::cerr<<"FAIL tile lease "<<e.what()<<"\n";return 1;}}
