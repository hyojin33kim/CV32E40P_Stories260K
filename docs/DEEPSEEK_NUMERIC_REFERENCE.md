# DeepSeek 수치 기준 후보 v0.1 — E40 / R02

독립 C 기준과 Python 대조기를 추가했다. **R02는 부분 완료**다. 원본의 형식·scale 적용·online attention 구조를 반영한 후보 정책이며, upstream/GPU와 비트 일치한 golden은 아니다. E35의 FP32 Option A 두 pass 기준과 별도로 유지한다. 연산·메모리 산정값을 바꾸거나 신규 RTL 착수를 승인하는 결과가 아니다.

## 고정 근거와 정책

- 원본 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`, E39 승인 cache 7개 107164 B를 다시 hash/config/정의 대조했다. 새 다운로드·패키지 설치·원본 module import/실행은 없다.
- [원본 kernel.py](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/314113f8a7dadb388215396ba5fbee2c610a04d6/inference/kernel.py): FP8 양자화 40–96행, FP4 양자화 124–178행, attention 311–389행, FP4 GEMM 478–559행. 실제 source 지문은 `prof/deepseek_numeric_run.json`에 보관한다.
- [OCP MX Formats v1.0](https://www.opencompute.org/documents/ocp-microscaling-formats-mx-v1-0-spec-final-pdf/), §5.2.3/§5.3/§5.4: E4M3·E2M1·E8M0 표현 및 반올림/포화 규정 참고. E2M1 signed zero·최대 6, E4M3 최대 448/NaN, E8M0 bias127/코드255 NaN을 사용한다. dot의 누적 정밀도·순서는 구현에 의존한다.
- **선택한 후보 정책:** round-to-nearest ties-to-even, FP4/FP8 유한값 포화 및 infinity 포화, FP8 NaN은 부호 유지 canonical code, FP4 NaN 입력은 거부. BF16은 RNE/quiet NaN 처리. 이 선택과 실제 TileLang backend의 cast가 같은지는 미검증이다. E8M0 encoder는 표현 가능한 양의 2의 거듭제곱만 허용하며 0을 표현하지 않는다.

## 구현 범위

| 경로 | C 후보의 계약 | 남는 차이/범위 |
|---|---|---|
| 형식 변환 | FP4 E2M1·FP8 E4M3·E8M0·BF16 encode/decode, low nibble first FP4 pack | backend cast/NaN/FTZ 미대조 |
| FP8 activation | BF16 입력, group32, absmax floor 1e-4, ceil-power-of-two E8M0 scale, clamp ±448 | 원본 수식을 따른 후보 반올림 |
| FP4 indexer | BF16 입력, group32, floor 6×2^-126, E8M0 scale, clamp ±6 | 실제 모델 값/오차 미검증 |
| FP4 compressed KV | BF16 입력, group16, floor 6×2^-9, E4M3 scale, clamp ±6, BF16 dequant | scale overflow는 거부; packed bytes와 원본 fake-quant cache 구분 |
| FP8×FP4 dot | K32 FP32 직렬 dot → activation scale → weight scale → FP32 합계 → BF16 | TensorCore reduction/FMA 순서와 다를 수 있음; FP8×FP8 GEMM 미구현 |
| attention | 64행 online max/sum, BF16 q/kv/probability, FP32 accumulator, 마지막 sink, BF16 출력 | host expf·직렬 QK/AV/reduce·1/sqrtf(D) 선택; GPU와 다를 수 있음 |

입력은 유한 BF16을 기본으로 한다. dot 길이는 32의 배수이며 최대 20480, attention은 heads≤64/행·선택수≤640/dim≤512다. invalid index -1, 중복 index, partial block, all-invalid/선택수0을 포함한다. all-invalid 출력은 0이며 후보의 denominator는 infinity가 될 수 있다. 유한 입력이어도 score overflow는 거부한다. 범용 모델 runtime이나 모든 IEEE 연산 예외의 대체물이 아니다.

FP4 format code8은 -0으로 해석한다. 원본 convert.py의 Python codebook에는 해당 위치가 0으로 적혀 있다. 실제 packed loader/GPU의 zero 처리와의 일치는 별도 확인이 필요하다.

## 실행 결과와 검출력

`prof/check_deepseek_numeric_ref.py`가 자체 C 공유 라이브러리를 O0/O2로 각각 빌드한다. FMA contraction·자동 vectorization을 끄고, objdump에서 FMA 명령 부재를 검사한다. `nr_init`는 IEEE FP32 크기·mantissa·중간 정밀도 및 FE_TONEAREST를 확인한다. Python 형식 기준은 비트 반올림 C 구현과 독립인 표현값 열거·유리수 거리 비교다.

| 검사 | 각 빌드 결과 |
|---|---:|
| decode 전체 코드 + encode 경계/중점/인접 FP32 등 | 328792 통과 |
| low/high nibble 조합 및 출력 canary | 256 통과 |
| 양자화 3종: zero/음의 zero/tiny/random/extreme, 길이16~20480 | 52 통과 |
| K32 dot: K32/64/512/20480 | 4 통과 |
| attention: 64행 경계 및 512/640행·64heads·dim512 포함 | 15 통과 |
| 고장 주입 | 9/9 검출 |

attention C/Python BF16 출력은 이 15개 fixture에서 일치했다. denominator는 상대오차≤2e-6 기준으로 검사했고 실측 최대오차 0이었다. C O0/O2 attention 출력·denominator도 비트 일치했다. Python exp는 double math.exp를 FP32로 반올림하며 C expf와 일반적으로 같다는 주장은 하지 않는다. 대형 fixture 2개는 one-hot q/행별 상수 KV로 독립 계산량을 줄였고, 나머지는 작은 dim의 비구조 입력/경계 조건이다. 실제 모델 trace가 아니다.

고장 주입은 tie-even 파괴, signed-zero 제거, E8M0 bias 변경, absmax floor 제거, nibble 교환, weight scale 누락, online rescale 누락, probability BF16 cast 누락, sink 누락이다. 원본 파일은 수정하지 않고 자체 C compile macro만 바꾼다. 출력 canary와 index/유한값/shape/scale overflow 거부도 검사한다. 이는 전체 메모리 안전성 증명이 아니다.

## 재현과 산출물

```sh
# 이미 승인·취득된 외부 source root를 지정한다. source를 새로 받지 않는다.
python3 prof/check_deepseek_numeric_ref.py --source-dir <외부_source_root> > .scratch/deepseek_numeric_e40.out 2>&1
```

source root 밑에 `inference/`가 있어야 한다. 인자를 생략하면 기존 local pointer `.scratch/deepseek_source_audit/source_directory.txt`를 읽는다. cache가 사라졌다면 별도 다운로드 승인이 필요하다. stdlib Python, C compiler, libm, objdump만 사용한다. 실행 시작에 이전 JSON/CSV 결과를 지워 실패 후 낡은 결과가 남지 않게 한다.

- C 기준: `prof/deepseek_numeric_ref.c`; 검사기: `prof/check_deepseek_numeric_ref.py`.
- 형식/실행/원본 hash/후보 정책/빌드 조건: `prof/deepseek_numeric_run.json`.
- attention fixture별 출력·denominator SHA256: `prof/deepseek_numeric_results.csv`.
- 원시 실행: `docs/experiments/raw/deepseek_numeric_e40.out`; E40 / V-DP11 부분.

production RTL/공용 firmware는 수정하지 않았고 quick은 재실행하지 않았다(E31의 동일 production 50/50 근거 유지). 모델 정확도·전체 graph·성능·보드·합성 미검증이다.

## 다음 gate

현재 C는 형식 처리와 수치 상태 요구를 검토할 기준으로 사용할 수 있다. R02 확정과 RTL bit-exact 판정에는 실제 backend cast/FP4 packing·K32 GEMM reduction·attention exp/reduce를 같은 입력으로 비교해야 한다. GPU 실행환경·원본 실행 의존성과 시험 범위를 정한 뒤 수행한다. 차이가 나오면 후보 정책을 수정하거나 허용 오차/정확도 기준을 소유자가 결정해야 하며, 지금 선택을 원본 동작으로 강제하지 않는다. 전체 모델 지원·prefill·FP8×FP8 GEMM 등 미포함 경로는 별도다. 신규 RTL/P5/V-G6 보류와 시스템 목표 미정 상태를 유지한다.

E52 후속: [수치 계약·민감도 검증](DEEPSEEK_NUMERIC_GATES.md)에서 K32 reduction/scale 중간 예외/online64 타일·denominator cast의 반례5개와 raw exact-sum 폭을 확인했다. 후보 C 자체는 변경하지 않았으며 원본 GPU golden/R02 완료를 주장하지 않는다.
