# A 기준 시스템 목표·메모리 계층 결정 자료 — E45

**권고:** 선택된 가속기 A를 유지하고 외부 메모리 계층은 **F1: matrix 상주 + Engram/embedding backing 분리**를 우선 검토한다. workload 검토 순서는 **4K/batch1/1tps →32K/batch1/1tps →32K/10tps →1M/10tps**가 적합하다. 이 workload 순서와 F1은 이번 분석의 권고이며 소유자가 제품 목표·부품·지출·RTL 착수로 승인한 것은 아니다.

1M/10tps부터 시작해도 cold matrix는 짧은context보다 크게 줄지 않는다. 짧은context·낮은속도 단계는 검증/주소/계층 조건을 분리하려는 것이며, 현재 플랫폼에서 DeepSeek 전체1tps가 동작한다는 계획이 아니다. GPU대조·신규RTL/P5/V-G6 보류를 유지한다.

## 1. 용량과 매토큰 읽기를 구분한 근거

아래는 E29/E44의 **distinct 형식 열거**다. 체크포인트 실측이나 필수DRAM최소값이 아니다.

| 분류 | 열거 용량 | cold 또는 lookup 유효 읽기/token |
|---|---:|---:|
| routed expert |288.777830400 GB|4.512153600 GB|
| 나머지 matrix |11.217788928 GB|11.217788928 GB|
| Engram + embedding |204.081859600 GB|22912 B|

따라서 큰table을낮은계층에두는것과expertweight를낮은계층에서매번읽는것은다르다. weight모두fast상주는약300GB이지만read대역폭조건은그대로남는다. 작은lookup바이트는전송granule/latency/요청수로보완해야한다.

## 2. 계층 세 가지 비교

A,1M,batch1,10tps,packedKV/두RoPEtable가정이다. GB=10^9 B. KV+window+RoPE named state는1.472806912GB다. mainparameter열거·state 외allocator/host/임시값은일부누락이며전체systempeak가아니다.

| 계층 | fast named data | backing named data | fast유효 GB/s | backing유효 GB/s | 판단 |
|---|---:|---:|---:|---:|---|
| F0 모든parameter상주 |505.550286GB|0|160.578691|0|단순한비교기준·fast용량큼|
| **F1 matrix상주** |301.468426GB|204.081860GB|160.578462|0.004055|**우선검토**; lookup latency검증필요|
| F2 dense핀+16GiB route-cache |17.179869GB|492.859690GB|116.158375|44.424142|낮은fast용량대신큰backing weight공급필요|

F2의16GiB는 **사용가능data예산**이며nominal memory16GiB제품이아니다. dense11.2178GB와KV/RoPEstate를먼저핀하고남은공간의routed전체용량비를uniform hit분율로가정했다. 1M/batch1은약1.55% hit,miss4.442008704GB/token이다. 실제expert분포/cache/hit은미검증이다. miss는backing→engine으로직접bypass하여fast재적재write를세지않는다. insert/refill 정책이면추가fastwrite가필요하다.

F2 backing은routed288.778GB+lookup204.082GB이며dense는fast에만둔다. cache에있는routed부분은backing에도있어중복저장이생긴다. canonicalcheckpoint·boot복제는모든계층비교에서제외했다. batch>1표는상태용량/독립cold읽기증가만가정하고실제batch schedule을증명하지않는다. cache가dense+state도담지못하는행은`capacity_precondition_met=false`다.

F1에서capacity활용률80%로nominal을환산하면fast376.8355328GB,backing255.1023245GB다. F0는fast631.9378573GB다. 80%는가정이며margin이충분하다는증명이나구매규격이아니다. memory성능/용량등급별제품을선정하지않았다.

## 3. lookup granule·latency

원본Engram은weight256 B와scale8 B를별도table에서읽는다. 2개Engramsite×24rows=48rows,embedding은10240 B다. 4KiB base-aligned block fetching·zero block-cache hit가정에서source split은:

- Engram48×2×4096 + embedding3×4096 = **405504 B/token**.
- 10tps이면4.05504MB/s,99개의4KiB read/token에해당하는요청예산이다. 실제transaction·OScache·요청합침은미측정이다.
- values+scale를264B compact record로재배치하는제안은row stride264의page offset까지계산하면평균221184 B/token,최악405504 B/token이다. compact264B를항상한page로가정하거나page마다264B만할당한용량과page-aligned padded용량을혼동하지않는다.

지연식은두Engramsite를순차dependency로두고각site24rows의read를가정concurrency로처리하며embedding은별도다. latency200us/concurrency8/source split에서는13waves×200us= **2.6ms**다. 이는lookup서비스만의가정이며kernel순서·host/engine전달·compute와의실제overlap·hash/RNG는빠져있다. backing이해당latency와randomread를만족하는지는미검증이다. 4KiB backing응답을A의256B요청/반환단위로변환하는adapter·재조립/host buffer는미정이며기존512KiB검토범위에자동으로들어간다고가정하지않는다.

