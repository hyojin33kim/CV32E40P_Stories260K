"""Host checks only; real RV32 firmware faults are tested by tb_zcu_mailbox/run.sh."""
import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest
import zcu104_mailbox as m

class FakeBoard:
    def __init__(self,mode=None):self.mode=mode;self.events=[]
    def prepare(self,image):self.image=image;self.events.append('prepare')
    def read(self,address):
        v=int.from_bytes(self.image[address:address+4],'little')
        return v^1 if self.mode=='imem' else v
    def execute(self,timeout):
        self.events.append('execute')
        ddr=bytearray(self.image[:m.d.WIN]);n=int.from_bytes(ddr[0x1008:0x100c],'little');e=int.from_bytes(ddr[0x1004:0x1008],'little');total=0
        for i in range(n):
            v=int.from_bytes(ddr[0x2000+4*i:0x2004+4*i],'little');v=((v^0xa5a5a5a5^e)+i)&0xffffffff
            ddr[0x10000+4*i:0x10004+4*i]=v.to_bytes(4,'little');total=(total+v)&0xffffffff
        for off,v in ((0x1010,e),(0x1014,total),(0x1018,n)):ddr[off:off+4]=v.to_bytes(4,'little')
        if self.mode=='payload':ddr[0x10000]^=1
        if self.mode=='guard':ddr[-1]^=1
        if self.mode=='epoch':ddr[0x1010]^=1
        if self.mode=='short':ddr=ddr[:-1]
        return SimpleNamespace(ddr=bytes(ddr),done_value=0 if self.mode=='done' else m.DONE_MAGIC,
            reads=0,writes=0 if self.mode=='traffic' else n+3,cycles=123)

class Tests(unittest.TestCase):
    def test_normal_shapes(self):
        for n,e in ((1,1),(7,17),(5120,0xffffffff)):
            b=FakeBoard();r=m.run_case(b,b'code',n,e,1);self.assertEqual(r['ddr_bytes_compared'],m.d.WIN)
            self.assertFalse(r['physical_h_measured']);self.assertEqual(b.events,['prepare','execute'])
    def test_detect_bad_results(self):
        for mode in ('payload','guard','epoch','short','done','traffic','imem'):
            with self.subTest(mode=mode),self.assertRaises(AssertionError):m.run_case(FakeBoard(mode),b'code',7,17,1)
    def test_bad_shape(self):
        for n,e in ((0,1),(5121,1),(True,1),(1,0),(1,2**32)):
            with self.assertRaises(ValueError):m.make_image(b'code',n,e)
        for code in (b'',b'x'*m.d.CODE):
            with self.assertRaises(ValueError):m.make_image(code,1,1)
    def test_bad_header(self):
        image=bytearray(m.make_image(b'code',1,1));image[m.HEADER]=0
        with self.assertRaises(ValueError):m.expected_ddr(image)
    def test_hwh_gate(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'board.hwh'
            p.write_text('<ROOT><MODULE INSTANCE="chip" MODTYPE="chip_axi_wrap"/></ROOT>')
            self.assertFalse(m.check_hwh(p)['ddr1_candidate_present'])
            p.write_text('<ROOT><MODULE INSTANCE="chip_ddr" MODTYPE="chip_axi_ddr_board_wrap"/></ROOT>')
            self.assertTrue(m.check_hwh(p,'chip_ddr')['ddr1_candidate_present'])
            self.assertFalse(m.check_hwh(p,'other')['ddr1_candidate_present'])
    def test_nonboard_inventory(self):
        with tempfile.TemporaryDirectory() as t:
            inv=m.inventory(Path(t));self.assertFalse(inv['zcu104_recognized']);self.assertFalse(inv['mmio_accessed']);self.assertFalse(inv['fabric_programmed'])

if __name__=='__main__':unittest.main()
