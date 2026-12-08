# 독립 AXI 전송부와 명령 제어부 연결 — E50

**구현 완료:** [E49 범위](DEEPSEEK_AXI_BACKEND_SCOPE.md)의 64bit 주소/128bit AXI 전송부와 기존 명령 제어부의 standalone wrapper를 구현했다. COPY/ZERO/INDEX_READ의 실제 byte 수집·재배치·AXI 전송을 RTL이 수행한다. C++는 AXI subordinate/memory와 독립 scoreboard다. **기존 SoC/DDR controller/native SRAM에 연결한 것은 아니다.**

소유자가 범위 제안 뒤 go로 이 구현을 승인했고 작업 중 go는 계속 진행 지시로 반영했다. P5·V-G6·기존 DDR/GEMV/VFU/firmware·128 pipeline·수치 연산기는 포함하지 않는다. A/512KiB 검토 선택은 유지하되 이 구현을 그 성능·물리 용량의 실현으로 해석하지 않는다.

## 1. 실제 구성

| 파일 (`acc/deepseek_r0/`) | 구현 |
|---|---|
| `r0_axi_backend.sv` | service snapshot/preflight, 전체 read 후 write, 응답·fault·quiesce 상태 제어 |
| `r0_axi_span_plan.sv` | 자연 정렬 narrow head/tail, full-width INCR body, 최대16 beats |
| `r0_axi_read.sv` | AR 고정·R lane/응답/framing 확인·진행 중 read burst 정리 |
| `r0_axi_write.sv` | AW/W 독립 진행·WSTRB/WLAST·B 완료/오류·진행 중 write 의무 정리 |
| `r0_axi_bytebuf.sv` | generic 256B register buffer, source lane 추출과 destination lane 재배치 |
| `r0_axi_drain.sv` | 실제 busy/active/response/fault와 현재 R/B VALID로 ACK 안전 조건 판정 |
| `r0_transfer_axi_top.sv` | E48 `r0_top`과 새 backend를 연결, command/CQ/config/reset + AXI 외부 포트 |

한 clock, 한 service, 한 burst씩 순차 처리한다. staging buffer는 source를 모두 받은 뒤 write에 사용하며, ZERO는 읽기 없이0을 쓴다. INDEX_READ는 1~64B의 fragment를 low bytes에 조립하고 나머지 payload는0이다. COPY/ZERO response payload도0이다. generic buffer가 물리 SRAM macro에 매핑됐다는 뜻은 아니다.

공개 backend 포트는 E49의58개 제안과 맞춘다. ID4는0 고정, INCR만 사용하고 AxSIZE0~4/AxLEN0~15를 낸다. CACHE/PROT/LOCK은 prototype 상수0이며 실제 platform attribute 정책은 아직 미정이다. ring fetch/MMIO/CPU cache coherence는 없다.

## 2. 실패·reset 동작과 수정한 경계

- request의 kind/length/epoch/사용 span overflow·page·alias·unused address를 AXI 발행 전에 검사한다. 응답은 snapshot한 epoch/tag를 반환한다. 성공 bytes는 service length, 오류 bytes는0이다.
- 정상 framing의 RRESP 오류는 현재 read burst를 끝까지 받은 뒤 정지하며 destination을 쓰지 않는다. BRESP 오류는 이미 쓴 데이터가 남을 수 있으므로 service 전체를 실패로 보고 추가 burst를 내지 않는다. 기존 frontend의 `bytes_done`은 이전 성공 service들의 합이다.
- quiesce는 새 burst만 막는다. 이미 제시한 AR/AW/W VALID는 READY까지 유지한다. AW만 수락했거나 W가 먼저 나간 경우도 전체 AW/W/B 의무를 마친다. response도 소비되기 전에는 바꾸거나 취소하지 않는다.
- 잘못된 RID/BID, early/missing/extra RLAST, unsolicited R/B, 조기 B는 protocol fault다. counter만0이 되었다고 정상 ACK를 내지 않는다. `isolation_req_o`를 내고, **외부 `bus_isolated_i` 보증 + quiesce** 뒤에만 상태를 정리한다. 이 입력은 실제 isolation 장치가 아니라 통합 계약이다.
- timeout/watchdog는 이 RTL에 구현하지 않았다. peer가 영구 stall이면 ACK도 기다린다. 시험은 일정 cycle을 기다려도 ACK/VALID가 잘못 바뀌지 않는 것을 확인하고 외부 isolation을 주입한다. timeout을 정상 drain으로 세지 않는다.

추가 regression에서 **idle quiesce와 예상 밖 응답이 같은 cycle에 오면 ACK가 먼저 보이는 경계**를 재현했다. 수정 전 시험 실패는 `deepseek_axi_transport_race_e50.out`에 보존했다. 현재는 sticky fault가 clock에 기록되기 전의 R/B VALID도 ACK를 즉시 차단한다. 이미 ACK를 들고 있는 동안 새 잘못된 응답이 보이는 경우도 시험했다. 정상적으로 조용한 bus에서는 ACK를 quiesce 해제까지 유지하고, 새 protocol 위반 시에는 ACK를 차단하여 재사용을 우선 막는다. ACK를 무조건 유지한다는 해석보다 이 fail-stop 조건이 우선한다.

