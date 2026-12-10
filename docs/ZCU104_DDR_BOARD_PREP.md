# ZCU104 실제 PS DDR 연결 준비 — E51, steps 1–4

2026-12-09. 기준 98b504c, branch `feature/zcu104-ddr-board-prep`.
사용자 `go 1~4`에 따라 보드 wrapper·PS BD·RUN/DM reset·PYNQ runner를 구현했다.
**RTL simulation과 실제 Vivado BD 검증까지 완료했다. 보드 DDR 동작과 120 MHz timing closure는 아직 확인하지 않았다.**
DeepSeek 전송 RTL/수치 연산기, P5/15M, V-G6는 이번 범위에 포함하지 않는다.

## 연결 구조

```mermaid
flowchart LR
    PS["ZCU104 PS / PYNQ"] -->|"HPM0 → SmartConnect / A0000000, 64 MiB"| CTRL["DDR board top / AXI-Lite"]
    CTRL --> CPU["CV32E40P + GEMV/VFU / local SRAM 128 KiB"]
    CPU --> RDWR["128-bit AXI read/write masters"]
    RDWR --> IC["SmartConnect → HP0_FPD"] --> DDR["PS DDR low 2 GiB / owned CMA buffer 2 MiB"]
    PS -->|"EMIO0..3 / TCK,TMS,TRSTn,TDI"| DM["pin TAP + RISC-V DM"]
    DM -->|"TDO → EMIO4"| PS
    DM --> CPU
```

- 새 top `acc/chip_axi_ddr_board_top.sv`를 보드 wrapper가 인스턴스화한다. 기존 `chip_axi_ddr_top`/온칩 보드 흐름은 그대로 남긴다.
- `soc_chip_dm`에 DDR SRAM base/line 수 전달을 추가했다. 기본값은 기존과 같다.
- read master에 opt-in `EXPORT_BUSY` 출력을 추가했다. queued/open/AR pending/accepted/CPU pending/current R까지 포함한다. 기존 인스턴스 기본값은 0이다.
- wrapper의 ID는 0, physical address는 32bit, AXI cache는 0000, PROT는 nonsecure data, ARUSER/AWUSER는 HP0에 맞춘 1bit 0이다. HP0의 낮은 DDR 2 GiB만 mapping한다. 단일 ID의 정상 AXI 응답을 전제로 한다.
- PS PL0에 120 MHz를 요청하면 이 ZCU104 preset에서는 **115.384613 MHz**가 나왔다. 최종 구성은 PS PL0 **100 MHz → board Clock Wizard 120 MHz**, locked→reset controller다. board clock IP는 보드 경계에 있으며 generic CPU/가속기 RTL에 FPGA primitive를 넣지 않았다.
- 실제 Vivado 2026.1에서 `validate_bd_design`, wrapper 생성과 reset active-low/clock 120000000 Hz/HP0 128bit 검사를 통과했다. 합성·배치배선·bitstream 생성은 실행하지 않았다. Clock Wizard 출력과 timing closure는 별개다.

## reset 및 버퍼 수명

`RUN=0`/`ndmreset`는 CPU와 가속기만 reset한다. **AXI masters와 DM은 system reset으로 유지**한다. 이미 제시했거나 수락된 AR/AW/W/R/B 의무는 끝까지 처리한다. DM reset 해제 후에도 기존 AXI가 남으면 CPU를 hold한다.

- DDR_BASE를 먼저 등록해야 RUN=1이 가능하다. 주소는 4 KiB 정렬, window 전체가 low 2 GiB 안에 있어야 한다.
- 정지 요청 후에도 BUS_BUSY가 남으면 RUN 재시작, BASE 변경, loader 접근, DISARM을 거부한다. AXI-Lite 오류 응답은 SLVERR다.
- `STOP → drain 확인 → DISARM → freebuffer` 순서다. DDR_BASE를 지우기 전 PS 버퍼를 해제하지 않는다.
- 실제 system reset/PS reset/overlay 재프로그래밍은 기존 fabric의 quiescence 또는 외부 isolation을 먼저 보증해야 한다. 이 RTL은 외부 isolation을 제공하지 않는다. timeout도 drain의 증거가 아니다.
- sticky AXI response error 시 CPU를 정지한다. 비정상 RLAST/ID/framing 복구나 fabric watchdog을 새로 구현한 것은 아니다.

## CSR / 이미지 ABI

PS physical `0xA0000000 + offset`; 아래 CTRL은 offset `0x02000000`다.

