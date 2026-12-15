#include "Vddr5_fixture.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <cstdlib>

static Vddr5_fixture d;
static uint64_t ticks = 0;
static bool clk(unsigned p, unsigned phase=0) { return ((ticks+p-phase)%p)<p/2; }
static void tick() {
    d.sys_clk=clk(64); d.sys2x_clk=clk(32); d.sys4x_clk=clk(16);
    d.sys4x_ddr_clk=clk(8); d.sys4x_180_clk=clk(16,8);
    d.sys4x_180_ddr_clk=clk(8); d.sys2x_90_clk=clk(32,4);
    d.sys4x_90_clk=clk(16,4); d.sys4x_90_ddr_clk=clk(8,4);
    d.sys8x_ddr_clk=clk(4); d.eval(); ++ticks;
    if(Verilated::gotFinish()) throw std::runtime_error("DRAM model $finish");
}
// Sample handshake just before the rising edge, then advance a full sys cycle.
static void cycle() { for (int i=0;i<64;i++) tick(); }
static void reset(bool r) {
    d.sys_rst=r; d.sys2x_rst=r; d.sys4x_rst=r; d.sys4x_ddr_rst=r;
    d.sys4x_180_rst=r; d.sys4x_180_ddr_rst=r; d.sys2x_90_rst=r;
    d.sys4x_90_rst=r; d.sys4x_90_ddr_rst=r; d.sys8x_ddr_rst=r;
}
static void command(unsigned addr, bool write) {
    d.cmd_addr=addr; d.cmd_we=write; d.cmd_valid=1; d.eval();
    for (int n=0;n<10000;n++) {
        bool ready=d.cmd_ready; cycle();
        if (ready) {d.cmd_valid=0; d.eval(); return;}
    }
    throw std::runtime_error("command timeout");
}
static void write(unsigned addr,uint64_t value,unsigned mask=255) {
    command(addr,true);
    d.wdata_data=value; d.wdata_we=mask; d.wdata_valid=1; d.eval();
    for (int n=0;n<10000;n++) {
        bool ready=d.wdata_ready; cycle();
        if (ready) {d.wdata_valid=0; d.eval(); return;}
    }
    throw std::runtime_error("write timeout");
}
static uint64_t read(unsigned addr) {
    command(addr,false); d.rdata_ready=1; d.eval();
    for (int n=0;n<10000;n++) {
        bool valid=d.rdata_valid; uint64_t value=d.rdata_data; cycle();
        if (valid) {d.rdata_ready=0; d.eval(); return value;}
    }
    throw std::runtime_error("read timeout");
}
int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
    d.cfg_phy_dq_dqs_ratio=8; d.cfg_dfii_control=9;
    reset(true); d.cfg_phy_rst=1;
    for(int i=0;i<32;i++) cycle();
    reset(false); d.cfg_phy_enable_fifos=1; d.cfg_phy_rst=0;
    for(int i=0;i<256;i++) cycle();
    d.cfg_phy_dly_sel=3;
    unsigned rd=argc>1?std::strtoul(argv[1],nullptr,0):0;
    unsigned wr=argc>2?std::strtoul(argv[2],nullptr,0):0;
    unsigned dqs=argc>3?std::strtoul(argv[3],nullptr,0):0;
    for(unsigned i=0;i<rd;i++) {
        d.cfg_phy_ck_rdly_inc=1; cycle(); d.cfg_phy_ck_rdly_inc=0;
        for(int j=0;j<8;j++) cycle();
    }
    for(unsigned i=0;i<wr;i++) {
        d.cfg_phy_ck_wddly_inc=1; cycle(); d.cfg_phy_ck_wddly_inc=0;
        for(int j=0;j<8;j++) cycle();
    }
    for(unsigned i=0;i<dqs;i++) {
        d.cfg_phy_ck_wdly_inc=1; cycle(); d.cfg_phy_ck_wdly_inc=0;
        for(int j=0;j<8;j++) cycle();
    }
    printf("CONFIG read_increment=%u write_dq_increment=%u dqs_increment=%u\n",rd,wr,dqs);
    try {
        for(unsigned i=0;i<16;i++) write(i,0x0123456789abcdefULL ^ (0x1111111111111111ULL*i));
        for(int i=0;i<128;i++) cycle();
        unsigned failures=0;
        for(unsigned i=0;i<16;i++) {
            uint64_t expected=0x0123456789abcdefULL ^ (0x1111111111111111ULL*i);
            uint64_t actual=read(i);
            if(actual!=expected) {
                printf("FAIL addr=%u expected=%016lx actual=%016lx\n",i,expected,actual);
                ++failures;
            }
        }
        if(failures) {printf("MISMATCHES %u/16\n",failures); return 1;}
        puts("PASS DDR5 native full-byte read/write 16 words (accelerated init)");
        return 0;
    } catch(const std::exception &e) {printf("FAIL %s\n",e.what()); return 1;}
}
