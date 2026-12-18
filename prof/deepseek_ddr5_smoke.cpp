#include "Vddr5_fixture.h"
#include "verilated.h"
#include <cstdint>
#include <cstdio>
#include <stdexcept>
#include <cstdlib>
#include <vector>
#include <map>

static Vddr5_fixture d;
static uint64_t ticks = 0;
static uint64_t rng = 1;
static bool trace = false;
static uint64_t random64() {rng^=rng<<13; rng^=rng>>7; rng^=rng<<17; return rng;}
static bool clk(unsigned p, unsigned phase=0) { return ((ticks+p-phase)%p)<p/2; }
static void tick() {
    bool old_ck=d.trace_ck_t;
    static bool old_cs=true;
    d.sys_clk=clk(64); d.sys2x_clk=clk(32); d.sys4x_clk=clk(16);
    d.sys4x_ddr_clk=clk(8); d.sys4x_180_clk=clk(16,8);
    d.sys4x_180_ddr_clk=clk(8); d.sys2x_90_clk=clk(32,4);
    d.sys4x_90_clk=clk(16,4); d.sys4x_90_ddr_clk=clk(8,4);
    d.sys8x_ddr_clk=clk(4); d.eval(); ++ticks;
    if(trace && old_ck!=bool(d.trace_ck_t) && (d.trace_dq_oe || !d.trace_cs_n || !old_cs))
        printf("PIN tick=%lu dq=%02x dm=%u masked=%u ca=%04x cs=%u wmask=%02x fifo_mask=%u\n",ticks,unsigned(d.trace_dq),unsigned(d.trace_dm_n),unsigned(d.trace_masked),unsigned(d.trace_ca),unsigned(d.trace_cs_n),unsigned(d.trace_wmask),unsigned(d.trace_fifo_mask));
    if(old_ck!=bool(d.trace_ck_t)) old_cs=d.trace_cs_n;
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
static uint64_t stored(unsigned addr) {
    d.peek_bank=(addr>>7)&31;
    uint32_t byte_addr=((addr>>12)<<10)|((addr&127)<<3);
    uint64_t result=0;
    for(unsigned b=0;b<8;b++) {d.peek_addr=byte_addr+b; d.eval(); result|=uint64_t(d.peek_data)<<(8*b);}
    return result;
}
int main(int argc,char **argv) {
    Verilated::commandArgs(argc,argv);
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
    unsigned rd=argc>1?std::strtoul(argv[1],nullptr,0):0;
    unsigned wr=argc>2?std::strtoul(argv[2],nullptr,0):0;
    unsigned dqs=argc>3?std::strtoul(argv[3],nullptr,0):1;
    rng=argc>4?std::strtoull(argv[4],nullptr,0):1;
    uint64_t seed=rng;
    if(!rng) rng=1;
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
        std::map<unsigned,uint64_t> oracle;
        for(unsigned i=0;i<16;i++) oracle[i]=0;
        // Adjacent columns, every bank, row transition, and highest legal word.
        for(unsigned bank=0;bank<32;bank++) {
            oracle[(bank<<7)|127]=0;
            oracle[(bank<<7)|((bank*7)&127)]=0;
        }
        for(unsigned addr: {4095U,4096U,4097U,0xfffffeU,0xffffffU}) oracle[addr]=0;
        for(unsigned i=0;i<48;i++) oracle[unsigned(random64())&0xffffff]=0;
        unsigned failures=0, reads=0, writes=0, model_checks=0;
        auto check=[&]() {
            for(int i=0;i<256;i++) cycle();
            for(const auto &entry: oracle) {
                unsigned addr=entry.first;
                uint64_t memory=stored(addr);
                ++model_checks;
                if(memory!=entry.second) {
                    if(failures<8) printf("FAIL STORE addr=%x expected=%016lx actual=%016lx\n",addr,entry.second,memory);
                    ++failures;
                }
            }
            for(const auto &entry: oracle) {
                uint64_t actual=read(entry.first);
                ++reads;
                if(actual!=entry.second) {
                    if(failures<8) printf("FAIL READ addr=%x expected=%016lx actual=%016lx\n",entry.first,entry.second,actual);
                    ++failures;
                }
            }
        };
        for(auto &entry:oracle) {
            entry.second=random64();
            write(entry.first,entry.second); ++writes;
        }
        check();
        // Include zero mask, all single-byte masks and alternating masks.
        const unsigned masks[]={0,1,2,4,8,16,32,64,128,0x55,0xaa,0xff};
        for(unsigned mask:masks) {
            printf("MASK stage=%02x failures_before=%u\n",mask,failures);
            for(auto &entry:oracle) {
                uint64_t data=random64(), bitmask=0;
                for(unsigned b=0;b<8;b++) if(mask&(1<<b)) bitmask|=uint64_t(255)<<(8*b);
                trace=std::getenv("DDR5_DIAG") && mask==0 && entry.first==0;
                write(entry.first,data,mask); ++writes;
                if(trace) {for(int j=0;j<64;j++) cycle(); trace=false;}
                entry.second=(entry.second&~bitmask)|(data&bitmask);
            }
            check();
        }
        printf("COUNTS seed=%lu addresses=%zu writes=%u reads=%u model_checks=%u failures=%u\n",seed,oracle.size(),writes,reads,model_checks,failures);
        if(failures) return 1;
        puts("PASS DDR5 native data/mask/bank/row/bounds (accelerated init)");
        return 0;
    } catch(const std::exception &e) {printf("FAIL %s\n",e.what()); return 1;}
}
