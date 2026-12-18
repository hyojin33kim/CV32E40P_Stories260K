"""Narrow, fail-closed fixes for pinned simulation-PHY mask transport.

Original BSD-2-Clause implementation remains in the external pinned package.
No controller/DRAM expected-value changes. Only used by this x8 fixture.
"""
import inspect


def enable_x8_mask_transport(*, fifo_read=True, mask_width=True):
    import litedram.phy.ddr5.BasePHYDQInterfaces as interfaces
    original_layout = interfaces.BasePHYDQPhyOutput.data_layout
    def layout(nphases, dq_dqs_ratio):
        return [(name, 2 if name == 'wrdata_mask' else size)
                for name, size in original_layout(nphases, dq_dqs_ratio)]
    if mask_width:
        interfaces.BasePHYDQPhyOutput.data_layout = staticmethod(layout)
    import importlib
    module = importlib.import_module('litedram.phy.ddr5.BasePHYDMPath')
    source = inspect.getsource(module)
    marker = '        wr_dm               = Signal(2*nphases)'
    assert source.count(marker) == 1, 'pinned DM-path source changed'
    if fifo_read:
        source = source.replace(marker,
            '        self.comb += If(wr_data_index > 0,\n'
            '            wr_fifo.re.eq(reduce(or_, wrdata_en.taps[wr_data_index - 1])))\n\n' + marker)
    namespace = dict(module.__dict__)
    exec(compile(source, '<pinned-DDR5-DM-read-enable-fix>', 'exec'), namespace)
    import litedram.phy.ddr5.basephy as basephy
    basephy.BasePHYDMPath = namespace['BasePHYDMPath']
