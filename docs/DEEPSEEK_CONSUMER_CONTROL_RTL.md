# DeepSeek R1-C0 consumer 제어 RTL — E73 / V-DP41

**완료:** E72의 제어 경계를 실제 standalone RTL로 구현하고 기존 E71 loader/FP4 decoder/native 중재부에 연결했다.
activation·scale·partial snapshot, read-only native 계획, arithmetic interface, held result/done, fault→stop/drain을 검증했다.
**행렬 산술은 외부 C++ opaque mock**이다. FP32 multiply/add·BF16 rounding·GPU/모델 정확도를 구현하거나 검증한 결과가 아니다.

기준 main `a18032d`(소유자 PR68 병합), branch `feature/deepseek-consumer-control`.
소유자의 후속 go는 직전 제안 R1-C0 standalone 제어/입출력/fault 연결 RTL 착수 승인으로 진행했다.
전용 시험은 2026-12-12 1차 실행 후 12-13 start-fault 경계를 보강해 재실행했다. quick은12-12 실행했고, 결과·기록은12-13 확정했다.

## 구현과 실제 연결

| 파일 | 역할 |
|---|---|
| `acc/deepseek_r1/r1_consumer_control.sv` | job 검증·snapshot, scale preload/weight read 계획, math start/op/result, 결과·checkpoint·done·취소 제어 |
| `acc/deepseek_r1/r1_consumer_top.sv` | E71 top의 consumer client에 제어부를 연결하고 내부 fault/host stop을 latch해 전체 stop/epoch drain으로 전달 |
| `acc/deepseek_r1/tb_control/unit.cpp` | 독립 제어부의 native/math start/op/result/done hold 경계 |
| `acc/deepseek_r1/tb_control/integration.cpp` | 실제 R0/CQ/FP4 decoder/bridge/native/consumer 제어 경로, 외부 image/SRAM responder와 opaque arithmetic mock |
| `acc/deepseek_r1/tb_control/run.sh`, `sources.txt` | strict lint, 4 stall seeds, semantic RTL mutation·timeout/exit 판정 |
| `prof/check_deepseek_consumer_control.py`, `deepseek_consumer_control_run.json` | source25 hash·실행 결과 기록, 이전 결과 제거 |

E70/E71 및 production RTL/firmware/DM/FPGA top/보드 debug는 수정하지 않았다.
새 top의 데이터 경로는 외부 image→R0 COPY→native bank→[compact이면 E71 decoder]→R1 consumer read→external arithmetic interface→result sink다.
consumer native write는 0에 고정한다. descriptor/CQ는 기존 loader COPY 경로이며 **MATRIX_JOB은 계속 UNSUPPORTED**다.
단일 clock/단일 tile·한 native word outstanding이다. CPU/MMIO·실제 DDR/SRAM·물리 isolation과 연결하지 않았다.

## 로컬 job sideband 48 B

`job_valid/ready` 때 아래 12개 uint32 word와 activation512B·activation scale16B·partial64B를 snapshot한다.
외부 wide wire 입력을 capture하는 구현이며 실제 SRAM/DMA load나 CPU driver가 아니다.
word0이 하위32bit인 테스트 byte view다. E46 192B descriptor의 변경/하위호환 확장이 아니다.

| word | field | admission |
|---:|---|---|
|0/1/2|job / epoch / generation|nonzero uint32, 현재 E71 lease token 일치|
|3/4/5|m_total / m_start / rows|M≤129280, 시작16배수, rows=min(16,M−start)|
|6/7/8|n_total / k_offset / valid_k|N≤20480/32배수, offset512배수, K=min(512,N−offset)|
|9|flags|bit0=full-N 마지막 tile, 나머지0|
|10|source/bank/scale/layout|byte0 FP4=4, byte1 FP8=3, byte2 ROW_K32=1, byte3 E61 bank layout=1: `0x01010304`|
|11|policy label|1=E72 scalar 후보를 식별하는 로컬 제어 label. 산술 HW 채택/GPU 동등성의 승인값이 아님|

첫 K tile의 partial64B는 전부0이어야 한다. 이후에는 job/epoch/M 배치/N/format/layout/policy·next K offset·증가한 generation과
**이전에 수락한 16×32bit partial 전체**가 일치해야 한다. 비활성 row의 partial은0으로 mask한다.
잘못된 packet은 `job_reject_o`, ready=0으로 거부한다. busy 동안의 job은 backpressure한다.
activation의 유효K 내 FP8 NaN code, 유효 group의 E8M0 255도 admission에서 거부한다. padding은 검사하지 않는다.

