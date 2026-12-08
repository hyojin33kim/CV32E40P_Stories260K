# 실제 메모리 전송부의 포트·구현 범위 — E49

**권고:** [기존 제어부](DEEPSEEK_TRANSFER_CONTROL.md)에 연결할 **독립 AXI4 전송부**를 다음 구현으로 한다. 64bit 주소/128bit data, 한 service·한 AXI burst씩 순차 처리, 256B staging buffer를 사용한다. 비정렬 구간은 자연 정렬된 narrow single-beat, 가운데는 최대16-beat full-width INCR burst로 나눈다. **이번에는 포트·전송/오류/reset 계약과 software 검사만 작성했으며 새 backend RTL은 만들지 않았다.**

소유자의 이번 go는 이 범위 명세 작업으로 진행했다. R0-F는 이미 E48/PR44에서 구현·검증됐고 소유자가 main에 병합했다. 실제 전송부의 RTL 착수 범위는 아래 내용으로 구체화한다. P5·V-G6·기존 SoC·수치 연산기는 계속 제외한다.

## 1. 첫 구현의 경계

| 포함 | 후속으로 남길 것 |
|---|---|
| E48 COPY/ZERO/INDEX_READ service의 실제 AXI 읽기·쓰기 | 128개 동시 요청, read/write overlap, 여러 ID와 out-of-order |
| source 전체를 staging한 뒤 destination에 쓰기 | 연산기 직결 streaming, FP4/FP8 decode/산술 |
| AXI memory-model에 source/destination을 배치한 독립 시험 | 실제 DDR controller·native SRAM port·CPU/MMIO·cache coherence 연결 |
| 기존 제어부와 새 backend를 연결한 standalone wrapper | production DDR top 수정, 보드/합성/120MHz timing |

첫 wrapper는 **한 AXI master가 memory-model의 source와 destination 양쪽에 접근하는 구조**다. 현 SRAM accelerator port는 read128/write32이고 AXI subordinate가 아니므로 실제 SRAM 연결이 해결됐다고 해석하지 않는다. 실제 SoC에서는 local memory bridge·주소 decode·중재/port를 별도 설계한다. 기존 32bit DDR 주소로 upper32bit를 잘라 연결하지 않는다.

제안 파일은 `acc/deepseek_r0/` 아래 `r0_axi_backend.sv`(service FSM), `r0_axi_span_plan.sv`(head/body/tail), `r0_axi_read.sv`(AR/R), `r0_axi_write.sv`(AW/W/B), `r0_axi_bytebuf.sv`(256B pack/unpack), `r0_axi_drain.sv`(실제 channel 상태 기반 ACK/fault 판정), `r0_transfer_axi_top.sv`(기존 frontend와 연결)다. **7개 모두 제안이며 미작성**이다. drain 판정은 read/write engine의 실제 VALID/handshake/counter 상태를 사용해야 하며 따로 추정한 timer로 대체하지 않는다.

## 2. 포트와 service 계약

정확한 **58개 포트 제안**은 `prof/deepseek_axi_backend_ports.csv`에 있다.

| 경계 | 내용 |
|---|---|
| frontend request | valid/ready, kind2(COPY0/ZERO1/INDEX_READ2), epoch32/tag32, src64/dst64, length9 |
| frontend response | valid/ready, epoch32/tag32 echo, error1, bytes9, indices512 |
| quiesce | request/ACK level, quiescent, protocol_fault/isolation_req, 외부 bus_isolated 보증 입력 |
| AXI AR/AW | ADDR64, LEN8(0~15), SIZE3(0~4), BURST2(INCR), ID4(항상0), LOCK0, CACHE4/PROT3, VALID/READY |
| AXI data/response | WDATA128/WSTRB16/WLAST, RDATA128/RRESP2/RLAST/RID4, BRESP2/BID4, 각 VALID/READY |

