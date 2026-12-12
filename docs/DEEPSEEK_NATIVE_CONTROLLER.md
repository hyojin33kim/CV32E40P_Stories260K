# DeepSeek native controller 연결 — E70 / V-DP38

**완료:** 실제 descriptor frontend/CQ·R0 transport·native bridge·tile lease·native port 중재부를
하나의 standalone RTL top으로 연결하고 SRAM 지연·오류·응답 정지와 함께 시험했다.
E69에서 시험자가 직접 주던 CQ/quiet/pending을 이제 내부 신호와 handshake에서 생성한다.
기준 main `d04e92a`(PR65 소유자 병합), `profile/deepseek-native-controller`.
소유자의 후속 `go`와 작업 중 `go`는 이 연결 구현·검증의 승인이다.

**범위 한계:** decoder 산술과 matrix 연산은 없다. 시험의 compact FP4 확장은 C++ client가 수행하며,
RTL에서는 해당 client의 실제 native 요청·응답·소유권을 검증한다.
production SoC/CPU·실제 SRAM/DDR·CDC·reset 격리 장치·합성/timing·모델 정확도·tps는 미검증이다.

## 구성과 지원 subset

| 파일 | 역할 |
|---|---|
| `acc/deepseek_r0/r0_native_controller.sv` | tile 시작/명령 admission, 실제 frontend/CQ와 R0 연결, CQ count/검사, publish·done·stop/epoch/discard 자동 연결 |
| `acc/deepseek_r0/r0_native_port_arb.sv` | DMA/decoder/consumer 중 하나의 word 요청 snapshot, generation/권한 검사, native 응답과 held client 응답까지 owner 고정 |
| 기존 `r0_top.sv`, `r0_axi_backend.sv`, E69 bridge/lease | 수정 없이 instance 연결 |
| `acc/deepseek_r0/tb_controller/controller.cpp` | 외부 image AXI responder·native SRAM responder·byte/guard oracle·실제 CQ·client handshake 시험 |
| `prof/check_deepseek_native_controller.py` | E61 fixture, source 전후 hash·측정 결과/JSON 기록 |
| `acc/deepseek_r0/tb_controller/run.sh`, `sources.txt` | strict lint·4 seeds·11 RTL mutations·timeout/semantic failure 검사 |

데이터 경로는 `외부 image read → R0 byte buffer → AXI write → bridge → arbiter → native SRAM`이다.
client read/write는 같은 arbiter에 들어오며 별도 SRAM 우회 경로가 없다.
64bit 논리 주소, AXI subset, 4×8192 B + scale256 B window는 [E68](DEEPSEEK_NATIVE_BANK_CONTRACT.md)을 유지한다.
외부에는 AXI read 포트만 내보낸다. 모든 AXI write는 native bridge로 간다.

이 top은 **image→native COPY만 admission**한다. 기존 frontend의 COPY 분할·region guard·실제 64B CQ를 사용한다.
GATHER/FENCE/MATRIX나 native→external/로컬 source 경로는 pre-admission reject이며 CQ를 만들지 않는다.
원래 standalone R0의 기능을 삭제한 것이 아니라 새 top의 허용 경로를 좁혔다.
source는 예약 local512KiB와 겹치지 않아야 하고 destination 전체는 유효 native endpoint 하나 안이어야 한다.
외부 image 주소는 frontend의 설정된 read region으로 추가 검사한다. RV32 물리 주소 배치는 확정하지 않았다.

## tile·CQ·소유권의 실제 연결

