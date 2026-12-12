# DeepSeek compact FP4 decoder RTL 연결 — E71 / V-DP39

E70의 C++ decoder client를 **실제 E2M1→E4M3 decoder RTL**로 교체한 별도 top을 추가했다.
기준 main `4a9f960`(PR66), branch `feature/deepseek-fp4-decoder-e71`.
소유자의 “다음 할일 go”는 직전 권고인 compact FP4 decoder RTL 연결·검증 범위의 승인이다.

## 구현 범위

| 파일 | 역할 |
|---|---|
| `acc/deepseek_r0/r0_fp4_decoder.sv` | compact packed word 역순 read, 8 nibble을 exact FP8 code로 변환, 두 32bit word write, native 응답·오류·stop·done 제어 |
| `acc/deepseek_r0/r0_native_decode_top.sv` | 기존 E70 controller를 그대로 instance하고 실제 decoder native/done/halted를 연결, compact K admission과 snapshot |
| `acc/deepseek_r0/tb_decoder/decoder.cpp` | 독립 value-based E2M1/E4M3 oracle, 전체 bank byte·guard·scale·native request/done hold 검사 |
| `acc/deepseek_r0/tb_decoder/integration.cpp` | 실제 controller/CQ/R0/bridge/arbiter/decoder 경로, C++ external image/SRAM responder·consumer checker |
| `prof/check_deepseek_fp4_decoder.py` | E61 synthetic image·예상 byte 생성, source/fixture hash와 실측 결과 기록 |
| `acc/deepseek_r0/tb_decoder/run.sh`, `sources.txt` | strict lint, 4 seeds, semantic RTL mutations, timeout과 compile 오류를 합격으로 세지 않는 실행기 |

기존 E70 controller/arbiter/lease와 production RTL/firmware/DM/FPGA top은 수정하지 않았다.
신규 top 역시 standalone, 동일 clock이며 consumer는 read checker다. matrix 산술은 없다.

## 형식·주소·scale 계약

- `tile_start_valid/ready` 때 `decode_k_i`를 snapshot한다. compact tile은 **K=32..512, 32의 배수**만 admission한다.
  잘못된 K는 `decode_shape_error_o=1`, `tile_start_ready_o=0`이며 lease/AXI/native side effect가 없다.
  native/expanded tile은 이 값을 쓰지 않는다. metadata128은 기존과 같은 opaque host 정보다.
- compact bank 0..3 각각의 앞 `2*K` byte에 들어온 4-output nibble 배열을 앞 `4*K` byte의 FP8 배열로 확장한다.
  읽기 시작은 packed word `K/2-1`, 마지막은 0이다. 각 read 응답을 register에 받은 뒤 목적 word `2*w`, `2*w+1`을 쓴다.
  이후 source word를 감소시키므로 아직 읽지 않은 packed source를 덮어쓰지 않는다.
- FP4 16 code 모두 정확히 표현 가능한 FP8 code로 변환하며 **negative zero도 보존**한다.
  float multiplier나 scale 계산은 이 decoder에 없다.
- scale endpoint 4에는 decoder 요청을 내지 않는다. 확장 뒤에도 source format은 FP4이고,
  **행별 K32 scale 소유권을 유지**한다. FP8 block32×32 scale로 재해석하거나 MATRIX_JOB을 실행하지 않는다.
- 요청의 generation도 decode 시작 때 snapshot한다. E70 arbiter의 권한·generation 검사와 단일-word 직렬화를 그대로 따른다.
  full K512의 decode는 **read1024 + write2048 = native3072 issue**다. 이 count는 측정 throughput/cycle 예측이 아니다.

host가 manifest, COPY count·영역 coverage, compact flag, 실제 image와 `decode_k_i`의 일치를 보증해야 한다.
K의 범위검사는 byte coverage나 tensor identity 증명이 아니며 실제 model image parser/인증기는 없다.
M-tail padding과 canonical scale 배치는 E61 계약을 따른다.

## 오류·stop·완료

read/low-write/high-write 각각 응답을 받아야 다음 요청으로 넘어간다. 오류 뒤에는 새 작업을 하지 않는다.
write 오류는 이미 일부 byte가 commit됐을 수 있고 rollback하지 않는다. controller가 tile을 poison해 READY와 재사용을 막는다.
오류/stop 취소 후 decoder는 수락·제시된 요청과 응답을 정리한 뒤 halted를 낸다.

