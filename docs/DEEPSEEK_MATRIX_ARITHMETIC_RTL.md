# DeepSeek R1-C1 산술 RTL 후보 — E78 / V-DP46

**구현:** FP8 E4M3 activation × FP4-expanded E4M3 weight의 별도 FP32 multiply/add,
K32 activation scale → 행별 weight scale → FP32 partial 누적, 최종 BF16 RNE.
E73의 외부 opaque mock을 실제 합성 가능한 산술 RTL로 대체하는 **별도 standalone top**을 추가했다.
기존 production SoC/GEMV/VFU/CPU/DM/FPGA top은 수정하지 않았다.

소유자가 2026-12-14에 곱셈·누적·scale·BF16 rounding 구현을 지시했다.
기준은 로컬 `origin/main` b7c66f9(PR71), 브랜치 `feature/deepseek-matrix-arithmetic`다.
E76/V-DP44, E77/V-DP45는 별도 로컬 브랜치의 예약 번호이므로 이번 기록은 E78/V-DP46을 사용한다.

**E72 CPU 후보의 RTL 구현이며 수치정책의 최종 채택은 아니다.** E74의 원본 backend 대조 후 정책 채택 방침과
R02 미완료 상태를 유지한다. GPU tree/FTZ/scale 재결합이 이 후보와 다르면 RTL 수정 또는 정책 재검토가 필요하다.
이번 사용자 지시로 해당 후보 구현에 한해 R1-C1 미착수 상태를 해제했다.

## 구현 범위

| 파일 | 역할 |
|---|---|
| `acc/deepseek_r1/r1_matrix_math.sv` | 입력 snapshot·순서/형식 guard, FP32 곱셈/덧셈/scale, 16행 raw/partial, BF16 RNE, stop flush |
| `acc/deepseek_r1/r1_matrix_top.sv` | 기존 E73 consumer top의 math 포트를 실제 engine에 연결하는 별도 wrapper |
| `acc/deepseek_r1/tb_math/` | 단독 수치/취소/guard 시험, 실제 R0/decoder/native/consumer 연결 시험, RTL mutation runner |
| `prof/check_deepseek_matrix_math.py` | 기존 C O0/O2와 독립 Fraction 기준 대조·fixture 생성·source hash/결과 기록 |

```mermaid
flowchart LR
    R0[R0 AXI COPY / CQ] --> Native[Native bridge / arbiter / lease]
    Native <--> Bank[논리 weight / scale bank]
    Decoder[FP4 decoder] <--> Native
    Native --> C0[R1-C0 consumer]
    Inputs[Activation / scale / FP32 seed sideband] --> C0
    C0 -->|start / op| C1[R1-C1 FP32 산술 후보]
    C1 -->|FP32 partial / 최종 BF16| C0
    C0 --> Sink[Result / checkpoint / done]
```

Bank는 시험기의 native SRAM responder이며 실제 SRAM macro가 아니다. 외부 image도 AXI memory-model 입력이다.
wide sideband가 실제 activation/partial DMA나 CPU driver를 구현한 것은 아니다.
기존 192B `MATRIX_JOB`은 계속 UNSUPPORTED다.

## 수치와 상태 계약

- 첫 subset은 E73의 `source=FP4`, `bank=E4M3`, `ROW_K32`, layout `0x01010304`, policy label1이다.
  M tile 1..16행, K tile 32..512/32배수이며 K512 사이의 checkpoint는 FP32를 유지한다.
  다른 FP8-weight/BF16/FP32/router matrix나 attention/nonlinear 연산기는 이번 범위가 아니다.
- 각 row/K32는 raw FP32 +0부터 시작해 K 증가 순서로 **별도 MUL 후 ADD**한다. FMA는 사용하지 않는다.
  scale은 activation E8M0를 먼저, 해당 row E8M0를 다음에 각각 곱하고 이전 FP32 partial에 더한다.
  scale 중간 underflow/overflow도 이 순서의 결과다. E8M0 code0은 0이 아니라 2^-127이다.
- BF16은 최종 K tile에만 RNE/ties-to-even으로 변환한다. 유한 overflow/gradual underflow·±0를 유지하고,
  NaN은 quiet NaN으로 출력한다. 기존 후보와 **NaN 분류만 비교**하며 sign/payload bit 동등성은 보장하지 않는다.
  FP exception status를 architectural 출력으로 제공하는 구현은 아니다.
- 기존 vendored `fpnew_fma` FP32 unit 하나를 MUL/ADD 모드로 공유한다. 2단 pipeline을 사용하지만
  dependency와 lane을 직렬 처리한다. **처리율 최적화·120 MHz timing 검증 결과가 아니다.**
