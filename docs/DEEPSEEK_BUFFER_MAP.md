# DeepSeek phase별 buffer map — E43

**권고:** 다음 시스템 산정은 **group8·작은 weight tile·Q/output과 전체 logits 외부 보존**을 우선 비교 기준으로 삼는다. 선택한 버퍼의 고정 주소 배치가 shared251.1875 KiB + engine-private32 KiB = **283.1875 KiB**다. 이는 ASIC SRAM 확정값·전체 모델 peak가 아니라 fusion/streaming을 전제로 한 설계 검토용 배치다. controller/ECC/DMA/포트·bank·후처리 등 미확정 항목을 더 검토해야 한다.

Q/output만 외부로 옮기고 전체 logits를 내부에 보존하면 LM head가 여전히 크기를 결정한다. group16은 KV 재읽기를 줄이는 대신 이 장부에서 더 큰 local memory가 필요하다. GPU 대조는 현재 요구량 산정의 선행조건이 아니며 연기 상태를 유지한다. 신규 RTL/P5/V-G6 착수 승인이 아니다.

## 1. 범위와 가정

E42의 공존 사례를 **40개 layer×23 phase + head collapse/LM/return, 총923 event**로 펼쳤다. 각 역할의 live event를 bit mask로 기록하고, 같은 시간·같은 pool의 주소가 겹치지 않는 고정 offset을 계산한다. phase끼리 전송/연산 overlap은 없고 routed6개+shared1개 expert는 직렬 실행한다. 여러 expert를 동시에 저장하는 용량이 아니다.

비교 축은 Q/output/logits 배치3종 × group8/16 × weight tile2종 × query/AV 복사본1/2벌 × main_hidden 보존 여부2종 = **48안**이다. 상세 주소·phase 표는 작은 tile/한 벌/main_hidden 보존의6안에 제공한다.

| 축 | 가정 |
|---|---|
| weight tile | M16/K512/1bank 또는 M64/K512/2banks; FP32/BF16/FP8 native tile 크기. routed FP4 raw tile과 FP8-capacity expansion bank를 동시에 예약 |
| attention | E36 FP32 staging/score/continuation의640행 working set. group8=KV1buffer, group16=KV2buffers. 원본 GPU online kernel 구현이 아님 |
| persistent | compressor carry24 KiB, 기존 E34/E36 control/stack/guard26 KiB를 전 token에서 보존 |
| input/출력 | BF16 HC/Q/O, FP32 LM input/logits 등 E42 가정. full logits 값은 항상 보존; 외부 저장안도 argmax로 대체하지 않음 |
| fusion/streaming | HC mix cast·norm/RoPE·Engram gate는 channel tile512로 처리하는 가정; index는 full score/concat 없이 streamed TopK/후보 record를 사용 |
| 출력 후처리 | sampling과 host-side workspace/consumer read는 별도. output_ids까지 포함한 원본 forward 전체 지원을 증명하지 않음 |

packed KV/후보-only index, FP32 두 pass 상태, fused norm/Engram, native 형식 소비·FP4 expansion, descriptor 기반 Q/O staging은 모두 **미구현 제안**이다. 실제 원본 runtime lifetime이나 현재 RTL이 이 schedule을 실행한다는 뜻은 아니다. T≥1024의 even decode에서 최대640행을 예약하며 window-only 첫2층에도 같은 bank 용량을 예약한다. 큰 weight/KV cache는 외부로 가정한다.

## 2. lifetime·재사용 규칙

