# DeepSeek 수치 계약 — 로드맵 2번 검토본

2026-12-15. 기준 `de2d3dd`(산술 RTL 기준 `7e3b3cb`), 로컬 `profile/deepseek-numeric-contract-review`.
**현재 구현한 CPU 수치 후보의 계약을 정리했다. GPU 원본 동등성/R02와 최종 정책 채택은 미완료다.**
1번의 [chip 경계 검토본](DEEPSEEK_CHIP_CORE_BOUNDARY.md) 다음 단계다. 새로운 산술 RTL이나 허용오차를 도입하지 않는다.

## 1. 결론과 사용 범위

권고는 **현재 RTL의 계산 순서·변환 경계를 추적 가능한 후보 계약으로 유지**하는 것이다.
원본 backend의 reduction/FTZ/cast/exp와 대조한 뒤 소유자가 정책을 결정한다.
FP32라는 이름만으로 순서 변경·FMA·scale 재결합·중간 BF16 변환을 허용하지 않는다.

| 구분 | 현재 상태 | 이 문서로 허용되는 판단 |
|---|---|---|
| CPU 후보 계약 | E40/E52/E74와 E78~E80에 구현·기록 존재 | 입력·중간값·순서·저장 형식의 통합 경계를 검토할 수 있음 |
| RTL↔CPU 후보 | 기존 E78~E80 선택 fixture/변이 시험 기록 존재 | 해당 사례·구성 범위의 후보 구현 근거. 전체 입력 전수 증명 아님 |
| GPU 원본↔CPU/RTL | 미대조, R02 open | 원본 bit-exact/최종 정확도 기준으로 승격 불가 |
| model graph·TP·quantizer 등 | 미구현/미검증 항목 존재 | matrix/attention 후보만으로 전체 연산 반영 완료 선언 불가 |

주요 위험은 면적/처리율 개선 과정에서 수치 순서를 바꾸거나, 아직 구현하지 않은 cast/quantizer를
같은 형식이라는 이유로 검증된 것으로 간주하는 것이다. 원본과 차이가 나면 후보 RTL 수정 또는
제품 정확도 기준의 재검토가 필요하다. 지금 tolerance를 자동 승인하지 않는다.

## 2. 공통 표기·변환 계약

`F32(op)`는 해당 연산마다 FP32 RNE로 반올림한 결과, `B16(x)`는 BF16 RNE 변환이다.
코드 decoder로 FP32에 정확히 확장하는 것과 BF16/FP8로 새로 양자화하는 것은 다르다.

| 항목 | 현재 후보 | 예외·주의 | 구현/근거 |
|---|---|---|---|
| FP8 | E4M3FN. 최대 유한448, 최소 양수2^-9, 부호 보존 zero | 하위7bit=127은 NaN. 활성 matrix 입력에서는 거부 | `r1_numeric_pkg.e4m3`, `r1_matrix_math.decode8` |
| FP4 | E2M1의16 code, 최대 유한6, 최소 양수1/2, ±0 | low nibble first 후보. code8은 -0; 원본 loader의 zero 처리는 미대조 | `r0_fp4_decoder.sv`, E40/E71 |
| FP4-expanded | E2M1→E4M3로 값 보존. abs-code `{00,30,38,3c,40,44,48,4c}` | 임의 E4M3 weight 허용 경로와 구분. scale 소유권은 계속 row/K32 | `r1_matrix_math.expanded4` |
| E8M0 scale | code0..254 → `2^(code−127)`; code0은 FP32 `0x00400000` | zero가 아님. code255는 활성 scale에서 거부. helper 단독보다 caller guard가 계약을 완성 | `r1_numeric_pkg.e8m0`, matrix/dense consumer |
| BF16 입력 확장 | `{bf16_bits,16'b0}` | finite BF16만 matrix/attention 활성 입력으로 수용. router activation은 FP32 유지 | `r1_dense_consumer.sv`, `attention_online64.sv` |
| FP32 MUL/ADD/SUB | RNE, 별도 연산. matrix는 fused MAC을 사용하지 않음 | 연산별 중간 rounding 존재. 수치 exception flags를 architectural 출력으로 제공하지 않음 | `r1_fp32_unit.sv`, `r1_matrix_math.sv` |
| FP32→BF16 | NaN 외에는 `(u+0x7fff+((u>>16)&1))>>16` | ties-to-even, 유한 overflow·subnormal·±0 처리. NaN은 upper bits의 quiet bit를 설정하며 payload/sign 동일성은 보장하지 않음 | `r1_numeric_pkg.bf16`, `r1_matrix_math.bf16_rne` |

