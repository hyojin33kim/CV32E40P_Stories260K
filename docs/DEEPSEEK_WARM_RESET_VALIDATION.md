# DMA 비행 중 DM/global warm reset — E88

기준 `f48552c`(E87), `feature/deepseek-warm-reset`. 실제 CPU/DM/FW와 E86 R0·SRAM, E85 DDR5 controller/SimPHY/pin model 경로를 유지하고 warm reset의 소유권을 공통 top에 추가한다.

## 확정한 reset 계약

| 구분 | 동작과 보장 범위 |
|---|---|
| DM `ndmreset` | 실제 JTAG/DMI의 DMCONTROL bit1 요청. Debug Module/JTAG는 살아 있고 CPU를 정지한다. 공통 warm sequencer가 drain·epoch·제어부 flush를 완료하기 전 CPU를 재개하지 않는다 |
| `warm_reset_req_i` | 공통 top과 같은 clock domain의 동기식 global warm reset 요청. 짧은 pulse도 보관한다. 비동기 외부 pin은 별도 synchronization/reset-tree 설계가 필요하다 |
| cold `rst_ni` | 전원/외부 격리 reset 경계. 이 신호는 거래를 즉시 초기화하므로 bus/DDR의 격리·함께 초기화가 선행 조건이다. 살아 있는 DDR에 cold reset을 비행 중 강제한 결과를 warm 복구 증거로 세지 않는다 |
| 메모리 보존 | warm reset은 controller/PHY/DRAM/SRAM array를 초기화하지 않는다. 수락된 write는 drain하며 rollback하지 않는다. 취소된 descriptor 전체의 원자성/재시도 중복 방지는 FW 책임이다 |
| fault/미응답 | protocol/fabric/SRAM fault, epoch 고갈, quiet 불충족은 ACK와 CPU 재개를 금지한다. timeout으로 성공 ACK를 만들거나 bus isolation ACK를 시험에서 위조하지 않는다. clock/DDR 자체가 사라졌을 때의 강제 격리 복구는 후속이다 |

`r0_warm_reset.sv`의 순서는 `RUN → REQUEST → DRAIN → FLUSH → WAIT_RELEASE → RESUME → RUN`이다.

1. 요청과 동시에 CPU reset을 assert하고 새 descriptor·region commit·CQ consume을 차단한다.
2. CPU aperture AXI FSM은 reset하지 않는다. 이미 제시한 AW/AR과 수락된 write의 W/B, read의 R를 끝까지 회수한다. 연결부의 address/data/strobe는 유지한다.
3. 기존 R0 soft reset을 요청한다. 진행 중인 R0 서비스는 기존 drain 계약대로 중단하며 CQ·last_tag를 폐기하고 epoch를 증가시킨다.
4. epoch 변경, R0/fabric/SRAM/CPU bridge quiet, DMA 소유권 반환, fault 없음이 모두 확인돼야 flush한다.
5. descriptor/CSR/응답 staging·IRQ enable·FW 완료 표시를 지운다. boot/data memory는 유지한다. retained warm count와 DM/global cause는 CPU가 CSR로 읽는다.
6. ACK 뒤에도 요청이 유지되면 CPU를 reset 상태로 둔다. 두 요청은 coalesce하며 count/epoch를 반복 증가시키지 않는다. 요청 해제 후 재부팅한다. ACK 이후 fault가 생겨도 ACK를 내리고 CPU reset을 유지한다.

기존 DM OBI wrapper 내부의 ndmreset ACK feedback은 hart reset 요청의 기존 처리다. system bus drain 완료는 새 `warm_reset_ack_o`로만 판단하며 DMSTATUS/havereset을 drain ACK로 대체하지 않는다.

CPU flush count/cause CSR은 `0x30010010/14`, cause bit0=DM/bit1=global이다. FW의 R0 soft reset은 이 warm count를 증가시키지 않는다. 새 epoch의 첫 descriptor tag는1이다.

## 연결 변경