stop 전에 이미 제시한 VALID와 payload는 handshake까지 유지한다. 응답을 drain한 뒤 더 이상 확장하지 않는다.
멈춰 있는 상대가 응답하지 않으면 halted/stop ACK를 시간 경과로 강제하지 않는다.
정상 done은 마지막 write 응답 이후이며, generation/error를 ready까지 유지한다.
wrapper에서 stop/failed/protocol fault는 decoder 취소로 연결하고 controller는 native/client/CQ drain 뒤 epoch/discard를 수행한다.
실제 AXI/native 격리가 필요한 fatal fault의 복구와 hard reset 전제는 E70 그대로이며 물리 격리 장치는 없다.

## 검증

```bash
acc/deepseek_r0/tb_decoder/run.sh > .scratch/deepseek_fp4_decoder_e71.out 2>&1
CCACHE_DISABLE=1 ./reproduce.sh quick > .scratch/deepseek_fp4_decoder_quick_e71.out 2>&1
```

| 시험 | 결과 |
|---|---|
| strict lint | 연결 전체 top, UNUSED SIGNAL만 제외 |
| decoder 단독 | 54×4 seeds = **216 case-runs**, K32..512 모든 block32 tail, 두 pattern, all16code/signed zero, invalid K7, 오류 위치8, 세 phase×두 stop 경계6, held done 취소 |
| controller 연결 | 17×4 seeds = **68 case-runs**, invalid compact admission7, read/low/high 오류3, native req/rsp 정지×세 phase6, compact→native/frontend tag·generation 재사용1 |
| image 경로 | 6형식/encoding×full/tail×4 seeds = **48 tile-runs /432 COPY descriptor-runs**, 이 중 compact FP4 decoder 경로 **8 tile-runs** |
| RTL 변이 | **12종**: sign, nibble, forward traversal, scale/bank, early done, done hold, error 무시, stop VALID 철회, generation live, K shape, wrapper admission, K live |

단독 oracle은 RTL LUT를 복사하지 않고 E2M1 값을 `ldexp`로 구한 뒤 E4M3 값을 독립 열거한다.
연결 fixture의 예상 결과는 E61 Python loader가 생성한다. C++는 bank를 확장하지 않으며 실제 RTL 결과·전체 guard·scale와 consumer port read를 비교한다.
4 seeds는 stall pattern 반복이고 4배의 고유 기능 coverage나 전수검증이 아니다.
각 실행은 timestamp scratch/PID와 source 전후 hash·fixture hash를 기록하고 이전 요약 결과를 제거한다.
compile 오류/timeout을 mutation 검출 성공으로 세지 않는다.

[전용 raw](experiments/raw/deepseek_fp4_decoder_e71.out), [source/fixture JSON](../prof/deepseek_fp4_decoder_run.json).
**기존 production quick은 50/50 OK·exit0·보고된 cycle delta0로 통과했다.**
[전체 quick raw](experiments/raw/deepseek_fp4_decoder_quick_e71.out). 신규 standalone top을 production에 연결한 회귀는 아니다.

## 남은 gate와 다음 권고

**미검증:** GPU cast/kernel 동등성, matrix/attention 연산 RTL, 실제 모델/실제 weight image 변환·task 정확도,
production SoC/CPU/RV32 물리주소, 실제 SRAM/DDR/CDC/격리, 합성/timing/면적/전력/token/s.
신규 합성·다운로드·GPU 설치/실행·유료 자원은 사용하지 않았다. 문서 Excel 도구는 기존 로컬 wheel cache만 별도 venv에 재사용한다.

다음 권고는 **consumer 쪽 matrix 연산의 layout/FP4 row-scale/K32 누적·partial 수명·port 계약을 고정**하는 것이다.
기존 FP8 scale 규칙을 그대로 적용하면 수치가 틀린다. 그 계약과 원본 backend 수치 gate를 통과하기 전에 전체 MATRIX_JOB/모델 bit-exact를 주장하지 않는다.
병렬 공급이나 DMA/compute overlap의 처리율 요구가 확정되면 현재 단일-word/단일-lease 구조를 재검토한다.

후속 E72: [FP4 matrix consumer 계약](DEEPSEEK_MATRIX_CONSUMER_CONTRACT.md). layout/행별K32 scale/FP32partial·결과/stop을 소프트웨어로 검증했고, 신규 fault/input/result 포트의 실제 연결은 후속 RTL 범위로 남겼다.
