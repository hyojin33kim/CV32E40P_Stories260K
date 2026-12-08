# R0 RTL 구현 범위 검토 — E47

**권고:** 첫 RTL은 **R0-F: 독립 command front-end/transfer planner**로 좁힌다. E46 ABI의 descriptor·주소·gather·완료/오류·quiesce 제어를 검증하고, 실제 데이터 이동 backend/AXI와128-request 성능 확장은 후속 단계로 분리한다. **이번에는 새 R0 RTL을 작성하지 않았다.** R0-F는 완전한 DMA datapath나 A 성능 구현을 뜻하지 않는다.

A/512KiB 검토 범위·외부 Q/O/full-logits·host sampling 선택은 유지한다. F1/tps 목표는 권고/미정이다. GPU·P5·V-G6·production 변경은 보류한다. [실행 명세](DEEPSEEK_EXECUTION_CONTRACT.md)와 [ABI 초안](DEEPSEEK_COMMAND_ABI.md)이 상위 계약이다.

## 1. 기존 블록의 재사용 판단

| 기존 코드 | 확인한 사실 | R0 판단 |
|---|---|---|
|`axi_ext_rd.sv`|32bit address,128bit line, RREADY=1, CRED는16B line,TD기본8|4KiB split/FIFO/오류시험 패턴 참고.64bit byte-transfer로 바로 연결 불가|
|`axi_ext_wr.sv`|CPU32bit store/byte enable→128bit single-beat AWLEN0,BREADY=1|write visibility/merge 테스트 참고. bulk DMA write backend가 아님|
|`chip_axi_ddr_top.sv`|32bit DDR base/address,wr_busy 동안 read발행 hold|ordering 원칙 참고. CQ/epoch/64bit model주소 통합은 후속|
|`sram_dp.sv`|read128bit/write32bit,always-ready 계약,합성경로 XPM|R0용 generic memory service/byte-write adapter 필요.새 FPGA primitive 추가안 아님|
|`sim_axi_ddr.cpp`|32bit 주소·AWLEN0 write model|R0 다중beat/64bit/error/drain testbench로 바로 사용 불가|

`prof/deepseek_r0_reuse.csv`12행은file/line/text anchor와gap을기록한다. 이는SV전체parser/elaboration증명이아니다. source/hash가바뀌면검토가낡았다고판단한다. 기존module의port를단순히넓히거나upper32bit를버리는방식은권고하지않는다.

기존read의CRED48은최대48×16B line유입제한이다. E44의128×256B거래예산과같은단위가아니다. legacyTD는power-of-two≥2 제약이있으므로R0-F단일slot을legacyTD=1로구현하지않는다.

## 2. 단계별 경계

| 단계 | 포함 | 완료해도 주장할 수 없는 것 |
|---|---|---|
| **R0-F 우선** |192B snapshot/검사,64bit범위/region권한,gather precheck,copy/zero segment계획,64B CQ,fence/epoch/quiesce,추상backend연결|실제data bus/AXI transfer·128개동시성·A BW|
| R0-T 후속 |실제128bit read/write datapath,unaligned/narrow접근,write-response완료,64bit AXI adapter|SoC/DRAM controller의주소·실물용량/timing지원|
| R0-P 후속 |2/8/128 거래·tag/credit/반환buffer·동시read/write/error/drain|목표token/s·wholechip512KiB충족|
| R0-I 후속 |CPU/MMIO/descriptor fetch/coherency·SoC wrapper·DM/120MHz/회귀|DeepSeek전체수치지원|
| R1 별도 |M16/K512 coarse matrix loop와숫자backend/scale/partial|R0-F승인으로산술RTL까지승인된것은아님|

R0-F는control을먼저분리하는검증용단계다. backend가실제로복사를수행하고write visibility를확정해야하며,그backend를software memory agent로대체한시험은planner 검증으로만보고한다. 현재A의128request/BW계산을R0-F가충족했다고표시하지않는다.

## 3. R0-F 제안 구성과 포트

제안경로는`acc/deepseek_r0/`의package/front-end/region-guard/transfer-planner/retire-epoch/top6개다. 이름·책임은`prof/deepseek_r0_modules.csv`에있다. 이경로의RTL파일은이번에만들지않았다. 기존GEMV/VFU/DDR top/firmware/합성script는첫구현범위에서제외한다.

- **command:** `cmd_valid/ready`,192B little-endian snapshot. 입력handshake후descriptor는내부에보존하며진행중새command는받지않는다. 실제hostring fetch/MMIOassembler는R0-I다.
- **completion:** `cpl_valid/ready`,64B E46record. stall중bits불변. 한latch가소비되기전새command금지. 가상message-port이며memory CQpublication/coherence는별도다.
- **region config:** 최대8개base64/size64/read/write영역. shared/private의data window는480/32KiB 제안이다. idle+backend_quiescent에서만갱신하며진행중permission을바꾸지않는다. add/stride계산은65bit중간값으로overflow를검사한다. 실제addressmap/ECCmacro가아니다.
- **transfer service request:** kind(COPY/ZERO/INDEX_READ),epoch32/segment tag,src64/dst64,len1~256B,ready/valid. first단계는**한건만outstanding**인명시적valid-state로시작한다. 이는legacyFIFO TD=1의재사용이아니다.
- **service response:** epoch/tag/status/성공byte수,INDEX_READ일때최대16개의int32 list. backend는COPY/ZERO의성공응답을**실제destination write가visible된후**에만낸다. 이인터페이스는데이터bus가아닌추상byte-operation계약이다.
- **reset/quiesce:** soft-reset요청,backend_quiesce요청/ack. ack전에는새epoch·tag·buffer재사용을금지한다. hard reset과실busisolation/drain은transport통합에서따로정의한다.

