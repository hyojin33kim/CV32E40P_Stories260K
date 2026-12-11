# DeepSeek standalone native bank RTL — E69 / V-DP37

**구현·RTL simulation 완료:** E68의 64bit 논리 주소/128bit AXI subset을
4개 weight bank와 scale의 32bit native request/response로 바꾸는 bridge를 구현했다.
write commit 응답 뒤 B를 내며, 오류와 stop을 실제 R0 AXI transport에 연결해 시험했다.
소유자의 PR64 후 `go`가 이번 RTL·시험환경 구현 승인이다. 기준 main `ce0a4df`.

**별도로 구현·시험한 tile lease controller도 포함한다.**
bridge와 lease를 자동 연결하는 전체 controller, 실제 decoder/consumer, production SoC에는 연결하지 않았다.
이 구분 없이 CQ→READY까지의 전체 시스템 검증으로 해석하면 안 된다.

## 구현 경계

| 파일 | 구현과 경계 |
|---|---|
| `acc/deepseek_r0/r0_native_bank_bridge.sv` | E50 AXI subordinate subset, strict 5 window decode, 128bit lane/BE→32bit native, 단일 outstanding, 오류 drain·정지 ACK·sticky protocol fault |
| `acc/deepseek_r0/r0_native_tile_lease.sv` | tile metadata/epoch/generation snapshot, ordered CQ, compact decode gate, client grant, native pending/bridge quiet 후 publish·반납, stop discard |
| `acc/deepseek_r0/tb_native/bridge.cpp` | 독립 byte/guard scoreboard와 SRAM responder, request stall·1~7 event 지연·commit 후 오류·영구 응답 정지·unsolicited response |
| `acc/deepseek_r0/tb_native/lease.cpp` | controller pulse·CQ·소유권·정지 경계 직접 시험 |
| `acc/deepseek_r0/tb_native/r0_native_bank_joint.sv`, `joint.cpp` | 기존 R0 transport→bridge→SRAM responder loopback, 1~9 event 응답 지연; external DDR fabric은 없음 |
| `prof/check_deepseek_native_bank_rtl.py` | E61 synthetic image full/tail fixture, source 전후 hash, 결과 검증·JSON 기록 |
| `acc/deepseek_r0/tb_native/run.sh` | strict lint, 4 seeds, RTL mutation compile/semantic failure 검사, 실행 시간상한 |

5개 window와 논리 주소는 [E68 계약](DEEPSEEK_NATIVE_BANK_CONTRACT.md)을 그대로 사용한다.
4×8192 B와 scale256 B만 유효하다. hole·cross-window·하위32bit alias는 DECERR이며 native 요청을 내지 않는다.
논리 주소는 RV32 CPU 물리 주소 배치의 확정이 아니다.

## 실제 인터페이스·완료·정지

- AXI ID0/INCR/SIZE0..4/자연정렬/1..16 beat/4KiB 내만 지원한다. AW가 AR보다 우선이며 AW 수락 뒤 W를 받는다. AWREADY는 WVALID에 의존하지 않는다.
- 5 endpoint에 one-hot native `req_valid[4:0]`, `req_ready[4:0]`와 `rsp_valid/ready[4:0]`를 둔다. word address11, wdata32, BE4는 공유하며 선택 endpoint 하나만 사용한다. scale word address는 0..63이다.
- native 요청은 한 번 handshake하고 응답을 기다린다. **최소 1 clock 뒤 response VALID**가 필요하다. same-cycle zero-latency response는 지원하지 않는다. native write response는 BE의 SRAM commit 뒤에만 내야 한다.
- byte write는 BE로 구현하며 RMW하지 않는다. 128bit full beat는 4 word로 직렬화한다. read의 요청 lane만 유효하다. stall 동안 native 요청과 AXI B/R payload를 유지한다.
- native 오류는 이미 일부 쓰기가 commit됐어도 SLVERR다. 남은 W beat/R beat를 수에 맞게 drain하며 추가 native 접근은 하지 않는다. R0 service는 오류와 bytes_done0을 보고한다. rollback은 없다.
- unsupported geometry/ID/WLAST/WSTRB, unsolicited 또는 wrong-endpoint native response는 sticky fault다. 내부 timeout 복구나 fault-clear를 제공하지 않는다. **hard reset 전에 외부 AXI/native 격리가 보장돼야 한다.** 실제 격리 회로는 미구현이다.
- stop에서 master quiet 전의 tail AR/AW/W는 계속 받는다. master quiet 뒤 새 요청은 fault다. ACK는 IDLE·모든 native 응답 소비·B/R 소비·3 client quiet·현재 live AR/AW/W 없음·fault 없음이 모두 필요하다.
- publish용 `quiet_o`도 현재 AW/AR/W VALID를 반영한다. IDLE인 cycle에 새 요청이 제시돼도 quiet로 보고하지 않는다.
- SRAM이 응답하지 않으면 ACK를 내지 않고 멈춘다. stop은 write rollback이나 자동 bank 재사용 명령이 아니다.

