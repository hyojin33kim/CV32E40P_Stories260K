# DeepSeek Profile: 1차 정적 비용 분석

작성: 2026-12-06. 목적: 차기 가속기의 연산·메모리 요구량 산정.

후속 기존 RTL 타일·행 접근 측정은 [DEEPSEEK_TILE_RESULTS.md](DEEPSEEK_TILE_RESULTS.md) 참고(E30). 아래 완료/미실행 표기는 정적 분석 단계 E29의 범위를 설명한다.

## 결론

**우선 측정할 대상은 expert 가중치 공급, 혼합 정밀도 projection, indexer의 context별 비용이다.** 정수 MAC RTL을 먼저 만들 근거는 아직 없다. 현 플랫폼은 작은 타일과 주소 trace의 측정기로 사용한다.

아래 값은 **공식 코드 열람으로 만든 정적 계산**이다. 모델 실행·실제 trace·RTL 실행·보드 측정값이 아니다. decode의 행렬 연산 소계는 **16.130G MAC/token**, reference의 가중치를 토큰마다 새로 읽는 시나리오는 **15.730 GB/token**이다. attention/index 점수 연산, 임시 배열, 양자화와 비선형 연산은 이 소계 밖이다.

앞선 대화의 16B 활성 파라미터와 전부 4bit라는 가정으로 얻은 8 GB/token은 실제 혼합 정밀도와 scale·head 등을 반영하지 못한 개략값이다. 향후 산정은 연산별 표를 사용한다.

## 출처와 고정 revision

