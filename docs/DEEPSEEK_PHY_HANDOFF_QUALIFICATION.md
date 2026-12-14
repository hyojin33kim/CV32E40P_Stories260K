# DDRC/PHY 인계 지원조건·지연 요구 — E76

2026-12-13. E75 PR71 headf08162b에서 분리한 `profile/deepseek-phy-handoff-qualification`. **공개 자료 조사·공급사 확인 항목·계산 요구값까지 완료했으며, 실제 IP의 공유 지원과 지연은 미확정이다.** 후속 응답에서 소유자는 DDRC/PHY가 자사 IP임을 확인했다. 제품/top·버전·RTL 및 실제 CK 연결 자료는 아직 제공되지 않았다.

소유자 확인: 물리 DDR 총수2(N−1), DDR당 양쪽의 독립 DDRC/PHY 연결, 별도 payload 링크 없는 DDR write→소유권 인계→read 선형 TP. E75는 [PR71](https://github.com/hyojin33kim/CV32E40P_Stories260K/pull/71)로 공개했고 소유자 병합을 확인했다. E76은 새 RTL이나 실제 PHY 실행 작업이 아니다.

## 공개 자료에서 확인한 사실과 확인하지 못한 것

| 근거 | 공개 확인 사실 | 이 프로젝트에 적용할 때의 한계 |
|---|---|---|
| [DFI Group](https://ddr-phy.org/) | DFI는 memory controller와 PHY 사이의 인터페이스를 정의 | DFI 준수만으로 DRAM 쪽 두 PHY의 공유 배선을 검증하지 않음 |
| [Synopsys DDR5/4 PHY](https://www.synopsys.com/designware-ip/interface-ip/ddr/ddr54-phy.html) | 최대8400Mbps·DFI5.0·최대4 trained state/frequency·state 전환<3µs 기능 기재 | **<3µs는 두 타일/PHY 간 DDR 소유권 인계 보증이 아님.** 선택 공정/버전과7Gbps 두-master topology는 별도 확인 |
| [Cadence DDR/LPDDR PHY](https://www.cadence.com/en_US/home/tools/silicon-solutions/design-ip/memory-interface-and-storage-ip/ddr-lpddr-phy-and-controller/ddr-lpddr-phy-controller.html) | training·선택적 clock gating·I/O retention 기능 기재 | retention과 controller의 multi-port host 기능을 두 물리 PHY 공유로 해석할 수 없음 |
| [AMD PG456 v1.0](https://docs.amd.com/r/en-US/pg456-integrated-mc/DRAM-Power-Down-and-Self-Refresh) | DDRMC5C의 DDR5 RDIMM 구성에는 self-refresh 미지원 주석 | 해당 FPGA 구성의 사례이며 미래 ASIC IP 지원 여부가 아님. self-refresh를 모든 IP에 공통으로 가정하지 않음 |

선정 IP나 공급사 응답을 확보한 것은 아니다. 공개 문서만으로 지원되지 않는다고 단정하지 않으며, **two-master 지원을 입증하지 못한 상태**로 기록한다. 전체 vendor databook/DFI spec을 새로 취득하거나 라이선스 문서에 접근하지 않았다. 공급사 연락도 수행하지 않았다.

## 실제 지원을 확인할 9개 항목

[Q01~Q09 worksheet](../prof/deepseek_phy_questions.csv)의 상태는 모두 `unknown`이다. 단순 yes보다 문서 절·지원 pin 모드·구성·타이밍·검증 조건이 필요하다.

| ID | 공급사/설계에서 필요한 답 |
|---|---|
|Q01 topology|동일 DRAM에 두 PHY가 붙은 정확한 package/PCB·rank·DRAM 구성의7Gbps 지원과 비소유 PHY 부하·SI/종단 검증 범위|
|Q02 pin release|CA/CS/CK/DQ/DQS/reset 등의 pin별 출력·입력·종단 제어, old OE 해제 완료와 new OE 허용 시점, 상대 전원 차단 시 상태|
|Q03 clock/reset|CK 소유자·위상 관계 또는 승인된 stop/restart 절차, PLL/DLL 의존성, peer 재개 시 DRAM reset/초기화 방지|
|Q04 drain/park|controller뿐 아니라 DFI/PHY/DRAM까지 남은 접근 종료 확인, write visibility/recovery, 공통 bank/timing 상태 형성과 최악 시간|
|Q05 refresh|인계/오류 중 refresh 주체·잔여 deadline·온도 조건, tracking/scrub 개입, self-refresh 사용 시 해당 구성의 지원|
|Q06 context|양쪽 local PHY delay/Vref/equalizer와 공유 DRAM MR/ODT/training 값을 함께 다루는 방법, 호환 여부·복원/재훈련 비용|
|Q07 data preservation|Weight/KV/mailbox 보존과 training scratch 범위, 양방향 인계 반복·PVT/tracking 조건 검증. cold init과 warm resume 구분|
|Q08 fault|timeout·stale ACK·한 타일 reset/전원 상실 시 구동 격리 증거와 memory 유지 방법. timeout만으로 상대 구동 허용 금지|
|Q09 latency|양방향·DDR2개 pair의 req→peer-ready 최소/최대, PVT/부하/refresh/tracking·중재 조건 및 측정점|

**우선순위는 Q01/Q02/Q03/Q06/Q07이다.** 여기서 성립하지 않으면 짧은 h를 논의하기 전에 구조의 지원 경계부터 결정해야 한다. 위 항목은 새 수치 정확도 정책을 요구하지 않으므로 원본 GPU 부재와 무관하게 확인할 수 있다.

## Warm 인계 경로를 나누어 판단

- **상태 유지 경로:** 사용하지 않는 PHY의 pin/종단을 안전하게 관리하고, CK·DRAM 설정을 보존하며 peer가 준비된 context로 재개할 수 있는 경우다. 이 경로가 실제 IP에 존재하는지는 미확인이다.
- **Retention/비파괴 재훈련 경로:** 승인된 park/self-refresh·context 복원·필요한 training 후 재개한다. self-refresh·data 보존·DRAM-side training 설정 호환을 각각 증명해야 한다. 짧다고 가정하지 않는다.
- **Cold reset/파괴적 초기화:** Weight/KV를 보존하지 못하는 절차라면 steady-state TP의 인계 경로로 채택할 수 없다. 빠른 initialization 수치라도 같은 문제다. 비파괴 training이 가능한지는 IP/알고리즘별로 확인한다.

이는 같은 소유자 topology에 대한 지원조건 분류다. 별도 통신 링크나 전용 DDR로 변경하는 결정을 내리지 않았다.

## 편도 지연 h의 측정 경계

`h = t_drain + t_park + t_release + t_guard + t_context + t_resume`

서로 겹치지 않는 직렬 구간으로 정의한 요구 worksheet다. overlap을 적용하려면 별도 timing diagram과 의존성을 확인해야 한다.

| 구간 | 시작→완료 경계 | 현재 min/max |
|---|---|---|
|DRAIN|인계 요청 수락·신규 발행 정지 → 기존 pin-side 접근 종료|미제공|
|PARK|접근 종료 → write recovery·precharge·refresh 여유 및 선택적 유지모드 진입 완료|미제공|
|RELEASE|park 완료 → 기존 PHY의 해당 출력 구동 해제 확인|미제공|
|GUARD|해제 → 필요한 무구동 간격·CK 안전 조건 성립|미제공|
|CONTEXT|인계 대상의 local/shared 설정 복원·승인된 training 완료|미제공|
|RESUME|설정 준비 → peer가 첫 합법 DRAM 명령을 받을 수 있는 ready|미제공|

h는 payload read/write 자체의 소요시간과 구분한다. Pair의 DDR2개가 **모두** 안전하게 재개할 수 있을 때 완료다. 독립 병렬 전환이 증명되지 않으면 채널별 시간의 max만 취하거나 임의로 절반으로 나누지 않는다. Shared CK/refresh·공통 firmware 때문에 직렬 구간이 생길 수도 있어 실 pair 측정이 우선이다.

양방향 각각의 상한을 보며 평균값으로 최악 시간을 대체하지 않는다. 구간 수치가 하나라도 미제공이면 실제 h 상한은 `null`이다. 0이나 공개된 <3µs로 채우지 않는다. 모든 구간을 채워 합산해도 공급된 수치의 산술 결과일 뿐 PHY 동작 검증으로 승격하지 않는다. [현재 입력/판정 JSON](../prof/deepseek_phy_qualification.json)

## 제품 비교 조건에서 역산한 허용 h

E75의 직렬 선형 reduce/broadcast에서 `M=4(N−1)`, pair 유효 B, payload P, C회/token이면:

`T_exchange/token = C×M×(P/B + h)`

비교 token rate r, 통신 시간 배정 f라면:

`h_max = ((f/r)/C − M×P/B) / M`

음수이면 h=0이어도 해당 data budget을 만족하지 못한다. 이 경우0으로 clamp하지 않는다. 위 계산은 **인계가 만족해야 할 요구 상한**이며 실제 PHY 지연 범위가 아니다.

N8/P20,480B/C80/eff80%(B89.6GB/s), 통신 시간 배정10% 예:

| 비교 rate | 통신 배정/token | 필요한 편도 h 상한 |
|---|---:|---:|
|1 token/s|100 ms|44.414 µs|
|10 token/s|10 ms|4.236 µs|
|100 token/s|1 ms|0.218 µs|

**1tps만 P0 첫 검증 기준이고,10/100tps·C80·통신10%는 이번 비교 가정**이다. token rate를 달성했다는 뜻도 최종 제품 목표를 정했다는 뜻도 아니다. 실제 compute/lookup/KV/shard·용량/추가 collective, fluid data service 외 고정 read latency/turnaround·metadata·handshake 변동 등의 비용이 추가되면 허용 h는 더 작아질 수 있다.

[216행 비교표](../prof/deepseek_phy_h_budgets.csv)는 N2/4/8/16, payload10,240/20,480/81,920B, C40/80/160, rate1/10/100, 배정10/25%를 비교한다. 용량/실제 모델 실행 가능성이나 SRAM 선택은 별도다.

## 검증·남은 일

`python3 prof/check_deepseek_phy_handoff.py`

- 구간 입력·역산 요구값과 E75 forward schedule 경계 일치 확인, 잘못된 입력15종 거부.
- unknown→0 대체·허위 실측 승격·component max 오류·중복/누락·read/호출수/시간배정 누락·음수 clamp·제품목표 허위 승인 등 소스 변이9/9 검출.
- 질문9/공개 source4/요구 h216행·source3 hash. [run JSON](../prof/deepseek_phy_handoff_run.json), [raw](experiments/raw/deepseek_phy_handoff_e76.out).
- 실제 IP 코드/PHY/DDR/RTL/GPU 실행·실측은 없고, production6subtree 불변·quick 재실행 없음. R02/R1-C1/P5/V-G6 보류는 유지한다.

**다음에 필요한 핵심 정보는 자사 DDRC/PHY의 top·버전·RTL/file list와 대상 DRAM/공정·패키지·CK 연결 조건이다.** 그 자료로 Q01~Q09를 채우고 timing diagram·pair별 양방향 h 범위를 확정해야 한다. 현재 실제 h 최소/최대와 두-PHY 지원을 확정할 근거는 부족하다.

## 2026-12-14 자료 요청 준비 상태

소유자 요청으로 담당자용 PDF5쪽(자료 요청·회신 양식2쪽, RTL 특성 추출 프롬프트3쪽)과 복사용 Markdown을 로컬 deliverable로 작성했다. RTL 명시/문서 규약/조건부 추론/미확인을 구분하고 pin별 구동권, drain·refresh·context·fault 및 양방향 h를 근거와 함께 추출하도록 했다. PDF/프롬프트는 담당자에게 전송하지 않았으며 실제 RTL 분석도 미착수다. 새 자료 없이 실제 인계 지원·지연을 확정하지 않는다.
