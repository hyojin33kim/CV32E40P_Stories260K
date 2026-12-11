#!/usr/bin/env python3
"""Offline event-model acceptance and source mutation checks, not RTL simulation."""
import hashlib
import importlib.util
import json
import sys
from pathlib import Path
import deepseek_native_bank_contract as contract
import deepseek_weight_image as image
import deepseek_matrix_formats as formats
import check_deepseek_weight_image as fixtures
import deepseek_axi_backend_plan as axi

ROOT=Path(__file__).resolve().parents[1]
WORK=ROOT/'.scratch/deepseek_native_bank_e68'


def reject(fn):
    try:fn()
    except ValueError:return
    raise AssertionError('required rejection missing')


def drain(b,kind,error_word=None):
    for _ in range(1000):
        response=getattr(b,kind)
        if response is not None:
            for __ in range(3):
                b.tick(error_word=error_word)
                assert getattr(b,kind)==response,'unstable held response'
            return response
        b.tick(native_ready=b.clock%3!=0,native_rsp_ready=b.clock%5!=0,error_word=error_word)
    raise AssertionError('bounded progress under fair stalls')


def fresh(mod=contract):
    lease=mod.Lease();token=lease.begin(7,('fp8',0,0,16,512),False,1)
    return lease,mod.Bridge(lease),token


def protocol(mod=contract):
    count=0
    for window in mod.WINDOWS:
        for size in range(5):
            width=1<<size
            for lane in range(0,16,width):
                for pattern in (0,((1<<width)-1)<<lane,0x5555&(((1<<width)-1)<<lane)):
                    lease,b,t=fresh(mod);a=window.base+32+lane
                    data=int.from_bytes(bytes(range(16)),'little')
                    expected=bytearray([0xa5])*window.size
                    assert not b.accept_w(data,pattern,True),'W before AW accepted'
                    assert b.begin(True,a,size,1,t)
                    assert b.accept_w(data,pattern,True)
                    if pattern:
                        b.tick(native_rsp_ready=False)
                        b.tick(native_rsp_ready=False)
                        assert b.b is None,'B before native response retired'
                    assert drain(b,'b')==(mod.OKAY,)
                    b.consume_b()
                    wi=mod.WINDOWS.index(window)
                    for j in range(width):
                        if pattern>>(lane+j)&1:expected[32+lane+j]=lane+j
                    assert b.memory[wi]==expected,'byte enables/guard bytes'
                    assert b.begin(False,a,size,1,t)
                    value,status,last=drain(b,'r');assert status==0 and last
                    for j in range(width):assert (value>>(8*(lane+j)))&255==expected[32+lane+j],'read lane'
                    b.consume_r();assert b.quiet();count+=1
    # Full four-word beat; actual native retirement precedes B.
    lease,b,t=fresh(mod);assert b.begin(True,image.BANKS[0],4,1,t)
    b.accept_w(0,65535,True)
    b.tick(native_ready=False);assert not b.commits and b.b is None
    assert drain(b,'b')==(0,);assert len(b.commits)==4
    b.consume_b()
    # Invalid whole extent: reject without touching native SRAM.
    for a,size,beats in ((image.LOCAL+0x2000,4,1),(image.SCALE+240,4,2),(image.BANKS[0]&0xffffffff,2,1)):
        lease,b,t=fresh(mod);assert b.begin(True,a,size,beats,t)
        for i in range(beats):assert b.accept_w(0,((1<<(1<<size))-1)<<((a+i*(1<<size))&15),i==beats-1)
        assert drain(b,'b')==(mod.DECERR,);assert not b.commits;b.consume_b()
    for a,n in ((-1,4),(1<<64,4),(image.SCALE+255,2),(image.LOCAL+0x2000,4),(image.BANKS[0]&0xffffffff,4)):
        reject(lambda:mod.decode(a,n))
    for fault in (0,2,3):
        lease,b,t=fresh(mod);b.begin(True,image.BANKS[0],4,1,t);b.accept_w(0,65535,True)
        assert drain(b,'b',fault)==(mod.SLVERR,),'native error lost'
        b.consume_b();lease.cq(7,t,1,False);reject(lambda:lease.publish(b.quiet()))
        assert any(c['write'] for c in b.commits),'test includes partial committed error'
    lease,b,t=fresh(mod);b.begin(False,image.BANKS[0],4,3,t)
    for i in range(3):
        _,status,last=drain(b,'r',0);assert status==mod.SLVERR and last==(i==2);b.consume_r()
    assert len(b.commits)==1 and b.quiet()
    lease,b,t=fresh(mod);b.begin(True,image.BANKS[0],2,1,t+1);b.accept_w(0,15,True)
    assert drain(b,'b')==(mod.SLVERR,) and not b.commits
    for fault in ('last','strobe','alignment'):
        lease,b,t=fresh(mod)
        if fault=='alignment':reject(lambda:b.begin(True,image.BANKS[0]+1,2,1,t))
        else:
            b.begin(True,image.BANKS[0],0,1,t)
            reject(lambda:b.accept_w(0,2 if fault=='strobe' else 1,fault!='last'))
        lease.stop();assert not b.stop_ack(True,True,True),'fatal must require isolation'
    return count


