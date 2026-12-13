# DeepSeek 차기 가속기 요구사항 v0.2 — E44

> 최신 검토: [요구사항 1.0-review / E74](DEEPSEEK_REQUIREMENTS_V1_REVIEW.md). 아래는 E44 당시의 v0.2 기록이며, 후속 P0 선택·부분 RTL 근거/현재 미완료 gate는 최신 검토본을 따른다.

**소유자 선택(2026-12-08):** 후속 설계 기준 A는 **group8·M16/K512 단일 weight tile·Q/output/full logits 외부 보존·host sampling**이다. 512 KiB combined local-memory 검토 범위와 DMA/내부 operand 공급을 함께 검토한다. 이는 부품·SRAM macro·RTL 착수·달성 성능의 승인안이 아니다. A와512 KiB 검토 범위는 선택했고, 목표 context/token-s/batch·외부 메모리 계층/비용 경계는 아직 미정이다.

[분석과 근거](DEEPSEEK_REQUIREMENTS_V02_ANALYSIS.md), [후보 CSV](../prof/deepseek_v02_candidates.csv), [요구 R01~R12](../prof/deepseek_v02_requirements.csv), [v0.1 및 E39~E43 보충 보관본](DEEPSEEK_ACCELERATOR_REQUIREMENTS_V01.md). v0.1/E42/E43 수치 CSV는 변경하지 않았다. 모든 요구는 **draft / rtl_authorized=false**다.

## 1. 세 후보

small tile·query/AV 한 벌·main_hidden 보존, router FP32 tile/HC post scratch·DMA128×256 B full-return 예약·16 KiB granule·선택적9/8 code-bit 가정이다.

| 후보 | 출력·attention | data 용량 | code-bit 포함 저장 상당량 | 검토 범위 | 판단 |
|---|---|---:|---:|---:|---|
| **A 우선** |group8, Q/O·전체 logits 외부|336 KiB|378 KiB|512 KiB|현재 cold-weight 기준의 우선 비교안|
| B 대안 |group16, 같은 외부 출력|400 KiB|450 KiB|512 KiB|KV 재읽기 감소가 local 용량 비용을 정당화할 때|
| C 후순위 |group8, Q/O 외부·logits 내부|720 KiB|810 KiB|1 MiB 이상 검토|후처리 저장·위치를 정한 뒤 재평가|

고정 주소·granule·queue 가정에 따른 **선택한 버퍼**의 계산이다. 실제 macro/ECC/물리 bank·port·면적·전력·timing·전체 chip peak를 검증한 값이 아니다. C는 sampling workspace까지 포함한1 MiB 지원안이 아니다.

## 2. 현재의 요구 조건 예시

**1M context / batch1 /10 token/s는 비교 가정**이며 승인 목표가 아니다. A에서:

- 조건부 전송 소계 **16.057869136 GB/token**, 유효160.578691360 GB/s. 링크 효율80% 가정 peak 조건 **200.7233642 GB/s**.
- matrix+attention+index **287.464488960 GMAC/s**. mixed-precision native TOPS·레인 수로 확정하지 않는다. 추가 비선형/reduction/TopK 작업은 별도 unit 장부다.
- latency200 ns·burst256 B이면 bandwidth-delay 조건은 **126개 full-burst 동시 요청**. depth128 가정은 이 예에 근접할 뿐이며 지연/부하가 늘면 부족하다. 현재 AXI_CRED와 같은 단위가 아니다.
- 선택한 matrix staging의 local read/write는 **50.544837632 GB/token**.10 token/s면505.44837632 GB/s다. 400 MHz·32 B/cycle 단일-port 상당량으로40개분이며 실제 bank 수·port 구성·순간 peak는 미검증이다.

외부 링크만 높이거나 MAC만 늘려 성능을 확정할 수 없다. DMA concurrency와 내부 데이터 공급도 필요한 조건이다. 이 예시는 완전한 모델 token latency 예측이 아니다.

## 3. v0.2에서 보완한 내용

| 요구 | 보완한 근거 | 남은 핵심 gate |
|---|---|---|
| R01~R03 source·정밀도·tile |고정 source7개, C 후보, router FP32 tensor 실행과 BF16 저장 구분|runtime shape/precision·backend/RTL 수치 계약|
| R04~R05 주소·메모리 계층 |39bit distinct-열거 가정, cold/배치/공유/cache 민감도|alias/실제 bytes·메모리 계층·trace/비용|
| R06~R07 attention·buffer |online 원본과 FP32 두-pass 제안 분리, 역할/수명·service 예약|fusion/수치·physical bank/port·전체자원|
| R08~R10 DMA·index·Engram |bandwidth-delay/queue·TopK 상한·lookup/gate 작업량|ordering/tie·지연/충돌·실제 routing/주소 분포|
| R11 출력 |full logits+main_hidden 보존축, host sampling 공간|후처리/RNG/수치·host 전송·latency 계약|
| R12 인수 기준 |context4K/32K/128K/1M,1/10/30tps, batch1/4/16 가정 비교|소유자 목표/경계/비용 결정 후 구현·검증 범위 승인|

