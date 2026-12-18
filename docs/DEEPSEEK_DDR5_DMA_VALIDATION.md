# 실제 R0 DMA ↔ DDR5 ↔ SRAM — E86

2026-12-16, 기준 `406251d`, 로컬 `feature/deepseek-ddr5-dma`.

**기존 R0 descriptor frontend·DMA transport와 실제 generic SRAM을 E85 DDR5 경로에 연결했다.**
C++는 초기 적재·descriptor 제출·독립 byte oracle·readback만 수행한다. 복사/GATHER/ZERO의 데이터 이동은 R0 RTL이 수행한다.
현재 범위는 A3 memory subsystem이며 CPU/DM/boot/FW가 구동한 chip 실행은 아직 아니다.

## 구성과 책임

```mermaid
flowchart TB
  HOST["시험 host: 초기 적재 / 결과 관측"] --> M["RTL master 선택 / burst route 고정"]
  CMD["192B descriptor / region config"] --> R0["기존 R0 frontend / CQ / epoch / AXI DMA"]
  R0 --> M
  M --> S["기존 native_weight_store\nAXI bridge + 4×8KiB/256B generic SRAM"]
  M --> D["E85 guard / AXI128 FIFO4 / DDR5 controller"]
  D --> P["E84 simulation PHY adapter / pin DRAM model"]
  S -. "독립 read-only array 관측" .-> HOST
  P -. "독립 read-only bank 관측" .-> HOST
```

| 항목 | 구현과 제한 |
|---|---|
| 새 공통 RTL | `acc/deepseek_mem/r0_ddr_sram_subsystem.sv`. 기존 R013개 RTL과 SRAM/bridge4개를 수정하지 않고 연결 |
| master 선택 | command handshake 후 DMA가 소유. CQ 수락 또는 reset epoch 변경을 기록하고 transport/fabric가 drain된 뒤 host에 반환. CQ 보류 중 host AW/AR/W READY는0 |
| router | 한 burst씩 AW/AR에서 target을 정하고 B 또는 마지막 R handshake까지 유지. W는 AW target이 정해진 뒤 전달. unknown target은 DDR guard가 DECERR 처리 |
| DDR | E85 그대로: ADDR64·AXI128, ID4 중 R0/host ID0 사용,4GiB부터128MiB, INCR1~16/SIZE0~4·자연 정렬 |
| SRAM | 16GiB부터 64KiB 간격의4개8KiB bank, offset0x50000의256B scale bank. 나머지 공간은 backing SRAM이 아니며 bridge가 DECERR 처리. READ_LATENCY3 |
| STOP 전달 | 새 연결부에서 SRAM stop/quiet를1cycle 등록. quiesce→응답→drain→quiesce의 조합 feedback을 제거. 기존에 제시한 DMA burst는 drain하며, 새 host admission은 stop 해제를 기다림 |
| 부팅 조건 | 현재 mem_ready는 subsystem admission gate이며 host SRAM 접근도 gate한다. DDR 준비 전 CPU boot-memory 접근 경로는 A4에서 분리/연결해야 함 |
| permit | 기존 SRAM bridge의 permit 입력을 사용. 시험은 정상 소유/거부/acceptance snapshot 변화를 주입. 실제 lease/consumer arbitration 전체를 연결한 증거는 아님 |

controller·DRAM 모델의 데이터 responder를 C++로 대체하지 않았다. SRAM array와 DRAM bank 관측 port는 read-only이며 기대값을 DUT에 쓰지 않는다.
초기 데이터도 host AXI로 적재한다. 실행 중 host 요청자와 DMA 요청자를 C++가 임의로 바꾸지 않는다.
일반 chip interconnect의 다중 outstanding·coherency·공정 SRAM macro/ECC를 검증한 결과는 아니다.

## 자극과 인수 기준

- 양방향 COPY: src/dst byte alignment0~15, 길이1/3/16/31/127/256/257/512. R0가256B service 단위와 자연 정렬 AXI beat로 분할한다.
- src/dst의4KiB 경계가 서로 다른 COPY, 마지막 DDR byte·SRAM bank 마지막 byte·scale256B.
- 실제 DDR의 index table을 읽는 GATHER. `-1,1,0,-1`로 COPY와 ZERO row를 실행하고 stride hole/sentinel 보존을 확인한다.
- FENCE는 CQ만 반환하고 memory burst 수를 늘리지 않아야 한다.
- frontend region은 통과하지만 DDR 물리 window 밖인 read의 DECERR, SRAM gap write의 DECERR, permit 거부의 SLVERR를 실제 endpoint에서 반환한다.
- 이미 accept한 SRAM burst 뒤 permit을 내린 경우 그 burst는 완료하고 다음 segment를 거부한다. CQ에는 successful prefix256B를 보고한다.
- 잘못된 GATHER index는 첫 destination write 전에 거부한다.
- AR이 ready를 기다리는 중 soft reset: epoch/ACK가 먼저 바뀌지 않고, 실제 DDR read를 drain한 뒤 epoch를 바꾼다. destination write는 없어야 한다.
- SRAM write accept 뒤 soft reset: native write/response가 진행되는 동안 ACK·epoch 재사용을 금지한다. 첫256B write를 끝내고 다음 segment는 발행하지 않는다.
- CQ는17cycle 보류하며16word payload·tag/epoch/status/bytes/detail을 보존하고 host/다음 command admission을 차단한다. 실제 host ARVALID를 보류 내내 유지하고 CQ 수락/오류 reset 뒤 자동 재개·readback을 확인한다.
- 모든 추적 SRAM/DRAM byte를 bus readback과 독립 array/bank 관측으로 비교한다. handshake 이후 descriptor를 poison해 snapshot 보존도 확인한다.

