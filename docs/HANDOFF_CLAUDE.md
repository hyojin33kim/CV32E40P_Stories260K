# Claude 인계 — DeepSeek Profile / 공통 RTL

작성: 2026-12-16. 구현 기준 commit `1ec46dc`(E88).
이 문서는 작업 진입점이며 실제 상태는 Git·소스·raw 결과로 확인한다.

## 목적과 현재 위치

소유자는 SoC 경력30년의 엔지니어다. 한국어로 결론/근거/주요 위험/다음 행동을 간결하게 보고한다. 기초 설명보다 실제 구현·검증을 우선한다.
DeepSeek의 정적 profile에서 시작해 ASIC을 목표로 하는 공통 RTL과 chip 기능 simulation으로 확장한 작업이다. FPGA는 후속 실동작 검증 환경이다.

현재는 실제 CPU/DM/FW → R0 DMA → generic SRAM 및 DDR5 controller/SimPHY/pin model 연결과 warm reset까지 검증했다. 연산 RTL 후보는 별도로 존재하지만 이 실제 memory top에 lease/decoder/consumer·matrix/attention 전체가 연결된 상태는 아니다. 전체 모델/정확도/처리율 완료로 보고하지 않는다.

## 작업 위치와 Git

- **사용할 worktree:** `/tmp/deepseek-matrix-arithmetic`
- **현재 구현 branch:** `feature/deepseek-warm-reset`
- **E88:** `1ec46dc` — DMA/CPU AXI drain 뒤 warm reset 및 FW reboot.
- **E87:** `f48552c` — 실제 CPU/DM/boot/CSR/IRQ/FW.
- **E86:** `21f00cb` — 실제 R0 DMA/DDR5/SRAM.
- 현재 후속 브랜치들은 로컬 commit 상태다. 최신 내용이 원격에 있다고 가정하지 않는다.
- 원래 별도 checkout의 `feature/zcu104-ddr-board-synthesis`에는 이전 merge conflict가 있다. 건드리거나 정리하지 않는다.
- `AGENTS.md`를 먼저 읽는다. 수정 전 Git 상태 확인. 새 구현은 새 branch. main push/자가 merge 금지. 현재 작업의 원격 push/PR 게시 승인은 별도로 확인한다.
- `/tmp` worktree를 삭제·재생성하지 않는다. 같은 PC에서는 이 worktree를 그대로 연다. 다른 PC로 옮길 때는 저장소/branch 이외에 아래 외부 실행 환경도 따로 필요하다.

## 먼저 읽을 문서

1. `AGENTS.md`, `docs/HANDOFF_NEXT_SESSION.md`의 최신 E88/E87/E86 항목.
2. `docs/DEEPSEEK_WARM_RESET_VALIDATION.md`, `docs/DEEPSEEK_CPU_CONTROL_VALIDATION.md`, `docs/DEEPSEEK_DDR5_DMA_VALIDATION.md`.
3. `docs/DEEPSEEK_ROADMAP_STATUS.md`, `docs/DEEPSEEK_DDR_VALIDATION_STRATEGY.md`.
4. `docs/DDR_ARCH_PLAN.md`, `docs/VERIFICATION_PLAN.md`, `docs/EXPERIMENT_LOG.md`, `docs/LESSONS_LEARNED.md`, `docs/REPRODUCE_CHECKS.md`.
5. 다음 통합 후보: `docs/DEEPSEEK_NATIVE_CONTROLLER.md`, `docs/DEEPSEEK_FP4_DECODER_RTL.md`, `docs/DEEPSEEK_CONSUMER_CONTROL_RTL.md`, `docs/DEEPSEEK_MATRIX_ARITHMETIC_RTL.md`, `docs/DEEPSEEK_DENSE_ATTENTION_RTL.md`, `docs/DEEPSEEK_SRAM_FOUNDATION.md`, `docs/DEEPSEEK_NUMERIC_CONTRACT_REVIEW.md`.

일부 문서의 옛「다음 작업」·미검증 표시는 당시 실험 범위다. 최신 E88 인계/실측을 우선하되 원시 기록을 삭제하지 않는다.

## 실제 소스 경계

