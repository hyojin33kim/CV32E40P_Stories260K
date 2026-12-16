#!/usr/bin/env python3
"""Standalone, accelerated-init DDR5 simulation fixture; never an ASIC PHY.

Run with the isolated pinned-source venv. Generated RTL stays outside Git.
"""
import argparse
import itertools
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--read-latency', type=int, default=22)
    parser.add_argument('--write-latency', type=int, default=19)
    parser.add_argument('--tx-delay-ui', type=int, choices=[0, 1], default=1)
    parser.add_argument('--rx-delay-ui', type=int, choices=[0, 1], default=1)
    parser.add_argument('--fault-mask-fifo', action='store_true')
    parser.add_argument('--fault-mask-width', action='store_true')
    parser.add_argument('--axi', action='store_true')
    parser.add_argument('--dma', action='store_true')
    args = parser.parse_args()
    if args.dma:
        args.axi=True
    # This historical LiteX tracer predates Python 3.12 bytecode. CSR names
    # are irrelevant here: storage inputs are explicitly named below, no CSR map.
    import litex.soc.interconnect.csr as csr
    serial = itertools.count()
    def name_compat(name):
        return name or f'fixture_csr_{next(serial)}'
    csr.get_obj_var_name = name_compat
    from deepseek_ddr5_compat import enable_x8_mask_transport
    enable_x8_mask_transport(fifo_read=not args.fault_mask_fifo, mask_width=not args.fault_mask_width)
    import random
    random.seed(1)  # deterministic inactive training-model parameters
    from migen import Module, Signal, ClockDomain, ClockSignal, ResetSignal, Memory, Array, Cat
    from migen.fhdl import verilog
    from litedram.core import LiteDRAMCore
    from litedram.core.controller import ControllerSettings
    from litedram.modules import DDR5SimX8
    from litedram.common import GeomSettings
    from litedram.phy.ddr5.sdram_simulation_model import DDR5SDRAMSimulationModel
    from litedram.init import get_ddr5_phy_init_sequence

    top = Module()
    ios = set()
    names = ['sys', 'sys2x', 'sys4x', 'sys4x_ddr', 'sys4x_180',
             'sys4x_180_ddr', 'sys2x_90', 'sys4x_90', 'sys4x_90_ddr', 'sys8x_ddr']
    for name in names:
        cd = ClockDomain(name)
        setattr(top.clock_domains, 'cd_' + name, cd)
        ios.update([cd.clk, cd.rst])
    freq = 250e6
    module = DDR5SimX8(freq, '1:4')
    # Keep address bit 11: DDR5 bankmachine encodes active-low AP there.
    # Reducing rowbits below 12 silently truncates AP in controller.dfi.address.
    # 4096 rows, all 32 banks and 1024 columns: 128 MiB simulation fixture.
    module.geom_settings = GeomSettings(bankbits=5, rowbits=12, colbits=10)
    from deepseek_ddr5_sim_phy import DeskewDDR5SimPHY
    phy = DeskewDDR5SimPHY(sys_clk_freq=freq, aligned_reset_zero=True,
        masked_write=True, dq_dqs_ratio=8, databits=8,
        with_sub_channels=False, direct_control=True,
        default_read_latency=args.read_latency, default_write_latency=args.write_latency,
        tx_delay_ui=args.tx_delay_ui, rx_delay_ui=args.rx_delay_ui)
    top.submodules.phy = phy
    phy.reset_release.name_override = 'cfg_phy_reset_release'
    ios.add(phy.reset_release)
    settings = ControllerSettings()
    settings.with_refresh = True
    core = LiteDRAMCore(phy, module, freq, controller_settings=settings)
    top.submodules.core = core
    port = core.crossbar.get_port(data_width=128 if args.axi else 64)
    endpoints = [('cmd',port.cmd,['valid','ready','we','addr']),
                 ('wdata',port.wdata,['valid','ready','data','we']),
                 ('rdata',port.rdata,['valid','ready','data'])]
    if args.axi:
        from litedram.frontend.axi import LiteDRAMAXIPort, LiteDRAMAXI2Native
        axi = LiteDRAMAXIPort(data_width=128,address_width=64,id_width=4)
        top.submodules.axi_frontend = LiteDRAMAXI2Native(axi,port,
            w_buffer_depth=4,r_buffer_depth=4,base_address=0x100000000)
        from migen import If
        reserved = Signal(8,name='mon_reserved_reads')
        peak = Signal(8,name='mon_peak_reads')
        read_issue = port.cmd.valid & port.cmd.ready & ~port.cmd.we
        read_finish = axi.r.valid & axi.r.ready
        top.sync += If(read_issue & ~read_finish,
            reserved.eq(reserved+1), If(reserved>=peak,peak.eq(reserved+1))
        ).Elif(read_finish & ~read_issue,reserved.eq(reserved-1))
        ios.update([reserved,peak])
        endpoints = []
        for channel in ['aw','ar','w','b','r']:
            fields = ['valid','ready'] + {
                'aw':['addr','len','size','burst','id','lock'],
                'ar':['addr','len','size','burst','id','lock'],
                'w':['data','strb','last'],'b':['id','resp'],
                'r':['data','last','id','resp']}[channel]
            endpoints.append(('b_'+channel,getattr(axi,channel),fields))
    for label, endpoint, fields in endpoints:
        for field in fields:
            sig = getattr(endpoint, field)
            sig.name_override = label + '_' + field
            ios.add(sig)
    # All storage registers are explicit fixture inputs, initial values exported.
    controls = {}
    for key, obj in phy.CSRs.items():
        if isinstance(obj, csr.CSRStorage):
            # CSRBank normally collects these field-decode assignments. Only
            # collect decode here; register storage is driven by fixture inputs.
            top.comb += obj._fragment.comb
            name = 'cfg_phy_' + key.lstrip('_')
            obj.storage.name_override = name
            ios.add(obj.storage)
            controls[name] = int(obj.storage.reset.value)
        elif isinstance(obj, csr.CSR):
            name = 'cfg_phy_' + key.lstrip('_')
            obj.re.name_override = name
            ios.add(obj.re)
            controls[name] = 0
    core.dfii._control.storage.name_override = 'cfg_dfii_control'
    top.comb += core.dfii._control._fragment.comb
    ios.add(core.dfii._control.storage)
    controls['cfg_dfii_control'] = 9  # hardware control, reset_n high, 1N mode
    injector = core.dfii.cmdinjector
    for key in ['_command_storage', '_phase_addr', '_store_continuous_cmd', '_issue_command']:
        obj = getattr(injector, key)
        sig = obj.storage if isinstance(obj, csr.CSRStorage) else obj.re
        sig.name_override = 'cfg_init_' + key.lstrip('_')
        ios.add(sig)
        if isinstance(obj, csr.CSRStorage):
            top.comb += obj._fragment.comb
    for name, pin in [('sys4x_p_dimm', phy.pads.ck_t), ('sys4x_n_dimm', phy.pads.ck_c)]:
        setattr(top.clock_domains, 'cd_' + name, ClockDomain(name))
        top.comb += [ClockSignal(name).eq(pin), ResetSignal(name).eq(~phy.pads.reset_n)]
    # Pre-apply the pinned init generator's MR values; no BIOS/reset/training.
    _, _, _, _, mr = get_ddr5_phy_init_sequence(phy.settings, module.timing_settings)
    regs = dict(mr) if isinstance(mr, dict) else {}
    regs[2] = regs.get(2, 0) | 4  # explicit 1N mode, matching skip-CSCA fixture
    dram = DDR5SDRAMSimulationModel(phy.pads, sys_clk_freq=freq,
        cl=phy.settings.cl, cwl=phy.settings.cwl, log_level='all=INFO',
        geom_settings=module.geom_settings, dq_dqs_ratio=8,
        n1_mode_select=1, skip_fsm_to_stage=7, sdram_reg_setup=regs)
    top.submodules.dram = dram
    top.comb += phy.pads.alert_n.eq(dram.alert_n)
    # Passive observers: separate asynchronous read ports, no write drivers.
    memories = sorted((m for m in dram.data._fragment.specials if isinstance(m, Memory)),
                      key=lambda m: m.duid)
    peek_addr = Signal(22, name='peek_addr')
    peek_bank = Signal(5, name='peek_bank')
    peek_data = Signal(8, name='peek_data')
    ports = [memory.get_port(async_read=True) for memory in memories]
    top.specials += ports
    top.comb += [p.adr.eq(peek_addr) for p in ports]
    top.comb += peek_data.eq(Array(p.dat_r for p in ports)[peek_bank])
    ios.update([peek_addr, peek_bank, peek_data])
    for name in ['dq', 'dm_n', 'dq_oe', 'ck_t', 'cs_n', 'ca']:
        sig = Signal(len(getattr(phy.pads, name)), name='trace_'+name)
        top.comb += sig.eq(getattr(phy.pads, name))
        ios.add(sig)
    trace_masked = Signal(name='trace_masked')
    top.comb += trace_masked.eq(dram.data.dq_wr.masked)
    ios.add(trace_masked)
    for name, expr, width in [('wmask',Cat(p.wrdata_mask for p in phy.dfi.phases),8),
                             ('fifo_mask',dram.cmd.data.source.masked,1)]:
        sig=Signal(width,name='trace_'+name)
        top.comb += sig.eq(expr)
        ios.add(sig)
    args.out.mkdir(parents=True, exist_ok=True)
    # Pinned Migen emits invalid 8'd-1 for an unsigned all-ones PHY reset.
    # Normalize only unsigned negative reset constants, preserving every bit.
    from migen.fhdl.tools import list_signals
    fragment = top.get_fragment()
    normalized = 0
    for signal in list_signals(fragment):
        if not signal.signed and signal.reset.value < 0:
            signal.reset.value &= (1 << len(signal)) - 1
            normalized += 1
    module_name = 'ddr5_backend' if args.axi else 'ddr5_fixture'
    result = verilog.convert(fragment, ios=ios, name=module_name)
    result.write(str(args.out / (module_name+'.v')))
    if args.axi:
        from deepseek_ddr5_axi_wrap import write_wrapper
        write_wrapper(str(result),args.out/'ddr5_axi_fixture.sv')
        if args.dma:
            from deepseek_ddr5_dma_wrap import write_dma_wrapper
            write_dma_wrapper(args.out)
    (args.out / 'fixture.json').write_text(json.dumps(dict(
        clocks=names, controls=controls, cl=phy.settings.cl, cwl=phy.settings.cwl,
        read_latency=phy.settings.read_latency, mr=regs,
        fixture_read_latency=args.read_latency, fixture_write_latency=args.write_latency,
        tx_delay_ui=args.tx_delay_ui, rx_delay_ui=args.rx_delay_ui,
        mask_fifo_read_fix=not args.fault_mask_fifo, mask_width_fix=not args.fault_mask_width,
        fixture_bytes=134217728, unsigned_reset_normalizations=normalized,
        axi128=args.axi, address_width=64 if args.axi else 24,
        axi_fifo_depth=4 if args.axi else None,
        dma_sram=args.dma,
        accelerated_init=True, reset_training_verified=False), indent=2)+'\n')
    print('GENERATED DDR5 controller + simulation PHY + pin-level DRAM model')


if __name__ == '__main__':
    main()
