# DeepSeek 수치 계약·누적 폭·변환 민감도 — E52

2026-12-09. 사용자 지시: **합성은 나중에 하고 Profile 우선**. 합성/신규 RTL/GPU/다운로드/설치 없이 기존 승인 source7개와 독립 C 후보를 이용했다. 기준 main89fe4a1(E50), branch `profile/deepseek-numeric-analysis`. DDR 준비 PR47과 독립인 분석 변경이다. 진행 중 소유자가 PR47을 main737cf8a에 병합하여 그 결과를 분석 브랜치에도 반영하고 E51/E52 검증표·실험 기록을 함께 재생성했다. 합성 보류 지시는 유지한다.

**결론:** 연산량을 레인 수로 바꾸기 전에 K32 scale·누적 순서와 online64 attention의 수치 계약을 고정해야 한다. 저장 형식만 같다고 출력이 같지는 않다. source AST에서 관측한11개 조건과 CPU 후보 반례5개를 추가했고, **R02 원본 backend 동등성은 여전히 미완료**다. E40/E41의 후보나 비교 준비를 GPU golden으로 승격하지 않는다.

## 1. 고정할 경계와 아직 모르는 것

| 경로 | 고정 source에서 관측한 조건 | C 후보·HW 검토에서 남은 gate |
|---|---|---|
| activation / scale | model group32·E8M0·absmax floor1e-4 | RNE/SAT/NaN/FTZ의 실제 backend cast 확인 |
| FP8×FP4 | K32 GEMM 후 activation/weight scale 적용, 별도 outer accumulator, K32 임시 합계 clear | TensorCore K32 reduction tree·scale 연산 재결합/FMA·예외 처리 |
| FP4 입력 변환 | FP4→FP32→FP8 | 유한16개 코드는 C 정책에서 값과 signed zero 보존; 실제 packed loader/cast 대조는 별도 |
| FP8×FP8 | source는 block32/128 지원, model은32 선택 | E40 C 후보에 이 GEMM 경로가 없음. 전체 projection 지원으로 세지 않음 |
| online attention | 64행마다 max 갱신·rescale, FP32 score/output accumulator | GEMM/reduce 순서·exp lowering·FP32 contraction/FTZ |
| 확률과 denominator | denominator는 FP32 probability 합, AV 입력은 BF16 probability | 두 경로의 반올림 지점을 합치면 안 됨 |
| sink / output | sink는 마지막 denominator에 더하고 BF16 output 저장 | sink·output cast의 backend 일치 |

근거는 `prof/deepseek_numeric_gate_contracts.csv`다. AST 검사는 **원본을 import/실행하지 않는다**. `T.gemm/T.reduce_sum/T.exp` 선언으로 실제 생성 명령·누적 tree·오차를 확정할 수 없다. 원본의 dtype 선언과 hardware 연산의 정확도는 구분한다.

## 2. 유한 raw dot의 정확한 누적 폭 — 계산·전수 확인

FP8 E4M3의 최소 양수는2^-9, 최대448이고 FP4 E2M1은 각각1/2,6이다. 모든 유한 입력 조합 **68580쌍**(FP8×FP4 4064 + FP8×FP8 64516)을 C decode와 유리수 식으로 대조했다. 각 raw product는 FP32에 정확하게 표현된다. 이 범위의 단일 product 자체에는 underflow/overflow가 없다.

| raw dot | 공통 quantum | K32 exact signed 폭 | K128 exact signed 폭 |
|---|---|---:|---:|
| FP8×FP4 | 2^-10 | **28bit** | 30bit |
| FP8×FP8 | 2^-18 | **42bit** | 44bit |

폭은 모든 항의 부호가 같고 최대값일 때의 bound를 포함하는 최소 signed integer 폭이다. FP8×FP4 K32의 최대 절댓값은86016, quantum 단위88080384다. 27bit signed에는 들어가지 않고28bit에는 들어간다.

