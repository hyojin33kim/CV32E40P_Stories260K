# DeepSeek backend 대조 준비 — E41 / R02

**37개 고정 입력·C 후보 출력과 원본 GPU용 adapter·비교기를 준비했다. 실제 GPU 대조는 미실행이며 R02는 부분 상태를 유지한다.** 검증된 부분은 입력 생성/C-Python 대조/비교기 검출력·실행 전 거부 절차다. adapter의 torch·TileLang API/runtime 동작은 검증하지 않았다.

## 현재 환경과 판단

- 직접 조회: RTX 3060, 12288 MiB, compute capability8.6, driver610.88. sandbox 안 NVML 조회는 OS 접근 차단으로 실패했으며, sandbox 밖 read-only 조회로 GPU 존재를 확인했다. 그 실패를 GPU 부재로 해석하지 않는다. raw `deepseek_backend_gpu_probe.out`.
- 현재 Python에 torch·TileLang은 없고 기본 CUDA toolkit 경로의 nvcc도 없다. 패키지 설치나 새 다운로드는 수행하지 않았다.
- [NVIDIA PTX ISA, mma target notes](https://docs.nvidia.com/cuda/parallel-thread-execution/#warp-level-matrix-instructions-mma): E4M3/E5M2 MMA는 SM89 이상이 필요하다. 따라서 SM86에서 원본 FP8 GEMM을 그대로 대조하는 경로를 선택하지 않는다. 이는 RTX3060에서 BF16 attention이나 소프트웨어 변환을 전혀 실행할 수 없다는 뜻은 아니다.
- SM89 이상은 이 adapter의 FP8 MMA **필요조건**일 뿐 원본 FP4 cast/E8M0/TensorCore/TileLang 전체 호환성의 충분조건이 아니다. 특정 GPU 구매·임대나 비용 승인을 권고하는 결과가 아니다. 별도 서버가 제공되면 설치 여부·compiler/dtype·kernel compile부터 확인한다.

## 준비한 비교 묶음

원본 revision/hash는 E39 cache7개와 동일하다. upstream 본문을 저장소에 복사하거나 import/실행하지 않고 읽기/hash 대조만 수행했다.

| 종류 | 사례 수 | 입력 |
|---|---:|---|
| 양자화 | 24 | FP8/E8M0 g32, FP4/E8M0 g32, FP4/E4M3 g16 × N512/20480 × zero/tiny/random/extreme |
| FP8×FP4 GEMM | 4 | K32/64/512/20480, per32 E8M0 activation/weight scale, wrapper M=N=1 |
| attention | 9 | dim512, 16/64heads, 선택수63/64/65/512/513/640의 구조입력6개 + random/all-invalid/late-max 3개 |

모든 fixture의 C 후보 출력은 Python 기준과 대조했다. attention의 구조입력은 one-hot q·행별 상수 KV로 독립 계산량을 줄인다. 추가3개는 전체 dim512를 직렬 Python으로 재생한다. 실제 모델 trace·checkpoint는 아니다. zero에는 -0, tiny에는 ±2^-130이 포함된다.

양자화는 logical code/packed byte/scale/dequant BF16을 비교하고, GEMM·attention은 최종 BF16 출력을 비교한다. 원본 wrapper가 내부 online state를 반환하지 않으므로 denominator/max/accumulator 내부 일치를 증명하지 않는다. 원본 wrapper의 softmax scale은 `1/math.sqrt(dim)`, C 후보는 `1/sqrtf(dim)`이며 이 차이도 결과 비교 대상이다.

C 후보 기준은 [DEEPSEEK_NUMERIC_REFERENCE.md](DEEPSEEK_NUMERIC_REFERENCE.md)의 RNE/SAT·직렬 FP32·host expf 정책이다. 입력·후보 출력과 source/candidate 지문을 canonical JSON SHA256으로 묶는다. 생성된 bundle은 약33.8MB의 scratch JSON이며 다운로드가 아니다. 본문 입력·공유 라이브러리·synthetic result는 커밋하지 않고 재생성한다. digest/크기/건수는 `prof/deepseek_backend_preparation_run.json`에 보관한다.

## 비교와 판정

`prof/deepseek_backend_contract.py`는 prepare/preflight/run/compare를 제공한다. `run` adapter는 source hash·패키지·GPU 필요조건을 먼저 확인하고 고정 kernel.py만 import한다. torch>=2.10, tilelang==0.1.12, FP4/E8M0/FP8 dtype API가 필요하다. 모델 전체·가중치·generate.py는 실행하지 않는다. BF16 default dtype를 명시하고 마지막에 복원한다. GPU 실패 시 성공 result 파일을 남기지 않는다.

비교기는 schema/revision/source hash/bundle digest/사례 집합·중복/output 필드·길이·정수 범위를 확인하고, 각 출력의 불일치 건수를 집계한다. 1bit라도 다르면 `all_bit_exact=false`와 종료코드1이다. metadata·환경 오류는 종료코드2다. **오차 허용 기준을 임의로 승인하지 않는다.** 차이가 나오면 먼저 cast/scale/누적/exp/입력 경로를 분리하고 소유자와 수치 계약을 정한다. 일치해도 이 37개 사례의 최종 출력만 확인한 것이며 원본 전체 수치 경로·모델 정확도·지원 성능은 증명하지 않는다.

GPU 결과의 provenance·환경 필드는 adapter가 기록한 자기보고이며 암호학적 실행 증명은 아니다. compare만 실행해서 GPU 실행 여부를 새로 검증할 수 없으므로 보고서에는 `gpu_execution_verified_here=false`를 유지한다. offline mirror는 synthetic으로 표시하고 일반 compare 경로에서 GPU 결과로 받지 않는다.

## 실행 절차

이미 승인·취득한 외부 cache가 있다고 가정한다. 새 source/패키지 취득·설치나 서버 전송·사용료 승인은 별도이며 이 문서가 대신하지 않는다.

```sh
python3 prof/deepseek_backend_contract.py prepare --source-dir <외부_source_root> --out .scratch/deepseek_backend_e41/bundle.json
python3 prof/check_deepseek_backend_contract.py --source-dir <외부_source_root> --bundle .scratch/deepseek_backend_e41/bundle.json
python3 prof/deepseek_backend_contract.py preflight --out .scratch/deepseek_backend_e41/environment.json
# 아래 run은 호환 GPU/의존성이 갖춰진 환경에서 실행할 미검증 adapter다.
python3 prof/deepseek_backend_contract.py run --source-dir <외부_source_root> --bundle .scratch/deepseek_backend_e41/bundle.json --out .scratch/deepseek_backend_e41/gpu_result.json
python3 prof/deepseek_backend_contract.py compare --bundle .scratch/deepseek_backend_e41/bundle.json --result .scratch/deepseek_backend_e41/gpu_result.json --out .scratch/deepseek_backend_e41/comparison.json
```

출력 파일은 각 시도 시작에 삭제한다. bundle/result와 같은 파일을 --out으로 지정하면 거부한다. source cache가 사라졌다면 승인 없이 다시 취득하지 않는다. adapter가 한 kernel에서 compile/runtime 실패하면 완성된 GPU result는 생성하지 않는다. 오류 원인을 확인한 뒤 adapter를 수정·재검증해야 하며, 미실행/실패를 일치로 간주하지 않는다.

## E41 검증 결과

- 37개 candidate fixture 생성 및 C/Python 대조 통과. offline mirror는 synthetic 결과만 검증했다.
- metadata/provenance/형태/입력 hash·수치 오류 및 실행환경 결함20종 검출. 실제 kernel 고장이 아니라 비교기·guard에 주입한 결함이다.
- 결함에 scale byte·nibble byte·dot output·attention output 변경을 포함했다. wrong revision/hash, 누락·중복, 길이/type/range, synthetic을 GPU로 제시, 잘못된 torch/TileLang/SM86도 검출했다.
- 패키지 부재·SM86 거부는 mock으로 원본 import 전에 차단함을 검사했다. GPU가 실제 kernel을 거부하는 과정을 실행한 것이 아니다. 실제 CLI run도 현재 패키지 부재에서 원본 import 전에 종료코드2로 중단하고 result를 남기지 않았다. 실패 후 낡은 success 출력 제거도 확인했다.
- E41 / V-DP12 **부분(준비 완료·실제 GPU 미실행)**. 원시 `deepseek_backend_e41.out`, 실행 metadata `prof/deepseek_backend_preparation_run.json`.

다음 행동은 사용 가능한 GPU 서버 확인과 compile/runtime smoke다. 현재 PC에 큰 의존성을 설치하는 작업은 진행하지 않았다. production RTL/공용 firmware는 그대로이며 quick 재실행 없음(E31 동일 production 근거). 신규 RTL/P5/V-G6 보류, 목표 context/token-s/batch·시스템 경계 미정 상태를 유지한다.

E53 설치 전 점검: [GPU 적합성·실행 절차](DEEPSEEK_GPU_FEASIBILITY.md). RTX3060 block shared opt-in99KiB 실측, 원본attention은h16 singleKV선언98KiB/h64선언200KiB이며pipeline복제·재사용·padding은미컴파일이다. BF16명령지원과원본커널실행을구분하며대규모설치를보류권고한다. 기존adapter37개에는FP8×FP8/E52반례가없고SM89필요조건만으로전체호환이보증되지않는다. 설치/원격/GPU실행은수행하지않았다.