| Offset | 내용 |
|---|---|
| CTRL+00 / +04 | requested RUN / STATUS bit0 DONE, bit1 sticky AXI error |
| +08 / +0c | DONE value / CPU run cycles |
| +10 | DDR_BASE (low physical address, 4 KiB aligned) |
| +14 / +18 / +1c | 세션 read bursts / read lines / writes |
| +20..+34 | 기존 performance counters 6개 |
| +38 | BUS: bit0 busy,1 rd,2 wr,3 core live,4 ndmreset,5 hold,6 armed,7 rejected write 존재 |
| +3c / +40 / +44 / +48 | ID 0x44445231 / DDR 2 MiB / SRAM 128 KiB / IMEM 16 KiB |
| +4c / +50 / +54 / +58 | DM bit0 present,1 halted,2 reset / rejects / physical limit 0x80000000 / ABI 1 |
| +5c | DISARM: stopped+drained일 때 1을 써 BASE와 armed 제거 |

full image의 DDR `[0,0x200000)`, local SRAM `[0x200000,0x220000)`, IMEM `[0x1000000,0x1004000)`를 사용한다. `acc/tb_p2/run_p2.py`가 생성하는 image가 이 배치다. 15M이나 DeepSeek image로 일반화한 ABI가 아니다.

## 재현

기존 toolchain만 사용하며 추가 설치/다운로드는 없다. 모든 출력은 별도 새 작업 디렉터리에 둔다.

```bash
acc/tb_ddr_board/run.sh .scratch/board_probe
python3 -m unittest discover -s pynq -p test_ddr_board.py -v
python3 pynq/check_ddr_board_mutations.py
python3 pynq/check_ddr_board_signal.py
# reproduce.sh quick이 만든 기준 dump가 필요하다. NEW_DIR은 존재하면 안 된다.
P2_REF="$PWD/repro/prof/chip_full_opta_d2" acc/tb_ddr_board/run_model.sh .scratch/board_model
MUTATION=MUT_BOARD_AXI_RESET acc/tb_ddr_board/run.sh .scratch/board_mut_reset
MUTATION=MUT_BOARD_START acc/tb_ddr_board/run.sh .scratch/board_mut_start
# 위 두 mutation은 functional FAIL, exit1이 정상적인 검출 결과다.
fpga/bd/prepare_ddr_board.sh NEW_WINDOWS_VISIBLE_DIR --validate
```

실측: pin TAP IDCODE 0x00000db3·DMI ndmreset, CPU DDR store/load→local SRAM→DONE, AR/AW/W/B/R stalled STOP와 DM reset hold, 부적절한 RUN/BASE/loader/DISARM 거부를 포함한 focused 시험 414 checks PASS. AXI reset을 RUN에 묶는 결함과 무조건 RUN 허용 결함을 각각 functional failure로 검출했다. host 9 tests PASS, early free/flush 누락/busy 무시/주소 절단/SRAM 배치 오류 5개 변이 검출. 실제 runner main에 fake board API를 연결해 SIGTERM cleanup과 handler 제거 결함 검출도 확인했다.

새 DM board top의 P2 model 시험:

| Context | Logits | KV blocks differing | Run cycles | AXI writes (bad) |
|---|---|---|---:|---:|
| 1 | bit-exact | 0/10 | 213721 | 80 (0) |
| 128 | bit-exact | 0/10 | 273621 | 80 (0) |
| 512 | bit-exact | 0/10 | 450174 | 80 (0) |

기존 production `CCACHE_DISABLE=1 ./reproduce.sh quick`도 **50/50 OK, exit0**, 보고된 cycle delta0이다. 최초 quick의 DDR build는 ccache read-only로 중단되어 전체를 재실행했다.

이 수치는 simulation subordinate 지연/대역폭 설정에 따른 값이며 PS DDR 실측 성능이 아니다. focused STOP/drain 시험은 CPU probe의 거래를 사용한다. 전체 모델에서 가속기 요청을 중간 정지한 시험이나 DM halt/resume를 병행한 시험은 아니다. 모델 시험 동안 TAP을 reset 상태에서 해제해 둔다.

## 보드 실행 준비 및 다음 단계

이후 별도 단계에서 합성·배치배선으로 120 MHz WNS/WHS, 자원, debug clock 제약을 확인하고 bit/hwh를 만든다. `board_ddr.xdc`의 retained wrapper TCK pin 조회는 실제 합성 hierarchy에서 확인해야 한다. 과거 DDR OOC WNS +0.442 ns는 DM 없는 옛 top의 결과로 이번 top의 timing 증거가 아니다.