**용도 제한:** scale 적용 전 유한 mathematical exact-sum의 fixed-point 표현 폭이다. scale·cross-block 합산·저장·signed-zero encoding·bank·pipeline·면적은 포함하지 않는다. K128 FP4는 가상 합산 범위이며 원본 FP4 GEMM의 K32를 대체하는 안이 아니다. 28bit exact sum을 마지막 한 번 FP32로 반올림하는 방식은 FP32 serial/tree reduction과 다를 수 있으므로 **28bit가 확정 HW 규격이라는 뜻이 아니다**. raw product가 정확해도 누적은 순서에 의존한다.

## 3. 실제로 결과가 달라진 synthetic 반례

출력은 BF16 encoding이다. 왼쪽은 E40 C 후보(O0/O2 일치), 오른쪽은 명시적으로 바꾼 CPU 대안 정책이다. **오른쪽을 GPU 동작이라고 가정하지 않는다.** 실제 모델 trace나 빈도·품질 영향도 아니다.

| 반례 | C 후보 | 대안 | 의미 |
|---|---:|---:|---|
| K32 serial→balanced tree | 0x3a80 (2^-10) | 0x0000 | raw dot reduction 순서를 고정해야 함 |
| scale 중간 overflow | 0x7f80 (+Inf) | 0x44c0 (1536) | `raw×sa×sw`와 scale 지수 먼저 결합이 다를 수 있음 |
| scaled contribution FTZ | 0x0002 (2^-132) | 0x0000 | weight scale 적용 후 subnormal 보존 여부가 다름 |
| attention block64→32 | 0x40b8 | 0x40b7 | online max·rescale·BF16 probability 경계 변경의 영향 |
| denominator에 BF16 probability 사용 | 0x40b1 | 0x40b0 | AV용 rounded probability를 denominator에도 재사용하면 달라짐 |

K32 반례의 raw 항은 +2688×15, -2688×15, 2^-10,0이다. serial에서는 큰 값들이 상쇄된 후 마지막 작은 항이 남고 balanced tree에서는 작은 항이 큰 부분합에 흡수된다. 최대·최소 유한 코드로 만든 인위적인 취소 사례이며 실제 모델의 발생 빈도를 뜻하지 않는다.

scale overflow는 raw1536(FP8 256×FP4 6), sa=2^119, sw=2^-119이다. 순차 FP32 중간은 overflow하지만 지수 먼저 결합한 대안은1536이다. activation은 BF16 입력2^127을32개 group으로 양자화해 code120/scale246이 실제 C 후보에서 생성됨을 확인했다.

FTZ 반례는 raw2^-10, sa=2^-22, sw=2^-100으로, 최종 scaled contribution2^-132를 gradual underflow로 보존하면 BF16 code2이고 FTZ이면0이다. activation은 BF16 입력2^-31에서 FP8 code1/scale105가 생성됨을 확인했다. weight scale/code는 유한 encoding으로 주었으며 실제 checkpoint에서 추출한 것은 아니다. 두 경우 모두 실제 모델에서의 발생 빈도는 미확인이다.

**첫 scale 곱의 FTZ와는 구분한다.** 유한 BF16 activation과 source의 absmax floor1e-4 아래에서 E8M0 scale은 code105..247(2^-22..2^120) 범위다. raw K32의 최소 nonzero quantum2^-10에 최소 activation scale을 곱해도2^-32이므로 첫 곱은 underflow하지 않는다. weight scale 적용 뒤의 subnormal/FTZ는 여전히 별도 gate다. 최소·최대 scale과 두 activation 양자화 사례를 C 후보로 확인했다.

attention 두 사례는 source-compatible shape인 **heads16/dim512/선택65행**, q의 첫 성분8·나머지0, 각 KV 행의 성분은 같은 유한 BF16을 사용했다. 따라서 모든 output 성분이 같아 단일 성분 Python 재생과 전체 C 실행을 독립적으로 비교할 수 있다. source가 사용하는 dtype와 online64 구조를 반영한 synthetic 입력이며 원본 GPU 실행은 아니다. max/denominator/numerator checkpoint와 원시 BF16 입력을 `prof/deepseek_numeric_gate_cases.json`에 기록했다. Python은 double exp 후 FP32 반올림, C는 host expf이므로 일반적인 exp 일치 증명은 아니다. 선택한 두 fixture의 최종 BF16 출력만 C와 대조했다.