E71 tile metadata/COPY count와 이 job의 실제 tensor identity·payload coverage 일치는 host가 보증해야 한다.
이 구현이 model manifest나 weight hash를 검사하는 것은 아니다. 하나의 checkpoint context만 유지해 job interleave를 허용하지 않는다.

## native 계획과 math 포트

상태 순서는 START→MSTART→scale preload→weight read/op→MRESULT→RESULT→DONE→IDLE다.
START는 E71 consumer grant, MSTART는 외부 arithmetic start handshake다.

- scale: bank4, word=`row*4+local_group//4`. 활성 row의 유효 group을 포함한 word만 preload한다.
  마지막 word의 유효 byte만 scale255를 검사한다. 미사용 byte가255여도 fault가 아니다.
- weight: K 증가 순서, bank0..ceil(rows/4)−1의32bit word를 읽는다. byte lane은 출력 row4개에 대응한다.
  유효 lane에서만 exact FP4-expanded code 16개를 검사한다. 비활성 lane의 NaN padding은 연산하지 않는다.
- read 수는 `rows*ceil((K/32)/4)+K*ceil(rows/4)`다. M16/K512=2112, M3/K128=131은 거래 count이며 처리율이 아니다.

math start는 job384bit와 seed partial512bit를 ready까지 유지한다.
각 weight word마다 `math_op_valid/ready`로 K9bit/bank2bit/mask4bit·weight32bit·row scale32bit·activation8bit·activation scale8bit와
K32 first/last, tile last flag를 전달한다. operand가 held이면 native read를 추가 발행하지 않는다.
scale owner는 계속 FP4 row/K32이며 일반 FP8 block32×32로 바꾸지 않는다.

외부 engine은 마지막 op 뒤 **최소 한 clock 이후** result512bit partial +256bit BF16를 valid/ready로 반환한다.
engine의 수치 결과를 제어부가 계산하거나 검증하지 않는다. 이번 mock은 입력 packet을 독립 byte/주소 oracle로 검사한 뒤
식별 가능한 opaque bit pattern을 반환한다. 이것의 bit 보존·mask·순서만 RTL에서 비교했다.

## result, checkpoint, done

host result는 job384bit +partial512bit +BF16 field256bit의 wide sideband다. 기존64B CQ와 다르다.
유효 row만 partial을 전달하고 나머지는0이다. BF16 field는 마지막 K tile의 유효 row에서만 전달한다.
**BF16 rounding 연산은 없다.** 외부 engine이 공급한16bit 값의 출력 조건과 transport만 제어한다.

result payload는 sink ready 전 불변이며, result를 받아들인 뒤에만 checkpoint를 commit하고 E71 consumer done을 낸다.
done/generation도 controller ready까지 유지한다. 다음 job은 lease 반납 전에는 받지 않는다.
`checkpoint_valid_o`는 commit된 checkpoint가 **IDLE에서 다음 tile에 재사용 가능할 때만**1이다.
partial/result 저장 역할을 공유하므로 busy 상태의 이전 checkpoint-valid 표시를 재사용 가능 표시로 내보내지 않는다.

검증 보강 중 이전 checkpoint-valid가 다음 tile의 held result에서도 보이는 경우를 재현했다.
[수정 전 실패](experiments/raw/deepseek_consumer_checkpoint_prefx_e73.out)를 보존하고 IDLE gate를 추가했다.
최종 suite의 CHECKPOINT 변이는 같은 실패를 다시 검출한다. stop/error는 checkpoint를 무효화한다.

## fault→stop, 취소·fatal 복구

E72에서 비어 있던 consumer 내부 fault 경로를 wrapper의 stop latch로 연결했다.
native error/scale255/잘못된 expanded code/arithmetic fault는 정상 결과·done을 금지하고 전체 E71 stop/epoch drain을 요청한다.
외부 engine에 `math_stop_o`를 내고 engine의 `math_halted_i`를 기다린다.
math start가 아직 accepted되지 않았어도 admitted job의 활성 구간에서 fault를 latch한다.
start 전 또는 start handshake와 같은 cycle의 한-clock fault pulse가 유실되던 경우를
[수정 전 실패](experiments/raw/deepseek_consumer_start_fault_prefx_e73.out)로 재현했다.
최종 FAULT_START 변이는 이 경계를 다시 검출한다.

- offered native request·math start·math op는 cancel 후에도 ready까지 유지한다. 수락된 native response를 소비한 뒤 더 발행하지 않는다.
- START의 아직 수락되지 않은 consumer grant 요청은 stop으로 취소한다. 이는 이미 제시한 native/math transaction의 철회와 다르다.
- host result가 held이면 payload는 유지하고 `result_cancelled_o`로 취소를 알린다. sink는 ready와 discard를 함께 줘야 한다.
  취소 결과를 정상 수락하려 하면 fatal이다. 해당 결과의 rollback/물리 memory store는 제공하지 않는다.
