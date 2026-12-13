# 공유 DDR 소유권 인계·선형 TP 스케줄 — E75

> 후속 [DDRC/PHY 지원조건·지연 요구 E76](DEEPSEEK_PHY_HANDOFF_QUALIFICATION.md): 실제 지원/지연은 미확정이며, 공개 trained-state 전환시간과 두-PHY 인계시간을 구분한다.

2026-12-13, 소유자 PR70 병합 main6840428 기준. **소프트웨어 계약·조건부 계산이며 DDRC/PHY/RTL/전체 모델의 동작 증명이 아니다.**

## 확정 입력과 열린 조건

소유자 입력:
- 전용 DDR 없음. 각 타일의 왼쪽 DDR 2개는 왼쪽 타일과, 오른쪽 2개는 오른쪽 타일과 공유한다.
- **동일 DDR에 양쪽 타일의 DDRC/PHY가 각각 물리 연결**된다. 한 소유자가 대부분 사용하며 인접 타일에 배타적 구동권을 잠시 넘긴다.
- DDR5 64 data bits, bit당7 Gbps, DDRC당16/32 GB 옵션. 타일당 동시 점유2개 기준.
- SRAM16/32/64/128 MB 옵션, Weight·K/V DDR 상주. SRAM의 MB/MiB는 미확정이므로 둘 다 계산한다.
- 순차 layer 배치보다 TP를 지향한다. **별도 통신 링크 없이, 공유 DDR의 write→소유권 인계→read를 사용하는 선형 reduce/broadcast**를 이번 기준 스케줄로 확인했다.
- P0(4K/B1/1tps)는 첫 검증 기준이다. GPU 환경 없음·원본 backend 대조 후 수치 정책 결정은 유지한다.

소유자는 후속 응답에서 “맨 마지막 Tile은 오른쪽에 2개 붙어 있으므로 체인은 2(N-1)”로 전체 DDR 수를 확인했다. 공유 pair를 한 번씩만 계상하며 총수는 확정 입력으로 사용한다.

열린 조건: 타일 수, 실제 PHY IP와 배선/종단·CK/refresh 구조, 인계 시간·training 유지 가능성, lookup 상주 위치, 실제 수치 collective/호출 횟수·연산률·shard 배치·비용.

이 입력은 E74의 메모리 계층/용량 미정 상태를 구체화한다. **512 KiB는 과거 A 역할 장부 검토 범위**이고, 새 전체 타일 SRAM 후보는16~128 MB다. group8/M16/K512·외부 logits/host sampling의 과거 선택과 수치 미확정 상태는 별개다. [E74](DEEPSEEK_REQUIREMENTS_V1_REVIEW.md)의 JSON/CSV는 당시 결과로 보존하며 새 설계 파라미터로 소급 변경하지 않는다.

## 물리 자원 장부

DDRC당 `7e9×64/8 = 56 GB/s`, 공유 pair당112 GB/s 원시값이다. 효율80%를 가정하면89.6 GB/s/pair이나 실측값이 아니며 TP 교환·refresh·handoff·불균형과 경쟁한다. DDR5의 내부 subchannel을 다시 곱하지 않는다.

```text
T0 ── [DDR pair E0] ── T1 ── [DDR pair E1] ── T2 ...
       2 physical DDRs        2 physical DDRs
       두 타일 각각 DDRC/PHY 연결, 한쪽만 접근/구동
```

**소유자 확인 유한 chain 장부:** N타일에는 N−1 pair, 실제 DDR은2(N−1)개다. 한 타일이 보이는 좌/우4개를 전용 용량으로 합산하지 않는다. 전체 평균 DDR 점유는 `2(N−1)/N`이며 끝점은 내부 타일과 다르다. 예를 들어8타일이면 DDR14개, 원시 합784 GB/s, DDRC당16/32 GB이면224/448 GB다. `N×112 GB/s`는 이 유한 chain의 정확한 전체 대역폭이 아니다. 소유자가 말한 타일당2개는 내부/정상상태 기준이며 확정된 전체 DDR 수2(N−1)개와 구분한다.

