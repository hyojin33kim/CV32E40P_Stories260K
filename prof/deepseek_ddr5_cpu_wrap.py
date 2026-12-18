"""Connect the common CPU/memory RTL top to the real E85 DDR5 backend."""
from pathlib import Path
from deepseek_ddr5_dma_wrap import ports


def write_cpu_wrapper(folder, reset_test=False):
    root=Path(__file__).resolve().parents[1]
    public=[];wires=[];ddr=[];system=[]
    for dr,w,n in ports((folder/'ddr5_axi_fixture.sv').read_text()):
        if n.startswith('s_'):
            bus='ddr_'+n[2:];wires.append(f'wire {w} {bus};')
            if reset_test and n in ('s_b_valid','s_b_ready','s_r_valid','s_r_ready'):
                raw=bus+'_raw';wires.append(f'wire {w} {raw};');ddr.append(f'.{n}({raw})')
                gate='allow_b' if '_b_' in n else 'allow_r'
                wires.append(f'assign {bus}={raw}&&{gate};' if dr=='output' else f'assign {raw}={bus}&&{gate};')
            else:ddr.append(f'.{n}({bus})')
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
    if reset_test:
        public.extend(['input wire allow_b','input wire allow_r'])
        probes={'bridge_state':('[2:0]','system.control.state_q'),'bridge_quiet':('','system.bridge_quiet'),
                'fabric_quiet':('','system.fabric_quiet_o'),'sram_quiet':('','system.sram_quiet_o'),'r0_quiet':('','system.quiescent_o'),
                'cpu_held':('','system.warm_block'),'desc_magic':('[31:0]','system.control.desc_q[31:0]'),
                'dma_ar_valid':('','system.memory.r_ar_valid'),'dma_ar_ready':('','system.memory.r_ar_ready'),
                'host_aw_valid':('','system.h_aw_valid'),'host_aw_ready':('','system.h_aw_ready'),
                'host_ar_valid':('','system.h_ar_valid'),'host_ar_ready':('','system.h_ar_ready'),
                'host_aw_addr':('[63:0]','system.h_aw_addr'),'host_ar_addr':('[63:0]','system.h_ar_addr'),
                'cmd_valid':('','system.cmd_valid_i'),'ddr_r_pending':('','ddr_r_valid_raw'),'ddr_b_pending':('','ddr_b_valid_raw')}
        for name,(width,expr) in probes.items():
            public.append(f'output wire {width} probe_{name}');wires.append(f'assign probe_{name}={expr};')
    peek=['assign cq_valid=system.cpl_valid_o;','assign cq_ready=system.cpl_ready_i;','always_comb begin','sram_peek_data=0;','case(sram_peek_bank)']
    for bank in range(5):
        memory=f'system.memory.local_store.memory_backend.g_bank[{bank}].storage.memory'
        value=f'{memory}[sram_peek_word]' if bank<4 else f'(sram_peek_word<64 ? {memory}[sram_peek_word[5:0]] : 32\'d0)'
        peek.append(f'3\'d{bank}: sram_peek_data={value};')
    peek.extend(['default:sram_peek_data=0;','endcase','end'])
    (folder/'ddr5_cpu_fixture.sv').write_text('module ddr5_cpu_fixture(\n'+',\n'.join(public)+'\n);\n'+'\n'.join(wires)+'\nddr5_axi_fixture ddr(\n'+',\n'.join(ddr)+'\n);\nr0_cpu_memory_subsystem system(\n'+',\n'.join(system)+'\n);\n'+'\n'.join(peek)+'\nendmodule\n')
