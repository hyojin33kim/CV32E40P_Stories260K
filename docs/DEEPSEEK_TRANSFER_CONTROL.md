# DeepSeek 데이터 이동 제어부 — E48

**구현 상태:** 독립 RTL 제어부(R0-F)를 구현했다. 192B 명령을 받아 주소와 gather index를 검사하고, 추상 backend에 COPY/ZERO/INDEX_READ 요청을 한 건씩 발행한다. 실제 메모리 data bus, AXI, 기존 SoC 연결은 구현하지 않았다. 사용자의 이번 `go`는 [E47 범위](DEEPSEEK_R0_SCOPE.md)의 독립 RTL 착수 승인으로 기록한다. P5·V-G6·기존 DDR/GEMV/VFU/firmware 변경은 포함하지 않는다.

## 구성과 인터페이스

| 파일 (`acc/deepseek_r0/`) | 역할 |
|---|---|
| `r0_contract_pkg.sv` | E46 descriptor의 packed layout, opcode/status, 65bit 주소 합산 |
| `r0_desc_frontend.sv` | snapshot 해석, header/unused/epoch/tag/dependency/capability 검사 |
| `r0_region_guard.sv` | source/table/index/destination 전체 extent의 권한·범위·alias 검사 |
| `r0_transfer_planner.sv` | 최대 256B, source/destination 양쪽 4KiB 경계에서 분할 |
| `r0_retire_epoch.sv` | 64B completion latch, tag 퇴역, fault latch, epoch 증가/소진 |
| `r0_top.sv` | 단일 command/단일 backend 요청 FSM, index 수집·전체 사전검사·quiesce |

- `cmd_*`: 1536bit snapshot valid/ready. 명령 수락 후 입력 변경은 실행 중인 명령에 영향을 주지 않는다. CQ를 소비하기 전 다음 명령은 받지 않는다. host ring fetch나 MMIO 조립기가 아니다.
- `cfg_*`: 8개 region의 64bit base/size와 read/write 권한. IDLE·CQ 없음·backend quiescent·정상 상태에서만 설정한다. 겹치는 region과 주소 overflow는 `cfg_error_o`로 거부하고 기존 설정을 유지한다. size0/read0/write0은 slot 비활성화다.
- `req_*`: kind(COPY0/ZERO1/INDEX_READ2), epoch32, command 내부 segment tag32, source/destination64, length9(1~256B). **동시에 한 건만 outstanding**이다. 요청 stall 동안 header를 유지한다.
- `rsp_*`: valid/ready, epoch/tag/error/success bytes, index 데이터 최대 64B. INDEX_READ의 low bytes는 해당 fragment 순서다. index list도 4KiB 경계에서 나눠 읽는다. 응답은 WAIT 또는 QUIESCE에서 수락한다. 같은 cycle에 request와 response를 제시한 backend는 response를 다음 ready까지 유지해야 한다.
- COPY/ZERO의 성공 응답은 backend가 **실제 쓰기 visibility를 보장한 뒤** 반환해야 한다. RTL에는 COPY/ZERO data payload가 없으며 시험에서 C++ memory agent가 이 책임을 대신한다.
- `cpl_*`: 512bit E46 record. stall 동안 valid와 전체 bits를 유지한다. 메모리 CQ publication/coherency는 후속이다.

합성 문법의 일반 SystemVerilog로 작성했고 새 FPGA primitive는 추가하지 않았다. 합성·면적·120MHz 타이밍을 검증했다는 뜻은 아니다. region은 합성 주소 window이며 A의 512KiB 물리 메모리 구현/용량 검증이 아니다.

## 오류와 reset 계약

1. copy/gather의 geometry·전체 extent·권한·alias를 index read 전에 검사한다. gather는 최대 16개 index를 모두 읽고 마지막 항목까지 검사한 뒤 목적지 요청을 시작한다. -1은 MASK_INVALID가 있을 때 ZERO, -2 이하는 오류다. 중복 index의 원래 행 순서를 보존한다.
2. malformed 명령, invalid index, backend 오류는 completion 한 건을 만들고 queue를 fault 상태로 정지한다. `bytes_done`은 **성공 응답한 data segment의 합**이다. 오류 segment가 실제로 일부 썼는지는 나타내지 않으며, 출력/token은 무효다. index read byte 수는 포함하지 않는다.
3. backend 응답의 epoch/tag/byte 수가 예상과 달라도 BUS_ERROR로 정지한다. 실제 transport에서 잔여 write가 사라졌다고 간주하지 않는다. backend fault 복구에는 soft reset과 quiesce가 필요하다.
4. `soft_reset_i && reset_ready_o`에서 reset을 수락하고 `quiesce_o`를 낸다. 입력은 valid/ready handshake이므로 수락 후 soft_reset을 내린다. ACK는 level handshake이며 quiesce가 내려갈 때까지 유지한다. 미수락 요청의 취소는 이 명시적 sideband가 우선한다. backend는 이전 요청·응답·늦은 write가 더 이상 발생하지 않는 상태에서만 `quiesce_ack_i`를 올려야 한다. ACK 전에는 epoch·buffer·설정을 재사용하지 않는다. timeout으로 ACK를 대신하지 않는다.
5. ACK 후 epoch를 증가시키고 command/CQ/fault를 비운다. region 설정은 유지한다. epoch `0xffffffff`에서는 wrap하지 않고 `epoch_exhausted_o`로 context를 정지한다. 새 context 초기화에는 bus isolation이 보장된 hard reset이 필요하다. 기본 INITIAL_EPOCH는1이고 wrap 시험에서만 parameter를 최대값으로 바꾼다.
6. hard reset은 외부 bus isolation이 이미 성립한 경우에만 사용한다. token checkpoint 복구·cache rollback·CPU cache coherence는 이 RTL의 기능이 아니다.

