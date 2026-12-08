# 새 세션 인계 (2026-12-01 밤, PR #23까지 병합 후)

## 2026-12-06 방향 갱신: 차기 가속기 Profile

- **독립 데이터 이동 제어부 E48(12-08):** 기준219d865, `feature/deepseek-transfer-control`. 소유자가 PR43을 main bccf8c9에 병합했고 기준과 tree 동일함을 확인했다. 사용자가 R0 설명 후 go로 E47 R0-F standalone RTL 구현을 승인했다. [DEEPSEEK_TRANSFER_CONTROL.md](DEEPSEEK_TRANSFER_CONTROL.md), `acc/deepseek_r0/` RTL6+tb2, `prof/check_deepseek_transfer_control.py`/`deepseek_transfer_{acceptance.csv,run.json}`. 192B snapshot/region8·64bit guard/gather 전체 index 사전검사/256B·4KiB planner/CQ64B·fault·soft-reset quiesce ACK, command1/transaction1. ABI185+직접6=191×8 seed 통과·RTL 변이6종 검출·epoch wrap 거부·strict lint·source hash 동일, V-DP19부분. 인수22 control tested/4 actual DMA·AXI·pipeline·integration deferred. 응답 bytes/tag/epoch 오류 정지, successful prefix·CQ stall, old-write ACK 전 epoch/buffer 재사용 금지 확인. 실제 data 이동은 C++ mock backend가 수행하며 AXI/SoC/물리 drain·120MHz/면적·성능·수치 결과는 없음. MATRIX는 payload 검사 전 UNSUPPORTED, malformed header CQ tag는 raw snapshot값. hard reset에는 외부 bus isolation 필요, softreset은 token/cache rollback 아님. **신규 RTL 보류는 이번 R0-F에 한해 해제**, P5/V-G6·기존 SoC/GEMV/VFU/firmware 수정·R0-T/P/I·R1는 미승인/미착수. 다음은 실제 DMA/AXI backend의 포트·검증 범위 확정. A 유지, F1/P0 권고 상태. 새 다운로드/설치/유료 없음. raw `deepseek_transfer_e48.out`/`deepseek_transfer_quick_e48.out`. 기존 top quick50/50 OK·exit0·committed cycle delta0도 확인했다(새 RTL 통합 시험 아님). 실행 중 job 없음.

- **R0 범위검토 E47(12-08):** 기준2e38162, `profile/deepseek-r0-scope`. 원격main8363b77에PR41/42가소유자병합됐고기준과tree동일함을확인했다. 소유자go는R0 RTL범위검토로진행,새RTL미작성. [DEEPSEEK_R0_SCOPE.md](DEEPSEEK_R0_SCOPE.md), `prof/review_deepseek_r0_scope.py`/`deepseek_r0_{reuse,modules,acceptance}.csv`/`deepseek_r0_review_run.json`, raw`deepseek_r0_scope_e47.out`. facts12/module10/acceptance26(모두R0planned),기존read32seeds/write6seeds통과·기존RTLfault복사/매크로2종실패검출,source9개전후hash동일. ccachereadonly실패후disable하여재실행,build/log/PID는timestamp scratch. **권고R0-F=standalone192Bfront-end/64bitregion·segmentplanner/64BCQ·quiesce제어,abstractcopy/indexread/zero transport를mock으로연결,한transactionoutstanding**. 실제DMAdata/AXIbackend(R0-T),128pipeline(R0-P),SoC/MMIO/DM120MHz통합(R0-I),matrix(R1)는후속별도. 기존axi_rd주소32/RREADY1/CREDline48·axi_wrCPU32/singlebeat라drop-in불가. E46atomicreset은realdrain증명아니어서R0-F새quiesce agent필요. 다음은이구체범위의R0-F RTL구현채택/착수이며현재승인/구현전. A선택유지,F1/P0는권고미승인,GPU/P5/V-G6보류. 새취득/설치/유료/SoC/model/GPU/합성/quick없음(E31동일production),실행중job없음.

- **A 실행/DMA 명세 E46(12-08):** 기준4aa611b, `profile/deepseek-execution-contract`. 원격mainb363637이며PR41(E45)은미병합이라후속main대상PR에E45의존커밋도포함한다. 소유자go로한token실행명세·DMA/연산tile interface초안진행,RTL은미착수. [DEEPSEEK_EXECUTION_CONTRACT.md](DEEPSEEK_EXECUTION_CONTRACT.md)/[DEEPSEEK_COMMAND_ABI.md](DEEPSEEK_COMMAND_ABI.md), `prof/deepseek_execution_contract.py`/`deepseek_command_contract.py`/`check_deepseek_execution_contract.py`, CSV대표nodes473/resources487/matrixgroups18/context4, fullnodes2939는scratch재생성/hash기록. even matrix16129982464MAC/1470coarsejobs/2057376internaltile,192B descriptor matrixpayload282240Btoken(pertile395016192B)·CQ64B94080B. odd index.key3개감소. HCpre전달·indexkey→latentRoPE·cachepublish·source20candidate edge/route/tail검사. ABI192B littleendian/64B CQ,주소64bit·shared/private가상window480/32KiB,copy/gather/fence control model·scale/stride/range·stall/128credit·4KiBsplit·buserror/epoch검사,소스변이18/18·stale제거,V-DP17부분. MATRIX_JOB은모델에서미지원REJECTED(수치출력위조없음). reset은가상eventcancel이며실busquiesce/drain/토큰checkpoint복구미검증. A의norm/RoPE/packfusion·완전한tensor주소할당/ISA lowering미완;단순lowering은E44traffic을늘릴수있음. numericpolicy1은C후보ID이지모든pair원본golden아님. 다음은R0 standalonefront-end/DMA검토와R1matrix numericalgate/구현범위승인. A선택유지,F1/P0목표권고미승인. 새취득/설치/upstream/GPU/RTL/quick없음(E31동일production). raw`deepseek_execution_e46.out`,실행중job없음.

