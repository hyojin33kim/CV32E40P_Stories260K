# DDR5 native64 기능 검증 — E84

후속 E85: [AXI128/주소64guard·backpressure 결과](DEEPSEEK_DDR5_AXI_VALIDATION.md). 아래 AXI 미실행 표기는 E84 당시 상태다.

기준 `26e47b9`, `feature/deepseek-ddr5-smoke`. E83의 readback 불일치와 tINIT2 오류를 후속 추적했다.
기존 controller와 pin DRAM model은 유지하고 **simulation PHY adapter의 정렬·reset 시작 순서·mask 운반을 보정**했다.
이 결과는 native64 경로의 기능 시험이며 ASIC PHY나 chip 전체의 검증이 아니다.

## E83 실패에서 분리한 원인

| 관측 | 적용한 변경 | 검증 경계 |
|---|---|---|
| 입력 `0123456789abcdef`가 모델에는 `23456789abcdef00`으로 저장되고 native에는 `0023456789abcdef` 반환 | 송신/수신 직렬 경로에 각각 1 UI deskew. DQ와 DM 및 OE를 함께 지연. write coarse19·DQS increment1·read22 | simulation PHY의 명시적 deskew이며 실제 PHY training 결과가 아님. 기대값·DRAM CL22/CWL20·controller 명령은 변경하지 않음 |
| reset 시 초기 all-ones serializer word가 FIFO 안정화 전 RESET_n pulse를 만듦 | PHY reset 출력은 chip reset 및 warmup 동안 low로 유지. FIFO 안정 후 gate 해제. 실제 DFII injector로 CS low→RESET_n high→CS 해제→hardware 제어 | tINIT2/RESET·CS 시작 순서만 시험. MR preset/stage7·CSCA/MRW/ZQ/data training 생략은 유지 |
| mask0에서도 새 word 전체가 저장됨. native→DFI mask는 ff이나 DMI는 1 | simulation-PHY `BasePHYDMPath`의 FIFO read-enable 누락을 DQ path와 같은 지연 index에 연결 | 상용/ASIC controller의 masked-write signoff가 아님 |
| x8의 phase당 mask2bit가 nibble 중간 인터페이스에서 1bit로 잘림 | x8 fixture에서 `BasePHYDQPhyOutput` mask를2bit로 보존 | x4·다중 rank/channel·다른 PHY에 일반화하지 않음 |

원본 패키지 파일은 수정하지 않았다. 고정 소스에 대한 좁은 보정은
`prof/deepseek_ddr5_compat.py`, 직렬/reset adapter는 `prof/deepseek_ddr5_sim_phy.py`에 있다.
보정은 실제 생성 RTL의 PHY data/mask 경로를 바꾼다. C++는 stimulus와 독립 byte oracle만 맡는다.
DRAM model의 저장 배열에는 독립 read-only 관측 port만 추가했고 값은 쓰지 않는다.
model ERROR/WARN/Finish 판정을 유지했다. 로그 level INFO는 DEBUG만 줄이고 오류 검사는 유지한다.

## 시험 구성

- E83과 같은 revision 3개·wheel 12개를 재사용한다. 추가 다운로드 없음, 누적12,081,477B.
- x8, 1 rank/channel, native64, 32bank×4096row×1024column =128MiB fixture.
- Migen generator→Verilog→기존 Verilator5.038, 실제 controller→DFII→simulation PHY→pin DRAM model.
- 주소 집합: 연속 word, 모든 bank, column 끝, row 전환, 높은 row, 마지막 두 유효 word 및48개 seeded 주소.
- 모든 주소에 full write 후 mask `00,01,02,04,08,10,20,40,80,55,aa,ff`로 갱신한다.
- 각 단계마다 원래 주소 mapping으로 모든 bank의 모델 저장 byte를 직접 읽어 비교하고, 별도로 controller를 통한 readback을 비교한다. 동일 read/write 경로의 오류 상쇄를 방지한다.
- refresh를 켜고 실제 REF 로그가 적어도 한 번 있어야 통과한다. 모델이 구현한 bank 상태·command 검사에서 ERROR/WARN가 없어야 한다.
- seed1/7/23/101. baseline이 통과한 경우에만 RTL 결함 주입4종을 생성·컴파일·실행한다.

