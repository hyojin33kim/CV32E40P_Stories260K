# DDR5 chip-level 시뮬레이션 우선 / DDR4 FPGA 검증

2026-12-15 소유자 결정. 기준 `5c8f303`, 로컬 `profile/deepseek-ddr5-sim-ddr4-fpga`.
**최우선은 DDR5 controller와 model을 포함한 chip-level RTL의 동작 확인이다.**
현재 FPGA에서 DDR5를 검증하기 어렵고 Xilinx 관련 수급이 쉽지 않다는 소유자 제약을 반영한다.
이는 공급 현황을 별도로 조사·확정한 기록이 아니다.

## 1. 확정한 진행 방향

| 순서 | 환경 | 연결 구성 | 이번 단계가 검증할 것 |
|---|---|---|---|
| A 우선 | ASIC 목표 chip-level RTL simulation | 공통 core + DDR5 controller RTL + PHY 동작 모델/adapter + DDR5 DRAM 모델 | 실제 CPU/FW·DMA·SRAM·연산·제어와 DDR5 경로의 통합 동작 |
| B 후속 | 기존 FPGA 보드의 DDR4 | 같은 공통 core + DDR4 controller/FPGA PHY + 실제 DDR4 | 공통 RTL/FW의 실동작·데이터 정합성·오류/정지 및 장시간 실행 |
| C 향후 | DDR5 daughterboard | 선택한 DDR5 FPGA 경로 + 실제 DDR5 | 향후 보드와 PHY/IO 조건이 마련될 때 실메모리 검증 확대 |

A의 "ASIC 목표 검증"은 chip-level RTL 기능/프로토콜 검증을 뜻한다. ASIC PHY/PVT·SI·STA·DFT·signoff 완료가 아니다.
DDR5 오픈 구현이 존재한다는 사실과 ASIC용 controller로 재사용 가능한지는 별도 판단한다.
E83에서 Antmicro 고정 revision 후보의 controller·PHY simulation·DRAM model 경계를 검토하고 로컬 실행했다.
E83의16/16 불일치·tINIT2 오류는 E84의 simulation PHY adapter/reset 순서 보정으로 해결했다.
E84 native64는4seed 각1703write/read·모델저장값 비교 및 변이4종 검출을 통과했다. [범위와 보정](DEEPSEEK_DDR5_NATIVE_VALIDATION.md).
E85는 guard RTL과 실제 AXI128 frontend를 연결해 주소64/overflow/alias·byte lane·burst·backpressure를4seed/변이6종으로 검증했다. [AXI 범위/결과](DEEPSEEK_DDR5_AXI_VALIDATION.md).
controller 최종 채택·초기화/training 검증 완료가 아니다. [실제 범위/revision/재현/미해결](DEEPSEEK_DDR5_BRINGUP.md).

## 2. 공통 기능과 바뀌는 backend

```mermaid
flowchart TB
  CORE["공통 core: CPU/DM · boot/FW · CSR/IRQ · DMA · SRAM · 연산/scheduler · stop/fault/owner 제어"]
  CORE --> AXI["공통 memory service/AXI 계약"]
  AXI --> D5["ASIC 목표 simulation: DDR5 controller RTL"]
  D5 --> PM["DFI/PHY 동작 모델 또는 검증 adapter"]
  PM --> M5["DDR5 DRAM protocol/timing model"]
  AXI --> D4["FPGA: DDR4 controller + FPGA PHY"]
  D4 --> M4["실제 DDR4"]
```

AXI 경계는 controller를 chip 밖에 둔다는 뜻이 아니다. ASIC 목표 top에는 DDR5 controller가 포함된다.
FPGA top의 DDR4 backend는 그 controller 이하를 대체하므로 **DDR5 controller RTL 자체가 FPGA에서 검증된 것은 아니다.**
그 RTL의 초기 검증 근거는 A의 chip-level simulation이다. DDR5 controller를 FPGA에서도 실행하려면
DDR5 명령/DFI를 DDR4 backing memory로 변환하는 emulation 계층이 추가로 필요하며 이번 우선 범위는 아니다.

공통으로 유지할 계약:
- FW에서 보이는 논리 주소·region 권한·64bit DMA 주소 의미와 최종 데이터/명령 ABI.
- ordering/write publication·completion·오류 전달·초기화 ready·STOP/drain·buffer 수명 규칙.
- FPGA PS/Python이 chip 내부 boot·scheduler·주소 변환·오류 처리를 대신하지 않는 기존 원칙.

backend별 주소 폭·용량·폭 변환·clock/reset·초기화 상태 차이는 adapter에서 명시한다.
축소된 FPGA test fixture는 별도 표기하며 전체 model 상주나 DDR5 주소 공간 검증으로 승격하지 않는다.
공통 test/FW는 가능한 범위에서 동일하게 유지하고 DDR4/5별 timing/training 시험만 별도 둔다.
데이터·주소 의미·합법적인 완료 순서를 비교하며 cycle 수나 refresh 상세 동작의 일치를 요구하지 않는다.