- 최대 16행의 raw/total을 보관하고 한 word의 활성 lane을 차례로 처리한다. 입력은 handshake 때 snapshot한다.
  K/bank/mask/first/last 순서, finite activation, FP4 exact-expanded code, scale255, K32 scale 안정성을 검사한다.
  E73이 job geometry/lease/lineage를 먼저 검증하며 engine은 consumer 포트의 subset guard만 추가한다.
- 결과는 ready 전까지 유지한다. stop은 이 전용 FPU의 pipeline을 clocked flush하고 결과/partial을 무효화한다.
  이미 제시된 start/op는 stop 동안 수락·폐기해 기존 consumer의 offered-transaction drain을 막지 않는다.
  `halted`는 reset, 완료 후 결과 수락, 또는 FPU flush가 완료된 IDLE에서만 성립한다.
- 연결 lint에서 stop→result-valid/busy→consumer stop 조합 루프를 발견해 result-valid/halted를
  clocked engine state로부터 생성하도록 수정했다. UNOPTFLAT 경고를 억제하지 않는다.

## 검증

```sh
bash acc/deepseek_r1/tb_math/run.sh
```

전용 suite 결과:

- C O0/O2 + 독립 Fraction: **279사례, 4,234행**. 유한 E4M3 activation254개 × signed E2M1 weight16개
  = **4,064 product 조합**을 K32 accumulator에 넣어 검사했다. 가능한 모든 K32 dot 조합의 전수 검증은 아니다.
- K32..512 모든 tail, M1..16, 비활성 lane NaN/scale255 padding 무시, 입력 snapshot, signed zero,
  scale0/1/127/253/254·중간 overflow/underflow·재확대·반대 부호 infinity 누적의 NaN 분류, BF16 even/odd tie·최종 overflow·subnormal,
  비최종 tile BF16 억제·FP32 partial 보존을 대조했다.
- 실제 arithmetic RTL 단독: 위 279사례/4,234행, stop phase48, invalid operand8 통과.
- 실제 loader/COPY/CQ/compact decoder/native/consumer/math 연결: **4 stall seeds ×32 cases =128 case-runs,
  128 tile-runs**. N640/1024/1280의 K512 checkpoint 연속성, held result, fault/stop/epoch2 재실행을 C 후보와 대조했다.
- **RTL semantic 변이9종 검출:** BF16 truncation, weight scale 누락, activation scale 누락,
  raw 누적 훼손, 조기 BF16 partial, stop flush 제거, operand guard 제거, result hold 제거, 비활성 scale padding 검사 재도입.
  compile 실패나 timeout은 검출 성공으로 세지 않는다.
- 전체 연결 top strict lint 통과. vendor 파일의 lint만 제외하고 자체 RTL은
  UNUSEDSIGNAL/PINCONNECTEMPTY 외 경고를 허용하지 않는다. source42개 전후 SHA256 일치. 기존 production6 subtree의 기존 파일897개도 기준과 동일하다.

비활성 scale padding이 바뀔 때 기존 whole-word 안정성 검사가 정상 입력을 거부하는 결함을 새 시험으로 재현했다.
[수정 전 실패](experiments/raw/deepseek_matrix_math_padding_prefx_e78.out)를 보존하고 활성 lane만 비교하도록 수정했다.
PADDING 변이가 같은 실패를 다시 검출한다.

[결과 JSON](../prof/deepseek_matrix_math_run.json), [원시 출력](experiments/raw/deepseek_matrix_math_e78.out).
기존 production `CCACHE_DISABLE=1 ./reproduce.sh quick`도 **50/50 OK, 종료0, 보고된 cycle delta0**로 통과했다.
[production 회귀 raw](experiments/raw/deepseek_matrix_math_quick_e78.out)는 새 standalone 산술 top의 통합 시험과 구분한다.

## 미완료

원본 GPU/backend bit 대조·정책 채택(R02), 전체 모델 정확도, 다른 matrix 형식과 attention/nonlinear,
실제 SRAM/DDR/SoC/CDC/격리/operand-result DMA, ASIC macro/DFT/STA, 합성·P&R·면적·전력·성능은 미검증이다.
기존 production subtree가 불변이라는 사실은 새 standalone top의 물리 timing 증명이 아니다.
P5/V-G6 및 공유 DDR 물리 구현 범위는 이번 지시로 확장하지 않았다.
새 다운로드/GPU/합성/유료 자원/외부 게시 작업은 수행하지 않았다. 보고서 도구는 기존 로컬 wheel 캐시를 별도 venv에서 재사용했다.
