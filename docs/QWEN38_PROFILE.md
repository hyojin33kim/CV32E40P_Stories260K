# Qwen3.8-2.4T-A95B 정적(이론) 프로파일 (E54, 2026-12-09)

브랜치 `profile/qwen38-static`(기준 main cba3718). **미보정 이론 추정**이며 측정·실행 결과가 아니다. RTL/펌웨어/합성/가중치/DeepSeek 파일은 건드리지 않았다.

## 결론
1. 32타일 EP·4-bit expert·포트 3개 기준 이론 상한은 **eff 70%에서 19.2 tok/s, 100%에서 26.8**(MTP 가정 1.5–1.8×: 28.8–34.5 @70%). 포트 2개(fallback)는 13.0 / 18.3. **30 tok/s는 MTP 가정이 맞거나 64타일일 때만 보인다.**
2. **Stories260K held-out 보정은 사전등록 기준 불합격**(ctx128 −57.6%, ctx512 −79.6%). 원인은 모델 구조: 대역폭 전용 식은 ctx 증가분의 87%인 softmax 연산 성장을 설명하지 못한다. 따라서 Qwen 결과는 **"미보정"** 유지. 외삽 보류 조건(원인 규명 전)은 충족했고, 합격선은 바꾸지 않았다.
3. 그 불합격은 Qwen 식의 **"연산 한계 없음" 가정이 측정 시스템에서는 틀렸다**는 증거다(아래 3단). Qwen 타일에서 attention/GDN 연산이 한계가 되는지는 미검증이며, 이 가정이 가장 큰 숨은 위험이다.

## 1단 — 연산 인벤토리 (`prof/qwen38_matrix_inventory.csv`, 43 operator)
- 사실: 닫힌식 파라미터 합 2,446,182,725,504 = `total_size`(4,892,365,451,008 B, 2 B/param)/2, 차이 0(main 2,419.80B + MTP 26.38B). 활성 파라미터 main 93.25B/token. 층 구성 full_attn 23 + GDN 69.
- 사실: MTP fc(2H→H)+norm 3H를 빼면 차이가 정확히 134,242,304 = 2H²+3H. 정수 일치라 우연일 가능성은 낮지만 **텐서명은 미검증**.
- 한계(미검증): `config.json`은 HF 원본이 아니라 전사본(헤더 `_source`), `total_size`도 지시서 인용값이다. 일치는 "전사 config와 인용 total_size의 합치"이지 원본 대조가 아니다. 닫힌식은 생성기와 같은 shape 이해를 쓰므로 shape 해석 오류는 독립적으로 잡지 못한다(총량 오류만 잡음). norm류는 fp8 바이트로 계수(~1.6M 파라미터, 무시 수준). 라우터/shared gate의 fp8 저장은 가정.
- mutation 14/14 검출: num_experts, moe_intermediate_size, linear_num_value_heads, num_hidden_layers(핀 on/off 각각), oracle dtype bytes, expert/non-expert bits, MTP fc 제거, opmap/inventory 변조.

## 2단 — 타일 모델 (`prof/qwen38_tile_model.py`, 스윕 `prof/qwen38_tile_sweep.csv`)
| 구성 | eff 100 / 75 / 70 (tok/s) | MTP 1.5–1.8× @70 (가정) |
|---|---|---|
| 4-bit 32T 3p (결정) | 26.8 / 20.5 / 19.2 | 28.8–34.5 |
| 4-bit 32T 2p (fallback) | 18.3 / 13.9 / 13.0 | 19.6–23.5 |
| 4-bit 64T 3p | 32.3 / 25.5 / 24.0 | 36.0–43.2 |
| 4-bit 64T 2p | 23.0 / 17.9 / 16.8 | 25.2–30.2 |
| FP8 64T 2p | 13.4 / 10.3 / 9.6 | 14.4–17.3 |
- 사실: reference_calc와 seed 1/40000 trials에서 값 비트 단위 일치(최대 부하 1.863/1.499, 충돌확률 0.775/0.481). Monte Carlo는 정확해(다항식 계수)와 1% 이내(1.863 vs 1.8601, 1.499 vs 1.4978).
- 추가(요청 범위 밖, 기본값과 분리): t_rs 0.5/1/2 µs 스윕 → 32T/3p/70%: 19.8 / 19.2 / 18.2. GDN state + KV 읽기(ctx 8192, 이상적 shard) 포함 시 19.1 @70%(영향 약 0.5%).
- 가정(미검증): 균일 라우팅, 링크 t_rs 1µs·hops=tiles/2, 직렬 합산(겹침 없음 = 보수적), 연산 한계 없음, 모든 non-expert 이상적 shard. MTP 배수·수락 길이 2.3은 가정이고 MTP 층 자체의 비용은 미모델.
- mutation 9/9 검출: ports, PORT_BW, t_rs, eff 오적용 2종, 충돌 부하 무시 2종, lm_head 항 제거, expert bits 무시. (ports 변이는 "행 없음"으로 검출 — 약한 형태.)

