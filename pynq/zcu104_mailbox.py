#!/usr/bin/env python3
"""ZCU104 DDR1 PS->RV32->PS mailbox smoke. Never programs or resets the PL.
Logical ownership on ONE PS DDRC/PHY, not physical two-PHY DDR handoff.
"""
import argparse
import hashlib
import json
from pathlib import Path
import signal
import time
import xml.etree.ElementTree as ET
import ddr_board as d
from run_chip_ddr import hold_until_safe

HEADER=0x1000;INPUT=0x2000;OUTPUT=0x10000;MAX_WORDS=5120
MAILBOX_MAGIC=0x4d424f58;DONE_MAGIC=0x77dd0001

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def inventory(root=Path('/')):
    def read(name):
        p=root/name
        try:return p.read_bytes().replace(b'\0',b' ').decode(errors='replace').strip()
        except OSError:return None
    model=read('sys/firmware/devicetree/base/model');compatible=read('sys/firmware/devicetree/base/compatible')
    result=dict(device_tree_model=model,compatible=compatible,zcu104_recognized='zcu104' in ((model or '')+' '+(compatible or '')).lower(),
        fpga_manager_state=read('sys/class/fpga_manager/fpga0/state'),mmio_accessed=False,fabric_programmed=False,
        physical_two_phy_handoff_verified=False,actual_board_test_executed=False)
    try:
        from pynq import PL
        result['pynq_metadata_available']=True
        result['loaded_bitfile_name']=Path(PL.bitfile_name).name if PL.bitfile_name else None
        result['ip_dict']={k:{x:v.get(x) for x in ('phys_addr','addr_range','type')} for k,v in PL.ip_dict.items()}
    except Exception as e:
        result['pynq_metadata_available']=False;result['metadata_error_type']=type(e).__name__
    return result


def check_hwh(path,ip=None):
    modules=[dict(instance=e.get('INSTANCE'),full_name=e.get('FULLNAME'),module=e.get('MODTYPE')) for e in ET.parse(path).getroot().iter('MODULE')]
    candidates=[r for r in modules if r['module']=='chip_axi_ddr_board_wrap' and (ip is None or ip in (r['instance'],(r['full_name'] or '').lstrip('/')))]
    return dict(hwh_sha256=sha(path),ddr1_module_candidates=candidates,ddr1_candidate_present=len(candidates)==1,
        loaded_hardware_verified=False,abi_read=False,mmio_accessed=False,fabric_programmed=False)


def make_image(code,n,epoch):
    if type(n)!=int or not 1<=n<=MAX_WORDS or type(epoch)!=int or not 0<epoch<2**32:raise ValueError('mailbox shape/epoch')
    if not code or len(code)>d.CODE-0x80:raise ValueError('firmware size')
    image=bytearray(d.IMEM+d.CODE);image[:d.WIN]=b'\x6d'*d.WIN
    def put(a,v):image[a:a+4]=v.to_bytes(4,'little')
    put(HEADER,MAILBOX_MAGIC);put(HEADER+4,epoch);put(HEADER+8,n)
    for i in range(n):put(INPUT+4*i,((epoch*1664525+1013904223)&0xffffffff)^((i*0x9e3779b9)&0xffffffff))
    image[d.IMEM+0x80:d.IMEM+0x80+len(code)]=code
    return bytes(image)


def expected_ddr(image):
    out=bytearray(image[:d.WIN]);epoch=int.from_bytes(out[HEADER+4:HEADER+8],'little');n=int.from_bytes(out[HEADER+8:HEADER+12],'little')
    if int.from_bytes(out[HEADER:HEADER+4],'little')!=MAILBOX_MAGIC or not 1<=n<=MAX_WORDS:raise ValueError('invalid mailbox header')
    checksum=0
    for i in range(n):
        v=int.from_bytes(out[INPUT+4*i:INPUT+4*i+4],'little')
        v=((v^epoch^0xa5a5a5a5)+i)&0xffffffff
        out[OUTPUT+4*i:OUTPUT+4*i+4]=v.to_bytes(4,'little');checksum=(checksum+v)&0xffffffff
    for off,v in ((16,epoch),(20,checksum),(24,n)):out[HEADER+off:HEADER+off+4]=v.to_bytes(4,'little')
    return bytes(out)


class TimedBoard(d.Board):
    def __init__(self,*a,**kw):super().__init__(*a,**kw);self.stop_drain_host_ns=[]
    def stop(self,timeout=3):
        start=time.perf_counter_ns()
        super().stop(timeout)
        self.stop_drain_host_ns.append(time.perf_counter_ns()-start)


