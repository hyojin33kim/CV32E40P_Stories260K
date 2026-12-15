# DeepSeek 공통 chip core 범위 — 로드맵 1번 검토안

2026-12-15. 기준 `7e3b3cb`(E78~E80 포함). 로컬 브랜치 `profile/deepseek-chip-core-boundary`.
**산출물은 기능 경계·책임·인터페이스 제안이다. RTL 구현, 제품 사양 동결, 전체 모델 검증 결과가 아니다.**
소유자의 FPGA가 chip 전체를 감싸 검증한다는 방향과 1~10 순서 진행 지시에 따른다.
260K DDR 전환은 별도 side 질문으로 종료했으며 이번 작업에 포함하지 않는다.

## 1. 기준과 판단

- 확정 방향: ASIC과 FPGA에서 같은 기능 RTL·firmware·명령 의미를 사용한다. CPU/DM, boot/control,
  scheduler, 주소 변환, SRAM 관리, 오류/정지 처리를 FPGA PS/Python에 대신 구현하지 않는다.
- 기존 선택: CV32E40P와 Debug Module 유지, model 적재·sampling은 외부 host 역할을 유지한다.
  group8/M16/K512는 기존 검토 기준이다. P0=4K context/B1/1 token/s는 첫 검증 조건이며 달성 성능이 아니다.
- E75 확정 입력: 전용 DDR 없이 좌/우 각 DDR pair 공유, 별도 payload link 없이 DDR write→handoff→read.
  같은 DDR에 이웃 tile의 두 DDRC/PHY가 각각 연결되는 구상이다. 전기적/PHY 지원은 미확인이다.
- 이번 제안: **ASIC 1 chip = 1 tile**을 최초 기능 통합 단위로 삼는다. 칩당 tile 수의 최종 결정은 아니다.
- SRAM 후보 16/32/64/128 MB와 MB/MiB는 미선택이다. 과거 512 KiB 장부를 whole-chip 용량으로 쓰지 않는다.
- 원본 GPU 대조/R02와 최종 수치 정책은 열린 상태다. E78~E80은 CPU 수치 후보 구현이다.

주요 위험은 FPGA 자원에 맞춰 chip 기능을 PS로 옮기거나, 공유 DDR의 물리 가능성을 추상 모델로
대체하는 것이다. 실제 PHY 지원이 불가능하면 DDR 공유 구조와 그 경계를 다시 결정해야 한다.

## 2. 기능 책임표

상태의 `부분`은 standalone 구현/기존 260K 구현의 재사용 근거가 있다는 뜻이며 DeepSeek chip 통합 완료가 아니다.
`신규`는 앞으로 구현할 기능이다. 파일 열은 현재 확인한 근거이며 신규 top 파일이 존재한다는 뜻이 아니다.

