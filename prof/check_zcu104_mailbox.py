#!/usr/bin/env python3
"""E77 record gate. Board execution is separately pending, never inferred from RTL/fake tests."""
import argparse
import hashlib
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'prof/zcu104_mailbox_run.json'
SOURCES=('acc/tb_zcu_mailbox/probe.S','acc/tb_zcu_mailbox/tb.cpp','acc/tb_zcu_mailbox/run.sh',
 'acc/tb_ddr_board/tb.cpp','acc/tb_ddr_board/probe.S','acc/tb_ddr_board/probe.ld',
 'acc/chip_axi_ddr_board_top.sv','acc/ddr_board_guard.sv','acc/axi_ext_rd.sv','acc/axi_ext_wr.sv',
 'pynq/zcu104_mailbox.py','pynq/test_zcu104_mailbox.py','pynq/pack_zcu104_mailbox.py',
 'pynq/ddr_board.py','pynq/run_chip_ddr.py','prof/check_zcu104_mailbox.py')
FAULTS=('XOR','ACK','OUT','STRIDE','BOUND')
def snap():return {p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in SOURCES}

def main():
    p=argparse.ArgumentParser();p.add_argument('action',choices=('prepare','record'));p.add_argument('--work',type=Path,required=True);a=p.parse_args()
    if a.action=='prepare':
        if a.work.exists():raise ValueError('new work directory required')
        a.work.mkdir(parents=True);ART.unlink(missing_ok=True)
        (a.work/'source_before.json').write_text(json.dumps(snap(),indent=2)+'\n');return
    assert json.loads((a.work/'source_before.json').read_text())==snap(),'sources changed since prepare'
    rtl=a.work/'rtl'
    assert 'PASS ZCU104 mailbox real-RTL cases=18 payload_words=17112 checks=234005 cycles=276325' in (rtl/'normal.out').read_text()
    assert 'checks=414 cycles=2626' in (rtl/'e51.out').read_text()
    for f in FAULTS:
        s=(rtl/f'mut_{f}.out').read_text();assert s.startswith('FAIL mailbox ') and 'progress bound' not in s and 'firmware DONE' not in s
    host=(a.work/'host.out').read_text();assert 'Ran 15 tests' in host and host.rstrip().endswith('OK')
    assert 'PASS host semantic mutations=5' in (a.work/'host_mut.out').read_text()
    assert 'DETECTED removed SIGTERM handler' in (a.work/'signal.out').read_text()
    legacy=json.loads((a.work/'legacy_hwh'/'hwh_check.json').read_text());assert legacy['ddr1_candidate_present'] is False and legacy['mmio_accessed'] is False
    local=json.loads((a.work/'inventory'/'inventory.json').read_text());assert not local['zcu104_recognized'] and not local['mmio_accessed']
    result=dict(experiment='E77',scope='ZCU104 preparation: real RV32/DDR1 RTL with simulated DDR, offline host and HWH gates; not a board run',
        normal_rtl_cases=15,invalid_mailbox_rtl_cases=3,payload_u32_words=17112,rtl_checks=234005,
        existing_stop_drain_rtl_checks=414,firmware_mutations_detected=list(FAULTS),host_unittests=15,
        host_bad_result_modes=7,existing_host_mutations=5,removed_signal_handler_detected=True,
        existing_local_hwh_ddr1_compatible=False,legacy_hwh_sha256=legacy['hwh_sha256'],
        accelerator_read_counter_excludes_cpu=True,source_sha256=snap(),
        actual_board_executed=False,new_bitstream_generated=False,physical_two_phy_verified=False,
        physical_h_measured=False,model_accuracy_or_tps_verified=False,production_rtl_changed=False,quick_rerun=False,
        remaining=['board connection or operator inventory','matching DDR1 bit/hwh and final setup/hold','actual PS/private-DDR/RV32 logical mailbox run'],
        build_resource_observation=dict(free_physical_KiB=1631088,free_virtual_KiB=1603372,vivado_processes=0,sleep_AC_DC_seconds=0,
           vivado_build_started=False,reason='free memory below historical approximately13GB Vivado footprint'))
    ART.write_text(json.dumps(result,indent=2)+'\n')
    print('PASS E77 real RTL mailbox18/words17112/checks234005; E51 STOP/drain414; firmware mutations5')
    print('PASS host15/7 bad-result modes/existinghostmut5/SIGTERMfault; legacyhwh rejected before MMIO; source16 hashes')
    print('CPU-only read-burst CSR is accelerator-only and may be0; initial incorrect test assertion preserved separately.')
    print('OPEN real ZCU104 execution: no board endpoint supplied, local bit/hwh is legacy on-chip, DDR1 build not started (Windows free RAM1631088KiB vs historical13GB footprint).')
    print('No PL programming, MMIO or real board access, dual-PHY proof, physical h, model accuracy/tps, new RTL or production change; quick not rerun.')

if __name__=='__main__':main()