E46과의 명시적 세부 차이: MATRIX_JOB은 capability 검사에서 즉시 UNSUPPORTED로 거부하며 payload 수치/geometry를 검사하지 않는다. 잘못된 header/reserved 명령의 completion tag는 snapshot의 raw tag를 보고한다(E46 Python decode 실패는 tag0). copy/gather/fence 정상·오류 경로의 전송/완료 기대값은 기존 Python 모델과 대조했다. E46 schema의 `rtl_authorized=false`는 당시 미착수 snapshot이며 이번 승인/구현 상태는 E48에 기록한다.

## 검증 결과와 재현

```sh
bash acc/deepseek_r0/tb/run.sh > .scratch/deepseek_transfer_e48.out 2>&1
```

새 timestamp scratch 폴더에 fixture/build/log/PID를 만들고 매번 fresh build한다. `CCACHE_DISABLE=1`로 sandbox 밖 cache 쓰기를 피한다. 추가 다운로드/설치/유료 자원은 필요 없다.

- E46 Python 모델의 **185개 fixture + 직접 protocol 시험 6개 = 191개**를 **8개 seed**에서 통과했다. descriptor snapshot, 4GiB 이상/Engram 큰 row/주소 끝 2^64, tail/page, gather duplicate/mask/마지막 invalid, 전체 extent/권한/alias/overflow, request/response/CQ 지연·stall, malformed 응답, 성공 prefix, fence, tag/dependency/fault, active/CQ reset을 포함한다.
- C++ mock backend는 요청 trace를 fixture와 비교하고, 복사/zero 결과와 destination sentinel을 digest로 비교한다. zero-latency response를 다음 WAIT까지 유지하는 경우도 포함한다. **실제 AXI나 SRAM byte enable을 시험한 것은 아니다.**
- source 경계 분할 제거, index 검사 제거, CQ 조기 소멸, quiesce ACK 생략, 주소 상위32bit 유실, 범위 검사 누락 **6종의 RTL 결함**을 각각 semantic failure/exit1로 검출했다. build 실패를 검출 성공으로 세지 않는다.
- 별도 parameter build로 epoch wrap 거부를 통과했다. strict lint는 미사용 field/bit 경고만 제외하며 mutation build에서만 미사용 parameter 경고를 추가 제외한다.
- `prof/deepseek_transfer_run.json`에 source/fixture/coverage hash와 seed별 결과를 보존한다. source hash를 실행 전후 대조한다. `prof/deepseek_transfer_acceptance.csv`의 **제어부 22항목만 시험**, 실제 datapath/AXI/128pipeline/SoC **4항목은 deferred**다. 이 표는 E47 계획표를 대체하는 이번 단계의 증거 표다.

기존 전체 `./reproduce.sh quick` 회귀도 **50/50 OK, exit0**로 통과했고 기존 cycle 기준과 delta0이다. `deepseek_transfer_quick_e48.out`에 전체 출력을 보관한다. 이 시험은 새 RTL을 기존 top에 연결한 검증이 아니다.

## 다음 행동

**실제 DMA read/write backend(R0-T)의 포트·전송 규칙·검증 범위를 먼저 확정한다.** 현재 추상 byte-operation을 128bit bus의 unaligned/narrow 접근, AW/W/R/B 독립 stall/오류, write-response 완료, 실제 drain으로 바꾸는 작업이다. 새 RTL 착수는 이 범위를 구체화한 뒤 진행한다. 128개 동시 요청과 기존 SoC 연결, 행렬/attention 수치 RTL은 아직 후속 단계다. 현재 결과로 token/s·메모리 대역폭·면적·전력 달성을 주장하지 않는다.

E49 갱신: [실제 전송부 포트·범위](DEEPSEEK_AXI_BACKEND_SCOPE.md)를 구체화했다. 64bit 주소/128bit AXI, narrow head/tail+full-width burst, 256B staging, quiesce의 미완료 channel 의무를 software 명세로 검사했다. backend RTL은 아직 없다.

E50 갱신: [실제 AXI 전송부와 standalone 연결](DEEPSEEK_AXI_TRANSPORT.md)에서 mock byte-operation 경계를 RTL로 구현했다. C++는 AXI subordinate이며 기존 production SoC/실물 DDR·SRAM 연결은 여전히 후속이다.