- **A 시스템결정자료/E45(12-08):** 기준3181d48, `profile/deepseek-system-envelope`. 소유자PR40 mainb363637병합·3181d48과tree동일확인. 소유자go에따라A는유지하고미정목표/계층/비용을결정자료로보완했다. [DEEPSEEK_SYSTEM_ENVELOPE.md](DEEPSEEK_SYSTEM_ENVELOPE.md), `prof/deepseek_system_envelope.py`/`check_deepseek_system_envelope.py`/`deepseek_system_*.csv`6종·run.json, raw`deepseek_system_e45.out`. inventory1/lookupIO6/latency24/target216/cost48/milestone4·변이12/12·stale제거통과,V-DP16부분. **F1(matrixfast·lookupbacking)과P0(4K/batch1/1tps)→P1(32K/1tps)→P2(32K/10tps)→P3(1M/10tps)는권고이며미승인목표**. 1M/B1 F0fast505.55GB,F1fast301.468GB+backing204.082GB;source-split4KiBlookup405504B/token→10tps4.055MB/s. F2static16GiB예는uniformroutedhit약1.55%로backing44.424GB/s요구. dense+state가들어가지않는batch행은preconditionfalse. cost는alpha1/4/16/64의무차원capacity-onlyindex로실가격/quote없음. A/512KiB·외부full-logits/hostsampling선택은유지. 다음owner결정은firstworkload/finaltarget구분·F1tier·비용한도. 신규RTL/P5/V-G6·GPU보류,download/install/upstream/유료/quick없음(E31동일production). 실행중job없음.

- **자율 분석 묶음/v0.2/E44(12-08):** 기준c15b530, `profile/deepseek-requirements-v02`. 소유자PR39 main648c715병합·c15b530과tree동일확인. 소유자가개입없이요구사항v0.2/후보비교까지진행하는안에go, 진행중 **우선안대로**로A를선택했다. **선택기준A=group8·M16/K512 weight1bank·queryAV한벌·Q/O/full-logits외부·hostsampling·main_hidden보존·combined512KiB검토범위**. DMA128×256B/200ns와1M10tps는비교가정으로지연/목표축따라재검토,구현/성능/RTL승인아님. [DEEPSEEK_ACCELERATOR_REQUIREMENTS.md](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md)현재v0.2, [상세분석](DEEPSEEK_REQUIREMENTS_V02_ANALYSIS.md), 기존v0.1은`DEEPSEEK_ACCELERATOR_REQUIREMENTS_V01.md`로보존. `prof/deepseek_requirements_v02.py`/`check_deepseek_requirements_v02.py`/`deepseek_v02_*.csv`14종·run.json, raw`deepseek_v02_e44.out`. 추가operator140/precision18/nonlinearIO3/supplements4/resources18/demands324/ceilings288/DMA36/DMAceilings108/bank27/cache108/vector420/candidates3/requirements12, 변이12/12·stale제거통과, V-DP15부분. router는BF16저장/FP32tensor실행이어서tile32KiB추가·원본式전체cast629145600B/token별도,HCpost tile24KiB·DMApayload/descriptor·16KiBgranule·선택9/8codebit추가. A data336KiB/codebit상당378KiB(B450/C810KiB),wholechip검증아님. A1Mbatch1/10tps예 peak200.7233642GB/s·logical287.46448896GMAC/s·256B200ns126동시요청;localmatrix50.544837632GB/token(10tps/400MHz32Bport상당40개). samplinghost2,068,480B비융합공존가정,RoPEtwo-table512MiB(maxseq1M가정). batch/reuse/cache는trace미검증조건축. 다음소유자미정사항은목표context/tps/batch·외부tier/비용;A출력배치는선택됐으므로재승인질문하지않는다. GPU대조연기·신규RTL/P5/V-G6보류. 새취득/설치/유료/upstream/GPU/RTL/quick없음(E31동일production). 실행중작업없음.

- **phase buffer map(E43,12-08):** 기준5ef6fd9, `profile/deepseek-buffer-map`. PR38이main5dea5dc에소유자병합됐고5ef6fd9와tree동일함을확인했다. [DEEPSEEK_BUFFER_MAP.md](DEEPSEEK_BUFFER_MAP.md), `prof/deepseek_buffer_map.py`/`check_deepseek_buffer_map.py`/`deepseek_buffer_{plans,slots,phases}.csv`/`deepseek_buffer_run.json`. 48안/40층923event, 상세6안slots366/phase최대156, 소스변이9/9·stale제거통과. raw`deepseek_buffers_e43.out`, V-DP14부분. smalltile16×512/1bank·queryAV한벌·auxmain_hidden보존에서 Q/O/logits외부안의고정주소combined group8=289984 B(283.1875KiB),g16=372224 B(363.5KiB). group8선택역할전용pool하한246368 B는256KiB아래지만현재고정주소안은초과;256불가능/가능확정아님. logits내부안g8/g16은669.0625/701.0625KiB로LM지배. E36shared와private query/AV예약을한벌/두벌role로구분,한벌interface미검증. 원본37/38/39층hidden snapshot3×D BF16과별도concat도보존축에포함하되sampling/output_ids/fullforward/MTP는검증하지않음. 새취득/설치/upstream/GPU/RTL/quick없음(E31동일production). GPU대조연기·신규RTL/P5/V-G6보류. 다음은목표context/token-s/batch와출력/시스템경계결정후외부memory조건으로연결. bank/port/DMA/후처리/수치계약미확정·전체chip peak아님. 실행중작업없음.

- **소유자 방향 수정/E42(12-08):** GPU대조의목적질문후, 요구량Profile의필수선행이아님을설명했고 소유자가activation/KVwrite/중간buffer 보완에go. **GPU대조·GPU확보/설치는RTL수치계약확정전으로연기**, 서버질문은현재Profile진행의blocker가아니다. 기준373e6f6, `profile/deepseek-memory-accounting`. 진행중소유자가PR35/36/37을main에병합했고현재원격main5eab1cb는373e6f6과tree동일함을확인했다. [DEEPSEEK_MEMORY_ACCOUNTING.md](DEEPSEEK_MEMORY_ACCOUNTING.md), `prof/deepseek_memory_accounting.py`/`check_deepseek_memory_accounting.py`/`deepseek_memory_*.csv`/`deepseek_memory_run.json`. matrix18/cache4/vector3/score8/capacity8/envelope24와소스변이11/11·stale제거확인, raw`deepseek_memory_e42.out`, V-DP13부분. packedg8·1M 조건부전송소계16.045609360~16.109554960 GB/token(배치가정별부분합·전체상하한아님), coldweight지배유지. even KVwrite BF1646080/packed22544 B, compressorcarry24KiB. fullQ/output/residual168KiB·LMinput+logits525KiB사례는전체chip peak가아님. 다음은phase별buffer map/내외부배치로R07/R11구체화. E37역사적수치CSV유지,새요구량근거는E42분리. sourcecache읽기/hash·자체산술만, 새취득/설치/upstream/GPU/RTL/quick없음(E31동일production). 신규RTL/P5/V-G6보류·목표미정. 실행중작업없음.

