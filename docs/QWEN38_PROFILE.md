# Qwen3.8-2.4T-A95B 정적(이론) 프로파일 (E54, 2026-12-09)

브랜치 `profile/qwen38-static`(기준 main cba3718). **미보정 이론 추정**이며 측정·실행 결과가 아니다. RTL/펌웨어/합성/가중치/DeepSeek 파일은 건드리지 않았다.

## 결론
1. 32타일 EP·4-bit expert·포트 3개 기준 이론 상한은 **eff 70%에서 19.2 tok/s, 100%에서 26.8**(MTP 가정 1.5–1.8×: 28.8–34.5 @70%). 포트 2개(fallback)는 13.0 / 18.3. **30 tok/s는 MTP 가정이 맞거나 64타일일 때만 보인다.**
2. **Stories260K held-out 보정은 사전등록 기준 불합격**(ctx128 −57.6%, ctx512 −79.6%). 원인은 모델 구조: 대역폭 전용 식은 ctx 증가분의 87%인 softmax 연산 성장을 설명하지 못한다. 따라서 Qwen 결과는 **"미보정"** 유지. 외삽 보류 조건(원인 규명 전)은 충족했고, 합격선은 바꾸지 않았다.
3. 그 불합격은 Qwen 식의 **"연산 한계 없음" 가정이 측정 시스템에서는 틀렸다**는 증거다(아래 3단). Qwen 타일에서 attention/GDN 연산이 한계가 되는지는 미검증이며, 이 가정이 가장 큰 숨은 위험이다.

## 1단 — 연산 인벤토리 (`prof/qwen38_matrix_inventory.csv`, 43 operator)
- 사실: 닫힌식 파라미터 합 2,446,182,725,504 = `total_size`(4,892,365,451,008 B, 2 B/param)/2, 차이 0(main 2,419.80B + MTP 26.38B). 활성 파라미터 main 93.25B/token. 층 구성 full_attn 23 + GDN 69.
- 사실: MTP fc(2H→H)+norm 3H를 빼면 차이가 정확히 134,242,304 = 2H²+3H. 정수 일치였고, 텐서명은 E57에서 원본 index로 확정됐다(`mtp.fc.weight` [8192,16384], `mtp.norm`, `mtp.pre_fc_norm_embedding`, `mtp.pre_fc_norm_hidden`; 아래 "원본 대조").
- 한계: 이 절의 오라클 일치는 작성 시점에는 "전사 config와 인용 total_size의 합치"였다. 2026-12-10에 원본 config/index/shard 헤더 6개와 대조해 닫았다(아래 "원본 대조", E57). 단, 닫힌식은 생성기와 같은 shape 이해를 쓰므로 shape 해석 오류는 독립적으로 잡지 못한다(총량 오류만 잡음). norm류는 fp8 바이트로 계수(~1.6M 파라미터, 무시 수준). 라우터/shared gate의 fp8 저장은 가정.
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
  - 연산(정정): 위 표의 "타일당 GMAC/s"(58→162)는 **평균 부하** 기준이라 과소평가다. 층이 순차이고 느린 타일이 각 층을 결정하므로 병목 타일(max load) 기준으로 다시 계산한 것이 아래 C다.
- C (v1 결정 구성, `qwen38_compute_term.py` Part C): ctx 32K, head 분할(KV는 4타일에서 읽는 최악 경계), 32T/3p, 4-bit expert. 병목 타일 MAC = expert 8.63 G(max load 1.863 × 92층 × 3HI) + non-expert 1.42 G + attention 0.77 G = **10.81 GMAC/token/tile**.
  - 메모리 시간 36.9 ms(eff 100%) / 52.7 ms(eff 70%). 연산 시간 32.2 ms(336 GMAC/s) / 21.6 ms(500).
  - **연산·읽기를 완전히 겹치면** 336/500 모두 메모리 지배: 25.1(eff100) / 18.0(eff70) tok/s. 단 336은 eff 100%에서 메모리와 거의 균형(연산 32.2 vs 메모리 36.9 ms)이라 여유가 적다.
  - **완전 직렬**이면 eff100 기준 336에서 13.9(-45%), 500에서 16.3(-35%) tok/s. 즉 가중치 스트림과 연산의 **겹침(double buffering)이 필수 설계 요건**이다. 겹침 정도는 타일 설계 미정으로 미검증.
  - 정정: 앞서 대화에서 낸 "직렬 시 -15%/-10%"는 평균 부하 기준이어서 틀렸다.