- `acc/deepseek_control/r0_cpu_memory_subsystem.sv`: 공통 CPU/DM + R0/SRAM top, 외부 DDR AXI128/address64.
- `acc/deepseek_control/r0_cpu_control.sv`: 실제 CV32E40P(FPU latency4), 기존 DM/JTAG, boot/data16KiB, descriptor/CQ CSR, IRQ16, CPU OBI→AXI 연결부.
- `acc/deepseek_control/r0_warm_reset.sv`: DM/global warm reset sequencer.
- `acc/deepseek_mem/r0_ddr_sram_subsystem.sv`: 실제 기존 R0 frontend/transport + native_weight_store + burst router/master ownership.
- `acc/deepseek_r0/`: R0·bridge·lease·controller·FP4 decoder 후보.
- `acc/deepseek_r1/`, `acc/deepseek_attention/`: 연산 후보. 현재 common memory top의 실제 client로 전체 연결됐다고 가정하지 않는다.
- `prof/deepseek_ddr5_*`: 외부 고정 DDR5 source의 생성/adapter/시험/runner. ASIC PHY RTL이 아니라 simulation PHY adapter다.
- generic SRAM:4×8KiB 및 scale256B, window/guard 상세는 E86 문서. FPGA 전용 primitive를 새로 넣지 않는다.

## 확인한 결과와 재현

E88 최종4seed(1/7/23/101): 14case씩 총56실행·warm reset52회, 저장 byte71456회/ACK property2848회 비교, model ERROR/WARN0. 실제 RTL 결함4종(조기flush/pulse유실/bridge즉시reset/flush생략) 검출. unit90조건과 조기flush unit 변이도 확인. E87 CPU/FW4seed 회귀도 통과했다.

```sh
# worktree 안에서 실행. 새 log를 쓰고 긴 작업은 시간상한/진행상태를 관리한다.
python3 prof/deepseek_ddr5_reset_run.py --work /tmp/deepseek-ddr5-smoke-ZF51dimM --mutations
python3 prof/deepseek_ddr5_cpu_run.py --work /tmp/deepseek-ddr5-smoke-ZF51dimM
```

실행 환경: `/tmp/deepseek-ddr5-smoke-ZF51dimM`, 그 아래 전용 `venv`, sources/downloads/wheels/runs/cpu_runs/reset_runs. Verilator와 RISC-V compiler는 기존 설치를 사용한다. 고정 revision/wheel은 `prof/deepseek_ddr5_sources.json`에 있다.
소유자는 이 외부 폴더/venv에 고정 소스와 최소 의존성을 총100MB 이내 취득하도록 승인했고 실제 누적 취득은12081477B다. 신규 다운로드/설치를 임의로 추가하지 않는다. 환경이 없으면 같은 파일이 있다고 가정하거나 원격에서 자동 취득하지 않는다.

결과 JSON: `prof/deepseek_ddr5_reset_run.json`, `prof/deepseek_ddr5_cpu_run.json`, `prof/deepseek_ddr5_dma_run.json`.
공개 보존 raw: `docs/experiments/raw/deepseek_reset*_e88.out` 등. 실행 직전 source SHA와 결과의 source SHA를 대조한다.
E88은 기존 production 코드를 바꾸지 않았고 production quick을 새로 실행하지 않았다. E82의50/50 OK는 과거 근거다. 관련 변경 시 `./reproduce.sh quick`을 새 log로 실행하고 실제 종료/50/50을 확인해야 한다.

## reset 계약·함정