추상serviceagent는인덱스read에대해최대64B를돌려주고,planner는모든index를검사한뒤destinationoperation을낸다. COPY/ZERO는256B이하이면서src/dst4KiB경계를넘지않게쪼갠다. signed -1 mask는zero계획,중복index는순서보존복사다.

## 4. 상태·오류·주소 계약

추천상태는 IDLE→DESC_CHECK→(INDEX_READ→INDEX_CHECK)→PLAN→SERVICE_WAIT→CQ_HOLD이며오류시FAULT_HALT,reset시QUIESCE로분리한다. 이것은제어구조검토안이지합성된FSM이아니다.

- epoch/tag/dependency·reserved/unused·주소/stride/권한을E46순서대로검사한다. MATRIX_JOB은capability상미지원이며유효payload에도REJECTED/UNSUPPORTED를낸다. arithmetic을0값이나fakeDONE으로대체하지않는다.
- gather의마지막index가잘못돼도그command의destinationoperation은0건이어야한다. INDEX_READ자체의buserror도destinationwrite전에정지한다.
- data operation의error는현재token/output을poison한다. bytes_done은**완전히성공응답한segment의합계**이며부분오류segment의실제변경byte나자동retrycursor가아니다.
- FENCE성공은해당queue/transport의선행writevisibility조건이다. 다른master/cache의coherence를자동해결하지않는다.
- softreset은**backendquiescent ack후**epoch를증가시키고context를재사용한다. ack는이전epoch의응답뿐아니라늦은write가더이상일어나지않음을보장해야한다. timeout을drain완료로간주하지않는다.
- token/cache checkpoint복구는별도runtime계약이다. epochclear를persistentstate rollback으로해석하지않는다. wrap은거부한다.

E46 Python reset은가상event를원자cancel하므로이quiesce과정을검증하지못한다. R0-F RTL검사에는backend_ack를지연·오류주입하는새agent가필요하다.

## 5. R0-T에서 특히 추가할 계약

128bit bus를사용해도logicalbyte범위밖으로정렬over-read하면안된다. 특히8B scale·264B lookup·region끝unalignedtail을다룰때narrow transfer/permission검사/재조립이필요하다. 기존alignedline read를그대로쓰는것만으로충족되지않는다.

실제read/write채널은AW/W/R/B각각의stall·오류·last·응답순서와drain을검사해야한다. byte-operation성공응답을read완료시점에내면안되며destination write-response까지기다린다. backend주소폭이32bit라면명시적인windowmapping과upper-bit검사가필요하고자동truncate는금지한다.

R0-P에서128request를넣을때는ID재사용·최대반환payload·R/B독립응답·backpressure순환에대한계획을추가한다. A의32KiBreturn예약을충족한다고R0-F한slot검증에서외삽하지않는다.

## 6. 인수 기준과 현재 증거

`prof/deepseek_r0_acceptance.csv`26사례는모두 **planned_R0_not_run**이다. descriptor/epoch/tag/dependency/capability,주소/overflow/권한/alias,tail/page,gathermask/precheck,request/response/CQstall,index/dataerror,fence/quiesce/late response/wrap,단일slot,후속actualdata/128/integration을포함한다.

**이번에실행한것은기존RTL재사용근거검증**이다.

- read: MAXB16/WT3/CRED48/TD8,normal0~20(21seeds)+오류주입100~110(11seeds),합계32seeds통과.
- write:6seeds×200000기본cycles,randomready/Bdelay·ordering/finalmemory통과. 기존slave는BRESP를항상OKAY로두므로R0의BRESP오류커버리지로세지않는다.
- read RRESP errorflag를제거한scratch복사본과write outstanding busy를무시한기존mutation macro는각각unit실패를검출했다. 기존production/testsource9개hash는전후동일했다.

이결과는기존module에만적용한다. 새R0 RTL/128request/64bit신호/realquiesce/새memoryservice가검증됐다는뜻이아니다. 새prototype에서는E46 software검사에더해위26사례의실제RTLassertion·negative mutation을실행해야한다.

## 7. 다음 행동과 재현

**다음 구현 권고는R0-F만별도standalone branch로만드는것**이다. command/control/계획출력을E46기준과대조하고realtransport를mock으로분리한다. 실제RTL착수는이번검토범위를소유자가채택한뒤진행한다. P5/V-G6/SoC통합/수치backend/128성능/합성은포함하지않는다.

```sh
python3 prof/review_deepseek_r0_scope.py > .scratch/deepseek_r0_scope_e47.out 2>&1
```

build/log/mutant는새timestamp scratch폴더에두고PID를저장한다. sandbox의ccache쓰기실패는CCACHE_DISABLE=1로회피했고source는바꾸지않았다. 기존2개unit을독립폴더에서실행하며positive와semantic-failure exit를분리한다. sourcefact12/moduleproposal10/acceptance26 CSV·`deepseek_r0_review_run.json` source/artifact hash·raw`docs/experiments/raw/deepseek_r0_scope_e47.out`을보관한다.

E47/V-DP18부분(범위/legacy근거갱신). 새RTL/SoC변경·model/GPU·합성/보드·quick은미실행이며120MHz+DM production/E31근거유지. 새다운로드/설치/유료자원없음.