lease의 제어 입력은 **동시에 한 pulse만** 보내는 trusted-controller 인터페이스다.
우선순위는 stop/discard, start, CQ, publish, decoder start/done, consumer start/done이다.
CQ epoch/generation/sequence가 맞아야 전진하고, 실패 CQ는 tile을 poison한다.
compact tile은 decoder_done 전에 READY를 내지 않는다. decoder_error는 tile을 poison한다.
consumer done은 generation 일치·native pending0·bridge quiet가 필요하다.
stop discard는 통합 drain ACK 뒤에만 FREE로 돌린다.
마지막 generation `0xffffffff` tile은 사용할 수 있지만 이후 시작은 영구 차단한다(reset 격리 필요).

lease의 `native_pending_i`, `bridge_quiet_i`, `drain_ack_i`와 completion 신호는 외부 controller가 정확히 연결해야 한다.
현재 제어 시험은 이 입력을 직접 구동한다. 이 신호들의 진실성을 보장하는 전체 연결 검증은 다음 gate다.
metadata128은 opaque snapshot이며 format/scale owner/M/K 검증, decoder 산술, consumer read-only 중재를 구현한 MATRIX_JOB ABI가 아니다.

## 재현·검증 결과

```bash
acc/deepseek_r0/tb_native/run.sh > .scratch/deepseek_native_bank_rtl_e69.out 2>&1
```

새 timestamp 폴더에 build/fixture/log/PID를 만들고 기존 결과 JSON을 시작 시 지운다.
source hash를 실행 전후 대조하며 compile 오류·timeout을 mutation 검출로 세지 않는다.
다운로드·설치 없이 기존 Verilator/C++/Python만 사용했다.

| 시험 | 측정 결과 |
|---|---|
| strict lint | bridge·lease·R0 joint 통과, UNUSEDSIGNAL만 제외 |
| bridge | 561 case ×4 seeds = **2244 case-runs**; lane/strobe465·multi-beat75·오류/소유권/stop/protocol 경계 |
| E61 image 적재 | 형식6×full/tail2×4 seeds = **48 tile-runs /1840 AXI burst-runs**, 5개 native window 전체 bytes/guard 일치 |
| 실제 R0 transport+bridge | 1799 case ×4 seeds = **7196 case-runs**, COPY 정렬16×16×길이7, native 오류3·ZERO/owner/DECERR/stop |
| lease | **36 checks**, stale/out-of-order CQ·metadata snapshot·commit/publish·decode gate·pending 반납·poison·discard |
| RTL mutation | **10/10 검출**: BE/read lane/early B/error/address32/stop ACK, quiet live VALID, lease epoch/decode/pending |

image fixture의 compact FP4는 **packed bytes 상태**로 적재해 비교한다.
실제 FP4→FP8 decoder RTL이 통과했다는 의미가 아니다. image oracle은 E61 CPU COPY model이며,
일반 lane/burst/R0 COPY byte oracle은 관측 native BE/WDATA를 반영하는 독립 C++ scoreboard다.
4 seeds는 서로 다른 stall 패턴 반복이며 4배의 고유 기능 coverage로 해석하지 않는다.

[raw](experiments/raw/deepseek_native_bank_rtl_e69.out),
[JSON/source hash](../prof/deepseek_native_bank_rtl_run.json).

기존 production `./reproduce.sh quick`은 **50/50 OK, exit0, 기록된 cycle delta0**으로 통과했다.
[전체 raw](experiments/raw/deepseek_native_bank_quick_e69.out)를 보관한다.
새 standalone RTL은 production top에 연결하지 않았으므로 quick은 새 bridge 기능의 검증 근거가 아니다.

## 남은 gate와 권고

1. **다음 권고:** bridge/lease/기존 frontend-CQ를 실제 controller로 연결하고, SRAM pending·client done·stop ACK를 자동 생성하여 오류가 READY를 막는지 검증한다. decoder/consumer 실제 native port arbitration도 이 경계에서 고정한다.
2. compact FP4 역순 word decoder·행별 scale metadata와 MATRIX_JOB 연결은 그 뒤 구현한다. 연산/DMA overlap이 필요하면 단일 lease의 용량/처리율 한계를 먼저 다시 계산한다.

production RTL·GEMV/VFU·firmware·debug module·FPGA top·합성 script는 변경하지 않았다.
기존 120MHz 타이밍 근거를 새 bridge timing 결과로 인용하지 않는다.
외부 DDR/fabric·물리 SRAM·CDC·reset/isolation 복구·합성/면적/timing·전체 모델 bit-exact·GPU·tps는 미검증이다.
보드 debug worktree나 260K SRAM 고장 진단은 이번 작업 범위에 포함하지 않는다.

후속 E70: [실제 frontend/CQ·controller·native port 중재 연결](DEEPSEEK_NATIVE_CONTROLLER.md). E69에서 직접 구동하던 CQ/quiet/pending을 내부 handshake로 연결했으며 decoder/matrix 산술은 미구현이다.
