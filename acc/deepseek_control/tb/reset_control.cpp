#include "Vr0_warm_reset.h"
#include "verilated.h"
#include <cstdio>
#include <stdexcept>
static Vr0_warm_reset d;
static unsigned checks=0;
static void check(bool ok,const char*msg){++checks;if(!ok)throw std::runtime_error(msg);}
static void tick(){d.clk_i=0;d.eval();d.clk_i=1;d.eval();d.clk_i=0;d.eval();}
static void boot(){d.rst_ni=0;d.dm_req_i=d.global_req_i=0;d.reset_ready_i=0;d.epoch_i=1;
 d.r0_quiet_i=d.fabric_quiet_i=d.sram_quiet_i=d.bridge_quiet_i=1;
 d.dma_owned_i=d.protocol_fault_i=d.fabric_fault_i=d.sram_fault_i=d.epoch_exhausted_i=0;tick();d.rst_ni=1;tick();}
int main(){try{
 boot();d.global_req_i=1;tick();d.global_req_i=0;
 for(int i=0;i<12;i++){tick();check(d.busy_o&&!d.ack_o&&!d.soft_reset_o,"pulse/ready wait lost");}
 d.reset_ready_i=1;d.eval();check(d.soft_reset_o,"no reset request");tick();d.epoch_i=2;d.protocol_fault_i=1;
 for(int mode=0;mode<10;mode++){
  d.r0_quiet_i=d.fabric_quiet_i=d.sram_quiet_i=d.bridge_quiet_i=1;
  d.dma_owned_i=d.protocol_fault_i=d.fabric_fault_i=d.sram_fault_i=d.epoch_exhausted_i=0;d.epoch_i=2;
  switch(mode){case 0:d.r0_quiet_i=0;break;case 1:d.fabric_quiet_i=0;break;case 2:d.sram_quiet_i=0;break;case 3:d.bridge_quiet_i=0;break;case 4:d.dma_owned_i=1;break;case 5:d.protocol_fault_i=1;break;case 6:d.fabric_fault_i=1;break;case 7:d.sram_fault_i=1;break;case 8:d.epoch_exhausted_i=1;break;case 9:d.epoch_i=1;break;}
  for(int n=0;n<3;n++){tick();check(d.busy_o&&!d.ack_o&&d.count_o==0,"unsafe drain acknowledged");}
 }
 d.epoch_i=2;d.global_req_i=1;d.dm_req_i=1;
 for(int n=0;n<4;n++)tick();check(d.ack_o&&d.count_o==1&&d.cause_o==3,"coalesced completion");
 d.protocol_fault_i=1;d.global_req_i=d.dm_req_i=0;d.eval();check(!d.ack_o,"late fault ACK");
 for(int n=0;n<12;n++){tick();check(d.busy_o&&!d.ack_o&&d.count_o==1,"late fault released CPU");}
 d.protocol_fault_i=0;for(int n=0;n<3;n++)tick();check(!d.busy_o&&d.count_o==1,"safe release failed");
 boot();d.epoch_i=0xffffffff;d.global_req_i=1;d.reset_ready_i=1;tick();tick();d.epoch_exhausted_i=1;
 for(int n=0;n<32;n++){tick();check(d.busy_o&&!d.ack_o&&d.count_o==0,"epoch exhaustion reused");}
 printf("COUNTS unit_checks=%u unsafe_conditions=10 epoch_exhaustion=1 late_fault=1\nPASS warm reset control unit\n",checks);return 0;
}catch(const std::exception&e){printf("FAIL RESET UNIT %s\n",e.what());return 1;}}
