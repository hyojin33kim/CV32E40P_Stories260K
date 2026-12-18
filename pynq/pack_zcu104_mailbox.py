#!/usr/bin/env python3
"""Prepare a standalone, no-programming ZCU104 mailbox kit from compiled firmware."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
from zipfile import ZipFile,ZIP_DEFLATED
ROOT=Path(__file__).resolve().parents[1]

README='''ZCU104 shared-DDR logical mailbox verification kit

Scope: PS private CMA -> RV32 DDR1 -> PS after STOP/drain/invalidate.
One PS DDRC/PHY only. This does NOT test two independent PHYs, pin Hi-Z,
DDR5/7Gbps signal integrity, or physical ownership handoff latency.
Host wall-clock times are NOT PHY h or hardware-only latency.

1. Copy/unzip the kit to the ZCU104 (existing PYNQ installation).
   sha256sum -c SHA256SUMS
2. Read-only inventory. No MMIO, CPU RUN or overlay programming:
   python3 zcu104_mailbox.py inventory --out inventory_001
   Send inventory_001/inventory.json back first.
3. Check the intended DDR1 hwh without hardware access:
   python3 zcu104_mailbox.py check-hwh --hwh /path/board_ddr.hwh --ip chip_ddr --out hwh_001
   Exit3 means it is not the expected DDR1 wrapper. Do not run against an old
   chip_axi_wrap/on-chip-only overlay. This kit includes no bit/hwh.
4. Only after the correct DDR1 overlay is already loaded and no other process
   owns/runs it, execute against its matching bit/hwh (no automatic programming):
   sudo python3 zcu104_mailbox.py run --bit /path/board_ddr.bit --ip chip_ddr --firmware mailbox_probe.bin --out mailbox_001
   The runner checks hwh type/loaded-overlay metadata and hardware ABI/layout.
   It overwrites IMEM/local SRAM of this DDR1 design and uses only an allocated
   private DDR buffer. Existing model firmware must be reloaded before reuse.
5. Return inventory.json, hwh_check.json, metadata.json, cases.jsonl,
   summary.json (if completed), full terminal output and final setup/hold report.

Results: 15 normal cases, lengths1/7/64/512/5120 u32 and epochs1/17/FFFFFFFF.
Full2MiB DDR comparison includes input and guards. IMEM code readback precedes
RUN. CPU read traffic is NOT counted by the existing accelerator read-burst CSR;
zero accelerator read bursts is valid for this CPU-only probe.

Output directories must be new. Fail/timeout is not PASS. If STOP/drain fails,
the process intentionally retains its published CMA buffer and retries cleanup.
Do not SIGKILL, reset/reprogram PL, or free that buffer while transactions remain.
Current code does not provide OS-level protection against another process or
power loss. Poll timeouts cannot interrupt a hung MMIO access.

No board execution or timing closure is implied by this kit. FPGA/PS DDR4
functional validation and future ASIC dual-PHY electrical validation are separate.
'''

def pack(firmware,out):
    code=firmware.read_bytes()
    if not code or len(code)>16384-128:raise ValueError('invalid firmware size')
    if out.exists() or out.with_suffix('.zip').exists():raise FileExistsError('new output/zip path required')
    out.mkdir(parents=True)
    for name in ('zcu104_mailbox.py','ddr_board.py','run_chip_ddr.py'):shutil.copyfile(ROOT/'pynq'/name,out/name)
    (out/'mailbox_probe.bin').write_bytes(code);(out/'README.txt').write_text(README)
    hashes={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(out.iterdir())}
    (out/'manifest.json').write_text(json.dumps(dict(scope='logical shared DDR, single physical DDRC/PHY; no board run claim',files=hashes),indent=2)+'\n')
    (out/'SHA256SUMS').write_text(''.join(f'{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n' for p in sorted(out.iterdir()) if p.is_file()))
    with ZipFile(out.with_suffix('.zip'),'w',ZIP_DEFLATED) as z:
        for p in sorted(out.iterdir()):z.write(p,p.name)
    return out.with_suffix('.zip')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--firmware',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();print(pack(a.firmware,a.out))