- warm 요청 → 즉시 CPU hold/새 명령 차단 → 이미 제시/수락된 CPU AXI와 R0 drain → epoch 변경/전체 quiet → staging·CQ·IRQ 제거 → 요청 해제 뒤 FW 재부팅.
- controller/PHY/DRAM/SRAM array와 Debug Module은 warm reset으로 지우지 않는다. 수락된 write는 완료하며 rollback하지 않는다. 취소 시256B prefix와 sentinel을 실제 저장체로 확인했다.
- cold `rst_ni`는 살아 있는 bus를 drain하는 수단이 아니다. 외부 bus/DDR 격리가 필요하다. 실제 clock/DDR 상실 뒤 강제 isolation 복구는 미검증이다.
- DMSTATUS/havereset은 bus drain ACK가 아니다. 시스템 완료는 `warm_reset_ack_o`로 판단한다.
- 현재 decoder/consumer quiet는 해당 client가 없어서1인 경계다. 실제 client를 붙이면 stop/outstanding/quiet/epoch·결과 폐기를 reset 합의에 포함한다.
- READY 조회와 doorbell 사이 경쟁은 E87에서 발견/수정했다. pending VALID는 handshake까지 유지한다.
- 새 epoch의 첫 R0 tag는1이다. source/model별 상수·주소·scale/layout을 목록화하고 확인한다.
- 초기 bridge-quiet 삭제 변이는 현재 fabric quiet의 중복 보호로 통과했다. 검출 실적으로 세지 않았다. static DUT/context 종료 abort도 성공으로 세지 않고 명시적 수명 처리 후 재검증했다.

## 남은 작업과 권고

**다음 구현 후보:** 실제 lease/decoder/consumer를 common SRAM에 연결해 DDR weight → DMA → SRAM → 연산 → 결과 저장 한 경로를 실행한다. 기존 port/ownership·수명·stop 계약을 먼저 대조하고, 실제 SRAM 응답을 C++로 대신하지 않는다. 소유자가 다음 작업을 실행하라고 지시하면 해당 범위부터 새 branch에서 진행한다.

그다음 대표 layer의 quantizer/비행렬 연산·scheduler/KV/FW 통합 → 전체 모델/실제 traffic·stall·처리율 검증이다. GPU 원본 수치 대조/R02와 최종 numerical policy는 아직 열려 있다. 임의로 허용오차를 완화하거나 후보 정책을 최종 채택하지 않는다.

미검증: 실제 DDR training FW/ASIC PHY, SRAM macro/ECC, cold isolation/clock loss, FW soft reset과 warm 요청의 겹침/RESUME 재진입 경계, CDC/RDC/STA/PPA/DFT/P&R, FPGA 전체 실행, 전체 모델 및 성능. FPGA DDR4는 후속 공통 core 검증이며 DDR5 controller 자체의 FPGA 검증이 아니다.

## 변경·기록 규칙

새 시험은 실제 semantic RTL 변이를 검출해야 한다. compile 실패/tool timeout은 검출로 세지 않는다. 완료/미완료/미검증을 구분한다.
결과와 같은 commit에 `docs/gen_verification_plan.py`, `docs/experiments/experiment_log_data.py`, raw archive 및 생성 MD/XLSX를 기록한다. 다음 번호는 중복 여부를 확인한 뒤 E89/V-DP57 후보를 사용한다.
문서 재생성은 기존 `.scratch/reports-venv/bin/python docs/gen_verification_plan.py`를 사용할 수 있다. archive tool은 과거 INDEX 메타데이터까지 바꿀 수 있으므로 불필요한 과거 diff를 보존/복원한다.
Git add는 파일명별로 한다. generated RTL/binary/Vivado output/dump/model weights는 commit하지 않는다. 공개 commit/PR 본문에 개인 정보·email·home path를 넣지 않는다. push/main merge/외부 기록 게시 권한은 `AGENTS.md`와 현재 소유자 지시를 따른다.

## E89 진행 (브랜치 `feature/deepseek-datapath-integration`, 로컬)

- 계약 대조: `docs/DEEPSEEK_DATAPATH_INTEGRATION_CONTRACT.md`. 방안 A(E86 shell 유지, SRAM 앞에 arbiter 삽입) 선택.
- 신규 `acc/deepseek_mem/native_weight_store_shared.sv`(bridge+arbiter+SRAM). 시험 `acc/deepseek_mem/tb_shared/run.sh`(실제 decoder, 12실행 통과, 변이 14/14 검출, 미검출 2종은 실적 제외). V-DP57 부분.
- **아직 E86 shell(`r0_ddr_sram_subsystem`)에 연결하지 않았다.** 다음: shell의 `native_weight_store`를 shared로 교체, lease permit/generation 연결, E86~E88 회귀 재실행. consumer는 TB 구동이며 실제 r1 consumer/산술/결과 저장은 미통합.