1. FREE에서 region 설정을 마친 뒤 `tile_start_valid/ready`로 예상 COPY 수·compact flag·metadata128을 고정한다. 시작 epoch는 frontend의 현재 epoch, generation은 lease가 생성한다.
2. 같은 generation의 COPY만 frontend에 발행한다. 한 descriptor/CQ만 outstanding이며 count를 초과하는 명령은 거부한다. region 설정은 tile 동안 차단한다.
3. native commit → bridge B → R0 service → frontend CQ 순서를 따른다. **외부 `cpl_valid && cpl_ready`가 성립할 때만** lease에 completion을 반영한다.
4. CQ의 epoch·tag·status·dst_valid·전체 bytes_done을 검사한다. 모두 성공한 계획 수, pending0, 실제 bus/native/client quiet, held CQ 없음 뒤에만 publish한다.
5. compact tile은 자동으로 DECODING에 진입한다. decoder done handshake 후 READY, consumer start handshake 후 RUNNING이다. consumer done은 현재 generation·native pending0·모든 응답 소비 뒤에만 수락한다.

COPY tag는 기존 frontend의 epoch 내 전역 순번이고, lease completion sequence는 tile별 순번이다.
frontend reset 없이 다음 tile로 재사용하는 경우도 시험했다.
부적합한 route/opcode/generation 또는 초과 명령은 `cmd_reject_o`와 `cmd_ready_o=0`으로 알린다.
호스트는 이 명령을 철회·교체하거나 stop해야 하며, reject를 COPY 완료 수로 세면 안 된다.
그 밖의 잘못된 magic/tag/epoch 등은 실제 frontend의 REJECTED CQ로 반환되고 tile을 poison한다.

**계획 자체는 신뢰하는 제어 입력이다.** count와 성공 CQ만으로 전체 byte coverage를 하드웨어가 증명하지는 않는다.
중복/누락 COPY 계획이나 틀린 compact flag·metadata를 자동 검출하는 image parser/coverage bitmap은 없다.
E61 host manifest와 format/scale ownership 계약을 그대로 충족해야 한다.

## native port 중재와 오류

- 요청은 고정 우선순위 DMA→decoder→consumer, 전체에서 **한 word만 outstanding**이다. native 응답을 client가 받아갈 때까지 pending을 유지한다. 4-bank 병렬 연산이나 DMA/compute overlap 구현은 아니다.
- DMA는 LOADING 소유권, decoder는 DECODING, consumer는 RUNNING과 일치해야 한다. client generation은 수락 시 검사하고 bank/word/write/data/BE/응답 owner를 snapshot한다.
- decoder의 scale 쓰기와 consumer의 모든 쓰기는 거부한다. bank 범위/scale word0..63/잘못된 generation도 native 접근 없이 해당 client에 error 응답한다.
- 거부 응답도 ready까지 유지한다. 거부 요청은 현재 tile data를 변경하지 않으며 poison하지 않는다. 실제 native 오류는 즉시 poison하고 READY/새 command/done을 막는다.
- consumer/decoder가 done과 새 word 요청을 동시에 제시하거나 응답을 받아가지 않으면 done ready가 나오지 않는다. 직접 가정 입력이 아니라 실제 arbiter busy와 live request에서 계산한다.
- native write 오류는 일부 bytes가 이미 commit됐어도 실패다. rollback 없이 CQ/오류 응답을 drain하고 stop으로 폐기한다.
- wrong/unsolicited native 응답, backend/bridge protocol fault는 재사용을 막는 fatal fault다. native client가 halted를 선언한 뒤 stop 중 새 요청을 내는 경우도 즉시 ACK를 차단하고 fault를 유지한다.

## stop과 epoch 재사용

`stop_i`는 latch되며 frontend에 한 번 soft reset을 요청한다.
이미 제시한 AXI read/write와 수락된 native word·client 응답은 끝까지 drain한다.
client는 stop 뒤 새 요청을 중지하고 `decoder_halted_i`/`consumer_halted_i`로 이를 보장해야 한다.
이 halted 입력만으로 안전 판정을 하지 않고 현재 VALID·native pending·held 응답까지 검사한다.

