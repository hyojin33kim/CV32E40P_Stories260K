# DDR5 AXI128·주소64 guard·backpressure — E85

후속: [E86 실제 R0 DMA·SRAM 연결 결과](DEEPSEEK_DDR5_DMA_VALIDATION.md). 아래 E85의 DMA 미연결 표시는 당시 범위다.

2026-12-16 정리/회귀 확인. 기준 `d6e041b`, 로컬 `feature/deepseek-ddr5-axi`.

**실제 DDR5 controller/model 경로에 AXI128 frontend와 주소64 guard를 연결하고 4seed·RTL 변이6종을 통과했다.**
AXI4 subset의 단위 통합 검증이다. DMA/SRAM 왕복·CPU/FW를 포함한 chip 실행, ASIC PHY/training은 아직 없다.
E83/84의 승인된 외부 패키지와 venv를 그대로 사용했다. 추가 다운로드0, 누적12,081,477B.

## 연결과 계약

```mermaid
flowchart LR
  T["C++ AXI master / 독립 byte oracle"] --> G["axi_ddr_guard RTL\n주소64 검사 / write preload16"]
  G --> A["LiteDRAM AXI128 frontend\nwrite/read FIFO 각4"]
  A --> C["native128→native64 변환 / crossbar / DDR5 controller"]
  C --> P["E84 simulation PHY adapter"]
  P --> D["pin DDR5 DRAM model"]
  D -. "read-only bank byte 관측" .-> T
```

| 항목 | 구현 범위 |
|---|---|
| 주소·용량 | 외부64bit byte address, fixture window `[0x0000000100000000, 0x0000000108000000)` =128MiB. 제품 주소맵/용량 채택은 아님 |
| AXI | data128, ID4, INCR1~16beat, SIZE0~4, 각 beat 자연 정렬. 한 번에 한 global burst, write 우선 admission |
| 주소 guard | 65bit로 `(LEN+1)<<SIZE`와 inclusive last byte를 계산. overflow·window 아래/위·extent 이탈을 **폭 축소 전에 DECERR** |
| protocol guard | 4KiB crossing·정렬 위반·SIZE>4·LEN>15·FIXED/WRAP·LOCK은 SLVERR. 범위 오류는 SIZE>4를 제외한 protocol 오류보다 우선 |
| write | 최대16beat를 먼저 저장해 WLAST와 WSTRB lane을 전부 검사한 뒤 backend AW/W 발행. AW-before-W, W-before-AW, 동시 제시 지원 |
| 잘못된 write | AWLEN을 기준으로 W를 소비하고 B 오류 반환. LEN255의256beat도 저장16beat 뒤 나머지를 버리며 drain. 오류 burst는 backend AW/W를 발행하지 않음 |
| read 오류 | backend AR 없이 원래 ID·LEN에 맞는 zero-data/error R burst 반환. 마지막 beat만 RLAST |
| ready | mem_ready는 새 AW/AR 및 주소 없는 W preload admission을 제어. 이미 접수한 거래의 중단/rollback 신호가 아님 |
| 응답 보류 | B를 register에 포착해 BREADY까지 유지. 정상 R은 frontend FIFO의 ready/valid를 보존. guard error R도 보류 중 불변 |

새 공통 RTL은 `acc/deepseek_mem/axi_ddr_guard.sv`다. write array는 reset하지 않고 valid/count만 reset한다.
기존 production CPU/FPU/DM/FPGA·가속기 경로는 수정하지 않았다. 새로운 guard는 별도 fixture에만 연결돼 있다.
고정 frontend는 본래 응답을 항상 OKAY로 보내고 native 주소 폭으로 줄이므로, guard가 주소/형식을 먼저 검사한다.
E84의 simulation PHY deskew/mask 보정은 그대로 사용하며 DRAM 배열 responder로 controller를 우회하지 않는다.

## 측정 결과

| seed | write/read 거래 | 오류 응답 거래 | 모델 저장 byte 비교 | B/R 보류 cycle | backend W stall | read 예약 peak | REF |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 132 /130 | 31 | 152,816 | 2,244 /21,741 | 10,264 | 4 | 65 |
| 7 | 132 /130 | 31 | 138,224 | 2,244 /20,363 | 8,459 | 4 | 61 |
| 23 | 132 /130 | 31 | 136,096 | 2,244 /19,998 | 8,176 | 4 | 60 |
| 101 | 132 /130 | 31 | 153,424 | 2,244 /21,746 | 10,353 | 4 | 65 |

