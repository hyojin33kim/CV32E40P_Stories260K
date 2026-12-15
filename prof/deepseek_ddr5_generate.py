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
    parser.add_argument('--write-latency', type=int, default=20)
    args = parser.parse_args()
    # This historical LiteX tracer predates Python 3.12 bytecode. CSR names
    # are irrelevant here: storage inputs are explicitly named below, no CSR map.
    import litex.soc.interconnect.csr as csr
    serial = itertools.count()
    def name_compat(name):
        return name or f'fixture_csr_{next(serial)}'
    csr.get_obj_var_name = name_compat
    from migen import Module, Signal, ClockDomain, ClockSignal, ResetSignal
    from migen.fhdl import verilog
    from litedram.core import LiteDRAMCore
    from litedram.core.controller import ControllerSettings
    from litedram.modules import DDR5SimX8
    from litedram.common import GeomSettings
    from litedram.phy.ddr5.simphy import DDR5SimPHY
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
    phy = DDR5SimPHY(sys_clk_freq=freq, aligned_reset_zero=True,
        masked_write=True, dq_dqs_ratio=8, databits=8,
        with_sub_channels=False, direct_control=True,
        default_read_latency=args.read_latency, default_write_latency=args.write_latency)
    top.submodules.phy = phy
    settings = ControllerSettings()
    settings.with_refresh = True
    core = LiteDRAMCore(phy, module, freq, controller_settings=settings)
    top.submodules.core = core
    port = core.crossbar.get_port(data_width=64)
    for label, endpoint, fields in [('cmd', port.cmd, ['valid', 'ready', 'we', 'addr']),
            ('wdata', port.wdata, ['valid', 'ready', 'data', 'we']),
            ('rdata', port.rdata, ['valid', 'ready', 'data'])]:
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
    for name, pin in [('sys4x_p_dimm', phy.pads.ck_t), ('sys4x_n_dimm', phy.pads.ck_c)]:
        setattr(top.clock_domains, 'cd_' + name, ClockDomain(name))
        top.comb += [ClockSignal(name).eq(pin), ResetSignal(name).eq(~phy.pads.reset_n)]
    # Pre-apply the pinned init generator's MR values; no BIOS/reset/training.
    _, _, _, _, mr = get_ddr5_phy_init_sequence(phy.settings, module.timing_settings)
    regs = dict(mr) if isinstance(mr, dict) else {}
    regs[2] = regs.get(2, 0) | 4  # explicit 1N mode, matching skip-CSCA fixture
    dram = DDR5SDRAMSimulationModel(phy.pads, sys_clk_freq=freq,
        cl=phy.settings.cl, cwl=phy.settings.cwl, log_level='all=DEBUG',
        geom_settings=module.geom_settings, dq_dqs_ratio=8,
        n1_mode_select=1, skip_fsm_to_stage=7, sdram_reg_setup=regs)
    top.submodules.dram = dram
    top.comb += phy.pads.alert_n.eq(dram.alert_n)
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
    result = verilog.convert(fragment, ios=ios, name='ddr5_fixture')
    result.write(str(args.out / 'ddr5_fixture.v'))
    (args.out / 'fixture.json').write_text(json.dumps(dict(
        clocks=names, controls=controls, cl=phy.settings.cl, cwl=phy.settings.cwl,
        read_latency=phy.settings.read_latency, mr=regs,
        fixture_read_latency=args.read_latency, fixture_write_latency=args.write_latency,
        fixture_bytes=134217728, unsigned_reset_normalizations=normalized,
        accelerated_init=True, reset_training_verified=False), indent=2)+'\n')
    print('GENERATED DDR5 controller + simulation PHY + pin-level DRAM model')


if __name__ == '__main__':
    main()
