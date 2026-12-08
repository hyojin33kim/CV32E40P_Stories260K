# A 한 토큰 실행 명세 초안 v0.1 — E46

**결론:** operator DAG·행렬 job/tile 경계·cache publication·논리값 수명과 [DMA/행렬 ABI](DEEPSEEK_COMMAND_ABI.md)를 작성했다. 이것은 **값 계산이 되는 전체 모델 실행 프로그램이나 신규 RTL이 아니다.** source의 forward를 고정 shape로 재생하는 논리 계획이며, 주소/배치로 완전히 lowering하거나 원본 결과와 비교하지 않았다.

A(group8/M16/K512/weight1bank/queryAV한벌/외부Q·O/full-logits/hostsampling/main_hidden보존/512KiB검토범위)는선택상태를유지한다. F1/P0 및목표tps는아직권고/미정이다. 본예시context4096은새제품목표승인이아니다. source cache만읽고새취득·설치·upstream/GPU/RTL/quick실행없음(E31동일production).

## 1. 입력·출력·초기 상태

- text batch1,decode 한토큰,end_pos T≥1024,최대1M. prefill/TP/vision/forward_spec/MTP제외.
- token_id/token_history,이전window40개·compressed KV/index K소유층4개·ratio2 compressor state3개,weight/parameter/주파수표의opaque handle이입력이다. 실제weight와주소를취득한것은아니다.
- ngram hash update는HOST노드로한번표시하고Engram층1/14가그결과를읽는다. hash구현/실제ID는아직lowering하지않았다.
- logits전체FP32와main_hidden을보존한다. 최종publish후host가sampling하고output_ids를만든다. RNG/softmax/후처리성능은별도gate다.
- routed expert는router가고른6개slot과shared1개다.384개expert모두를실행하지않는다. slot→실제expert ID/weight주소해결은runtime이며ID는6개·중복없음·0~383검사를통과해야한다.

## 2. source 순서를 보존한 연산 흐름

```mermaid
flowchart TD
  A[HC input / previous pre-mix] --> B[HC statistics / matrix / Sinkhorn]
  A --> C[HC pre / norm]
  C --> R[q_a / q_norm]
  R --> Q[q_b / RoPE / external Q]
  C --> W[window KV / norm / RoPE / pack / write / publish]
  C --> K[owner compressor / pre-RoPE latent]
  K --> I[index key / norm / RoPE / pack / write / publish]
  I --> S[index scan / weighted score / TopK]
  R --> S
  S --> P[compressed RoPE / pack / write / publish]
  K --> P
  Q --> T[QK / softmax / AV]
  W --> T
  S --> T
  P --> T
  T --> O[inverse RoPE / quant / grouped o_a / o_b]
  B --> H[HC post]
  O --> H
  H --> F[HC FFN mix / pre / norm / router]
  F --> E[6 routed + 1 shared experts, serial]
  E --> Z[FP32 MoE accumulation / cast / HC post]
```

그림은owner/index가있는층의의존관계개요다. 첫2층은window-only이며중간층은직전source의cache/selection을재사용한다. index query는q_a의정규화latent qr를재사용하며full Q를입력으로사용하지않는다. 실제inputs/producer edge는CSV/생산기가기준이다.

특히 다음을명세/검사에고정했다.

1. attention의hc_pre는이전층FFN이만든pre_mix를쓴다. 같은층attention이계산한attn_pre는FFN의hc_pre에쓰고,같은층ffn_pre는다음층에전달한다.
2. index key는**pre-RoPE latent**를먼저소비한다. compressed KV의RoPE/pack/publish는그뒤다. source층2/8/14/20만KV/index K를소유한다.
3. ratio2의slot write와kv/gate투영은매토큰발생하지만pool/append/index-key투영은T가짝수일때만발생한다. ratio1 source20은매번append한다.
4. source index2/8/14는T/2,source20은T전체,후속index24/28/32/36은source20candidate record를입력으로받아최대16384위치를scan하는**제안**이다. 원본은full scan뒤mask하므로이최적화의동등성은미검증이다.
5. cache write와visible marker를분리한다. attention은currentwindow/공유maincache/selection의publish가완료된후읽는다. host는logits_publish뒤만읽는다.
6. grouped o_a는8개의1024×4096행렬이며dense32768×8192행렬로바꾸지않는다.

## 3. 연산량·호출 수와 command 수

| context | matrix MAC | index MAC(제안) | attention MAC | matrix jobs | 내부M16/K512 tiles |
|---:|---:|---:|---:|---:|---:|
|4096|16129982464|109051904|1610612736|1470|2057376|
|4097|16129785856|109072384|1610612736|1467|2057352|
|32768|16129982464|603979776|1610612736|1470|2057376|
|1048576|16129982464|11005853696|1610612736|1470|2057376|

짝수matrix1470개의호출수/shape/MAC는E29의18개그룹과일치한다. 홀수는index.key3개가빠져196608 MAC이줄며,group ratio에따라index위치가변한다. 모든수치는정적계산이다.