- **원본 backend 대조 준비(E41,12-08):** 기준e01c823, `profile/deepseek-backend-contract`. [DEEPSEEK_BACKEND_CONTRACT.md](DEEPSEEK_BACKEND_CONTRACT.md), `prof/deepseek_backend_contract.py`/`check_deepseek_backend_contract.py`/`deepseek_backend_preparation_run.json`. quant24/dot4/attention9(실제dim512) 고정37fixture를C/Python대조했고offline mirror·결함20종검출·stale제거통과. bundle약33.8MB는`.scratch/deepseek_backend_e41/bundle.json`(미추적·재생성), hash만보관. **GPU adapter는compile/runtime미검증, GPU결과없음**, V-DP12부분. raw`deepseek_backend_e41.out`/`deepseek_backend_gpu_probe.out`. RTX3060 12GiB SM86실측, torch/TileLang·기본nvcc없음. SM89 FP8 MMA필요조건은원본전체호환보장아님. 별도GPU서버여부async질문했고미응답기준으로새다운로드/설치/서버사용료/upstream실행없음. 다음은GPU환경확인·compile/runtime smoke. PR35/36미병합기준위main대상후속PR, 소유자병합. 신규RTL/P5/V-G6보류·목표미정, quick미실행(E31동일production). 실행중작업없음.

- **R02 독립 C 후보(E40,12-07):** `profile/deepseek-numeric-reference`, 기준51380fb(PR35 미병합 위). [DEEPSEEK_NUMERIC_REFERENCE.md](DEEPSEEK_NUMERIC_REFERENCE.md), `prof/deepseek_numeric_ref.c`/`check_deepseek_numeric_ref.py`/`deepseek_numeric_run.json`/`deepseek_numeric_results.csv`. 승인cache7개 hash/config 재대조, 새취득/설치/upstream실행없음. 각O0/O2 형식328792/packing256/quant52/dot4/attention15 통과, 변이9/9검출. attention C/Python BF16출력일치·den최대상대오차0, 자체C O0/O2 bit일치. **RNE/SAT·직렬FP32·hostexpf 후보이며GPU golden아님**, V-DP11부분. FP8×FP8 GEMM/실제trace 미포함. 다음gate는원본backend cast/packing/K32 reduction/attention exp 비교로환경·의존성·실행범위선정필요. 신규RTL/P5/V-G6보류, 목표미정, quick미실행(E31동일production근거). 원시`deepseek_numeric_e40.out`. 새PR은main대상으로PR35의존성을포함하며소유자병합. 실행중작업없음.

- **실제 source 정적대조(E39,12-07):** 사용자가고정7파일107164 B 다운로드/정적검사요청에go로승인했다. 저장소밖새`/tmp/deepseek-source-audit-*`에받았고로컬정확경로는`.scratch/deepseek_source_audit/source_directory.txt`다. 7개size/Git blob/SHA256·config31·AST정의일치. [DEEPSEEK_SOURCE_AUDIT.md](DEEPSEEK_SOURCE_AUDIT.md), `prof/deepseek_source_audit_result.json`/`deepseek_source_static_findings.json`/`deepseek_source_audit_run.json`, raw `deepseek_source_audit_e39.out`참고. V-DP10부분(정적완료,수치/runtime미검증), 기존PR35에후속반영한다. source본문은repo에넣지않음.
- **중요 수치경로 보충:** 원본Linear는FP8 activation×FP4/FP8 weight, FP4kernel은K32 scale누적이다. 원본attention은64행online/BF16 probability/sink이며E35 FP32OptionA두pass와다르다. E35/E36은실험경로근거로한정한다. AST변이5종·requirements산술변이5종검출, 숫자CSV3종동일; R01/R02/R03/R06표현을보충했다. mainembed/head별도생성·MTP공유를확인했지만전체alias/checkpoint/defaultdtype/runtime검증은아직이다.
- **승인 범위/다음:** 기존승인된7개파일의cache를사용한다. 가중치/패키지설치/upstream실행·추가파일·다른revision 취득승인으로확장하지않는다. 다음은R02 원본mixedprecision/online attention의독립oracle고정. 목표context/token-s/batch·시스템경계는여전히미정, 신규RTL/P5/V-G6보류. quick미실행(E31동일production근거), 실행중작업없음.

- **소스 검증 준비(E38,12-07):** PR #34는main`d937732`에병합됐다. 브랜치`profile/deepseek-source-audit`에서고정revision의source7개 HEAD(size/ETag/commit)·취득manifest·정적검사기·offline fixture를준비했다. [DEEPSEEK_SOURCE_AUDIT.md](DEEPSEEK_SOURCE_AUDIT.md), `prof/deepseek_source_manifest.json`, `prof/deepseek_source_preparation_run.json`, raw `deepseek_source_prep_e38.out`. config31/AST의자체fixture와오류9종·사전guard3종확인. **실제source본문다운로드/bytehash/config/AST검사없음**, R01완료아님. V-DP9부분.
- **E38 당시 승인대기(현재 E39 승인취득완료):** `AGENTS.md:21`에따라공식inference/config.json·model.py·kernel.py·engram.py·convert.py·README.md·requirements.txt7개총107164 B(약0.11MB)를저장소밖새빈/tmp폴더에받아정적검사하는승인을질문했다. 당시명시적승인전다운로드를보류했고후속E39에서7개범위승인후취득했다. 이전승인은openpyxl의존패키지뿐이다. weights/설치/upstream실행은범위밖이다.
- **목표 대기:** 초기context/token-s/batch와가속기내부/외부메모리포함시스템경계도질문했으며미정상태다. source정적검증은목표선택과독립이다. graph/alias/dtype의미/runtime shape와모델/RTL검증은별도남는다. 신규RTL·P5·V-G6보류. quick이번미실행(E31근거), 실행중작업없음.

