# DeepSeek FP4 matrix consumer 계약 v0.1 — E72 / V-DP40

**결론:** E71의 expanded-FP4 bank를 읽는 첫 consumer는 FP8 byte를 쓰더라도 **FP4 행별 K32 scale**을 유지해야 한다.
K512 경계의 partial은 FP32이며, 결과 sink가 받아들이기 전에는 consumer done/lease 반납을 허용하지 않는다.
이 문서와 `prof/deepseek_matrix_consumer_contract.py`는 **제안 계약과 실행 가능한 소프트웨어 모델**이다.
consumer/matrix RTL 구현이나 기존 E71 top에서의 실행 결과가 아니다.

기준 main `613a2d6`(소유자 PR67 병합), branch `profile/deepseek-matrix-consumer-contract`.
소유자의 병합 후 go를 다음 권고인 layout/scale/누적·partial 수명/port 계약 작업으로 진행했다.
A/group8/local512KiB 검토·P0=4K/B1/1tps·외부 logits/host sampling은 유지한다.
새 MATRIX_JOB 지원, numerical hardware 채택, GPU/설치/합성/추가 취득 승인은 이 계약으로 대체하지 않는다.

## 1. 지원 subset과 admission

첫 subset은 source `FP4_E2M1`, bank `FP8_E4M3`, scale `ROW_K32`만 받는다.
layout ID는 `E61_FP4_EXPANDED_4BANK_ROW_SCALE16`, 정책 ID는 `SERIAL_FP32_K32_V1_CANDIDATE`다.
이는 기존 FP8 block32×32 layout이나 E46 numeric_policy1/MATRIX_JOB을 재사용한다는 뜻이 아니다.
**기존 192B MATRIX_JOB은 여전히 UNSUPPORTED**이며 새 command byte encoding/MMIO는 정의하지 않았다.
아래 Tile은 직렬화되지 않은 별도 sideband 후보 레코드다.

| field | 제약·수명 |
|---|---|
| job / epoch / generation | 각각 nonzero uint32, 현재 lease epoch/generation과 일치 |
| m_total / m_start / rows | M≤129280, 시작16배수, rows=min(16,M−m_start) |
| n_total / k_offset / valid_k / last | N≤20480/32배수, offset512배수, valid=min(512,N−offset), last는 full N의 마지막 tile에서만1 |
| source/bank/scale/layout/policy | 위 FP4-expanded subset만 허용, source FP8 등은 별도 후속 계약 |
| activation / activation scale | FP8 valid_k byte + E8M0 valid_k/32 byte를 submit 때 snapshot. FP8 NaN code/scale255 거부 |
| FP32 checkpoint | 첫 tile은 live checkpoint 없음, 이후 job/epoch/M 배치/N/layout/policy·next_k 일치. generation은 이전보다 커야 함 |

tile admission은 lease READY 후 consumer start handshake에 대응하는 제안이다. 모델은 `lease_ready`와 token을 외부에서 받는다.
기존 controller가 이 Tile을 parse하거나 activation을 자동 load하는 것은 아니다.
잘못된 geometry/format/token/checkpoint는 native read나 결과 생성 전에 거부한다.
활성 operand와 입력 scale의 snapshot 후 원본 host bytearray를 변경해도 모델 결과는 변하지 않는다.

## 2. byte layout과 native read 계획

E61 compact→E71 decoder 완료 또는 E61 expanded image 적재 후의 bank를 사용한다.
출력 local row r, local K j의 weight는 **bank=r//4, word=j, byte lane=r%4**다.
M-tail의 비활성 lane은 연산하지 않는다. weight의 FP8 code는 E2M1에서 exact 확장된 16개 code만 허용한다.

FP4 scale의 canonical destination은 **bank4, byte16*r+g**(g=local K32 group)이며 word=r*4+g//4, lane=g%4다.
source image에서는 global row=m_start+r, source scale stride=N/32를 유지하고 K offset/32를 더한다.
K-tail이라고 source stride를 valid_k/32로 바꾸지 않는다. canonical destination의 유효 group만 소비한다.

모델의 순서는 전체 활성 row scale preload → j=0..valid_k−1 → 활성 bank 순서0..ceil(rows/4)−1이다.
한 native word만 outstanding이며 모든 접근은 read-only/BE=15다. consumer가 bank/scale를 쓰지 않는다.

| shape | scale word reads | weight word reads | 합계 |
|---|---:|---:|---:|
| M16/K512 |64|2048|2112|
| M3/K128 tail |3|128|131|