## 3. A단계의 구체적인 구현 순서와 인수 기준

| 순서 | 작업 | 통과 기준 |
|---|---|---|
| A1 | 공개 DDR5 controller·PHY model/adapter·DRAM model 후보의 경계와 file list 검토 | 실제 controller RTL 경로, model 추상화 수준, reset/init/refresh 지원 및 tool 의존성 명시 |
| A2 | controller 단독 최소 구성 | 초기화 후 read/write·byte mask·주소 경계·backpressure 동작, DRAM model의 합법적 명령/타이밍 확인 |
| A3 | 한정 memory subsystem 통과(E86) | AXI 폭/주소/clock/reset·error·ready·STOP/drain 연결, DMA→SRAM 왕복을 실제 RTL로 실행 |
| A4 | 한정 CPU 제어 경로 통과(E87) | CPU/DM·boot·CSR/queue/CQ·IRQ·FW로 명령 제출/완료/오류 복구. 외부 mock이 내부 제어를 대신하지 않음 |
| A5 | 연산 경로 통합 | DDR5 weight/KV→SRAM→matrix/attention→결과 저장을 현재 CPU 수치 후보와 비교. GPU 수치 정책 미확정은 별도 유지 |
| A6 | chip-level 회귀 | reset/init·DMA/연산·memory pressure·stall·fault·stop/drain 및 FW 실행을 같은 top에서 검증 |

동일 generator 계열의 controller/model이 함께 틀릴 가능성을 고려해 model의 command/timing checker 지원·독립성을 검토한다.
AXI 메모리 responder가 controller를 우회하면 A2/A3의 DDR5 검증으로 세지 않는다.
선택 DRAM 모델이 지원하지 않는 training/전기적 동작은 검증 범위 밖으로 명시한다.
새 시험은 기존 프로젝트 규칙에 따라 기능 결함 주입을 검출해야 한다.

## 4. 별도로 남기는 물리 gate

동일 DRAM을 두 독립 DDRC/PHY가 공유하는 기존 구상은 유지한다. 다만 아래 항목은 일반 chip 기능 통합을 막는 조건과 분리한다.

| 항목 | 지금 가능한 것 | 아직 증명할 수 없는 것 |
|---|---|---|
| ownership/epoch·drain | 명시된 behavioral ACK/지연 조건에서 제어·stale/error·데이터 보존 시험 | 실제 pin release·구동 경합·break-before-make·실제 h |
| 두 controller의 DRAM 상태 | 지원하는 shared-bus 모델로 bank/refresh/context 순서 검토 | 실제 두 PHY training context 호환·CK/ODT/SI/PVT |
| DDR4 FPGA | 공통 core의 실메모리 동작과 stop/error 검증 | DDR5 command/training/물리 두-PHY handoff 검증 |

이 gate의 unknown 값을0이나 검증된 ACK로 바꾸지 않는다. 실제 지원·시간이 확인되기 전에는 제품 용량/BW·공유 구조의 최종 적합성을 확정하지 않는다.
상세 질문 Q01~Q09는 [기존 PHY readiness](DEEPSEEK_DDR_PHY_READINESS.md)를 따른다.
단, **자사 IP 자료가 없다는 이유로 A1~A6의 기능 통합을 중단하지 않는다.**

## 5. 현재 상태와 다음 행동

완료: 소유자 결정·실행 순서 문서화, E83 후보 취득/실행, E84 native 기능, E85 한정AXI128/주소64guard·burst·backpressure·변이 시험, E86 실제 R0 DMA/SRAM 왕복, E87 한정 CPU/DM/FW 제어 smoke.
미완료: 초기화/training 범위 확대, A4 완전한 chip top 통합/cold isolation, controller 최종 채택, DDR4 FPGA 및 DDR5 daughterboard 실행.
E86은 E81/E82의 generic SRAM 저장체를 A3에 연결한 결과이며 CPU 포함 chip 전체 실행 완료가 아니다.
**E86에서 A3 실제 R0 DMA→DDR5→SRAM 왕복을4seed/변이8종으로 통과했다. E87에서 실제 CPU/DM·boot·CSR·IRQ·FW smoke를 통과했다.**
[구성과 범위](DEEPSEEK_DDR5_DMA_VALIDATION.md). E87은 descriptor/CQ/region을 실제 FW로 구동한다. ready/permit·DDR training은 아직 시험 환경 경계다. [CPU 범위/결과](DEEPSEEK_CPU_CONTROL_VALIDATION.md).
E88에서 비행 중 DM/global warm reset을56case/52reset으로 검증했다. cold reset/isolation은 별도다. [reset 범위](DEEPSEEK_WARM_RESET_VALIDATION.md).
다음은 실제 lease/decoder/consumer·연산 연결이다.