CSR test region에 일부 unmapped 공간을 의도적으로 포함해 frontend 권한 검사와 실제 backend 주소 검사를 각각 시험한다.
이 구성이 제품의 유효 메모리 범위를 의미하지 않는다.

## 실행/기록

```sh
python3 prof/deepseek_ddr5_run.py --work "$DDR5_WORK" --dma --mutations
```

매번 별도 run 폴더에서 generated RTL·Verilator binary·전체 log를 만든다. 변이는 컴파일 실패나 timeout으로 검출됐다고 세지 않는다.
raw/JSON의 모델 ERROR/WARN, 완료된 CQ·오류·reset·hardware endpoint burst 수와 직접 byte 비교를 함께 판정한다.
검증표/실험 기록/JSON의 최종 측정값이 현재 인수 결과다.

## 측정 결과

4 seed(1/7/23/101) 모두 exit0. 각 CQ271건 중 의도한 오류5건, reset7회(오류 복구5+비행 중 취소2), CQ 보류4607cycle.
각 host write196/read667건이며 read에는 CQ마다 대기·재개한 실제 host 요청271건이 포함된다.
독립 SRAM array/DRAM bank byte 비교는 각595968회, 합계2383872회이며 불일치0, DRAM 모델 ERROR/WARN0.
DMA endpoint에서 accept한 burst는 각 DDR read643/write631, SRAM read627/write638이다. 오류·취소 관련 요청도 포함하므로 처리량 수치가 아니다.

| 실제 RTL 결함 변이 | 검출된 의미 오류 |
|---|---|
| 주소32bit 축소 | CQ status/bytes 불일치 |
| DMA write strobe | DMA protocol fault |
| SRAM byte enable | readback 데이터 불일치 |
| CQ 보류 위반 | CQ hold/소유권 위반 |
| B error 무시 | CQ status/bytes 불일치 |
| 조기 epoch/ACK | drain 전 reset ACK |
| CQ 수락 전 소유권 반환 | CQ hold/소유권 위반 |
| DMA 주소 route 오선택 | CQ status/bytes 불일치 |

8종 모두 컴파일 후 실제 실행에서 exit1로 검출했다. timeout/컴파일 실패는 검출 근거로 사용하지 않았다.
공통 subsystem strict lint와 SYNTHESIS define lint는 exit0(`UNUSEDSIGNAL/PINCONNECTEMPTY` 제외). 전체 generated DDR backend는 `-Wno-fatal`이며 경고가 남아 있다.
공유 AXI 경로4seed 회귀도 통과했다(총 write528/read520, 의도한 오류124건 포함, 모델 byte580560비교).
원본 설치 source11개·실행 fixture/연결 source26개 hash를 확인했다. 추가 취득0, 누적12081477B.
기존 production 경로는 불변이며 새 quick 회귀는 실행하지 않았다. E82의50/50 OK는 과거 근거다.
결과는 `prof/deepseek_ddr5_dma_run.json`, 원시 기록은 `docs/experiments/raw/deepseek_ddr5_dma*_e86.out`에 보존한다.

## 남은 경계

다음은 **A4 CPU/DM·boot·MMIO/CSR·IRQ·FW 제출/완료 처리**다. 현재 descriptor/config·ready/permit은 시험 하네스 입력이다.
consumer/decoder는 이 시험에 없어 해당 quiet 입력은1로 두었다. 실제 lease/연산 연결은 후속이다.
bus_isolated ACK는 시험에서 강제로 만들지 않으며 정상 AXI 오류의 drain/reset까지만 검증한다. protocol fault의 물리 isolation 복구는 별도다.
DDR의 MR preset/stage7·training 생략은 유지한다. 논리 AXI drain과 실제 two-PHY pin quiescence·h를 동일시하지 않는다.
기존 production SoC/FW/DM/FPGA는 불변이며, ASIC PHY/CDC/합성·STA/PPA/실보드/전체 모델 실행은 미검증이다.
