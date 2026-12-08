# DeepSeek Profile: global softmax·AV carry C 기준 (E35)

**결론:** 합성 FP32 입력에서 chunk별 global 상태를 보존하면 **640행·64-head를 포함한 host C 시험이 비분할 기준과 비트 일치**한다. 구현 후보의 수치 기준으로 사용할 수 있다. 기존 VFU/GEMV가 이 기능을 지원한다거나 128/256 KiB 안에서 실행된다는 증거는 아니다.

## 실행 결과와 교차 근거

| 항목 | 결과 |
|---|---|
| 정상 입력 | 35/35, 비분할/분할 C 각각 O2·O0의 4개 binary에서 전 output·SUM bit-exact |
| 기존 E33 host 기준 교차 | head1/4/16 × 선택17/64/65행, 9/9 |
| 보관된 E33 RTL dump 교차 | head4·64행의 입력/config/guard/completion/output·SUM 일치 1건; **새 RTL 실행 아님** |
| 오류 주입 | 9/9 검출: local max, lane sum 초기화, lane 위치 초기화, AV 초기화, 부분합 재결합, 조기 정규화, K512 변경, 복원 cursor 손상, snapshot guard 손상 |
| 잘못된 입력 | geometry/chunk 범위·magic·길이·NaN 10종을 비분할/분할 O2 binary 모두 거부 |

정상 geometry는 선택1/17/64/65/511/512/513/639/640행이다. chunk16/127/512를 기본으로 하고 640행·64-head에 chunk1/3/31/128/511을 추가한다. 512+128 경계뿐 아니라 modulo4가 바뀌는 경계를 포함한다. random 유한 입력, 균일 score, 마지막 chunk에 최대 score가 있는 입력, AV 상쇄 입력을 사용했다.

참조는 [비분할 C](../prof/deepseek_attention_reference.c), 후보는 [분할 C](../prof/deepseek_attention_chunked.c)다. 공통 코드는 입력/출력과 geometry 제한뿐이며 softmax·AV 루프는 별도로 작성했다. `opta/exp2q.h`는 기존 Option A를 공유하므로 exp2 근사 자체의 독립 검증을 다시 한 것은 아니다. E33의 기존 host C를 새로 빌드해 교차했고, 선택적으로 기존 `.scratch`에 남은 dump 1개와도 비교했다. dump SHA256은 실행 기록에 있다.

## 보존해야 할 수치 순서

1. **QK:** 한 행의 dim512 feature를 기존 순서대로 FP32 multiply/add한다. K512는 `float32(log2(e)/sqrt(512)) = 0x3d8293ee`다. 260K의 OPTA_K를 사용하지 않는다.
2. **global max:** 전체 선택 행의 최대값을 먼저 구한다. chunk-local max로 exp를 계산하지 않는다.
3. **exp와 SUM:** `exp2q((score-global_max)*K512)`를 계산한다. 각 값은 원래 선택 위치 `i & 3`의 lane에 더한다. lane4개는 chunk 사이에서 유지하고 최종 SUM은 `(lane0+lane1)+(lane2+lane3)`다.
4. **AV:** 원래 선택 행 순서대로 FP32 누적값512개를 이어간다. chunk가 바뀌어도 초기화하지 않으며, 0에서 계산한 부분합을 나중에 합치지 않는다.
5. **정규화:** AV 전체 누적이 끝난 뒤 global SUM으로 한 번만 나눈다.

입력은 선택 KV 한 배열을 QK와 AV에 공통 사용한 합성 latent 형태다. 실제 window/compressed cache 결합·SWA mask·RoPE·attention sink는 구현하지 않았다.

## chunk 경계 상태와 복원

| 상태 | 의미 |
|---|---|
| phase / next | max, exp/sum, AV 중 어느 단계인지와 다음 원래 선택 위치 |
| maximum | 전체 행의 최대 score |
| lane[4] | 원래 위치 modulo4에 대응하는 누적 합 |
| av[512] | 원래 순서로 이어가는 FP32 출력 누적값 |