- **요구사항 초안 완료(E37,12-07):** PR #33이main`eb87a91`에병합되어E34/E35/E36반영누락은해소됐다. 새브랜치`profile/deepseek-requirements`에서 [DEEPSEEK_ACCELERATOR_REQUIREMENTS.md](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md) v0.1과요구R01~R12(draft), envelope12/목표가정72/tile8을작성하고소스변이5/5를검출했다. `prof/deepseek_requirement_*.csv`/JSON, raw `deepseek_requirements_e37.out`. V-DP8부분(통합계산완료,시스템미검증).
- **현재 핵심 수치:** matrixcold15.729942528 GB/token. 1M packed g8 집계28.746448896 GMAC/token·16.045586816 GB/token; 비교용10token/s·효율0.8이면peak200.5698352 GB/s조건이다. 실제달성속도아님. parameter504.077GB는distinct열거합계이며DRAM최소값/체크포인트크기가아니다. 형식별MAC처리율·source hash·alias/tie·actualtrace·시스템목표는미확정.
- **다음 결정:** 소유자가우선context/token-s/batch및메모리계층/시스템경계를선택한뒤source/정밀도oracle와최소RTL범위를고정한다. R01~R12는착수승인이아니다. 신규RTL·P5·V-G6보류. 이번새다운로드·RTL/모델/보드/합성·quick실행없음(E31이전동일production근거), 실행중작업없음.

- **공급 비용 완료(E36, 12-07):** `profile/deepseek-supply-costs`(기준`0bf16c4`)에서 가상공급일정72닫힌식·비용176조합·E33기존관측11행·소스변이7/7 검출을 완료했다. [DEEPSEEK_SUPPLY_COST.md](DEEPSEEK_SUPPLY_COST.md), `prof/deepseek_supply_*.csv`/JSON, raw `deepseek_supply_e36.out`. V-DP7부분(계산완료,실제공급미검증). 신규RTL/모델/보드/합성실행없음.
- **병합 경로 주의:** 소유자가#30/#31/#32를병합했으나 #30만main, #31은`profile/deepseek-head-reuse`, #32는`profile/deepseek-attention-sizing`으로들어갔다. 확인한main`c84ef04`는E34/E35파일이없고4502901과tree동일하다. 이번후속PR은**main대상으로E34/E35/E36을함께반영**한다. 기존feature branch변경/삭제/강제push/직접병합안함. 아래PR상태는각단계당시의기록이다.
- **자원 갱신:** packed 원본tile ingress를포함하면 shared예약은group8단일120.94 KiB, group16이중213.38 KiB다. head공유를가정한engine전용query/AV저장은별도32/64 KiB이며칩전체면적/메모리가아니다. head별SRAM재읽기173342720 B/층과AVcarry10223616 B/층을분리했다. 모든cycle은가정일정이며실측성능아님.
- **E36 당시 후속(현재 E37 초안 완료):** attention 공급조건을기존expert/projection·indexer비용표와통합해차기가속기요구사항초안작성. 실제decode정확도·bank/engine면적·주파수·명령interface가없어후보확정은아직아니다. 신규RTL·P5·V-G6보류. quick이번미실행(E31이전동일production근거), 실행중작업없음.

- **C 수치 기준 완료(E35, 12-07):** PR #31은 아직 열려 있다(병합하지 않음). 기준 `8520ca1`의 `profile/deepseek-attention-contract`에서 독립 비분할/분할 C O2/O0 정상35/35 + E33 host9/9, 소스 변이9/9 검출, 잘못된입력10종 거부. 보관 E33 h4/s64 RTL dump1건도 입력·guard·output/SUM 일치했다(새 RTL 실행아님). [DEEPSEEK_ATTENTION_CONTRACT.md](DEEPSEEK_ATTENTION_CONTRACT.md), `prof/deepseek_attention_contract_results.csv`/`_run.json`, raw `deepseek_contract_e35.out` 참고. V-DP6 부분(host C완료,RTL미검증).
- **고정할 수치 순서:** 전체 global max, 원래 위치 modulo4 lane SUM 유지, 원래 행 순서 AV carry, 마지막1회 정규화. phase/cursor/max/lane4/AV512를 매chunk volatile byte snapshot으로 왕복하고 복원한 cursor에서 진행했다. host 합성FP32 기준이며 실제모델·저정밀도·128/256 KiB 배치·RTL 지원을 검증한 것은 아니다.
- **E35 당시 후속(현재 E36 계산 완료):** 이 수치 계약을 기준으로 gather/decode·SRAM checkpoint 공급률을 자원/지연 모델에 연결한다. 128 KiB/group8단일과256 KiB/group16이중 비교 유지. 신규 RTL·P5·V-G6 보류. quick이번미실행(E31 이전근거), 실행중인작업 없음.

- **후속 계산 완료(E34, 12-07):** PR #30은 아직 열려 있다(병합하지 않음). 기준 `4502901`에서 `profile/deepseek-attention-sizing` 후속 브랜치로 용량288조합·cycle 기본항486조합 및 소스 변이5종 검출을 완료했다. [DEEPSEEK_ATTENTION_SIZING.md](DEEPSEEK_ATTENTION_SIZING.md), `prof/deepseek_attention_*.csv`/JSON, raw `deepseek_sizing_e34.out`. V-DP5는 계산 검증만 완료하여 부분 상태다. 실제640행·64-head·저정밀도·carry/global softmax·overlap은 실행하지 않았다.
- **현재 후속 기준:** FP32 state를 유지하는640행의128 KiB/group8단일112.69 KiB와256 KiB/group16이중196.88 KiB를 비교 기준으로 둔다. 확정 설계가 아니다. E33 SRAM 계산에 global max/4-lane sum 상태20 B/head를 명시적으로 추가했다. 모든층640이 아니라38global+window와2window-only로 합산했다.
- **E34 당시 후속(현재 E35 host C완료):** 신규 RTL에 앞서 global softmax와 원래 순서 AV carry를 보존하는 독립 C 수치 기준 작성·검증. 512+128 독립 부분합 결합이 FP32를 바꾸는 반례7 vs0을 확인했다. 이후 gather/decode/SRAM 공급률을 붙여 자원 후보를 평가한다. 신규 RTL·P5·V-G6 보류 유지. quick 이번 미실행(E31 이전 근거 유지), 실행 중인 작업 없음.

