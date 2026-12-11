# DeepSeek native weight bank 계약 — E68 / V-DP36

결론: 첫 연결안은 **4개 weight bank + scale bank의 tile 단위 독점**이다.
DMA·FP4 decoder·matrix consumer를 직렬화하고, native write 응답이 끝나기 전에는 AXI B 성공이나 READY를 내지 않는다.
이 문서는 제안 명세와 Python event model 검증이다. 연결 RTL, SRAM macro, SoC 주소 변환, CDC, 합성·성능 결과는 없다.
260K 보드의 SRAM 불일치 원인을 재현하거나 해결한 결과도 아니다.

기준 main `cb9bb38`, E61 [사전배치 계약](DEEPSEEK_PREPACKED_WEIGHT_CONTRACT.md),
E50 [AXI transport](DEEPSEEK_AXI_TRANSPORT.md), E58 [형식 mapping](DEEPSEEK_MATRIX_FORMAT_MAPPING.md)을 사용한다.
DeepSeek의 E8M0 scale과 FP4 행별 scale을 유지한다. Qwen의 별도 scale 실험은 적용하지 않는다.

## 주소와 포트

주소는 64bit **논리 byte 주소**다. 아래 16 GiB 영역을 RV32 CPU 물리 주소로 확정한 것이 아니다.
CPU 제어 레지스터, 실제 SoC fabric translation·alias·cache 속성은 후속 설계 대상이다.

| Endpoint | 논리 base | 유효 크기 | native 포트 |
|---|---:|---:|---|
| weight0 | `0x400000000` | 8192 B | 32bit 단일 포트 |
| weight1 | `0x400010000` | 8192 B | 32bit 단일 포트 |
| weight2 | `0x400020000` | 8192 B | 32bit 단일 포트 |
| weight3 | `0x400030000` | 8192 B | 32bit 단일 포트 |
| weight scale | `0x400050000` | 256 B | 32bit 단일 포트 |

각 base 사이의 hole은 미구현 주소다. 512 KiB 전체를 RAM으로 decode하지 않는다.
한 burst의 전체 extent를 먼저 검사하고, 유효 endpoint 밖이면 native 접근 없이 DECERR로 drain한다.
하위 32bit 절단, window wrap, cross-window 접근을 허용하지 않는다.

제안 포트 신호와 handshake는 다음과 같다. 이름은 구현 ABI가 아니다.

| 경계 | 신호/폭 | 계약 |
|---|---|---|
| R0→bridge | AW/AR addr64, len8, size3, ID4; W data128, strb16, last; B/R resp2 | E50 subset: ID0, INCR, 자연정렬 SIZE0..4, 1..16 beats, 4KiB 경계 준수 |
| bridge→SRAM ×5 | req_valid/ready, word_addr11(weight)/6(scale), write, wdata32, be4 | req가 handshake될 때만 1회 issue; 주소는 byte offset/4 |
| SRAM→bridge ×5 | rsp_valid/ready, rdata32, error | write 응답은 해당 BE의 commit 이후; 응답은 ready까지 유지 |
| 제어 | tile lease generation32, epoch32, CQ sequence, format/scale metadata | tile 시작에 snapshot; 계획된 COPY 전체 성공 및 bridge quiet 후 publish |
| 정지 | stop, master/decoder/consumer quiet, live AR/AW/W VALID, isolation request | 통합 ACK는 모든 의무가 소멸한 뒤; timeout은 해제 조건 아님 |

첫 모델은 한 AXI transaction, 한 W beat, 한 native word만 outstanding이다.
5개 SRAM 요청 중 하나만 진행하므로 bridge의 병렬 처리율은 주장하지 않는다.
consumer의 4-bank 병렬 읽기는 별도 연산 포트 설계 대상이다.
AXI AW를 먼저 수락하고 해당 W를 받으며 W가 오기 전에는 SRAM에 쓰지 않는다.
송신자의 WVALID는 WREADY와 독립이어야 하고, AWREADY를 WVALID에 의존시키지 않는다.
SIZE0/1은 native BE로 쓰며 read-modify-write를 하지 않는다. SIZE3/4는 2/4개 native word로 분해한다.
R의 요청 byte lane만 유효하다. 그 밖의 lane 값은 비교 대상이 아니다.

## 소유권·완료·오류

`FREE → LOADING(DMA) → [DECODE_WAIT → DECODING] → READY → RUNNING(consumer) → FREE`.
compact FP4만 대괄호 경로를 거친다. expanded FP4도 **원래 FP4 행별 K32 scale** 의미를 유지하므로 일반 FP8 MATRIX_JOB으로 바꾸지 않는다.

- 4개 weight와 scale을 함께 lease한다. DMA/decoder/consumer 중 하나만 접근한다. consumer는 읽기 전용, decoder는 scale 쓰기 금지다.
- epoch·generation·순번이 맞는 CQ만 인정한다. publish는 계획된 COPY 수 전체 성공, native pending 0, B/R까지 소비된 bridge quiet가 모두 필요하다.
- native write 완료 후 B, R0의 B 처리 후 service/CQ, 그 뒤 READY 순서를 지킨다. byte 수만 같다고 전체 payload 검증으로 간주하지 않는다.
- descriptor의 format, source scale owner, valid M/K, 주소와 COPY 계획은 신뢰하는 controller가 고정한다. event model의 tile tuple은 snapshot이며 완전한 MATRIX_JOB ABI는 아니다.
- native error는 일부 쓰기가 이미 commit됐어도 SLVERR다. 남은 W를 drain하고 tile을 실패 처리한다. rollback은 없다. consumer 시작을 금지하고 drain 뒤 폐기·새 lease로 다시 적재한다.
- framing/WLAST/지원하지 않는 header/illegal WSTRB 등 protocol fault는 fail-stop이다. external isolation이 없으면 ACK나 bank 재사용을 하지 않는다. 이 모델에는 isolation 복구 구현이 없다.

