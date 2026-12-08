# 요구사항 v0.2 분석 근거 — E44

**소유자 선택(2026-12-08):** A(group8/작은 tile/외부 Q·O·logits/host sampling)를 후속 설계 기준으로 채택했고 B(group16)를 대안으로 둔다. 현재 cold baseline에서는 weight 공급·내부 staging·DMA 동시성이 group8→16의 작은 외부 절감보다 우선이다. [의사결정 요약](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md)의 SRAM/대역폭은 가정이며 구현/성능 승인이 아니다.

## 1. 근거와 범위

고정 revision `314113f8a7dadb388215396ba5fbee2c610a04d6`의 승인 cache7개를 hash/config 대조하고 자체 stdlib 산술만 실행했다. source/model·GPU·RTL 실행, 새 취득·설치·유료 자원 사용은 없다. E29/E37 행렬/context, E42 named boundary, E43 lifetime map을 합성하되 과거 CSV는 그대로 보존한다.

source `ModelArgs`의 runtime 기본값은max_batch_size4/max_seq_len4096이다. 분석축의batch1/4/16·context4K~1M은 그 기본값을 실행했다고 주장하는 것이 아니라 **runtime limit를 명시적으로 바꾸는 가정**이다. batch>1의동작·local SRAM·weight 공유 schedule은검증하지 않았다.

## 2. 저장 형식과 실행 정밀도 보충

`Gate.forward`는 `linear(x.float(), self.weight.float())`를 호출한다. router 저장 BF16과실행입력/weight tensor FP32를구분한다. matrix MAC 합계16.129982464 GMAC/token은변하지않지만E43 router phase의 BF16 weight tile 외에 **FP32 변환 tile32768 B(M16/K512)**를예약했다. 실제GPU가FP32/TF32어떤명령을쓰는지는실행미검증이다.

원본식으로매토큰전체router weight를변환해materialize하면FP32임시 write/read는40층합계 **629145600 B/token**이다. primary가정은BF16원본을읽어on-chip tile로변환하므로이전체임시값을외부에추가하지않는다. 이fusion은미구현이며기존cold read에는router BF16 read가이미포함되어있다. `deepseek_v02_precision.csv`18행에storage와source tensor가정을분리했다.

출처는 cache의 `model.py:Gate.forward`·`RMSNorm`·`sample`·`precompute_freqs_cis`, `kernel.py:hc_split_sinkhorn`이다. 단순source수식/shape대조이며runtime명령·성능대조가아니다.

## 3. 남은 연산·배열 장부

`deepseek_v02_work.csv`는context별35개operator/unit항목을제공한다. exp·rsqrt·SILU·softplus·comparison을MAC와한단위로더하지않는다. `vector_rates.csv`는batch1·1/10/30tps의필요unit/s다. host sampler와양자화의backend 내부명령수는지정하지않는다.

| batch1 even decode의 예 | 작업량/token |
|---|---:|
| RMSNorm element / rsqrt |488960 /169|
| activation/cache quantized value /scale group |5689856 /177872|
| SwiGLU SILU |645120|
| HC Sinkhorn divide |51200|
| 원본 online attention exp /output divide |1600000 /1310720|
| candidate index fine TopK heap comparison budget(1M) |51052544 이하의제안예산|

TopK 비교예산은binary heap의`N×(2 ceil(log2K)+1)`,블록최대·선택id정렬은별도다. 원본torch TopK 알고리즘·동점·정렬순서·수치동등성은미검증이다. E36의FP32 두-pass attention 제안과원본online exp작업량은같다고가정하지않는다.

`nonlinear_io.csv`는RMSNorm/RoPE/SwiGLU의입출력경계와명시한비융합array read/write를분리한다. 예를들어RMSNorm은fused data경계1,955,840 B와FP32 cast/square/reduce/normalize/product/cast비융합named data19,559,076 B다. SwiGLU는fused3,870,720 B/비융합39,260,160 B다. 파라미터read·작은scalar작업은별도이며이두값을물리traffic상하한으로해석하지않는다. primary는해당임시값을내부에서fusion한다는가정으로외부에추가하지않았다.

