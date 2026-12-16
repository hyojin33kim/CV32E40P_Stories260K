"""Generate a structural fixture: AXI guard -> real LiteDRAM DDR5 backend."""
import re


def write_wrapper(source, destination):
    header = source[:source.index(');')]
    ports = re.findall(r'\b(input|output)(?:\s+(?:wire|reg))?\s*(\[[^\]]+\])?\s*(\w+)', header)
    assert ports and any(name == 'b_aw_addr' and width == '[63:0]' for _,width,name in ports)
    public = []
    wires = []
    backend = []
    guard = ['.clk(sys_clk)', '.rst(sys_rst)', '.mem_ready(mem_ready)']
    taps = []
    for direction, width, name in ports:
        backend.append(f'.{name}({name})')
        if name.startswith('b_'):
            wires.append(f'wire {width} {name};')
            external = 's_' + name[2:]
            public.append(f'{direction} wire {width} {external}')
            guard.extend([f'.{name}({name})',f'.{external}({external})'])
            if name.startswith(('b_aw_','b_w_','b_ar_')):
                tap='tap_'+name[2:]
                public.append(f'output wire {width} {tap}')
                taps.append(f'assign {tap}={name};')
        else:
            public.append(f'{direction} wire {width} {name}')
    public.append('input wire mem_ready')
    for name in ['mon_aw_count','mon_ar_count','mon_w_count','mon_backend_w_stall']:
        public.append('output wire [31:0] '+name)
        guard.append(f'.{name}({name})')
    destination.write_text('module ddr5_axi_fixture(\n'+',\n'.join(public)+'\n);\n'+
        '\n'.join(wires+taps)+'\nddr5_backend backend(\n'+',\n'.join(backend)+'\n);\n'+
        'axi_ddr_guard guard(\n'+',\n'.join(guard)+'\n);\nendmodule\n')
