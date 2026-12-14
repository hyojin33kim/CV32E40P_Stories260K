# ZCU104 우선 검증 — E77

2026-12-14, mainb7c66f9에서 `profile/zcu104-shared-ddr-validation` 분리. 소유자가 자사 DDRC/PHY 분석에 앞서 ZCU104에서 확인하도록 지시했다. **현재 완료는 실제 CPU/DDR1 RTL simulation·host/HWH 검사·보드 실행 kit 준비이며, 실보드는 미실행이다.**

## ZCU104에서 먼저 확인할 범위

ZCU104는 PS측2GB/64bit DDR4와 별도 PL측 DDR4 SODIMM 연결을 가진다. 보드의 설치 구성은 별도 확인해야 한다. [AMD UG1267](https://docs.amd.com/v/u/en-US/ug1267-zcu104-eval-bd)

이번 첫 단계는 [E51 DDR1 top](ZCU104_DDR_BOARD_PREP.md)의 PS-DDR/HP0 경로를 사용한다:

```text
PS: private CMA 입력·flush·DDR_BASE 등록
           ↓
RV32 CPU: DDR 입력 read → opaque u32 변환 → 결과/epoch ACK write → DONE
           ↓
PS: STOP → AXI drain 확인 → invalidate → DDR 전체 비교 → DISARM → free
```

**하나의 PS DDRC/PHY를 통한 PS↔PL 논리 인계 시험**이다. 두 독립 PHY가 동일 DDR pin을 구동하는 물리 인계, DDR5/7Gbps SI, CK/training 전환, 실제 ASIC h는 확인할 수 없다. 선형 TP collective 전체나 실제 모델 연산도 이번 probe에 포함하지 않는다. 논리 전달·buffer lifetime을 먼저 검증하고 물리 PHY 인계는 자사 IP 자료와 별도 gate로 유지한다.

## 완료한 실행

| 대상 | 결과 | 범위 |
|---|---|---|
|실제 RV32+DDR1 RTL|정상15/잘못된 mailbox3 =18사례, payload17,112 u32,234,005 checks|Verilator+simulated DDR,PS write/flush는 준비된 DDR 내용으로 모델링|
|기존 E51 시험 재실행|414 checks,2,626 cycles|CPU/DM·AR/AW/W/B/R stall 중 STOP/drain/소유권 보호|
|Firmware 변이|XOR/ACK/OUT/STRIDE/BOUND 5/5 검출|checksum/epoch/전체 DDR guard/잘못된 길이 판정에서 functional FAIL|
|Host unittest|기존9+신규6 =15 tests 통과|payload/guard/epoch/길이/DONE/traffic/IMEM 결과 오류7모드, 입력·HWH gate|
|기존 host 결함 주입|5/5 및 SIGTERM handler 제거 검출|early free/flush/busy/주소절단/SRAM배치·cleanup, fake board|
|HWH 검사|로컬 구버전 `board.hwh` 거부|온칩 `chip_axi_wrap`, DDR1 wrapper 아님. hardware MMIO 없이 확인|

CPU read는 기존 `axi_ext_rd.n_bursts_o`에 계수되지 않는다. 이 CSR은 accelerator burst 경로의 카운터다. 최초 시험에서 CPU probe에 read-burst>0을 잘못 요구해 실패했고, source의 issue_cpu/issue_acc 경로를 확인해 시험·출력 명칭을 수정했다. CPU-only read counter0을 실패로 보지 않는다. 기존 RTL을 수정한 것은 아니다. [초기 실패 raw](experiments/raw/zcu104_mailbox_counter_prefx_e77.out)

정상 길이는1/7/64/512/5120 word, epoch는1/17/0xffffffff다. DDR2MiB 전체를 비교해 input·header·output·경계 밖 손상을 함께 검사한다. FW는 XOR/add/modulo32 데이터 전달 oracle이며 FP 수치 정책이 아니다. Host runner는 RUN 전에 적재한 firmware의 IMEM readback도 확인한다.

## 보드 실행 kit

`pynq/pack_zcu104_mailbox.py`가 runner·기존 DDR1 host lifecycle 코드·probe binary·README·manifest/SHA256SUMS를 독립 kit/zip으로 만든다. bit/hwh는 포함하지 않는다. 생성 kit는 scratch/deliverable이며 commit하지 않는다.

```sh
# 로컬 재생성: NEW_RTL_DIR와 NEW_KIT_DIR은 새 디렉터리
bash acc/tb_zcu_mailbox/run.sh NEW_RTL_DIR
python3 pynq/pack_zcu104_mailbox.py --firmware NEW_RTL_DIR/NORMAL.bin --out NEW_KIT_DIR
```

보드에 kit를 복사/압축해제한 뒤 **먼저 inventory만 실행**한다. 현재 이 작업에서 보드로 업로드하거나 접속한 것은 아니다.

```sh
sha256sum -c SHA256SUMS
python3 zcu104_mailbox.py inventory --out inventory_001
```

inventory는 device-tree model/compatible, FPGA manager 상태, PYNQ의 loaded-bit 이름·IP metadata를 수집한다. MMIO·CPU RUN·PL 재프로그래밍은 하지 않는다. `inventory_001/inventory.json`을 회신하면 다음 범위를 확정한다. 현재 host에서 실행한 inventory는 ZCU104가 아니라고 판정했다. 이를 실보드 결과로 세지 않는다.

후보 hwh는 보드 없이도 검사할 수 있다:

```sh
python3 zcu104_mailbox.py check-hwh --hwh /path/board_ddr.hwh --ip chip_ddr --out hwh_001
```

exit3은 DDR1 후보 module이 없거나 요청 instance가 맞지 않는다는 뜻이다. Module 이름 일치만으로 실제 fabric/DDR 연결을 증명하지 않으므로 이후 loaded overlay metadata와 hardware ABI를 추가 확인한다. 로컬에서 발견된 기존 온칩 `board.bit/board.hwh`를 DDR1 실행에 사용하지 않는다.

정확한 DDR1 overlay가 이미 로드돼 있고 다른 process/owner가 사용하지 않는 상태에서만:

```sh
sudo python3 zcu104_mailbox.py run --bit /path/board_ddr.bit --ip chip_ddr \
  --firmware mailbox_probe.bin --out mailbox_001
```

자동 programming은 하지 않는다. DDR1 ID/ABI·2MiB window/128KiB SRAM/16KiB IMEM/DM·low2GiB address를 확인한다. 알 수 없는 armed buffer는 건드리지 않는다. 이 probe는 해당 DDR1 design의 IMEM/local SRAM을 덮어쓰므로 모델 실행 전 원래 image를 재적재한다. DDR 데이터는 PYNQ로 할당한 private CMA buffer만 사용한다.

STOP/drain 실패 시 기존 host 코드가 allocation을 유지하며 cleanup을 재시도한다. SIGKILL·다른 process의 reset/reprogram·전원 단절에 대한 OS isolation은 구현하지 않았다. MMIO 자체가 멈추면 Python timeout으로 중단할 수 없다는 기존 제약도 유지한다.

출력 `logical_roundtrip_host_wall_ns`, `stop_drain_host_wall_ns`는 Python/MMIO/polling/cache·적재/검사 비용을 포함한다. stop 배열은 prepare/execute에서 관측한 구간이며 이후 close 비용과 구분된다. **물리 h 또는 hardware-only DDR latency/처리율로 사용하지 않는다.** `core_cycles`도 실제 clock 근거 없이 ns/us로 환산하지 않는다. 모든 결과의 `physical_h_measured`는 false다.

## 현재 실보드 실행 blocker

1. 현재 세션에 보드 SSH/PYNQ 접속 endpoint 또는 operator inventory 결과가 없다. 접속 경로/보드 직접 실행 방식을 질문했고 답변 대기다.
2. 로컬 release HWH는 온칩 구버전이며, matching DDR1 bit/hwh·최종 setup/hold report를 확보하지 못했다. 현재 보드에 무엇이 올라가 있는지는 미확인이다.
3. Windows 확인: free physical1,631,088KiB(약1.56GiB), free virtual1,603,372KiB, Vivado process0, AC/DC sleep timeout0. 과거 약13GB Vivado footprint보다 가용 RAM이 부족해 합성/route/bitstream 빌드를 시작하지 않았다. 다른 process 종료나 메모리/전원 설정 변경은 하지 않았다.

먼저 inventory로 실보드 구성을 확인한다. DDR1 overlay가 없다면 자원을 확보한 후 기존 DDR board flow로 합성/route·timing/DM 확인·bit/hwh 준비가 필요하다. 새 programming 전에는 기존 fabric이 안전하게 정지/격리됐는지도 확인해야 한다. 기존 board-debug worktree와 원래 충돌 checkout은 변경하지 않았다.

## 기록·판정

[run JSON](../prof/zcu104_mailbox_run.json), [요약 raw](experiments/raw/zcu104_mailbox_e77.out), [RTL raw](experiments/raw/zcu104_mailbox_rtl_e77.out), [host raw](experiments/raw/zcu104_mailbox_host_e77.out).

실제 소스16개 hash와 실행 전후 동일성을 확인했다. 신규 코드는 probe firmware/test/host kit이며 production RTL/firmware/FPGA top·DM은 변경하지 않았다. quick은 재실행하지 않았고 E73의 기존 production50/50 OK는 역사적 근거로만 유지한다. 보드 gate는 계속 미실행이며, 자사 PHY 지원·h 확정·GPU/R02·R1-C1/P5/V-G6 수치 작업을 완료했다고 판정하지 않는다.