def ownership(mod=contract):
    lease,b,t=fresh(mod)
    reject(lambda:lease.publish(True));reject(lambda:lease.cq(8,t,1,True));reject(lambda:lease.cq(7,t+1,1,True))
    reject(lambda:lease.cq(7,t,2,True));lease.cq(7,t,1,True);reject(lambda:lease.cq(7,t,1,True))
    lease.native_pending=1;reject(lambda:lease.publish(True));lease.native_pending=0
    reject(lambda:lease.publish(False));lease.publish(True);lease.claim_consumer(t)
    reject(lambda:b.direct_word('CONSUMER',t,image.BANKS[0],True))
    lease.native_pending=1;reject(lambda:lease.release(t));lease.native_pending=0;lease.release(t)
    t2=lease.begin(8,('fp4',1,0,3,128),True,1);assert t2!=t
    lease.cq(8,t2,1,True);lease.publish(True)
    reject(lambda:lease.claim_consumer(t2));reject(lambda:lease.claim_decoder(t))
    lease.claim_decoder(t2);reject(lambda:b.direct_word('DECODER',t2,image.SCALE,True))
    reject(lambda:b.direct_word('DMA',t2,image.BANKS[0],True))
    lease.native_pending=1;reject(lambda:lease.decoder_done(t2));lease.native_pending=0
    lease.decoder_done(t2);lease.claim_consumer(t2);lease.release(t2)
    # Stop keeps admitted write alive and retains lease until B consumption.
    lease,b,t=fresh(mod);lease.stop()
    for signal in ('arvalid','awvalid','wvalid'):
        assert not b.stop_ack(True,True,True,**{signal:True}),'live VALID ACK'
    for flags in ((False,True,True),(True,False,True),(True,True,False)):
        assert not b.stop_ack(*flags),'client still active'
    assert b.begin(True,image.BANKS[0],4,1,t,master_quiet=False)
    assert not b.stop_ack(True,True,True)
    b.accept_w(0,65535,True);b.tick(native_rsp_ready=False)
    assert not b.stop_ack(True,True,True),'pending native ACK'
    drain(b,'b');assert not b.stop_ack(True,True,True),'held B ACK'
    b.consume_b();assert b.stop_ack(True,True,True)
    b.release_stop(master_quiet=True,decoder_quiet=True,consumer_quiet=True);assert lease.state=='FREE'
    lease,b,t=fresh(mod);b.begin(False,image.BANKS[0],4,1,t);lease.stop();drain(b,'r')
    assert not b.stop_ack(True,True,True),'held R ACK';b.consume_r();assert b.stop_ack(True,True,True)
    lease,b,t=fresh(mod);lease.stop();lease.native_pending=1
    assert not b.stop_ack(True,True,True);lease.native_pending=0
    reject(lambda:b.begin(False,image.BANKS[0],2,1,t,master_quiet=True))