- `r0_cpu_control.sv`: CPU reset과 bridge/control reset을 분리. CPU만 즉시 정지하고 bridge는 live 상태로 drain. sequencer의 안전한 flush pulse에서 제어 state를 지움. ndmreset을 공통 top으로 출력한다.
- `r0_cpu_memory_subsystem.sv`: warm sequencer와 control/R0 soft reset mux, 새 명령/설정/CQ gate. 기존 R0/AXI guard/SRAM/DDR controller RTL은 변경하지 않는다.
- 시험 wrapper의 `allow_b/allow_r`는 실제 DDR endpoint와 fabric 사이의 투명 ready/valid gate다. controller를 우회하는 data responder나 주입 B/R 데이터가 아니다. 실제 endpoint 응답을 보관한 채 backpressure만 준다.

## 시험 내용

| 시나리오 | reset 시 남아 있는 의무 / 확인 |
|---|---|
| baseline | reset 없이 실제 FW512B 왕복·오류 복구 |
| idle | memory-ready0 boot 중 global reset, FW 재부팅 |
| pending descriptor | staging VALID가 있고 아직 수락되지 않은 명령 취소 |
| DMA AR 대기 | VALID를 유지한 채 admission ready0, 복구 ACK를 먼저 내지 않음 |
| DMA R 보류 | 실제 controller read 응답을 보류, R drain 후 ACK |
| SRAM write | 첫256B burst AW 수락 뒤 reset. 첫256B는 완료하고 다음256B sentinel 보존 |
| DDR write B 보류 | 실제 첫256B write의 B를 보류. B 회수 전 ACK 금지, 다음256B 보존 |
| CQ 보류 | 이전 CQ/IRQ 폐기, 재부팅 뒤 이전 응답을 다시 사용하지 않음 |
| CPU AW 대기 | CPU reset 중에도 미수락 AW/payload 유지. drain 뒤 해당 word 저장 확인 |
| CPU B 보류 | CPU reset 뒤 실제 write B 회수, 연결부를 조기 초기화하지 않음 |
| CPU AR 대기 | DMA가 끝난 뒤 CPU read 의무도 epoch 변경과 별개로 drain |
| 실제 DM reset | 실제 JTAG DMCONTROL.ndmreset을 read 응답 보류 중 assert/deassert. count/cause·DM 생존 및 reboot 확인 |
| DM/global 겹침 | 두 요청이 겹치면 cause3, reset count/epoch는1회 |
| pulse | 요청 pulse가 사라져도 drain·epoch·flush까지 유지 |

모든 warm case는 ACK 전후 CPU hold·CQ/IRQ 제거·descriptor staging0·정확한 epoch/count·실제 저장체 prefix를 확인한 뒤 FW를 다시 실행한다. FW가 적재/descriptor/CQ/IRQ/오류복구를 수행하며 C++는 reset/JTAG 요청·backpressure와 관측을 담당한다. 각 case 이후 실제 JTAG halt/DPC abstract read/resume도 확인한다.

단독 제어부는 각 quiet 미충족·DMA 소유권·epoch 미변경·fault3종·epoch 고갈, 요청 pulse/ready 대기·겹친 cause, ACK 이후 fault 재발을 별도로 확인한다. 조기 flush 변이가 의미 assertion으로 실패해야 한다.

```sh
python3 prof/deepseek_ddr5_reset_run.py --work "$DDR5_WORK" --mutations
python3 prof/deepseek_ddr5_cpu_run.py --work "$DDR5_WORK"
```

외부 고정 source/venv를 재사용하고 network 다운로드는 추가하지 않는다. 매번 새 timestamp run 폴더를 사용한다. reset runner는 이전 last 결과를 제거한 뒤 실행하며 runner PID를 기록한다. 컴파일 실패·tool timeout은 변이 검출 근거가 아니다.

## 미검증 경계

