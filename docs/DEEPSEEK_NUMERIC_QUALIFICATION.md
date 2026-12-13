# DeepSeek 수치 qualification 준비 — E74

**완료한 것은 CPU 후보 동결과 비교 절차 준비다. 원본 GPU backend 동등성(R02)은 미확정이다.** E41 schema1의 기존37 사례는 그대로 유지한다. E74는 별도 schema `deepseek-qualification-supplement/1`의 보충17 사례이며 기존 시험을 대체하지 않는다.

## 준비된 증거

- FP8×FP8 12사례: K32/64/96/512/640/1280/20480, signed zero·cancel·tiny·overflow·NaN. 기존 Fraction 기반 독립 기준과 C K32 중간값을 대조한다.
- FP8×FP4 3사례: reduction 순서, scale 중간 overflow, 기여도 FTZ 반례. frozen CPU 후보/대안과 C·독립 수식 대조. 대안 역시 GPU 실측값이 아니다.
- attention 2사례: tile32와 denominator rounding 반례. head16/dim512/65행 factored BF16 입력, 최종 8192개 BF16 출력. C와 별도 Python online 후보를 대조한다. exp 등 공유 호스트 수학의 독립성에는 한계가 있으므로 GPU golden으로 세지 않는다.
- C O0/O2 결과 일치. quant CPU 후보52사례/build와 잘못된 입력3종도 재실행했다. 기존37의 원본 GPU 실행을 이번에 수행한 것은 아니다.

[사례 index](../prof/deepseek_v1_case_index.csv)는 입력/기대값 포함 canonical 사례 hash를 기록한다. 전체 bundle은 scratch에서 재생성하며 commit하지 않는다. 원본 source7개 hash는 E39의 **역사적 기록**이다. E74에서 source를 다시 취득하거나 감사/import하지 않았다. CPU 후보 C/Python hash와 bundle digest가 변경되면 새 bundle을 생성하고 검토한다.

소유자 확인: 현재 원본 커널 대조에 사용할 GPU 환경이 없다. 원본 backend 대조 후 수치 정책을 결정한다. CPU 후보만으로 정책을 채택하지 않으며 GPU 확보/유료 환경/설치/다운로드는 착수하지 않았다.

## 실제 backend에서 필요한 순서

1. 원본 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`과 기록된 source hash를 실행 환경에서 확인한다. import할 파일·실행 adapter·환경을 검토한다.
2. PyTorch>=2.10, TileLang0.1.12, CUDA/compiler, GPU명·capability를 기록하고 해당 원본 FP4/FP8/attention kernel compile/run smoke를 성공시킨다. SM>=8.9 검사는 필요조건일 뿐 kernel 지원 보장이 아니다. 과거 로컬 RTX3060 SM8.6 결과로 현재 사용 가능한 별도 GPU 환경을 판단하지 않는다.
3. 기존 E41 37사례를 기존 adapter로 실행한다. 보충17에는 별도 adapter가 필요하며 **E74는 GPU 실행 adapter를 구현/검증하지 않았다.** 특히 기존 adapter에는 FP8×FP8가 없다. factored attention은 q첫원소/나머지·KV행값을 dense로 확장해 실제 원본 입력을 만들어야 한다.
4. bundle digest·revision·source hash·환경·세 kernel smoke와 사례별 BF16 raw output을 별도 결과 JSON으로 보관한다. trace 가능한 실행 raw도 함께 보관한다. 자기 기입 metadata만으로 실행을 증명할 수 없다.
5. raw bit 차이와 K32/scale/attention 중간값을 조사해 원인을 분류한다. BF16 cast/rounding, FTZ, scale 순서, reduction, FP32 partial, BF16 확률/FP32 denominator, exp/NaN 정책을 소유자가 채택한 뒤 R02 판정한다. 자동 허용오차 승인은 없다. 모델 정확도는 별도 전체 모델 기준이다.

## 재현·비교 도구

```sh
python3 prof/deepseek_profile_v1.py prepare \
  --bundle .scratch/e74_export/bundle.json \
  --output .scratch/e74_export/requirements_review.json
python3 prof/deepseek_profile_v1.py compare \
  --bundle .scratch/e74_export/bundle.json \
  --result .scratch/e74_export/upstream_result.json \
  --output .scratch/e74_export/comparison.json
```

`prepare`는 CPU 후보를 빌드/실행한다. 새 bundle 경로를 요구한다. `compare`는 raw 결과 파일을 읽으며 GPU 실행 명령이 아니다. 결과 schema는 bundle과 동일하며 `provenance="upstream-gpu"`, `bundle_sha256`, `revision`, `source_hashes`, `environment={gpu,torch,tilelang,cuda,compiler,capability:[major,minor]}`, `kernel_smoke={fp4_gemm:true,fp8_gemm:true,sparse_attn:true}`, `cases=[{id,output_bf16:[uint16,...]},...]`를 요구한다.

누락/중복 ID, source/digest 불일치, 잘못된 버전·capability·smoke, 출력 길이/type/range를 거부한다. NaN끼리라도 raw bit가 다르면 mismatch로 남긴다. 출력 bit 일치는 `all_bit_exact`이며, **항상 `gpu_execution_verified_here=false`, `R02_closed=false`**다. 별도 source/실행 증거 및 기존37 결과를 검토해야 한다. parser 시험의 synthetic/self-reported upstream 입력은 실제 GPU 실행 근거가 아니다.

미완료: GPU 접근 환경 확인, 원본 재감사·FP8 포함 adapter, 실제 backend 실행, 정책 결정, 모델 정확도 검증. 현재 PC 외의 실행 환경 사용과 새 취득/설치/유료 작업은 진행하지 않았다.
