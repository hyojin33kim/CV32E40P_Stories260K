# Qwen3.8 타일 모델 — Stories260K held-out 보정 검증 사전등록

작성 시점: M0 예측값 계산 **전**(이 문서가 `prof/qwen38_calibration.py`보다 먼저 커밋된다). 정정: 작성자는 이 시점에 `prof/STAGE_PROFILE.md`의 실측 표를 이미 읽었으므로 완전한 블라인드는 아니다. 합격선과 절차는 이후 바꾸지 않는다.

## 사실 (repo에서 직접 읽음)
- `stories260K.bin` 헤더(`struct '7i'`): dim 64, hidden_dim 172, n_layers 5, n_heads 8, n_kv_heads 4, vocab 512(양수 = 분류기 공유), seq_len 512. 이전에 쓰이던 "dim 288"은 이 모델 값이 아니다(검증 안 된 값이었음).
- 실측(D2, 150 MHz, +DDR 모델, `prof/ddr_full_d2/summary.json` `fw_measured_cycles`): ctx1 184,546 / ctx128 502,958 / ctx512 1,474,429 cycles. 모두 HOLD 대비 bit-exact.
- 측정 구성의 가중치는 fp32(약 1 MiB, `docs/DDR_ARCH_PLAN.md:19`), KV cache는 fp32(`firmware.c:50-51`).

## 검증 대상 구조 (Qwen 타일 모델과 같은 구조)
Qwen 타일 모델은 **대역폭 전용** 식이다: 시간 = (읽는 바이트) / (유효 대역폭), 연산 한계 없음, ctx 의존 항은 KV/상태 읽기뿐이다.
이 구조를 Stories260K에 그대로 적용한 모델 M0:

    cycles(c) = k · (W_bytes + KV_bytes(c)) / (W_bytes + KV_bytes(1))  ·  cycles(1)  ⇔  cycles(c) = k' · (W_bytes + KV_bytes(c))

- W_bytes = 헤더에서 계산한 matmul 가중치 바이트(fp32): 층당 wq(dim·n_heads·head_size) + wk + wv + wo + w1 + w2 + w3, 5층 + 공유 분류기(vocab·dim), ×4 B. (RMSNorm 가중치는 제외 — 비-matmul.)
- KV_bytes(c) = c · 2 · n_layers · kv_dim · 4 B (모든 위치의 K,V를 1회 읽음), kv_dim = dim·n_kv_heads/n_heads.

## 보정 파라미터 목록 (사전 확정)
**1개**: `k'` (cycles/byte 배율). 대역폭 효율, 고정 오버헤드, 연산 병목을 모두 이 한 값이 흡수한다. 다른 파라미터는 없다.

## 절차
1. ctx1 한 점(184,546)으로만 `k'` 결정.
2. ctx128(502,958), ctx512(1,474,429)를 블라인드 예측.
3. **합격: 두 점 모두 |예측 − 실측| / 실측 ≤ 10%.** 합격선은 사후 변경 금지.
4. 합격 시 Qwen 결과 라벨 "보정된 이론 추정", 불합격 시 "미보정" 유지, STAGE 분해로 불일치 위치를 확인.

## 결과 보기 전의 예상 (추정, 사전 기록)
불합격할 것으로 예상한다. 근거: `prof/STAGE_PROFILE.md`에서 ctx 증가분의 대부분이 softmax/QK/AV(연산, ctx512에서 softmax 77%)이고 가중치 GEMV 단계(95,879)는 ctx와 무관하다. 이는 M0의 ctx 항(KV 읽기 바이트)이 아닌 연산 비용이다. 예상이 맞아도 이 시험은 "측정 시스템이 대역폭 지배 영역인가"를 가리는 데 쓰이며, 합격선은 그대로 적용한다.

## 이 시험이 보여주지 못하는 것
- DDR5·타일·링크·32타일 collective는 Stories260K에 없다. 합격해도 보정되는 것은 대역폭 배율 하나뿐이며 `t_comm`은 가정으로 남는다.
- 측정 시스템의 DDR 폭/클럭은 이 사전등록에서 가정하지 않는다(`k'`에 흡수).