## 3단 — Stories260K held-out (사전등록: `docs/QWEN38_CALIBRATION_PREREG.md`, 결과 계산 전 커밋 1c6928e)
- 사실: 헤더 dim 64 / hidden 172 / 5층 / 8 heads / 4 kv heads / vocab 512 / seq 512. 이전의 "dim 288"은 이 모델 값이 아니다.
- 결과: k 1개를 ctx1(184,546)에 맞춘 M0 예측 ctx128 213,431 vs 실측 502,958(−57.6%), ctx512 300,769 vs 1,474,429(−79.6%). **불합격**(합격선 ±10%).
- 불일치 위치: 실측 ctx 증가분 중 softmax 87%(ctx512 +1,126,362), AV 8%, QK 5%. 가중치 GEMV 단계는 모든 ctx에서 95,879로 동일. 사전 예상(불합격)과 일치.
- 사실: 이 시스템의 가중치 단계는 DDR 대역폭 지배가 아니다. DDR 없을 때 78,036, DDR 모델 포함 95,879(+17,843, +23%). fp32 가중치 259,328개 / 4 MAC lane = 64,832 cycles가 하한이므로 lane 한계가 지배(추정).
- 해석(추정): 이 시험은 Qwen 식의 핵심 파라미터(DDR5 유효 효율 70%)를 측정하지 못한다. 합격했더라도 `t_comm`은 보정되지 않는다. 70% 기준은 기존 DDR4 모델 값(13.44/19.2)에서 온 것으로 그대로 가정으로 남는다.
- mutation 4/4 검출(dim 288, 가중치 dtype, KV dtype, ctx128 보정 유출).

## 후속(E55): 연산·장문맥 항 검토 (`prof/qwen38_compute_term.py`, 승인 후 추가)
- 정정(사실): 3단 사전등록 문서는 **실측 STAGE 표를 읽은 뒤** 작성됐다. 모델 예측값은 계산 전이었지만 "완전한 블라인드"는 아니다. 아래 A는 처음부터 **사후·비블라인드 진단**으로 표기한다.
- A (Stories260K 진단, 사후): stage별 `a + b·(ctx-1)`을 ctx1·ctx128로 맞추고 ctx512 예측 — 총합 -0.6%, softmax -0.8%, AV -0.8%, QK +1.0%(진단 합격선 10%). ctx 증가는 위치 수에 선형이고 softmax가 약 2,187 cycles/위치(= 40개 layer·head 쌍 × 약 55). 즉 ctx 항을 **위치당 연산 비용**으로 모델링하는 것이 가능하다. 이 값은 이 CPU/VFU 구현의 것이며 Qwen 타일에 이전되지 않는다.
- B (Qwen, 이론): full-attention 23층만 KV를 읽는다(GDN 69층은 ctx 무관 상태 약 1.16 GB/token).
  - KV 읽기 12.35 GB/token @262K(1 B/원소, 2 B면 24.7 GB), attention MAC 198 GMAC/token(총 289 GMAC), exp 3.9억 개/token.
  - 이상적 shard 가정에서 대역폭 영향은 작다: 32T/3p/70% 19.2 → 18.0 tok/s(262K, KV 1 B). **KV를 head 4개의 4타일에만 둔 최악 경계**에서는 12.7(262K) / 15.3(128K), 2 B 원소면 9.5 / 12.7.
  - 연산: 70% 속도에서 타일당 필요 MAC률은 58(8K) → 110(128K) → 162 GMAC/s(262K). 타일의 실제 MAC 처리율이 정해져 있지 않아 연산 한계 여부는 **판정 불가(미검증)**. 판정에는 타일 MAC 배열 사양이 필요하다.
- 결론(추정): 장문맥에서 KV의 shard 방식(미해결 항목 2)이 속도에 가장 크게 영향한다. 연산 항은 타일 MAC 사양 없이는 닫히지 않는다.
- mutation 4/4 검출(GQA 무시, KV 원소 크기, attention head 수, full-attention 간격).

## 미해결 항목 상태 (지시서 §4)
1 포트 3 vs ring 충돌: 미해결(headline 3p, fallback 2p 병기). 2 GDN key head 16/KV head 4의 32타일 shard: 미해결(모델은 이상적 shard 가정, KV head 4개라 균등 분할 불가 — 위험). 3 expert 활성 분포: 미확인(균일 가정). 4 expert 4-bit 정확도: 미확인. 5 원본 config/shard 헤더: 미확인(우회 안 함). 6 DDR5 효율: 가정. 7 DeepSeek PR 충돌: 공용 파일 변경은 마지막 커밋에만.

## owner 결정 요청
- 3단 합격선은 그대로 불합격으로 기록했다. 다음 중 새 사전등록 시험을 열지 결정 필요: (a) 보정 목적을 "DDR 대역폭 배율"로 한정하고 가중치 단계(95,879)만 비교, (b) 연산 항(softmax/QK/AV per-position cycle)을 포함한 확장 모델. 어느 쪽도 이번 불합격의 합격 기준을 바꾸지 않는다.
- Qwen attention/GDN 연산 한계 검토(연산 항 추가) 착수 여부.

## 재현
`python3 -I prof/check_qwen38_inventory.py`, `python3 -I prof/qwen38_tile_model.py --opmap prof/qwen38_opmap.csv --config prof/qwen38_config.json`, `python3 -I prof/check_qwen38_tile_model.py`, `python3 -I prof/qwen38_calibration.py --check`. 원본 출력: `docs/experiments/raw/qwen38_profile_e54.out`.