현재 정적 distinct 열거 matrix299,995,619,328 B / matrix+lookup504,077,478,928 B를 모두 이 DDR에 넣는 조건에서:

| DDRC 용량 해석 | Matrix만: 최소 타일 | Matrix+lookup: 최소 타일 |
|---|---:|---:|
|16 GB(decimal)|11|17|
|32 GB(decimal)|6|9|
|16 GiB|10|16|
|32 GiB|6|9|

`ceil(enumerated_bytes / (2×DDRC_capacity)) + 1`로 계산한 **용량 하한 사례**다. 실제 checkpoint alias·E61 layout/padding/scale·KV·runtime state·metadata·여유 공간·접근 가능한 shard 배치를 보장하지 않는다. Lookup의 DDR 상주는 아직 미선택이며, 이 표의 두 번째 열 범위와 혼동하지 않는다. 적은 tile에 들어가지 않는 구성의 timing 민감도 행도 계산하지만 실행 가능 구성으로 표기하지 않는다.

## Pair 소유권 계약 제안

이번 모델은 **같은 edge의 DDR2개를 한 pair로 함께 인계**한다. 채널별 독립 lease는 후속 대안이다. 각 pair에는 left/right 타일 번호와 별도 `epoch`가 있고, 제어 sideband는 이웃 간 req/ack를 전달한다. 이 sideband는 별도 payload 통신 링크가 아니다.

안전한 초기 상태는 외부 초기화로 확정된 left owner·유효 PHY context라고 가정한다. 모델 생성자가 PHY training/초기화를 수행하지 않는다.

```mermaid
stateDiagram-v2
    OWNED --> DRAIN: request(peer), 신규 요청 차단
    DRAIN --> PARK: outstanding=0, write recovery/visibility 완료
    PARK --> RELEASE: bank closed, timing/refresh safe
    RELEASE --> GUARD: old PHY release 확인
    GUARD --> GRANT: break-before-make guard, clock safe
    GRANT --> RESUME: peer context/profile ready, 새 구동권
    RESUME --> OWNED: peer ready, epoch 증가
    DRAIN --> FAULT: timeout/error
    PARK --> FAULT: timeout/error
    RELEASE --> FAULT: timeout/error
    GUARD --> FAULT: timeout/error
    GRANT --> FAULT: timeout/error
    RESUME --> FAULT: timeout/error
```

| 경계 | 필요한 증거/조건 | 허용하지 않는 것 |
|---|---|---|
| DRAIN | 신규 발행 정지, 기존 read/write 완료, write recovery·publication 보장 | AXI B나 controller queue empty 하나로 DDR pin-side 완료 단정 |
| PARK | 이번 제안은 모든 bank closed·관련 timing wait 완료, refresh 여유 확인 | 상대 controller가 모르는 open-row/timing 상태에서 즉시 명령 |
| RELEASE/GUARD | 이전 PHY의 구동 해제 확인, 실제 배선/IP가 요구하는 무구동 간격·clock 안전 확인 | grant 먼저 전달하거나 응답 timeout을 구동 해제로 해석 |
| GRANT/RESUME | peer PHY 준비, DRAM-side mode/ODT/trained 값과의 호환성, 재개 준비 | stale epoch/다른 pair ACK로 접근 허용 |
| FAULT | 새 명령·인계 정지, 별도 fault/maintenance 처리 | timeout 뒤 상대 PHY 강제 활성화·소프트웨어만으로 격리 완료 주장 |

DRAIN 중 이미 접수한 write는 완료·publish할 수 있고 새 write는 받지 않는다. 미완료 또는 미공개 write가 있으면 인계를 진행하지 않는다.

**아직 구현하지 않은 physical gate:** CK 연속성/전환 방법, reset 단일 관리, refresh 주체·deadline, mode register/ODT/training context, non-owner PHY의 입력/출력/종단 상태, 저전력·reset·전원 상실 복구·CDC/격리. 모델의 `*_safe`, `*_ready`, `*_released`는 외부가 보장해야 하는 논리 입력일 뿐 실제 IP 지원 증거가 아니다. FAULT 시 구동을 강제로 없애지 않으며 실제 refresh 계속 수행도 모델링하지 않는다. 실 PHY 계약 없이는 실기에서 안전한 timeout 복구를 확정할 수 없다.

