#!/usr/bin/env python3
"""Offline A4 Drain-preserving warm reset through the actual E86 DDR5 fixture."""
import argparse,datetime,hashlib,json,os,re,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'prof'))
from deepseek_ddr5_cpu_wrap import write_cpu_wrapper

def main():
 p=argparse.ArgumentParser();p.add_argument('--work',type=Path,required=True);p.add_argument('--mutations',action='store_true');p.add_argument('--seeds',type=int,nargs='+',default=[1,7,23,101]);a=p.parse_args()
 work=a.work.resolve();assert work!=ROOT and ROOT not in work.parents
 # E86 checked approved downloads/source; recheck all source/wheel digests here without network.
 acquired=json.loads((work/'acquisition.json').read_text());lock=json.loads((ROOT/'prof/deepseek_ddr5_sources.json').read_text())
 assert acquired['sources']==lock['sources'] and acquired['wheels']==lock['wheels'] and 0<acquired['received_bytes']<=100000000
 for e in lock['sources']+lock['wheels']:
  path=work/'downloads'/(e['name']+'.tar.gz') if 'archive_sha256' in e else work/'wheels'/e['filename']
  assert hashlib.sha256(path.read_bytes()).hexdigest()==e.get('archive_sha256',e.get('sha256'))
 (work/'last_reset_run.json').unlink(missing_ok=True)
 run=work/'reset_runs'/datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f');run.mkdir(parents=True);(run/'runner.pid').write_text(str(os.getpid())+'\n')
 env=dict(os.environ,DESIGN_RTL_DIR=str(ROOT/'cv32e40p-master/rtl'),CCACHE_DISABLE='1',PIP_NO_INDEX='1')
 def call(name,args,timeout=600):
  with (run/(name+'.out')).open('w') as f:r=subprocess.run(list(map(str,args)),cwd=ROOT,env=env,stdout=f,stderr=subprocess.STDOUT,timeout=timeout)
  print(name,'exit='+str(r.returncode),flush=True);return r.returncode
 py=work/'venv/bin/python';assert call('pip_check',[py,'-m','pip','check'])==0
 assert call('firmware',['riscv64-unknown-elf-gcc','-march=rv32im_zicsr','-mabi=ilp32','-Os','-ffreestanding','-fno-builtin','-msmall-data-limit=0','-nostdlib','-T',ROOT/'acc/deepseek_control/tb/link.ld',ROOT/'acc/deepseek_control/tb/start.S',ROOT/'acc/deepseek_control/tb/firmware_reset.c','-o',run/'fw.elf'])==0
 assert call('objcopy',['riscv64-unknown-elf-objcopy','-O','binary','-j','.vectors','-j','.text',run/'fw.elf',run/'fw.bin'])==0
 rtl=run/'rtl';assert call('generate',[py,ROOT/'prof/deepseek_ddr5_generate.py','--dma','--out',rtl])==0;write_cpu_wrapper(rtl,reset_test=True)
 names=['r0_contract_pkg.sv','r0_desc_frontend.sv','r0_region_guard.sv','r0_transfer_planner.sv','r0_retire_epoch.sv','r0_top.sv','r0_axi_backend.sv','r0_axi_span_plan.sv','r0_axi_read.sv','r0_axi_write.sv','r0_axi_bytebuf.sv','r0_axi_drain.sv','r0_transfer_axi_top.sv','r0_native_bank_bridge.sv','r0_native_port_arb.sv','r0_fp4_decoder.sv']
 sources=[ROOT/'acc/deepseek_r0'/n for n in names]+[ROOT/'acc/deepseek_mem'/n for n in ['r0_ddr_sram_subsystem.sv','native_weight_store.sv','native_weight_store_shared.sv','native_weight_sram.sv','sram_word_port.sv','axi_ddr_guard.sv']]
 sources.append(ROOT/'acc/deepseek_control/r0_warm_reset.sv')
 sources += [rtl/n for n in ['ddr5_backend.v','ddr5_axi_fixture.sv','ddr5_dma_fixture.sv','ddr5_cpu_fixture.sv']]
 own=[ROOT/'acc/deepseek_control/r0_cpu_memory_subsystem.sv',ROOT/'acc/deepseek_control/r0_cpu_control.sv',ROOT/'prof/deepseek_ddr5_reset.cpp',ROOT/'prof/deepseek_ddr5_cpu_wrap.py',Path(__file__).resolve(),*sorted((ROOT/'acc/deepseek_control/tb').glob('*'))]
 # Freeze all local executable dependencies including core/FPU/debug/includes.
 own += [p for p in sources if ROOT in p.parents]
 for directory in ['cv32e40p-master/rtl','cv32e40p-master/bhv','dbg']:
  own += [p for p in (ROOT/directory).rglob('*') if p.is_file() and p.suffix in ('.sv','.svh','.f')]
 own += list((ROOT/'prof').glob('deepseek_ddr5_*.py'))+[ROOT/'prof/deepseek_ddr5_sources.json']
 hashes={str(f.relative_to(ROOT)):hashlib.sha256(f.read_bytes()).hexdigest() for f in own}
 expected=json.loads((work/'last_dma_run.json').read_text())['result']['imported_source_sha256']
 probe='import importlib.util,json;print(json.dumps({n:importlib.util.find_spec(n).origin for n in '+repr([n[:-3].replace('/','.') for n in expected])+'}))'
 installed=json.loads(subprocess.check_output([py,'-c',probe],env=env))
 for n,h in expected.items():
  assert hashlib.sha256(Path(installed[n[:-3].replace('/','.')]).read_bytes()).hexdigest()==h
  assert hashlib.sha256((work/'sources'/n.split('/')[0]/n).read_bytes()).hexdigest()==h

 results=[]
 variants=[('baseline',[])]+([('early',['-DMUT_WARM_EARLY']),('pulse',['-DMUT_WARM_PULSE']),('bridge_reset',['-DMUT_WARM_BRIDGE_RESET']),('no_flush',['-DMUT_WARM_NO_FLUSH'])] if a.mutations else [])
 for name,flags in variants:
  obj=run/name
  status=call('build_'+name,['verilator','--cc','--exe','--build','-j','4','-Wno-fatal','-Wno-BLKANDNBLK','--top-module','ddr5_cpu_fixture',*flags,'-f',ROOT/'cv32e40p-master/cv32e40p_fpu_manifest.flist','-f',ROOT/'dbg/dbg_files.f',*sources,ROOT/'acc/deepseek_control/r0_cpu_control.sv',ROOT/'acc/deepseek_control/r0_cpu_memory_subsystem.sv',ROOT/'prof/deepseek_ddr5_reset.cpp','--Mdir',obj])
  assert status==0,'build failure: '+name
  for seed in a.seeds if name=='baseline' else a.seeds[:1]:
   label='smoke_'+name+'_'+str(seed)
   status=call(label,[obj/'Vddr5_cpu_fixture',run/'fw.bin',seed,*([] if name=='baseline' else ['cpu_aw' if name in ('early','bridge_reset') else 'pulse' if name=='pulse' else 'read_r'])],timeout=300)
   text=(run/(label+'.out')).read_text();passed=status==0 and 'PASS warm reset DDR5 CPU DMA joint' in text and '[ERROR]' not in text and '[WARN]' not in text
   countline=next((s for s in text.splitlines() if s.startswith('COUNTS')),'')
   results.append(dict(name=name,seed=seed,exit=status,passed=passed,detected=name!='baseline' and status==1 and any(marker in text for marker in ({'early':['FAIL RESET ACK before drain','FAIL RESET ACK before blocked obligation drained','FAIL RESET CPU AW withdrawn across warm reset'],'pulse':['FAIL RESET pulse reset was lost'],'bridge_reset':['FAIL RESET CPU AW withdrawn across warm reset'],'no_flush':['FAIL RESET control staging not cleared']}[name] if name!='baseline' else [])),counts={k:int(v) for k,v in re.findall(r'(\w+)=(\d+)',countline)},model_errors=text.count('[ERROR]'),model_warnings=text.count('[WARN]'),refresh=text.count('REF: all banks'),issues=[s for s in text.splitlines() if any(x in s for x in ['FAIL','DETAIL','[ERROR]','[WARN]'])]))
 for f,h in hashes.items():assert hashlib.sha256((ROOT/f).read_bytes()).hexdigest()==h
 result=dict(run_directory=str(run),source_sha256=hashes,results=results,warm_reset_verified=all(r['passed'] for r in results if r['name']=='baseline'),chip_level_verified=False,training_verified=False,imported_source_sha256=expected,download_bytes=acquired['received_bytes'])
 (work/'last_reset_run.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2));return 0 if result['warm_reset_verified'] and all(r['detected'] for r in results if r['name']!='baseline') else 1
if __name__=='__main__':sys.exit(main())