| ID | 기능 | 칩 내/외 · 실행 책임 | 현재 파일/근거 | 처리 | 상태·남은 일 |
|---|---|---|---|---|---|
| F01 | CPU/FPU·기본 MMIO | 내부 RTL | `acc/soc_top.sv`, `acc/soc_chip.sv` | 재사용·수정 | 부분: DeepSeek interconnect/IRQ/control 연결. 기존 CPU irq 입력은 0 고정이므로 실제 IRQ 연결 신규 |
| F02 | JTAG TAP·DM·halt/reset | 내부 RTL; pad만 외부 binding | `dbg/soc_chip_dm.sv`, `dbg/riscv-dbg/src/dmi_jtag.sv` | 재사용·수정 | 부분: pin TAP 유지, reset 범위/CSR 접근 검토 |
| F03 | boot·초기화·모델 검증 | 내부 boot RTL+CPU FW; image 전달은 host | `acc/soc_chip.sv`, `gen/firmware_gen.c`(260K 전용) | 수정·신규 | DeepSeek boot FW/ROM·image header/크기·경계 검사 신규 |
| F04 | CSR·command queue·completion·IRQ | 내부 RTL+CPU FW | `acc/deepseek_r0/r0_desc_frontend.sv`, `r0_contract_pkg.sv`, `r0_top.sv` | 수정·신규 | 부분: CPU doorbell/queue fetch/CQ publish/IRQ 및 command ABI 연결 |
| F05 | 전역주소·region·DDR routing | 내부 RTL+CPU FW | `acc/deepseek_r0/r0_region_guard.sv`, `r0_transfer_planner.sv` | 수정·신규 | 부분: CPU32→DMA64 window、channel/owner/epoch·overflow 검사 연결 |
| F06 | DMA AXI·drain·fault | 내부 RTL | `acc/deepseek_r0/r0_transfer_axi_top.sv`, `r0_axi_backend.sv`, `r0_axi_drain.sv` | 재사용·수정 | 부분: 실제 memory fabric/CSR/다중 requester 연결; 처리율 미확인 |
| F07 | SRAM arbiter·bank·lease·buffer 수명 | 내부 RTL+CPU FW | `acc/deepseek_r0/r0_native_bank_bridge.sv`, `r0_native_port_arb.sv`, `r0_native_tile_lease.sv`, `r0_native_controller.sv` | 재사용·수정 | 부분: macro port/latency/ECC·전체 SRAM allocator 신규 |
| F08 | FP4 decode·FP8×FP4 matrix | 내부 RTL | `acc/deepseek_r0/r0_fp4_decoder.sv`, `acc/deepseek_r1/r1_matrix_top.sv`, `r1_matrix_math.sv` | 재사용·수정 | 부분: E78 후보. activation/partial/result의 실제 메모리 경로·driver 필요 |
| F09 | FP8/BF16/router matrix | 내부 RTL | `acc/deepseek_r1/r1_dense_top.sv`, `r1_dense_consumer.sv`, `r1_dense_math.sv` | 재사용·수정 | 부분: E79 후보. MATRIX_JOB 미지원·format별 통합 dispatch 신규 |
| F10 | QK/online64/AV/sink/divide | 내부 RTL | `acc/deepseek_attention/attention_online64.sv`, `acc/vfu_lane.sv` | 재사용·수정 | 부분: E80 per-head/local pool. 실제 KV fetch·multihead/global 주소 연결 신규 |
| F11 | norm·RoPE·SiLU·quantize·residual/HC | 내부 CPU FW 우선, 필요 연산 RTL | `acc/vfu.sv`, `acc/vfu_lane.sv`(기존 연산 primitive) | 수정·신규 | DeepSeek tensor 순서/rounding/fusion·activation quantizer 미구현; primitive 존재≠전체 연산 지원 |
| F12 | router TopK·sparse index·lookup/hash | 내부 CPU FW 우선, 필요 시 RTL | `docs/DEEPSEEK_MEMORY_ACCOUNTING.md`, `DEEPSEEK_BUFFER_MAP.md` | 신규 | tie/mask/ordering·lookup 계층·주소/범위·전체 score 제거 여부 미확정 |
| F13 | layer/expert/head·KV append scheduler | 내부 CPU FW+RTL command admission | E78~E80은 local job 단위 | 신규 | model shape/shard·persistent carry·publish fence·ring/index/global 주소 구현 |
| F14 | 이웃 DDR 소유권·TP 제어/연산 | 내부 RTL+CPU FW; pin-safe 실행은 DDR binding과 협력 | `docs/DEEPSEEK_SHARED_DDR_TP_CONTRACT.md`, `prof/deepseek_shared_ddr.py` | 신규 | 소프트웨어 계약만 있음. ownership RTL/수치 collective/물리 ACK 미구현 |
| F15 | reset·quiesce·error·관찰 counter | 내부 RTL; POR/isolation 증거는 binding 입력 | `acc/deepseek_r0/r0_retire_epoch.sv`, `r0_axi_drain.sv`, `acc/ddr_board_guard.sv` | 수정·신규 | 부분: chip 전체 stop fan-in/out·sticky fault/IRQ·epoch 관리 신규 |
| F16 | SRAM 저장체 | chip 내부 platform binding | 기존 SRAM 추론 array; E79 논리 native bank | 신규 binding | ASIC macro와 FPGA BRAM/외부 memory model 교체. 기능 controller는 공통 |
| F17 | DDRC/PHY·training/refresh·전기적 release | chip 내부 platform binding/IP | E75 계약. `fpga/bd/build_board_ddr.tcl`은 ZCU104 PS DDR 경로 참고뿐 | 신규 binding | IP/공정/배선 미선정. PS DDR 대체로 실제 two-PHY 지원을 증명할 수 없음 |
| F18 | PLL·reset source·pad·DFT | chip 내부 technology shell | 제품용 구현 없음 | 신규 | PLL/pad는 비DFT에도 필요. DFT 삽입 전에도 test/clock/reset hook 경계 예약 |
| F19 | model/token 입력·전체 logits 소비·sampling | 외부 host SW | E74 외부 logits/host sampling 선택 | 유지·신규 driver | host는 model 연산 schedule/내부 DMA를 대신하지 않음. 외부 backing 저장장치는 tier 결정 필요 |