RNE BF16 tie 처리와 NaN payload 문제를 분리한다. 내부 CPU/RTL 시험의 NaN 분류 일치는
GPU qualification의 raw bit 일치와 다르다. GPU 비교 parser는 NaN raw bit 차이도 mismatch로 남긴다.
gradual-underflow를 검토하는 후보이며, 원본 GPU FTZ/DAZ 정책과 일치한다고 단정하지 않는다.
E4M3/FP4 raw 유한 단일 product는 정확히 FP32 표현 가능하지만, 누적/scale은 그렇지 않다.

## 3. 연산별 계약표

| ID | 연산·입력 | 곱셈·누적 순서 | scale·출력 변환 | 현재 구현·남은 gate |
|---|---|---|---|---|
| N01 | FP8×FP4: X=E4M3, W=E2M1-expanded E4M3 | row마다 K 증가 순서. K32 raw +0에서 separate FP32 MUL→ADD | raw→activation E8M0→row/K32 weight E8M0→FP32 outer partial. 최종 K에서만 BF16 | E78 RTL/CPU 후보. GPU reduction/scale 재결합·FTZ 미대조 |
| N02 | FP8×FP8: X/W=E4M3 | K32마다 raw +0, separate FP32 MUL→ADD | activation K32 scale→weight 32행×32K 공유 scale→FP32 outer partial→최종 BF16 | E79 fmt0. FP4 row scale과 호환 불가. GPU GEMM 미대조 |
| N03 | BF16×BF16 matrix | FP32로 확장한 뒤 K 증가 순서 MUL→ADD. K32에서도 total 유지 | quant scale 없음. K512 checkpoint FP32 유지, 최종 K에서 BF16 | E79 fmt1. GPU BF16 GEMM reduction/FMA 미대조 |
| N04 | router FP32×BF16 | X FP32 유지, W만 FP32 확장. 전체 K 순서 MUL→ADD | scale 없음, FP32 output/partial 유지. BF16 output 경로 사용 안 함 | E79 fmt2. router TopK/tie·원본 matmul 정책 별도 |
| N05 | attention QK: BF16 Q·latent KV | dimension 증가 순서 FP32 MUL→ADD 후 supplied scale 곱 | scale은 caller가 제공하는 finite positive FP32 `1/sqrt(dim)` 후보. score FP32 | E80. sqrt 회로 없음. GPU QK/reduction/scale 계산 미대조 |
| N06 | online64 max·probability·denominator | 64행마다 max 갱신, alpha rescale, probability FP32 합 | denominator는 FP32 probability 사용. AV용 probability만 BF16 RNE | E80. block32로 교체 금지; exp/reduce/FTZ 원본 미대조 |
| N07 | attention AV | 이전 FP32 accumulator×alpha 후, 행 증가 순서 BF16 probability×BF16 latent KV를 FP32 MUL→ADD | QK와 같은 latent KV 사용. output accumulator FP32 | E80. 별도 K/V tensor를 받는 범용 attention API 아님 |
| N08 | sink·divide·attention output | 마지막에 `exp(sink−max)`를 denominator에 더함. FP32 divide | sink는 numerator에 기여하지 않음. divide 후 BF16 RNE | 기존 `vfu_lane` 실제 exp/subexp/divide 재사용. reciprocal multiply로 대체한 것 아님 |
| N09 | BF16→FP8 activation quantizer | group32 absmax, floor1e-4, ceil-power-of-two E8M0 후보 | clamp±448/RNE 후보 | E40 CPU만 있음. activation quantizer RTL·backend cast 미완료 |
| N10 | indexer FP4 quantizer | BF16 group32, floor `6×2^-126`, E8M0 scale 후보 | clamp±6/RNE·pack 후보 | E40 CPU만 있음. sparse index RTL/FW·원본 cast 미완료 |
| N11 | compressed KV FP4 quant/dequant | BF16 group16, floor `6×2^-9`, E4M3 scale 후보 | clamp±6/RNE·BF16 dequant; scale overflow 거부 | E40 CPU만 있음. E80은 BF16 KV 입력이므로 packed KV decoder 경로 아님 |
| N12 | norm/RoPE/SiLU/residual/HC | 모델별 연산 순서·축·epsilon·cast 경계를 별도 확정해야 함 | primitive 존재만으로 전체 tensor 수치 계약을 대신하지 않음 | 기존 VFU 재사용 후보. DeepSeek graph 연결/원본 동등성 미완료 |
| N13 | TopK/sparse index/lookup | mask·tie·NaN·ordering·hash와 선택 index를 검증해야 함 | 값의 오차뿐 아니라 선택 ID·순서의 변경을 관찰 | chip 내부 FW/RTL 신규. 후보-only score와 source full-index 차이 미확정 |
| N14 | tensor-parallel collective | 실제 FP32/BF16 reduction·tile 순서·cast/publication 위치 결정 필요 | reduce/broadcast 중간 rounding은 local GEMM과 별도 계약 | E75 opaque u32 소프트웨어 모델은 floating-point collective 검증 아님 |

