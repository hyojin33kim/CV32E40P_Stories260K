# DeepSeek GPU 대조의 의미·RTX3060 설치 전 점검 — E53

2026-12-09. 사용자 질문: 원본 FP8 GEMM 대조의 의미·SM89 조건·호환 GPU 환경에서의 실행 방법. **RTX3060 BF16 attention의 설치 전 점검만 승인**했다. 합성 보류와 Profile 우선 지시는 유지한다. 패키지 설치·원본 import·GPU 커널 compile/실행·원격 전송·서버 대여는 수행하지 않았다.

## 1. 원본 FP8 GEMM을 그대로 대조한다는 뜻

고정 revision의 DeepSeek `inference/kernel.py` 안 `fp8_gemm`/`fp4_gemm`를 같은 encoded activation·weight·scale로 실행하고, 독립 C 후보의 출력을 BF16 bit 단위로 비교한다. 원본은 GPU 제품명이 아니라 source/kernel을 뜻한다. **기준 GPU·compiler·torch·TileLang·설정을 함께 고정**해야 하며 모든 GPU 세대에서 같은 비트를 낸다는 가정은 하지 않는다.

- `fp8_gemm`: FP8 activation×FP8 weight, source는 block32/128 지원·model은32 선택, FP32 누적과 scale 적용·최종BF16.
- `fp4_gemm`: FP8 activation×FP4 weight이며 weight를FP32→FP8로 변환한 뒤 FP8 MMA를 사용하고 K32마다scale을 적용한다.
- FP8 데이터를 BF16/FP32로 풀어 다른 matmul을 돌리면 그 대체 구현의 검증이다. 원본 native MMA의 reduction/rounding/FTZ를 대조한 증거로 사용하지 않는다.
- 전체 모델/checkpoint 다운로드는 이 단계에 필요 없다. 작은 synthetic tile과 scale·경계값·취소 입력으로 microkernel부터 확인한다. 모델 정확도는 이후 별도 검증이다.

**현재 준비의 한계:** E41 corpus37개는 quant24/FP8×FP4 dot4/attention9다. **FP8×FP8 GEMM과 E52 반례5개는 기존 corpus에 포함되지 않는다.** E40 C에도 FP8×FP8 경로가 없다. 현행37개가 일치하더라도 FP8 전체 대조 완료로 보고하지 않는다. 현행 adapter는 실제 GPU 실행 전이며 compile/runtime 검증이 필요하다.

## 2. SM89가 뜻하는 것

SM은 Streaming Multiprocessor, `sm_89`는 CUDA compute capability8.9를 대상으로 하는 machine-code target이다. SM86→SM89는 하드웨어 기능 차이이며 CUDA/드라이버 업그레이드로SM86 GPU가SM89가 되지 않는다. E4M3는 부호1/exponent4/fraction3의 FP8 형식이고 MMA는 작은 행렬의 multiply-accumulate 명령이다.

NVIDIA PTX의 E4M3/E5M2 MMA는SM89 이상을 요구한다. RTX3060은SM86이므로 해당 nativeFP8 MMA를 실행할 수 없다. BF16 MMA는SM80 이상 조건이므로 hardware 형식 지원은 충족한다. **SM89 이상도 FP4/E8M0 cast·TileLang lowering·공유메모리·툴체인 호환의 충분조건은 아니다.** 각 kernel의 compile/runtime gate를 통과해야 한다.