- 결론(추정): 장문맥에서 KV의 shard 방식(미해결 항목 2)이 속도에 가장 크게 영향한다. 연산 항은 타일의 MAC 처리율과 겹침 정도가 정해져야 닫힌다(C 참조).
- owner 확정(2026-12-09): v1 목표 ctx 32K, KV/GDN은 head 분할로 시작(GDN은 value-head 분할), 8타일 그룹은 ring에서 연속 배치(sequence 분할 전환 여지), MAC 최소 336·설계 목표 약 500 GMAC/s.
- mutation 4/4 검출(GQA 무시, KV 원소 크기, attention head 수, full-attention 간격).

## 확정 타일 사양 (owner 확정 2026-12-09) 과 이 사양의 이론 속도
| 항목 | 확정값 | 상태 |
|---|---|---|
| 공정 | 삼성 8nm | 사실(owner 확정). PDK/라이브러리/메모리 컴파일러 자료는 미확인 → 1 GHz 타이밍·면적·전력 **미검증** |
| MAC 배열 | 512 MAC × 1 GHz = 512 GMAC/s (출력 16행 × 32 내적, 스트리밍 GEMV 엔진) | 확정. 최소 요구 336, 이 값은 1.5배 마진 |
| 활성값 | FP8 | 확정 |
| 4-bit 가중치 | 블록 32 공유 scale, 블록 내 누적 후 scale 곱, FP32 누적 | 확정. 원소 타입(FP4 E2M1 대 INT4)과 scale 형식은 명시되지 않아 **FP4(E2M1)+블록32 scale로 가정**(repo DeepSeek 소스 감사의 FP4 K32 scale 방식과 같은 계열). 정확도(미해결 4)는 미검증 |
| prefetch SRAM(L4, 약 5.4 MB) | 제외 | 확정. 필수 온칩 SRAM 약 1 MB(추정) |
| KV/GDN | v1 ctx 32K, head 분할, 8타일 ring 연속 배치 | 확정(앞 절) |
- 파생(사실, 산식): 가중치 스트림 168 B/cycle = 4-bit 336개/cycle → MAC 이용률 약 66%(eff 100%) / 46%(eff 70%).
- 이론 속도(32K, 32T/3p, head 분할 KV 4타일 경계, 병목 타일 연산 10.81 GMAC/token): 연산 21.1 ms, 메모리 36.9 ms(eff100)/52.7 ms(eff70).
  - 읽기·연산 **겹침**: 25.1(eff100) / 18.0(eff70) tok/s — 메모리 지배.
  - **완전 직렬**: 16.4(eff100, -35%) / 13.0(eff70, -28%) tok/s.
  - L4 제외로 통신 2.94 ms는 그대로 직렬 가산(숨기면 +6~9%의 상한을 포기).
- 미검증: 8nm에서 512 MAC @ 1 GHz 타이밍 수렴·면적·전력, DDR5 지연(FIFO 64 KB 가정), 양자화 정확도, 겹침 구현.

