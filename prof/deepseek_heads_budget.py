#!/usr/bin/env python3
"""FP32 head-group SRAM estimate, not a linked/executed 512/640-row kernel."""
import argparse
import csv
import json


def budget(heads,positions,omit_score=False):
    parts=dict(staging=16*512*4,queries=heads*512*4,accumulators=heads*512*4,
               scores=0 if omit_score else heads*((positions+3)//4*4)*4,
               sums=heads*4,indices=positions*4,control_stack=24*1024,
               alignment_guards_config_allowance=2*1024)
    total=sum(parts.values())
    return dict(group=heads,positions=positions,**parts,total_bytes=total,fits_128k=total<=128*1024,
                fits_current_vfu=positions<=512)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--check',action='store_true');p.add_argument('--mutate-omit-score',action='store_true')
    p.add_argument('--csv')
    a=p.parse_args()
    if a.mutate_omit_score and not a.check:p.error('mutation requires --check')
    rows=[budget(g,s,a.mutate_omit_score) for s in (65,512,640) for g in (1,4,8,16,64)]
    if a.check:
        by={(r['group'],r['positions']):r for r in rows}
        assert not by[16,512]['fits_128k'], '16-head/512-row score allocation omitted'
        assert not by[16,640]['fits_128k'], '16-head/640-row allocation understated'
        assert by[16,65]['total_bytes']==129604, '65-row estimate anchor differs'
        assert by[8,640]['fits_128k'] and not by[8,640]['fits_current_vfu']
    if a.csv:
        with open(a.csv,'w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator='\n');w.writeheader();w.writerows(rows)
    print(json.dumps(rows,indent=2))
    if a.check:print('BUDGET CHECK PASS (calculation, not execution)')


if __name__=='__main__':main()
