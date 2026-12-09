"""Offline ownership/cache/layout tests. No PYNQ installation or hardware access."""
import unittest
from unittest.mock import patch
import ddr_board as d

class Buffer(bytearray):
    def __init__(self,n,events,address=0x40000000):
        super().__init__(n);self.device_address=address;self.nbytes=n;self.events=events
    def flush(self):self.events.append('flush')
    def invalidate(self):self.events.append('invalidate')
    def freebuffer(self):self.events.append('free')

class MMIO:
    def __init__(self,events):
        self.events=events;self.bus=0;self.regs={d.IDENT:d.MAGIC,d.ABI:1,d.WINDOW:d.WIN,d.SRAM_SIZE:d.SRAM,d.IMEM_SIZE:d.CODE,d.PHYS_LIMIT:d.DMA_LIMIT,d.DM:1,d.STATUS:0,d.CTRL:0,d.REJECTS:0};self.fail_publish=False;self.stuck=False
    def read(self,a):return self.bus if a==d.BUS else self.regs.get(a,0)
    def write(self,a,v):
        if a==d.DDR_BASE:
            self.events.append('publish');self.bus|=d.ARMED;self.regs[a]=v
            if self.fail_publish:raise OSError('MMIO exception after acceptance')
        elif a==d.DISARM:
            self.events.append('disarm');self.bus&=~d.ARMED
        elif a==d.CTRL:
            self.events.append('run' if v else 'stop');self.regs[a]=v
            if v:self.regs[d.STATUS]=1;self.regs[d.DONE_V]=0x12345678;self.regs[d.CYCLES]=123
            elif self.stuck:self.bus|=d.BUSY
            else:self.bus&=~(d.BUSY|d.LIVE|d.HOLD|d.DMRESET)
        else:self.regs[a]=v

class Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        image=bytearray(d.IMEM+d.CODE);image[7]=19;image[d.WIN:d.WIN+4]=b'abcd';image[d.IMEM:d.IMEM+4]=b'code';cls.image=bytes(image)
    def setUp(self):
        self.events=[];self.mmio=MMIO(self.events);self.time=0
        def clock():self.time+=0.1;return self.time
        self.board=d.Board(self.mmio,lambda n:Buffer(n,self.events),clock,lambda _:None)
    def test_layout_cache_and_cleanup_order(self):
        self.board.prepare(self.image);self.assertEqual(self.board.buffer[7],19);self.assertEqual(self.mmio.regs[d.WIN],int.from_bytes(b'abcd','little'));self.assertEqual(self.mmio.regs[d.IMEM],int.from_bytes(b'code','little'))
        self.assertIn('flush',self.events);self.assertLess(self.events.index('flush'),self.events.index('publish'));r=self.board.execute();self.assertEqual(r.done_value,0x12345678);self.assertEqual(r.cycles,123);self.assertEqual(r.sram[:4],b'abcd');self.assertEqual(self.events[-2:],['stop','invalidate']);self.board.close();self.assertEqual(self.events[-3:],['stop','disarm','free'])
    def test_bad_addresses_never_truncate(self):
        for a in (-4096,1,0x7ffff000,0x100000000):
            with self.subTest(a=a),self.assertRaises(ValueError):d.validate_buffer(a,d.WIN)
        d.validate_buffer(d.DMA_LIMIT-d.WIN,d.WIN)
        with self.assertRaises(ValueError):d.validate_buffer(0x40000000,d.WIN-1)
    def test_bad_allocation_freed_unpublished(self):
        self.board.allocator=lambda n:Buffer(n,self.events,0x100000000)
        with self.assertRaises(ValueError):self.board.prepare(self.image)
        self.assertEqual(self.events[-1],'free');self.assertNotIn('publish',self.events)
    def test_unknown_owner_untouched(self):
        self.mmio.bus=d.ARMED|d.LIVE
        with self.assertRaises(d.HardwareError):self.board.prepare(self.image)
        self.assertEqual(self.events,[])
    def test_exception_after_publish_keeps_ownership(self):
        self.mmio.fail_publish=True
        with self.assertRaises(OSError):self.board.prepare(self.image)
        self.assertTrue(self.board.published);self.board.close();self.assertEqual(self.events[-3:],['stop','disarm','free'])
    def test_busy_timeout_keeps_buffer(self):
        self.board.prepare(self.image);b=self.board.buffer;self.mmio.stuck=True
        with self.assertRaises(d.DrainTimeout):self.board.close(timeout=0.2)
        self.assertIs(self.board.buffer,b);self.assertTrue(self.board.published);self.assertNotIn('free',self.events);self.assertNotIn('disarm',self.events)
        self.mmio.stuck=False;self.board.close()
    def test_bad_image_and_abi(self):
        with self.assertRaises(ValueError):self.board.prepare(b'bad')
        self.mmio.regs[d.DM]=0
        with self.assertRaises(d.HardwareError):self.board.prepare(self.image)
        self.assertIsNone(self.board.buffer)
    def test_double_prepare_rejected(self):
        self.board.prepare(self.image)
        with self.assertRaises(RuntimeError):self.board.prepare(self.image)
        self.board.close()
    def test_run_rejection_and_axi_error(self):
        self.board.prepare(self.image);self.mmio.regs[d.STATUS]=3
        # An AXI error present at DONE must not be reported as success.
        original=self.mmio.write
        def write(a,v):
            original(a,v)
            if a==d.CTRL and v:self.mmio.regs[d.STATUS]=3
        self.mmio.write=write
        with self.assertRaises(d.HardwareError):self.board.execute()
        self.board.close()

if __name__=='__main__':unittest.main()