- **후속 완료(E33):** PR #29 병합 후 `profile/deepseek-head-reuse`(기준 main `7a6e4e1`)에서 CPU AV 9/9 + 기존 GEMV AV 4/4, 펌웨어 변이 7/7 검출. QK→softmax2→AV→divide→DDR output/SUM을 host C와 bit-exact 비교했다. [DEEPSEEK_HEAD_REUSE_RESULTS.md](DEEPSEEK_HEAD_REUSE_RESULTS.md), `prof/deepseek_heads*_results.csv`/`*_run.json`, raw `deepseek_heads_e33.out`. 신규 RTL 없음. 이번 전체 quick은 미실행이며 E31의 동일 production 소스 50/50 근거 유지. 실행 중인 작업 없음.
- **범위 주의:** 실행은 선택64/65행·head최대16의 합성 FP32 component다. global512+SWA128 최대640행은 기존 VFU BUF512와 AV XBUF512 한계를 넘는다. SRAM 계산상 group16/640행은164.56 KiB, group8/640행은112.53 KiB이나 실제640행 linker/softmax/AV는 미검증. `prof/deepseek_heads_budget.py`/CSV의 계산과 실행을 구분한다.
- **E33 당시 후속(현재 E34 계산 완료):** 실제512/640행·64-head에 대해 dtype/group·gather 대역폭·softmax/AV 분할을 포함하는 자원/지연 계산. CPU AV만 둔 기존 비교로 경로 우열을 결정하지 않는다. 원본 trace·전체 모델·FP8/FP4·overlap은 아직 없으며 신규 RTL·P5·V-G6 보류 유지.
- **이전 완료(E32):** PR #28은 소유자가 병합했다. `profile/deepseek-128k`(기준 main `1308a4a`)에서 P2 DDR 2 MiB/SRAM 128 KiB의 분할 packing 24/24, 펌웨어 변이 4/4, legacy 호환 3/3 통과. [DEEPSEEK_128K_RESULTS.md](DEEPSEEK_128K_RESULTS.md), `prof/deepseek128_results.csv`, `prof/deepseek128_run.json` 참고. 실행 중인 작업은 없다. 신규 RTL·P5·V-G6는 보류한다.
- **E32 당시 후속 항목(현재 E33 완료):** 동일 KV의 query head 재사용과 128 KiB 내 query/score/누적값 저장·spill을 포함하는 시험. 단일 query CPU pack 결과만으로 다중 head의 경로를 결정하지 않는다. 현재 계측 기준은 16행·32 KiB이며 실사용 단일 query는 행별 GEMV가 더 빠르다. 이번 전체 quick은 재실행하지 않았고 E31의 50/50은 동일 RTL의 이전 근거로 유지한다.
- **후속 측정 완료(E30):** 기존 RTL에서 합성 타일/행 접근 54/54회 통과, 주소·N·sentinel 펌웨어 변이 3종 검출. [DEEPSEEK_TILE_RESULTS.md](DEEPSEEK_TILE_RESULTS.md), `prof/deepseek_tiles_results.csv`, `prof/deepseek_tiles_run.json` 참고. 기본 1 MiB SRAM의 component 시험이며 P2 128 KiB 전체 모델 배치가 아니다. 신규 RTL 없음.
- **회귀 완료(E31):** `./reproduce.sh quick`이 **50/50 OK, 종료 코드 0**, 기준 cycle delta +0. 측정한 RTL 기준은 `c08b219`이며 원시 출력은 `docs/experiments/raw/deepseek_quick_e31.out`이다. Profile simulator는 `.scratch/deepseek_rtl_20261206_210557/obj`에서 빌드하여 회귀의 기본 build 디렉터리와 격리했다. 실행 중인 작업은 없다.
- **최신 지시:** Profile 분석 우선. P5·V-G6 구현은 보류한다. 1차 정적 분석은 [DEEPSEEK_PROFILE_ANALYSIS.md](DEEPSEEK_PROFILE_ANALYSIS.md), 계산기·CSV는 `prof/deepseek_budget.py`, `prof/deepseek_matrix_inventory.csv`다(E29, V-DP1 부분).
- **정적 단계(E29)의 검증 범위:** 산술·경계 검사와 계산값 변이 3종 검출. 이 단계에서는 모델/RTL/보드 실행과 quick 회귀를 하지 않았다. reference의 BF16 KV·전체 index 계산·전체 KV concat을 packed/선별 계산 시나리오와 분리했다. 실제 trace·prefill·upstream source hash 교차확인은 남아 있다.
- **환경:** openpyxl·et-xmlfile 의존 패키지만 사용자 승인 후 저장소 밖 임시 venv에 설치했다. DeepSeek 소스·가중치는 다운로드하지 않고 웹 열람했다.
- 사용자와 정한 Profile 목적: DeepSeek-V4.1-Flash를 지원할 차기 가속기의 연산·메모리 요구량 산정.
- 기준점 `fc0c6a0`에 로컬 태그 `baseline-pre-deepseek-profile-20261206` 생성. 현재 스냅샷이며 태그 시점 회귀 재실행은 하지 않았다. 미추적 파일은 포함하지 않는다.
- 계획·정적 분석 브랜치 `profile/deepseek-v4.1-flash`의 PR #27은 소유자가 병합했다. 후속 측정 작업 브랜치는 `profile/deepseek-rtl-tiles`이며, 측정한 RTL 기준은 `c08b219`다. 사용자가 2026-12-06에 원격 보관을 승인했으며 후속 PR도 소유자가 병합한다.
- 범위와 순서는 [DEEPSEEK_PROFILE_PLAN.md](DEEPSEEK_PROFILE_PLAN.md) 참고. 정적 비용표 → trace/시험 설계 → 현재 플랫폼 재생 → 차기 구조 산정 순서다.
- 아래 P5·V-G6 등 기존 승인 대기 항목은 그대로 유지한다. 원본 모델 전체 실행이나 신규 RTL 착수로 해석하지 않는다.

새 세션은 이 파일, `docs/DDR_ARCH_PLAN.md`(끝의 "P5 사전 점검"), `docs/EXPERIMENT_LOG.md`(E17~E28), `docs/VERIFICATION_PLAN.md`, `docs/REPRODUCE_CHECKS.md`(9절: 두 구조 실행법, 10절: ISA 적합성 시험), `docs/LESSONS_LEARNED.md`(R15, R16)를 읽고 시작한다. 코드와 시험 상태는 기억에 의존하지 말고 `git log`, `git status`로 다시 확인한다.

