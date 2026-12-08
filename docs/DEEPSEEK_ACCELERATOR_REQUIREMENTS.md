# DeepSeek 차기 가속기 요구사항 초안 v0.1 (E37)

**결론:** 구조를 고정하기 전에 **메모리 계층·주소 체계, 혼합 형식의 행렬 타일/누적, 긴 context의 indexer**를 시스템 요구사항으로 함께 잡아야 한다. attention의 SRAM128/256 KiB 후보는 이 시스템 안의 한 component다. 기존 정수 레인 V-G6만으로 DeepSeek의 FP4/FP8 형식·scale·누적 순서 요구가 충족된다는 근거는 없다.

현재 산출물은 **산정·수치 계약을 통합한 요구사항 초안**이다. 실제 모델 지원 완료, 달성 token/s, ASIC 면적·전력·주파수, 부품 선정안이 아니다. 신규 RTL·P5·V-G6 착수는 보류 상태다. 소유자가 목표 context/token-s/batch와 메모리 계층을 정한 뒤 우선 구현 범위를 좁힌다.

E39 보충: 승인된 고정source7개에 대해 byte/hash·config31·정의AST·선택적정적사실을 확인했다([source audit](DEEPSEEK_SOURCE_AUDIT.md)). 아래 E37 수치 CSV는 변경되지 않았다. 원본 attention은64행online/BF16 probability/sink이며 E35의FP32 OptionA 두pass와다르다. R02/R03/R06를operator별실제oracle 확인으로 보충한다. 실행graph/shape·모델정확도·RTL검증은 여전히 남아 있다.

E42 보충: [메모리 요구량 장부](DEEPSEEK_MEMORY_ACCOUNTING.md)에 activation/KV append/score·concat 임시값과 공존 사례를 분리했다. packed g8·1M의 조건부 전송 부분합은16.045609360~16.109554960 GB/token(배치 가정별, 전체 상하한 아님)이다. full Q/output/HC residual168 KiB, LM 입력+전체 logits525 KiB 사례 때문에 attention128/256 KiB를 칩 전체 SRAM 요구로 사용할 수 없다. 아래 E37 표/CSV는 기존 조건의 역사적 기준으로 유지한다. R05/R07/R09/R11 추가 근거이며 모든 요구는 계속draft다. GPU 대조는 RTL 수치 계약 확정 전으로 연기하며 현재 요구량 Profile의 선행조건이 아니다.

E43 보충: [phase별 buffer map](DEEPSEEK_BUFFER_MAP.md)에48안·40층923 event의 역할/주소/수명을 작성했다. 작은tile·query/AV한벌·main_hidden보존에서 Q/O와전체logits외부배치안은shared+private합계group8=283.1875 KiB/group16=363.5 KiB의고정주소안이다. 선택한버퍼의계산이며전체chip확정값이아니다. group8의동시live/전용pool하한은256KiB아래이므로256KiB불가능으로판정하지않으며현재고정주소안이256KiB에들어간다는검증도없다. sampling/port/bank/DMA등미포함. 출력계약과목표context/token-s/batch를정한뒤구조후보를좁힌다.

## 1. 근거와 완료 범위