매 chunk마다 상태를 **volatile byte buffer로 복사 → live state를 덮어쓰기 → 복원**하고 phase/cursor와 양쪽 guard를 검사한다. 다음 chunk는 복원한 cursor에서 시작한다. O2에서 snapshot 왕복이 제거되지 않도록 volatile 및 별도 noinline 함수를 사용했다. cursor 손상 변이는 종료 코드3으로 거부한다.

이 snapshot은 같은 host 실행 안에서의 native struct 왕복이다. RTL 레지스터 맵·이기종 wire ABI·프로세스 재시작·비동기 DMA/interrupt 복원을 검증한 것이 아니다. QK raw score와 exp 배열은 host 메모리에 전부 보관한다. **SRAM liveness, group8/16의 KV 재사용 schedule, DDR score spill을 실행한 시험이 아니다.**

상쇄 입력은 query0으로 모든 exp를1로 만들고 AV 한 열에 `1e20, …, -1e20, 3, 4`를 배치한다. 원래 순서의 AV 누적은7, 독립512+128 부분합의 결합은0이 된다. 분할 후보는 전자의 결과를 보존했고, 부분합 재결합 변이는 output mismatch로 검출했다. 최종 output에는 global SUM에 의한 나눗셈이 적용된다.

## 범위·재현·후속

FP32 RNE, `-ffp-contract=off`, vectorization 비활성, 표준 excess precision을 사용했다. O2/O0 모두 실행하고 disassembly에서 fused MAC이 없는지 검사했다. 입력/출력 유한값을 확인하지만 IEEE 특수값·subnormal·overflow 전수 검증이나 모델 정확도 기준은 아니다. reference와 후보가 둘 다 틀릴 가능성을 없애는 완전 증명이 아니며, E33 교차는 그 위험을 줄이는 근거다.

```sh
python3 prof/check_deepseek_attention_contract.py --out .scratch/attention_contract
# 보관된 E33 dump가 있으면 --e33-dump <dump.bin>을 선택적으로 지정
```

결과는 [CSV](../prof/deepseek_attention_contract_results.csv), [source/binary hash·실행 조건](../prof/deepseek_attention_contract_run.json), [원시 출력](experiments/raw/deepseek_contract_e35.out)에 기록한다. dump 비교는 선택 항목이므로 새 환경에서는 정상35·host 교차9·변이9·입력거부10을 재현하고 dump 교차는 생략할 수 있다.

이번 변경은 host Profile C/Python뿐이다. 새 모델·소스·패키지 다운로드, 신규 RTL·공용 firmware 변경, 새 RTL/보드/합성 실행은 없다. quick도 이번에는 재실행하지 않았다(E31의 동일 production 소스 50/50 이전 근거 유지). V-DP6는 **부분: host 수치 기준 확인, RTL 미검증**이다. E34의 용량/cycle 기본항을 실제 성능 예측으로 승격하지 않는다.

다음 Profile은 **이 수치 순서를 전제로 gather/decode·SRAM checkpoint 공급률을 비용 모델에 연결**하는 것이다. 128 KiB/group8 단일과256 KiB/group16 이중의 비교를 유지하되, 비용이 빠진 완전중첩 하한을 달성 성능으로 보고하지 않는다. 새로운 RTL 착수·P5·V-G6의 보류 상태는 유지한다.

후속 E36의 공급·SRAM·발행 비용 모델은 [DEEPSEEK_SUPPLY_COST.md](DEEPSEEK_SUPPLY_COST.md) 참고. E35 순서를 요구하는 가상일정이며 실제 decoder/RTL carry/성능을 검증한 것은 아니다.

E39 source 대조 보충: 원본kernel은64행online softmax/BF16 probability/sink를 사용한다([source audit](DEEPSEEK_SOURCE_AUDIT.md)). 이 E35 FP32 OptionA 기준은 별도 실험 계약이며 원본 DeepSeek attention golden이 아니다. 원본 정밀도 oracle와 HW 검증은 남아 있다.