- DDR training/PHY 초기화는 여전히 하네스가 CPU 실행 전에 수행한다. 이 시험은 FW training driver가 아니다.
- 실제 lease/decoder/consumer·R1/attention·scheduler·전체 모델은 연결하지 않았다. 이들을 추가하면 outstanding/quiet를 warm reset 합의에 포함해야 하며 현재 consumer/decoder quiet1 가정을 유지할 수 없다.
- DDR/SRAM array의 byte 가시성과 AXI drain을 two-PHY의 전기적 pin quiet·clock/refresh 공유·최소 h와 동일시하지 않는다.
- 비동기 reset assertion/release·reset tree/CDC/RDC·전압/전원 차단·SRAM macro/ECC·ASIC PHY·합성/STA/PPA·FPGA 실보드는 미검증이다.
- CPU aperture는 E87의 aligned LW/SW 범위다. DDR ready/permit은 시험 환경 입력이며 현재 무응답을 감지해 자동 isolation으로 전환하는 회로는 없다. FW soft reset과 warm 요청이 겹치는 경계·RESUME 중 새 요청의 재진입은 이번14case 범위 밖이다.
- cold reset 뒤 epoch가 초기값1로 돌아가는 것은 외부 bus 격리가 보장된 경우에만 허용한다. warm 중에는 epoch를 초기값으로 되돌리지 않는다.
- 기존 production RTL/FW/DM/FPGA는 불변이며 새 production quick 실행과 구분한다. E82의50/50 OK는 과거 근거다.

## 최종 측정 결과

4seed×14case=56실행·warmreset52회·저장byte71456비교·ACKproperty2848회·모델ERROR/WARN0·제어부unit90조건·실RTL변이4/4+unit조기flush변이검출·E87CPU4seed회귀통과.

| Seed | Case | Warm reset | 저장 byte 비교 | ACK property 비교 |
|---|---:|---:|---:|---:|
| 1 | 14 | 13 | 17864 | 712 |
| 7 | 14 | 13 | 17864 | 712 |
| 23 | 14 | 13 | 17864 | 712 |
| 101 | 14 | 13 | 17864 | 712 |

수락된 write의256B prefix와 다음256B sentinel, 미수락/취소 read의 destination 보존, 기존 CQ 폐기 및 reboot 후 FW 완료를 확인했다. 전체 direct byte 비교는 반복 관측을 포함한 횟수다. 설치 주요 source11개·실행 소스191개 hash, 15개 archive/wheel digest를 확인했다. 신규 취득0·누적12081477B.

reset 제어부 단독 strict `-Wall` lint exit0. 전체 controller/core/DM build는 `-Wno-fatal`이며 경고가 남아 있다. ASIC 합성/STA 결과가 아니다.
4개 RTL 변이(조기flush·pulse 요청 유실·CPU bridge 즉시reset·flush 생략)는 모두 컴파일 후 실제 protocol/property 실패 exit1로 검출했다. timeout/compile 실패를 검출로 세지 않았다. ACK 뒤 fault의 재개 금지는 단독 unit 근거이며 실제 bus fault isolation 복구 검증이 아니다.

bridge quiet 검사만 삭제한 초기 변이는 fabric quiet가 같은 pending 거래를 막아 baseline처럼 통과했다. 실제 결함 검출 실적으로 세지 않고 pulse 요청 유실 변이로 교체했다.

하네스 첫 반복 실행은14개 case 논리 통과 뒤 static DUT/context 종료 순서 오류로 abort했다. 성공으로 세지 않고 model/context의 명시적 수명과 threads1로 수정한 뒤 최종4seed를 exit0로 완료했다.

결과: `prof/deepseek_ddr5_reset_run.json`, raw: `docs/experiments/raw/deepseek_reset*_e88.out`. E87 CPU 회귀4seed도 동일 소스 hash로 통과했다. production quick의 새 실행은 아니다.

다음: 공통 memory top에 실제 lease/decoder/consumer를 연결하고 R1/attention 수치 경로를 단계별로 검증한다. cold isolation·clock loss·training·ASIC 물리 검증은 별도 gate로 유지한다.