작은norm/HCbase/sink/router bias/Engram qk parameter와RoPE row의명시한read **1256896 B/token**을조건부외부소계에보충했다. norm/Engram parameter BF16가정이며cachehit없음/연산별이상적재사용가정이다. 실제소형parameter/cache/모든비선형traffic을완전히검증한것은아니다.

## 4. RoPE·후처리 저장과 반환 계약

두서로다른RoPE table을complex64 `[configured_max_seq_len,32]`로보존하는가정은 `512×max_seq_len` B다. 분석에서max_seq_len=context로설정하므로1M이면 **536870912 B**다. 현재context가작아져도설정된최대길이가같으면table용량은줄지않는다. query/head간freq row이상적재사용은별도이며매head마다전체table을읽는것이아니다. online각도생성/테이블축소는선택하지않았다.

원본positive-temperature sampler는caller logits·scaled logits·probs·exponential noise의비융합공존가정에서 **2068480 B(약1.97 MiB)**다. temperature0이면argmax분기지만그것으로임의대체하지않는다. A/B는fullFP32logits를외부에보존하고sampling은host에둔다. RNG/softmax/출력동등성·host계산시간은미검증이다. C는logits보존만내부이며sampling장소/추가workspace가아직정해지지않았다.

37/38/39층main_hidden snapshot/concat은E43기본보존가정을유지한다. full logits가호출자에게반환되는계약도유지한다. host가logits를1회전부읽으면 **517120 B/token**과host latency가별도필요하며주요accelerator memory소계에자동합산하지않는다.

## 5. local memory·bank·port

E43에router FP32 tile32 KiB,HC post의3개FP32 HC channel tile합계24 KiB, DMA32 B descriptor와full-return data예약을더했다. 8/32/128개256 B요청을비교한다. 반환데이터전체를전용저장하는보수적가정으로backpressure/in-order/직접공급이이를줄일수있으며최소값으로강제하지않는다. 모든phase에DMA예약을두고기존controller26KiB와별도로셌다.

16KiB data granule과private query/AV각bank반올림후선택적9/8 code-bit상당량을계산했다. 이것은특정ECC/macro정책이나FPGA/ASIC면적선정이아니다. 128request안의A/B/C data336/400/720KiB, code-bit포함상당량378/450/810KiB다. A의384KiB fit표시만보고chip384KiB를확정하면안된다. 포함하지않은서비스·bank/ECC주변회로와interface여유때문에**512KiB를후속검토범위**로권고한다. 해당reserve가모든누락자원을충족한다는검증은없다.

matrix local 장부는raw weight ingress write/read,FP4→FP8또는router→FP32 expansion write/read, M16의activation재읽기, N512경계FP32partial checkpoint를합해 **50.544837632 GB/token**이다. FP32전체weight복사나값cache공유는가정하지않는다. checkpoint를engine에유지하거나broadcast구조를바꾸면traffic도달라진다. attention/비선형전체port traffic까지포함한값은아니다.

10tps는505.448 GB/s의named matrix local traffic이다. 단일port400MHz×32B/cycle=12.8GB/s와나누면 **40 aggregate port 상당량**이다. 이는평균서비스환산이며실제bank개수/동시read/write구조/peak혼잡을뜻하지않는다. cold matrix외부대역폭에더해이내부공급도검토해야한다.

## 6. DMA·성능 가정축

`ceil(useful_Bps×latency_ns/(10^9×burst_B))`로bandwidth-delay 동시요청수를계산한다. 현재AXI_CRED의line/beat수와동일시하지않는다. A/1M/batch1/10tps는유효160.57869136GB/s이므로200ns·256B에서126요청/32256B payload·4032B descriptor예산이다.

| 200ns/256B 가정 | payload 서비스 상한 | A/1M의 named DMA token/s 상한 |
|---|---:|---:|
|8requests|10.24GB/s|약0.64|
|32requests|40.96GB/s|약2.55|
|128requests|163.84GB/s|약10.20|

