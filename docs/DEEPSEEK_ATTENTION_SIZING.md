# DeepSeek Profile: 512/640행·64-head 자원 산정 (E34)

**권고:** 다음 검증 기준은 **128 KiB / group8 / 단일 FP32 staging**과 **256 KiB / group16 / 이중 staging** 두 가지로 좁힌다. 전자는 작은 SRAM 기준, 후자는 gather와 MAC 중첩을 검토할 용량 기준이다. 면적·timing·성능 검증을 마친 설계 선택이 아니다. 먼저 AV 누적 상태와 global softmax 상태를 이어가는 수치 기준을 고정한다. 신규 RTL·P5·V-G6는 시작하지 않는다.

## 확인 상태와 범위

- **계산 완료:** 용량 288조합, 대역폭·MAC 처리율 486조합. scale·KV 재읽기·FP32 누적값·score spill·층 수를 잘못 세는 소스 변이 5종 검출. E29 전체 attention 비용과 E33 SRAM 공식에 교차 대조했다.
- **실행 미검증:** 512/640행 커널, 64-head, 저정밀도 decode, AV carry, global softmax, DMA/overlap, 보드·합성·면적·전력. 아래 cycle은 전부 산술 하한/기본항이다. E33의 실측 cycle을 실제 크기로 선형 확대하지 않았다.
- 기준 커밋 `4502901`(PR #30), 브랜치 `profile/deepseek-attention-sizing`. PR #30이 열려 있어 해당 브랜치를 base로 하는 후속 PR로 관리한다. production RTL·공용 firmware 변경 없음. quick은 이번에 재실행하지 않았으며 E31의 50/50은 이전 동일 소스 근거다.
- 모델 설정은 E29에 기록한 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`의 전사값을 사용했다. 이번에 upstream을 다시 열람·다운로드하거나 source hash를 검증하지 않았다.

## 계산 계약

- batch1 decode, head64 × dim512. **512행은 global512 단독 component**, **640행은 global512+window128** 시나리오다. 실제 top-k 분포나 중복률 측정이 아니다. window-only128은 전체 토큰 집계용이다.
- query와 최종 output은 DDR에 있고, 현재 group의 query/누적값만 SRAM에 둔다. group은 1/4/8/16/32/64이다.
- 기본 query는 FP32. BF16 query 저장도 sweep하지만 native BF16 소비 또는 별도 변환 scratch가 필요하다. 기존 FP32 bit-exact를 보장하는 최적화로 취급하지 않는다.
- **staging·score·AV 누적값은 FP32 유지.** 외부 BF16/packed KV는 FP32로 풀어 staging에 넣는 가정이다. format을 바꾸어도 staging SRAM이 자동으로 줄지 않는다.
- 16행 staging =32 KiB. 1/2개 buffer를 예약한다. 제어·stack·정렬/guard 26 KiB는 E33의 예약 가정을 계승한 값이며 실제 펌웨어 peak가 아니다.
- score를 SRAM에 모두 두거나, DDR spill과 SRAM의 최대512행 score chunk를 사용한다. 최종 SUM 외에 head당 global max 및 4-lane 합계 상태 20 B를 명시적으로 더했다. 따라서 E33 계산값보다 `group×20 B` 크다.

외부 KV 저장 형식은 다음과 같다. packed는 reference의 BF16 allocation과 구분한 **차기 저장 구조 가정**이다. main/window 둘을 같은 FP4로 세지 않는다.

| 형식 | global 한 행 | window 한 행 | 640행 선택 KV |
|---|---:|---:|---:|
| FP32 | 2048 B | 2048 B | 1280 KiB |
| BF16 | 1024 B | 1024 B | 640 KiB |
| packed | FP4 256 + scale32 =288 B | FP8 512 + scale16 =528 B | 210 KiB |

## SRAM 후보 (계산)

640행·FP32 query/score/누적값·score SRAM 유지 기준이다. 외부 KV format은 이 표의 staging 크기에 영향을 주지 않는다.

| group | staging 수 | SRAM 예약 | 128 KiB | 192 KiB | 256 KiB |
|---:|---:|---:|---|---|---|
| 4 | 1 | 86.59 KiB | 가능 | 가능 | 가능 |
| 8 | 1 | 112.69 KiB | 가능 | 가능 | 가능 |
| 8 | 2 | 144.69 KiB | 초과 | 가능 | 가능 |
| 16 | 1 | 164.88 KiB | 초과 | 가능 | 가능 |
| 16 | 2 | 196.88 KiB | 초과 | 초과 | 가능 |
| 32 | 1 | 269.25 KiB | 초과 | 초과 | 초과 |
| 64 | 1 | 478.00 KiB | 초과 | 초과 | 초과 |

- 128 KiB에서 group8 단일 buffer의 잔여는 15.31 KiB다. 추가 모델 활성값·변환 scratch·stack 요구가 이를 넘으면 기준을 낮추거나 SRAM을 늘려야 한다. 전체 모델 peak SRAM을 뜻하지 않는다.
- group16을 BF16 query로만 줄이면 148.88 KiB이며 128 KiB에는 여전히 맞지 않는다. FP32 query에서 score를 spill해도 group16은156.88 KiB다. score spill 자체로 group16을 확보하지 못한다.
- group8의 640행 선택 KV를 통째로 SRAM에 추가 보관하려면 packed 저장 기준 **322.69 KiB**, FP32 확장 기준 **1392.69 KiB**다. 이는 위 예약에 cache를 더한 보수적 배치이며 최소 배치나 구현 완료 수치가 아니다.
- 192 KiB는 group16 단일 또는 group8 이중의 중간 후보다. 본 비교의 두 기준은 128/256 KiB로 두되, 후속 면적/지연 계산에서 중간 후보도 유지한다.

## gather·spill·연산 비용

실행 순서는 **group-major QK 전체 → global softmax → AV 전체**다. 같은 선택 KV를 QK/AV에서 각각 gather하고 group이 바뀔 때 다시 읽는다. 따라서 KV 읽기는 `2×(64/group)×선택 KV byte`다. 모든 head가 공유할 수 있다는 가정이므로 실제 index 공유율이 낮으면 증가한다.

640행·group8의 한 층을 예로 들면 다음과 같다. query read와 output/SUM write를 포함하고 score는 SRAM에 유지한다.

| 외부 KV | KV 읽기 | 외부 유효 전송 소계 | MAC |
|---|---:|---:|---:|
| FP32 | 20 MiB | 21,233,920 B | 41,943,040 |
| BF16 | 10 MiB | 10,748,160 B | 41,943,040 |
| packed | 3,440,640 B | 3,703,040 B | 41,943,040 |

- 전송량은 **유효 byte**다. AXI beat/요청/정렬 증폭, 낮은 burst 효율, write response 비용은 실제 traffic을 늘린다. latency CSV의 효율1/0.5/0.25는 가정이며 E33에서 피팅한 값이 아니다.
- score spill은 QK score 163,840 B write + global max를 위한 read + exp/sum/AV를 위한 read =491,520 B를 추가한다. max를 QK와 합치는 개선은 이 보수적 schedule에 반영하지 않았다.
- 16행 단위로 QK와 AV를 발행하면 각각2560회다. AV에서 매번 누적 상태를 SRAM에 저장/복원하면 **10,223,616 B/층**의 추가 SRAM traffic이 생긴다. 레지스터 유지로 줄일 가능성은 있으나 포트·누적 feedback 기능은 미검증이다. 이 traffic의 지연은 외부 전송 cycle에 포함하지 않았다.
- 640행을 연속512+128로 처리할 수 있는 엔진이라면 QK/AV 각각128회, AV checkpoint는262,144 B/층까지 줄지만, 현재 16행 staging만으로 그 공급을 보장할 수는 없다. 더 큰 staging 또는 streaming 공급·누적 상태 인터페이스가 필요하다.
- KV dequant/변환은 group8에서 5,242,880값/층이다. 값 수만 계산했으며 format별 scale 적용·unpack·반올림·SRAM port 시간은 아직 포함하지 않았다. FP32 형식에서는 decode 대신 단순 공급 값 수로 해석한다.

전체 토큰 attention은 38개 global+window 층과 2개 window-only 층으로 합산한다. `40×640`으로 계산하지 않는다. E29와 교차한 MAC는 **1,610,612,736/token**이다. packed KV를 head 전체에서 한 번만 읽는 이상적 소계는8,306,688 B/token이나, group8의 두 pass 재읽기 schedule은 **132,907,008 B/token**이다. 둘은 서로 다른 dataflow다. projection·indexer·expert·Engram·prefill을 제외하며 전체 token/s를 나타내지 않는다.

## cycle의 의미와 수치 조건

latency CSV는 MAC/cycle 4/64/256, B/cycle 4/16/64, 유효 전송 효율1/0.5/0.25를 sweep한다.

`Cmac = ceil(MAC / MAC_per_cycle)`

`Cmem = ceil(유효 전송 byte / (B_per_cycle × 효율))`

- `max(Cmac,Cmem)`은 완전 중첩을 가정한 **하한**이다. 단일 buffer의 실제 달성 cycle이 아니다. 이중 buffer 용량도 CSV에 별도로 표시하며, 두 buffer가 들어가도 의존 관계 때문에 완전 중첩을 보장하지 않는다.
- `Cmac+Cmem`은 무중첩 **기본항**이며 상한이 아니다. softmax/max/exp/divide, decode, SRAM checkpoint, 명령 발행·버스트 지연을 더해야 한다.
- packed·group8·640행에서256 MAC/cycle,16 B/cycle,효율1이면 MAC163,840 / 전송231,440 cycle, 하한231,440 / 무중첩 기본395,280 cycle이다. 효율0.25에서는 전송925,760 cycle이다. 128 KiB에는 group8 이중 buffer가 들어가지 않으므로 하한을 성능 목표 달성으로 보고하지 않는다.

현재 엔진은 AV의 입력 N 및 VFU 길이가512를 넘지 못한다. 분할 후 독립 softmax 결과를 합치는 방법은 global softmax와 다르다. AV도 chunk별 부분합을 마지막에 더하면 순차 FP32 누적과 다를 수 있다. checker의 512+128 예에서 **순차 누적은7, 독립 부분합 결합은0**이다. 이는 반례이며 새 구현의 bit-exact 증명이 아니다.

후속 수치 기준은 **global max, 4-lane sum 순서, AV의 원래 행 순서와 누적값 carry, 최종 한 번의 정규화**다. 실제 모델의 attention sink·RoPE·저정밀도 반올림과 정확도 기준은 별도 확인이 필요하다.

## 산출물·재현·다음 단계

```sh
python3 prof/check_deepseek_attention_sizing.py
python3 prof/deepseek_attention_sizing.py --out .scratch/attention_sizing
```

- [용량 CSV](../prof/deepseek_attention_capacity.csv), [cycle 기본항 CSV](../prof/deepseek_attention_latency.csv), [집계·가정 JSON](../prof/deepseek_attention_summary.json), [실행 기록](../prof/deepseek_attention_sizing_run.json), [원시 출력](experiments/raw/deepseek_sizing_e34.out).
- 다음은 **신규 RTL에 앞서 640행의 global softmax·AV carry를 보존하는 독립 C 수치 기준**을 작성·검증하는 것이다. 이후 gather/decode/SRAM checkpoint의 공급률을 붙여 128/group8과256/group16의 latency 차이를 판단한다.
- dtype 정확도·실제 head 공유율·메모리 효율 또는 전체 liveness가 가정과 다르면 자원 후보와 우선순위를 다시 산정한다.

후속 E35의 독립 C 수치 기준·검증 범위는 [DEEPSEEK_ATTENTION_CONTRACT.md](DEEPSEEK_ATTENTION_CONTRACT.md) 참고. 정상35+E33 host9 bit-exact 및 변이9종 검출은 host 결과이며, 위 자원·cycle 계산을 실제 RTL 성능으로 승격하지 않는다.
