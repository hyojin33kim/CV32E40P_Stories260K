# A DMA·coarse matrix ABI 초안 v0.1 — E46

**상태:** draft. machine-readable schema는`prof/deepseek_command_abi.json`,codec/주소preflight/DMAcontrol모델은`prof/deepseek_command_contract.py`다. 실제MMIO/driver/RTL·matrix수치실행은구현하지않았다. 기존production레지스터나주소와호환된다고주장하지않는다.

## 1. queue·주소·공개 순서

v0.1은qid0의한in-order logicalqueue와한completionlatch다. descriptor앞뒤의command overlap은없다. 한DMAcommand안에서는최대128burst를진행할수있다. **descriptor개수,burst credit,현재AXI_CRED는서로다른단위**다. 후속overlap/다중queue는ABI확장·의존성재검토대상이다.

- source/index/scale은completion까지불변으로유지하고dst/partial은장치가독점한다. 서로다른command의buffer재사용은completion/acquire이후다.
- producer는free slot의192B descriptor를모두쓴뒤release barrier로tail/doorbell을공개한다. 장치는snapshot한descriptor를완료까지불변으로취급한다.
- completion은datawrite에대한모든response가끝난후64B record를채우고valid/tail을마지막에release로공개한다. host는acquire뒤epoch/tag/status를확인하고소비한다. 64B전체가원자적으로쓰인다고가정하지않는다.
- 32bit host는64bit pointer를두32bit word로저장할수있지만publish전완성해야한다. 실제coherent/noncoherent barrier·cache clean/invalidate는platform-specific미정이며C코드를현재firmware에넣지않았다.
- pointer는64bit byte address. 하나의transfer span은정의된read/write region안에완전히들어가야하고`base+length`overflow는거부한다. 현재window32bit를전체모델주소공간으로해석하지않는다.
- shared480KiB/private32KiB는A의가상data-address검토window다. 합계512KiB가physicalmacro/ECC전체용량검증을뜻하지않는다. 테스트의4GiB이상주소·read-only영역·localbase는합성주소이며실제모델배치표가아니다.

capability에는ABIversion,opcode/pair/numeric-policy지원,queue수와M/N/tile limit를포함해야한다. Python모델이광고/실행할수있는기능은DMA_COPY/GATHER/FENCE뿐이다. MATRIX_JOB은주소/geometry를검사할수있지만**UNSUPPORTED detail의REJECTED completion**으로끝나며숫자출력을위조하지않는다.

## 2. descriptor 192 B, little-endian, 64 B aligned

0~159B의정의field외160~191B는0이어야한다. 미사용field도opcode별0을요구한다. 파일별schema생산으로offset중복/크기해석을고정했다. 실제ringbase정렬검사·MMIOoffset은후속front-end명세에구현해야한다.

| byte offset | field | 의미 |
|---:|---|---|
|0/4/6|magic u32/version u16/opcode u16|magic DSA1,version1|
|8/12/16/20|epoch/tag/wait_tag/flags u32|한epoch내tag는1부터순차증가,wait_tag0=없음|
|24/32|src0/src1 u64|copy/gather source 또는matrix activation/weight|
|40/48|scale0/scale1 u64|activation/weight E8M0 scale plane|
|56/64/72|dst/partial/index u64|출력,FP32partial,행선택int32 list|
|80/84|rows/cols u32|M/N 전체job|
|88/92|n_total/n_offset u32|v1matrix는N과같음/0;host가Ntile로쪼개는형식아님|
|96/100/104|stride0/stride1/stride_dst u32|각opcode의byte stride|
|108/112/116|count/max_index/row_bytes u32|gather행수/row count/record크기|
|120/122/124/126|fmt0/fmt1/fmt_dst/numeric_policy u16|BF16=1,FP32=2,FP8E4M3=3,FP4E2M1=4|
|128/132|scale_stride/qid u32|weightscale row byte stride/qid0|
|136|byte_length u64|copybyte수(v1상한0xffffffff)|
|144/152|aux0/aux1 u64|v1은0|
|160~191|reserved|모두0|

### DMA_COPY=1

src0에서 dst로 byte_length만큼 복사한다. overlap/memmove는 허용하지 않는다. src/dst의 범위·permission을 발행 전에 검사한다. 내부 request는 최대256B이며 src/dst의4KiB 경계를 넘지 않게 분할한다. bytes_done은 성공한 write response의 byte 수이고 request 개수가 아니다.

### GATHER=2

count는1~16행이다. src0 table/stride0, dst/stride_dst, index pointer를 주고 max_index는 table의 행 수다. index는 signed int32이며 valid 범위는0≤id<max_index, max_index 상한은2^31행이다. Engram의 큰 row 수를 context1M과 혼동하지 않는다. -1은 flags bit0 MASK_INVALID가 켜진 경우에만 허용하고 destination record를 zero-fill한다. -2이하는 거부한다. 중복 id는 원래 순서대로 복제한다.

index list 전체를 읽어 bounds를 먼저 검사하며, 모두 정상일 때만 destination write를 발행한다. geometry/permission/index 오류는 bytes_done0이다. native cache main288B/window528B는 layout이 다르므로 별도 command/span으로 다룬다. 혼합 tile의 decode/stride 변환은 후속 작업이다. raw zero-fill 검사는 mask/sink의 수치 정확도 검증이 아니다.

