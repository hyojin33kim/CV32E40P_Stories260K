# DeepSeek 메모리 요구량 보완 — E42

**판단:** 주요 activation 경계·KV append를 보완해도 packed/candidate 가정에서는 cold weight 공급이 지배한다. 다만 E36의 attention용128/256 KiB를 칩 전체 SRAM 요구량으로 사용해서는 안 된다. full Q/output·HC residual, index scratch, LM logits의 배치·수명·외부 spill을 따로 정해야 한다.

이는 정적 계산이며 실제 DDR transaction/trace·모델 runtime·전체 chip peak·달성 token/s 측정이 아니다. 사용자의 방향 수정에 따라 **GPU 대조는 RTL 수치 계약 확정 전으로 미루며 현재 Profile의 선행조건에서 제외**한다. 새 GPU·패키지·RTL 없이 고정 source cache의 읽기/hash 대조와 자체 산술 검사만 수행했다. 신규 RTL/P5/V-G6 보류 유지.

## 1. 장부와 범위

text batch1, world_size1, even-context decode의 기존 E37 조건을 이어받는다. activation은 BF16, HC mix·ratio2 compressor·LM head의 명시한 경로는 FP32로 가정한다. cache/default dtype 및 실제 연산별 dtype은 실행으로 확인하지 않았다. 각 수치의 경계는 다음처럼 구분한다.

| 장부 | E42에서 센 것 | 집계 원칙 |
|---|---|---|
| 행렬 activation 경계 | E29 행렬18종의 호출별 입력 read·출력 write·FP8 activation/scale 임시 write/read | 기존 cold weight read와 분리; 호출 간 quant 공유 없음 |
| 벡터 경계 | HC pre/post 입출력, HC mix 입력 FP32 변환, attention Q read/output write | HC 내부 broadcast·원소 연산 임시값 등은 제외 |
| KV 쓰기 | window40개, compressed KV 및 index key 소유층4개; ratio2 완료 cadence | 기존 KV/index 읽기에 write만 추가 |
| source 임시 traffic | prefix concat의 window 부분, index score의 명시한4연산, fake quant의 y/copy/scale | source 물리 traffic의 실측이나 전체 eager 실행량이 아님 |
| capacity/공존 사례 | Q/output/residual, serial expert 상태, logits, compressor carry, concat/score | 사례끼리 합하지 않음; byte/token에 capacity를 더하지 않음 |

**공통 누락:** norm/RoPE/router/TopK·expert 비선형·Engram gate/HC broadcast 등의 전체 중간값, 주소/정렬/allocator·scale padding, burst/cache/coherence·bank/port, host/TP/storage, prefill. 따라서 아래 어느 시나리오도 완전한 상한·하한이나 실제 링크 필요량으로 승인하지 않는다.