F11~F14를 내부 CPU FW로 구현해도 chip 기능에는 포함된다. 외부 Python 수행은 같은 의미가 아니다.
FW 우선안은 기능 통합 기준이며 CPU 처리량/P0 달성 보장은 아니다. 해당 기능이 병목이면 RTL 승격을 재검토한다.

## 3. 공통 구조와 platform binding

아래 `chip_core_top`, adapter 및 subsystem 이름은 **제안 이름**이다. 현재 연결된 RTL top이 아니다.

```mermaid
flowchart TB
  HOST["외부 host: model/token 적재 · logits/sampling"]
  PEER["이웃 tile: 소유권 제어 sideband · payload는 공유 DDR"]
  subgraph COMMON["공통 chip_core_top — ASIC/FPGA 같은 기능 RTL/FW"]
    CTRL["CV32E40P/FPU · DM · boot · CSR/IRQ · command/CQ"]
    SCHED["내부 FW: layer/expert/head · nonmatrix · 주소/수명"]
    FAB["CPU32/DMA64 주소 · region/owner guard · memory fabric"]
    MEM["SRAM controller/arbiter/lease · logical buffer"]
    DMA["R0 DMA/decoder · R1 FP4/dense · attention"]
    SAFE["quiesce/drain · reset/fault/epoch · ownership manager"]
    CTRL <--> SCHED
    CTRL <--> FAB
    SCHED --> DMA
    DMA <--> FAB
    FAB <--> MEM
    SAFE <--> FAB
    SAFE <--> DMA
    SAFE <--> CTRL
  end
  HOST <--> CTRL
  PEER <--> SAFE
  MEM <--> SB["memory binding: ASIC SRAM macro / FPGA memory"]
  FAB <--> DB["DDR binding: channel adapter + DDRC/PHY / FPGA DDR model"]
  SAFE <--> DB
  DB <--> DDR["공유 DDR pair: 좌/우 접속의 물리 topology 미확정"]
  CLK["clock/reset binding: ASIC PLL/POR / FPGA clock IP"] --> COMMON
  TAP["JTAG pin binding"] <--> CTRL
```

`asic_chip_top` = 공통 core + ASIC SRAM/DDRC/PHY/PLL/pad binding + DFT.
`fpga_top` = 같은 공통 core + FPGA memory/clock/host adapter + 검증 계측.
즉 **core RTL 재사용만으로 비DFT chip 전체가 완성되는 것은 아니다.** ASIC binding/IP도 chip 기능 산출물이다.
DFT를 제외한 chip 준비 완료는 공통 core와 ASIC binding이 모두 연결되고 검증된 뒤에만 선언한다.

FPGA 메모리가 부족해 SRAM 일부를 외부 DDR로 대체하는 안은 주소/기능 검증용이다.
SRAM latency/port/BW·macro power/STA 증거로 사용하지 않는다. 성능 대조는 별도 모델이 필요하다.

## 4. 외부 port 계약 초안

폭/이름은 기존 standalone port를 그대로 chip pin으로 내보내기 위한 것이 아니다.
AXI/메모리 포트는 core↔binding 내부 경계이며, 최종 pad는 ASIC shell에서 정의한다.

