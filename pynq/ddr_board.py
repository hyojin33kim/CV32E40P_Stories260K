#!/usr/bin/env python3
"""Host contract for the DDR1 preparation top. No PYNQ import until real attachment.
An owned buffer must stay alive until STOP+drain+DISARM; failures retain ownership.
"""
from dataclasses import dataclass
import time

CTRL=0x2000000;STATUS=CTRL+4;DONE_V=CTRL+8;CYCLES=CTRL+12;DDR_BASE=CTRL+16
BUS=CTRL+0x38;IDENT=CTRL+0x3c;WINDOW=CTRL+0x40;SRAM_SIZE=CTRL+0x44;IMEM_SIZE=CTRL+0x48
DM=CTRL+0x4c;REJECTS=CTRL+0x50;PHYS_LIMIT=CTRL+0x54;ABI=CTRL+0x58;DISARM=CTRL+0x5c
DMA_LIMIT=0x80000000
MAGIC=0x44445231;WIN=2*1024*1024;SRAM=128*1024;IMEM=0x1000000;CODE=16384
BUSY=1;LIVE=8;DMRESET=16;HOLD=32;ARMED=64

class DrainTimeout(RuntimeError):pass
class HardwareError(RuntimeError):pass


def validate_buffer(address,length):
    if type(address)!=int or address<0 or address%4096 or address+WIN>DMA_LIMIT:
        raise ValueError('DDR buffer must be4KiB aligned and inside the mapped low2GiB PS DDR aperture; never truncate address')
    if length<WIN:raise ValueError('short DDR allocation')


def image_regions(data):
    if len(data)<IMEM+CODE or len(data)%4:raise ValueError('full image must contain DDR/SRAM/16KiB imem, word aligned')
    return data[:WIN],data[WIN:WIN+SRAM],data[IMEM:IMEM+CODE]


@dataclass
class RunResult:
    done_value:int
    cycles:int
    reads:int
    writes:int
    ddr:bytes
    sram:bytes


class Board:
    def __init__(self,mmio,allocator,clock=time.monotonic,pause=time.sleep):
        self.mmio=mmio;self.allocator=allocator;self.clock=clock;self.pause=pause
        self.buffer=None;self.published=False
    def read(self,address):return int(self.mmio.read(address))
    def write(self,address,value):self.mmio.write(address,int(value))
    def inspect(self):
        expected={IDENT:MAGIC,ABI:1,WINDOW:WIN,SRAM_SIZE:SRAM,IMEM_SIZE:CODE,PHYS_LIMIT:DMA_LIMIT}
        for address,value in expected.items():
            if self.read(address)!=value:raise HardwareError(f'board ABI/layout mismatch at register0x{address:x}')
        if self.read(DM)&1!=1:raise HardwareError('Debug Module absent')
    def stop(self,timeout=3):
        self.write(CTRL,0);deadline=self.clock()+timeout
        while self.read(CTRL)!=0 or self.read(BUS)&(BUSY|LIVE|DMRESET|HOLD):
            if self.clock()>=deadline:raise DrainTimeout('AXI not drained: keep buffer owned; do not reset/reprogram fabric')
            self.pause(0.001)
    def disarm(self):
        if self.read(CTRL)!=0 or self.read(BUS)&(BUSY|LIVE|DMRESET|HOLD):raise DrainTimeout('DISARM while not stopped')
        self.write(DISARM,1)
        if self.read(BUS)&ARMED:raise HardwareError('DDR address still armed')
        self.published=False
    def prepare(self,data):
        if self.buffer is not None:raise RuntimeError("close previous allocation before preparing again")
        self.inspect()
        if self.read(BUS)&ARMED:raise HardwareError('existing armed buffer has unknown ownership; recover its owner first')
        self.stop()
        if self.read(STATUS)&2:raise HardwareError('sticky AXI error; requires safe system recovery')
        if self.read(BUS)&ARMED:raise HardwareError('existing armed buffer has unknown ownership; recover its owner first')
        ddr,sram,code=image_regions(data)
        self.buffer=self.allocator(WIN)
        try:validate_buffer(int(self.buffer.device_address),int(self.buffer.nbytes))
        except BaseException:
            self.buffer.freebuffer();self.buffer=None;raise
        # This is the board's private owned DDR window, never a guessed physical address.
        memoryview(self.buffer).cast('B')[:WIN]=ddr;self.buffer.flush()
        for start,chunk in ((WIN,sram),(IMEM,code)):
            for off in range(0,len(chunk),4):self.write(start+off,int.from_bytes(chunk[off:off+4],'little'))
        self.published=True # MMIO errors can occur after the device accepted the address.
        self.write(DDR_BASE,int(self.buffer.device_address))
        if self.read(DDR_BASE)!=int(self.buffer.device_address) or not self.read(BUS)&ARMED:
            raise HardwareError('DDR_BASE rejected')
    def execute(self,timeout=10):
        if self.buffer is None or not self.published:raise RuntimeError('no owned DDR window')
        reject0=self.read(REJECTS);self.write(CTRL,1)
        if self.read(CTRL)!=1 or self.read(REJECTS)!=reject0:raise HardwareError('RUN rejected')
        deadline=self.clock()+timeout
        while not self.read(STATUS)&1:
            if self.read(STATUS)&2:raise HardwareError('AXI response error')
            if self.clock()>=deadline:raise TimeoutError('core did not complete; stop/drain before cleanup')
            self.pause(0.001)
        if self.read(STATUS)&2:raise HardwareError('AXI error at completion')
        value,cycles=self.read(DONE_V),self.read(CYCLES)
        reads,writes=self.read(CTRL+0x14),self.read(CTRL+0x1c)
        self.stop();self.buffer.invalidate()
        ddr=bytes(self.buffer)
        sram=b''.join(self.read(WIN+i).to_bytes(4,'little') for i in range(0,SRAM,4))
        return RunResult(value,cycles,reads,writes,ddr,sram)
    def close(self,timeout=3):
        if self.buffer is None:return
        if self.published:
            self.stop(timeout);self.disarm()
        self.buffer.freebuffer();self.buffer=None
