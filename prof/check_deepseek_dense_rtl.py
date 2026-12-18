#!/usr/bin/env python3
"""E79 multi-format RTL fixtures: immutable C candidates + Fraction arithmetic."""
import argparse
from pathlib import Path
import random,json
import check_deepseek_matrix_formats as mf
import check_deepseek_numeric_ref as nr
import deepseek_fp8_mapping as fp
from deepseek_dense_contract import pack

ROOT=Path(__file__).resolve().parents[1]
def prepare(out):
    out.mkdir(parents=True,exist_ok=True);mf.WORK=out
    libs=[mf.build(o) for o in ('O0','O2')];rng=random.Random(79015);cases=[];matrix_count=0
    for fmt,name in enumerate(('fp8','bf16','router')):
        shapes=[(16,0,32),(16,0,512),(3,16,640),(1,32,1280),(16,0,1024)]
        shapes += [(1,16,k) for k in range(32,513,32)]
        if fmt==0:shapes += [(4,32,64),(4,0,32)]
        for rows,ms,n in shapes:
            matrix_count+=1;m=ms+rows;x,weights,sa,_=mf.fixture(name,rows,n)
            width=(1,2,4)[fmt];ww=1 if fmt==0 else 2
            if fmt==2:
                x=b''.join((int.from_bytes(x[j*4:j*4+4],'little')+1+(j%127)).to_bytes(4,'little') for j in range(n))
            scales=[rng.randrange(122,132) for _ in range(((m+31)//32)*(n//32))]
            if fmt==0 and rows==4:
                if n==64:
                    x=bytes([126]*32+[254]*32);weights=[bytes([126]*n) for _ in range(rows)];sa=[254,254]
                else:
                    x=bytes([1]*n);weights=[bytes([v]*n) for v in (56,184,126,254)];sa=[0]
                scales[(ms//32)*(n//32):(ms//32+1)*(n//32)]=[254]*(n//32)
            raw=bytes(ms*n*ww)+b''.join(weights)
            sw=scales[(ms//32)*(n//32):(ms//32+1)*(n//32)] if fmt==0 else [127]*(n//32)
            seeds=[0]*rows
            for off in range(0,n,512):
                k=min(512,n-off);last=off+k==n
                xt=x[off*width:(off+k)*width];sat=sa[off//32:(off+k)//32];swt=sw[off//32:(off+k)//32]
                expected=[];bf=[]
                for r in range(rows):
                    wr=weights[r][off*ww:(off+k)*ww]
                    c=[mf.c_dot(lib,(1,2,4)[fmt],xt,wr,sat,swt,k,seeds[r],16 if fmt!=2 else 32) for lib in libs]
                    assert c[0]==c[1] and c[0][0]==0
                    total=seeds[r]
                    for base in range(0,k,32):
                        part=0
                        for j in range(base,base+32):
                            a=int.from_bytes(xt[j*width:(j+1)*width],'little');b=int.from_bytes(wr[j*ww:(j+1)*ww],'little')
                            if fmt==0:a=nr.ref_decode(8,a);b=nr.ref_decode(8,b)
                            else:
                                if fmt==1:a<<=16
                                b<<=16
                            p=fp.op(a,b,True)
                            if fmt==0:part=fp.op(part,p)
                            else:total=fp.op(total,p)
                        if fmt==0:
                            part=fp.op(part,nr.ref_decode(80,sat[base//32]),True)
                            total=fp.op(total,fp.op(part,nr.ref_decode(80,swt[base//32]),True))
                    assert fp.equal_fp32(total,c[0][1]);expected.append(total)
                    bf.append(nr.ref_encode(16,total)[1] if last and fmt!=2 else 0)
                records=pack(fmt,raw,scales,m,n,ms,off,rows)
                cases.append(dict(fmt=fmt,rows=rows,k=k,last=int(last),ms=ms,n=n,off=off,gen=off//512+1,
                    seed=seeds,act=[int.from_bytes(xt[j*width:(j+1)*width],'little') for j in range(k)],sa=sat,
                    memory=records,expected=expected,bf=bf))
                seeds=expected
    with (out/'dense.txt').open('w') as f:
        f.write(str(len(cases))+'\n')
        for c in cases:
            v=[c[k] for k in ('fmt','rows','k','last','ms','n','off','gen')]+c['seed']+c['act']+c['sa']+[len(c['memory'])]
            v+=sum((list(a) for a in c['memory']),[])+c['expected']+c['bf']
            f.write(' '.join(map(str,v))+'\n')
    meta=dict(matrix_cases=matrix_count,tile_cases=len(cases),row_tiles=sum(c['rows'] for c in cases),formats=3)
    for args in ((0,bytes(32),[127],1,32,-16,0,1),(0,bytes(32),[127],1,32,0,-512,1),(3,bytes(32),[127],1,32,0,0,1)):
        try:pack(*args)
        except ValueError:pass
        else:raise AssertionError('invalid canonical layout accepted')
    (out/'dense_meta.json').write_text(json.dumps(meta,indent=2)+'\n')
    print('PASS dense C O0/O2/Fraction',json.dumps(meta,sort_keys=True))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--prepare',type=Path,required=True);prepare(p.parse_args().prepare.resolve())