### MATRIX_JOB=3

M≤129280/N≤20480, 내부 tile은 M16/K512다. FP8 activation은 N32 단위, FP4 weight는 row×K32 scale, FP8 weight는 ceil(M32)×ceil(N32) scale plane을 사용한다. scale_stride는 full N의 group 수를 유지한다. N tail에서도 weight 값 plane과 scale plane을 구분한다.

src0는 연속 vector, src1은 row stride를 가진 matrix다. dst는 output scalar의 stride를 지정한다. partial은 shared pool의 min(M,16)×FP32이며4B aligned다. partial과 operand/dst의 alias는 v1에서 금지한다. read-only operand 사이의 alias는 허용한다. output은 BF16/FP32이고 quantized weight는 FP8 activation을 요구한다. FP4 activation은 받지 않는다.

flags bit5 PROMOTE_W_FP32/bit6 PROMOTE_X_FP32는 BF16 storage를 FP32 operand로 tile 변환하는 후보 경로다. 허용 pair는 schema/code가 기준이다. numeric_policy1은 E40 독립 후보의 ID이며 모든 pair의 수치 golden이 확인됐다는 뜻이 아니다. 현재 control model은 이 opcode를 수치 실행하지 않는다.

### FENCE=4

payload는0이다. queue의 선행 command write response와 publication이 완료된 뒤 성공하고, 후속 command는 그 completion/epoch에 따른다. cache publish와 logits publish를 표현한다. CPU cache·다른 master·다른 queue를 자동으로 coherent하게 만드는 명령은 아니다.

## 3. completion 64 B와 failure

|offset|field|
|---:|---|
|0/4/8/12|epoch/tag/status/flags u32|
|16/24|bytes_done/fault_addr u64|
|32|detail_code u32|
|36~63|reserved0|

status는 OK0/REJECTED1/BUS_ERROR2다. flags bit0은 effect/destination valid이며 OK일 때만1이다. detail은 NONE0/DESCRIPTOR1/EPOCH_TAG2/DEPENDENCY3/BOUNDS4/FORMAT_POLICY5/INDEX6/UNSUPPORTED7/BUS_RESPONSE8이다. 알 수 없는 fault address는0이다.

- CQ가 막힌 동안 record/tag/status는 안정적으로 유지하고 다음 command를 받지 않는다. 중복 tag·이전 epoch·미완료 wait_tag는 거부한다.
- 발행 전 오류는 destination을 바꾸지 않는다. bus error에서는 이미 성공한 write가 남을 수 있지만 dst_valid=false로 출력 전체를 무효 처리한다. 남은 response를 drain한 뒤 failure를 한 번만 공개한다. 오류를 관측한 뒤에는 새 request를 발행하지 않는다.
- 첫 fault 이후 queue를 정지하고 reset/recovery 전에는 다음 command를 실행하지 않는다. 현재 token의 persistent cache/state는 poisoned 상태로 취급한다. 단순 retry로 복구된다고 가정하지 않는다.
- **epoch reset은 data rollback이 아니다.** 실제 HW는 이전 epoch request를 quiesce/drain하고, 늦은 response가 buffer를 덮어쓰지 않는 상태를 확인한 뒤 epoch/queue/buffer를 재사용해야 한다. token 시작 checkpoint로 cache/state를 restore하거나 invalidate하는 runtime 절차가 별도로 필요하다.
- software model의 reset은 내부의 가상 event를 원자적으로 cancel하는 추상 동작이다. 실제 AXI의 drain/reset을 증명하지 않는다. epoch wrap은 허용하지 않고 새 device context를 요구한다.

## 4. 검사와 미구현 범위

192B/64B codec roundtrip, reserved/unused/type/폭,4GiB 이상 pointer, overflow/range/readonly/alias, scale stride/tail, gather -1/duplicate/OOB 사전 검사와3억8400만행 수준의합성Engram table row/64bit주소도 확인했다. request/response/CQ stall, fence, bus error, reset/stale epoch,128 credit 점유와 상한,4KiB 경계 분할도 Python 모델에서 검사했다. 숫자 연산이나 현재 SoC bus 신호를 실행한 시험은 아니다.

DAG9종과 ABI의 gather bound/CQ stall/reset pending/byte count/page boundary/credit cap/bus-error write/dependency wait/duplicate tag9종 변이가 기대 assertion을 실패시켰다. matrix RTL, completion memory publication, coherency, 실제 bus out-of-order/drain, host ring driver/MMIO는 미구현·미검증이다. 구현 시 이 계약의 시험을 RTL로 옮기고120MHz/DM/기존 회귀를 유지해야 한다.

## E48 독립 제어부 구현 갱신

[R0-F 구현](DEEPSEEK_TRANSFER_CONTROL.md)은 이 ABI의 copy/gather/fence 제어를 standalone RTL로 옮겼다. 실제 DMA/AXI/SoC 연결은 없다. MATRIX는 payload 검사 전에 capability로 UNSUPPORTED를 반환하고, malformed header의 CQ tag는 raw snapshot tag를 반환한다. E46 당시의 미착수 설명/JSON은 역사적 snapshot이다. 현재 승인 범위와 시험 결과는 E48 문서/metadata/실험 기록이 기준이다.