## 원본 대조 (E57, 2026-12-10)
owner 승인으로 HF 원본 `config.json`(3,951 B)과 `model.safetensors.index.json`(137,777 B)을 repo 밖 빈 폴더에 받고, shard 6개의 헤더만 HTTP Range로 읽었다(8바이트 길이+JSON, 합계 약 23 KB; 가중치 본체 없음). `prof/check_qwen38_original.py`(O1–O6, mutation 9/9 검출).
- 사실(실행 확인): config 21개 키 불일치 0. `layer_types`는 4층마다 full attention(23)/linear(69)이고 92층 모두 텐서 계열과 일치. index 텐서 1,609개·shard 213개가 config에서 독립 유도한 이름집합과 같고, 유도 shape 합 2,446,182,725,504 param × 2 B = `total_size` 4,892,365,451,008(이제 원본 값). 읽은 헤더 194개 텐서는 전부 BF16이고 유도 shape와 일치, 연산표(`qwen38_opmap.csv`)와 106건 일치.
- 확정된 것: MTP 텐서명(`mtp.fc.weight` [8192,16384]=2H→H, norm 3개, full attention+MoE 1층). 연산표에서 MTP 층에 붙은 "assumed" 표기는 이제 근거가 있으며 CSV 문구는 그대로 둠(생성기·핀 회귀를 건드리지 않기 위함).
- 새로 안 것: expert 가중치는 층마다 융합 텐서 2개(`experts.gate_up_proj` [512,4096,8192], `experts.down_proj`)다. expert 단위 배치는 expert 축 분할이 필요하다. 체크포인트 dtype은 BF16이라 4-bit/FP8은 변환을 전제한다. `mamba_ssm_dtype`=float32(GDN 상태 fp32 가정을 뒷받침), `attn_output_gate`=true(q_proj가 gate 포함 32768).
- 미검증: shard 213개 중 6개 헤더만 읽음(`down_proj`의 개별 shape는 직접 관측하지 못했고 총합 일치로 뒷받침). transformers 모델링 코드와의 연산 의미 대조(GDN head 묶음 포함) 미수행. HF 응답이 원본이라는 점은 HTTP 응답에 의존. 속도 숫자의 미보정 상태는 바뀌지 않는다.
- 원본 파일은 repo에 저장하지 않았다(sha256 앞 16자리만 raw에 기록). 재현: 같은 파일을 받아 `python3 -I prof/check_qwen38_original.py --orig <config·index 폴더> --hdr <헤더 폴더> --selftest`. 원본 출력: `docs/experiments/raw/qwen38_original_e57.out`.

## 모델링 코드 확인 (2026-12-10, 소스 읽기, 실행 아님)
owner 승인으로 transformers `main` 브랜치의 `modeling_qwen3_5_moe.py`(101,496 B)를 repo 밖 빈 폴더에 받아 읽었다(태그 v4.57.3에는 이 모델 파일이 없다). 코드는 repo에 저장하지 않았고 테스트로 만들지 않았다.
- GDN: query/key는 16 head, value는 128 head이고 `repeat_interleave(8, dim=2)`로 **key head 1개가 연속된 value head 8개**를 담당한다. value head를 타일에 연속 4개씩 나누면 key head는 정확히 타일 2개가 공유한다(확정한 head 분할 설계와 일치). **인터리브 분할은 쓰면 안 된다.** 상태는 head별 [128,128] fp32이다.
- full attention: q_proj는 head마다 [query|gate]가 붙은 형태(gate는 sigmoid로 출력에 곱함), k_norm/q_norm은 head_dim 단위. MoE: router는 softmax 후 top-10을 다시 정규화, shared expert 출력에 sigmoid gate를 곱한다. expert `down_proj`는 [512, 8192, 2048]로 코드에서 직접 확인했다(헤더 미관측분 보강). 이상은 연산표와 일치한다.
- 미확인: 이 소스에는 MTP 구현이 없어(`mtp.*`는 로드 시 무시) MTP 내부 연산 의미는 텐서 이름만 확정이다. 파일은 현재 main 브랜치 것이라 config의 `transformers_version`(4.57.3)과 다를 수 있다. GDN 상태 rollback(`get_recurrent_states_to_keep`)이 있어 투기적 디코딩의 상태 비용은 별도 항목이다.

