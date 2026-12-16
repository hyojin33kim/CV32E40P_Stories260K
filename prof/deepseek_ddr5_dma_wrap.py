"""Structural simulation fixture for actual R0 DMA/DDR5/generic SRAM."""
import re
from pathlib import Path


def ports(source):
    header=source[:source.index(');')]
    return re.findall(r'\b(input|output)(?:\s+(?:wire|reg|logic))?\s*(\[[^\]]+\])?\s*(\w+)',header)


def write_dma_wrapper(folder):
    root=Path(__file__).resolve().parents[1]
    public=[];wires=[];ddr=[];fabric=[]
    for direction,width,name in ports((folder/'ddr5_axi_fixture.sv').read_text()):
        if name.startswith('s_'):
            wire='ddr_'+name[2:]
            wires.append(f'wire {width} {wire};')
            ddr.append(f'.{name}({wire})')
        else:
            public.append(f'{direction} wire {width} {name}')
            ddr.append(f'.{name}({name})')
    for direction,width,name in ports((root/'acc/deepseek_mem/r0_ddr_sram_subsystem.sv').read_text()):
        if name=='clk_i':expr='sys_clk'
        elif name=='rst_ni':expr='~sys_rst'
        elif name=='mem_ready_i':expr='mem_ready'
        elif name.startswith('d_'):expr='ddr_'+name[2:]
        else:
            expr='s_'+name[2:] if name.startswith('h_') else name
            public.append(f'{direction} wire {width} {expr}')
        fabric.append(f'.{name}({expr})')
    public.extend(['input wire [2:0] sram_peek_bank','input wire [10:0] sram_peek_word',
                   'output reg [31:0] sram_peek_data'])
    peek=['always_comb begin','sram_peek_data=0;','case(sram_peek_bank)']
    for bank in range(5):
        memory=f'fabric.local_store.memory_backend.g_bank[{bank}].storage.memory'
        value=f'{memory}[sram_peek_word]' if bank<4 else f'(sram_peek_word<64 ? {memory}[sram_peek_word[5:0]] : 32\'d0)'
        peek.append(f'3\'d{bank}: sram_peek_data={value};')
    peek.extend(['default:sram_peek_data=0;','endcase','end'])
    text='module ddr5_dma_fixture(\n'+',\n'.join(public)+'\n);\n'+'\n'.join(wires)
    text+='\nddr5_axi_fixture ddr(\n'+',\n'.join(ddr)+'\n);\n'
    text+='r0_ddr_sram_subsystem fabric(\n'+',\n'.join(fabric)+'\n);\n'+'\n'.join(peek)+'\nendmodule\n'
    (folder/'ddr5_dma_fixture.sv').write_text(text)
