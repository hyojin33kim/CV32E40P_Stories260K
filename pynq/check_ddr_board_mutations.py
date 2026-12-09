#!/usr/bin/env python3
"""Run offline tests against isolated faulty source copies; no production file changes."""
import os,subprocess,sys,tempfile
from pathlib import Path
root=Path(__file__).resolve().parent
source=(root/'ddr_board.py').read_text()
faults={
 'early_free':('self.stop(timeout);self.disarm()','self.buffer.freebuffer();self.stop(timeout);self.disarm()'),
 'no_flush':('self.buffer.flush()','None'),
 'omit_busy':('BUSY|LIVE|DMRESET|HOLD','LIVE|DMRESET|HOLD'),
 'address_truncation':('address+WIN>DMA_LIMIT','(address & 0x7fffffff)+WIN>DMA_LIMIT'),
 'wrong_sram_layout':('data[WIN:WIN+SRAM]','data[WIN+4:WIN+SRAM+4]'),
}
for name,(before,after) in faults.items():
    assert before in source,name
    with tempfile.TemporaryDirectory(prefix='ddr_board_mut_') as tmp:
        p=Path(tmp);(p/'ddr_board.py').write_text(source.replace(before,after));(p/'test_ddr_board.py').write_text((root/'test_ddr_board.py').read_text())
        r=subprocess.run([sys.executable,'-m','unittest','-v','test_ddr_board'],cwd=p,capture_output=True,text=True,timeout=20)
        assert r.returncode!=0 and ('FAIL:' in r.stderr or 'ERROR:' in r.stderr),name
        assert 'ImportError' not in r.stderr and 'SyntaxError' not in r.stderr,name
        print('DETECTED',name,next(x for x in r.stderr.splitlines() if x.startswith(('FAIL:','ERROR:'))))
print('PASS host semantic mutations=5')