held CQ는 외부에서 소비해야 한다. 진행 중이던 descriptor가 아직 CQ를 만들지 않았다면 frontend soft reset 의미에 따라 취소한다.
수락되지 않은 host descriptor도 취소 대상이며 stop의 drain 의무로 세지 않는다.
**실제 bus/native/client/CQ가 정리된 뒤** frontend epoch를 전진하고, 취소된 command pending을 지운 뒤 lease를 discard한다.
`stop_ack_o`는 이 순서가 끝나 FREE가 된 뒤에만 나온다. owner는 ACK를 본 뒤 stop을 내리고 새 epoch/tag/lease로 시작한다.
시간 경과로 ACK를 강제하지 않는다.

protocol fault에서 backend만 별도로 reset해 재사용하는 우회를 막기 위해 `bus_isolated_i`는 내부에서 0이다.
이 top의 fatal 복구는 외부 AXI/native 격리가 보장된 hard reset뿐이다. 실제 격리 장치는 미구현이다.
client engine의 halted/done 생성 로직도 실제 산술 engine을 연결할 때 다시 검증해야 한다.

## 재현과 측정 결과

```bash
acc/deepseek_r0/tb_controller/run.sh > .scratch/deepseek_native_controller_e70.out 2>&1
```

새 timestamp 디렉터리, source 전후 hash23개, fixture hash, 결과 JSON을 기록한다.
compile 오류·timeout을 mutation 성공으로 세지 않는다. 기존 Verilator/C++/Python만 사용하며 다운로드·설치가 없다.

| 시험 | 결과 |
|---|---|
| strict lint | 전체 연결 RTL 통과, UNUSEDSIGNAL만 제외 |
| controller 경계 | 1556 case ×4 seeds = **6224 case-runs**, 정렬16×16×길이6, 실제 CQ hold·권한·오류·stop·재사용 |
| E61 image | 경로6(FP4 compact/expanded·FP8·BF16·FP32·router)×full/tail2×4 seeds = **48 tile-runs /432 COPY descriptor-runs**, 전체 SRAM bytes/guard와 consumer native read 일치 |
| compact decode 경계 | C++ 역순 word 확장이 실제 decoder native port를 통과; scale 보존·done gate·consumer read 확인, decoder 산술 RTL 결과 아님 |
| RTL mutation | **11/11 검출**, consumer write/token/response owner/response hold/pending/CQ hold/CQ status/drain/done/publish/native protocol fault |

CQ 정지, 외부 AR 정지, native 응답 영구 정지, held consumer 응답, client halted 지연과 겹친 stop에서
조기 epoch 전진·READY·bank 재사용이 없음을 시험했다. native 오류와 frontend REJECTED/BUS_ERROR CQ도 직접 연결 상태에서 검사했다.
4 seeds는 다른 stall 패턴 반복이며 4배의 고유 기능 coverage가 아니다.
[raw](experiments/raw/deepseek_native_controller_e70.out), [JSON/hash](../prof/deepseek_native_controller_run.json).

기존 production `./reproduce.sh quick`은 **50/50 OK·exit0·기록 cycle delta0**으로 통과했다.
[전체 raw](experiments/raw/deepseek_native_controller_quick_e70.out)를 보관한다. 새 top을 production에 통합한 회귀가 아니다.
production RTL/firmware/DM/FPGA top/보드 debug는 변경하지 않았다. 새 top을 production에 통합한 결과가 아니다.

다음 권고는 **이 client 포트에 compact FP4 역순 word decoder RTL을 연결**해 scale 의미와 native 오류/stop까지 검증하는 것이다.
matrix 연산과 전체 MATRIX_JOB ABI, physical SRAM/DDR·CDC·격리 회로·합성/timing·전체 모델/GPU/tps는 후속 gate다.
처리율 요구에 4-bank 병렬 공급이나 DMA/compute overlap이 필수로 확인되면 단일-word·단일-lease 중재부터 재설계해야 한다.

후속 E71: [compact FP4 decoder RTL 연결](DEEPSEEK_FP4_DECODER_RTL.md). 별도 `r0_native_decode_top`이 위 C++ 확장 client를 실제 decoder RTL로 대체한다. E70 소스와 위 시험 기록은 변경하지 않는다.