| 경계 | 제안 인터페이스 | 공통 core 책임 / binding 책임 | 상태 |
|---|---|---|---|
| host control | 32-bit addr/data AXI-Lite slave, IRQ | command/config/error ownership / 물리 host transport bridge | 제안. CPU CSR와 host offset translation 별도 |
| bulk host 적재/회수 | 등록된 memory buffer·DMA descriptor | bounds/permissions/fence/completion / host memory와 연결 | 제안. AXI-Lite로 전체 model 전송을 가정하지 않음 |
| external memory | AXI4 64-bit address, 128-bit data, ID4를 최초 검토 기준 | full address 검증·owner guard·drain / route·폭/clock 변환·DDRC | R0에 근거. master 수/ID mapping/성능은 미확정 |
| SRAM backend | bank request/response·byte enable·error | arbitration/lease/address/응답 ordering / macro latency·port·ECC 처리 | E79는 5-bank 논리 포트; chip 전체 규격은 3번 단계 |
| neighbor control | request/grant/release/ready/fault + pair ID/epoch | 상태기계·stale 거부 / 실제 전송·CDC·pin ACK·isolation | 신규. payload link를 추가한 것이 아님 |
| clock/reset | core clock/system reset, memory clock/reset·ready, JTAG clock/reset | reset 정책/사용 가능 상태 검사 / PLL/POR/clock quality·physical release | domain 수와 CDC 구조는 미확정 |
| debug | TCK/TMS/TRSTn/TDI/TDO | TAP/DMI/DM/halt·reset 요청 / pad·clock binding | 기존 pin TAP 재사용 검토 |

E79의 activation16,384bit, partial512bit, local job384bit 및 E80의 KV8192bit·index20480bit는
**현재 standalone 시험 경계**다. chip 외부 포트로 삼지 않는다. SRAM/DMA adapter 및 내부 job register로 수용한다.
R0 192B command와 R1 local sideband job은 다른 계약이다. MATRIX_JOB 지원은 6번 단계에서 추가한다.

## 5. 기준 구성과 주소맵 초안

| 항목 | 이번 검토 기준 | 확정 수준 |
|---|---|---|
| 통합 단위 | 1 chip/1 tile; 최초 logical engine는 기존 scalar 후보 각 1개 직렬 실행 | 제안; 병렬 수/최종 chip당 tile 수 미선택 |
| CPU/DMA | CPU RV32IMFC·FPU·DM, DMA/descriptor 주소64bit | CPU/DM 유지; 64bit 접근 연결은 신규 |
| 연산 | E78 FP8×FP4 + E79 FP8/BF16/router + E80 attention | 구현 후보 존재. GPU 수치 정책 미확정 |
| workload | P0 4K/B1/1tps first validation | 검증 입력 기준, performance 약속 아님 |
| SRAM | 16/32/64/128 MB 후보; MB/MiB 미정 | 3번에서 수명·bank/port·macro와 결정 |
| DDR | 좌/우 pair 공유, 동시 점유2개, DDRC당16/32GB 옵션 | 입력은 E75. 접속 가능한 DDR 수≠동시 소유 수≠AXI master 수 |
| clock | common RTL에 frequency 가정 고정 안 함 | ASIC 목표 미정. 기존 120MHz margin은 역사적 260K top 결과 |

다음 주소는 **CPU local address space 제안**이다. 기존 260K firmware 호환 주소맵이 아니며 실제 RTL decode는 바꾸지 않았다.
모든 범위는 반개구간 `[base,end)`다. 기존 code/DM 주소는 유지 후보로 사용하고 다른 영역은 충돌 없이 예약한다.

| 영역 | CPU 범위 제안 | 규칙·구현 상태 |
|---|---|---|
| boot/code | `0x01000000..0x01010000` (64KiB 예약) | 기존 IMEM 실제16KiB·mtvec `0x01000000`, boot input `0x01000080`. CPU 실제 reset PC/boot offset은 연결 시 확인. 64KiB 저장체/ROM 신규, FW 크기에 따라 변경 |
| local SRAM aperture | `0x10000000..0x18000000` (최대128MiB 예약) | 실제 선택 bytes만 decode. 후보 MB/MiB 선택 전 usable end 미정 |
| DM | `0x1A110000..0x1A111000` (4KiB) | 기존 DM 영역 유지 후보. reset 중 접근 가능 정책 보존 |
| CSR·doorbell·counter | `0x30000000..0x30100000` (1MiB 예약) | legacy GEMV base `0x30000000`와 겹침. reuse 시 하위 block 배치 명시 후 확정 |
| CPU DDR aperture | `0x80000000..0x90000000` (256MiB 예약) | 64bit DDR base/window register를 통한 banked access 제안. CPU가 전체 DDR을 직접 주소화한다는 뜻 아님 |
| 그 외 | 미할당 | bus error. silent alias/주소 상위bit 절단 금지 |