- HC는 BF16 두 bank를 사용한다. attention/FFN post에서는 old residual과 new output이 동시에 살아 있으므로 두 bank를 분리한다. post 완료 뒤 old bank는 dead가 되어 다른 역할과 시간적으로 재사용할 수 있다. Engram 층1/14에서도 old/new HC를 구분한다.
- qr는 q_a 이후 index까지, normalized attention input은 Q/window/index 입력 사용이 끝날 때까지 보존한다. compressed latent는 index key 생성 전에 만들어 RoPE/cache publish가 끝날 때까지 보존한다.
- 직렬 expert의 gate/up FP32·hidden BF16·MoE FP32 accumulator를 각각 구분한다. gate/up→hidden 생성 시에는 동시에 live다.
- index candidate record2048×8 B는 layer20 index→layer36 index까지, combined selected ids640×4 B는 window/압축 선택 전달에 사용한다. full T 크기의 score/mask를 on-chip에 두지 않는 제안이다. 정확한 TopK 알고리즘·ordering·같은 결과 보장은 후속 검증이 필요하다.
- 원본 `Transformer.forward`는37/38/39층의 HC 평균 snapshot을 모아 main_hidden도 반환한다. **3×5120×BF16=30720 B**와 별도 concat30720 B를 보존하는 안을 기본 비교표에 썼다. snapshot은 첫37층 export부터 전체30 KiB를 보수적으로 예약한다. candidate record와 late snapshot은 lifetime이 겹치지 않는다.
- main_hidden을 생략한 별도 축도 제공하지만 그것은 text-only 출력 계약을 좁히는 선택이며 원본 forward의 모든 반환값을 보존한 결과로 표시하지 않는다. forward_spec/MTP 실행은 포함하지 않는다.

shared와 engine-private은 **서로 다른 pool**이며 주소0이 같아도 물리 저장을 공유하지 않는다. private query/AV bank는 attention phase에만 live지만 전용 하드웨어라고 가정하여 다른 phase에도 그32/64 KiB를 물리 용량에서 빼지 않는다.

## 3. E36의 query/AV 두 벌 예약 해석

E36 shared 예약은 이미 query와 AV accumulator를 포함하고, engine-private도 같은 역할의 query/AV를 별도 예약했다. 이번에 역할을 나눠 다음 두 선택을 명시했다. E36의 과거 수치를 삭제하거나 한 벌 동작을 검증했다고 주장하지 않는다.

| 선택 | group8 attention component | group16 attention component |
|---|---:|---:|
| 한 벌: query/AV를 private에만 보관 |123840 B|218496 B|
| 두 벌: shared 전달용 복사본도 보관 |156608 B|284032 B|

위 값은 control/indices/ingress/FP32 stage/score·state와 query/AV를 역할별로 센 합계다. 이것에 HC/carry 등 전체 token의 다른 상태를 더해야 한다. 한 벌 선택은 private operand 읽기·checkpoint·정규화 경로가 이를 허용해야 한다. 포트/전달 timing이 요구하는 복사본을 근거 없이 제거하지 않는다.

## 4. 배치 결과와 용량의 세 의미

M16/K512/1bank, 한 벌 query/AV, main_hidden 보존 조건이다. KiB=1024 B.

| 배치 | group | shared 주소 span B | 전용 private B | 합계 B (KiB) |
|---|---:|---:|---:|---:|
| Q/O·logits 내부 |8|652352|32768|685120 (669.0625)|
| Q/O 외부·logits 내부 |8|652352|32768|685120 (669.0625)|
| Q/O·logits 외부 |8|257216|32768|289984 (283.1875)|
| Q/O·logits 내부 |16|652352|65536|717888 (701.0625)|
| Q/O 외부·logits 내부 |16|652352|65536|717888 (701.0625)|
| Q/O·logits 외부 |16|306688|65536|372224 (363.5)|

1. **live byte peak:** 그 시점에 살아 있는 역할의 byte 합계다. 외부 Q/O/logits안은 group8=228384 B, group16=331232 B다.
2. **전용 pool 조건의 용량 하한:** max(shared live)+항상 예약하는 private다. group8=246368 B, group16=331232 B다. 선택한 역할/가정 안의 필요량이며 모델 일반의 최소값이 아니다.
3. **작성한 고정 주소 배치:** greedy 배치의 span 합계289984/372224 B다. 정렬·고정 offset 때문에 생긴 빈 공간을 포함하며 최소 배치를 탐색한 결과가 아니다.

따라서 현재 group8 배치가256 KiB를 넘는다고 **256 KiB가 불가능하다고 단정할 수 없다.** 역할 집계 하한은 약240.59 KiB로256 KiB 아래다. 반면 검증한 고정 주소안이256 KiB에 들어간다는 근거도 없다. 이 안들에384 KiB가 들어맞는다는 필드 역시 **선택한 버퍼만의 capacity 산술**이며 다른 누락 자원과 bank/port 제약까지 만족한 chip feasibility가 아니다.