기준: [E37 요구사항 v0.1](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md), `prof/deepseek_budget.py`/`deepseek_requirements.py`, 고정 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`의 E39 cache7개. E37 수치 CSV는 역사적 기준으로 그대로 유지한다. E42의 새 장부는 `prof/deepseek_memory_*.csv`/`deepseek_memory_run.json`에 분리했다.

## 2. activation 경계

FP4/FP8 weight를 쓰는 Linear도 activation은 FP8/E8M0 group32다. BF16 input N개, BF16 output M개와 payload P=N+ceil(N/32)에 대해 호출당 `2N + 2P + 2M` byte를 센다. 원본 입력 read → quant payload write → GEMM payload read → output write다. BF16/FP32 일반 행렬은 해당 입력·출력 크기만 센다. 같은 expert 입력을 w1/w3가 공유하거나 여러 소비자가 quant를 공유하는 최적화는 적용하지 않았다.

- 행렬 경계 합계: **37,403,520 B/token**.
- HC/attention 벡터 경계 합계: **26,542,080 B/token**.
- 두 경계 합계: **63,945,600 B/token**. 이것을 외부로 모두 spill하는 경우와 내부 보존·streaming하는 경우를 구분한다. 이 값은 전체 activation 생성량이나 외부 DRAM 실측이 아니다.

HC pre/post는 두 sublayer×40층, 각 sublayer에서 residual을 pre와 post가 각각 읽고 post가 갱신하는 논리 경계다. HC mix의 BF16→FP32 input cast는 별도다. attention Q read/output write만 추가하고 q_b output write·o_a input read는 행렬 장부에 이미 있으므로 다시 더하지 않는다. LM output write517120 B도 행렬 장부에 포함된다.

source의 inplace fake quant는 wrapper 수준에서 y 할당 후 x.copy_(y)를 한다. BF16 vector에 대해 read x/write y/read y/write x와 버려지는 scale write를 센다. even decode의 window/compressed/index key/index query/attention output 합계 **10,974,992 B/token**이며, source식 임시값을 외부에 materialize하는 진단에만 추가한다. packed 제안은 이 왕복을 fusion으로 없앤다는 가정이다. 이것이 아직 구현된 것은 아니다.

## 3. KV append와 compressor carry

`model.py`의 window cache는 층마다 소유하지만 compressed KV/index K는 `kv_source_layers=[2,8,14,20]`만 소유한다. 8개 index source가 index K8개를 소유하는 것이 아니다. end_pos가 짝수이면 ratio2 소유층3개와 ratio1 소유층1개가 append하고, 홀수이면 ratio1만 append한다.

| 저장 가정 | 짝수 end_pos 쓰기 B/token | 홀수 end_pos 쓰기 B/token |
|---|---:|---:|
| BF16 window1024/main1024/index256 B/row | 46,080 | 42,240 |
| packed window528/main288/index68 B/row 제안 | 22,544 | 21,476 |

매 토큰 compressor slot write는12,288 B, 짝수 토큰의 state pooling read는24,576 B다. 지속 carry 용량은 **24,576 B(24 KiB)**다. 이는 ratio2의3소유층×kv/score2종×2slots×512×FP32다. 아래 통합표에서는 이 상태를 내부에 둔다고 가정하여 외부 byte에는 더하지 않았다. 내부 SRAM 포트·대역폭 검토에서는 별도 반영해야 한다.

짝수/홀수 쓰기는 별도 표로 제공하지만 통합 envelope는 기존 E37의 **짝수 context만** 다룬다. 홀수 토큰은 index.key 행렬 호출 등도 줄어드므로 짝수 전체 비용에 홀수 write만 바꿔 전체 성능으로 보고하지 않는다. ring wrap/padding/burst 증폭도 미측정이다.

## 4. index score·concat 임시값

기존 E37의 index tensor128 MiB(1M)는 **FP32 score 하나**의 가정이다. 원본 코드의 eager 식은 einsum A[32,T] → relu_(A) → 곱 B[32,T] → sum C[T]이므로 A의 Python 참조가 assignment 완료까지 남는 비융합 공존 가정은 `(32+32+1)×T×score_bytes`다.

- 1M에서 공존 score는 **BF16 가정130 MiB / FP32 가정260 MiB**다. 실제 torch dtype·compiler fusion·allocator peak는 미검증이다. FP32를 원본에서 실측한 dtype으로 표시하지 않는다.
- einsum write32, relu read/write64, multiply read/write64, sum read/write33으로 **193 element-byte/position**을 센다. 작은 weights vector는 내부 보존한다고 가정한다. 8개 index source의 위치 합계 `3 floor(T/2)+5T`를 적용하면 FP32·1M의 명시한 score operator traffic은 **5,261,754,368 B/token**이다. mask·TopK·candidate 생성 등은 별도 누락이다.
- 원본은 full index 계산 이후 candidate mask를 적용한다. candidate-only 계산/streaming TopK는 계속 가속기 제안이며 원본 실측으로 표시하지 않는다.
- concat은38층에서 compressed prefix뿐 아니라 window128행도 읽고 쓴다. E37에서 빠진 window copy는 **9,961,472 B/token**이다. packed/no-concat 제안에는 더하지 않는다.
- 1M의 가장 큰 concat output 하나는 `(T+128)×512×2` = **1,073,872,896 B**다. 원본 cache가 사라지는 것이 아니라 별도 출력이 생기는 가정이다. 전체 layer의 concat capacity를 동시에 합하지 않는다.

## 5. 보완한 조건부 전송 소계

모든 기존 E37 byte와 KV cache write가 외부 경계를 지난다고 가정한다. compressor carry는 내부다. 다음 두 배치는 연산 workload를 바꾸지 않지만 fusion·중간값 배치는 바꾼다.

- **내부/streaming:** 새 activation 경계는 외부로 보내지 않고 score는 streaming/fusion한다고 가정. 원본 full-index/concat 진단의 concat copy는 유지한다.
- **주요 경계 외부화:** 새 행렬·벡터 경계를 모두 외부로 보내며, full-index/concat 진단은 FP32 score4연산·source fake quant도 외부화한다. packed 제안은 candidate score streaming·fake quant fusion·no-concat을 유지한다.

| context | full-index/concat 내부 B/token(GB) | 동일 주요경계 외부(GB) | packed g8 내부(GB) | packed g8 주요경계 외부(GB) | packed g16 내부(GB) | packed g16 주요경계 외부(GB) |
|---:|---:|---:|---:|---:|---:|---:|
| 4096 | 16.392712 | 16.488186 | 15.864705 | 15.928651 | 15.798252 | 15.862198 |
| 32768 | 18.143309 | 18.382660 | 15.872922 | 15.936868 | 15.806468 | 15.870414 |
| 131072 | 24.145358 | 24.877998 | 15.889634 | 15.953579 | 15.823180 | 15.887126 |
| 1048576 | 80.164482 | 85.501157 | 16.045609 | 16.109555 | 15.979156 | 16.043101 |

GB=10^9 B.packed g8·1M에서 비교용10token/s·유효율80%이면 peak-link 환산 조건은 **200.570117~201.369437 GB/s**다. 이는 두 배치 가정의 부분합이며 승인된 목표/전체 물리 대역폭 상하한/달성 성능이 아니다. cold weight15.729942528 GB/token의 지배는 유지된다. 실제 cache hit·전송 증폭·미포함 연산이 달라지면 다시 계산해야 한다.

## 6. capacity와 구현 요구에 주는 영향

| 명시한 공존/상태 사례 | 용량 | 의미 |
|---|---:|---|
| full BF16 Q + full attention output + HC residual | 172032 B =168 KiB | head별 staging 전, 세 tensor를 함께 보존하는 가정 |
| serial expert의 residual/input/FP32 accumulator/gate/up | 90112 B =88 KiB | 여러 expert 병렬화·다른 임시값을 제외한 사례 |
| FP32 LM input + 전체 FP32 logits | 537600 B =525 KiB | weight tile·sampling·stack 제외 |
| compressor persistent carry | 24576 B =24 KiB |3소유층의2slot kv/score |

이 사례들을 합쳐 전체 SRAM peak라고 주장하지 않는다. 이전의 group8/16 engine-private query/AV 및 shared 예약과 full tensor 용량도 같은 저장 역할을 가질 수 있으므로 그대로 더하면 중복이다. **R07에는 phase별 수명·중복 저장·alias·포트·외부 staging을 적은 전체 buffer map이 필요**하다.

- R05: KV write와 activation 경계의 실제 메모리 계층 배치를 명시해야 한다. byte/token→BW 변환은 그 후다.
- R07:128/256 KiB는 attention component 후보다. full Q/output·HC·compressor carry·matrix scratch 배치를 포함한 chip 용량 승인이 아니다.
- R09: source full score/concat과 candidate-only streaming 제안을 구분하고, tensor materialization 제거를 요구사항으로 검토한다.
- R11: 전체 logits 보존 시 적어도 제시한 출력·입력 저장이 필요하다. output 외부 저장이나 streaming 후처리는 원본 출력/샘플링 계약을 정한 뒤 선택한다. 임의 argmax 대체는 하지 않는다.

## 7. 재현·검증 범위

```sh
python3 prof/check_deepseek_memory_accounting.py --source-dir <이미_취득한_외부_source_root> > .scratch/deepseek_memory_e42.out 2>&1
```

18 matrix/4 cache/3 vector/8 score/8 capacity/24 envelope 행을 생성하고, config의 소유층·ratio를 독립 순회해 cadence를 대조했다. coefficient·scale·ownership·공존·중복 합산·효율·fake quant copy를 바꾸는 소스 변이 **11/11 검출**, 잘못된 source 후 낡은 결과 제거도 확인했다. 첫 window component 변이는 총합만 검사하던 시험에서 빠져나가 component 합계·소유층 검사를 추가한 뒤 검출했다. 최초 통과만으로 검증했다고 표시하지 않는다.

생산기·검사기와 CSV의 SHA256, 승인 cache의 hash, 포함/누락 가정은 `prof/deepseek_memory_run.json`에 있다. 원시 출력은 `docs/experiments/raw/deepseek_memory_e42.out`. E42/V-DP13은 **부분(산술/장부 검증, runtime·시스템 미검증)**이다. production RTL/공용 firmware 변경·quick 재실행 없음(E31 동일 production 근거).

**다음 행동:** GPU 작업 없이 phase별 buffer map을 작성해 Q/output staging·compressor carry·LM output의 내부/외부 배치를 좁힌다. 그 전까지 특정 SRAM 크기·메모리 부품·token/s를 확정하지 않는다.

E43 후속: 위의 다음 행동을 수행한 [phase별 buffer map](DEEPSEEK_BUFFER_MAP.md)을 추가했다. E42의 공존 사례·전송 CSV는 그대로 유지하고, 고정 주소·private/shared 역할·출력 배치 가정을 E43에서 구체화했다.
