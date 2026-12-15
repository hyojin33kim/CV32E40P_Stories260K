# DeepSeek DDRC/PHY — 로드맵 4번 착수 조건

> **후속 소유자 결정(2026-12-15):** [DDR5 chip-level simulation 우선·DDR4 FPGA 검증](DEEPSEEK_DDR_VALIDATION_STRATEGY.md).
> 아래 자사 IP 자료 요구와 Q01~Q09는 물리 sharing/최종 binding gate로 유지한다.
> 공개 DDR5 controller/model을 통한 chip 기능 통합의 선행 중단 조건으로 쓰지 않는다.

2026-12-15. 3번 SRAM foundation 다음에 필요한 실제 자료와 판단 범위를 정리한다.
E75의 공유 DDR 입력과 별도 로컬 E76(`9064b71`)의 자사 IP 자료 요청을 재확인했다.
**실제 자사 IP RTL/top·버전·file list·DRAM/CK 자료는 이번 작업에서 확보하지 못했다.**
현재 worktree의 DDR 관련 파일은 accelerator AXI master/board wrapper·FPGA PS 연결·simulation model이다.
파일명 검색에서 자사 DDRC/PHY 구현을 찾지 못했지만, 다른 위치에 IP가 없다는 증거로 해석하지 않는다.

## 1. 유지하는 소유자 입력

- 타일 좌/우 각각 DDR2개 pair 공유, 동일 DDR에 두 타일의 DDRC/PHY가 물리 연결되는 구상.
- 별도 payload link 없이 공유 DDR write→ownership handoff→peer read로 linear reduce/broadcast.
- 동시 소유2개는 실제 DDRC/PHY 접속 개수·pin 수·AXI master 개수와 다른 수치다.
- DDR5 x64/7Gbps, DDRC당16/32GB는 검토 입력이며 실제 IP 구성의 지원 증거가 아니다.
- chain N tile이면 physical DDR2(N−1)개. 칩당 tile 수와 정확한 좌우 binding 도식은 검토 중이다.

## 2. 필요한 입력 자료

| 우선순위 | 필요한 자료 | 이를 받아 확인할 것 |
|---|---|---|
| 1 | 자사 DDRC·PHY top/module명, 버전/tag, RTL/file list·include·define·parameter | 실제 지원 interface/구동 enable·drain/context 관찰점 |
| 1 | DDR 두 PHY 연결 block/pin diagram, CK/reset/OE/ODT 제어 경로 | 누가 무엇을 구동하는지, release 증거·break-before-make |
| 1 | 대상 DRAM part/rank·공정·package·PCB/채널 조건 | 비소유 PHY 부하·종단·SI/타이밍 지원 범위 |
| 2 | 초기화/training/retention·MR/ODT·tracking/refresh 문서/sequence | 재개 시 데이터 보존·공유/로컬 context 경계 |
| 2 | 기존 testbench·timing constraints·동작 로그 | 실제 재현 가능한 동작·PVT/오류·양방향 h 측정 |

사용자에게 로컬 경로를 비동기로 요청한 상태다. 담당자 연락/전송, 새 다운로드·유료 IP·설치는 수행하지 않는다.

## 3. 자료를 받으면 닫을 gate

| ID | 확인 항목 | 필요한 근거 | 현재 |
|---|---|---|---|
| Q01 | topology·7Gbps two-PHY 공유 | 실제 구성의 SI/종단/지원 범위 | 미확인 |
| Q02 | CA/CS/CK/DQ/DQS/reset pin release | pin별 OE/ODT/격리·old-off/new-on 완료 시점 | 미확인 |
| Q03 | clock/reset | CK 소유자·위상/stop-restart·peer reset이 DRAM을 재초기화하지 않는 조건 | 미확인 |
| Q04 | drain/park | DFI/PHY/DRAM까지 완료, write recovery·bank/timing 일치 | 미확인 |
| Q05 | refresh | handoff/fault 중 주체·deadline·온도/tracking 개입 | 미확인 |
| Q06 | context | local delay/Vref/equalizer와 공유 MR/ODT의 호환/복원 | 미확인 |
| Q07 | data preservation | Weight/KV/mailbox 보존, training scratch 범위·반복 인계 | 미확인 |
| Q08 | fault | 상대 reset/power-loss·stale ACK/timeout에서 구동 격리 보증 | 미확인 |
| Q09 | handoff latency | pair 두 DDR 모두 peer-ready가 되는 양방향 최소/최대와 측정 조건 | 미확인 |

우선 Q01/Q02/Q03/Q06/Q07이 성립해야 정상상태 공유 구조를 채택할 수 있다.
DFI 호환·AXI B·queue empty·FPGA PS DDR 성공만으로 두 PHY의 공유를 증명하지 않는다.
timeout은 release/isolation 증거가 아니다. data를 파괴하는 cold init은 steady-state TP handoff로 채택할 수 없다.

## 4. 물리 sharing 검토 순서와 기능 통합의 분리

자사 IP 자료 없이 가능한 budget 검토는 [3번의 handoff 민감도](DEEPSEEK_SRAM_FOUNDATION.md)에 반영했다.
선택 역할446960B에서 중복 TP 예약을 교체해40개 사례를 계산했다. h100µs/소비율89.6GB/s라는 조건에서는
named 역할18469360B가 되어16MB/MiB를 초과한다. 이것은 실제 h나32MB 제품안의 적합성을 입증하지 않는다.
물리 지원 여부와 더불어 실제 handoff min/max를 받아야 용량을 좁힐 수 있다.

1. 제공 file list를 로컬에서 snapshot/hash하고 module/parameter/clock/reset/pin 제어를 추적한다.
2. RTL 명시, 문서 규약, 조건부 추론, 미확인을 구분하여 Q01~Q09 근거를 채운다.
3. 지원이 확인된 sequence로 pair 양방향 drain→park→release→guard→context→resume test를 구성한다.
4. 비파괴 데이터 보존·refresh·fault recovery와 pin-safe ACK를 확인하고 실제 h min/max를 측정한다.
5. 그 결과로 실제 ASIC PHY binding/clock/reset 및 ownership 물리 ACK를 최종 연결·검증한다.

지금 완료한 것은 자료 요구·확인 절차와 중단 조건 정리다. 실제 h min/max는 unknown이며 0으로 채우지 않는다.
실 자사 IP의 물리 지원을 판단하려면 자료가 필요하다. 공개 DDR5 controller/model의 기능 검증은 별도로 진행한다.
자료 없이 dummy PHY ACK를 넣어 전체 chip 기능이 검증됐다고 선언하지 않는다.

5~10번은 미완료다. SRAM backend 단위 검증·수치 후보·260K FPGA 동작을 DeepSeek 전체 chip/ASIC signoff 증거로 사용하지 않는다.
