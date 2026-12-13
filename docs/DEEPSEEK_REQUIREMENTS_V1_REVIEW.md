# DeepSeek 차기 가속기 요구사항 1.0-review — E74

> 후속 메모리 입력은 [공유 DDR·TP 계약 E75](DEEPSEEK_SHARED_DDR_TP_CONTRACT.md)를 따른다. 전용 DDR 없이 두 PHY가 공유하고, SRAM16~128 MB 옵션으로 검토한다. 아래512 KiB/F1 미정 문구와 E74 CSV/JSON은 당시 기록이다.

2026-12-13. **검토본이며 v1.0 확정·제품 사양 동결이 아니다.** 목표는 DeepSeek 원본 구현의 연산·정밀도·메모리 요구를 근거로 차기 가속기 사양을 결정하는 것이다. 현재 ZCU104에서 전체 모델을 실행하는 것이 목표는 아니다.

기준은 소유자가 선택한 A(group8, M16/K512, local 512 KiB 검토, Q/O/full logits 외부, host sampling)와 첫 검증 P0(4K context / batch1 / 1 token/s)다. P0는 달성 성능이 아니다. 최종 제품 context·batch·token/s·비용·메모리 tier는 미정이다. 기존 [v0.2](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md)와 수치 CSV는 역사적 근거로 보존한다.

## 최종 제품 목표에서 정해야 할 것

P0를 첫 검증 기준으로 묶는다는 소유자 확인을 받았다. 최종 제품 목표는 다음 세 항목이며 아직 수치/구성이 선택되지 않았다.

| 항목 | 실제 결정할 내용 | 현재 상태 |
|---|---|---|
| 성능 | 지원 context·동시 batch, 지속 decode token/s, prefill/첫 token 지연, 정확도 인수 기준 | P0만 첫 검증 기준. P1~P3는 민감도 사례 |
| 메모리 계층 | 온칩 SRAM의 역할·용량·port, matrix/lookup/KV의 외부 상주 위치·용량, link bandwidth/latency·채널 | local 512 KiB는 검토 범위, F1은 제안. 부품/전체 용량 미선택 |
| 비용 | 칩 면적·package/외부 메모리·보드·전력/냉각 중 포함 범위와 원가 상한 | 견적/가격/비용 상한 없음. 현재 GB/s 계산은 비용 산정이 아님 |

가장 먼저 용도에 필요한 최종 workload를 정해야 메모리와 비용 요구가 결정된다. 지금 제품 목표를 P0나 1M/10tps로 자동 확정하지 않는다.

## CPU 시험 통과의 의미와 영향

| 시험 | 검증한 사실 | 설계에 주는 영향 |
|---|---|---|
| CPU 17사례 | FP8×FP8 12, FP4 수치반례3, attention2에서 CPU 후보가 O0/O2 및 독립 기준과 일치 | 재현 가능한 후보/비교 입력을 마련. GPU reduction/rounding과 같다는 증거는 아님 |
| 오류 입력 19종 | 결과 누락/중복, source/digest·환경 불일치, 출력 형식 오류, 부당한 qualification 주장 등을 거부 | 잘못된 대조 결과를 정상 증거로 채택할 위험을 줄임. 실제 GPU 오류19종을 시험했다는 뜻은 아님 |
| 변이 14개 검출 | 효율·동시요청·weight 중복 계산·bit 비교·출처 gate·허위 완료 표기 등을 일부러 훼손하면 시험이 실패 | 시험이 해당 오류를 잡는지 확인. 모든 결함 부재나 HW bit-exact/성능을 보증하지 않음 |

따라서 요구량 검토와 비교 도구 준비는 진행할 수 있지만, 원본 backend 대조 전에는 산술 수치 정책/RTL 사양을 확정하지 않는다. 소유자는 현재 사용할 GPU 환경이 없다고 확인했다. 원본 대조는 환경이 마련될 때까지 보류하며, GPU 확보·유료 작업·다운로드/설치를 시작하지 않는다.

## 확인된 것과 아직 열린 것

| 영역 | 현재 근거 | 남은 완료 조건 |
|---|---|---|
| 원본·연산 장부 R01 | E39 고정 revision/7개 파일 hash, 정적 shape·연산량 | 실행 환경에서 원본 재감사, 실제 shape/precision/alias 확인 |
| 수치 R02/R06 | CPU 후보·독립 Fraction/수식, E41 기존37, E74 보충17 O0/O2 일치 | 원본 GPU backend 실행·비교, 불일치 원인과 수치 정책 결정 |
| matrix R03 | E61 weight/scale 배치, E71 실제 FP4 decoder, E73 제어 RTL | 실제 multiply/add/rounding RTL 및 채택 정책 검증 |
| 메모리/자원 R04/R05/R07/R08 | 주소/전송 guard, 조건부 traffic·역할 buffer, 실제 standalone 제어 | 실제 trace·tier·bank/port/수명/ECC·DMA·CDC·SoC 통합 |
| sparse/lookup/후처리 R09/R10/R11 | 정적 index/lookup/output 장부, 외부 logits/host sampling 선택 | TopK/tie/gather·lookup/hash/locality trace·실제 logits/token 경로 |
| 제품/수락 R12 | 첫 검증 P0 선택 | 최종 workload·비용 결정, 전체 모델 정확도/성능 실측 |