`lookup_io.csv`는256B/4KiB/64KiB granule의source split/packed record6행,`lookup_latency.csv`는latency0.2/2/20/200us·concurrency1/8/32의24행이다. 저장용량이낮은계층으로이동했다고latency를0으로두지않는다.

## 4. workload 검토 순서

아래는A/no inter-sequence weight reuse/효율80%·DMA200ns/256B의 **제안된필요조건**이다. 승인목표/실제성능이아니다.

| 검토 단계 | context /batch /per-seq tps | 논리GMAC/s | 결합link peak GB/s | DMA동시요청 |
|---|---|---:|---:|---:|
| P0 방법·주소·계층 조건 |4096 /1 /1|17.849647|19.846207|13|
| P1 capacity/index조건 |32768 /1 /1|18.344575|19.856477|13|
| P2 rate stress |32768 /1 /10|183.445750|198.564772|125|
| P3 long-context stress |1048576 /1 /10|287.464489|200.723364|126|

결합link는기존E44 named byte의환산이며F1 lookup block fetching을넣은fast/backing별조건은별도CSV열이다. 실제두링크를결합할지분리할지/arbitration/host소비는미정이다. 배치4/16의표도제공하되A single-active-token buffer map을batch지원으로확대해석하지않는다.

현재DDR시뮬레이션조건12.8B/cycle×120MHz=1.536GB/s만으로는P0의약15.877GB/token에대해메모리서비스만의상한이약0.097tps다. production전체모델이해당형식/주소/용량을지원한다는뜻도아니다. 현재플랫폼은component/합성주소재생용이고P0는차기가속기요구를작게검토하는순서다.

## 5. 비용의 비교 범위

실가격/환율/제품quote는조회·추정하지않았다. 용량단가비 `alpha = fast_price_per_GiB / backing_price_per_GiB`를1/4/16/64로두고:

`capacity_cost_index = (alpha × fast_named_bytes + backing_named_bytes) / (0.8 × GiB)`

로48개index행을만들었다. 이는무차원수이며금액이아니다. 1M/alpha16에서는F0≈9416.61,F1≈5852.87,F2≈893.76이다. F2가낮은index여도필요backing대역폭44.424GB/s·fabric/host/전력·controller비용이빠져있으므로TCO최저안으로순위를확정하면안된다.

F1은동일named총량에서fast와backing의용량배치만바꾸므로alpha1에서는F0와같고,alpha>1에서는capacity-onlyindex가낮아진다. 실제경제성이있으려면backing랜덤지연과연결·관리비용이절감분을잠식하지않아야한다. 소유자의실제예산·currency·제품등급이정해지기전금액/부품을확정하지않는다.

## 6. 판단·반증 조건과 다음 결정

- **유지:** A/512KiB검토범위·외부full-logits/hostsampling·main_hidden보존은소유자선택이다. 다시승인질문하지않는다.
- **권고:** F1과P0→P1→P2→P3 검토순서를우선자료로제시한다. 이계층/목표순서는아직소유자선택이아니다. 현재scope는신규RTL/실행계획승인이아니다.
- **반증:** lookup backing latency/요청변환이허용되지않으면F0 또는lookup cache를재검토한다. 실제routed hit이매우높거나backing weight fabric이충분하면F2가다시유리해질수있다. dense/LM저장형식/alias가바뀌어도용량/BW를재계산한다.

다음소유자결정은 **첫workload와최종제품목표의구분**, **F1계층경계**, **실제비용한도**다. 미선택인채로계산자료는제공하지만숫자목표나부품구매를대신확정하지않는다. GPU대조·신규RTL/P5/V-G6는계속보류다.

## 7. 재현·검증

```sh
python3 prof/check_deepseek_system_envelope.py --source-dir <이미_취득한_외부_source_root> > .scratch/deepseek_system_e45.out 2>&1
```

`prof/deepseek_system_envelope.py`/`check_deepseek_system_envelope.py`,CSV6종 inventory1/lookupIO6/latency24/targets216/cost48/milestones4와`deepseek_system_run.json` source/code/artifact지문,raw`docs/experiments/raw/deepseek_system_e45.out`을제공한다. capacity conservation·modular alignment·densepin·batch·효율·가격방향등소스변이 **12/12 검출**과stale제거확인. E45/V-DP16부분(결정자료/산술완료,실제비용·trace·배치·성능미검증).

새취득·설치·제품추천/가격주장·유료자원·upstream/GPU/RTL/quick실행없음. production소스동일/E31근거유지. E44까지의계산artifact는변경하지않았다.

E56 결정 갱신: 소유자가P0 **4K/batch1/1tps를 첫 mapping 검토 기준**으로선택했다. 위P0→P3표는필요조건계산이며P1이상·최종제품목표·F1계층/비용은미선택이다. [대표 타일 mapping](DEEPSEEK_P0_MATRIX_MAPPING.md)의software schedule은P0 달성 증거이아니다.
