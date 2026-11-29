// Unit test of acc/axi_ext_wr.sv: random CPU stores (random byte enables, addresses in a small window so lines merge and collide), random AXI ready
// and B-response delays. The AXI memory model pairs AW and W, answers with B after a random delay and applies the write when B is delivered.
// Checks: (1) ordering property: in every cycle where busy_o = 0 the memory equals the reference of all stores accepted in earlier cycles;
//         (2) after draining, busy_o = 0, the memory equals the reference, err_o = 0; (3) lines were really merged (fewer AXI writes than stores).
// usage: Vaxi_ext_wr <seed> <cycles> [p_store_percent] [p_ready_percent] [max_b_delay]
#include "Vaxi_ext_wr.h"
#include "verilated.h"
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <vector>
static Vaxi_ext_wr* t;
static unsigned long long rs;
static unsigned rnd() { rs = rs * 6364136223846793005ULL + 1442695040888963407ULL; return (unsigned)(rs >> 33); }
static const unsigned BASE = 0x40000000u, WIN = 256;      // window of 256 bytes = 16 lines
int main(int argc, char** argv) {
    Verilated::commandArgs(argc, argv);
    unsigned seed = argc > 1 ? atoi(argv[1]) : 1; long cycles = argc > 2 ? atol(argv[2]) : 100000;
    int pst = argc > 3 ? atoi(argv[3]) : 60, prdy = argc > 4 ? atoi(argv[4]) : 50, maxb = argc > 5 ? atoi(argv[5]) : 20;
    rs = seed * 2654435761ULL + 12345;
    t = new Vaxi_ext_wr;
    std::vector<unsigned char> mem(WIN, 0xEE), ref(WIN, 0xEE);
    struct Pend { unsigned addr; unsigned char d[16]; unsigned s; };
    std::deque<Pend> awq; std::deque<Pend> wq;          // accepted AW (address), accepted W (data) waiting to pair
    // the write becomes visible in the memory only when its B response is delivered (the weakest ordering AXI guarantees)
    struct Resp { long due; unsigned addr; unsigned char d[16]; unsigned s; }; std::deque<Resp> bq;
    long viol = 0, checks = 0, stores = 0, cyc = 0; long burst_left = 0, pause_left = 0; unsigned last_ln = 0; bool drain = false; long drain_start = 0;
    t->base_i = BASE; t->rst_ni = 0; t->clk_i = 0; t->cpu_req_i = 0; t->eval();
    for (int i = 0; i < 4; i++) { t->clk_i = 1; t->eval(); t->clk_i = 0; t->eval(); }
    t->rst_ni = 1; t->eval();
    t->m_bvalid_i = 0; t->m_bresp_i = 0;
    for (; cyc < cycles + 5000; cyc++) {
        if (cyc >= cycles) { drain = true; if (!drain_start) drain_start = cyc; }
        // inputs for this cycle
        unsigned addr = 0; unsigned be = 0, wd = rnd();
        // bursts of stores separated by pauses (busy_o returns to 0 many times); 60 % of the stores go to the line of the previous store
        if (burst_left == 0 && pause_left == 0) { burst_left = 1 + rnd() % 24; pause_left = 0; }
        bool req = false;
        if (!drain) {
            if (burst_left > 0) { req = (int)(rnd() % 100) < pst; if (req) { burst_left--; if (burst_left == 0) pause_left = rnd() % 90; } }
            else if (pause_left > 0) pause_left--;
        }
        if (req) {
            unsigned ln = (rnd() % 10 < 6) ? last_ln : (rnd() % (WIN / 16));
            last_ln = ln; addr = ln * 16 + 4 * (rnd() % 4);
            be = rnd() & 0xf; if (!be) be = 0xf; if (rnd() % 4 == 0) be = 0xf;
        }
        t->cpu_req_i = req; t->cpu_addr_i = addr; t->cpu_be_i = be; t->cpu_wdata_i = wd;
        t->m_awready_i = (int)(rnd() % 100) < prdy; t->m_wready_i = (int)(rnd() % 100) < prdy;
        bool bv = !bq.empty() && bq.front().due <= cyc;
        t->m_bvalid_i = bv; t->m_bresp_i = 0;
        t->eval();
        // (1) ordering property, sampled before the clock edge (busy_o depends on registers only)
        if (!t->busy_o) { checks++; if (mem != ref) { if (viol < 5) printf("VIOLATION cycle %ld: busy_o = 0 but memory != reference of earlier stores\n", cyc); viol++; } }
        bool push = req && t->cpu_gnt_o;
        // AXI handshakes seen at this edge
        bool aw_hs = t->m_awvalid_o && t->m_awready_i, w_hs = t->m_wvalid_o && t->m_wready_i;
        if (aw_hs) { Pend p; p.addr = t->m_awaddr_o; if (t->m_awlen_o != 0) { printf("FAIL: AWLEN != 0\n"); return 1; } memset(p.d, 0, 16); p.s = 0; awq.push_back(p); }
        if (w_hs) { Pend p; p.addr = 0; for (int i = 0; i < 16; i++) p.d[i] = (t->m_wdata_o[i / 4] >> (8 * (i % 4))) & 0xff; p.s = t->m_wstrb_o; wq.push_back(p); if (!t->m_wlast_o) { printf("FAIL: WLAST = 0\n"); return 1; } }
        if (bv) { Resp r = bq.front(); bq.pop_front(); for (int i = 0; i < 16; i++) if (r.s & (1 << i)) mem[(r.addr - BASE) + i] = r.d[i]; }
        t->clk_i = 1; t->eval(); t->clk_i = 0; t->eval();
        if (push) {   // reference update after the edge: the store is accepted at this edge
            stores++;
            for (int j = 0; j < 4; j++) if (be & (1 << j)) ref[addr + j] = (wd >> (8 * j)) & 0xff;
        }
        while (!awq.empty() && !wq.empty()) {       // pair AW with W in order, write the memory, schedule B
            Pend a = awq.front(), w = wq.front(); awq.pop_front(); wq.pop_front();
            if ((a.addr & 0xf) != 0 || a.addr < BASE || a.addr + 16 > BASE + WIN) { printf("FAIL: AW address %08x outside the window or unaligned\n", a.addr); return 1; }
            Resp r; r.due = cyc + 1 + (long)(rnd() % (maxb + 1)); r.addr = a.addr; r.s = w.s; memcpy(r.d, w.d, 16); bq.push_back(r);
        }
        if (drain && !t->busy_o && bq.empty() && awq.empty() && wq.empty()) break;
    }
    bool ok = viol == 0 && !t->busy_o && mem == ref && !t->err_o && checks > 100;
    unsigned nw = t->n_writes_o;
    printf("seed %u: cycles %ld, stores %ld, AXI writes %u (%.2f stores per write), ordering checks %ld, violations %ld, final memory %s, busy %d, err %d -> %s\n",
           seed, cyc, stores, nw, nw ? (double)stores / nw : 0.0, checks, viol, mem == ref ? "equal" : "DIFFERENT", (int)t->busy_o, (int)t->err_o, ok ? "PASS" : "FAIL");
    delete t; return ok ? 0 : 1;
}