이는queue서비스만의산술상한이며latency분포·out-of-order/burst/backpressure/링크효율미검증이다. 500ns지연에서는128requests도약4.08tps에그친다.30tps·200ns예는377requests가필요하므로128고정안으로범용목표를보장하지않는다.

288개 ceiling행은link32/128/256/512GB/s·효율0.5/0.8·논리MAC64/256/1024GMAC/s·DMA128/256B/200ns를비교한다. `min(memory,logical_MAC,DMA)`는**명시한서비스만의상한**이며비선형·host·DAG지연이빠져있다. 논리MAC/s proxy는형식별동일처리율을가정하는계산축으로native mixed-precision 성능이나실측token/s가아니다. TopK upper work로실제bottleneck을확정하지않는다.

## 7. batch·reuse·cache·capacity 민감도

context4K/32K/128K/1M,per-sequence1/10/30tps,batch1/4/16를324 demand행으로분리했다. aggregate tps=B×per-sequence tps다. cache/hit의기본값은0이며다음배치weight reuse축은비교용이다.

- none: 모든sequence가cold weight를따로읽음.
- dense_only: dense/sharedweight만batch간한번읽고routed expert는서로다르다고가정.
- identical_experts: 선택expert도모두같아matrixweight를batch한번만읽는낙관가정.

MAC작업과KV용량은reuse와무관하게B배다. batch>1을동작시킬buffer map/배치schedule/weight union trace는미검증이므로대역폭이낮아져도batch실현가능으로표시하지않는다. 별도bytehit0/0.5/0.9표도counterfactual이며cache용량/실제routing으로입증한hit율이아니다.

batch1/1M packed global+window KV는935936000 B다. distinct parameter열거504077478928 B는과거의형식/비공유가정합계이며checkpoint크기나필수DRAM최소값이아니다. RoPE·일부작은parameter는보충표로분리했고실제alias·loader·원본weight bytes는미검증이다.

**반증·개선 조건:** `ParallelHead`주석은checkpoint BF16를runtime FP32로둔다고설명한다. 실제checkpoint가이를확인하고FP32연산전tile변환으로값을보존할수있다면LMweight BF16저장으로cold소계에서1.3238272GB/token을줄이는후보가생긴다. 가중치를취득·검사하지않았으므로현재기본값에적용하지않았다. cache/dense공유·TP·시스템경계가바뀌어도우선순위는재평가해야한다.

## 8. 검증·산출물·미완료

```sh
python3 prof/check_deepseek_requirements_v02.py --source-dir <이미_취득한_외부_source_root> > .scratch/deepseek_v02_e44.out 2>&1
```

producer/checker: `prof/deepseek_requirements_v02.py`/`check_deepseek_requirements_v02.py`. 결과는`prof/deepseek_v02_*.csv`14종및`deepseek_v02_run.json`이다. work140/precision18/nonlinearIO3/supplements4/resources18/demands324/ceilings288/DMA36/DMAceilings108/bank27/cache108/vectorRates420/candidates3/requirements12행이다.

sharedexpert/SwiGLU,router precision/cast/tile,granule/ECC,spill중복,batch/MAC확장,DMA,서비스min,FP4 expansion 소스변이 **12/12 검출** 및stale제거를확인했다. 모든R01~R12는draft/RTL미승인이다. source·code·artifact hash와raw`docs/experiments/raw/deepseek_v02_e44.out`, E44/V-DP15부분으로보관한다. runtime/수치·physical traffic·전체자원·성능·면적/전력은미검증이다. oldE37/E42/E43 artifact는그대로유지했다.

이번자율분석묶음은완료했고소유자가A와512KiB검토범위를선택했다. 다음은목표context/tps/batch와외부메모리·비용경계결정이며, 그전에도계산상필요조건을실제제품가능성으로승격하지않는다. GPU/신규RTL/P5/V-G6보류상태와production소스동일/E31회귀근거를유지한다.