## 작업 위치
- **저장소 상태(12-01 밤):** `main`에 PR #18~#23이 모두 병합되었다(#18 E13~E25 DDR 구조와 15M 정확도, #19 `reproduce.sh` DDR 단계, #20과 #22 인수인계, #21 V-F2와 V-P3와 `xlsx`, #23 V-R1 ISA 적합성). **열린 PR 없음. 원격 브랜치는 `main`뿐**(병합이 끝난 5개는 사용자 지시로 삭제함: `handover-1130`, `handover-1201`, `isa-v-r1`, `plan-v-f2-v-p3`, `verification-followup`; 필요하면 GitHub의 PR 페이지에서 Restore branch). 로컬에는 `main`과 `verification-followup`이 있고, `verification-followup`은 워크트리 `.claude/worktrees/g0-repro`가 쓰고 있다(추적하지 않는 빌드 산출물이 많음; 지우려면 워크트리 삭제 여부를 사용자에게 먼저 묻는다). 메인 체크아웃 `/home/hyojinkim/work/3_Company_PJT/CSO/Server/LLM/CV32E40P_Stories260K`는 `main`에 있고 수정이 없다. 푸시는 항상 새 브랜치로 하고 PR 병합은 소유자가 한다(저장소는 공개).
- **회귀 근거:** `reproduce.sh quick` 50/50은 PR #23 직전의 `isa-v-r1` 브랜치에서 확인했다(`sim.cpp`와 `build_sim.sh` 수정 후). 병합된 `main`에서 다시 돌리지는 않았다. 이후 변경은 문서뿐이다.
- **회귀:** 병합 전 `docs-two-flows` 브랜치에서 `./reproduce.sh quick`이 **50/50 OK**(기존 42 + DDR 8), 종료 코드 0, 이 PC에서 약 29분(시간이 가장 드는 곳은 G0 HOLD 회귀 약 16분, 시뮬레이터 빌드는 22초, DDR 단계 약 1분 반). 병합된 `main`에서는 다시 돌리지 않았다(파일 내용은 같음).
- 메인 체크아웃에 있던 옛 수정(`docs/PLAYBOOK.md` 형식 변환과 `gen/` 산출물)은 사용자가 수정한 것이 아님을 확인하고 되돌렸다. 백업은 임시 폴더라 없을 수 있다.
- 11-29에 원격의 잘못된 커밋 `e1f3f0e`(생성 파일 1.16 GB 포함)를 사용자 승인 후 `--force-with-lease`로 교체했다. 이후 `git add 디렉터리` 전체 추가는 하지 않는다(파일을 이름으로 추가하고 `git diff --cached --stat`으로 크기를 확인한다). `m15/.gitignore`가 `results/`, `results_k48/`, `*.f32`를 제외한다.
- Vivado 작업 폴더 `/mnt/e/fpga_work/`. Vivado는 호스트 메모리를 최대 약 13 GB 쓰므로 합성은 한 번에 하나만 돌린다. 장시간 합성 전에 PC 절전이 꺼져 있는지 사용자에게 확인한다(R16).
- `stories15M.bin`은 저장소 루트에 있다(추적 안 됨, 커밋 금지).

## 끝난 것 (측정, 시뮬레이션과 합성)
- 120 MHz DM 포함 빌드 통과(E17, WNS +0.752 ns). 133 MHz 통과, 143 MHz 미달 -0.049 ns(E21).
- DDR 구조 P1~P3(E19, E20): 260K의 가중치와 KV 캐시가 DDR에 있고 로짓과 KV가 비트 일치(컨텍스트 1, 128, 512), 120 MHz 합성 WNS +0.442 ns, xsim 일치.
- P4 정확도(E22, E23): 15M에서 int8 가중치 nll_delta +0.0008, argmax 0.995. Option A는 `OPTA_K`를 head_size 48 값으로 바꿔야 한다(260K 상수는 nll +0.77, R15). 도구 `m15/eval15.py`, `m15/make_opta15.py`.
- P5 로짓(E24, E25): `-DLOGITS_DDR`(청크 분류기, 로짓은 DDR 배열 `LOGB`, argmax는 같은 루프에서 누적)이 fp32와 int8 경로 모두 260K에서 비트 일치. 변이 시험은 실패로 검출. 사이클 +2.0 ~ +5.1 %. 시험 `P2_LOGITS=1 acc/tb_p2/run_p2.py 1 128 512`, `acc/tb_p2/run_p5_w8.py 1 128`.

- 검증 항목(12-01): V-F2 FPU 예외 플래그 3,896개 x 4개 구성 일치(E27), V-P3 AXI 버스트 스윕(E26: 이득은 `CRED`에서 나오고 `MAXB`는 무관, RTL 기본값 불변), V-R1 ISA 적합성 218/219(E28, `cebreak-01` 미해결). `reproduce.sh quick`은 50/50(기존 42 + DDR 8). 계획서 전체 66개: 통과 52, 부분 4, 미실행 8, 미정 1, 제외 1.

## 앞으로 할 일 (우선순위 순)