## 5. 대표 phase와 주소 예

Q/O·logits 외부, 작은 tile, main_hidden 보존안에서 phase별 최대값이다. layer별 live 집합이 다르므로 각 phase의 최대 발생 layer도 CSV에 남겼다.

| phase | group8 shared live B | group8 private live B | group16 shared live B | group16 private live B |
|---|---:|---:|---:|---:|
| Engram gate |213600|0|213600|0|
| HC attention mix |160512|0|160512|0|
| index |168780|0|168780|0|
| attention |195616|32768|265696|65536|
| expert up |192640|0|192640|0|
| LM head |135232|0|135232|0|
| return outputs |112640|0|112640|0|

group8 shared의 예: weight_fp32와 kv_expanded_fp32는 모두 offset0/32768 B지만 live phase가 겹치지 않는다. HC0는 offset51200/40960 B, HC1은92160/40960 B로 post 시의 동시 live를 보호한다. control은163840/26624 B, carry는190464/24576 B로 모든 event에 예약한다. private query/AV는 별도 pool이다. 생성한 논리 offset이며 RTL 절대주소가 아니다.

## 6. 외부 traffic과 후속 결정

외부 Q/O안의 추가 write/read는40층 합계 **10485760 B/token**이다. 전체 logits 외부 write는 **517120 B/token**, consumer가1회 전부 읽으면 별도517120 B다. main_hidden 보존 비교표에서 snapshot/concat은 내부이며 추가 외부 traffic에 더하지 않는다.

이 값은 E42의 **internal_or_streamed** 기준에 Q/O·LM output 배치만 바꾸는 경우에 추가할 수 있다. E42 named_boundaries_external에는 해당 write/read가 이미 들어 있으므로 그대로 다시 더하지 않는다. KV/group 재읽기·packed cache write는 기존 장부를 유지한다. tile마다 cache miss·burst 증폭·sampling traffic이 늘어나는 효과는 미측정이다.

**다음 결정:** 이 phase map을 바탕으로 목표context/token-s/batch와 출력 저장 경계를 정하고, group8 작은 tile/외부 출력안을 우선 시스템 대역폭 조건과 연결한다. group16의 추가 local 용량과 KV 재읽기 감소는 그 다음 비교한다. 제어/port/bank·sampling·DMA·실제 수치 계약이 확정되기 전 SRAM 크기나 RTL 범위를 승인하지 않는다.

## 7. 재현·검증

```sh
python3 prof/check_deepseek_buffer_map.py --source-dir <이미_취득한_외부_source_root> > .scratch/deepseek_buffers_e43.out 2>&1
```

48안의923 event 연속성, HC old/new 공존, dead buffer 해제, output 계약, pool 용량, E36 역할 합계를 검사했다. 동시에 live인 주소 overlap을 거부하고 dead phase의 재사용·인접 주소는 허용한다. carry/control/query-AV/aux/logits/HC overlap/FP4 staging/allocator/alias 검사기의 소스 변이 **9/9 검출**, source 실패 후 stale 결과 제거도 확인했다.

산출물: `prof/deepseek_buffer_map.py`/`check_deepseek_buffer_map.py`, `deepseek_buffer_plans.csv`48행, `deepseek_buffer_slots.csv`366행, `deepseek_buffer_phases.csv`156행(6안×26 phase 최대), `deepseek_buffer_run.json` source·code/artifact hash, raw `docs/experiments/raw/deepseek_buffers_e43.out`. slot CSV의 first/last만으로는 중간의 dead phase를 알 수 없으므로 정확한 liveness는 hex mask를 사용한다.

E43/V-DP14 **부분**: 선택한 역할의 산술/주소 충돌 검증만 완료했다. compiler/runtime 전체 lifetime·물리 bank/port·수치·성능·면적/전력 미검증, 전체 chip peak 확정 아님. source cache 읽기/hash와 자체 계산만 수행했고 새 취득·설치/upstream/GPU/RTL/quick 실행은 없다(E31 동일 production 근거).
