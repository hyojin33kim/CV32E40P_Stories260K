#!/usr/bin/env python3
"""R0 scope/reuse audit plus existing unchanged-RTL unit regressions.
No new R0 RTL is written. Mutant copies/builds/logs stay in a fresh scratch tree.
"""
import concurrent.futures
import csv
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import threading

ROOT=Path(__file__).resolve().parents[1]
SOURCES=('acc/axi_ext_rd.sv','acc/axi_ext_wr.sv','acc/sram_dp.sv','acc/chip_axi_ddr_top.sv','sim_axi_ddr.cpp',
         'acc/tb_axi_ext_rd/run.sh','acc/tb_axi_ext_rd/tb.cpp','acc/tb_axi_ext_wr/run.sh','acc/tb_axi_ext_wr/tb.cpp')


def h(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def audit():
    facts=[
      ('RD01','acc/axi_ext_rd.sv',r'output\s+logic\s+\[31:0\]\s+m_araddr_o','32-bit read address','R0 64-bit address requires a new checked backend/adapter'),
      ('RD02','acc/axi_ext_rd.sv',r'assign\s+m_rready_o\s*=\s*1\x27b1','RREADY always asserted','R0 stalled response contract cannot be wired directly'),
      ('RD03','acc/axi_ext_rd.sv',r'parameter int CRED = 48','CRED48 counts 16-byte lines','Not 128 whole 256-byte transactions'),
      ('RD04','acc/axi_ext_rd.sv',r'parameter int TD\s*=\s*8','TD8 outstanding bursts','Do not use TD=1 legacy FIFO; R0-F single slot uses explicit valid state'),
      ('WR01','acc/axi_ext_wr.sv',r'output\s+logic\s+\[31:0\]\s+m_awaddr_o','32-bit write address','Not a global model DMA address path'),
      ('WR02','acc/axi_ext_wr.sv',r'assign\s+m_awlen_o\s*=\s*8\x27d0','single-beat AXI writes','No bulk DMA write datapath'),
      ('WR03','acc/axi_ext_wr.sv',r'input\s+logic\s+\[31:0\]\s+cpu_wdata_i','32-bit CPU word-store input','Does not consume a DMA byte vector'),
      ('WR04','acc/axi_ext_wr.sv',r'assign\s+m_bready_o\s*=\s*1\x27b1','BREADY always asserted','R0 completion/error lifecycle is separate'),
      ('TOP01','acc/chip_axi_ddr_top.sv',r'\.hold_i\(HOLD_EN && wr_busy\)','reads held while stores not visible','Reuse ordering principle, not current address/control integration'),
      ('RAM01','acc/sram_dp.sv',r'input\s+logic\s+\[31:0\]\s+b_wdata_i','accelerator SRAM writes are 32-bit words','128-bit byte-write memory service needs a new adapter'),
      ('TB01','acc/tb_axi_ext_wr/tb.cpp',r't->m_bresp_i = 0','write unit slave drives only OKAY B response','Baseline PASS is not R0 BRESP/error/reset coverage'),
      ('SIM01','sim_axi_ddr.cpp',r'if \(t\.m_axi_awlen != 0\) aw_bad\+\+','system write model expects AWLEN0','Cannot call existing simulator a multi-beat R0 DMA backend')]
    rows=[]
    for ident,file,pattern,fact,gap in facts:
        text=(ROOT/file).read_text();match=re.search(pattern,text)
        if not match:raise AssertionError('audit anchor changed '+ident)
        rows.append(dict(id=ident,file=file,line=text[:match.start()].count('\n')+1,observed=fact,reuse_decision='reference only; not drop-in',gap=gap))
    return rows


def modules():
    return [dict(module=n,stage=s,responsibility=r,status='proposed_not_implemented',production_touch=False) for n,s,r in [
      ('r0_contract_pkg','R0-F','wire offsets/status/capability constants; no model arithmetic'),
      ('r0_desc_frontend','R0-F','one 192-byte snapshot, header/epoch/tag/unused-field validation'),
      ('r0_region_guard','R0-F','64-bit byte spans/65-bit overflow/permissions/strides; region config frozen while busy'),
      ('r0_transfer_planner','R0-F','copy/gather/zero segments <=256B and no 4KiB crossings; all-index precheck'),
      ('r0_retire_epoch','R0-F','one 64-byte completion latch, fence/error/poison/quiesce/epoch lifecycle'),
      ('r0_top','R0-F','standalone command and abstract transport ports; one transaction at a time'),
      ('r0_transport_backend','R0-T','actual 128-bit read/write datapath and bounded unaligned/narrow transfers'),
      ('r0_axi_adapter','R0-T','64-bit AXI transport and R/B response/drain; no silent address truncation'),
      ('r0_credit_pipeline','R0-P','up to128 transactions, returned-data buffering/ID tracking and throughput stress'),
      ('r0_soc_wrapper','R0-I','later bus/MMIO/CPU/cache integration, DM/120MHz/regression gates')]]


def acceptance():
    cases=[
      ('descriptor','192B little-endian/reserved/unused/version','bad fields reject before transfer'),
      ('tag_epoch','duplicate/out-of-sequence/stale tag','single rejected completion, no data side effects'),
      ('dependency','wait_tag not retired','reject/stop; never speculative execution'),
      ('capability','valid MATRIX_JOB on R0-F','REJECTED/UNSUPPORTED; no arithmetic or fake result'),
      ('address64','above4GiB and Engram row384006167','full address preserved; no truncation'),
      ('overflow','base+length and stride-product carry','reject before backend request'),
      ('permissions','readonly destination / span across regions','reject'),
      ('copy_alias','source/dest overlap','reject; not memmove'),
      ('copy_tails','1/15/16/17/255/256/257 bytes','exact segment bytes and byte enables delegated to backend'),
      ('page_boundary','source and destination different offsets near4KiB','all segments <=256B and within both boundaries'),
      ('gather_masks','duplicate IDs and -1 mask','ordered copy/zero plan, no arithmetic interpretation'),
      ('gather_preflight','last ID OOB/-2/count17','no destination operation until all16 indices validated'),
      ('request_stall','backend ready low','request header stable until handshake'),
      ('response_stall','response pending/consumer blocked','no overwrite/lost completion or credit'),
      ('index_error','index-fetch service error','reject/fault before destination operations'),
      ('bus_error','error after some successful segments','bytes_done success prefix only; dst/token invalid'),
      ('fence','prior service response/write visibility pending','no early success/publication'),
      ('CQ_stall','cpl_ready low','64B completion stable; no next command acceptance'),
      ('quiesce','soft reset while transport outstanding','stop new requests; wait backend quiescent before epoch reuse'),
      ('late_response','old epoch response around quiesce','cannot write newly owned buffer'),
      ('epoch_wrap','0xffffffff reset request','reject/context reinitialization; no silent wrap'),
      ('parameter1','R0-F single outstanding slot','explicit valid bit; no reuse of legacy TD=1 FIFO'),
      ('transport_bytes','R0-T real data/unaligned/read overfetch','exact bytes, no unauthorized aligned over-read'),
      ('write_response','R0-T independent AW/W/B stalls/error','completion only after successful write responses'),
      ('pipeline128','R0-P credits2/8/128 + reordered responses','capacity/ID/poison/drain checked before A-rate claims'),
      ('integration','R0-I new wrapper with existingSoC','full quick50/50,120MHz+DM preserved; no FPGA-only primitives')]
    return [dict(id=f'R0-C{i:02d}',area=a,stimulus=b,required_result=c,status='planned_R0_not_run') for i,(a,b,c) in enumerate(cases,1)]


def main():
    for name in ('reuse','modules','acceptance'):(ROOT/'prof'/('deepseek_r0_'+name+'.csv')).unlink(missing_ok=True)
    (ROOT/'prof/deepseek_r0_review_run.json').unlink(missing_ok=True)
    facts=audit();before={p:h(ROOT/p) for p in SOURCES}
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d_%H%M%S')
    work=Path(tempfile.mkdtemp(dir=ROOT/'.scratch',prefix='r0_review_e47_'+stamp+'_'))
    (ROOT/'.scratch/deepseek_r0_scope_latest_dir.txt').write_text(str(work)+'\n')
    mutant=work/'read_mutant';mutant.mkdir()
    original=(ROOT/'acc/axi_ext_rd.sv').read_text()
    old="if (m_rresp_i != 2'b00) err_o <= 1'b1;"
    assert original.count(old)==1
    (mutant/'axi_ext_rd.sv').write_text(original.replace(old,''))
    pids={};lock=threading.Lock()
    def run(name,args,env_extra,expected_failure):
        env=dict(os.environ,CCACHE_DISABLE='1',CCACHE_DIR=str(work/'ccache'),CCACHE_TEMPDIR=str(work/'ccache_tmp'),**env_extra);log=work/(name+'.out')
        with log.open('w') as stream:
            proc=subprocess.Popen(args,cwd=ROOT,env=env,stdout=stream,stderr=subprocess.STDOUT)
            with lock:pids[name]=proc.pid;(work/'pids.json').write_text(json.dumps(pids)+'\n')
            rc=proc.wait(timeout=300)
        text=log.read_text()
        if expected_failure:
            assert rc==1 and ('FAIL' in text or 'VIOLATION' in text),(name,rc,'expected semantic failure')
        else:assert rc==0 and 'PASS' in text and 'FAIL' not in text,(name,rc,'baseline failed')
        return dict(name=name,exit_code=rc,expected_failure=expected_failure,scope='legacy module only',raw=text)
    def reads():
        base=dict(OUT=str(work/'rd_base'),CONFIGS='16 3 48 8')
        a=run('read_baseline',['bash','acc/tb_axi_ext_rd/run.sh','20'],base,False)
        b=run('read_no_error_flag',['bash','acc/tb_axi_ext_rd/run.sh','6'],dict(OUT=str(work/'rd_mut'),CONFIGS='16 3 48 8',DUT_DIR=str(mutant)),True)
        return [a,b]
    def writes():
        a=run('write_baseline',['bash','acc/tb_axi_ext_wr/run.sh'],dict(TB_OUT=str(work/'wr_base')),False)
        b=run('write_no_pending_busy',['bash','acc/tb_axi_ext_wr/run.sh','-DMUT_BUSY_NO_OUT'],dict(TB_OUT=str(work/'wr_mut')),True)
        return [a,b]
    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as executor:
        results=[executor.submit(reads),executor.submit(writes)]
        units=[]
        for result in results:units.extend(result.result())
    assert before=={p:h(ROOT/p) for p in SOURCES},'production/test source changed'
    for u in units:
        print('LEGACY_UNIT',u['name'],'exit',u['exit_code'],'expected_failure',u['expected_failure'],flush=True)
        print(u['raw'].strip(),flush=True)
    artifacts={}
    for name,rows in [('reuse',facts),('modules',modules()),('acceptance',acceptance())]:
        dst=ROOT/'prof'/('deepseek_r0_'+name+'.csv')
        with dst.open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
        artifacts[dst.name]=h(dst)
    report=dict(experiment='E47',review='R0-F standalone front-end/transfer planner first; no new R0 RTL',
        source_sha256=before,reviewer_sha256=h(Path(__file__)),artifact_sha256=artifacts,
        facts=len(facts),proposed_modules=len(modules()),planned_acceptance_cases=len(acceptance()),
        legacy_units=[{k:v for k,v in u.items() if k!='raw'} for u in units],
        legacy_read_baseline=dict(parameters='MAXB16/WT3/CRED48/TD8',normal_seeds='0..20',injected_error_seeds='100..110'),
        legacy_write_baseline=dict(seeds='1..6',cycles_per_seed=200000),
        new_R0_RTL_written=False,new_R0_RTL_tested=False,production_sources_unchanged=True,
        full_quick_rerun=False,integration_and_timing_verified=False,
        reference_level='text anchors plus unchanged legacy module simulation; not full SV elaboration or R0 acceptance')
    (ROOT/'prof/deepseek_r0_review_run.json').write_text(json.dumps(report,indent=2)+'\n')
    print('E47 REVIEW PASS legacy read32/write6 seeds and2 semantic mutations; R0 acceptance cases planned only',flush=True)

if __name__=='__main__':main()