### 1. P5: 15M 펌웨어와 시뮬레이션
이번 세션 말미의 계산(코드를 읽고 산수한 것이며 실행하지 않았다):
- **DDR 용량:** fp32 임베딩 표 36,864,000 B가 가장 크다(`wcls`와 같은 행렬을 int8 CLS 9,216,000 B로 또 둔다). int8 층 가중치 5,971,968 B + scale 71,424 B, RMS 14,976 B, RoPE 49,152 B, KV(헤드 우선) 3,538,944 B, 로짓 128,000 B. 합계 55,982,464 B = **53.4 MiB**. E23의 "가중치 약 15 MB, 창 20 MiB"는 fp32 임베딩 표를 빼고 센 것이라 틀렸다. DDR 창은 64 MiB가 필요하다(`DDR_WIN`, `build_sim.sh`, `link_ddr.ld`, `fpga/prepare.py`의 창 크기 확인). 임베딩 조회를 int8로 바꾸면 줄지만 호스트 'q' 변형은 fp32 임베딩이라 수치가 달라진다(미평가).
- **칩 안 SRAM(128 KiB):** 스크래치 약 22.5 KiB(활성값, `att` 6 KiB, 로짓 청크, 제어 블록 포함). 260K는 스크래치 64 KiB + RoPE 16 KiB + CTRL 48 KiB다. 15M의 RoPE 표(48 KiB)를 SRAM에 두면 32 + 48 + 48 = 128 KiB로 여유가 없다. 권고: RoPE 표를 DDR에 두고 토큰마다 한 위치의 행(192 B)을 스크래치로 복사한다. 코드는 16 KiB 명령 메모리에 8,560 B라 여유가 있다(15M에서 늘어나는 양은 미확인).
- **가속기 버퍼 한계(하드웨어 제약, 코드를 읽은 것):** `gemv_acc`의 `XBUF`와 `YBUF`가 모두 512(`acc/gemv_acc.sv:53,54`)이고 칩 상위에서 덮어쓰지 않는다. N > XBUF 또는 D > YBUF이면 시작을 거부하고 STATUS bit1(err)를 세운다(`-DCHECK_ERR`로 펌웨어가 확인). 15M에서 걸리는 곳: W2의 N = hidden 768 > 512(합 순서를 유지해야 하므로 N을 쪼갤 수 없다 → **`XBUF`를 1024로 키우는 RTL 변경과 재합성이 필요**), W1과 W3의 D = 768 > 512(행이 서로 독립이라 펌웨어가 256행씩 나누면 됨, 또는 `YBUF` 1024). 그 밖에 attention의 N = pos+1 ≤ 256, VFU 길이, head_size 48의 W_STRIDE 정렬 제약(int8 모드는 16 B의 배수; dim 288과 hidden 768은 만족)은 확인하지 않았다.
- **펌웨어 일반화(`gen/firmware_gen.c`):** `Config` 튜플 (64,172,5,8,4,512,512), 절대 가중치 주소(0x20000 등), RMS 복사 개수 704, 어휘 루프, RoPE 인덱스 `pos*8`(head_size 8 전용), `sqrt(8)` 상수(비 Option A 경로 3곳), `OPTA_K`(`m15/opta15` 사용), `w8/w8_layout.h`와 `w8/quantize.py`의 260K 고정 주소(`quantize.py`는 구성값이 (64,172,5,8,4,512,512)임을 assert한다), `image.py`, KV 주입(`kv_<t>.bin` 형식). 구성값은 모델 파일 헤더에서 읽게 한다.
- **검증 기준:** 15M의 비트 일치 기준은 호스트 모델 `m15/ref15.c`(KV 주입 파일과 로짓 파일 생성 기능이 있다)이며 Option A와 int8까지 맞춘 호스트 변형(`m15/host_gen15.c`)이 필요하다. 시뮬레이션 시간이 길 수 있으므로 컨텍스트 1부터 시작하고, 쓰는 시험 코드는 변이로 검출 여부를 먼저 확인한다(R7 이후의 실천).
- 순서 제안: (a) SRAM과 DDR 배치 확정 → (b) `XBUF` 변경을 합성으로 먼저 확인(120 MHz 여유 +0.44 ns가 유지되는지) → (c) 펌웨어와 이미지 빌더 일반화(260K에서 먼저 같은 결과가 나오는지 회귀) → (d) 15M 컨텍스트 1 비트 일치 → (e) 긴 컨텍스트.