- request 수락 때 모든 field를 저장한다. COPY/ZERO는1~256B, INDEX_READ는1~64B다. **index fragment는1·3·6B처럼4의 배수가 아닐 수 있다.** E48이 page 경계에서 list를 잘라 보낼 수 있기 때문이다.
- 모든 사용 span은 unsigned64 overflow/4KiB 경계/length를 사전 검사한다. COPY overlap, unknown kind, ZERO의 nonzero src, INDEX의 nonzero dst도 AXI 발행 전에 error/bytes0으로 거부한다. 권한/전체 table extent는 E48 frontend가 담당하며 backend geometry 검사가 이를 대체하지 않는다.
- COPY는 source를 전부 읽은 뒤 write를 시작한다. ZERO는 AR을 만들지 않는다. INDEX_READ는 AW/W를 만들지 않고 request 순서로 조립한 byte를 response low bytes에 놓는다. 나머지 response payload는0이다.
- 성공 response는 **마지막 B response까지 정상 수락한 후**(INDEX는 마지막 정상 R beat 후) length를 반환한다. service 중 오류가 하나라도 있으면 bytes0이며 부분 write 수를 성공량으로 승격하지 않는다. E48의 `bytes_done`에는 이전에 성공한 service segment만 남는다. 오류의 destination/token은 무효다.
- rsp stall 동안 epoch/tag/error/bytes/indices를 고정하고 buffer를 유지한다. 새 service는 response 소비 전 받지 않는다. fault 후에는 정상 quiesce/recovery 전 request를 받지 않는다.
- AXI prototype의 AxCACHE/PROT는0 제안이며 현재 platform의 privilege/security/cache 정책을 확정한 값이 아니다. SoC 통합에서 attribute와 memory 관측 순서를 재검토한다. 성공 B가 CPU cache·다른 master·persistent memory 전체의 flush를 뜻하지 않는다.

## 3. byte 전송 계획

논리적 주소는 비정렬이어도 **버스상의 각 시작 주소는 해당 AxSIZE에 자연 정렬**되게 한다. 정렬된 전체16B 구간은 SIZE4, 최대16 beats의 INCR burst다. head/tail은1/2/4/8B의 SIZE0~3 single-beat로 처리한다. source와 destination은 별도 계획을 만들고 256B staging의 연속 byte offset을 통해 재정렬한다.