검증기의 expected bank bytes 대조는 **소프트웨어 oracle**이다. 이를 실제 coverage bitmap이나 합성 자원으로 계산하지 않는다.
RTL이 완료 순서를 위반하면 이 소프트웨어 검증을 통과했더라도 올바른 하드웨어가 아니다.

## 정지 계약

stop은 새 COPY/연산을 막지만 이미 R0가 제시한 AR/AW/W와 수락된 burst는 계속 drain한다.
STOPPING 진입만으로 bridge AWREADY를 모두 내리면 이미 AWVALID를 내놓은 R0와 교착될 수 있다.
master quiet 전까지 해당 tail traffic을 받아 완료한다. master quiet 뒤 새 요청은 protocol fault다.

통합 ACK는 master·decoder·consumer quiet, native pending 0, AXI transaction/held B/R 없음,
현재 live ARVALID/AWVALID/WVALID 없음, fatal fault 없음이 모두 필요하다.
ACK 뒤 controller가 tile을 폐기하고 FREE로 돌린다. 정지된 tile의 이어 실행은 이번 범위가 아니다.
SRAM 응답이 영원히 오지 않으면 안전하게 멈춘 채 남는다. liveness를 timeout 강제 해제로 대체하지 않는다.
직접 native decoder/consumer 접근은 event model에서 원자 word로 추상화했다.
실제 client request/response, 중간 word 정지, 오류 전달은 후속 RTL 시험이 필요하다.

## 용량과 native issue 비용 — 계산, 처리율 아님

전용 weight/scale 33024 B를 KV 등 다른 역할에 alias하지 않고,
E43의 나머지 shared offset을 유지하는 보수적 배치다.

| 선택 배치 | shared 유지 span | query/AV private | matrix input/output | 전용 W/scale | 합계 |
|---|---:|---:|---:|---:|---:|
| group8 | 257216 | 32768 | 2112 | 33024 | **325120 B = 317.5 KiB** |
| group16 | 306688 | 65536 | 2112 | 33024 | **407360 B = 397.8125 KiB** |

선택 역할은 512 KiB 안이다. 전체 chip peak, SRAM macro packing, X/KV/제어 포트 동시성의 증명은 아니다.
E61의 292352/374592 B는 phase별 재사용 계산이다. 이를 고정 weight bank 용량으로 대체 해석하지 않는다.

full compact FP4 M16×K512는 bank마다 packed 1024 B다.
각 packed word를 역순으로 읽어 8개 FP8 byte를 만든 뒤 2 word를 쓴다.
전체 1024 native read + 2048 write = **3072 issue / 12288 B**이며 기존 E61 byte 장부와 일치한다.
scale 256 B를 모두 preload하면 32bit scale 포트에서 **64 read**다.
E58의 128bit scale 접근 가정 16회와 구분한다. latency·대역폭·tps는 측정하지 않았다.

## 재현과 결과

`python3 prof/check_deepseek_native_bank_contract.py`

- 5 endpoint의 자연정렬 SIZE/lane × zero/full/alternating strobe **465개**: byte oracle·guard·read lane 검사.
- 6형식 경로 × full/tail tile **12개**, AXI write burst **460개**: E61 image→bridge→native memory→consumer의 전체 bank bytes 및 scale owner/stride 일치.
- native error 첫/중간/마지막 word, DECERR 전체 extent, owner 거부, WLAST/strobe fault, native backpressure, held B/R, stale/순서 CQ, READY/반납, stop drain 검사.
- 소스 변이 **13/13 검출**: BE/read lane/early B/epoch/generation/decode gate/consumer write/반납 pending/live VALID/native pending/master quiet/error status/hole decode.
- [raw](experiments/raw/deepseek_native_bank_e68.out), [기계 판독 결과](../prof/deepseek_native_bank_run.json)에 결과와 source hash를 남긴다.

production/RTL 변경 없음. quick은 재실행하지 않았으며 E56의 50/50을 기존 production 근거로만 유지한다.
실제 R0 RTL과 bridge의 동시 simulation, SRAM response error propagation, 물리 주소·CDC·reset/isolation·타이밍·모델 정확도는 미검증이다.

다음 권고는 이 subset의 native bridge RTL과 adversarial SRAM responder를 **별도 범위로 착수**하는 것이다.
연산과 DMA overlap이 목표 처리율의 필수 조건으로 확인되면 단일 lease 안을 재검토하고 ping-pong 용량과 arbitration을 다시 계산한다.

후속 E69: [standalone native bridge·lease RTL](DEEPSEEK_NATIVE_BANK_RTL.md). bridge/R0 transport의 실제 RTL simulation과 별도 lease 제어시험까지 진행했으며, 전체 controller·물리 SRAM·타이밍은 미검증이다.