def load_images(mod=contract):
    tiles=bursts=0
    for fmt,encoding in fixtures.PATHS:
        m,n=19,640;raw,scales=fixtures.source(fmt,m,n);blob,sha=image.build(raw,scales,fmt,encoding,m,n)
        lease=mod.Lease();b=mod.Bridge(lease)
        for mi,ki in ((0,0),(1,1)):
            _,spans=image.copy_plan(blob,sha,mi,ki)
            t=lease.begin(tiles+1,(fmt,mi,ki,min(16,m-mi*16),min(512,n-ki*512)),encoding==image.COMPACT4,len(spans))
            for seq,s in enumerate(spans,1):
                done=0
                while done<s['length']:
                    address=s['dst']+done
                    length=min(256,s['length']-done,4096-address%4096)
                    for burst in axi.phase_plan(address,length):
                        assert b.begin(True,burst.address,burst.size,burst.beats,t)
                        for index,a in enumerate(burst.beat_addresses()):
                            width=1<<burst.size;lane=a%16;offset=s['src']-image.BASE+a-s['dst']
                            payload=blob[offset:offset+width];assert len(payload)==width
                            data=int.from_bytes(payload,'little')<<(8*lane)
                            assert b.accept_w(data,((1<<width)-1)<<lane,index==burst.beats-1)
                            if index!=burst.beats-1:
                                for _ in range(100):
                                    if not b.ops and b.pending is None:break
                                    b.tick()
                                else:raise AssertionError('interbeat progress')
                        assert drain(b,'b')==(0,);b.consume_b();bursts+=1
                    done+=length
                lease.cq(tiles+1,t,seq,True)
            lease.publish(b.quiet());k=min(512,n-ki*512);rows=min(16,m-mi*16);f=formats.FORMATS[fmt]
            if encoding==image.COMPACT4:
                lease.claim_decoder(t)
                reads=writes=0
                for base in image.BANKS:
                    # Each captured packed word expands into two words; backwards avoids overwrite.
                    for off in range(k*2-4,-1,-4):
                        packed=b.direct_word('DECODER',t,base+off);reads+=1
                        expanded=bytes(image.FP4_TO_FP8[(packed>>(4*j))&15] for j in range(8))
                        for j in (0,1):
                            b.direct_word('DECODER',t,base+off*2+j*4,True,int.from_bytes(expanded[j*4:j*4+4],'little'));writes+=1
                assert (reads,writes)==(k*2,k*4)
                lease.decoder_done(t)
            lease.claim_consumer(t)
            stride=n*f['stored_bits']//8
            rawtile=b''.join(raw[(mi*16+r)*stride+ki*512*f['stored_bits']//8:(mi*16+r)*stride+(ki*512+k)*f['stored_bits']//8] for r in range(rows))
            expected=formats.pack_weights(rawtile,fmt,rows,k)
            for bank in range(4):
                for group in range(f['bank_bytes']):
                    for off in range(0,k*4,4):
                        got=b.direct_word('CONSUMER',t,image.BANKS[bank]+group*2048+off)
                        assert got==int.from_bytes(expected[bank][group*2048+off:group*2048+off+4],'little'),'consumer bank payload'
            for r in range(rows if fmt=='fp4' else 1 if fmt=='fp8' else 0):
                owner=mi*16+r if fmt=='fp4' else (mi*16)//32;offset=owner*(n//32)+ki*16
                assert bytes(b.memory[4][r*16:r*16+k//32])==scales[offset:offset+k//32],'scale ownership/stride'
            lease.release(t);tiles+=1
    return tiles,bursts


def main():
    WORK.mkdir(parents=True,exist_ok=True)
    out=ROOT/'prof/deepseek_native_bank_run.json';out.unlink(missing_ok=True)
    lanes=protocol();ownership();tiles,bursts=load_images()
    edits={
      'drop_be':("if op['be']>>j&1:","if True:"),
      'read_lane':('shift=8*((address&15)+j)','shift=8*j'),
      'early_b':("if t['index']==t['beats']:self.b=(t['status'],)","if t['index']==t['beats']:self.b=(t['status'],)"),
      'ignore_epoch':('epoch!=self.epoch or ','False or '),
      'ignore_generation':('token!=self.generation or ','False or '),
      'skip_decode':("'DECODE_WAIT' if self.compact else 'READY'","'READY'"),
      'consumer_write':("client=='CONSUMER' and not write","client=='CONSUMER'"),
      'release_pending':("self.state!='RUNNING' or self.native_pending","self.state!='RUNNING' or False"),
      'ack_live_valid':('not (arvalid or awvalid or wvalid)','True'),
      'ack_native_pending':('and self.lease.native_pending==0','and True'),
      'ack_master':("and master_quiet and decoder_quiet","and True and decoder_quiet"),
      'error_status':("self.tx['status']=SLVERR","self.tx['status']=OKAY"),
      'hole_decode':("if len(found)!=1:raise ValueError('unmapped/cross-window')","if len(found)!=1:return (0,0)"),
    }
    # Move B publication into W acceptance, before native work, as an actual mutation.
    edits['early_b']=("t['index']+=1;self._advance();return True","t['index']+=1;self._advance();self.b=(t['status'],) if t['index']==t['beats'] else None;return True")
    text=Path(contract.__file__).read_text();detected=[]
    for name,(old,new) in edits.items():
        assert old in text,name
        p=WORK/(name+'.py');p.write_text(text.replace(old,new))
        spec=importlib.util.spec_from_file_location(name,p);module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
        try:protocol(module);ownership(module)
        except AssertionError:detected.append(name);print('DETECTED',name)
        else:raise AssertionError('escaped mutation '+name)
    capacities=[contract.dedicated_capacity(g) for g in (8,16)]
    assert [x['selected_bytes'] for x in capacities]==[325120,407360]
    report=dict(experiment='E68',scope='software event model only; proposed interface, no RTL/GPU/timing',
        lane_strobe_cases=lanes,image_tiles=tiles,axi_bursts=bursts,mutations=detected,
        windows=[dict(name=w.name,base=w.base,size=w.size) for w in contract.WINDOWS],capacities=capacities,
        native_costs=dict(full_128bit_beat_words=4,fp4_full_tile_decoder_reads=1024,fp4_full_tile_decoder_writes=2048,fp4_full_tile_decoder_bytes=12288,fp4_full_tile_scale_preload_words=64),
        sources={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (Path(contract.__file__),Path(__file__))})
    out.write_text(json.dumps(report,indent=2)+'\n')
    print('PASS lanes/strobes',lanes,'image tiles',tiles,'AXI bursts',bursts,'mutations',len(detected))
    print('PASS ownership/ordered CQ/native error/stop/held responses; capacity',*[x['selected_bytes'] for x in capacities])
    print('NOT VERIFIED RTL/native SRAM/CDC/physical map/throughput; no quick rerun')

if __name__=='__main__':main()