## 민감도 분석 (E59, 2026-12-10)
`prof/qwen38_sensitivity.py`(`--check`: 기준 일치와 mutation 6/6 검출). 전부 이론이며 측정이 아니다. 원본 출력: `docs/experiments/raw/qwen38_sensitivity_e59.out`.
- **A 라우팅 편향**(32T·4-bit·3포트; 값은 eff70/eff100 tok/s): 균일 최대 부하 1.86(19.2/26.8). Zipf s=1.0에서 인기 expert가 id상 인접해 한 타일에 몰리는 배치(clustered)는 4.28(10.0/14.1)로 무너진다. 임의 배치의 16순열 평균은 1.85(19.3/26.9)로 둔감하지만 **한 번의 불운한 배치(16순열 최악)는 2.01(18.2/25.4), s=1.5에서 2.14(17.4/24.3)**까지 나빠진다. 인기도를 알고 balanced 배치를 하면 균일 가정보다 낫다(s=1.0에서 1.69, 20.5/28.6). 따라서 위험은 편향의 크기보다 "배치가 편향과 우연히 겹치는지"이며, 실제 활성 분포 측정과 층별 balanced 배치 profiler가 효과적이다. 가정: 층마다 같은 Zipf 형태, 실제 분포 미측정.
- **B 가중치 포트 대 ring**(t_rs 1 µs, eff70/eff100 tok/s): 2 가중치+2 링크(4포트) 13.0/18.3; 3+2(5포트) 19.2/26.8; **3+1 단방향 ring(4포트)은 최악 18.2/24.9** [정정(E62): 처음 발표값 16.5/21.8(62 hop)과 '최선 32 hop' 사례는 hop 수를 phase당 62로 넣은 오류]; 2포트를 1.5배속으로 올리면 3+2와 같다(19.2/26.8, 링크 2개 유지). 3+1이 2+2보다 빠른 조건은 ~~t_rs < 2.90 / 2.03 µs~~ → **정정: t_rs < 8.90 µs(eff70) / 6.23 µs(eff100)**이다(E62). 단, DDR PHY 링크가 반이중이면 한 포트로 송수신을 겸하므로 유효 t_rs가 커질 수 있다(미검증). 권고(조건부): 포트 속도 상향(2포트 1.5배속)이 가능하면 가장 안전하고, 아니면 3+1을 후보·2+2를 fallback으로 두며 hop 지연 측정이 먼저다.
- **C MTP 실효 배수**(512 GMAC/s, ctx 32K, tau=2.3 = n=3·p=0.74 또는 n=4·p=0.64): 독립 라우팅이면 n=3 x1.52, n=4 x1.34(eff100; eff70 x1.51/x1.33). 완전 상관(검증 토큰이 같은 expert)이면 memory는 늘지 않으나 연산이 n배로 늘어 **연산 한계**가 되어 x1.35/x1.02(eff100; eff70 x1.89/x1.42). p=0.8이면 독립 n=3 x1.62, n=4 x1.72. n=2는 tau<=2라 2.3에 못 미친다. 따라서 기존 가정 1.5~1.8배는 **하한 쪽(1.3~1.5)**이 현실적이고 상한은 수락률이 높을 때만 도달한다. 완전 상관이 상한이 아니다. 미반영: GDN 상태 rollback, 1개 MTP 층의 연쇄 재사용 정확도, t_rs 단일값.

