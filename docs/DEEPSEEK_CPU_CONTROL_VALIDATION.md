# A4 CPU/DM/FW 제어 경로 — E87

후속: [E88 비행 중 DM/global warm reset 검증](DEEPSEEK_WARM_RESET_VALIDATION.md). 아래 E87의 reset 미검증 표시는 당시 범위이며 cold reset/isolation은 여전히 별도다.

기준 `21f00cb`(E86), `feature/deepseek-cpu-control`. E86 메모리 subsystem 앞에 실제 CV32E40P(FPU latency4), 기존 RISC-V Debug Module과 실제 JTAG TAP, boot/data generic memory, CSR와 CPU OBI→AXI128 연결부를 추가한다. 기존 production CPU/FPU/DM/FW 파일은 수정하지 않는다.

E86 진행 이미지: [PNG](figures/deepseek_e86_a3_progress.png), [생성 prompt](figures/deepseek_e86_a3_progress.prompt.txt). built-in image_gen 사용. 이미지 수치는 E86 결과이며 E87 완료를 나타내지 않는다.

## RTL 경계와 주소

- `r0_cpu_control.sv`: 실제 CPU·DM과 제어 CSR/단일 command staging, CPU data aperture. boot IMEM16KiB, data memory16KiB는 DDR ready와 독립이다. generic array이며 SRAM macro binding/latency/DFT는 후속이다.
- `r0_cpu_memory_subsystem.sv`: 위 제어부와 E86 실제 R0·SRAM·router를 정적으로 연결한 공통 RTL top. DDR 쪽 AXI128/address64를 외부 backend로 노출한다. simulation PHY는 공통 top 내부에 포함하지 않는다.
- 시험 wrapper는 E85 controller/SimPHY/pin-model backend를 연결한다. C++가 descriptor·CQ·region 설정이나 CPU memory response를 대신하지 않는다. FW image는 fetch 시작 전에 실제 RTL boot array에 loader port로 적재한다.

| CPU 주소 | 용도 |
|---|---|
| `0x01000000..0x01003fff` | boot instruction memory, entry `0x01000080` |
| `0x02000000..0x02003fff` | data/stack memory |
| `0x1a110000..0x1a110fff` | 기존 DM debug ROM/abstract command/data |
| `0x10000000..0x100fffff` | CPU aperture → DDR `0x100000000 + offset`, 1MiB subset |
| `0x20000000..0x200fffff` | CPU aperture → SRAM `0x400000000 + offset`; gap/초과는 endpoint가 거부 |
| `0x30010000..0x30010fff` | 제어 CSR |

CPU aperture는 이번 FW에서 aligned32bit LW/SW만 검증한다. R0 descriptor는 별도로64bit 주소를 사용하므로 CPU RV32 주소로 DDR 물리 주소를 축소하지 않는다. 범용 CPU virtual memory/다중 master/coherency 계약이 아니다.

| CSR offset | 의미 |
|---|---|
| `0x00` | doorbell: bit0 submit, bit1 CQ consume, bit2 soft reset, bit3 region commit, bit8 CPU bus error clear |
| `0x04` | status: bit0 cmd ready, bit1 CQ valid, bit2 DMA owned, bit3 memory ready; bit4 SRAM fault, bit5 fabric fault, bit6 protocol fault, bit7 epoch exhausted, bit8 cfg error, bit9 CPU bus error |
| `0x08`, `0x0c` | epoch, IRQ enable |
| `0x20..0x30` | region slot/permissions, base low/high, size low/high staging |
| `0x40`, `0x44` | FW completion/progress observation |
| `0x100..0x1bc` | 48word descriptor staging |
| `0x200..0x23c` | held16word CQ readback |

CSR writes require full aligned word. FW polls cmd ready before submit. Doorbell은 READY가 내려가도 pending VALID로 보관하며 실제 handshake까지 유지한다. Single-entry staging이며 descriptor fetch queue/복수 outstanding ABI는 아니다. Busy 동안 descriptor writes를 차단한다. CQ consume 전에 FW가 결과를 읽으며 level IRQ16은 CQ valid와 enable에서 생성된다. 오류 CQ 후에는 soft reset으로 epoch를 바꾼다. 새 epoch의 첫 tag는 반드시1이다.

## 실행과 인수 범위

`python3 prof/deepseek_ddr5_cpu_run.py --work "$DDR5_WORK" --mutations`

시험 FW가 수행하는 것:

1. memory-ready 입력0에서 boot 및 local CSR progress, ready 대기. 이 시험에서는 하네스의 PHY/model 초기 설정을 CPU start 전에 수행했으며, 실제 미초기화 DDR를 CPU가 초기화한 시험은 아니다.
2. 실제 JTAG TAP IDCODE, DM halt, abstract DPC 읽기, resume. C++는 debugger 역할만 한다.
3. CPU aperture를 통해 DDR512B 적재.
4. unaligned257B DDR→SRAM→DDR R0 COPY를 FW가 제출하고 실제 IRQ에서 CQ status/tag/byte를 읽고 consume. CPU word readback 대조.
5. 물리 DDR window 밖 descriptor의 실제 DECERR→오류 CQ/IRQ, soft reset/epoch 변경.
6. 새 epoch/tag1로 COPY 재실행, 실제 SRAM 결과를 CPU가 읽음.
7. read-only actual SRAM array/DRAM bank 관측으로 독립 비교.

IRQ/주소 상위bit/CQ readback/descriptor/doorbell 변이는 컴파일 성공 후 FW 의미 실패로 검출해야 한다. timeout/컴파일 실패는 변이 검출 근거가 아니다. 첫 시험은 reset 뒤 tag4를 사용한 FW 오류로 거부됐으며 tag1로 수정했다. 기존 R0 계약은 변경하지 않았다.
4seed admission-stall 확대 시험에서 seed7의 READY 조회→doorbell 사이 요청 유실을 재현했다. 새 제어부가 pending command를 handshake까지 보존하도록 수정하고 같은 자극 및 doorbell 결함 복원 변이로 확인한다.

## 미완료와 주의

- ready/permit은 아직 simulation harness가 제공한다. 실제 DDR 초기화/training FW driver는 없다. CPU가 DDR ready 이전 boot하더라도 PHY 준비를 스스로 수행했다는 증거는 아니다.
- consumer/decoder/lease·R1/attention·scheduler·모델 실행은 연결하지 않았다. whole chip 기능 완료와 구분한다.
- DM ndmreset은 CPU/control을 reset한다. DMA 비행 중 ndmreset/global reset의 원자적 복구·FW 재진입은 미검증이며, soft reset 시험과 동일시하지 않는다.
- DM SBA는 기존 정책대로 error로 응답하고 program buffer를 사용한다. JTAG CDC의 STA/CDC signoff는 미검증이다.
- CPU OBI error wire가 없어 aperture AXI 오류는 sticky status로 보고한다. instruction access fault/PMP·bad CSR trap·보안 경계는 제품 계약 후속이다.
- ASIC PHY·JEDEC 전체 timing/training·SRAM macro/ECC·합성/STA/PPA·FPGA·성능은 미검증이다. generated controller/core/DM full build에는 경고가 있으며 strict lint 통과로 보고하지 않는다.
- 기존 production 경로는 불변. 이번 전용 시험을 Stories260K production quick 회귀의 새 실행으로 세지 않는다.

## 최종 측정 결과

4seed CQ/IRQ각4(총16)·실제DECERR각1/reset각1·독립DRAM257byte각비교·SRAMword각1·ERROR/WARN0·JTAGhalt/DPC/resume각1·변이5/5검출.

| Seed | FW 실행 cycle(DDR admission stress 포함) | CQ / IRQ | 모델 ERROR / WARN |
|---|---:|---:|---:|
| 1 | 16784 | 4 / 4 | 0 / 0 |
| 7 | 16785 | 4 / 4 | 0 / 0 |
| 23 | 16785 | 4 / 4 | 0 / 0 |
| 101 | 16784 | 4 / 4 | 0 / 0 |

CPU cycle은 이 fixture의 FW smoke 구간이며 모델 처리율이나 ASIC 성능 수치가 아니다.
IRQ 변이와 doorbell 유실 복원(seed7)은 FW watchdog `bad0000a`, CQ/descriptor 변이는 `bad00004`, 주소32bit 축소는 독립 SRAM array 불일치로 검출됐다. 모두 컴파일 성공·실행 exit1이며 timeout을 검출 근거로 세지 않았다.
전체 실행 소스 187개와 원본 설치 주요 source11개 SHA256을 확인했다. 신규 취득0, 누적12081477B. 생성 backend/core/DM 전체 build에는 기존 경고가 남아 있으나 새 control RTL에 대한 build 경고는0이었다. strict lint/합성 통과를 뜻하지 않는다.
결과 JSON: `prof/deepseek_ddr5_cpu_run.json`. 원시 로그: `docs/experiments/raw/deepseek_cpu*_e87.out`.

다음은 비행 중 DM reset/global reset의 DMA 복구 계약·시험을 먼저 고정한 뒤, 실제 lease/decoder/consumer·연산을 공통 memory top에 연결하는 것이다. 전체 layer/model/FPGA로 완료 범위를 확대하기 전 각각 독립 gate가 필요하다.
