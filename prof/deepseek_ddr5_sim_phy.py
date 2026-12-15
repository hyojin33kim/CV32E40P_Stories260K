"""Simulation-only serial deskew for the pinned DDR5 PHY; no ASIC IO model.

Each delay is one serial data UI. Delay DQ, mask and their output enables
together. Expected payloads and DRAM model latencies are never modified.
"""
from migen import Signal, ResetSignal
from litedram.phy.ddr5.simphy import DDR5SimPHY


class DeskewDDR5SimPHY(DDR5SimPHY):
    def __init__(self, *, tx_delay_ui=0, rx_delay_ui=0, **kwargs):
        self.tx_delay_ui = tx_delay_ui
        self.rx_delay_ui = rx_delay_ui
        self.reset_release = Signal()
        super().__init__(**kwargs)

    def ser(self, *, i, o, clk, name='', **kwargs):
        if name == 'reset_n':
            raw_reset = Signal.like(o)
            super().ser(i=i, o=raw_reset, clk=clk, name=name, **kwargs)
            # Physical reset remains asserted during chip/fixture reset. This
            # prevents the upstream serializer's all-ones initial word pulse.
            self.comb += o.eq(raw_reset & self.reset_release & ~ResetSignal('sys'))
            return
        delay = self.tx_delay_ui if name.startswith(('dq_o', 'dm_n_o', 'dq_oe', 'dm_n_oe')) else 0
        raw = Signal.like(o) if delay else o
        super().ser(i=i, o=raw, clk=clk, name=name, **kwargs)
        signal = raw
        for _ in range(delay):
            next_signal = Signal.like(o)
            getattr(self.sync, clk).__iadd__(next_signal.eq(signal))
            signal = next_signal
        if delay:
            self.comb += o.eq(signal)

    def des(self, *, i, o, clk, name='', **kwargs):
        delay = self.rx_delay_ui if name.startswith(('dq_i', 'dqs_t_i', 'dqs_c_i')) else 0
        signal = i
        for _ in range(delay):
            next_signal = Signal.like(i)
            getattr(self.sync, clk).__iadd__(next_signal.eq(signal))
            signal = next_signal
        super().des(i=signal, o=o, clk=clk, name=name, **kwargs)