## 링크 payload 직렬화와 hot expert 복제 (E62, 2026-12-10)
`prof/qwen38_link_repl.py`(`--check`: 기준 일치 + mutation 6/6 검출, `qwen38_sensitivity.py --check` 6/6 재검증). 전부 이론이며 측정이 아니다. 원본 출력: `docs/experiments/raw/qwen38_link_repl_e62.out`.
- **E59 Part B 정정(제 오류).** `comm = 2·L·hops·t_rs`에서 hops는 phase당 값(양방향 ring 16)이다. 3+1 단방향 최악을 층당 값 62로 넣어 비용이 2배였다. 정정: phase당 31. 3+1 단방향 최악은 18.2/24.9 tok/s(eff70/100, t_rs 1 µs), 3+1이 2+2보다 빠른 조건은 t_rs < 8.90 / 6.23 µs(기존 2.90 / 2.03 µs는 오류). '왕복 최선 32 hop' 사례는 근거 없어 삭제. A, C 결과는 영향 없음. E59의 검사는 같은 62를 기준값으로 고정해 두었기 때문에 이 오류를 잡지 못했다. E62에서 "62로 되돌리면 검출"을 mutation으로 추가했다.
- **D 링크 payload.** layer당 payload 16 KB는 56 GB/s에서 0.293 µs/hop(링크 대역=포트 대역은 가정). cut-through면 phase당 +0.29 µs뿐이라 tok/s 변화는 -0.1~-0.3%이다. store-and-forward는 hop마다 부과되어도 B(3+2) 26.8→26.2, 3+1 단방향 24.9→23.9(t_hop 1 µs, eff100)로 3~4% 이내이다. 4토큰 MTP 검증(64 KB)의 store-and-forward는 B 24.5, 3+1 21.4(eff100). 손익분기 t_hop(3+1 ≤ 2+2): lump/cut 8.90 / 6.23 µs, store-and-forward 8.61 / 5.94 µs(eff70/100). 결론: **payload는 포트 결정을 바꾸지 않는다.** 포트 결정은 hop 지연(수 µs 이내인지)과 단방향 링크 대역에 달려 있다.
- **E 복제.** 타일 DDR 64 GB 중 가중치 39.00 GB(4-bit expert, 나머지 FP8), 예약 4 GB(가정) → 여유 21.00 GB, expert 25.17 MB × 93 expert 층 → **복제 8개/층/타일**. 복제본은 출발 타일의 라우터가 최소 부하 타일에 보낸다고 가정(이상적). 최대 부하(괄호는 eff70 tok/s, r=0 → r=8): s=1.0 clustered 4.27(10.0) → 1.98(18.4), random 1.84(19.4) → 1.50(22.2), balanced 1.70 → 1.46; s=1.5 clustered 6.59(6.9) → 2.07(17.8), random 1.79(19.7) → 1.28(24.7), 불운한 순열 1.88(19.0) → 1.32(24.2). 즉 복제는 clustered 같은 최악 배치에서 가장 크게 회복시키지만 균일(1.86)에는 못 미친다(2.07).
- **한계/반증 조건.** 복제할 expert를 고르려면 실제 인기도가 필요하다(이 분석은 규모만 알려준다). 인기도가 층마다 다르면 층별 profiler가 필요하고, 복제 선택이 틀리면 효과가 줄어든다. 링크 대역이 포트의 절반이면 D는 달라진다. 나머지 가정은 E59와 같다.

## 미해결 항목 상태 (지시서 §4)
1 포트 3 vs ring 충돌: 구성별 비교를 E59에 추가하고 hop 오류를 E62에서 정정, payload 직렬화는 결정에 영향 없음(미해결: hop 지연·반이중·링크 대역 측정 필요). 2 GDN key head 16/KV head 4의 32타일 shard: GDN은 연속 value head 분할로 해소(모델링 코드 확인), KV head 4개 분할은 v1 head 분할로 확정. 3 expert 활성 분포: 미측정(E59에서 편향 민감도만 계산: 임의 배치 최악 2.14까지). 4 expert 4-bit 정확도: 미확인. 5 원본 config/shard 헤더: E57에서 config·index 전체와 shard 6/213 헤더를 대조(불일치 0). 나머지 shard 헤더와 transformers 모델링 코드 대조는 미수행. 6 DDR5 효율: 가정. 7 DeepSeek PR 충돌: 공용 파일 변경은 마지막 커밋에만.

## owner 결정 요청
- 3단 합격선은 그대로 불합격으로 기록했다. 다음 중 새 사전등록 시험을 열지 결정 필요: (a) 보정 목적을 "DDR 대역폭 배율"로 한정하고 가중치 단계(95,879)만 비교, (b) 연산 항(softmax/QK/AV per-position cycle)을 포함한 확장 모델. 어느 쪽도 이번 불합격의 합격 기준을 바꾸지 않는다.
- Qwen attention/GDN 연산 한계 검토(연산 항 추가) 착수 여부.

## 수치 기준 (E63)
합성 데이터 수치 기준 v0.1(FP8×FP4 GEMV, GDN 상태 형식, 라우터, exp LUT)은 [QWEN38_NUMERIC_REFERENCE.md](QWEN38_NUMERIC_REFERENCE.md)에 둔다. 실제 가중치·GPU 일치는 미검증이다.

## 재현
`python3 -I prof/check_qwen38_inventory.py`, `python3 -I prof/qwen38_tile_model.py --opmap prof/qwen38_opmap.csv --config prof/qwen38_config.json`, `python3 -I prof/check_qwen38_tile_model.py`, `python3 -I prof/qwen38_calibration.py --check`. 원본 출력: `docs/experiments/raw/qwen38_profile_e54.out`.
