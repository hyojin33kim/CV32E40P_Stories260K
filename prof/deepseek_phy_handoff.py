#!/usr/bin/env python3
"""E76 vendor qualification questions and conditional handoff timing budgets.
Public feature claims do not qualify two physical DDR masters or bound handoff latency.
"""
from decimal import Decimal
import math
import deepseek_shared_ddr as shared

STAGES=('DRAIN','PARK','RELEASE','GUARD','CONTEXT','RESUME')
SOURCES=[
 dict(id='S1',url='https://ddr-phy.org/',fact='DFI defines the MC-PHY interface; it does not constrain the PHY-memory physical interface.',limit='No two-PHY same-DRAM support or handoff bound established.'),
 dict(id='S2',url='https://www.synopsys.com/designware-ip/interface-ip/ddr/ddr54-phy.html',fact='Public DDR5/4 PHY features include up to8400Mbps, DFI5.0 and up to4 trained states/frequencies with switching below3us.',limit='Trained-state switching on the advertised PHY is not cross-tile dual-PHY mastership transfer; no7Gbps two-master qualification.'),
 dict(id='S3',url='https://www.cadence.com/en_US/home/tools/silicon-solutions/design-ip/memory-interface-and-storage-ip/ddr-lpddr-phy-and-controller/ddr-lpddr-phy-controller.html',fact='Public family features list training, optional clock gating and I/O retention capability.',limit='Neither retention nor multi-port host interface establishes two physical PHYs sharing one DRAM.'),
 dict(id='S4',url='https://docs.amd.com/r/en-US/pg456-integrated-mc/DRAM-Power-Down-and-Self-Refresh',fact='PG456 v1.0 notes no self-refresh for DDR5 RDIMM configurations in DDRMC5C.',limit='Configuration-specific FPGA example, not the selected ASIC IP; do not generalize self-refresh support.'),
]


def questions():
    entries=[
      ('Q01','two-master physical topology','Written qualification of same DDR attached to two separate PHYs at7Gbps with exact process/package/DRAM/ranks/PCB, non-owner loading and SI/termination corner results.'),
      ('Q02','pin release and non-owner behavior','Pin-by-pin OE/Hi-Z/termination/control for CA/CS/CK/DQ/DQS/reset; release and enable bounds, powered-off leakage and isolation behavior; ALERT/shared input routing.'),
      ('Q03','clock and reset continuity','Approved CK owner/phase or stop/restart sequence, PHY PLL/DLL dependencies and DRAM state; prevent new owner initialization/reset from destroying shared memory.'),
      ('Q04','drain and common DRAM state','Bound request admission stop, controller plus DFI/PHY/device pipeline drain, writes visible/recovered, bank/timing state parked consistently; no AXI-B-only completion claim.'),
      ('Q05','refresh and maintenance','One refresh authority and residual deadline across handoff and fault, temperature derating, scrub/tracking scheduling, documented self-refresh availability if used.'),
      ('Q06','two PHY contexts and shared DRAM settings','Save/restore both local PHY delays/Vref/equalizer and DRAM-side MR/ODT/training state; prove compatibility or define non-destructive transition and retraining costs.'),
      ('Q07','data-preserving resume','Define reserved scratch for any training, prove Weight/KV/mailbox retained across both directions and tracking/PVT; distinguish warm resume from destructive cold init.'),
      ('Q08','fault containment','Timeout/stale ACK/reset/power loss behavior; independent isolation evidence before peer enable and continued memory maintenance, without automatic unsafe takeover.'),
      ('Q09','bounded two-channel pair timing','Per-stage min/max in both directions at PVT/load/refresh/tracking corners; define pair parallel/serial dependencies, arbitration bound and exact req-to-peer-ready measurement points.'),
    ]
    return [dict(id=i,topic=t,acceptance=a,status='unknown',vendor_document_reference='',physical_support_established=False) for i,t,a in entries]


def template():
    return [dict(stage=s,min_us=None,max_us=None,basis='not provided',scope='whole two-DDR pair, one-way request-to-peer-ready') for s in STAGES]


def bounds(rows):
    if len(rows)!=6 or {r['stage'] for r in rows}!=set(STAGES):raise ValueError('unique six stages required')
    lower=Decimal(0);upper=Decimal(0);missing=[]
    for r in rows:
        lo,hi=r['min_us'],r['max_us']
        if lo is None and hi is None:missing.append(r['stage']);continue
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in (lo,hi)) or lo>hi:
            raise ValueError('invalid time interval; finite nonnegative min<=max, both present or both unknown')
        lower+=Decimal(str(lo));upper+=Decimal(str(hi))
    return dict(components_complete=not missing,unknown_stages=missing,
        lower_us=float(lower) if not missing else None,upper_us=float(upper) if not missing else None,
        known_component_min_sum_us=float(lower),known_component_max_sum_us=float(upper),
        actual_handoff_bound_verified=False,two_phy_support_established=False,
        note='Arithmetic on supplied intervals only; component maxima must cover the same complete operating envelope and serial boundaries.')


def handoff_budget(tiles,payload_bytes,collectives_per_token,target_tps,comm_fraction,eff=0.8):
    if type(tiles)!=int or tiles<2 or type(payload_bytes)!=int or payload_bytes<=0 or payload_bytes%4 or type(collectives_per_token)!=int or collectives_per_token<=0:
        raise ValueError('shape')
    if any(type(v) not in (int,float) or not math.isfinite(v) for v in (target_tps,comm_fraction,eff)) or target_tps<=0 or not 0<comm_fraction<=1 or not 0<eff<=1:
        raise ValueError('rate/fraction')
    pair_rate=Decimal(shared.PAIR_RAW_BPS)*Decimal(str(eff))/Decimal(10**6)
    turns=4*(tiles-1)
    data_us=Decimal(turns)*Decimal(payload_bytes)/pair_rate
    available_us=Decimal(10**6)*Decimal(str(comm_fraction))/Decimal(str(target_tps))
    collective_budget=available_us/Decimal(collectives_per_token)
    headroom=collective_budget-data_us
    return dict(tiles=tiles,payload_bytes=payload_bytes,illustrative_collectives_per_token=collectives_per_token,
        illustrative_target_tps=target_tps,illustrative_comm_fraction=comm_fraction,efficiency=eff,
        allocated_exchange_us_per_token=float(available_us),data_us_per_collective=float(data_us),
        handoffs_per_collective=turns,data_only_fits_budget=headroom>=0,
        required_oneway_h_max_us=float(headroom/Decimal(turns)) if headroom>=0 else None,
        product_target_approved=False,actual_handoff_bound_verified=False,performance_measured=False,
        note='Requirement on h under serialized E75 exchange, not a physical capability or whole-token feasibility result.')


def budgets():
    return [handoff_budget(n,p,c,t,f) for n in (2,4,8,16) for p in (10240,20480,81920)
            for c in (40,80,160) for t in (1,10,100) for f in (0.1,0.25)]