근거: [NVIDIA PTX MMA Target ISA Notes](https://docs.nvidia.com/cuda/parallel-thread-execution/#warp-level-matrix-instructions-mma), [compute capability 설명](https://www.nvidia.com/content/cuda/cuda-gpus.html).

## 3. RTX3060 실측 속성과 attention 조건부 계산

기존 `libcuda.so.1`의 driver attribute 조회만 실행했다. `cuInit/cuDeviceGet/cuDeviceGetAttribute/cuDeviceGetName`을 사용했고 context 생성·메모리 할당·kernel launch는 하지 않았다. GPU UUID·사용자 정보는 기록하지 않았다.

| 항목 | 실측 |
|---|---:|
| GPU / capability | RTX3060 / 8.6 |
| 블록당 기본 shared memory |49152 B =48 KiB|
| 블록당 opt-in 최대 shared memory |101376 B =99 KiB|
| SM 전체 shared memory |102400 B =100 KiB|
| 블록당 최대 threads / register 수 |1024 /65536개의32bit register|
| 현재 Python torch / TileLang / PATH의nvcc |없음 /없음 /없음|

SM 전체100KiB와 한 block 최대99KiB를 혼동하지 않는다. 48KiB 초과 실행은 generated launch의 dynamic shared-memory opt-in 지원도 확인해야 한다. 실제속성은 [NVIDIA Ampere guide의SM86 한도](https://docs.nvidia.com/cuda/ampere-tuning-guide/#occupancy)와 일치한다.

원본 source는 block64, dim512, threads256, `num_stages=2`이며 BF16 shared buffer4개를 선언한다. q/o는각각h×512×2B, KV는64×512×2B, probability는h×64×2B다.

| heads | KV 사본 가정 | 선언량 합계 | output를 q와 완전히 재사용하는 낙관적 계산 |99KiB와 비교|
|---:|---:|---:|---:|---|
|16|1|98 KiB|82 KiB|조건부로 들어감, 선언량 기준 여유1KiB|
|16|2|162 KiB|146 KiB|초과|
|64|1|200 KiB|136 KiB|초과|
|64|2|264 KiB|200 KiB|초과|

**계산과 compile 결과를 구분한다.** `num_stages=2`만으로 실제 KV 사본이2개라고 확정하지 않았다. 표는1/2사본 각각의 조건부 계산이다. output buffer 재사용도 compiler가 실제 수행했다고 주장하지 않는다. padding·barrier·추가 scratch·register pressure/spill은 미포함이며 실제 generated code/resource report가 필요하다.

**판단:** 현재 PC에서 원본 BF16 attention이 그대로 실행된다고 확정할 수 없다. heads64는 분석한 배치 그대로99KiB에 들어가지 않고, heads16도 buffering과 opt-in 여부에 따라 실패한다. 따라서 이 커널 검증만을 이유로 현PC에 큰 의존성을 먼저 설치하는 것은 보류한다. register65536은 실측 한도일 뿐 kernel register 요구량을 산정한 값이 아니다.

num_stages나 메모리 배치만 바꾸어 시험한다면 원본과 구분한 ported variant로 기록한다. 특히 block64→32 변경은 E52에서 이미 BF16 출력 차이가 확인되었으므로 원본 대조를 대신할 수 없다. 현행 E41 adapter의 SM89 guard를 단순히 지우는 것도 BF16 전용 검증 경로의 구현·검증을 대신하지 않는다.

## 4. 호환 GPU에서 실제 대조하는 절차

아직 사용 가능한 원격 endpoint/설치 환경이 제공되지 않아 아래는 실행 계획이다. 이 문서는 서버 사용·취득·설치·전송·유료 사용 승인을 대신하지 않는다.

1. **기준 장치와 범위를 선택한다.** 기존에 접근 가능한 GPU서버/다른GPU PC를 우선 확인한다. GPU 모델·capability·block shared-memory 한도·기존CUDA/torch/TileLang·nvcc 유무를 읽기 조회한다. nativeFP8 MMA와 필요한cast가 실제 compile되는지 판정한다. GPU용량/명령 지원/단일block 자원은 별개다.
2. **테스트 디렉터리와 환경을 분리한다.** 고정source7개와 필요한 우리 테스트만 별도 디렉터리에 둔다. 기존GPU환경이 있으면 재사용 가능성을 확인한다. 없으면 설치할 package/version·용량·서버 사용 범위를 확인/승인 후 venv 또는container를 준비한다. source 요구는torch>=2.10/TileLang==0.1.12이며 실제 사용한torch/CUDA/compiler를 정확히 고정·기록한다. 설치가 필요한 용량은 package 선택 뒤 산정한다.
3. **커널별 최소 smoke를 먼저 수행한다.** FP8×FP8, FP8×FP4, cast/quant, BF16 attention을 각각 작은shape로 compile·launch한다. generated PTX/명령·shared-memory/register 요구량과 오류를 보존한다. source를 수정해야 하면 수정본을 별도 variant로 분리한다. 단순히package import가 된 것을 kernel 호환 성공으로 세지 않는다.
4. **동일한 byte 입력으로 대조한다.** E41 bundle37 + 새FP8×FP8 기준/fixture + E52 반례를 명시적인 후속schema로 준비한다. 원본출력은 GPU에서 저장하고 C출력과code/scale/packed bytes/BF16 bits를 비교한다. 검사 범위·입력hash·source/compiler/GPU지문을 남긴다. 현재E41 validator는37개를 요구하므로 입력만 임의 추가하면 안 된다.
5. **차이를 분류하고 계약을 결정한다.** bit-exact 여부와 별도로 mismatch 수·최대absolute/relative/ULP·Inf/NaN/FTZ 사례를 정리한다. cast→K32 reduction→scale→attention exp/reduction/cast 순서로 원인을 분리한다. 허용오차/모델 품질 기준은 소유자가 결정한다. 커널 출력을 비교한 것을 전체모델 정확도/성능 검증으로 보고하지 않는다.

기존 E41 준비·실행 CLI는 다음과 같다. **준비된 호환 환경에서 실행할 미검증 adapter의 현행37-case 경로**이며, 위3번smoke와빠진FP8×FP8 보완이 필요하다.

```bash
python3 prof/deepseek_backend_contract.py prepare --source-dir SOURCE_ROOT --out WORK/bundle.json
python3 prof/deepseek_backend_contract.py preflight --out WORK/environment.json
python3 prof/deepseek_backend_contract.py run --source-dir SOURCE_ROOT --bundle WORK/bundle.json --out WORK/gpu_result.json
python3 prof/deepseek_backend_contract.py compare --bundle WORK/bundle.json --result WORK/gpu_result.json --out WORK/comparison.json
```

RTX3060에서FP8을 소프트웨어로 흉내내는 방법은 독립기준 검증에는 쓸 수 있으나 nativeFP8 GPU tree/rounding 대조가 되지 않는다. 호환GPU를 새로 구매/대여하기로 결정하지 않았고 실행 비용도 발생시키지 않았다.

## 5. 설치 없는 점검의 재현·검출력

```bash
mkdir -p .scratch/deepseek_bf16_preflight_e53
python3 prof/deepseek_bf16_preflight.py --probe-driver > .scratch/deepseek_bf16_preflight_e53/device.json
python3 prof/check_deepseek_bf16_preflight.py > .scratch/deepseek_bf16_preflight_e53.out 2>&1
```

driver 읽기조회가 sandbox에서 제한되면 동일한조회만 허용된 환경에서 실행한다. 권한 오류를 GPU 부재로 해석하지 않는다. 체크 도구는 이전 report를 시작에 지워 실패 후 낡은 결과가 남지 않게 한다. BF16 byte수·KV누락·pipeline복제누락·SM전체한도오용·경계값비교 오류5종과 stage/block/dtype 계약 변이3종을 검출했다. 이는 자원 계산기/정적계약 시험이며 GPU 커널 고장 주입이 아니다.

산출물: `prof/deepseek_bf16_preflight.py/check_deepseek_bf16_preflight.py`, `prof/deepseek_bf16_feasibility.json`, raw `docs/experiments/raw/deepseek_bf16_preflight_e53.out`. V-DP23부분. 기존source/C/backend adapter/RTL/firmware는 수정하지 않았다. 기존E51 quick50/50 근거를 유지하며 새quick·합성은 실행하지 않았다.