DMA의64bit global region은 위 CPU map과 분리한다. `{channel,region,offset}` 매핑과 실제 system address는
DDRC topology/region table에 따라 결정한다. 지금 simulation fixture의64bit 주소를 chip 물리주소로 확정하지 않는다.
CPU aperture base는 stopped/drained일 때만 변경하고, descriptor full64bit overflow·end·권한·owner/epoch를 검사한다.
host AXI-Lite base/offset과 CPU map도 동일하다고 가정하지 않는다.
boot/load/queue/image ABI 및 memory visibility fence는 6번에서 구현 계약을 확정한다.

## 6. clock/reset·정지 책임

```mermaid
flowchart LR
  POR["binding: POR/system reset · memory isolation"] --> SYS["system reset coordinator"]
  PLL["binding: PLL/clock ready"] --> SYS
  SYS --> DM["DM/control: system reset"]
  SYS --> BUS["fabric/DMA: system reset"]
  SYS --> CPU["CPU/engine functional reset"]
  WARM["RUN stop / ndmreset / fault"] --> STOP["신규 admission 차단"]
  STOP --> DRAIN["engine + SRAM + AXI + write publication drain"]
  DRAIN --> SAFE["전체 안전 확인 또는 외부 isolation 증거"]
  SAFE --> CPU
  MEM["DDRC/PHY pin-safe ACK"] --> SAFE
```

| 사건 | 책임/순서 | 금지·남은 검증 |
|---|---|---|
| power-on | binding이 clock/reset/DDR safe 초기 상태 제공; common coordinator가 초기화 후 admission 허용 | FPGA preload만으로 boot RTL 기능을 대신하지 않음 |
| RUN stop / warm reset / ndmreset | core가 신규 요청 차단→기존 offered/accepted 거래 처리→안전 확인→CPU/engine reset | DM과 AXI master를 warm reset에 즉시 묶지 않음 |
| fatal AXI/unsolicited response | sticky fault/IRQ, 신규 발행 차단; protocol별 drain 가능성 판단 | timeout/queue empty를 물리 isolation 증거로 쓰지 않음 |
| DDR owner handoff | core가 lease/epoch·drain 관리, DDR binding이 bank/timing/refresh/drive release 보증 | AXI B 응답만으로 pin-side write 완료/PHY release 선언 금지 |
| hard reset/overlay 교체 | 시스템이 outstanding과 외부 DDR 안전 보장 또는 검증된 isolation 수행 후 reset | 공통 RTL은 갑작스러운 전원 단절/외부 reset으로 사라지는 거래를 보존할 수 없음 |
| halt/resume | DM이 CPU 제어. 독립 engine/DMA는 별도 stop 정책으로 관찰/정지 | CPU halt=chip 전체 quiescence로 취급하지 않음 |

core/memory/JTAG clock을 구분한다. 실제 CDC FIFO/handshake·reset deassert 동기화·RDC/clock gating은
integration/ASIC 검토 대상이다. 한 clock FPGA 시험은 여러 domain ASIC 안전성 증거가 아니다.
FPGA 전용 primitive는 binding에만 허용하며 공통 RTL에 추가하지 않는다.

## 7. 기능 경로 추적과 누락

| 경로 | chip 내 완성 경로 | 현재 끊긴 곳 |
|---|---|---|
| control | host request → CSR/queue → 내부 FW scheduler → R0/R1/attention → CQ/IRQ | host/CPU bridge·MATRIX_JOB·scheduler 신규 |
| matrix data | DDR region → R0 COPY/decode → SRAM lease → math → partial/result SRAM → DMA publish | activation/partial/result adapter·실제 SRAM·global address 연결 |
| attention | DDR KV/index → gather/address adapter → E80 → output SRAM/DDR | global KV lowering·multihead·KV append·memory adapter 신규 |
| nonmatrix | internal FW + primitive → norm/RoPE/quantize/TopK/lookup/residual → next command | model별 FW·정확한 tensor/순서·메모리 수명 신규 |
| error/reset | 모든 requester fault → sticky status/IRQ → admission stop → drain/격리 → reset/epoch 복구 | chip-wide fan-in/out·IRQ·isolation binding 미구현 |
| TP | 내부 collective FW → 공유 DDR write → pin-safe handoff → peer read/reduce/broadcast | RTL ownership·실제 numerical collective·PHY 지원 미확인 |