호스트가tile마다192B명령을보내면 **395016192 B/token**,matrixjob마다보내면 **282240 B/token**이다. matrixCQ64B/job payload는94080B/token이다. 논리node ID(0기반)는ABI command tag(1기반)와같지않으며lowering에서tag/dependency를배정한다. CPUwrite/장치fetch/cachecoherence등모든메모리traffic을합친값이아니며vector/index/attention/DMA지원명령의전체개수도아니다. 따라서이수치만으로CPU발행latency/전체token/s를확정하지않는다.

## 4. coarse matrix job과 내부 tile 계약

호스트job은전체M/N·base/stride·scaleplane·형식·output/partial주소를준다. 내부제어기는M16→K512의row-major nestedloop를실행한다. q_b의N1280은512/512/256,HC의M24는16/8tail을갖는다. 주소stride와scaleplane은tail에서도원본전체matrix기준을유지한다.

- quantized경로는activation FP8 E4M3/group32 E8M0,weight FP4 E2M1 row32K scale또는FP8 block32×32 scale이다. FP4는K방향low nibble먼저다.
- hostjob의FIRST/LAST로중간결과를매번cast하지않는다. 내부tile은각Mtile의첫Ktile에서FP32accumulator를0으로시작하고,후속Ktile은같은row의FP32partial을이어받는다. **최종Ktile에서만output BF16/FP32형식으로확정**한다.
- N512안의scale K32경계/누적순서는별도수치계약이다. E40의FP8×FP4scalar C후보는있지만모든형식/FP8×FP8·BF16·FP32에동일한GPU oracle이확정된것은아니다.
- router는BF16저장weight/input을FP32operand로승격하는경로를구분한다. geometry의형식검사통과가수치정확도검증을뜻하지않는다.
- ABI수치policy1은**후보 식별자**다. 장치는실제지원하는pair/policy capability를광고해야하며미지원pair는DMA/계산부작용전에거부한다.

## 5. 논리값 수명과 E43 buffer 연결

DAG는입력값의producer와마지막consumer를명시한다. matrix출력에E43의q_rank/external Q/external logits/o_lowrank/expertgate/up/output등role hint를연결했다. HC coefficient전달·source20cache/selection/candidate의층간수명도논리edge로남긴다.

이수명은**2939노드의논리SSA수명**이며E43의923event고정주소map과같은시간축은아니다. 직렬7expert의gate/up/down반복을이번DAG에서펼쳤기때문이다. view/join·scalarparameter·cache visible marker는반드시별도tensor할당을뜻하지않는다. full tensor별실주소·alias·gate 내부scratch/materialization은후속lowering이다. 특히A의Q RoPE/norm/packing fusion은primitive MATRIX_JOB ABI에아직표현하지않았다. 단순히matrix결과를외부에쓴뒤vector명령으로다시읽으면E44보다traffic이늘수있으므로tile-output consumer/post-op계약과실제command수를lowering때재산정해야한다. `physical_allocation_verified=false`를유지한다.

## 6. 구현 검토 범위와 다음 gate

**첫 RTL 검토 범위 R0:** standalone descriptor front-end·64bit address/range·DMA copy/gather·completion/fence·epoch/error contract. 현재SoC/MMIO주소·기존GEMV/VFU는수정하지않았다.

**후속 R1:** coarse matrix loop+기존또는신규arithmetic backend의타일입출력/partial/scale32연결. 우선FP8×FP4C후보에대해값·tail·scale·누적·guard변이로검증하고다른형식은oracle/capability를구분한다. 실제RTL착수는별도검토/승인대상이다.

그뒤vector/index/attention고수준노드를실제명령으로lowering하고,cache/publish/주소해결과한layer·한token을연결한다. GPU대조는수치계약확정gate로연기된상태이며이번control명세의선행조건은아니다.

## 7. 재현·완료 범위

```sh
python3 prof/check_deepseek_execution_contract.py --source-dir <이미_취득한_외부_source_root> > .scratch/deepseek_execution_e46.out 2>&1
```

4context의DAG/18matrix그룹·HC/candidate/cacheedge·짝홀cadence·tail/route검사와[ABI/control model](DEEPSEEK_COMMAND_ABI.md)의fault검사를수행했다. graph9+ABI9= **소스변이18/18검출**. fulltensor수치/원본runtime/RTL/합성/성능미검증, E46/V-DP17부분이다.

생산기`prof/deepseek_execution_contract.py`,ABI모델`deepseek_command_contract.py`,검사기`check_deepseek_execution_contract.py`,`deepseek_execution_{example_nodes,resources,matrices,contexts}.csv`와`deepseek_command_abi.json`/`deepseek_execution_run.json`을보관한다. 원시출력`docs/experiments/raw/deepseek_execution_e46.out`. 전체nodes.csv는scratch에재생성하며hash/총수를기록하고대표layer의노드/수명만커밋한다. 전체DAG를배포/수치실행하는firmware는아니다.
