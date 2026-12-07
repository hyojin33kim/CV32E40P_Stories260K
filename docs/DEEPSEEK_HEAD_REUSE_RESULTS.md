# DeepSeek Profile: head 재사용·score spill·기존 GEMV AV (E33)

**판단:** 선택 KV를 head 사이에서 재사용하면 packing 비용이 분산된다. 다만 CPU AV를 그대로 둔 결과만으로 차기 경로를 결정하면 안 된다. 동일 입력으로 기존 GEMV mode B의 AV까지 비교했으며 아래는 모두 합성 FP32 component 실측이다. 차기 설계에서는 gather와 AV 양쪽을 함께 산정한다.

## 실측 조건과 확인 범위

- 기준 main `7a6e4e1`, 작업 브랜치 `profile/deepseek-head-reuse`. P2 DDR 2 MiB / SRAM 128 KiB, 기존 시뮬레이터의 build 파라미터 15개를 검증했다. RTL 변경 없음.
- head dim 512, 서로 다른 query 1/4/16개, 같은 KV 256행 중 seed17로 뽑은 정렬된 64/65행을 모든 head가 공유한다. 실제 indexer trace가 아니다. K512는 `float32(log2(e)/sqrt(512)) = 0x3d8293ee`이며 260K용 OPTA_K를 재사용하지 않는다.
- DDR LAT40, BW12.8 B/cycle, OUT8, WLAT20. row/bank/cache·연산/전송 overlap 없음. KV gather/pack과 query 복사부터 최종 output·SUM DDR 쓰기 응답 drain까지 포함한다. firmware cycle이며 token/s가 아니다.
- 공통 흐름: QK → VFU softmax2(exp2q) → AV → VFU divide → output/SUM DDR 저장. FP32 비융합 곱·합, 원래 선택 행 순서 유지. host C golden은 packing/spill 없이 원본 KV에서 직접 계산하고 모든 output 및 SUM 비트를 비교한다. upstream softmax와의 수치 정확도 검증은 아니다.
- 정상 **CPU AV 9/9 + GEMV AV 4/4**, 별도 17행 파일럿 각 1회. 펌웨어 변이 **5+2종 검출**: KV 주소/head 선택/K512/score reload/누적값 guard, AV 길이/cache guard. SRAM·DDR sentinel, AXI 읽기·쓰기량, GEMV/VFU 호출 수 및 busy 합도 일치했다.

## 비교하는 세 실행 순서

1. **DDR 행별 QK + CPU AV:** 각 head에서 선택 행마다 GEMV를 발행하고 AV는 CPU가 원본 KV를 DDR word-read한다. group 1 대조군.
2. **SRAM pack QK + CPU AV:** 16행(32 KiB)을 CPU로 SRAM에 모은 뒤 group 내 모든 head의 QK에 재사용한다. softmax 후 AV도 같은 행 단위로 다시 모아 CPU가 누적한다. KV를 group당 두 번 gather하며 score spill은 raw QK 점수를 DDR로 썼다가 지우고 다시 읽는 선택 시험이다.
3. **DDR cache + GEMV QK/AV:** 선택 KV를 CPU로 DDR `0x190000`에 한 번 모으고 모든 head가 공유한다. QK mode A와 AV mode B로 각각 head당 한 번 발행한다. AV는 N=64/65, D=512, W_STRIDE=4, J_STRIDE=2048이며 분할 누적이 없어 host와 같은 합산 순서를 유지한다. cache 생성의 DDR 읽기·쓰기와 응답 drain도 포함한다. cache guard를 별도로 검사한다.

## 결과 (실측)

AXI R/W는 128-bit beat 수×16 B이며 CPU word 요청의 유효 4 B와 구분한다. 주소·응답 채널 비용은 이 바이트 수에 포함하지 않는다. 시간은 동일 firmware 계측 구간이다.