## 4. 누적식과 checkpoint

### 4.1 양자화 matrix N01/N02

각 행 r, K32 block b에서:

```text
raw = +0.0f
for k = 32*b .. 32*b+31:
    product = F32(decode(X[k]) * decode(W[r,k]))
    raw     = F32(raw + product)
scaled = F32(raw * decode(sa[b]))
scaled = F32(scaled * decode(sw[r,b]))
total  = F32(total + scaled)
```

N02의 `sw[r,b]`는 실제로 global `floor(r/32)` block의 scale을 공유한다.
source scale stride는 full N 기준 `(global_row//32)*(full_N//32)+global_K//32`다.
M16/K-tail에서도 source stride를 tile K로 바꾸지 않는다. N01은 row마다 별도 scale이다.
scale exponent를 먼저 합치거나 `raw*(sa*sw)`로 바꾸면 중간 overflow/underflow가 달라질 수 있다.

### 4.2 비양자화 matrix N03/N04

```text
total = previous_FP32_checkpoint_or_positive_zero
for k in increasing_K_order:
    product = F32(X_as_FP32[k] * W_as_FP32[r,k])
    total   = F32(total + product)
```

K32 raw reset/scale 단계가 없다. K512는 저장/스케줄 경계이며 수치 reset이나 BF16 cast 경계가 아니다.
비최종 결과는 FP32로 유지하고, 최종 N03만 BF16으로 변환한다. router는 최종에도 FP32다.
첫 checkpoint는 +0 bit pattern이어야 하며 다음 tile은 이전 partial과 key/generation/offset이 일치해야 한다.
구체적인 lineage/lease 검사는 [E79 문서](DEEPSEEK_DENSE_ATTENTION_RTL.md)를 따른다.

### 4.3 attention N05~N08

```text
score_i = F32(serial_FP32_QK_dot_i * supplied_scale)
new_max = max(previous_max, valid_scores_in_next_64_rows)
alpha   = candidate_expf(F32(previous_max - new_max))
p_i     = candidate_expf(F32(score_i - new_max))
psum    = serial_FP32_sum(p_0 .. p_63)
den     = F32(F32(previous_den * alpha) + psum)
av[d]   = F32(previous_av[d] * alpha)
for i in increasing_row_order where valid_i:
    av[d] = F32(av[d] + F32(FP32(B16(p_i)) * FP32(KV_i[d])))
after_all_tiles:
    den    = F32(den + candidate_expf(F32(sink - max)))
    out[d] = B16(FP32_divide(av[d], den))
```

`candidate_expf`는 E80에서 기존 `vfu_lane`의 fdlibm/Picolibc 순서를 뜻한다. GPU `exp`/`exp2`,
host glibc `expf`, reciprocal approximate와 동일하다는 뜻이 아니다.
max 초기값은 RTL bit pattern `0xf149f2ca`(약 -1e30)이며 -Inf로 임의 치환하지 않는다.
mask/tail score는 -Inf, AV는 해당 행을 건너뛰며 denominator용 확률 처리는 64행 순서를 유지한다.
`max32`의 ±0 tie는 둘 다 음수일 때만 -0을 선택한다. 입력 finite guard와 score overflow guard가 있다.
empty/all-masked 시험 근거는 존재하지만 모든 sink/극단값 조합의 예외 정책을 증명한 것은 아니다.

