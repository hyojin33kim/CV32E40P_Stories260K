#!/usr/bin/env python3
"""Attach an already-programmed DDR1 overlay. This command NEVER reprograms/reset the PL.
Prepare/program board.bit+board.hwh separately only with an idle/isolated old fabric.
"""
import argparse,json,signal,sys,time
from pathlib import Path
from ddr_board import Board,DrainTimeout


def hold_until_safe(board):
    # Keeping the process and allocation alive is intentional: returning/GC could free a DMA target.
    def interrupt(signum,frame):print('Buffer retained: isolate/reset the whole system or let AXI drain; not releasing on signal',flush=True)
    signal.signal(signal.SIGINT,interrupt);signal.signal(signal.SIGTERM,interrupt)
    while True:
        try:board.close(timeout=1);return
        except BaseException as e:
            print(f'UNSAFE TO RELEASE DDR BUFFER: {e}. Process remains alive.',file=sys.stderr,flush=True)
            time.sleep(1)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('bit');ap.add_argument('image');ap.add_argument('--ip',default='chip_ddr')
    ap.add_argument('--timeout',type=float,default=10);ap.add_argument('--out',default='ddr_board_result')
    args=ap.parse_args()
    # Heavy board-only imports are intentionally absent in offline unit tests.
    import numpy as np
    from pynq import Overlay,MMIO,allocate
    ol=Overlay(args.bit,download=False)
    if not ol.is_loaded():raise RuntimeError('overlay is not already loaded; this runner does not program the fabric')
    ip=ol.ip_dict[args.ip]
    mmio=MMIO(ip['phys_addr'],ip['addr_range'])
    board=Board(mmio,lambda n:allocate(shape=(n,),dtype=np.uint8))
    # SIGTERM, like SIGINT, must unwind through STOP/drain/DISARM cleanup.
    signal.signal(signal.SIGTERM,signal.default_int_handler)
    try:
        board.prepare(Path(args.image).read_bytes());result=board.execute(args.timeout)
        out=Path(args.out);out.mkdir(parents=True,exist_ok=True)
        (out/'ddr.bin').write_bytes(result.ddr);(out/'sram.bin').write_bytes(result.sram)
        summary={k:getattr(result,k) for k in ('done_value','cycles','reads','writes')}
        summary['clocks']=str(getattr(ol,'clock_dict',{}));summary['bit']=Path(args.bit).name
        (out/'result.json').write_text(json.dumps(summary,indent=2)+'\n')
        print(json.dumps(summary),flush=True)
    finally:
        try:board.close()
        except BaseException as e:
            print(f'Cleanup requires drain: {e}',file=sys.stderr,flush=True)
            if board.published:hold_until_safe(board)
            else:raise

if __name__=='__main__':main()