- 기준 main `eb87a91`: PR #33 병합을 확인했고 E34/E35/E36이 main에 모두 반영되었다. 이번 브랜치는 `profile/deepseek-requirements`다.
- 모델 기준은 E29의 전사값과 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`다. E37 산정 당시에는 upstream source의 재열람·다운로드/file hash·실제shape대조를하지않았다. E39에서byte/hash/config/선택AST를후속확인했으며runtime shape는아직미검증이다.
- E29 행렬/context 공식, E30/E32/E33 기존 RTL component 측정, E35 host C 상태 계약, E36 가상 공급 일정의 **증거 수준을 유지**해 통합했다. E36 cycle을 전체 MAC 비용에 더하지 않는다. 그러면 attention 연산·전송이 중복 계상되고 서로 다른 처리율/주파수 가정도 섞이기 때문이다.
- E37 신규 검증은 **계산 envelope12개·성능 목표 가정72개·tile8개·요구사항12개**, 독립 수치 대조와 소스 오류 주입5종 검출이다. V-DP8은 부분(통합 계산 완료, 시스템 구현 미검증)이다. 기존 RTL/host 시험은 이번에 재실행하지 않았다.

## 2. 기본 workload와 정밀도

text, batch1 decode, context4K/32K/128K/1M을 대상으로 한다. 성능 비교의1/10/30 token/s는 **승인된 목표가 아닌 가정 축**이다. prefill/vision/DSpark/TP 통신은 빠져 있다.

행렬 소계는16.129982464 GMAC/token, cold weight 유효 읽기는15.729942528 GB/token이다. weight 저장 형식별 작업량은 다음과 같다. **저장 dtype와 실제 곱셈/누적 형식·처리율은 별개**다.

| weight 저장 형식 | 행렬 GMAC/token |
|---|---:|
| FP4 | 8.493466 |
| FP8 | 5.494538 |
| BF16 | 1.425015 |
| FP32 | 0.716964 |

FP4/FP8 scale layout·activation 변환·포화·반올림과 FP32 accumulation oracle가 필요하다. 전체 작업 MAC/s를 단일 native TOPS로 바꾸려면 각 형식의 처리율·이용률·엔진 배정이 먼저 정해져야 한다. 기존 INT8 weight 모드나 int8×int8 레인을 FP4/FP8 지원으로 대체 표시하지 않는다.

## 3. 시스템 계산 envelope

세 경우는 **명시한 비용 조합**이다. 실제 upstream 실행 trace가 아니다.

- **A: BF16/full-index/group8/concat 진단:** BF16 KV, 전체 index scan, group8에서 QK/AV용 KV 재읽기, reference의 prefix concat 논리 read/write 비용을 합친다. 실제 reference가 이 dataflow 그대로 실행된다고 주장하지 않는다.
- **B: packed/candidate/group8:** E29의 packed global/window/index 저장 가정, candidate-only index 계산, group8 두 KV pass, prefix concat 제거를 가정한다.
- **C: packed/candidate/group16:** B와 같은 행렬/index 작업에 attention 재사용 group만16으로 늘린다.

| context | A 작업 GMAC/token | B 작업 GMAC/token | A 집계 GB/token | B 집계 GB/token | C 집계 GB/token |
|---:|---:|---:|---:|---:|---:|
| 4,096 | 17.849647 | 17.849647 | 16.382704 | 15.864683 | 15.798229 |
| 32,768 | 18.613010 | 18.344575 | 18.133302 | 15.872899 | 15.806446 |
| 131,072 | 21.230256 | 19.351208 | 24.135351 | 15.889611 | 15.823158 |
| 1,048,576 | 45.657883 | 28.746449 | 80.154475 | 16.045587 | 15.979133 |

각 행은 matrix+attention+index MAC, 그리고 cold matrix+선택 KV+index+concat+Engram/embedding lookup byte를 별도 합산한다. attention은38개 global+window와2개 window-only 층을 쓴다. GB는10^9 B, GiB는2^30 B로 구분한다.

**누락 비용:** activation/score/KV append 및 기타 임시 배열 traffic, router/TopK/norm/sink/비선형/양자화 지연, host/storage/TP 통신, allocator·cache·반복 miss, 실제 의존 DAG의 지연이다. 논리 byte가 어느 메모리 경계를 통과하는지도 아직 실제 trace로 검증하지 않았다. cache/alias/concat 제거 여부에 따라 외부 물리 traffic은 바뀐다.

긴 context에서 indexer는 별도 연산 축이다. 1M의 full-index는27.917287424 GMAC, candidate 제안도11.005853696 GMAC/token이다. candidate 제안은 O(1) indexer가 아니며 encoder/초기 decoder의 전체 후보 순회가 남는다.

## 4. 성능 조건과 대역폭

B의1M·10 token/s 예에서는 아래 **집계 작업**이 필요하다.

- 행렬+attention+index 작업:287.464488960 GMAC/s. 형식별 행렬 작업률과 attention/index 작업률은 CSV에서 분리한다. 아직 실현 가능한 MAC 레인 수·clock으로 환산하지 않는다.
- 집계 유효 전송:160.455868160 GB/s. 이 byte가 외부 링크를 통과하고 유효 효율이80%이면 peak byte-rate 조건은**200.569835200 GB/s**다. 실제 시스템 달성 속도나 제품 규격이 아니다.

B의 context별10 token/s·효율80% 조건은 약198.31/198.41/198.62/200.57 GB/s다. token/s를1로 낮추면1/10,30으로 올리면3배가 된다. 72개 목표 가정 표는 [targets CSV](../prof/deepseek_requirement_targets.csv)에 있다.

cold matrix15.73 GB/token이 이 기준을 지배한다. cache 가정이 바뀌면 `Bmatrix×(1−byte_hit_rate)+기타byte`로 재계산해야 한다. expert ID와 weight cache hit/miss trace가 없으므로 임의의 hit율을 기본 요구사항에 넣지 않았다. capacity를 대역폭으로 나눈 값을 전체 latency로 보고하지 않는다.

## 5. 저장량·주소·on-chip 장부

| 항목 | 전사값/계산 |
|---|---:|
| 열거한 행렬 저장량 | 299.995619328 GB |
| Engram table 저장 가정 | 202.758032400 GB |
| embedding BF16 저장 가정 | 1.323827200 GB |
| **세 항목의 distinct 열거 합계** | **504.077478928 GB** |
| 1M global KV: packed / reference BF16 | 933,232,640 / 3,355,443,200 B |
| SWA 저장: packed / BF16 | 2,703,360 / 5,242,880 B |
| reference index score tensor 하나(1M) | 134,217,728 B |
| FP32 logits129280개 | 517,120 B (505 KiB) |

504.08 GB는 listed table이 서로 별개라는 가정의 **열거 합계**다. checkpoint 파일 크기, 검증된 resident 최솟값, 필수 DRAM 용량 또는 칩 내 SRAM 요구가 아니다. alias/weight tying/실제 runtime dtype·복사·누락 파라미터를 확인해야 하고 tiering/분산 저장을 결정해야 한다. Engram의 큰 저장량과 토큰당48×264=12,672 B lookup을 구분한다.

해당 distinct 합계를 하나의 byte address 공간에 놓으면39-bit가 필요하다. 현 GEMV의 X/W/Y address register는32-bit다(`acc/gemv_acc.sv`). 차기 descriptor의64-bit pointer 또는 분할/window 체계는 후보이며, RV32 CPU를 유지할 경우 host/accelerator 주소와 CPU window를 명확히 분리해야 한다. 이번에 address RTL을 바꾸지 않았다.

attention의 packed 후보는 E36 기준으로 **shared128/group8단일:120.94 KiB + 가정한 engine private32 KiB**, **shared256/group16이중:213.38 KiB + private64 KiB**다. imem/CPU/다른 operator를 포함한 chip 전체 장부가 아니며 실제 liveness·bank·fanout·WNS·면적을 검증하지 않았다. 전체 reference index score와 logits는 이 작은 SRAM에 동시에 상주시킬 수 없다.

TopK512의 score+ID 목록만 세면4 KiB지만, 이는 논리 목록 크기다. index query·부분 score·합산/정렬·double buffer까지 포함한 충분한 SRAM 설계 증거가 아니다. index streaming/score spill과 logits의 DDR 출력 또는 명시한 후처리 계약을 별도로 정의해야 한다. P5 착수 지시로 해석하지 않는다.

## 6. 행렬 엔진의 추가 요구

열거한 행렬의 최대 inner N은**20,480**(HC mix), 최대 output rows는**129,280**(LM head)다. 현 XBUF/YBUF512만으로 한 번에 처리되지 않는다. feature 축 타일은 고정한 operator별 oracle의 누적/반올림/scale 순서를 따라야 한다. E39에서 원본 FP4 kernel의 K32 scale 누적을 확인했으며 이를 단순 FP32 순차 합산과 동일시하지 않는다. E35의 AV640 검증을 FFN/projection N축 전체 검증으로 간주하지 않는다.

| tile | FP4 원본(scale 포함) | FP32로 전개한 weight |
|---|---:|---:|
| 16×512 | 4,352 B | 32 KiB |
| 64×512 | 17,408 B | 128 KiB |

64×512 tile을 FP4로 저장했다고 해서128 KiB FP32 전개 buffer가 사라지는 것은 아니다. full-tile decode와 streaming decode를 분리해 capacity/port/cycle을 세어야 한다. row16/feature512를 단순 CPU 명령으로 LM head에 적용하면 output8080조각×feature10조각=80,800명령이라는 예가 나온다. 이는 필수 명령 수가 아닌 해당 타일 방식의 예다. 기존 external-weight streaming처럼 다른 dataflow도 가능하므로 coarse descriptor/nested loop와 memory schedule을 함께 비교한다.

## 7. 요구사항·인수 조건

[기계 판독용 요구사항12개](../prof/deepseek_requirement_matrix.csv)는 모두 draft이며 RTL 승인 상태가 아니다.

| ID | 우선 | 요구사항 | 확정 전 필요한 근거 |
|---|---|---|---|
| R01 | P0 | 공식 revision/source·shape·dtype 고정 | config/model/kernel/Engram hash와 실행 shape 교차 |
| R02 | P0 | FP8 activation×FP4/FP8 weight·scale·반올림 | 원본 block32 및 dtype별 C oracle·HW bit-exact·모델 품질 |
| R03 | P0 | M/N tiling·dtype별 block/scale/partial sum | N20480·M129280·원본 block32 순서·경계/복원 |
| R04 | P0 | 주소 폭·window/descriptor | 4 GiB 경계·stride/bounds/overflow 변이 및 host mapping |
| R05 | P0 | 메모리 계층·cold/cache 공급 | 목표context/tps/batch·expert/cache trace·실제 link 효율 |
| R06 | P0 | attention online/BF16/sink/mask | 원본64행 tile oracle·640행64-head; E35 FP32는 별도 |
| R07 | P1 | shared/ingress/engine SRAM 분리 | operator liveness·ports·fanout·면적·주파수 |
| R08 | P1 | coarse command·의존성/전송 | nested tile 발행·RAW/fence·실제 overlap 검증 |
| R09 | P1 | full/candidate index·streaming TopK | 4K~1M 결과·traffic·mask 시점·중간값 장부 |
| R10 | P1 | Engram/embedding lookup 계층 | hash/locality/충돌·scale 주소·실제 cache 관측 |
| R11 | P1 | LM logits 저장/후처리 | full logits 또는 명시한 sampling/argmax 수치 계약 |
| R12 | P0 | 시스템 인수와 기존 회귀 | SW/HW 동일 golden·fault 검출·목표latency·기존120 MHz/DM 유지·quick |

P0는 착수 전 명세·근거를 고정할 순서이며 동시 RTL 구현 목록이 아니다. source·형식의 C 기준을 먼저 고정하고, 목표 성능/메모리 계층과 합의된 요구를 기준으로 최소 RTL 범위를 정한다. 기존 Stories의 D1 측정값이 DeepSeek의 FP4/FP8 정확도·expert 선택을 보장하지 않는다. 모델 품질과 kernel bit-exact는 분리해 검증한다.

## 8. 검증·남은 결정

```sh
python3 prof/check_deepseek_requirements.py
python3 prof/deepseek_requirements.py --out .scratch/deepseek_requirements
```

집계·형식별 소계·1M 독립 수치·주소 폭·tile scale·목표율·유효 효율 방향을 검사했다. head 재읽기 누락, concat read/write 누락, attention MAC 중복, 파라미터 table 누락, link 효율 역적용의 소스 변이5종을 검출했다. [envelope CSV](../prof/deepseek_requirement_envelopes.csv), [tile CSV](../prof/deepseek_requirement_tiles.csv), [집계 JSON](../prof/deepseek_requirement_summary.json), [실행 근거](../prof/deepseek_requirement_run.json), [raw](experiments/raw/deepseek_requirements_e37.out)로 재현한다.

**소유자 결정이 필요한 두 항목:** (1) 우선 검증할 context/token-s/batch 범위, (2) 파라미터 저장을 포함한 메모리 계층·시스템 경계. 결정 전까지는 위 곡선과12개 draft를 비교 기준으로 유지한다. 메모리 부품·core/레인 수·clock·면적·전력은 아직 선택하지 않는다.

현재 플랫폼의 역할은 component 측정·trace 재생·golden 교차다. E37은새다운로드없이산정했고E39에서승인된source7개를후속취득했다. RTL/공용firmware변경·모델/보드/합성실행은없다. quick은 이번에 재실행하지 않았고 E31의 동일 production 소스50/50은 이전 근거로 유지한다.

R01의E38준비/E39승인취득·정적결과는 [DEEPSEEK_SOURCE_AUDIT.md](DEEPSEEK_SOURCE_AUDIT.md) 참고. E38의 HEAD 메타데이터·합성 fixture 검사만으로 실제 source/hash/shape 검증을 완료한 것은 아니다.