계산식은 rows×ceil((valid_k/32)/4) + valid_k×ceil(rows/4)다.
한 word의 최대4개 유효 weight는 논리 product 개수이며 물리 MAC lane 수·처리율·clock을 확정한 값이 아니다.
기존 E70/E71의 전역 단일-word 중재를 4-bank 병렬 처리나 DMA/compute overlap으로 해석하지 않는다.

## 3. 수치 정책 후보와 partial

각 row에서 다음 순서를 고정한 **독립 CPU 후보**다. GPU golden/R02 완료가 아니다.

1. K32 시작에 raw accumulator를 FP32 +0으로 clear한다.
2. K 증가 순서로 FP8 activation×FP8-expanded weight product를 FP32 rounding, FP32 add한다. FMA/정수 exact-tree로 대체하지 않는다.
3. K32 raw sum에 activation E8M0 scale → 해당 row weight E8M0 scale 순서로 각각 FP32 multiply한다.
4. 이전 FP32 partial에 scaled K32 값을 FP32 add한다. 모든 K32를 처리한 뒤 FP32 partial을 checkpoint로 넘긴다.
5. **K512 중간에는 BF16으로 내리지 않는다.** last tile에서만 최종 BF16 RNE 출력 후보를 만든다.

candidate는 gradual underflow를 유지하며 scale 중간 overflow/zero를 기존 C 후보처럼 처리한다.
동일 packed-FP4 source를 읽는 기존 scalar C `mf_dot(fmt=0)`의 O0/O2 및 독립 Fraction 연산과 대조한다.
실제 GPU reduction tree·FTZ·scale 재결합·NaN payload 동등성은 아직 정하지 않았다.
NaN은 FP32 비교에서 분류만 일치 대상으로 하며 GPU/RTL 예외 정책 전체를 검증한 것이 아니다.

checkpoint는 immutable FP32 bit tuple과 identity/next_k/previous_generation을 함께 보관한다.
중간 result를 sink가 받아들일 때만 checkpoint를 commit하고, done handshake 전에는 다음 tile을 받지 않는다.
중복·건너뛴 K offset, 이전 generation, 다른 job/epoch/행 tile/총 N/layout/policy의 partial 재사용을 거부한다.
stop 또는 오류는 해당 job의 checkpoint와 logical output-valid를 무효화한다. 실제 memory write rollback은 제공하지 않는다.

## 4. 기존 포트와 새로 필요한 포트

아래 방향은 **consumer 기준**이다. 기존 E71 top의 `_i/_o` 접미사는 top 기준이므로 반대일 수 있다.

| 경로 | consumer 방향 | 현재 상태 |
|---|---|---|
| c_req_valid/ready, bank3, word11, generation32, write=0, wdata=0, BE=15 |요청 out/ready in|E71 existing native client 포트. 이 모델을 실제 연결해 실행하지 않음 |
| c_rsp_valid/ready, rdata32, error |응답 in/ready out|E71 existing. accepted 요청과 pending 소유권을 유지 |
| consumer_start/done valid·ready·generation, halted |제어 out/ready in, halted out|E71 existing. 결과가 소비되기 전 done을 내지 않는 책임은 consumer 쪽 |
| Tile sideband + activation/activation scale load |in|**제안**, 현재 E71 activation load 경로/직렬화/물리 위치 없음 |
| FP32 checkpoint input/output + result valid/ready/discard |양방향/결과 out|**제안**, 아래 수명 규칙만 모델화. RTL data width·serialization·저장 경로 미확정 |
| consumer internal fault → stop/invalid 처리 |fault out|**현재 E70에 이 오류 입력 없음.** 다음 RTL은 fault→host/controller stop 연결과 job 무효화 경로가 필요 |

모델 Request의 epoch/generation/sequence는 **software correlation label**이다.
현재 E71 native response wire에는 이 tag들이 없다. stale-tag 변이 검사는 추상 계약의 검출력이며
실제 tagged bus/물리 late-response 배제·reset isolation 증명이 아니다. 실제 연결은 E70 arbiter의 pending owner와
native drain/epoch 재사용 조건을 지켜야 하며, 동일 endpoint의 늦은 응답을 tag 없이 독립 판별한다고 주장하지 않는다.

수치 fault나 잘못된 bank code/scale255를 검출하면 정상 done/partial 출력을 금지하고 fault를 유지한다.
native response error는 기존 controller가 poison할 수 있지만, consumer 내부 오류의 실제 연결은 위 신규 경로가 필요하다.
소프트웨어 `failed`를 실제 E70 `failed_o`의 연결 증거로 세지 않는다.

## 5. result·done·stop 수명