매 인계 재훈련이 필요한지, 사전 training context 복원으로 충분한지는 **미확인**이다. 두 PHY가 공유하는 DRAM-side 설정까지 포함해 판단한다. 일반 DDR5 memory-down 지침의 data point-to-point 배선과 달라 실제 two-master topology의 SI/종단/training 검증이 필요하다. [Altera DDR5 topology 지침](https://docs.altera.com/r/docs/821801/current/pcb-design-guidelines-hssi-emif-mipi-true-differential-pdn-user-guide/ddr5-discrete-component/memory-down-topology-single-rank-x8/x16-or-dual-rank-x8/x16)

## Mailbox와 선형 TP 스케줄

각 pair의 DDR에 비중첩 mailbox를 예약한다. 이번 모델은 pair당 한 in-flight 메시지다. SRAM으로 read 완료·consume ACK를 하기 전 slot을 재사용하지 않는다. `(collective_id, reduce/broadcast phase, edge_index)`를 메시지 식별자로 사용하며 pair epoch는 인계 ACK 식별자다. wire 폭/주소/descriptor ABI를 정의한 것이 아니다. 전송 checksum/ECC/retry·실제 mailbox metadata 바이트·CPU cache coherency는 미구현이다.

시작 조건: 모든 타일의 local partial이 SRAM에 준비됐고, pair별 home owner는 left다. local partial을 만드는 weight 읽기/산술은 이 event trace에 포함하지 않는다.

1. **Reduce, 오른쪽→왼쪽:** 각 edge에서 right에 grant → right가 partial write/commit → left에 grant → left가 read/consume 후 자신의 partial과 결합. 오른쪽 끝에서 root T0까지 순차 진행한다.
2. **Broadcast, 왼쪽→오른쪽:** left가 결과 write/commit → right에 grant → right가 read/consume → left에 반환. T0에서 오른쪽 끝까지 순차 진행한다.
3. Pair는 매 메시지 후 left home으로 복귀한다. 한 번에 한 edge 메시지만 진행해 이 기준 스케줄에 cross-edge 순환 대기를 만들지 않는다. Stall/FAULT가 없고 모든 외부 gate가 유한 시간에 응답한다는 조건의 진행성이다. 무조건적 liveness 증명은 아니다.

N타일·full-vector payload P bytes의 collective 하나당:
- 메시지 `2(N−1)`회, 소유권 인계 **`4(N−1)`회**.
- DDR payload 전송 **`4(N−1)P bytes`**: 각 메시지의 write와 read를 모두 센다.
- Pair 유효 속도 B에서 직렬 data service `4(N−1)P/B`.
- one-way 전체 인계 지연 h를 추가하면 `T_collective = 4(N−1)(P/B + h)`.

h는 request부터 drain/park/release/guard/context 재개까지의 전체 지연이며 짧은 req/ack 신호 지연만이 아니다. 양방향을 1회로 합치지 않는다. 실제 DDR read/write turnaround·metadata 등이 효율 B 또는 추가 장부에 들어가야 한다.

**권고:** 먼저 이 직렬 기준으로 안전성·traffic을 고정한다. 다음에 독립 edge overlap/segmentation/home 정책 변경을 비교한다. Ring wraparound·별도 링크·자동 동시 TP collective는 가정하지 않는다. 수치 정책 전이므로 software reduction은 **uint32 modulo 합산**을 통신 oracle로만 쓴다. FP32 reduction 순서/BF16 cast를 채택·검증한 것이 아니다.

## 조건부 timing과 SRAM 민감도

예: N=8, P=20,480 B(기존 D=5120의 FP32 wire 후보), B=89.6 GB/s:

| one-way 인계 h | collective data | 인계 합계 | collective 합계 |
|---|---:|---:|---:|
|0.1 µs|6.4 µs|2.8 µs|9.2 µs|
|1 µs|6.4 µs|28 µs|34.4 µs|
|10 µs|6.4 µs|280 µs|286.4 µs|
|100 µs|6.4 µs|2800 µs|2806.4 µs|

**1 µs에서도 이 예의 통신 시간 약81%가 인계**다. Collective80회/token을 가정하면 exchange만2.752 ms/token이지만, **80회는 runtime에서 확인한 횟수가 아니다.** 40/80/160회와 BF16 D/FP32 D/FP32 HC×D 크기를 민감도 축으로만 계산한다. Handoff가0.229 µs 정도면 이 payload의 data 시간과 인계 시간이 같아진다. 전체 모델에 공통 적용할 임계값은 아니다.

별도 계산의 weight항은 E74 compact weight+scale15,787,737,088 B/token을 N−1 pair에 이상적으로 균등 분배한 service다. 표의 `illustrative_weight_plus_exchange_us`는 이 이상적 weight와 직렬 통신의 합이다. 실제 shard 배치·전문가 불균형·KV/lookup/nonlinear/compute/추가collective/overlap을 포함하지 않아 **token latency·달성 token/s로 쓰지 않는다.** 용량 조건도 별도로 만족해야 한다.

Borrow 동안 home 타일을 멈추지 않으려면 SRAM prefetch가 필요하다. 한 번의 peer read 또는 write P, peer SRAM 처리시간 d에 대해 예시 blackout은 `2h+P/B+d`. 소비율 r=B를 가정한 prefetch는 `ceil(r×blackout)`. 여기에 과거 E44 named workspace344,064 B와 좌/우 각각 send/receive/accumulate 3P(총6P)를 비중첩 예약한다.

P=20,480 B, h=100 µs, d=0, r=89.6 GB/s이면 prefetch17,940,480 B + workspace/transport466,944 B = **18,407,424 B**다. named 역할만16 MB를 넘고32 MB에는 들어간다. h=1 ms이면128 MB/MiB도 부족하다. 반대로 짧은 h에서는 작은 옵션도 이 named 역할을 담을 수 있다.

**이것은 SRAM 선택 결론이 아니다.** 실제 소비율·동시 blackout·재충전 duty·weight/KV staging·math scratch·metadata/ECC·bank/port·면적/전력·전체 lifetime을 조정하지 않았다. Home 자체의 mailbox write/read·다른 edge 서비스로 인한 추가 weight 중단은 이 borrow-only blackout 식과 별도다. SRAM 증설로 평균 DDR bandwidth 부족을 없앨 수도 없다. 우선16/32 MB 옵션에서 h/소비율에 따른 필요량을 비교하고64/128 MB의 추가 이득을 정량화한다.

## 검증 결과와 다음 gate

`python3 prof/check_deepseek_shared_ddr.py --work .scratch/e75_replay`

- Protocol 거부52: pending read/write·write recovery/visibility, bank/timing/refresh, old PHY release·guard/clock, training/profile, stale/wrong epoch·edge/side, fault 후 late ACK, mailbox 재사용/consume 경계.
- uint32 통신 collective36(N2/4/8/16·길이1/17/5120·3seed), 메시지468/인계936. 독립 합산 oracle와 모든 타일 결과 비교. 실제 FP 모델 검증 아님.
- Semantic source 변이16/16 검출. 소스6개 hash·model별 D5120/HC4/E74 weight anchor 확인.
- Topology16/capacity8/schedule360/buffer240행. 과거 production6subtree 불변, quick 재실행 없음(E73 과거50/50 OK 근거만 유지).

산출물: [run JSON](../prof/deepseek_shared_ddr_run.json), [topology](../prof/deepseek_shared_ddr_topologies.csv), [capacity](../prof/deepseek_shared_ddr_capacities.csv), [schedule](../prof/deepseek_shared_ddr_schedules.csv), [buffer](../prof/deepseek_shared_ddr_buffers.csv), [raw](experiments/raw/deepseek_shared_ddr_e75.out).

다음 우선순위는 **실제 DDRC/PHY의 park/release/resume·refresh/CK 지원 계약 → h 범위 산정 → 모델별 TP collective/partition/수치 계약**이다. 새 RTL/PHY 도입·GPU/설치/취득/유료 작업은 수행하지 않았다. R02 및 R1-C1/P5/V-G6 보류는 유지한다.