## 4. 현재 A안·연산 HW 요구사항에 반영할 판단

1. **K512 저장 tile과 K32 수치 단위를 분리한다.** K512는16개의 K32 단위를 포함한다. 서로 다른 scale을 가진 raw 합계를 하나로 합치거나 K32 rounding 경계를 임의로 없애는 최적화는 별도 동등성 검증이 필요하다.
2. **640행 attention은 원본64행 경계를 유지하는10개 단계로 검토한다.** 512+128 staging은8+2개의64행 단계로 나눌 수 있다. SRAM 사정 때문에 수치 경계를32행으로 바꾸는 것은 자동 동등하지 않다. FP32 max/sum/output state와 BF16 probability cast 시점을 유지해야 한다.
3. **첫 수치 구현의 기준을 GPU golden과 혼동하지 않는다.** 기존 C 기준은 자체 HW bit-exact 검토에는 유용하지만 원본 호환 판정은 미완료다. full precision 계약 없이 integer MAC/FP32 FMA 자원 수를 확정하지 않는다. exact accumulator는 비교 후보이며 채택안이 아니다.

A 선택·512KiB 검토 범위·기존 연산량/traffic CSV는 변경하지 않았다. 이 결과로 bank 수·MHz·token/s·정확도 통과를 주장하지 않는다.

## 5. 다음 검증 순서

| 우선 | 해야 할 일 | 완료 판정 |
|---|---|---|
| 1 | C 후보에서 빠진 FP8×FP8 block32 경로와 source wrapper의 scale 적용 계약 보완 | 독립 oracle·경계/취소·변이 시험; 여전히 GPU golden과 구분 |
| 2 | E41 고정 corpus에 이번 반례를 후속 schema로 포함하고 실제 backend cast/GEMM/attention 대조 | 호환 환경과 사용 승인을 확보한 뒤 compile/runtime 및 출력 비교 |
| 3 | 대조 결과로 reduction/FTZ/scale·exp 허용 범위와 첫 연산 RTL 인수 조건 결정 | 원본 bit-exact 또는 별도 수치 기준을 명시적으로 결정 |

2번은 현재 실행하지 않았다. 새 GPU/설치/취득/유료 사용 승인을 요청하거나 집행하지 않았다. source-compatible 연산 선언만으로 TensorCore tree를 만들어 golden이라 부르는 방식은 쓰지 않는다. DDR 합성은 사용자 지시에 따라 보류한다.

## 6. 재현·검출력

```bash
# 기존 승인 source cache를 자동 참조한다. 새 취득이나 upstream import는 하지 않는다.
python3 prof/check_deepseek_numeric_gates.py > .scratch/deepseek_numeric_gates_e52.out 2>&1
# 또는 --source-dir <기존_외부_source_root>
```

source7 hash/AST11, 유한 product68580쌍/빌드·O0/O2, bound4·반례5를 확인했다. 폭1bit 축소/quantum 오류/tree 대체/scale 먼저 결합/FTZ/online32/rounded denominator **semantic7개**와 model group/K-step/probability dtype/accumulator dtype/activation floor/sink **source 계약6개**, 합계13개 오류를 검출했다. source 계약 변이는 실제 cache가 아닌 메모리 문자열에 주입했다. CPU 후보·source7개·production RTL/firmware를 수정하지 않았다. 기존 E50 production quick50/50 근거를 유지하며 재실행하지 않았다.

산출물: `prof/deepseek_numeric_gate_{contracts.csv,bounds.csv,cases.json,run.json}`, 분석기·검사기2개, raw `docs/experiments/raw/deepseek_numeric_gates_e52.out`. V-DP22는 부분 상태다.