## 결함 주입

최종 baseline4개(seed1/7/23/101) 모두 exit0. 각131주소·1703write·1703read·1703모델 저장값 비교,
합계 write/read/저장값 비교 각각6812건 불일치0이다. 각 run의 refresh101회, 모델 ERROR/WARN0.

| 변이 | 바뀌는 RTL 기능 | 요구하는 검출 |
|---|---|---|
| `tx_no_ui` | 송신 직렬 1 UI 지연 제거 | 완료된 숫자 비교3406건 실패·exit1 |
| `rx_no_ui` | 수신 직렬 1 UI 지연 제거 | 모델 저장값은 일치, native read1703건 실패·exit1 |
| `mask_no_fifo_read` | mask FIFO read-enable 보정 제거 | 부분 쓰기의 모델 저장/read2882건 실패·exit1 |
| `mask_narrow` | x8 mask를 원래 1bit 중간 폭으로 축소 | 부분 쓰기의 모델 저장/read2882건 실패·exit1 |

컴파일 오류·timeout·Finish만 발생한 경우는 위 변이 검출로 세지 않는다. 모든 변이는 완료된 `COUNTS failures>0`과 exit1이 필요하다.
측정 최종값은 [결과 JSON](../prof/deepseek_ddr5_run.json)과 E84 raw를 기준으로 한다.
변이4종도 모델 command ERROR/WARN는0이었다. 이 모델의 command 로그만으로 데이터/mask 정합성을 대신할 수 없다.
archive/wheel15개와 설치 원본7개·자체 fixture5개 hash를 확인했고 suite 종료 시 자체 소스 불변도 확인했다.
기존 production RTL/FW/DM/FPGA는 바꾸지 않았다. 새 production quick은 실행하지 않았으며 E82의50/50 근거와 구분한다.

## 남은 A2/A3 경계

| 항목 | 현재 의미/다음 행동 |
|---|---|
| native protocol | crossbar는 RREADY로 DFI read 반환을 멈추지 않고 WDATA_VALID도 소비 조건으로 쓰지 않는다. TB는 scheduled write data를 제때 공급하고 read를 항상 수락한다. 일반 ready/valid AXI slave로 볼 수 없음 |
| 주소 경계 | 마지막 유효 word 접근과 high-row/bank alias를 시험. native port 바깥의64bit 주소 overflow/범위 밖 DECERR는 아직 없음 |
| AXI128 memory service | read FIFO·write preload·burst/byte lane·주소64 범위 guard·backpressure·오류 응답을 실제 RTL로 연결/검증해야 함 |
| STOP/drain·CPU/FW | native 단위시험 범위 밖. A3 DMA→SRAM, A4 CPU/DM/boot/CSR/IRQ로 진행해야 chip-level 증거가 됨 |
| 초기화/timing | MR preset·stage7 유지, 전체 training/JEDEC timing checker/vendor 모델 대조 미완료 |
| ASIC 적합성 | PHY/IO/PLL/CDC/STA/DFT·공정 macro·pin sharing/h는 별도. -Wno-fatal compiler warnings가 있어 strict lint/합성 통과가 아님 |

재현(기존 승인된 외부 작업 폴더 사용):

```sh
python3 prof/deepseek_ddr5_run.py --work "$DDR5_WORK" --mutations
```

매번 새 run 폴더를 만들고 원본 archive/wheel15개, 설치 소스 및 자체 fixture hash를 확인한다.
suite 도중 자체 source가 바뀌면 결과를 거부한다. 실제 native payload가 통과해도 chip 전체 완료로 표시하지 않는다.