- 저장소: [공식 DeepSeek-V4.1-Flash](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash).
- Hub API에서 확인한 revision: `314113f8a7dadb388215396ba5fbee2c610a04d6`. 별도의 `-1017` 모델로 바꾸지 않는다.
- [inference/config.json](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/inference/config.json): 공개 모델의 shape. `ModelArgs`의 작은 기본값을 사용하지 않는다.
- [inference/model.py](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/inference/model.py): 연산·저장 형식. revision 지정 raw 페이지도 열람했다. 주요 위치: Linear 170~228, Engram 276~337, Compressor/Indexer 394~534, Attention 562~728, MoE 730~834, mHC/head 836~936, 실행 1140~1170.
- [inference/kernel.py](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/inference/kernel.py), [engram.py](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/inference/engram.py): `main` 페이지에서 열람. 이 두 파일의 revision 지정 본문과 파일 hash는 아직 교차 확인하지 않았다.
- [기술 보고서 v1](https://arxiv.org/html/2609.19969v1): 구조와 최적화 목표 대조. reference 코드와 배포 최적화의 비용을 구분한다.

소스·가중치를 로컬에 다운로드하거나 실행하지 않았다. 자체 계산기에는 필요한 수치와 공식을 작성했다. 따라서 source 파일 hash 확인과 실제 실행을 통한 shape 검증은 남아 있다.

## 조건·계산 규약

- 텍스트, batch 1, decode 1토큰, 짝수 context T. DSpark·vision 제외, tensor parallel 통신 제외.
- dim D=5120, FFN F=2304, backbone L=40, routed E=384 중 K=6, shared=1. Q=64 heads × 512, q-rank=1280, output=8 groups × rank 1024, vocab=129280, HC=4.
- MAC 1개는 곱셈과 덧셈 한 쌍이다. 행렬 FLOP 표기가 필요하면 2×MAC로 환산하며 정밀도별 가중 FLOP와 섞지 않는다.
- `M×N` GEMV 비용은 MN MAC. 전체 저장 copies와 토큰당 실행 calls를 별도로 센다.
- reference의 FP4 행렬 byte 수: `M×ceil(N/2) + M×ceil(N/32)`; FP8은 `MN + ceil(M/32)×ceil(N/32)`. scale 포함, 정렬 padding은 제외.
- BF16 기본 활성값을 가정한다. router는 BF16 파라미터를 FP32로 변환하여 계산하고 head·HC 등은 FP32 연산을 별도로 표시한다.
- cold weight traffic은 모든 호출이 해당 가중치를 외부에서 읽는 시나리오다. cache·상주·재사용·bus 정렬·요청 증폭을 반영한 실제 traffic이 아니다.

## 연산 DAG와 행렬 소계

입력 embedding/Engram hash → 각 층에서 필요 시 Engram 조회·projection → mHC/RMS → Q/SWA-KV → 필요 시 압축 KV·indexer → sparse attention → grouped output → mHC/RMS → router → selected/shared FFN → mHC → 최종 norm/head.

행렬별 M/N·calls·copies·dtype·bytes는 [CSV](../prof/deepseek_matrix_inventory.csv)가 원본이다. 아래는 계산 결과를 묶은 것이다.

| 행렬군 | GMAC/token | 주의 |
|---|---:|---|
| routed/shared FFN | 9.909043 | 전체 expert 저장량과 선택된 expert 실행량을 구분 |
| attention projection | 5.064622 | grouped `o_a`를 전체 dense 행렬로 세면 과대 산정 |
| router | 0.078643 | Top-K·softplus·sqrt·FP32 변환 비용은 별도 |
| compressor | 0.018350 | ratio 2의 gate 포함, 짝수 T에서 key 생성 |
| index projection | 0.043516 | 실제 context 점수 계산은 아래 표에 별도 |
| Engram projection | 0.314573 | lookup 용량과 projection MAC를 구분 |
| HC mix projection | 0.039322 | Sinkhorn·잔차 mixing·reduction 제외 |
| LM head | 0.661914 | reference는 FP32 상주, logits 517,120 B |
| **소계** | **16.129982** | 비선형·attention/index 점수 연산 제외 |

reference 형식의 cold 행렬 가중치 읽기 소계: **15,729,942,528 B/token**. 그중 routed FP4가 약 4.51 GB이므로 가중치 전체를 FP4로 보면 안 된다. 열거한 행렬의 상주량은 299,995,619,328 B이다. 이는 checkpoint 파일 크기나 모델 전체 파라미터 수가 아니다.

Engram 표는 202,758,032,400 B(FP8 row+scale 계산), 토큰당 48개 row 조회는 **12,672 B**다. 큰 용량이 큰 토큰당 순차 전송량을 뜻하지 않는다. 실제 주소의 국소성은 입력 토큰과 hash에서 확인해야 한다. embedding은 BF16 가정에서 1,323,827,200 B 상주, 행 하나 조회는 10,240 B다. norm·bias·sink·패딩·allocator·draft·vision을 제외한 부분합으로만 사용한다.

## KV 용량과 indexer 비용

packed KV는 차기 구조의 **가정**이다. main entry=512 FP4+scale/16=288 B, index entry=128 FP4+scale/32=68 B. KV source가 encoder 3개(ratio 2), decoder 1개(ratio 1)이므로 용량은 `(3 floor(T/2)+T)×356`, 짝수 T에서 **890T B**이다. 이는 global KV만이며 SWA·임시 배열·batch는 별도다.

| T | packed global KV MiB | reference global KV MiB | reference index GMAC | candidate만 계산 시 GMAC |
|---:|---:|---:|---:|---:|
| 128 | 0.109 | 0.391 | 0.003408 | 0.003408 |
| 4,096 | 3.477 | 12.500 | 0.109052 | 0.109052 |
| 32,768 | 27.813 | 100.000 | 0.872415 | 0.603980 |
| 131,072 | 111.250 | 400.000 | 3.489661 | 1.610613 |
| 1,048,576 | 890.000 | 3200.000 | 27.917287 | 11.005854 |

reference index dot-product MAC=`4096×(3 floor(T/2)+5T)`.
candidate만 계산하는 설계 가정은 `4096×(3 floor(T/2)+T+4 min(T,16384))`다. 첫 decoder indexer와 encoder는 전체 후보를 순회하므로 모델 전체의 비용이 context와 무관해지는 것은 아니다.

SWA capacity는 packed FP8+scale 가정 2,703,360 B, reference BF16 5,242,880 B(batch 1, 40층)다. 양자화 후 BF16로 되돌려 저장하는 reference를 실제 packed 메모리로 해석하지 않는다.

attention QK+AV는 `2×64×512×[40 min(T,128)+18 min(512,floor(T/2))+20 min(512,T)]` MAC이다. T≥1024에서는 약 **1.6106G MAC/token**으로 포화한다. selected main KV와 SWA를 head 간 한 번씩 공유하고 층 간에는 재사용하지 않는 packed 시나리오는 **8,306,688 B/token**이다. indexer 읽기와 쓰기, cache miss·burst 증폭은 별도다.

## reference를 그대로 profile할 때 생기는 차이

1. **양자화 표현과 실제 저장 dtype**: compressed/index KV는 저정밀도 값을 흉내 낸 BF16 배열이다. 890 B/token을 reference의 실제 allocation으로 사용할 수 없다.
2. **candidate mask 시점**: reference `Indexer.forward`는 전체 context의 점수를 먼저 계산한다. 차기 구조에서 candidate만 gather해 계산하는 경우와 별도 행으로 유지한다.
3. **KV 전체 연결 임시 배열**: `Attention.forward`의 `torch.cat`은 각 CSA2 층마다 전체 compressed prefix를 복사한다. 압축 부분의 입력 읽기+출력 쓰기만 세면 T=1M에서 **62,277,025,792 B/token**이다. 실제 장치에서 실행해 측정한 값은 아니며 window·allocator 비용도 빠져 있다. sparse selected KV 읽기와 중복 없이 별도 traffic 항목으로 둔다.
4. **CED prefill**: reference backbone forward는 40층을 순회한다. 논문의 decoder bounded replay 최적화가 적용된 prefill 비용을 이 경로의 실행 시간으로 대체하지 않는다. 현재 분석은 decode만 수치화했다.
5. **checkpoint와 runtime**: `wo_a` BF16, head FP32, ratio-2 compressor FP32 등 reference의 승격·변환으로 상주량과 파일 byte 수가 달라질 수 있다.

## 현재 플랫폼과의 차이 및 다음 측정

현재 4레인·120 MHz의 이상적 0.48 GMAC/s와 128bit AXI의 1.92 GB/s는 포트·연산의 이론 상한이다. 실제 sustained 성능은 현재 커밋에서 다시 측정해야 한다. 위 행렬 소계만 나누면 연산 33.60초, cold weight transfer 8.19초가 나오지만 두 값을 더하거나 이를 전체 모델 token/s로 보고하지 않는다.

`XBUF/YBUF=512`에는 D=5120, F=2304, q-rank=1280 등이 맞지 않는다. 먼저 기존 한계 안의 타일과 메모리 접근만 측정하고, N축 타일의 부분합 유지·양자화·rounding은 지원 비용으로 별도 산정한다. 기존 fp32 fmul+fadd 순서의 bit-exact 기준을 임의로 바꾸지 않는다.

| 우선 | 시험 | sweep·관측값 | 분석 목적 |
|---|---|---|---|
| 1 | expert/projection 타일 | M/N, FP32/W8 현재 모드, DDR 지연·요청 수, busy/stall/bytes | 기존 엔진·DDR 모델의 실효율 기준점 |
| 2 | selected KV gather | T, 주소 정렬·국소성, query head 재사용 | useful bytes와 bus bytes의 차이 |
| 3 | index scan vs candidate gather | T=4K/32K/128K/1M, candidate=16K 이하 | 긴 context에서 메모리·연산 증가율 |
| 4 | Engram lookup | 48 요청×264 B, 동시 요청 수·cache hit 가정 | 용량·대역폭보다 지연과 선행 조회 효과 |

trace 공통 필드: workload/revision, 실제/합성 구분, token/layer/op ID, source·dependency ID, 주소·범위, logical dtype와 storage dtype, useful bytes와 실제 전송 bytes, cache 상태, 발행/완료 시점, seed 또는 입력 식별자. read-after-write와 source layer→consumer 관계를 지킨다. 순차 trace를 임의로 reorder해 이득으로 보고하지 않는다.

실제 trace가 없으므로 expert hit율과 희소 index 분포는 미확인이다. 합성 trace에서는 cold/uniform, hot-set, 연속/불연속 접근을 분리하고 실측 분포라고 부르지 않는다. Prefill은 chunk 길이에 따른 GEMM 재사용·decoder replay·prompt cache 조건을 별도 분석하는 다음 항목이다.

활성값 한 벡터의 규모: HC residual BF16 40 KiB, Q BF16 64 KiB, logits FP32 505 KiB. 이것들은 동시 liveness를 분석한 peak SRAM 값이 아니다. reference의 1M index score 중간 배열 하나는 FP32 128 MiB이므로 streaming reduction/Top-K 비용을 반드시 별도 설계 항목으로 둔다.

## 재현·완료 상태

```sh
python3 prof/deepseek_budget.py --check --csv prof/deepseek_matrix_inventory.csv
python3 prof/check_deepseek_budget.py
```

- 완료: revision 기록, 연산 DAG·행렬 CSV, context별 정적 계산, reference/최적화 차이, 시험·trace 항목 정의.
- 계산 검증: 독립 그룹 합계·padding·경계 검사와 scale 누락/expert 수/grouped output 오류 주입 3종 검출(E29, V-DP1). upstream 코드와의 수치·shape 실행 비교가 아니다.
- 미완료: source hash 확인, 실제 trace, prefill 비용표, RTL 타일 실측, 차기 구조의 면적·전력·timing 평가.
- 미실행: 모델·GPU·RTL 실행, quick 회귀. RTL·펌웨어 변경은 없다. 기존 P5·V-G6는 보류 유지.
- openpyxl 3.1.5와 et-xmlfile 2.0.0만 사용자 승인 후 저장소 밖 새 임시 가상환경에 설치했다(wheel 합계 268,969 B). 새 source·가중치 다운로드는 하지 않았다.