### 2. 미실행 계획 항목(`docs/VERIFICATION_PLAN.md`)
- ~~V-F2 FPU 예외 플래그 비교~~ **완료(12-01 병합, E27)**: 3,896개 벡터 x 4개 구성 플래그 일치, 변이 3종 검출. 한계: 기대값은 x86 SSE 기준(Spike/SoftFloat 비교 없음), RNE와 RTZ만.
- ~~V-P3 AXI 버스트~~ **완료(12-01 병합, E26)**: 이득은 MAXB가 아니라 `CRED`에서 나온다(CRED 48→96, EQ 64→128이면 DDR 지연 80에서 약 -12 %, 지연 40은 변화 없음). **RTL 기본값은 바꾸지 않았다.** 적용하려면 합성으로 120 MHz 타이밍과 자원을 먼저 확인하고(약 30분~1시간) 사용자 결정을 받는다.
- ~~V-R1 ISA 적합성~~ **부분 완료(PR #23, E28)**: riscv-arch-test 2.7.4의 I, M, C, F를 CPU 시뮬레이터에서 실행해 **218/219 통과**(I 37 + `PASS-PATCHED` 1, M 8, C 26, F 146). 시험 변이(add→sub 31개 단일 변이 전부 검출)로 시험의 민감도 확인. **남은 것:** `C/cebreak-01` 시간 초과(트랩 처리기 실행 중 멈춤, 코어 문제인지 시험 환경 문제인지 구분 못 함), 특권 동작(trap, 인터럽트, CSR, `privilege` 시험) 미실행, `jalr-01`은 소스 한 줄(`la x0,label`)을 고쳐서 통과. 시험 모음(1.2 GB)은 저장소에 없으며 `docs/REPRODUCE_CHECKS.md` 10절의 방법으로 내려받는다. 사용법: `MDIR=obj_isa MEMSZ=0x4000000 ./build_sim.sh` 후 `python3 isa_conf/run_isa.py <폴더> I M C F`(약 30초).
- V-S1 합성 후 넷리스트 시뮬레이션(막힘, 결정 D4).
- V-B0~B5 보드 항목(보드 없음). **V-G6 정수 레인(I2)** 은 계획서에 "별도 세션에서 진행하기로 결정"으로만 적혀 있고 그 세션의 진행 여부는 모른다. 아래 "V-G6 작업 목록" 참고.
- 위 항목 외에 이 PC에서 더 돌릴 검증은 없다. V-S1은 회사 Linux 서버가 필요하다(결정 D4: xsim 라이선스 인스턴스 한도 50,000 < 107,091, Verilator 변환 메모리 6.5 GB 이상 > 호스트 7.9 GB).
- `docs/VERIFICATION_PLAN.xlsx`는 12-01에 다시 만들어 최신이다(PR #23 반영 후 전체 66개: 통과 52, 부분 4, 미실행 8, 미정 1, 제외 1). 다시 만들려면 `openpyxl`이 필요하다(시스템 Python에는 없음: `python3 -m venv <dir>`, `<dir>/bin/pip install openpyxl`, `<dir>/bin/python docs/gen_verification_plan.py`).

### 2b. V-G6 작업 목록 (정수 레인, 새 하드웨어; 아직 시작하지 않음, 소요는 제 추정이며 이 일을 해 본 적은 없다)
근거: `w8/W8_I1.md`(지금은 가중치만 int8이고 활성값과 KV는 fp32; int8 x int8 MAC 레인과 활성값 양자화기는 "시작하지 않음", CPU 루프로 양자화하면 스텝당 약 50K 사이클 추정)와 계획서 V-G6("고정소수점 C 기준부터 새로 시작").
1. 수치 정의와 고정소수점 C 기준(토큰마다 최댓값으로 scale 계산, 반올림, 포화): 1~2일.
2. 260K와 15M에서 정확도 측정(D1 기준 nll_delta <= 0.01, argmax >= 0.97): 1~2일. **손실이 크면 여기서 멈춘다.**
3. RTL 설계(`gemv_acc` 옆 int8 MAC 레인, 활성값 양자화기, 레지스터 확장): 3~5일.
4. RTL 검증(MAC 전수 65,536가지, 누적 폭과 오버플로, 포화와 반올림, 기존 모드 회귀, 변이): 3~5일.
5. 펌웨어 통합과 호스트 모델 비트 일치(260K 컨텍스트 1/128/512): 2~3일.
6. 합성과 타이밍(120 MHz 여유 +0.44 ns 유지, 면적): 2~4일.
7. 15M 적용(P5 완료 후): P5에 따름.
합계 약 2~3주. 권고: 1~2단계(RTL 없이 호스트 C 모델, 약 2~4일)만 먼저 하고, 다른 세션이 이미 있는지 확인한 뒤 3단계 이후로 간다. 15M(P5)과는 독립이며 지금 막힌 일이 아니다. 뒤집히는 조건: 속도나 면적이 가장 급한 목표가 되거나 15M이 fp32 레인으로는 시간이나 자원에 안 맞는 것이 측정으로 확인될 때.

### 3. 사용자 결정 대기
- **D1 int8 합격 기준: 11-29 사용자가 확정함** (nll_delta ≤ 0.01 nats/토큰, argmax 일치 ≥ 0.97; 15M 측정값 +0.0008과 0.995로 약 10배 여유). 하드웨어와 소프트웨어의 비트 일치는 별개의 기준이며 D1은 int8 양자화가 모델 품질을 얼마나 해치는지만 정한다. 남은 것: 토크나이저와 실제 말뭉치가 생기면 같은 수치를 한 번 더 측정한다. 반증 조건: 실제 말뭉치에서 nll_delta가 0.01을 넘으면 per-row scale 대신 더 세밀한 양자화(그룹 scale)를 검토.
- D2(15M 범위), D5(보드, 현재 없음), D6(커버리지와 형식 검증 도입 여부).
- 선택: 143 MHz 재시도(탐색용), PC 절전 설정.
- 허락 필요: `p5-15m` 브랜치로 P5 시작(지시 전까지 만들지 않음), 로컬 워크트리 `g0-repro` 삭제, V-G6 1~2단계 시작과 다른 세션 확인, V-P3의 `CRED` 96/`EQ` 128 합성(보드의 실제 DDR 지연을 모르는 지금은 우선순위 낮음: 지연 80은 120 MHz에서 약 670 ns라 실제 보드는 40 안팎일 수 있음, 추정), 메인 체크아웃 `verilator_build_*.log` 정리(추적 안 됨).

### 4. P6 보드
보드 없음. JTAG은 PS EMIO GPIO로 구동하는 것으로 결정(D8)했으나 구현과 OpenOCD 접속은 하지 않았다. `fpga/cv32e40p_clock_gate_fpga.sv`는 통과형이라 BUFGCE가 없다. 칩 최종형에는 BUFG와 BSCANE2가 없어야 한다는 것이 사용자 원칙이다(DM 필수, ILA는 기본 꺼진 디버그 빌드).

## 확인하지 못한 것 (완료로 보지 말 것)
- 15M은 RISC-V나 RTL에서 한 번도 실행하지 않았다. 15M 정확도는 호스트 소프트웨어 모델 결과다.
- E24와 E25의 15M 비용(어휘 32000에서 토큰당 약 52만 사이클)은 외삽이다.
- 합성 결과(120, 133 MHz)는 OOC 합성이며 보드가 없다. 시뮬레이션의 클럭 게이트는 통과형이다.
- `acc/tb_kvddr/test_kv.c`와 `run_test.py`(P0)는 E18에서 실행되었으나, 이전 인계에 있던 "빌드 오류" 항목은 이후 해소되었다.
- ISA 적합성(E28)은 CPU 단독 최상위에서 I, M, C, F만 봤고 특권 동작(trap, 인터럽트, CSR)과 `cebreak-01`은 미확인이다. 참조 서명은 riscv-arch-test 2.7.4(2022)의 값이다.
- vfu_exp2 RTL의 전수 검증은 [-8, -0.5] 범위만 했다. 15M의 softmax 인자 범위는 미확인.

## 주의 (이 프로젝트에서 겪은 것)
- 두 구조(칩 안 RAM / DDR 중심)를 돌리는 법과 `reproduce.sh`의 DDR 단계: `docs/REPRODUCE_CHECKS.md` 9절. `reproduce.sh quick`은 이 PC에서 약 27분.
- `pkill -f 이름`, `ps | grep 이름`은 자기 쉘 명령에 걸려 쉘을 종료시킨다(종료 코드 144). PID로 종료한다(R16).
- 감시 스크립트는 시도마다 이전 출력 파일을 지운다(`run_syn_retry2.sh`). 시험대의 핸드셰이크는 구동 후 지연해서 읽는다(R16).
- 모델마다 달라지는 값은 합쳐 두지 않는다(R15). 새 모델에서는 합친 상수, 하드코드 구성값, 절대 주소, 표 크기를 목록으로 만든다.
- 새 시험 결과는 `docs/gen_verification_plan.py`의 행과 `docs/experiments/experiment_log_data.py`의 항목을 함께 갱신하고, `docs/experiments/archive_raw.py`를 실행한 뒤 시험과 같은 커밋에 넣는다.
- 사용자는 한국어로 소통하고, 30년차 SoC 엔지니어다. 결론과 권고를 먼저, 사실과 추정을 구분, 완료/미완료/미검증을 나눠 보고한다. 승인이 필요 없는 위험 없는 단계는 묻지 않고 진행하고 보고한다. 되돌리기 어려운 일(강제 푸시, 삭제, 외부 공개)은 먼저 확인한다.