- native/math/result 의무가 끝나고 engine halted를 확인한 뒤 consumer halted가 가능하다. E71 ACK/epoch discard 후에만 재시작한다.
  내부 fault는 host stop 입력이0이어도 이 전체 경로로 정리하고, fault source는 재시작 전에 deassert해야 한다.
- unsolicited/late math 또는 native client response는 protocol fatal이다. ACK가 held인 동안 새 math response가 오면
  live fault와 halted 조건으로 ACK를 즉시 차단하고 sticky fatal을 남긴다. timeout으로 ACK를 강제하지 않는다.

실제 engine의 halted 생성은 아직 미구현이다. mock의 halted/stop 의무를 시험했지만 미래 arithmetic pipeline의
물리 drain/late-response 부재를 증명한 것은 아니다. native response에 새 epoch/sequence wire tag를 추가하지 않았다.
fatal 복구에는 실제 AXI/native/math 격리를 보장한 hard reset이 필요하며, 그 격리 하드웨어는 범위 밖이다.

이미 sink가 받아들인 partial/output의 token-level rollback이나 cache 복구도 별도 runtime 계약이다.
A의512KiB/물리 bank·port·면적·120MHz 달성을 증명하지 않는다. 새 top의 합성·timing은 미실행이다.

## 검증과 재현

```bash
acc/deepseek_r1/tb_control/run.sh > .scratch/deepseek_consumer_control_e73.out 2>&1
CCACHE_DISABLE=1 ./reproduce.sh quick > .scratch/deepseek_consumer_quick_e73.out 2>&1
```

| 시험 | 기록된 결과 |
|---|---|
| strict lint | 새 연결 top 전체 PASS, UNUSEDSIGNAL만 제외 |
| 단독 제어 |5개: native request/math start/op/result stop hold와 done-ready hold |
| 연결 |62사례×4 stall seed=**248 case-runs**. 정상·K32..512 전 tail·multi-K·복구 **104 tile-runs** |
| packet/데이터 |18 invalid admission, lineage5, state별 stop9, native/code/scale/math fault7, 취소 결과 정상 commit 거부, late response/ACK race |
| payload |snapshot·주소/row scale·K32/last·lane mask, FP32-width seed/result bit 보존, BF16 field last/mask, native byte 원본 보존 |
| RTL 변이 |**17/17 검출**: lineage/조기 done/native stop VALID/scale stride·owner/snapshot/mask/조기 BF16 field/result·op hold/partial bit/fault-stop/조기 halted/late response/checkpoint/start hold/start-fault pulse |
| 기존 production quick |**50/50 OK·exit0·보고된 cycle delta0**. 새 top을 production에 연결한 회귀가 아님 |

5개 기본 shape(M16/K32, M16/K512, global row16의 M3/N640, M1/N1280, M7/N1024),
유효K 16종과 padding canary, fault 후 epoch2에서 compact load→decode→consumer 재실행을 포함한다.
4 seeds는 stall pattern 반복이고4배 고유 기능 coverage가 아니다. quick은 별도 기존 production 근거다.

C++ responder는 accepted native write를 commit한 뒤 응답하고, synchronous handshake 이후 valid를 정리한다.
산술 mock은 실제 product/누적을 하지 않는다. source25 전후 hash·timestamp scratch/PID와 exit를 기록하고 매번 이전 요약을 지운다.
변이의 compile 오류/timeout/progress bound를 검출 성공으로 세지 않는다.

[전용 raw](experiments/raw/deepseek_consumer_control_e73.out), [quick raw](experiments/raw/deepseek_consumer_quick_e73.out),
[JSON/hash](../prof/deepseek_consumer_control_run.json).

## 남은 범위

R1-C1 실제 K32 산술/scale/FP32 partial·BF16 rounding은 미착수다. 먼저 해당 math 포트에 연결할
수치 정책과 독립 기준·원본 backend 대조 gate를 확정해야 한다. E72 후보를 GPU golden으로 승격하지 않는다.

실제 operand/result 메모리 경로·MATRIX_JOB lowering·CPU/SoC 통합·물리 SRAM/DDR/CDC/격리·합성/timing·면적/전력·모델 정확도/token/s도 미검증이다.
기존 generic RTL/firmware/DM/FPGA와 보드 debug는 그대로이며 새 다운로드·설치·GPU 실행·합성·유료 사용은 없다.