| 경로 | H / group | 행 | spill | 전체 cycle | gather/pack | QK | softmax | AV | normalize | query / output | AXI R / W(B) |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|
| DDR 행별 QK + CPU AV | 1 / 1 | 65 | 無 | 2153270 | 0 | 175072 | 294 | 1932328 | 3780 | 25101 / 4187 | 673808 / 8208 |
| SRAM pack QK + CPU AV | 1 / 1 | 65 | 無 | 3824291 | 3196530 | 13737 | 294 | 567780 | 3780 | 25101 / 4187 | 1073168 / 8208 |
| DDR 행별 QK + CPU AV | 4 / 1 | 65 | 無 | 8612684 | 0 | 700288 | 1176 | 7729312 | 15120 | 100404 / 16748 | 2695232 / 32832 |
| SRAM pack QK + CPU AV | 4 / 4 | 65 | 無 | 5705232 | 3196530 | 54843 | 1158 | 2270985 | 15096 | 100377 / 16499 | 1097744 / 32832 |
| SRAM pack QK + CPU AV | 4 / 4 | 65 | 有 | 5722306 | 3196530 | 54843 | 1158 | 2270985 | 15096 | 100377 / 16499 | 1101920 / 36992 |
| SRAM pack QK + CPU AV | 16 / 4 | 65 | 無 | 22820538 | 12786120 | 219372 | 4632 | 9083940 | 60384 | 401508 / 65996 | 4390976 / 131328 |
| SRAM pack QK + CPU AV | 16 / 16 | 65 | 無 | 13229002 | 3196530 | 219267 | 4614 | 9083805 | 60360 | 401481 / 65747 | 1196048 / 131328 |
| SRAM pack QK + CPU AV | 16 / 16 | 65 | 有 | 13296968 | 3196530 | 219267 | 4614 | 9083805 | 60360 | 401481 / 65747 | 1212704 / 147968 |
| SRAM pack QK + CPU AV | 4 / 4 | 64 | 無 | 5610472 | 3147336 | 44316 | 1158 | 2236020 | 15096 | 100377 / 16499 | 1081360 / 32832 |
| DDR cache + GEMV QK/AV | 1 / 1 | 65 | 無 | 2421475 | 2362945 | 13099 | 303 | 12397 | 3787 | 24589 / 4184 | 806944 / 540688 |
| DDR cache + GEMV QK/AV | 4 / 4 | 65 | 無 | 2596028 | 2362945 | 52312 | 1173 | 49498 | 15106 | 98329 / 16496 | 1630240 / 565312 |
| DDR cache + GEMV QK/AV | 4 / 4 | 65 | 有 | 2613379 | 2362945 | 52312 | 1173 | 49498 | 15106 | 98329 / 16496 | 1634416 / 569472 |
| DDR cache + GEMV QK/AV | 16 / 16 | 65 | 無 | 3294246 | 2362945 | 209164 | 4653 | 197902 | 60382 | 393289 / 65744 | 4923424 / 663808 |

- 1-head에서 SRAM pack/CPU AV는 행별 대조군의 **1.776배 cycle**이다. 4-head에서는 **1.510배 속도**다. 이 두 실측점 사이의 정확한 교차 head 수는 측정하지 않았다.
- 16-head의 SRAM group4→16은 22820538→13229002 cycle(**1.725배**). 최종 결과·query/normalize/output·루프 비용을 포함하므로 E32의 QK-only R≈10 추정과 다른 비교다.
- GEMV AV 경로는 1/4/16-head 각각 2421475/2596028/3294246 cycle이다. 4-head 행별 대조군 대비 **3.318배**, SRAM pack/CPU AV 대비 **2.198배**다. 현재 단일 조건의 실측이며 일반적인 경로 우열로 확장하지 않는다.
- score spill 전후의 query·output·별도 score write/read·잔여 cycle은 CSV에 모두 기록했다. score spill은 이 작은 입력에서의 왕복 비용이며 실제 640행 대형 score 생존 구간을 재현한 것이 아니다.

