#!/usr/bin/env python3
"""Execute real runner main with fake board APIs; SIGTERM must traverse cleanup.
A faulty runner with the handler removed must lose cleanup, proving sensitivity.
"""
import os,signal,subprocess,sys,tempfile,types
from pathlib import Path
ROOT=Path(__file__).resolve().parent

def child(source):
    import importlib.util
    sys.path.insert(0,str(ROOT))
    spec=importlib.util.spec_from_file_location('runner_under_test',source)
    cli=importlib.util.module_from_spec(spec);spec.loader.exec_module(cli)
    class FakeBoard:
        published=True
        def __init__(self,*a):pass
        def prepare(self,*a):print('PREPARE',flush=True)
        def execute(self,*a):os.kill(os.getpid(),signal.SIGTERM)
        def close(self,*a):print('STOP_DRAIN_DISARM_FREE',flush=True)
    class Overlay:
        ip_dict={'chip_ddr':{'phys_addr':0,'addr_range':1}}
        def __init__(self,*a,**kw):assert kw['download'] is False
        def is_loaded(self):return True
    sys.modules['numpy']=types.SimpleNamespace(uint8=None)
    sys.modules['pynq']=types.SimpleNamespace(Overlay=Overlay,MMIO=lambda *a:None,allocate=None)
    cli.Board=FakeBoard
    # Any small local file suffices: fake prepare accepts its bytes.
    sys.argv=['run_chip_ddr','fake.bit',str(ROOT/'ddr_board.py')]
    cli.main()

if __name__=='__main__':
    if len(sys.argv)>1:child(sys.argv[1]);sys.exit(0)
    path=ROOT/'run_chip_ddr.py'
    def run(source):return subprocess.run([sys.executable,__file__,str(source)],capture_output=True,text=True,timeout=10)
    r=run(path)
    assert r.returncode in (130,-signal.SIGINT) and r.stdout.splitlines()==['PREPARE','STOP_DRAIN_DISARM_FREE'],(r.returncode,r.stdout,r.stderr)
    print('PASS actual runner main SIGTERM unwinds to cleanup (fake board only)')
    with tempfile.TemporaryDirectory(prefix='ddr_signal_mut_') as tmp:
        source=path.read_text();line='signal.signal(signal.SIGTERM,signal.default_int_handler)'
        assert source.count(line)==1
        mutant=Path(tmp)/path.name;mutant.write_text(source.replace(line,'None'))
        r=run(mutant)
        assert r.returncode==-signal.SIGTERM and r.stdout.splitlines()==['PREPARE'],(r.returncode,r.stdout,r.stderr)
        print('DETECTED removed SIGTERM handler: process killed without cleanup')