[요구사항 CSV](../prof/deepseek_v1_requirements.csv)의 R01~R12는 모두 `partial_open`이다. E73 산술 응답은 opaque mock이며 GPU golden이나 산술 구현 증거가 아니다.

## P0의 조건부 자원 기준

단위는 GB=10^9 B, KiB=1024 B다. batch1/no-cache의 기존 E44 non-matrix 소계 **147,022,672 B/token**을 유지하고 weight+scale 항목만 E61 배치로 교체했다. 원래 E44에 새로운 전체 weight를 더하지 않는다.

| 조건 | 전송 소계 GB/token | 효율80% 가정 peak GB/s | 256 B·200 ns full-burst 동시 요청 최소 |
|---|---:|---:|---:|
| E44 역사적 named baseline |15.876965200|19.846206500|13|
| E61 compact weight만 교체 |15.934759760|19.918449700|13|
| E61 expanded weight만 교체 |20.181492560|25.226865700|16|

**권고:** 당장은 compact 교체 시나리오를 P0의 검토 기준으로 사용한다. compact에는 local 확장 트래픽 **12.740198400 GB/token**이 별도 발생한다. 이것을 외부 전송량과 섞지 않는다. FP4 decode 확장은 구현됐지만 처리율·compute overlap은 측정하지 않았다. decoder/내부 공급이 병목이면 expanded 또는 배치 재설계를 다시 비교한다.

compact weight+scale은 **15,787,737,088 B/token**이며 E44 cold matrix 대비 **57,794,560 B** 증가한다. E58 이후 padding 증가 52,428,800 B와 범위가 다르다. logical matrix/attention/index 연산은 P0 **17.849647104 GMAC/s** 조건이며 native TOPS·레인 수로 바꾸어 확정하지 않는다.

위 값은 **부분 장부의 조건부 계산**이다. non-matrix 실행 schedule/중복·cache·실제 transaction을 재검증하지 않아 전체 물리 트래픽의 상한/하한이나 token latency 예측이 아니다. 효율80%, latency200 ns도 측정값이 아니다. 13개라는 값은 bandwidth-delay 조건이며 AXI_CRED나 E73 처리 동시성의 보장값이 아니다.

[예산 CSV](../prof/deepseek_v1_budgets.csv)는 P0와 P1(32K/1tps), P2(32K/10tps), P3(1M/10tps)를 세 배치씩 비교한다. **P1~P3는 민감도 축이며 승인된 제품 목표가 아니다.**

## SRAM과 외부 tier 판단

- E44 A data 336 KiB, code-bit 포함 상당 378 KiB는 대안 계산이다.
- E68 group8 고정 bank 317.5 KiB도 별도 배치 대안이다.
- E73 제어부 논리 data 역할 948 B는 기존 역할과 중첩 가능하다. 위 숫자들을 합산하지 않는다. metadata/math engine/실제 port·ECC·전체 peak는 아직 조정되지 않았다.

따라서 **whole-chip 512 KiB 수용을 확정하지 않는다.** 512 KiB는 선택된 검토 범위다.

F1(matrix fast-resident + lookup backing)은 권고안이며 선택된 tier가 아니다. 정적으로 열거한 matrix 약 **299.996 GB**, lookup 약 **204.082 GB**는 checkpoint 실측 크기나 DRAM 최소치가 아니다. alias·cache·배치·상주 범위와 runtime state를 결정한 뒤 실제 부품/채널/비용으로 연결해야 한다.

## 완료 순서와 해제 조건

1. [수치 qualification](DEEPSEEK_NUMERIC_QUALIFICATION.md): 원본 source·환경 확인 → kernel smoke → 기존37+보충17 대조 → 불일치/NaN/FTZ/reduction 정책 결정. R02가 열린 상태에서 R1-C1 산술을 확정하지 않는다.
2. 대표 runtime trace로 연산 호출·정밀도·traffic·cache/reuse 가정을 보정한다. 실행하지 않은 모델의 추정값은 계속 별도 표시한다.
3. 소유자가 최종 workload와 tier/비용을 결정하고, bank/port·math 공급·DMA/비선형 schedule을 조정한다. 이후 요구사항 v1.0 확정 여부를 판단한다.
4. 채택된 수치 계약에 따라 실제 산술·통합·합성·보드/전체 모델 검증으로 진행한다. E74 자체는 R1-C1/P5/V-G6 착수 승인이 아니다.

새 GPU/유료 환경/다운로드/설치 없이 가능한 CPU 검토와 재현 자료까지만 수행했다. 원본 backend 실행과 trace는 미실행이다. 검토 결과와 CPU 시험이 성공해도 `release_ready`, `R02_closed`, `actual_model_performance`, `hardware_sizing_frozen`은 모두 false다.

재현: `python3 prof/check_deepseek_profile_v1.py --work .scratch/e74_replay`.
CLI 5경로(prepare/재사용 거부/비교/mismatch/실패 재시도 stale 결과 삭제)도 실행했다.
기록: [run JSON](../prof/deepseek_v1_run.json), [review JSON](../prof/deepseek_v1_review.json), [raw](experiments/raw/deepseek_profile_v1_e74.out). production RTL/firmware는 변경하지 않았고 quick은 재실행하지 않았다. E73의 기존 production quick 50/50 OK는 과거 근거이며 새 Profile/standalone top의 통합 검증을 뜻하지 않는다.