현재 RTL은 dim1..512, local pool1..640행, count0..640, index=-1(mask) 또는 유효 local row만 받는다.
중복 index는 입력 순서대로 반복 기여한다. 전역1M context·sparse 선택·압축 KV 주소 변환은 이 계약 밖의 미완료 경로다.

## 5. 입력 오류와 산술 예외를 구분

| 상황 | 현재 후보 동작/관찰 | 후속 계약에서 지킬 점 |
|---|---|---|
| 활성 입력 NaN/Inf | FP8 NaN, BF16/FP32 exponent255, E8M0 scale255 등을 guard에서 거부 | finite 입력에서 연산 중 발생하는 Inf/NaN과 구분 |
| 비활성 padding | 유효 row/K/scale만 검사·계산. padding NaN/255는 무시 | E78의 whole-word padding 검사 결함 수정/변이 검출 근거 유지 |
| matrix 중간 overflow·Inf 상쇄 | FP32 중간 결과가 Inf/NaN으로 이어질 수 있음 | 입력 finite를 출력 finite 보장으로 해석하지 않음 |
| attention score overflow | 비유한 scaled score면 fault/drain | matrix와 동일한 예외 결과 정책이라고 묶지 않음 |
| BF16 rounding·subnormal | 후보 RNE/gradual-underflow 경로를 보존 | FTZ·조기 BF16·payload 변경은 별도 비교와 정책 결정 필요 |
| exception flags | 새 산술 unit은 FPU status를 architectural 출력으로 노출하지 않음 | IEEE flag 가시성이 제품 요구면 CSR/FW/시험을 별도 추가 |
| stop/cancel | 결과/partial commit 차단, offered native 요청/응답과 전용 VFU drain, held 결과 discard | 취소된 partial을 다음 checkpoint로 재사용하지 않음. 수치 성공과 protocol 성공 모두 필요 |

## 6. 이미 확인한 민감도와 검증 근거

아래 수치는 기존 기록을 옮긴 것이다. 이번 문서 작업에서 시험을 다시 실행한 결과가 아니다.

| 정책 변경 반례(E52) | 기존 C 후보 BF16 | 대안 BF16 | 의미 |
|---|---|---|---|
| serial K32 → balanced tree | `0x3a80` | `0x0000` | reduction 순서 변경으로 값 변화 |
| scale 중간 overflow 재결합 | `0x7f80` | `0x44c0` | sequential scale과 exponent 결합 차이 |
| scaled contribution FTZ | `0x0002` | `0x0000` | 작은 기여도 보존 여부 차이 |
| online64 → online32 | `0x40b8` | `0x40b7` | tile 경계 변경으로 값 변화 |
| denominator에 BF16 probability 사용 | `0x40b1` | `0x40b0` | denominator/AV cast 공유로 값 변화 |

위 대안은 GPU 실측값이 아니다. E52 attention 반례는 host-exp CPU 후보의 기록이며,
E80 fdlibm variant에 동일한 raw 결과를 새로 확인했다고 주장하지 않는다.
raw exact-sum FP4 K32 28bit / FP8 K32 42bit는 mathematical bound다.
이를 채택 accumulator 폭이나 직렬 FP32와 동등한 reduction 방식으로 확정하지 않는다.

| 근거 | 과거 실행 범위 | 이번 사용의 한계 |
|---|---|---|
| E78 | C O0/O2/Fraction279사례·4234행, finite product4064쌍, RTL 연결128회, 변이9종 | FP4 subset·선택 fixture. 원본 GPU 대조 아님 |
| E79 | C O0/O2/Fraction65matrix·77tile·275rowtile, native308/R0연결308, 변이11종 | FP8/BF16/router 후보. 실제 SRAM/DDR/CPU 통합 아님 |
| E80 | 21head·1233 BF16 output, RTL84head, 변이9종 | host/Python BF16 차이0은 선택 입력 결과. host FP32 denominator 최대 상대차 `1.0083987515e-7`은 tolerance 승인 아님 |
| E41/E74 | 기존 GPU 비교용37 + 보충17 CPU 사례/비교 절차 | 실제 GPU 실행 아님. 기존 adapter에 FP8×FP8 없음, 보충17 GPU adapter 미완료 |