보드에서는 기존 fabric이 안전하게 멈춘 상태에서만 overlay를 별도로 프로그램한다. 이후 이미 적재된 같은 bit/hwh에 runner를 attach한다:

```bash
sudo python3 pynq/ddr_jtag.py
sudo python3 pynq/run_chip_ddr.py board_ddr.bit image_1.bin --out ddr_board_result
```

runner는 `Overlay(..., download=False)`와 `is_loaded()`를 사용하며 자동 재프로그램하지 않는다. PYNQ의 `allocate`로 받은 실제 physical address와 전체 window를 검사하고, DDR 복사 후 flush, STOP/drain 후 invalidate한다. dump/CSR 결과를 저장하고 DISARM 후 버퍼를 해제한다. SIGINT/SIGTERM은 finally cleanup으로 연결한다. cleanup이 drain하지 못하면 process와 allocation을 유지해 재시도한다. **SIGKILL/프로세스 강제 종료·전원 단절·타 프로세스의 PL 재설정을 방어하는 OS 소유권/isolation 장치는 없다.** board-only PYNQ/GPIO/overlay API와 CMA 여유, Linux GPIO mapping, 실제 DDR/cache 동작은 아직 확인하지 않았다. IDCODE helper는 OpenOCD 서버나 전체 DMI debugger가 아니다.

Vivado BD 검증에는 JTAG clock bus association 없음, EMIO GPIO interface를 개별 pin net으로 덮어쓴 경고, PS/RTL 양쪽 SmartConnect 수동 endpoint 설정 권고 경고가 남는다. HP0 USER width 경고는 wrapper에서 1bit 0을 명시하여 최종 BD 검증에서 해소했다. 후속 합성/보드 검토에서 함께 확인하며 물리 연결 성공으로 해석하지 않는다. 초기 시도의 read-only reset property 설정은 제거했고 최종 active-low 자동 전파값을 assert했다.

근거: `docs/experiments/raw/zcu104_ddr_board_e51.out`와 `zcu104_ddr_board_quick_e51.out`.

## 합성 착수 준비 — 2026-12-09, E60 (main 병합 전 번호 E55)

소유자가 260K 새 DDR 보드 top 합성을 지시했다. `feature/zcu104-ddr-board-synthesis`는 main9f0da71에서 분리했다. Profile branch의 후속 수치 분석과 독립이며 generic RTL 변경은 없다.

`run_ddr_synth.sh`/`synth_board_ddr.tcl`은 새 작업 폴더에 소스를 복사·hash 기록하고 기존 BD 생성 후 단일 Vivado 세션에서 합성한다. 기본 `synth`는 checkpoint·자원·timing·clock·check_timing·DRC 보고서까지만 만든다. 선택 `route`는 opt/place/phys_opt/route와 보고서를 추가한다. bitstream 생성·보드 프로그래밍은 포함하지 않는다. debug clock·120MHz clock·pin TAP 누락은 실패 처리한다. 합성 timing은 배치배선 timing closure가 아니다.

```bash
# 새 work directory만 허용. Windows Vivado는 Windows에서 보이는 경로가 필요하다.
bash fpga/bd/run_ddr_synth.sh NEW_WINDOWS_VISIBLE_DIR synth
# 배치배선까지 검토할 때는 또 다른 새 디렉터리에서 route 선택
bash fpga/bd/run_ddr_synth.sh ANOTHER_NEW_WINDOWS_VISIBLE_DIR route
```

**현재는 미착수:** host 확인상 Vivado 중복 실행0, AC/DC sleep timeout0이다. 그러나 Windows RAM 여유1,960,940KiB/가상 메모리 여유1,516,124KiB로 과거 최대약13GB 작업 대비 부족하여 Vivado를 실행하지 않았다. 다른 프로세스를 종료하거나 시스템 전원/메모리 설정을 바꾸지 않았다. 사용자의 메모리 확보 응답을 기다린다. 시작 직전 다시 자원·절전·중복 프로세스를 확인하고 timestamp log/PID와 시간 상한을 두어 실행해야 한다.

완료한 준비 검사는 shell syntax, scratch 새 폴더의 source manifest89개 생성, 복사본 SHA256 일치 확인이다. 이는 **Vivado Tcl 실행·합성·타이밍 검증이 아니다**. 실제 합성 시 XDC hierarchy와 TAP cell 조회가 유효한지도 확인한다. quick은 RTL 변경이 없어 재실행하지 않았다(E51 50/50 근거 유지).
