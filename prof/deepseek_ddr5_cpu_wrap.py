"""Connect the common CPU/memory RTL top to the real E85 DDR5 backend."""
from pathlib import Path
from deepseek_ddr5_dma_wrap import ports


def write_cpu_wrapper(folder):
    root=Path(__file__).resolve().parents[1]
    public=[];wires=[];ddr=[];system=[]
    for dr,w,n in ports((folder/'ddr5_axi_fixture.sv').read_text()):
        if n.startswith('s_'):
            bus='ddr_'+n[2:];wires.append(f'wire {w} {bus};');ddr.append(f'.{n}({bus})')
        else:
            public.append(f'{dr} wire {w} {n}');ddr.append(f'.{n}({n})')
    observed=['epoch_o','dma_owned_o','protocol_fault_o','fabric_fault_o','sram_fault_o','dma_ddr_reads_o','dma_ddr_writes_o','dma_sram_reads_o','dma_sram_writes_o']
    for dr,w,n in ports((root/'acc/deepseek_control/r0_cpu_memory_subsystem.sv').read_text()):
        if n=='clk_i':expr='sys_clk'
        elif n=='rst_ni':expr='~sys_rst'
        elif n=='mem_ready_i':expr='mem_ready'
        elif n=='dma_permit_i':expr="1'b1"
        elif n=='bus_isolated_i':expr="1'b0"
        elif n.startswith('d_'):expr='ddr_'+n[2:]
        else:
            expr='observe_'+n if n in observed else n
            public.append(f'{dr} wire {w} {expr}')
        system.append(f'.{n}({expr})')
    public.extend(['input wire [2:0] sram_peek_bank','input wire [10:0] sram_peek_word','output reg [31:0] sram_peek_data',
                   'output wire cq_valid','output wire cq_ready'])
    peek=['assign cq_valid=system.cpl_valid_o;','assign cq_ready=system.cpl_ready_i;','always_comb begin','sram_peek_data=0;','case(sram_peek_bank)']
    for bank in range(5):
        memory=f'system.memory.local_store.memory_backend.g_bank[{bank}].storage.memory'
        value=f'{memory}[sram_peek_word]' if bank<4 else f'(sram_peek_word<64 ? {memory}[sram_peek_word[5:0]] : 32\'d0)'
        peek.append(f'3\'d{bank}: sram_peek_data={value};')
    peek.extend(['default:sram_peek_data=0;','endcase','end'])
    (folder/'ddr5_cpu_fixture.sv').write_text('module ddr5_cpu_fixture(\n'+',\n'.join(public)+'\n);\n'+'\n'.join(wires)+'\nddr5_axi_fixture ddr(\n'+',\n'.join(ddr)+'\n);\nr0_cpu_memory_subsystem system(\n'+',\n'.join(system)+'\n);\n'+'\n'.join(peek)+'\nendmodule\n')