합계 **write528/read520 거래**, 오류 응답124거래, 모델 저장 byte580,560회 비교.
모든 baseline exit0·모델 ERROR/WARN0·데이터 불일치0. 오류 응답 거래 수는 의도한 negative case이며 실패 수가 아니다.
각 run의 upstream AW/AR/W stall은8/89/8cycle이었다. AR을 AW와 함께 제시해 우선순위와 보류를 확인했다.
FIFO4에16beat burst를 보내고 read 반환을 장시간 보류해 read 예약 수가4를 넘지 않고 끝에0으로 drain되는 것을 검사했다.
backend WVALID 중 WREADY가 낮을 때 data/strb/last가 유지되는지도 독립 monitor로 검사했다.

시험 범위:

- burst1/2/4/8/16, 모든32bank, 높은 row, seeded32개 영역, 마지막256B와 마지막1byte.
- SIZE0~4의 좁은 INCR와 byte mask. AXI read는 해당 beat의 유효 byte lane만 비교하고, 저장 상태는 모든 추적 byte를 직접 비교한다.
- W-before-AW/AW-before-W, WVALID 간격, R/B 보류, handshake 후 주소·ID 입력 변경에 대한 snapshot 보존.
- 4GB 정상 주소와 하위32bit가 같은0/8GB 주소 거부, window 하단/상단·extent 이탈, 64bit overflow.
- 4KiB crossing, misalignment, oversize/overlength, FIXED/WRAP/LOCK, early/missing WLAST, 허용 lane 밖 WSTRB.
- rejected write/read의 backend AW/W/AR handshake 증가0 및 기존 모델 저장값 불변.

## 검출력과 회귀

| 실제 RTL 변이 | 관측한 실패 |
|---|---|
| 주소 검사만32bit로 축소 | low alias 요청의 잘못된 B 응답 검출 |
| BREADY 없이 B state 종료 | `BVALID withdrawn` |
| downstream RREADY를 항상1로 강제 | `RVALID withdrawn` |
| WREADY 없이 write index 진행 | `backend W held changed` |
| WLAST 검사 제거 | 잘못된 burst가 OKAY를 반환해 B response 검사 실패 |
| WSTRB lane 검사 제거 | 잘못된 strobe가 OKAY를 반환해 B response 검사 실패 |

6개 모두 생성/컴파일 후 **실제 response/property 실패·exit1**을 확인했다. compile error/timeout/Finish를 검출로 세지 않는다.
guard 단독 `-Wall` strict lint와 `-DSYNTHESIS` elaboration lint도 exit0이다. 합성/STA 실행은 아니다.
전체 Migen backend는 기존 width/comb/multi-driver warning 때문에 `-Wno-fatal`을 사용하므로 전체 strict lint 통과로 확대하지 않는다.
공유 generator 변경에 대한 native64 회귀도4seed 각1703write/read/model-check 불일치0·모델 ERROR/WARN0·exit0이었다.
production quick은 이번에 재실행하지 않았다. production 코드가 불변이고 E82의50/50·exit0·cycle delta0 기록은 별도 과거 근거다.

결과: [AXI/native 회귀 JSON](../prof/deepseek_ddr5_axi_run.json).
원본11개 및 자체7개 hash와 archive/wheel15개 digest를 확인했고, suite 종료 후 소스 불변도 확인했다.
AXI suite는12-15에 실행했고12-16에 같은 source hash를 확인하고 native 회귀/문서를 정리했다.

```sh
python3 prof/deepseek_ddr5_run.py --work "$DDR5_WORK" --axi --mutations
```

## 다음 통합과 제한

**다음은 A3: 실제 DMA→DDR5→SRAM 왕복이다.** 현재 C++는 AXI 요청자이며 R0 DMA/CPU/FW가 이 fixture를 구동한 증거는 아직 없다.
이번 ready는 시험 하네스가 구동한다. 실제 chip의 init/owner/STOP/drain·오류 복구 상태와 연결해야 한다.
전체 init/MRW/ZQ/training은 E84와 같이 생략했다. independent vendor timing model·ASIC PHY/PVT·CDC·합성·면적·120MHz timing·FPGA 실행도 미검증이다.
한 burst 전체가 유효한지 검사한 뒤 발행하지만, 발행 도중 hard reset의 write rollback이나 B 응답만으로 pin quiescence를 보장하지 않는다.
read/write 여러 burst의 동시 outstanding·reordering·cache coherency·FIXED/WRAP 지원·제품 throughput은 이번 계약에 포함하지 않는다.