읽기는 ARADDR/ARSIZE로 지정한 R lane만 추출하며 다른 lane은 garbage로 취급한다. 쓰기는 해당 W lane과 strobe만 켠다. 논리적 source 범위 밖의 aligned line over-read나 destination read-modify-write는 하지 않는다. VALID 유지, narrow lane, burst 경계 규칙은 [Arm AXI 규격 A3.2/A3.4](https://developer.arm.com/-/media/Arm%20Developer%20Community/PDF/IHI0022H_amba_axi_protocol_spec.pdf), 점검 항목은 [AMD AXI protocol checks](https://docs.amd.com/r/en-US/pg267-axi-vip/AXI-Protocol-Checks-and-Descriptions)를 대조했다. 본문은 규격 원문 복제가 아니라 이 프로젝트의 구현 제안이다.

| COPY service | 권고 mixed burst: read/write 거래 수 | read/write beat 수 | 전부 single-beat일 때 거래 수 |
|---|---:|---:|---:|
| 256B, src/dst 16B 정렬 |1/1|16/16|16/16|
| 256B, src offset1/dst7 |6/6|20/20|20/20|
| 254B, src/dst offset1 |9/9|22/22|22/22|
| 8B, src offset0/dst8 |1/1|1/1|1/1|

0~15 source/destination offset과1~256B 길이를 전수한 이 정책의 최대는 **phase당9 transactions/22 data beats**였다. 이는 모델의 계획 수치이며 RTL 성능 실측이 아니다. aligned COPY256도 serial read16+write16 beats를 소비하므로 command 하나가1 cycle에 끝나는 구조가 아니다. 첫 memory-model의 read+write traffic을 DeepSeek 실제 외부 DRAM traffic과 동일시하지 않는다.

all-single-beat 안도 합법적인 첫 prototype 대안이지만 aligned256의 read/write 주소 거래가 각각16개로 늘어난다. 권고는 mixed burst다. 내부 payload 예약은256B와 channel/상태 register이며 macro/면적 수치가 아니다. E44의32KiB DMA 예약과의 중복/재사용은 실배치 때 확인하며 지금 A/512KiB 실현을 선언하지 않는다.

## 4. 오류·reset의 반드시 지킬 조건

**soft reset은 AXI reset이 아니다.** frontend의 abstract request 취소와 이미 AXI에 제시한 VALID 철회를 구분한다. VALID를 한 번 제시했으면 READY까지 payload와 VALID를 유지한다. AW/W는 서로의 READY를 기다려 VALID를 생성하지 않는다.

| quiesce가 들어온 시점 | ACK 전에 끝내야 할 일 |
|---|---|
| service만 수락, AXI VALID 미제시 | 새 burst 발행 중단, service 취소/error 응답 정리 |
| ARVALID stall 또는 AR 수락 후 | 제시한 AR handshake와 약속한 모든 R beat·RLAST 수락 |
| AW만 수락 또는 W만 먼저 제시/수락 | 같은 write burst의 AW와 전체 W/WLAST를 모두 이행하고 B 수락 |
| W 중간 또는 B 대기 | 나머지 W beats와 B까지 정리, 추가 burst는 발행하지 않음 |
| service response stall | response handshake 후 buffer/epoch 재사용 허용 |

AW 수락 후에는 아직 제시하지 않은 나머지 W도 현재 burst의 의무다. W를 먼저 제시했으면 quiesce 중에도 대응 AW를 완료해야 한다. 새로운 burst를 중단하는 것과 진행 중인 burst를 중간에서 자르는 것은 다르다.

정상 framing의 RRESP 오류는 현재 read burst를 끝까지 받아 버리고 더 읽거나 destination을 쓰지 않는다. BRESP 오류는 현재 B까지 정리한 뒤 추가 write burst를 중단한다. 잘못된 RID/BID, early/missing/extra RLAST, 약속 없는 R/B, AW/W 완료 전 B는 protocol fault로 격리한다. 이런 경우 counter가0이 되었다는 이유로 안전한 drain을 선언하지 않는다.

`bus_isolated_i`는 **외부에서 이전 요청/응답·늦은 write가 더 이상 발생하지 않음을 보장할 때만** 사용한다. 단순히 protocol_fault를 래치하거나 timeout이 지났다는 이유로 올리면 안 된다. missing response·영구 READY stall에서는 정상 ACK가 오지 않을 수 있다. 이는 peer progress/isolation 없이 자동 복구할 수 있는 문제가 아니다. 첫 RTL에는 실제 SoC isolation 장치를 구현하지 않고 입력 계약과 시험용 agent만 둔다.

모든 AXI 의무와 service response를 정리한 다음에만 ACK를 내며 quiesce가 내려갈 때까지 유지한다. 그 전에는 새 service/epoch/buffer를 재사용하지 않는다. bus가 격리되지 않은 상태에서 hard reset으로 VALID와 counter를 지우는 복구는 지원하지 않는다. 이 계약의 **실제 bus drain 증거는 아직 없다**.

## 5. 현재 검사와 다음 RTL의 인수 기준

```sh
python3 prof/check_deepseek_axi_backend_plan.py > .scratch/deepseek_axi_backend_e49.out 2>&1
```

- **software 검사 완료:** COPY plan65536(16×16×256), COPY/ZERO/INDEX byte 조립·재배치7936, 끝주소/page 경계512, invalid service12, drain ledger10, 집중 계약9.
- overfetch/address32/strobe/beat 수/index limit/held AR/early B/RLAST/미소비 response/VALID 철회 **software source 변이10종 검출**. 최초 overfetch 변이의 비진행을 중단하고 progress assertion/60초 wall timeout을 추가한 뒤 전체를 다시 통과했다. timeout은 mutation 성공으로 세지 않는다. PID와 mutant는 scratch에 둔다.
- source2개와 CSV3개의 hash를 `prof/deepseek_axi_backend_run.json`에 기록했다. `ports.csv`58개와 `acceptance.csv`25개는 모두 **proposed/planned_RTL_not_run**이다. software ledger는 channel 의무 명세이지 AXI cycle simulator나 RTL formal proof가 아니다.
- 새 backend RTL·실제 AXI 신호·물리 drain·frontend+backend joint·합성/보드·성능은 미구현/미검증이다. 기존 RTL/firmware는 수정하지 않았다. 전체 quick은 다시 돌리지 않았으며 E48의50/50 OK와 동일 source hash를 유지한다. 새 code/model/data 취득이나 패키지 설치는 없다.

다음 구현에서는 이25개 인수 항목을 C++ AXI subordinate와 RTL monitor/결함 주입으로 옮긴다. 버스 monitor는 계획기와 별도로 주소·byte 범위·WSTRB·VALID 안정성·R/B 의무를 검사해야 한다. 제어부와 연결한 wrapper에서는 E48 command/CQ/gather/reset fixture를 재사용해 end-to-end 메모리 결과를 확인한다.

**다음 행동:** 위7개 파일의 standalone 전송부 RTL과 wrapper·AXI 시험기를 구현한다. 128 pipeline·실제 SRAM/DDR top/CPU·수치 연산기는 포함하지 않는다. **권고를 뒤집을 조건:** 목표 memory fabric이 narrow 접근이나 주소 폭을 지원하지 않으면 endpoint/주소 mapping·허용 padding 계약을 다시 정해야 한다. 실제 controller의 해당 기능과 isolation 경계는 지금 미확인이다.

E50 갱신: [독립 AXI 전송부와 연결 wrapper](DEEPSEEK_AXI_TRANSPORT.md)를 구현하고 실제 RTL AXI 신호·메모리 결과를 simulation으로 검사했다. E49의 planned 표는 당시 snapshot으로 보존한다. 현재 결과와 한계는 E50 문서/metadata/인수 표가 기준이다.