hard reset은 외부 bus isolation이 성립한 상태에서만 허용한다. reset은 persistent cache/token rollback이 아니며 다른 master의 cache·memory publication을 해결하지 않는다.

## 3. 실행한 시험

```sh
bash acc/deepseek_r0/tb_axi/run.sh > .scratch/deepseek_axi_transport_e50.out 2>&1
```

fresh timestamp 폴더에 fixture/build/log/PID를 두고 source hash를 전후 비교한다. 시작 시 이전 metadata/coverage를 지운다. 실행에는 wall timeout을 두며 build 실패·timeout은 mutation 검출 성공으로 세지 않는다. `CCACHE_DISABLE=1`, 추가 설치/다운로드 없음.

| 시험 | 범위 | 결과 |
|---|---|---|
| backend seed1 | oracle fixture71196 + protocol/reset 직접21 |71217 cases 통과|
| backend seed2/3/4 | 길이·정렬 subset3154 + 직접21 |각3175 cases 통과|
| frontend+backend joint,4 seeds | 기존 E48 fixture179 + 직접 reset6 |각185 cases 통과|
| strict lint | 연결 top 전체 RTL |UNUSEDSIGNAL만 제외하고 통과|
| RTL mutation9 | overfetch/strobe/Rerror/Berror/RLAST/address32/drain/isolation/ACK race |각 semantic failure·exit1 검출|

backend 합계 **80742 case-runs**, joint **740 case-runs**다. COPY는16 source×16 destination offset×길이1~256 전수, ZERO/INDEX도 각 lane·허용 길이를 전수했다. 주소 끝2^64/page 끝, read 오류의 첫·중간·마지막 beat/burst, write 오류의 첫·중간·마지막 burst, request snapshot·response stall, AW/W 어느 쪽이 먼저든 진행, quiesce 각 단계와 영구 stall, protocol fault/isolation, ACK 경계를 포함한다.

AXI scoreboard는 E49 Python plan과 별도로 AxSIZE 정렬·4KiB·정확한 byte span·WSTRB·WLAST·VALID 안정성과 단일 거래 의무를 확인한다. 메모리에는 실제 관측된 WDATA/WSTRB만 반영한다. 다른 R lane은 garbage로 채워 lane 추출 오류를 드러낸다. 최종 byte/sentinel/CQ를 E48/E49 oracle과 비교한다.

joint179개는 E48 fixture185개에서 잘못된 abstract response tag/epoch/byte 수를 직접 주입하던6개를 뺀 것이다. 실제 backend는 header를 echo하므로 그6개를 AXI 오류와 동일시하지 않는다. 대신 잘못된 AXI ID/framing과 isolation은 별도 직접 시험으로 확인했다. reset 직접6개에는 AR stall/W-first/B wait, protocol fault 격리, response와 idle reset의 동시 도착, stalled CQ reset이 있다. 정상 COPY/gather·mask/duplicate/invalid-last·큰 Engram row·tag/dependency·unsupported matrix 등은 연결 상태에서 대조했다.

`prof/deepseek_axi_transport_run.json`은 source21/fixture3/coverage hash·seed별 결과·mutation 결과를 담는다. `prof/deepseek_axi_transport_acceptance.csv`는 E49 계획25개에 대한 현재 증거다. **watchdog는 미구현**, **실제 isolation은 외부 보증을 가정**, **128 성능은 deferred**로 구분한다. 이 결과는 Verilator simulation이며 AXI VIP 전체 규칙 검증이나 formal proof, 실제 DRAM drain 시험은 아니다.

기존 전체 `./reproduce.sh quick`도 **50/50 OK, exit0, committed cycle delta0**로 통과했다. 전체 출력은 `deepseek_axi_transport_quick_e50.out`에 보존한다. 이 회귀에는 새 standalone wrapper를 production top에 연결하지 않았으므로 새 AXI RTL 검증은 위 전용 시험을 기준으로 한다.

## 4. 남은 일과 다음 권고

**다음은 현재 platform의 연결 조건을 먼저 점검한다:** 64bit 논리 주소의 실제 window mapping, native SRAM byte/line bridge·중재/port, controller의 narrow 접근 지원, clock/reset과 isolation 경계다. 실제 SRAM/DDR top/CPU 연결 RTL은 그 검토 뒤 별도 범위로 진행한다.

120MHz 합성·placement·면적/전력·보드·128 outstanding·token/s·DeepSeek 숫자 연산은 미검증이다. 기존 production RTL/firmware/합성 script와 DM은 바꾸지 않았다. 현재 FPGA에서 전체 모델을 돌릴 수 있게 됐다는 뜻이 아니다. narrow/주소 폭·isolation 계약을 실제 fabric이 제공하지 못하면 adapter/배치·복구 정책을 다시 정해야 한다.