따라서 현재 “연산 후보 RTL이 있음”과 “chip 전체 RTL이 있음”을 구분한다.
생성된 위 diagram의 연결선은 목표 경로이며 실제 integration netlist의 증거가 아니다.

## 8. 열린 결정과 후속 단계

| ID | 결정/확인할 것 | 임시 처리 | 닫을 단계·반증 조건 |
|---|---|---|---|
| O01 | chip당 tile 수 | 1개 검토안 | owner 검토; multi-tile 요구 시 top/clock/host 경계 재작성 |
| O02 | SRAM 용량·단위·macro port/ECC | 16~128MB 후보 보존 | 3번: lifetime/port·foundry macro 확인, FPGA 용량으로 ASIC 크기 축소 금지 |
| O03 | 실제 DDRC/PHY 접속 수·좌우 배선·CK/refresh | 동시 소유2와 별도 표기 | 4번: IP/부품 지원. two-PHY 불가면 구조 재결정 |
| O04 | GPU 수치 정책/rounding·reduction/exp | E78~80 candidate 유지 | 2번: 접근 가능한 원본 backend 대조 후 결정 |
| O05 | CPU code 크기·boot mechanism·큰 DDR 접근 | 주소 예약과 window 제안 | 5~6번: 실제 FW/linker·boot/주소 변이 시험 |
| O06 | lookup tier·실제 shard·model data | 선택 안 함 | 6~7번: trace/상주·capacity 확인. SRAM 장부와 단순 합산 금지 |
| O07 | command ABI·CPU FW 처리량 | FW 우선 기능안 | 6번: schedule 실행/측정. 병목이면 기능별 RTL 승격 |
| O08 | ASIC clock/process·PLL·CDC/isolation/DFT hook | interface 역할만 예약 | 4/9번: 실 IP·STA/CDC/RDC/테스트 가능성 확인 |

요청한 진행 순서는 1→10을 유지한다. 2번 수치 정책과 4번 PHY의 열린 조건이 후속 통합에 미치는 영향은
계속 표시한다. 이번 문서 작성은 GPU/PHY 지원을 해결하거나 해당 구현을 승인한 것으로 해석하지 않는다.

이번에 완료한 것은 기능 담당 지정, 기존 파일 대응, control/data/error/reset 목표 경로 및 미정 항목의 명시다.
**1번은 검토본 작성 완료이며 owner의 범위 검토 전 최종 동결로 표시하지 않는다.**
다음 행동은 이 기준으로 2번 수치 계약의 미확정 항목과 현재 후보 차이를 정리하는 것이다.

## 9. 근거와 이번 확인 범위

- [최신 dense/attention 구현·한계](DEEPSEEK_DENSE_ATTENTION_RTL.md), [FP4 matrix 구현](DEEPSEEK_MATRIX_ARITHMETIC_RTL.md)
- [요구사항 검토본 E74](DEEPSEEK_REQUIREMENTS_V1_REVIEW.md), [공유 DDR 입력 E75](DEEPSEEK_SHARED_DDR_TP_CONTRACT.md)
- [수명/buffer 장부 E43](DEEPSEEK_BUFFER_MAP.md), [메모리 누락 보완 E42](DEEPSEEK_MEMORY_ACCOUNTING.md)
- 이번 확인: Git/source·top port·주소 상수·관련 문서 정적 대조, 참조 경로와 제안 map 겹침 점검.
- RTL/FW/생성 검증표는 변경하지 않음. 새 hardware test/합성/보드/GPU/quick은 실행하지 않음.
  E80의 production quick50/50은 과거 근거이며 새 chip core의 통합 검증 결과가 아니다.
- 실제 보드에서 260K 25MHz/SRAM 실행 확인은 소유자 보고이며, DeepSeek RTL의 FPGA 동작 증거로 전용하지 않는다.