def run_case(board,code,n,epoch,timeout):
    image=make_image(code,n,epoch);expected=expected_ddr(image);begin=time.perf_counter_ns()
    board.prepare(image)
    for off in range(0,len(code),4):
        expected_word=int.from_bytes(code[off:off+4].ljust(4,b'\0'),'little')
        if board.read(d.IMEM+0x80+off)!=expected_word:raise AssertionError(f'IMEM readback mismatch before RUN at offset0x{off:x}')
    result=board.execute(timeout)
    if result.done_value!=DONE_MAGIC:raise AssertionError('firmware DONE status')
    if result.ddr!=expected:
        first=next((i for i,(a,b) in enumerate(zip(result.ddr,expected)) if a!=b),min(len(result.ddr),len(expected)))
        raise AssertionError(f'DDR payload/header/input/guard mismatch at offset0x{first:x}')
    if result.writes==0:raise AssertionError('DDR write counter empty')
    return dict(words=n,epoch=epoch,done_value=result.done_value,core_cycles=result.cycles,
        accelerator_read_bursts_excludes_cpu=result.reads,write_transactions=result.writes,ddr_bytes_compared=len(expected),
        logical_roundtrip_host_wall_ns=time.perf_counter_ns()-begin,
        stop_drain_host_wall_ns=list(getattr(board,'stop_drain_host_ns',[])),
        physical_h_measured=False,clock_hz_measured=None,
        scope='PS private CMA -> RV32 DDR1 -> PS after STOP/drain/invalidate; single DDRC/PHY')


def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=('inventory','check-hwh','run'))
    p.add_argument('--out',type=Path,required=True);p.add_argument('--bit',type=Path);p.add_argument('--firmware',type=Path)
    p.add_argument('--hwh',type=Path);p.add_argument('--ip');p.add_argument('--timeout',type=float,default=30)
    a=p.parse_args()
    if a.out.exists():p.error('output directory must be new')
    if a.action=='run' and (not a.bit or not a.firmware or not a.ip or a.timeout<=0):p.error('run requires --bit --firmware --ip and positive timeout')
    if a.action=='check-hwh' and not a.hwh:p.error('check-hwh requires --hwh')
    a.out.mkdir(parents=True)
    if a.action=='check-hwh':
        report=check_hwh(a.hwh,a.ip);(a.out/'hwh_check.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2));return 0 if report['ddr1_candidate_present'] else 3
    info=inventory();(a.out/'inventory.json').write_text(json.dumps(info,indent=2)+'\n')
    if a.action=='inventory':print(json.dumps(info,indent=2));return 0
    if not info['zcu104_recognized']:raise RuntimeError('ZCU104 device-tree identity not confirmed; no MMIO/write attempted')
    hwh=a.bit.with_suffix('.hwh')
    if not a.bit.is_file() or not hwh.is_file():raise FileNotFoundError('matching bit/hwh files required; no automatic programming')
    report=check_hwh(hwh,a.ip)
    if not report['ddr1_candidate_present']:raise RuntimeError('hwh is not the expected DDR1 module; no MMIO/write attempted')
    code=a.firmware.read_bytes();make_image(code,1,1)
    import numpy as np
    from pynq import Overlay,MMIO,allocate
    ol=Overlay(str(a.bit),download=False)
    if not ol.is_loaded():raise RuntimeError('specified overlay is not already loaded; do not program automatically')
    if a.ip not in ol.ip_dict:raise ValueError('explicit DDR1 instance not present in hwh')
    ip=ol.ip_dict[a.ip]
    if ip['addr_range']<d.DISARM+4:raise ValueError('DDR1 CSR window too short')
    mmio=MMIO(ip['phys_addr'],ip['addr_range'])
    metadata=dict(bit_name=a.bit.name,bit_sha256=sha(a.bit),hwh_sha256=sha(hwh),firmware_sha256=sha(a.firmware),
        ip=a.ip,configured_clocks=str(getattr(ol,'clock_dict',{})),clocks_are_measured=False,
        loaded_overlay_match_is_metadata_not_full_hardware_attestation=True)
    (a.out/'metadata.json').write_text(json.dumps(metadata,indent=2)+'\n')
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    results=[]
    with (a.out/'cases.jsonl').open('w') as log:
        for epoch in (1,17,0xffffffff):
            for n in (1,7,64,512,5120):
                board=TimedBoard(mmio,lambda size:allocate(shape=(size,),dtype=np.uint8))
                try:
                    r=run_case(board,code,n,epoch,a.timeout);results.append(r)
                    log.write(json.dumps(r)+'\n');log.flush();print(f'PASS logical DDR mailbox epoch={epoch} words={n}',flush=True)
                finally:
                    try:board.close()
                    except BaseException:
                        if board.published:hold_until_safe(board)
                        else:raise
    (a.out/'summary.json').write_text(json.dumps(dict(cases=results,actual_board_test_executed=True,
        selected_data_checks_pass=True,physical_two_phy_handoff_verified=False,
        performance_or_model_accuracy_verified=False),indent=2)+'\n')
    return 0

if __name__=='__main__':raise SystemExit(main())