현재 checkout과 E78 source42개, E79/E80 각각94개 SHA256이 일치함을 정적으로 확인했다.
동일 source라는 사실은 테스트 재실행, GPU golden, 실제 chip timing/성능의 증거가 아니다.
재현 명령과 raw/JSON은 기존 [E78](DEEPSEEK_MATRIX_ARITHMETIC_RTL.md),
[E79/E80](DEEPSEEK_DENSE_ATTENTION_RTL.md), [qualification](DEEPSEEK_NUMERIC_QUALIFICATION.md)에 있다.

## 7. 미확정 gate와 닫는 순서

| ID | 열린 항목 | 필요한 증거·결정 | 현재 처리 |
|---|---|---|---|
| G01 | 원본 revision/source·실행 환경 | E39 기록 revision/hash 재감사, 원본 커널 compile/run smoke·실행 로그 | GPU 환경 없음. source 취득/설치/유료 작업은 수행하지 않음 |
| G02 | cast·FP4 pack·NaN·FTZ | 기존37+보충17 및 E78~80 경계 입력을 실제 원본에 전달, raw bit·중간값 대조 | 활성 guard/CPU 후보만 유지. 허용오차 임의 설정 금지 |
| G03 | GEMM reduction·FMA·scale | FP4/FP8/BF16/router를 각각 대조. K32·K512 checkpoint·tail 포함 | 현재 serial separate MUL/ADD 후보와 원본 차이 분류 |
| G04 | attention exp/reduction·sink·divide | online64·max/den/AV checkpoint와 raw output, mask/empty/sink 극단값 포함 | fdlibm CPU 후보는 GPU 대용 아님 |
| G05 | 새 경로 adapter·fixture coverage | 보충17 GPU adapter 구현, BF16/router/quantizer/TP 등 빠진 경로의 비교 입력 추가 | 기존37+17만으로 전체 N01~N14 지원 선언 금지 |
| G06 | graph·TopK·TP 최종 정확도 | 선택 ID·순서·logits·token 및 실제 tensor lifetime/precision 검증 | kernel bit 비교와 전체 모델 품질/정확도는 별도 |
| G07 | 정책 채택 | 차이 원인·정확도/처리율 tradeoff를 검토해 소유자가 후보 수정/정책 결정 | `R02_closed=false`, 최종 numerical policy 미선택 |

권고 순서는 원본 실행 환경 확보→source/adapter 확인→kernel 대조→차이 분류→정책 결정이다.
CPU 후보 자체와의 bit-exact 기준은 유지하되, GPU 대조에서 차이가 나왔다고 자동으로 tolerance를 넓히지 않는다.
불일치가 있으면 input/FP32 product/raw/scale/partial 또는 score/max/den/AV를 단계별로 보관해 최초 차이를 찾는다.
metadata 자기기입만으로 실제 GPU 실행을 입증하지 않는다.

## 8. 단계 완료 상태와 다음 행동

- **완료:** N01~N14 입력·연산·변환·예외·근거와 G01~G07 미확정 항목을 정리한 계약 검토본.
- **미완료:** 원본 GPU 대조/adapter 확장, 수치 정책 최종 채택, quantizer/nonmatrix/TopK/TP의 전체 구현·검증.
- **이번 미실행:** RTL/FW 변경, 새 수치 시험·quick, GPU·합성·보드·전체 모델. 과거 결과를 새 결과로 재등록하지 않는다.
- **다음 행동:** GPU gate를 열린 상태로 유지하고 3번 SRAM의 buffer 수명·bank/port·latency·ECC 검토로 진행한다.
  SRAM 저장 역할은 검토할 수 있지만, 수치 정책 변화로 필요한 partial/probability/scale 형식이 바뀌면 재산정한다.

연산별 표는 [CSV](../prof/deepseek_numeric_contract_review.csv)로도 제공한다.