제안 상태 순서는 admission → scale preload → weight/K32 연산 → result held → done held → lease 반납이다.

- result는 job/epoch/generation/next_k/last·FP32 partials·최종 BF16만 포함한다. sink ready 전 payload는 불변이다.
- native pending이 없어도 result가 held이면 done/반납을 금지한다. result 수락 뒤 done을 controller ready까지 유지한다.
- stop은 이후 계획을 취소하되 이미 offered된 native request는 철회하지 않는다. 수락된 응답까지 정리한다.
- stop 중 held result는 그대로 유지하며 **sink가 discard를 명시**해야 halted가 가능하다. 취소 결과를 정상 commit할 수 없다.
- stop으로 checkpoint/output-valid를 무효화한다. 이미 물리 memory에 저장한 값의 rollback이나 token-level cache 복구는 모델 범위 밖이다.
- wrong/unsolicited response는 fatal로 처리하고 안전한 halted/discard를 허용하지 않는다. 복구에는 실제 isolation/reset 계약이 필요하다.

모델이 상정한 logical data 역할은 input512+sa16, weight scale256, partial64+raw32 accumulator64, word4, 최종BF1632로
최대948B다. result partial은 연산이 멈춘 partial 역할을 재사용할 수 있다는 후보이며 HW liveness/배치/port 검증이 아니다.
metadata·queue·ECC·physical macro·FP32 unit·checkpoint backend는 제외했다. A 전체512KiB나 32KiB private 지원 증명으로 세지 않는다.

## 6. 검증과 산출물

```bash
python3 -u prof/check_deepseek_matrix_consumer.py > .scratch/deepseek_matrix_consumer_e72.out 2>&1
```

- 5 shape ×3 stall seed = **15 matrix-runs /129 row-runs /27 K512 tile-runs**. M16/K32·M16/K512·M3 global row16/N640·M1/N1280·M7/N1024.
- native plan·weight/scale 원본 byte 보존·입력 snapshot, full packed-FP4 C O0/O2 및 Fraction 출력 비교.
- underflow 재확대·overflow·±zero·두 scale underflow 등 **5개 경계** 후보 대조.
- admission/token/checkpoint·held result/done·offered/accepted read stop·오류/late response·discard 등 **제어36개**.
- row scale owner/stride/lane·K32 clear/FTZ·BF16 조기 변환·weight scale 누락·partial 초기화·조기 출력/반납·token/identity/generation·late response·stop checkpoint **소스 변이16종 검출**.

변이는 저장소 source가 아니라 timestamp scratch 복사본에 적용한다. compile/import 오류나 timeout을 검출 성공으로 세지 않는다.
raw/JSON은 매 시도 이전 결과를 제거하고 source 전후 hash14개·compiler 버전·seed/shape와 결과를 기록한다.
software request/response stall 반복이며 AXI/native 실제 cycle latency를 측정하지 않는다.

[raw](experiments/raw/deepseek_matrix_consumer_e72.out), [JSON](../prof/deepseek_matrix_consumer_run.json).
**새 quick은 실행하지 않았다.** E71의 50/50 OK·exit0·cycle delta0와 동일한 acc/CPU/gen/fpga/baseline/vfu 6개 subtree hash를 확인했다.
이는 E72 consumer RTL 또는 수치 RTL을 production 회귀로 시험했다는 뜻이 아니다.

## 7. 다음 범위

1. **R1-C0 제안:** 실제 consumer 제어·activation/FP32 partial/result sink·내부 fault→stop 연결을 standalone RTL로 옮기고,
   산술은 mock으로 연결해 소유권·취소·응답 보류·결과 반납 경계를 먼저 검증한다. 아직 구현·착수하지 않았다.
2. **R1-C1 후속:** FP8×expanded-FP4 K32 산술/scale/partial RTL. 원본 backend 수치 gate 및 명시적 정책 채택을 선행한다.

미검증은 위 consumer RTL, 실제 E71 연결, GPU/모델 정확도, 실제 operand/result 저장·SoC/SRAM/DDR/CDC/격리,
합성/timing/면적/전력/token/s다. 기존 generic RTL/firmware/DM/FPGA·보드 debug는 수정하지 않았다.
새 다운로드·패키지 설치·GPU 실행·합성·유료 자원 사용도 없다.

후속 E73: [R1-C0 consumer 제어 RTL](DEEPSEEK_CONSUMER_CONTROL_RTL.md). 기존 E71 경로에 실제 입출력/제어/fault→stop을 연결했고, 산술은 외부 opaque mock으로 유지한다. E72 소프트웨어 수치 대조와 E73 제어 RTL 증거는 구분한다.
