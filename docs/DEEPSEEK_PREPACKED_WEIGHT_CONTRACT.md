# DeepSeek 사전 배치 weight image·scale 소유권·COPY 계약 — E61

2026-12-10. 기준 main `86fd7d8`(#53~55 병합), `profile/deepseek-prepacked-weight-contract`.
P0=4K/B1/1tps 검토, A/group8/512KiB·외부 Q/O/logits·host sampling은 유지한다.
이 문서는 **제안한 파일/전송 계약의 소프트웨어 검증**이다. 실제 model image나 production ABI를
변경하지 않았고 신규 RTL·GPU·합성·설치·다운로드도 없다.

**권고:** FP8/BF16/FP32/router는 bank 순서로 사전 배치해 COPY하고, FP4는 압축형과
수신 bank 안의 역순 확장을 우선 비교안으로 유지한다. 이 혼합안은 외부 weight load 증가를
작게 유지하면서 local 재배치량과 raw SRAM을 줄인다. FP4 외부 FP8 확장은 별도 대안이며
약271.79GB의 행렬 저장량과4.247GB/token의 weight load를 더 요구하므로 기본안으로 권고하지 않는다.
FP4 역순 확장기의 실제 실행 주체·bank 연결·scale 전달은 후속 범위다.

## 1. 파일과 연산 형식을 분리해야 하는 이유

기존FP4는 E2M1 code와 **행별 K32 scale**, FP8은 E4M3 code와 **32행×32K 공유 scale**이다.
FP4 code는 FP8에 정확히 표현되지만 FP4→FP8 확장 뒤에도 원본scale은 행별이다.
따라서 source FP4를 일반 FP8 행렬로 relabel하면 scale 소유권이 바뀐다.

image header에는 source format과 encoding을 따로 둔다. FP4 encoding은 compact=1,
expanded=2이고 나머지format은 native=0만 허용한다. expanded FP4의 bank byte는 FP8이지만
source format은 계속FP4다. 실제 재양자화·scale 재계산·모델품질 평가는 없다.

**기존192B MATRIX_JOB ABI는 row-major weight와 기존scale 규칙을 검증한다.**
이번bank image 주소를 넣거나 FP4를FP8로 속여서 연산시키지 않는다. 생성하는 기존ABI 명령은
전부DMA_COPY이며 MATRIX_JOB lowering은 미구현이다. 후속 연산 계약에는 layout ID,
source/bank format, scale ownership, valid M/K, FP32 partial 수명을 명시해야 한다.

## 2. 제안 image v1

한 행렬이 header128B → M16-major/K512-major weight → canonical scale plane 순서다.
각tile 안은 bank-major, 그 안은 output-group 순서다. **K-tail은 유효K만 저장**하고 M-tail은
16행까지0으로pad한다. 파일의tail group 간격과 수신 bank의512-word group 간격은 다르다.
전체shape의offset·size만 계산할 수 있으며 materialize helper는 **8MiB 이하 synthetic**만 지원한다.
실제수십GB image 변환기나 streaming converter를 구현했다는 의미가 아니다.

header는little-endian이며 magic `DSWGT001`, version1, header size128, offset88~127=0이다.
머리의tile/bank byte수는 **full K512 기준의 최대값**이고 K-tail 크기는N에서 유도한다.
상세 offset은 `deepseek_prepack_schema.json`에 있다.

| 항목 | byte offset | 폭 |
|---|---:|---:|
| magic / version / header bytes |0 /8 /10|64 /16 /16bit|
| source format / encoding / M / N |12 /16 /20 /24|각32bit|
| M tile / K tile / banks |28 /32 /36|각32bit,16/512/4 고정|
| full-tile bank bytes / tile bytes |40 /44|각32bit|
| payload offset / scale offset |48 /56|각64bit|
| scale full-K stride / scale rows |64 /68|각32bit|
| scale bytes / image bytes |72 /80|각64bit|

수신 전에host가 sidecar SHA256, 전체size, format/encoding, shape, reserved, scale extent와
scale255 거부를 확인한다. SHA256은 신뢰한sidecar와의 정합성 검사이며 인증 수단이 아니다.
image에 담긴 임의BF16/FP32 bit pattern의 수치 유효성을 이검사로 보증하지 않는다.
source image는 COPY 완료까지 immutable/pinned이며 다른주체가 bank에 쓰지 않는다는 계약이 필요하다.
실모델에서는같은shape의다른층·expert image를혼동하지않도록outer manifest가 model revision,
operator/layer/expert·원본weight+scale hash·image hash를결합해야한다. 이번helper는행렬하나의
byte변환·image hash만제공하며전체모델registry나그identity binding을구현하지않았다.

## 3. bank 배열과 세 가지 수신 방식

- **native:** FP8/BF16/FP32/router를 E58의4×32bit bank byte순서로 파일에 넣는다.
  full K512는bank마다연속COPY1개, K-tail은bank 안의output-group마다COPY한다.
  FP8/BF16/FP32의bank 공급1/2/4issue 제약은 사라지지 않는다. router도BF16 bank/FP32연산을 유지한다.
- **compact FP4:** bank당 K위치마다4개output nibble을2B로저장한다. 이를FP8 bank의앞쪽에COPY한 뒤
  **마지막packed byte부터 역순**으로 E2M1→E4M3 확장한다. byte를먼저register에읽고2byte를써서
  아직읽지않은packed source를보호한다. 별도raw bank는없지만 decode와read+write는 남는다.
- **expanded FP4:** 파일에서부터 exact FP8 code로풀어native처럼COPY한다. 수신decode는없지만
  FP4 code 저장량·외부load가2배가된다. scale은 여전히행별K32다.

K512/M16의compact FP4 wire4096B→bank8192B이므로 역순확장 local read+write는12288B다.
이수치는R0 COPY 자체의local write, scale preload, compute read, zero-fill이나partial 비용을
포함하지 않는다. native 경로의transform0도 전체local traffic0을 뜻하지 않는다.
사전 배치는host/오프라인에서 수행하며 그1회성비용·영구저장시간을token당비용에서 숨기지 않는다.

## 4. scale과 COPY 순서

scale plane은원본의 full N/32 stride를유지한다. FP4 row owner=Mglobal,
FP8 row owner=floor(Mglobal/32)다. 두개의M16 FP8 tile이같은scale row를참조한다.
FP4는M-tail 유효행의scale만전송하고 padding행을계산하지않는다.

각tile의순서는 bank COPY들 → scale COPY들 → compact라면decode → consumer READY다.
N640의full-K tile에서FP4 scale16행은각16B이지만 source row stride20B라서
**16개의COPY**가필요하다. N512처럼source/destination이모두연속이면256B 한COPY로합칠수있다.
strided DMA가이미구현된것으로계산하지않는다. 108개대표descriptor는 `deepseek_prepack_copy.csv`에 있다.

기존ABI `epoch/tag/wait_tag`,64bit src/dst, byte_length만사용한다. 각COPY의CQ를소비해
status OK, dst_valid, bytes_done 전체를확인한뒤다음명령을낸다. model은credit1·stall을사용한다.
ControlModel이COPY를양쪽4KiB/최대256B service로분할하며descriptor 자체는여러service를가질수있다.

상태는 IDLE→LOADING→[DECODE_REQUIRED]→READY이며 consumer가compute_done으로반납해야IDLE로돌아간다.
오류는FAILED이고재사용을허용하지않는다. 기존ControlModel의reset을physical drain 증명으로쓰지않고,
실R0 quiesce·isolation·cache/coherence·OS buffer수명은 별도조건으로남긴다.

주소 예의source/bank window는 >4GiB의 **논리주소**다. 512KiB region 안에bank window를벌려놓은
소프트웨어fixture이며그간격을물리SRAM사용량으로세지않는다. 실제native SRAM bridge와주소decode는
미연결이며COPY 실행을RTL/AXI신호나보드검증으로보고하지않는다.

## 5. 18행렬 예산 비교

같은행렬·calls·stored copies를기준으로한 **계산값**이다. expanded 대안은FP4행렬만확장하며
나머지형식의배치는동일하다. canonical scale은중복저장하지않고파일header와M-padding은저장량에포함한다.

| 경로 | weight+Wscale load B/token | 추가local 변환 B/token | 열거한행렬 resident B |
|---|---:|---:|---:|
| E58 row-major 비교기준 |15,735,308,288|35,269,902,336|299,995,619,328|
| native+compact FP4 혼합안 |15,787,737,088|12,740,198,400|300,054,042,368|
| native+expanded FP4 대안 |20,034,469,888|0|571,844,941,568|

혼합안의load증가52,428,800B/token은HC mix M24→32 padding에서나온다.
저장량증가58,423,040B는M-padding과행렬별header다. K-tail padding은저장하지않는다.
KV/lookup/활성값X/output/통신전체가제외된표이므로전체fast tier용량·전체DDR traffic·tps로
해석하지않는다. A/F1의기존장부를이안으로자동변경하지않았으며채택시에별도정합이필요하다.

## 6. 선택버퍼 phase 배치

E43의923event와E58의기존offset유지방식을사용한다. compute bank를그대로두고raw ingress를제거,
추가input2048B/output64B/Wscale256B를모든matrix phase에보수예약한다.

| group | E58 추가배치 B | 사전배치안 B | 감소 |
|---|---:|---:|---:|
|8|324,864|292,352 (285.5KiB)|32,512B|
|16|407,104|374,592 (365.8125KiB)|32,512B|

선택역할의논리배치이며bank/port·ECC·전체queue/제어·whole-chip용량은미검증이다.
compact decode의실행주체나register·cycle을확정하지않았고DMA/compute overlap도없다.

## 7. 검증과 다음 gate

```bash
mkdir -p .scratch
python3 -u prof/check_deepseek_weight_image.py > .scratch/deepseek_weight_image_e61.out 2>&1
```

6경로×4shape=(1,32)/(16,512)/(19,640)/(33,1280),24image의lossless 왕복,
COPY773개, 기존C O2/Fraction과18행 출력 일치,header/scale/ownership/초·중·마지막COPY오류를검사했다.
K-tail 초과COPY가수치검사만으로검출되지않아정확한byte예산검사를보강했고,11종의데이터·제어변이와
64bit주소절단변이를포함해 **12종 모두 검출**했다.

E61/V-DP29는부분이다. synthetic image변환과CPU COPY모델검증이며원본GPU/모델정확도·R0 RTL·
physical drain·native bridge·연산ABI·성능은미검증이다. 기존production RTL/firmware와E58검사기는불변,
기존E56 quick50/50 OK·exit0·delta0을유지하고이번에는재실행하지않았다.

다음은 **R0에서4개bank·scale window로연결할native SRAM bridge의포트/주소/중재/오류/stop 조건과
consumer READY/반납계약을구체화**하는것을권고한다. 이번범위는해당연결RTL이나MATRIX_JOB 확장승인이아니다.
원본row-major를유지해야하거나실행주체의decode부담이허용되지않으면혼합안권고를재검토한다.

후속 E68: [native bank 계약](DEEPSEEK_NATIVE_BANK_CONTRACT.md). 전용 W bank를 고정하면 g8 선택배치는317.5KiB이며, 위 phase 재사용285.5KiB와 구분한다. 실제 bridge RTL은 미구현이다.