## 128 KiB와 실제 선택 길이 (계산, 실행 아님)

SRAM 예상치 = 16×512×4 staging + group×512×4 query + 같은 크기 AV 누적값 + group×align4(선택길이)×4 score + SUM + index + control/stack 24 KiB + 정렬/guard/config 여유 2 KiB. FP32 가정으로 SRAM packing 경로의 용량을 계산한다. 고정 예약을 더한 값이며 실제 high-water 측정이나 최적 배치가 아니다. DDR cache 경로의 최저 SRAM 요구량으로 해석하지 않는다.

| group | 선택길이 | 예상 SRAM | 128 KiB | 기존 VFU 한 번 처리 |
|---:|---:|---:|---|---|
| 16 | 65 | 129604 B (126.57 KiB) | 가능, 이번 fixture 실행 | 가능 |
| 16 | 512 | 159808 B (156.06 KiB) | 초과 | 길이 한계 내, 이번에 미실행 |
| 16 | 640 | 168512 B (164.56 KiB) | 초과 | BUF512 초과 |
| 8 | 640 | 115232 B (112.53 KiB) | 계산상 가능 | BUF512 초과 |

`prof/deepseek_heads_budget.py --check`와 15개 조합 CSV를 제공한다. score 저장을 누락시키는 계산 변이가 16-head/512행 판정을 바꾸는 것도 검출했다. global top-k 512와 sliding window128을 합친 최대640행은 기존 **VFU BUF512와 GEMV XBUF512(AV)의 범위 밖**이다. 이번 64/65행 통과는 실제 DeepSeek attention 지원 완료가 아니다. group8·640행의 linker/softmax/AV 실행과 overlap은 미검증이다.

## 재현과 다음 판단

```sh
python3 prof/deepseek_heads.py --sim obj_axi_ddr_p2/Vchip_axi_ddr_top --out .scratch/heads_recheck
python3 prof/deepseek_heads_avhw.py --sim obj_axi_ddr_p2/Vchip_axi_ddr_top --out .scratch/heads_avhw_recheck
python3 prof/deepseek_heads_budget.py --check --csv .scratch/heads_budget.csv
```

시뮬레이터는 기존 P2 파라미터로 먼저 빌드해야 한다. metadata에 소스/실행 binary hash·파라미터·완료 상태를 기록하고 오래된 결과를 매 실행 시 지운다. 결과는 `prof/deepseek_heads_results.csv`, `prof/deepseek_heads_avhw_results.csv`, 각각의 `_run.json`, 원시 출력은 `docs/experiments/raw/deepseek_heads_e33.out`에 있다.

다음 Profile은 **512/640행 및 64-head를 대상으로 group 크기·dtype·gather 대역폭·softmax/AV 분할을 함께 넣은 자원/지연 계산**을 우선한다. DMA/gather, SRAM 증설, 640행 처리/분할 기능의 우선순위는 그 계산과 실제 trace에서 재사용률이 유지되는지로 결정한다. 실제 index의 head별 공유가 낮거나 수치 형식·KV layout이 달라지면 이번 경로 권고는 재검토해야 한다.

원본 모델·RoPE·SWA/sink 결합·FP8/FP4·실제 sparse index·전체 모델 SRAM liveness·합성·보드·전체 token/s는 미검증이다. production RTL/공용 firmware는 E31과 같으며 전체 quick은 이번에 재실행하지 않았다(E31의 50/50, cycle delta0을 이전 근거로 유지). 신규 RTL·P5·V-G6 보류 유지.

후속 E34의 실제 shape 자원·지연 기본항은 [DEEPSEEK_ATTENTION_SIZING.md](DEEPSEEK_ATTENTION_SIZING.md) 참고. E33 예약식에 global max/4-lane sum 상태20 B/head를 더해 계산했으며 실제640행 실행 결과는 아니다.