## 4. 완료와 미완료

**완료:** named residual 연산·일부 비융합 임시 traffic, router cast/RoPE/sampling 장부, local-buffer service 예약, port/DMA 압력, batch/reuse/cache 민감도, 우선안·대안 비교 및 산술/오류 주입 검사. E44/V-DP15는 **부분**이다.

**미완료/미검증:** source runtime·원본 수치 일치·실제 cache/routing/DDR transaction, streaming TopK 동등성, 전체 비선형의 물리 traffic·latency, batch 실행 schedule/자원, bank/port/DMA/ECC macro·면적/전력/timing, host sampling latency, 전체 모델 정확도/달성 token/s. 계산상 가능 조건을 제품 실현 가능성으로 표시하지 않는다.

GPU 대조는 RTL 수치 계약 확정 전으로 연기했다. 신규 RTL/P5/V-G6 보류, 다운로드/패키지 설치/유료 자원 사용 없음. production RTL/공용 firmware 변경 및 quick 재실행 없음(E31 동일 production 50/50 근거 유지).

**다음 소유자 결정:** 목표 context·token/s·batch와 외부 메모리 계층·대역폭·비용 범위를 정한다. A의 외부 full-logits/host sampling 경계를 기준으로 전송·후처리 계약과 최소 RTL 범위를 구체화한다. B/C는 A를 뒤집는 근거가 생길 때의 대안으로 유지한다.

E45 후속: [A 기준 시스템 목표·메모리 계층 결정 자료](DEEPSEEK_SYSTEM_ENVELOPE.md)를 추가했다. matrix상주+lookup backing분리(F1)와4K/batch1/1tps부터의검토순서는권고이며아직소유자목표/계층승인이아니다. 실제금액없이용량단가비로만비교했고A선택과기존v0.2수치artifact는유지한다.

E46 후속: [한 토큰 실행 명세](DEEPSEEK_EXECUTION_CONTRACT.md)와[DMA·coarse matrix ABI 초안](DEEPSEEK_COMMAND_ABI.md)을 추가했다. 논리DAG·일부buffer role/수명·192B command/64B completion·주소/오류/control software model이며실제수치프로그램/RTL이아니다. coarse matrix1470jobs와내부2057376tiles를분리했고fusion/lowering/수치계약은후속gate다. R0는독립front-end/DMA검토범위로제시하며신규RTL착수승인은아직없다.

E47 후속: [R0 RTL 범위 검토](DEEPSEEK_R0_SCOPE.md)에서첫구현을standalone front-end/transfer planner(R0-F)로권고하고actualtransport/AXI·128pipeline·SoC통합을분리했다. legacyread32/write6seed재검증·변이2종은기존module근거이며새R0인수26사례는planned상태다. 새RTL은작성하지않았다.

E48 후속: [독립 데이터 이동 제어부](DEEPSEEK_TRANSFER_CONTROL.md)를 구현했다. command/address/gather/segment/CQ/quiesce의 단일-slot RTL이며 실제 DMA/AXI/SoC·수치 backend는 미구현이다. 검증과 승인은 E48 기록을 따른다. A 메모리/성능 가정을 실현한 것으로 해석하지 않는다.

E49 후속: [실제 AXI 전송부 범위](DEEPSEEK_AXI_BACKEND_SCOPE.md)를 제안했다. 첫 구현은 256B/단일 service·순차 read/write이며 실제 local SRAM 연결/128 pipeline/SoC는 후속이다. byte·burst/drain software 검사와 실제 bus 검증을 구분하며 A 성능 실현으로 세지 않는다.

E50 후속: [독립 AXI 전송 RTL](DEEPSEEK_AXI_TRANSPORT.md)과 frontend 연결을 simulation으로 검증했다. 단일 service/256B·순차 read/write이며 실제 SoC/isolation 장치·128 성능·120MHz/물리 메모리 실현은 아직 검증하지 않았다.

E52 후속: [수치 계약·누적 폭·민감도](DEEPSEEK_NUMERIC_GATES.md). source AST11·raw dot exact bound4·수치 반례5를 확인했다. K512 staging과 K32 scale/reduction을 분리하고 online64 probability/denominator 경계를 유지하는 방향이다. 28/42bit는 K32 유한 raw exact-sum의 계산 폭이며 HW 채택안/GPU 동등성 근거가 아니다. A·512KiB·기존 성능 계산은 유지하며 R02는 미완료다. 사용자 지시로 합성은 보류하고 Profile을 우선한다.

E56 후속: 소유자go로 **P0=4K context/batch1/1token/s를 첫 mapping 검토 기준으로 선택**했다. 최종제품목표/F1계층·비용 선택과구분한다. [대표행렬mapping](DEEPSEEK_P0_MATRIX_MAPPING.md)은FP8×FP8 C후보와output16/K512·4×32bit bank·32KiB software arena를검토했고weightpacking추가traffic을명시한다. A전체512KiB물리배치/목표속도실현·GPU동등성근거는아니며기존v0.2traffic CSV는변경하지않았다. 합성·GPU는보류한다.
