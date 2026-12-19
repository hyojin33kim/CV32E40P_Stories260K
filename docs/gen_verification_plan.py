#!/usr/bin/env python3
"""Generates docs/VERIFICATION_PLAN.md and docs/VERIFICATION_PLAN.xlsx from ONE data table (ROWS below), so the two never disagree.
Edit ROWS / DECISIONS / GATES here, then run:  python3 docs/gen_verification_plan.py   (the .xlsx needs openpyxl; the .md is always written).
Status vocabulary: 통과 / 부분 / 미실행 / 미정 / 제외.  Evidence text quotes numbers recorded in the repo docs or measured in the 11-22..11-23 sessions;
an item marked 통과 means it passed in SIMULATION or a synthesis report, never on a board (nothing has run on a board)."""
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
sys.path.insert(0, str(D / 'experiments'))
import experiment_log_data as XL   # experiment records (docs/EXPERIMENT_LOG.md and the xlsx sheets 실험 기록, 판단 이력)
STATUS = ['통과', '부분', '미실행', '미정', '제외']
COLS = ['ID', '단계', '분류', '점검 항목', '방법 / 자극(stimulus)', '합격 기준', '실행 위치', '상태', '근거 (기록된 수치)', '비고']

# (id, level, area, item, method, criterion, where, status, evidence, note)
ROWS = [
 ('V-DP49', 'L0 도구 점검', 'Profile SRAM 선택 역할', 'E43 수명에서 현행 E80/weight 역할 분리·선택 용량 재산정', '독립 live-pair overlap·단위·span·소스변이', '62역할/446960B·용량8안·handoff40안·변이10종·overlap거부', 'prof/check_deepseek_sram_foundation.py; docs/DEEPSEEK_SRAM_FOUNDATION.md', '부분', 'E81 attention72576B·weight33024B,중복/단위guard. h100us/B89.6GBs가정 named18469360B;실h unknown/source6hash', '선택 장부이며 실제model schedule/전체chip peak/제품SRAM용량/macro/ECC/처리율 미확정'),
 ('V-DP50', 'L2 통합', 'DeepSeek generic SRAM', '5-bank native SRAM·기존AXI bridge 실제연결·정지/응답보류', 'strict lint·native latency1/3/8×4seed·AXI latency1/3×4seed·RTL변이', 'native12×836거래·AXI8×116read·functional변이4종 검출', 'acc/deepseek_mem/tb/run.py; docs/DEEPSEEK_SRAM_FOUNDATION.md', '부분', 'E82 byteenable·scaleguard·heldresponse·parallelbanks·reset내용보존·burst16/SIZE0..4·DECERR/SLVERR·STOP. source7hash·기존productionquick50/50 OK exit0 delta0', 'generic array/동일clock·macro/ECC/CDC/R0전체frontend/R1/CPU/합성/timing/보드/전체모델 미검증. preliminary lint failure는변이검출제외'),
 # ---- L0 tool check
 ('V-T1', 'L0 도구 점검', '도구', 'xsim 신뢰도 점검(FPU)', '3,896 벡터(정상 범위 + SUB/F2I/비교 + 경계값, numpy IEEE와 RISC-V 규칙 기준)를 FPU RTL과 합성 네트리스트에 입력', '3,896/3,896 일치', 'fpga/xsim/run_fpu_test.sh, run_fpu_verilator.sh', '통과',
  '우회 패치 후 xsim RTL 3896/3896, 네트리스트 3896/3896, Verilator RTL 3896/3896 (11-22의 1,402개 벡터는 패치 전 671/1402)', 'xsim 결과를 믿기 전에 매번 먼저 실행(LESSONS_LEARNED C단계)'),
 ('V-T2', 'L0 도구 점검', '도구', '시뮬레이션 환경 빌드', 'CPU, CPU 프로파일러, SoC 시뮬레이터 빌드', '빌드 성공', 'reproduce.sh 첫 단계', '통과',
  'reproduce.sh quick 42/42', 'Ubuntu 24.04, verilator 5.038, riscv64 gcc + picolibc'),
 ('V-T3', 'L0 도구 점검', '도구', '시험이 틀림을 잡는지(변이 시험)', '기대값 또는 RTL을 일부러 훼손한 뒤 단위 시험 실행', '불일치가 검출됨', 'w8/test_w8_gemv.c, w8/run_test_w8.py', '통과',
  '불일치 1,019건 검출', '새 단위 시험을 추가할 때마다 반복'),
 # ---- profiling accounting (not model/RTL validation)
 ('V-DP59', 'L2 통합', 'E86 shell에 실제 FP4 decoder 연결(권한은 외부 구동)', 'DDR의 FP4 tile을 R0 DMA로 SRAM에 적재하고 shell 안의 r0_fp4_decoder가 같은 shared store로 제자리 E4M3 변환한 뒤 DMA로 DDR에 되돌려도 독립 산술 oracle과 bit 일치', 'real DDR5 모델+R0 DMA+shared store+r0_fp4_decoder, K=32/96/512 decode 5회·거부 5종·decode 중 soft reset 1회, seed 1, 변이9, 기존 E86~E89 재실행', 'SRAM/DDR 전 바이트 oracle 일치(호스트 AXI 읽기+직접 peek)·decoder 읽기2432/쓰기4864 정확·거부 시 SRAM 불변·변이 9/9 검출·E86 DMA 변이8/8·E87 5/9·E88 4/8(기준과 동일)·E89 12통과/변이14', 'acc/deepseek_mem/r0_ddr_sram_subsystem.sv; prof/deepseek_ddr5_decode.cpp; prof/deepseek_ddr5_run.py --decode; docs/experiments/raw/deepseek_decode_e91.out', '부분', '기준 통과·변이 9/9 검출(gen·allow·bank·write·dec_forward·dec_sign·dec_scale·dec_generation·dec_error). 시험 가정 정정 2건: decode 중 soft reset은 store stop ACK를 기다리지 않고 decoder가 4사이클 뒤 스스로 정지(ACK 필수 가정은 틀림), bank 변이는 읽기·쓰기 동시 치환이 등가 변이라 쓰기 쪽만 바꿔 검출', 'lease 없음(권한·generation 전환 순서는 시험이 소유)·shell soft reset은 decoder 정지를 기다리지 않음(reset 후 4사이클 동작, 보장 아님)·halted 변이는 검출 시나리오 없어 제외·seed 1개·decoder는 consumer와 동시 사용 안 함·산술(consumer)·합성/timing/FPGA/전체모델 미검증. production불변·새quick없음'),
 ('V-DP58', 'L2 통합', 'E86 shell에 shared store 연결(DMA 단독)', 'E86 shell의 native_weight_store를 native_weight_store_shared로 교체하고 DMA를 유일한 활성 client로 두어도 E86-E88 동작이 불변', 'E86 DMA 4seed·E87 CPU/FW 4seed·E88 warm reset 4seed×14case+실RTL변이4·E89 shared-store 스위트 재실행(12실행·변이14)', 'burst 승인 후 permit 철회 시 승인된 burst 완료(256B)·E86 기존 기대값 불변·E87/E88 통과·E89 통과', 'acc/deepseek_mem/r0_ddr_sram_subsystem.sv; acc/deepseek_mem/native_weight_store_shared.sv; prof/deepseek_ddr5_run.py --dma; docs/experiments/raw/deepseek_shell_shared_e90.out', '부분', '1차(arbiter가 word마다 permit검사)는 E86 DMA 4seed 전부 실패(CQ status=2 bytes=0, 기대2/256). dma_allow=dma_permit_i||!bridge_quiet로 수정 후 E86 DMA 4seed(CQ1084·byte2383872·ERROR/WARN0)·E87 CPU 4seed·E88 4seed(56case·warm reset52·byte71456·ACK2848)+변이4/4 검출·E89 스위트 exit0(변이14/14). 원인확인: allow=1 강제 시 통과', 'decoder/consumer는 shell에서 비활성 tie(실제 연결 아님)·lease 미연결·E86 DMA/E87 CPU 변이시험은 이번에 재실행 안 함(--mutations 미사용)·넘김 안전성은 lease/controller의 quiet 조건을 코드로 읽은 것이며 시험으로 미확인·DDR→DMA→SRAM→decoder→consumer 경로/합성/timing/FPGA/전체모델 미검증. production불변·새quick없음'),
 ('V-DP57', 'L2 통합', 'SRAM 공유 arbiter+실제decoder', 'DMA bridge·decoder·consumer client가 한 SRAM native port를 소유권 arbiter로 공유', '실FP4 decoder+실AXI bridge+실arbiter+실SRAM latency1/3/8×4seed·독립E4M3 oracle·RTL변이14', 'decoder in-place확장 byte일치·scale bank불변·generation/permit오류시무기록·STOP ACK전 decoder halted+arbiter quiet·consumer읽기전용', 'acc/deepseek_mem/tb_shared/run.sh; docs/DEEPSEEK_DATAPATH_INTEGRATION_CONTRACT.md', '부분', '12실행 전부 통과(실행당decode6·K=32/64/96/512·AXI약381burst·consumer260접근·STOP4회)·strict/SYNTHESIS lint경고0·변이14/14검출(SHARED4+CTRL4+DEC6). 미검출2종(CTRL_NATIVE_FAULT,DEC_STOP_VALID)은실적제외', 'E86 shell(r0_ddr_sram_subsystem)에는아직미연결(신규native_weight_store_shared, 기존store/E86-E88불변). consumer는TB구동·실r1_consumer/산술/결과저장/lease통합/DDR→SRAM DMA결합/warm reset합의/합성/timing/FPGA/전체모델미검증. production불변·새quick없음'),
 ('V-DP56', 'L2 통합', 'DM/global warm reset', 'CPU bridge와R0 drain·epoch·flush·reboot', '실DDR5/CPU/FW 4seed×14case·독립byteprefix·RTL변이4·unit90·CPU회귀', 'ACK전전체quiet·oldCQ/IRQ제거·epoch+1·acceptedwrite완료·변이검출', 'prof/deepseek_ddr5_reset_run.py --mutations; docs/DEEPSEEK_WARM_RESET_VALIDATION.md', '부분', '4seed×14case=56실행·warmreset52회·저장byte71456비교·ACKproperty2848회·모델ERROR/WARN0·제어부unit90조건·실RTL변이4/4+unit조기flush변이검출·E87CPU4seed회귀통과', '동기warmreset/한정subsystem. cold비행중reset·물리격리/clockloss/실training/lease·연산·ASICPHY/CDC/STA/FPGA/전체모델미검증. unitfaulthold는실fault복구아님. production불변/E82quick과거근거'),
 ('V-DP55', 'L2 통합', 'CPU/DM/FW DDR5 제어', '실제 CPU boot·CSR/descriptor·CQ/IRQ·error/reset 후 재실행', '4seed admission stall·실제JTAG halt/DPC/resume·byteoracle·RTL변이5', 'FW서명·CQ/IRQ각4·epoch2·독립byte일치·변이검출', 'prof/deepseek_ddr5_cpu_run.py --mutations; docs/DEEPSEEK_CPU_CONTROL_VALIDATION.md', '부분', '4seed CQ/IRQ각4(총16)·실제DECERR각1/reset각1·독립DRAM257byte각비교·SRAMword각1·ERROR/WARN0·JTAGhalt/DPC/resume각1·변이5/5검출', 'A4 한정 smoke. CPUalignedLW/SW·단일staging. ready/permit하네스·실training/비행중ndmreset/globalreset복구/연산·wholechip/ASICPHY/CDC/STA/FPGA 미검증. production불변/E82quick과거근거'),
 ('V-DP54', 'L2 통합', 'R0 DMA/DDR5/SRAM', '실제 descriptor/CQ/epoch DMA와 DDR5 및 SRAM 저장체 연결', '4seed·COPY/GATHER/ZERO/FENCE·오류/prefix/resetdrain·실제host대기·RTL변이8', '독립byte 일치·CQhold·drain·오류전파·변이검출', 'prof/deepseek_ddr5_run.py --dma --mutations; docs/DEEPSEEK_DDR5_DMA_VALIDATION.md', '부분', 'E86 CQ1084건(의도오류20)·byte2383872비교·ERROR/WARN0·reset28·실host대기재개1084회·변이8/8·strict/define lint0·AXI4seed회귀', '한정A3 memory subsystem. CPU/DM/boot/CSR/IRQ/FW·실consumer/lease·training/ASICPHY/물리isolation/합성/STA/FPGA/chip미검증. production불변·E82 quick과거근거'),
 ('V-DP53', 'L2 통합', 'DDR5 AXI128/주소64', '실제guard→AXI FIFO4/native128/64→DDR5 controller/model·주소/byte/burst/stall', '4seed·독립byte/model oracle·범위/overflow/alias·held B/R·RTL변이6', 'bit-exact·DECERR/SLVERR·invalid downstream0·credit<=4·hold·변이검출', 'prof/deepseek_ddr5_run.py --axi --mutations; docs/DEEPSEEK_DDR5_AXI_VALIDATION.md', '부분', 'E85 write528/read520거래·negative124포함·모델byte580560비교·ERROR/WARN0. backendWstall8176..10353·Rpeak4. 변이6실response/property실패검출·guard strict/SYNTHESISlint·native4seed 회귀통과', '한정INCR1..16/SIZE0..4·ID4·자연정렬·global1burst·4GiB부터128MiB. 실제DMA/SRAM/CPU/FW·fulltraining·ASICPHY/합성/STA/FPGA/chip미검증·production불변/E82quick과거근거'),
 ('V-DP52', 'L1 단위', 'DDR5 native64 기능', 'simulation PHY 정렬/reset/mask 보정과 실제 controller/model 저장·반환', '4seed·32bank/row/last-valid·mask12·모델직접byte oracle·RTL변이4', 'read/write/모델저장값 일치·ERROR/WARN0·기능변이 검출', 'prof/deepseek_ddr5_run.py --mutations; docs/DEEPSEEK_DDR5_NATIVE_VALIDATION.md', '부분', 'E84 4seed 각131주소/1703write/1703read/1703모델check·REF101·불일치0·ERROR/WARN0. 변이4 수치3406/1703/2882/2882불일치 exit1. source7+자체5hash', 'native 범위통과·원본ctrl/DRAM불변,simulation-only PHY deskew/DMFIFO re/mask폭보정. AXI128/주소64guard/nativeRbackpressure/실training/chip/ASICPHY/합성/FPGA 미검증. production불변/E82 quick근거유지'),
 ('V-DP51', 'L1 단위', 'DDR5 controller/model bring-up', '고정 소스 취득·격리 설치·실제 controller/SimPHY/DRAM model 실행', '100MB cap·archive/wheel SHA256·offline pip check·Verilator·독립 readback', 'read/write bit-exact·model ERROR/WARN 없음·semantic mutation 검출', 'prof/deepseek_ddr5_run.py; docs/DEEPSEEK_DDR5_BRINGUP.md', '부분', 'E83 취득12081477B·3revision/12wheel·15digest·설치/생성/빌드 성공. smoke exit1:16/16 최상위byte 불일치·tINIT2 ERROR1. 기능 인수 미통과', 'accelerated init·native64·128MiB fixture. 원인 분리 중·mutation 증명 없음·byte mask/AXI128/CPU/FW/chip/JEDEC timing/ASIC PHY/FPGA 미검증. production 불변/E82 quick 근거 유지'),
 ('V-DP48', 'L1 단위', 'DeepSeek attention RTL 후보', 'per-head latentKV QK·online64 softmax·BF16 probability·AV·sink/divide', 'fdlibm C O0/O2·host/Python독립비교·실제RTL4stall seeds·RTL변이', '21head/1233BF16·4seed84head·stop9/invalid10/fault3·변이9검출', 'acc/deepseek_attention/tb/run.sh; docs/DEEPSEEK_DENSE_ATTENTION_RTL.md', '부분', 'E80 dim512/localKV640·empty/mask/dupe/tileboundary·sourcehashJSON. 선택BF16 host/Python차이0, FP32den host상대차max1.0084e-7·새허용오차승인아님', 'fdlibm/직렬CPU후보·R02/GPU/전체모델/멀티head dispatch/globalKV주소lowering/실SRAM/DDR/SoC/합성/timing/tps미검증. vector native응답은실DDRBW아님. productionquick50/50 별도'),
 ('V-DP47', 'L1 단위', 'DeepSeek dense multi-format RTL 후보', 'FP8 shared32x32scale·BF16matrix·FP32/BF16router 및 R0연결', '기존C O0/O2·Fraction·77tile4seed native/R0연결·RTL변이', '65matrix/77tile/275rowtile·native308/R0joint308·변이11검출', 'acc/deepseek_r1/tb_dense/run.sh; docs/DEEPSEEK_DENSE_ATTENTION_RTL.md', '부분', 'E79 fullN scale stride·row32block·BF16bank512page·routerFP32보존·K512partial/lineage·snapshot·hold/stop/epoch2·header축소전guard 검증. productionquick50/50 OK exit0 delta0', 'scalarCPU후보이며R02/GPU/최종정책/전체모델/SoC/실SRAM/DDR/CDC/합성/timing/tps미검증. MATRIX_JOB ABI/activationquantizer/DMA 미구현. 기존FP4/production불변'),
 ('V-DP46', 'L1 단위', 'DeepSeek 산술 RTL 후보', 'FP8×expanded-FP4 K32 FP32 MUL/ADD·두scale·partial·최종BF16 RNE', 'C O0/O2·독립Fraction·실제RTL/loader연결·stall4seed·semantic RTL변이', '단독279/4234행·product4064·stop48/invalid8·joint128/tile128·변이9검출', 'acc/deepseek_r1/tb_math/run.sh; docs/DEEPSEEK_MATRIX_ARITHMETIC_RTL.md', '부분', 'E78 실제FPnew FP32 unit공유·FMA없음·scale0subnormal/overflow/underflow·K512checkpoint·hold/stop/fault검증·source42hash·productionquick50/50 OK exit0 delta0', 'E72 CPU후보의RTL화이며R02/원본GPU/정책채택/전체모델/다른matrix·attention/물리SRAM/DDR/SoC/합성/timing/성능은미검증. NaN분류만일치·payload제외. productionquick별도·새top통합아님'),
 ('V-DP45', 'L0 도구 점검', 'ZCU104 공유DDR 논리 mailbox 준비', 'PS privateDDR→RV32→STOP/drain/invalidate·HWH/ABI 구분', '실제DDR1 RTL+simDDR·u32oracle/guard·FW변이·offlinehost/HWH gate', 'RTL18/word17112/check234005·E51drain414·FW변이5/host15·결과오류7/host변이5·SIGTERMfault', 'acc/tb_zcu_mailbox/run.sh; docs/ZCU104_SHARED_DDR_VALIDATION.md', '부분', 'E77 source16 hash·kit생성·로컬온칩HWH거부. CPUread는accburstCSR미계수·초기시험오류수정', '실보드미실행/endpoint·DDR1bit/hwh미확보·WindowsRAM약1.56GiB로빌드미착수. 실제PHY/SI/h/모델tps미검증·production불변·quick재실행없음'),
 ('V-DP44', 'L0 도구 점검', 'Profile DDRC/PHY 지원조건·지연요구', '공개기능/실제twoPHY지원 구분·구간별unknown·역산h 요구값', 'source4 조사·질문9·6구간worksheet·E75forward교차/invalid/semantic변이', 'invalid15·변이9 검출·h예산216행·source3hash', 'prof/check_deepseek_phy_handoff.py; docs/DEEPSEEK_PHY_HANDOFF_QUALIFICATION.md', '부분', 'E76 IP/version미제공·실제h범위null. <3us trainedstate수치를pair인계로승격하지않음. TP8/C80/10tps/통신10% h요구4.236us는가정', '실제공급사확인/두PHY지원/실PHY/CK/refresh/context/SI/실측h/전체성능미검증. 새RTL/취득/설치/공급사연락없음·quick재실행없음'),
 ('V-DP43', 'L0 도구 점검', 'Profile 공유DDR 소유권·선형TP 계약', '두PHY 공유pair의drain/park/release/guard/grant·mailbox·linear reduce/broadcast', 'Python eventmodel·opaqueu32 독립합산·invalidgate·semantic source변이·자원민감도', '거부52·collective36/message468/handoff936·변이16 검출·source6hash', 'prof/check_deepseek_shared_ddr.py; docs/DEEPSEEK_SHARED_DDR_TP_CONTRACT.md', '부분', 'E75 topology16/capacity8/schedule360/buffer240; 소유자확인 chain N−1pair 중복가산 방지. 기존production불변', '물리twoPHY/7Gbps SI/CK/refresh/training/실handoff/실제TP수치·compute·trace/tps/wholeSRAM 미검증. boolgate는외부조건·RTL아님, quick재실행없음(E73과거50/50)'),
 ('V-DP42', 'L0 도구 점검', 'Profile 요구사항 1.0-review·수치 qualification 준비', 'P0 자원 장부·미완료 gate 및 CPU 보충17/기존37 보존', 'C O0/O2·Fraction/수식·raw-bit 비교 guard·semantic source변이', 'CPU17·quant52/build·invalid19·변이14 검출·요구12/예산12', 'prof/check_deepseek_profile_v1.py; docs/DEEPSEEK_REQUIREMENTS_V1_REVIEW.md', '부분', 'E74 compact P0 조건부15.934759760GB/token·eff80 peak19.918449700GB/s·256B/200ns credits13. source hash 기록·실제 GPU 미실행', 'R02/원본backend adapter·실행/trace/제품목표/tier·비용/물리512KiB/성능 미확정. v1.0 release 아님·RTL불변·quick재실행없음(E73 과거50/50)'),
 ('V-DP41', 'L0 도구 점검', 'Profile R1-C0 consumer 제어 RTL', 'E71 실제native 경로·입출력/math handshake·partial/result/done·fault→stop 연결', 'strict lint/단독hold5/4stallseeds·native byte oracle·opaque math mock/RTL변이', 'unit5·joint248/tile104·RTL변이17 검출·source25hash', 'acc/deepseek_r1/tb_control/run.sh; docs/DEEPSEEK_CONSUMER_CONTROL_RTL.md', '부분', 'E73 K32..512전tail·M/Ktail·snapshot·lineage·result/lease·fault→epoch2복구/lateACK race 통과. checkpoint표시/startfaultpulse pre-fix실패보존', '실제행렬산술/GPU/모델/productionSoC/물리SRAM/DDR/CDC/격리/합성/timing/성능미검증. 기존productionquick50/50 OK exit0 delta0; 새top production통합 아님'),
 ('V-DP40', 'L0 도구 점검', 'Profile matrix consumer 계약', 'FP4-expanded native read·rowK32 scale·FP32 partial/result/stop 제안', 'software event model/C O0·O2/Fraction/5shape×3stallseed/semantic source mutations', 'matrix15/row129/tile27·boundary5·control36·변이16 검출', 'prof/check_deepseek_matrix_consumer.py; docs/DEEPSEEK_MATRIX_CONSUMER_CONTRACT.md', '부분', 'E72 source14 hash, 기존6개production subtree E71과동일. row16/N640 tail·K512partial·결과held·token/stop검사', '소프트웨어 제안만; E71 실제native연결/consumer RTL/GPU/SoC/timing미검증. 내부fault→stop·activation/partial/result포트새제안. quick재실행없음(E71 50/50 근거)'),
 ('V-DP39', 'L0 도구 점검', 'Profile FP4 decoder RTL', 'compact E2M1→E4M3 역순word 확장·E70 controller 연결', 'strict lint/독립 value oracle/4stall seeds/E61 image·RTL변이', 'unit216·joint68·image48/COPY432·RTL변이12 검출', 'acc/deepseek_r0/tb_decoder/run.sh; docs/DEEPSEEK_FP4_DECODER_RTL.md', '부분', 'E71 실제 decoder RTL, K32..512·signed zero·guard/scale 보존·오류/stop·snapshot 검증, source27 hash', 'compact image8/전체48; matrix 산술/GPU/production SoC/물리SRAM/CDC/timing/성능 미검증; 기존production quick50/50 OK/exit0/delta0(새top 통합 아님)'),
 ('V-DP38', 'L0 도구 점검', 'Profile controller 연결 RTL', 'frontend/CQ·R0·bridge·lease·native port 중재 자동연결', 'strict lint/4stall seeds/실제 CQ·client 포트/E61 image·RTL변이', 'controller6224·image48/COPY432·RTL변이11 검출', 'acc/deepseek_r0/tb_controller/run.sh; docs/DEEPSEEK_NATIVE_CONTROLLER.md', '부분', 'E70 CQ소비·pending·done·stop/epoch/반납을 내부 handshake로 생성, source23 hash', 'COPY load subset; compact 확장은C++ client·decoder/matrix 산술 RTL/production SoC/물리SRAM/CDC/timing/성능미검증; 기존production quick50/50 OK/exit0/delta0'),
 ('V-DP37', 'L0 도구 점검', 'Profile standalone RTL', 'native bank bridge·tile lease·R0 transport 연결 RTL', 'strict lint/4stall seeds/native byte oracle/E61 image/CQ 직접구동/RTL변이', 'bridge2244·image48/burst1840·R0joint7196·lease36·RTL변이10 검출', 'acc/deepseek_r0/tb_native/run.sh; docs/DEEPSEEK_NATIVE_BANK_RTL.md', '부분', 'E69 실제 Verilator simulation; commit→B→R0 service 완료·오류 drain·stop 경계', 'bridge/lease 전체controller·frontend CQ 연결/decoder/consumer RTL·physical SRAM/CDC/timing/성능 미검증; production불변·quick50/50 OK/exit0/delta0'),
 ('V-DP36', 'L0 도구 점검', 'Profile native bank 계약', '128bit AXI→4bank/scale 32bit native commit·tile lease·stop 계약', 'Python event model·byte oracle·E61 image full/tail·native fault·소스변이', 'lane/strobe465·tile12/burst460·변이13 검출; CQ/READY/drain 경계', 'prof/check_deepseek_native_bank_contract.py; docs/DEEPSEEK_NATIVE_BANK_CONTRACT.md', '부분', 'E68 전용W/scale33024B, g8/g16선택배치325120/407360B; compact fulltile3072 native issue 계산', '제안명세/소프트웨어만; bridge RTL·SRAM macro·물리주소·CDC·성능 미검증; production 불변·quick 재실행 없음'),
 ('V-DP29', 'L0 도구 점검', 'Profile 사전배치 계약', 'source/bank format·scale ownership 보존 weight image와 R0 COPY 순서', 'check_deepseek_weight_image.py; synthetic lossless·C O2/Fraction·기존192B COPY모델·fault·변이', 'image24/COPY773/수치18행·변이12 검출; header/scale/tail/owner 검증', 'prof/deepseek_weight_image.py/check_deepseek_weight_image.py; docs/DEEPSEEK_PREPACKED_WEIGHT_CONTRACT.md', '부분', 'E61 혼합안transform35.270→12.740GB/token 계산, g8선택배치292352B; FP4확장시Wload+4.247GB/token·resident+271.791GB', 'COPY는CPU모델, R0 RTL/nativebridge/physical drain/연산ABI·GPU·전체성능미검증; sourcecache재감사없음·quick E56근거유지'),
 ('V-DP27', 'L0 도구 점검', 'Profile 형식/phase mapping', 'FP4/FP8/BF16/FP32/router packing·bank port 및 A phase overlay', 'check_deepseek_matrix_formats.py; C O0/O2·Fraction·byte layout·18shape·923event·소스변이', 'matrix15/row30·invalid10·변이11 검출; bank/DMA/shape/lifetime 검사', 'prof/deepseek_matrix_formats.c/deepseek_matrix_formats.py/check_deepseek_matrix_formats.py; docs/DEEPSEEK_MATRIX_FORMAT_MAPPING.md', '부분', 'E58 formats5·shape18·phase3692. g8 보수추가324864B/g16 407104B; pack35.2699GB/token 계산, BF16/FP32 port2/4issue', '선택역할 capacity만512KiB내; 실제bank/port·GPU수치·성능/wholechip 미검증. 원본cache hash/AST 재검사없음; E56 quick50/50 근거 유지'),
 ('V-DP25', 'L0 도구 점검', 'Profile P0 대표 mapping', 'FP8×FP8 K32 C 후보와 output16/K512 SRAM·bank·DMA mapping', 'check_deepseek_fp8_mapping.py; Fraction binary32 RNE·C O0/O2·byte software memory·변이', 'dot12/K32 state·invalid8/canary·matrix3·변이8 검출', 'prof/deepseek_fp8_ref.c/deepseek_fp8_mapping.py/check_deepseek_fp8_mapping.py; docs/DEEPSEEK_P0_MATRIX_MAPPING.md', '부분', 'E56 P0첫기준4K/B1/1tps선택. 대표8192MAC/load8736B/store32B/pack추가16384B;32KiB arena payload17024B/span20KiB;4×32bit Wbank 제안', 'GPU/원본수치동등성·실제SRAM/AXI·RTL/timing·P0속도는미검증. 8018cycles는가정직렬모델. A전체512KiB물리배치아님·합성보류;12-10 기존production quick50/50 OK·exit0·delta0/source cache없어hash·AST 재검사미실행'),
 ('V-DP1', 'L0 도구 점검', 'Profile 계산', 'DeepSeek 정적 비용표와 reference/최적화 분리', 'python3 prof/check_deepseek_budget.py; 행렬 그룹 독립 합계, grouped output, expert calls/copies, scale padding, context 경계, 계산값 오류 주입 3종', '산술·경계 검사 통과 및 변이 검출; 모델 실행 shape·수치와 실제 trace는 후속 검증', 'prof/deepseek_budget.py, prof/check_deepseek_budget.py, docs/DEEPSEEK_PROFILE_ANALYSIS.md', '부분', '행렬 소계 16,129,982,464 MAC/token, cold 가중치 15,729,942,528 B/token(계산). 산술 검사 통과, scale/expert/grouped output 변이 3종 검출(E29)', '정적 계산만 검증. upstream 모델 실행·실제 trace·RTL 측정·prefill은 미실행. 기존 quick 회귀를 재실행하지 않음'),
 # ---- L1 unit
 ('V-U1', 'L1 단위', 'RTL', 'VFU(expf, softmax, SiLU, 나눗셈, 나눗셈+softmax)', 'RISC-V 소프트웨어 결과와 비교. 7개 명령 전부, softmax 계열 벡터 길이 1, 2, 8, 512와 무작위 1~512 포함. 규모는 quick/standard/full로 선택', '비트 단위 일치', 'vfu/run_test.py (reproduce.sh)', '통과',
  'PR #3 기록: 1.31M 벡터 불일치 0', 'quick은 작은 규모만 재실행. 이번 세션에서 1.31M을 다시 돌리지는 않음'),
 ('V-U2', 'L1 단위', 'RTL', 'exp2 RTL vs C 모델 (입력 전체 2^32)', 'vfu_exp2의 32비트 입력 패턴 전부(inf, NaN 포함, 4,294,967,296개)를 한 cycle에 하나씩 넣고 5 cycle 뒤 출력을 C 모델 exp2q_bits와 비트 비교', '불일치 0', 'acc/tb_exp2/run.sh (Verilator), opta/exp2q.h', '통과', '4개 구간(0x00000000~0x3fffffff, 0x40000000~0x7fffffff, 0x80000000~0xbfffffff, 0xc0000000~0xffffffff) 모두 1,073,741,824개 불일치 0, 합계 4,294,967,296개(구간당 약 1분 15초)', 'C 모델과의 일치이며, 모델이 수학적 2^y에 얼마나 가까운지(정확도)는 별개(opta/test_exp2q.c, reproduce.sh의 exp2_accuracy.txt). 입력을 연속으로 넣는 경우만 시험(정지, 리셋 중간은 아님). vfu_exp2 단독이며 VFU 안에서 앞단과 연결된 경우는 V-U1이 확인. 실험 E12'),
 ('V-U3', 'L1 단위', 'RTL', 'GEMV 모드 D(int8 가중치, 행별 scale) 무작위 시험', '무작위 행렬과 scale, 모드 D 실행 후 C 기준과 비교', '불일치 0', 'w8/test_w8_gemv.c, w8/run_test_w8.py', '통과',
  '366건 불일치 0 (이어서 355건, 14건 추가 시험)', 'fmul+fadd, FMA 미사용 기준'),
 ('V-U4', 'L1 단위', 'RTL', '15M 크기 GEMV(버퍼 1024)', '15M 모델 행렬 크기로 GEMV 실행', '일치', 'w8/test_w8_gemv.c (BIGLAYOUT)', '통과', '기록된 세션 결과', '15M 전체 모델이 아니라 GEMV 한 형태만 확인'),
 ('V-U5', 'L1 단위', 'RTL', 'pre-tiled 가중치 모드(CTRL bit2)', 'w8/pretile.py로 재배열한 가중치로 모드 A, D 실행', '일치', 'w8/test_w8_gemv.c (tiled run), w8/pretile.py', '통과', '기록된 세션 결과', 'DDR top에서의 버스트 효과는 V-P3'),
 ('V-U6', 'L1 단위', 'RTL', 'AXI 외부 읽기 master(axi_ext_rd)', 'DDR top 시뮬레이션으로 가중치를 DDR에서 읽음(지연 있는 메모리 모델)', '온칩 결과와 바이트 동일', 'sim_axi_ddr.cpp, acc/S5B_DDR_AXI.md', '통과', '8/64 토큰 동일', '단독 단위 시험이 아니라 DDR top 통합 시험으로 확인'),
 # ---- L2 integration
 ('V-I1', 'L2 통합', 'RISC-V', 'G0 HOLD 회귀', '저장된 ELF를 ctx 1/128/512로 CPU sim, SoC sim, chip sim 3곳에서 실행', '덤프가 기준과 바이트 동일(cycle 워드 제외)', 'reproduce.sh G0 단계', '통과', '9건 OK (quick 42/42에 포함)', 'RTL을 바꿀 때마다 실행'),
 ('V-I2', 'L2 통합', 'RISC-V', '호스트 기준 C vs llama2.c', 'llama2.c와 512 step 정확도 비교', '정확도 일치', 'reproduce.sh Option A', '통과', 'reproduce.sh quick 42/42에 포함', '이번 세션에서 개별 수치 재확인은 안 함'),
 ('V-I3', 'L2 통합', 'RISC-V', '단일 step 프로파일', 'SW 기준과 오프로딩 단계별 cycle 및 결과', '결과 일치', 'reproduce.sh 프로파일 단계', '통과', 'quick 42/42에 포함', ''),
 ('V-I4', 'L2 통합', 'RISC-V', 'E2E 생성', '8 step(quick), 64 step(standard), 512 step(full)', '토큰과 덤프가 기준과 일치', 'reproduce.sh quick/standard/full', '통과', '8 step quick 포함, 512 step 기록 10.29x(PR #3)', '512 step은 수 시간이라 이번에 재실행 안 함'),
 ('V-I5', 'L2 통합', '수치', 'int8 경로 비트 일치(host = RISC-V = GEMV)', '8, 64 토큰 생성 후 세 구현 비교', '비트 일치', 'w8/, gen/run_gen.py (W8=1)', '통과', '8/64 토큰 일치', ''),
 ('V-I6', 'L2 통합', 'RTL', 'DDR top vs 온칩 top', '같은 이미지를 두 top에서 실행', '덤프 바이트 동일', 'sim_axi_ddr.cpp (chip_axi_ddr_top)', '통과', '8/64 토큰 동일', '지연 모델과 row/bank 모델 포함'),
 ('V-I7', 'L2 통합', '보드 흐름', 'PS 역할 시뮬레이션', 'AXI4-Lite 레지스터 + AXI4 메모리 모델로 보드 흐름 재현', '결과와 CYCLES 일치', 'sim_axi.cpp, sim_axi_ddr.cpp', '통과', '시뮬레이션 일치', '실제 PS/PYNQ는 아님'),
 ('V-I8', 'L2 통합', 'RTL', 'xsim 전체 칩 vs Verilator', 'XPM URAM과 UNISIM 모델로 전체 칩을 xsim에서 실행', '2 MiB 덤프 일치, DONE 도달', 'fpga/xsim/run_xsim.sh', '통과', 'run_cycles 157,433 (sim.cpp 157,437), 덤프 일치', '작업 복사본 우회 패치 2건 필요(docs/XSIM_VS_VERILATOR.md)'),
 ('V-I9', 'L2 통합', '전체', '빠른 회귀 reproduce.sh quick', '50개 비교 항목과 선행 HOLD/host 기준 검사', '50/50 OK', 'reproduce.sh quick', '통과', '2026-12-15 E82: CCACHE_DISABLE=1 기존 production quick50/50 OK, 종료0, 보고된 cycle delta0. 신규 SRAM subsystem은 별도 native/AXI 시험이며 production 미통합. E80/E51 과거 근거 유지', '11-26: acc/chip_axi_top.sv에 DBG_PROBE(기본 0) 추가 후 42/42 OK(약 36분, raw/repro_dbgprobe.out); 이어서 soc_top, soc_chip, chip_axi_top에 디버그 모듈 연결(DM_EN 기본 0, DM_BUILD 없음) 후 42/42 OK(약 28분, 실패 0건, raw/repro_dm.out). 11-25 병합 상태에서도 42/42'),
 # ---- numerics
 ('V-N1', 'L2 통합', '수치', 'int8 정확도', 'fp32 대비 nll과 argmax 일치율 측정', '제안: nll_delta ≤0.01, argmax ≥0.97', 'w8/eval_w8.py, quant/', '미정', '측정 nll_delta +0.0023, argmax 0.987', '합격 기준은 사용자 결정 대기'),
 # ---- performance
 ('V-P1', 'L2 통합', '성능', '성능 카운터(gemv busy, vfu busy, acc stall, 읽은 line, tq_full, eq_max)', '카운터 레지스터 읽기', '값이 시뮬레이션 모델과 일치', 'acc/chip_axi_top.sv (0x200_0020..0x34)', '통과', '구현과 시뮬레이션 확인', '보드에서의 읽기는 미실행'),
 ('V-P2', 'L2 통합', '성능', 'DRAM 지연과 row/bank 영향', 'SIM_ROWBANK=1 (page, map, core MHz 환경변수)', '영향을 정량화', 'sim_axi_ddr.cpp', '통과', '단일 타일 영향 2% 이하', '두 master가 동시에 접근하는 경우는 미시험'),
 ('V-P3', 'L2 통합', '성능', 'DDR 구조의 AXI 읽기 버스트 길이(MAXB)와 동시 요청 줄 수(CRED)', 'run_p2.py(컨텍스트 128, 512)를 AXI_MAXB, AXI_CRED, 외부 줄 FIFO(EQ)를 바꾼 시뮬레이터로 지연 40, 80에서 실행', '비트 일치 유지, 사이클 변화 측정', 'build_sim.sh (AXI_MAXB, AXI_CRED), acc/tb_p2/run_p2.py', '통과', '모든 구성 비트 일치. MAXB 16 / CRED 48(기본) 대비 컨텍스트 512: MAXB 16 + CRED 96은 지연 80에서 -12.5 %(지연 40은 0), MAXB 64는 같은 CRED에서 같거나 나쁨, MAXB 32/48은 CRED 48에서 +6~17 %. 이득은 버스트 길이가 아니라 CRED에서 나옴(E26)', '시뮬레이터의 DDR 지연 모델만 사용, 한 스텝 시험, fp32 가중치. CRED 96과 EQ 128은 합성하지 않았고 기본값은 바꾸지 않음(타이밍 확인 후 사용자 결정)'),
 ('V-P4', 'L2 통합', '성능', '어텐션의 KV 읽기: KV를 DDR에 둘 때 배치 두 가지 비교(P0)', 'python3 acc/tb_kvddr/run_test.py (obj_axi_ddr, DDR 모델 지연 40, 12.8 B/사이클)', 'head-major 배치가 [t][kv_dim] 배치보다 빠르고 버스트가 길어짐', 'acc/tb_kvddr/test_kv.c, run_test.py', '통과', 'ctx 512, 층 5 x 질의 헤드 8의 QK와 AV 80회: DDR [t][kv_dim] 268,536사이클(버스트 평균 2.00줄), DDR head-major 183,496(-31.7 %, 평균 16.00줄), 칩 안 169,176. ctx 128: 72,696 / 52,936 / 46,296. 읽은 줄 수는 배치와 무관하게 같음(81,920 / 20,480)', '값은 확인하지 않고 사이클만 봄(메모리 내용은 0). 한 번의 측정이고 DDR 모델 가정(지연 40, 12.8 B/사이클). 버스트 상한이 16줄이라 MAXB를 키우면 더 줄 수 있음(미측정). 어텐션만이고 토큰 전체가 아님'),
 ('V-DP2', 'L2 통합', 'Profile RTL 측정', '기존 GEMV 타일과 합성 행 접근의 값·성능·전송량', 'prof/check_deepseek_tiles.py: FP32/W8 4 shapes, regular/per-row/CPU-pack row 접근, Engram 크기 CPU copy; DDR 조건 3종, 펌웨어 주소/N/sentinel 변이', '54/54 출력·guard·DONE·상태·명령/line/beat/busy 카운터 일치와 변이 3종 검출', 'prof/deepseek_tiles.c, deepseek_tiles.ld, deepseek_tiles.py, check_deepseek_tiles.py', '통과', '54/54 PASS, 변이 3/3 검출(E30). 64×512 기본 조건의 연속/행별/CPU pack firmware cycles=11061/172567/1582682. W8 256×512 engine cycles 33886 대 FP32 41905', '합성 입력의 기존 RTL 시뮬레이션. 기본 1 MiB SRAM 구성, host dump 256 KiB. P2 128 KiB 전체 모델 배치·DeepSeek 원본·FP8/FP4·실제 trace·row/bank/cache·합성/보드는 대상 아님'),
 ('V-DP23', 'L0 도구 점검', 'Profile GPU 적합성', 'RTX3060 BF16 attention 설치 전 shared-memory·환경 점검', 'CUDA driver attribute 읽기 + source AST allocation·조건부 budget/boundary·변이', '실측48/99KiB·heads16/64×KV사본1/2 계산·변이8 검출', 'prof/deepseek_bf16_preflight.py/check_deepseek_bf16_preflight.py; docs/DEEPSEEK_GPU_FEASIBILITY.md', '부분', 'E53 RTX3060 SM86·blockoptin101376B,선언98/162/200/264KiB·낙관reuse82/146/136/200KiB;torch/TileLang/nvcc없음', 'AST의stage2를실제KV복제2로확정하지 않음. compiler/padding/liveness/register 요구·GPU compile/run 미검증. BF16명령지원은커널실행증거 아님;설치/원격사용없음'),
 ('V-DP24', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8-2.4T-A95B 연산 인벤토리·32/64타일 이론 속도·Stories260K held-out 보정', '닫힌식 파라미터 오라클(total_size/2 차이0)+타일식 회귀(reference 비트일치·정확해 대조)+사전등록 held-out', '인벤토리 43op·mutation27/27(인벤토리14·타일9·보정4) 검출; 32T/3p/4bit 19.2(eff70)~26.8(100)tok/s; held-out 불합격 -57.6/-79.6%', 'prof/check_qwen38_inventory.py/check_qwen38_tile_model.py/qwen38_calibration.py; docs/QWEN38_PROFILE.md', '부분', 'E54 미보정 이론. held-out ctx128 213,431 vs 502,958·ctx512 300,769 vs 1,474,429(불합격, 증가분87% softmax 연산)', '원본 config/index/헤더 대조는 V-DP26(E57)에서 수행; 연산한계없음·균일라우팅·t_rs·DDR5효율은 가정; 실모델/보드/GPU 실행없음'),
 ('V-DP35', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 거의 0인 중간 채널의 모델 전체 표집(80 expert)', '층 20 x expert 4 층화 표집, 행 최댓값만 보관; 표집 오프셋을 완전 텐서와 대조; 통계 스크립트 합성 고정물+mutation', 'dead 채널 평균 27.9%(SE 3.7%), expert별 0%~100% 양극화, 전부 dead인 expert 2개, gate/up 불일치 3/5120; 건너뛰기 가능 바이트 상한 약 28%(가정); mutation 2/2', 'prof/fetch_qwen38_rowmax.py; prof/qwen38_dead_channel_stats.py; docs/experiments/raw/qwen38_dead_channel_e67.out', '부분', 'E67. 167.8 MB Range 표집(owner 승인, 바이트 폐기)', 'expert당 채널 64개, down_proj 미표집, 라우팅 확률 가중 없음, 임계값 임의, 원인 미확인'),
 ('V-DP34', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 4-bit 가중치 형식 비교의 깊은 층 반복과 거의 0인 채널 구조 확인', 'E64와 같은 도구·형식 6종을 layer 45/91 expert 3개에 적용; layer 0 재실행으로 E64 재현; 채널 인덱스 일치 검사', '깊은 층 출력 RMSE: E4M3 scale x1.007, E8M0 올림 x1.18(BF16 scale 대비); 거의 0인 gate/up/down 채널이 같은 인덱스(8~56%); layer 0 재현; mutation 4/4', 'prof/qwen38_weight_format_real.py; docs/experiments/raw/qwen38_weight_format_deep_e66.out; docs/QWEN38_NUMERIC_REFERENCE.md', '부분', 'E66. 302 MB Range 다운로드(owner 승인), 저장소 밖', '깊은 층 expert 3개(6텐서)뿐, 백색 활성 대용치, RTN만, 거의 0인 채널의 원인·정확한 값 분포 미확인'),
 ('V-DP33', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 수치 기준 v0.2: E4M3 가중치 block scale + 텐서 FP32 scale, 블록 정수 dot int32 상한, 실제 텐서 범위 스캔', '독립 구현(X) 일치+E64 벡터화 양자화기 교차검증+해석적 상한; 실제 layer 0 텐서 6개 실행', '상한 1,321,205,760<2^31; R=X; 실제 행 최대 항 1.13e8; mutation 15/15 검출; gate_up 행 59~73%가 거의 0(에너지 1e-11 이하)', 'prof/qwen38_numeric_ref.py; docs/experiments/raw/qwen38_numeric_ref_v02_e65.out; docs/QWEN38_NUMERIC_REFERENCE.md', '부분', 'E65. 새 다운로드 없음(E64 데이터 재사용)', '실제 행 6개만, 정확도 비교 없음, 곱셈기 면적 미검토, 거의 0인 행의 원인 미확인'),
 ('V-DP32', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 4-bit 가중치 형식 비교(실제 expert 가중치 6텐서)', '양자화기를 numeric_ref 스칼라 인코더와 교차검증; 형식 6종 weight/output RMSE; 합성 결과와 대조', '출력 RMSE: E8M0 올림 0.1143, BF16 scale 0.0817, INT4 0.0803, E4M3 scale 0.0840(4.25 bit); mutation 4/4 검출', 'prof/qwen38_weight_format_real.py; docs/experiments/raw/qwen38_weight_format_real_e64.out; docs/QWEN38_NUMERIC_REFERENCE.md', '부분', 'E64. 302 MB Range 다운로드(owner 승인), 저장소 밖', 'layer 0의 expert 3개만, 백색 활성 대용치, RTN만, task 정확도 아님, RTL 비용 미검토'),
 ('V-DP31', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 수치 기준 v0.1: FP8xFP4 block32 GEMV, GDN 상태 형식, 라우터 동점, exp LUT', '독립 구현 2종(R/X) 일치+float64 행렬형 대조; 자기 출력 고정값 미사용', 'FP8xFP4 R=X, 블록 dot int32 정수; GDN 상태 오차 FP32 3.7e-7/FP16 3.1e-4/BF16 3.4e-3; LUT 최대 3.3e-6; mutation 11/11 검출', 'prof/qwen38_numeric_ref.py; docs/experiments/raw/qwen38_numeric_ref_e63.out; docs/QWEN38_NUMERIC_REFERENCE.md', '부분', 'E63 합성 데이터. 새 다운로드 없음', '실제 가중치·활성 분포, 4-bit task 정확도, GPU/fla 일치, MTP·RMSNorm·conv1d 미포함; 정책 서술은 transformers main 소스 읽기'),
 ('V-DP30', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 링크 payload 직렬화와 hot expert 복제 분석, E59 Part B 정정', 'sensitivity 재사용+전달 모델 3종 닫힌식 손익분기+복제 r별 최대 부하 Monte Carlo; D1~D6/E1~E4 pinned', '직렬화 0.293us/hop, store-and-forward도 3~4% 이내; 손익분기 6.2~8.9us(정정); 복제 r=8(여유 21GB)이면 s=1.5 clustered 6.59->2.07, 불운 순열 1.88->1.32; mutation 6/6 검출', 'prof/qwen38_link_repl.py; docs/experiments/raw/qwen38_link_repl_e62.out', '부분', 'E62 이론. 새 다운로드·실행 없음', '링크 대역=포트 대역·half-duplex, 복제 expert 선택 이상적, 라우터 일관성, 예약 4GB, Zipf 형태는 가정; 실측 없음'),
 ('V-DP28', 'L0 도구 점검', 'Profile 정적 모델', 'Qwen3.8 타일 모델의 라우팅 편향·포트 대 ring·MTP 배수 민감도', '기존 tile_model/compute_term 재사용+Zipf 배치 3종+포트/링크 5구성 닫힌식 손익분기+MTP 합집합/쌍 모델; handoff 표 일치+pinned', 'A 최악 순열 2.14(s=1.5)·clustered 4.28(s=1); B 3+1링크가 2+2링크 이길 조건 t_rs<2.0~2.9us(E61에서 hop 2배 오류 정정: 6.2~8.9us); C tau=2.3에서 독립 x1.52(n=3)/x1.34(n=4); mutation 6/6 검출', 'prof/qwen38_sensitivity.py; docs/experiments/raw/qwen38_sensitivity_e58.out', '부분', 'E58 이론 민감도. 새 다운로드·실행 없음', 'Zipf 형태/층별 동일 인기도, n토큰 상관(두 극단), 단방향 ring hop 규약, GDN 상태 rollback, t_rs 단일값은 가정; 실측 라우팅·링크 지연 없음'),
 ('V-DP26', 'L0 도구 점검','Profile 정적 모델', 'Qwen3.8 전사 config·연산표·텐서 shape를 원본 config/index/shard 헤더와 대조', '원본 config 21키 대조+index 이름집합(config 유도)+total_size 닫힌식+헤더 dtype/shape+연산표 106건 대조', '불일치0: 1,609텐서/213shard, 유도 2,446,182,725,504 param x2B=total_size, 헤더194텐서 전부 BF16·shape일치, MTP 텐서명 확정(mtp.fc 8192x16384); mutation 9/9 검출', 'prof/check_qwen38_original.py; docs/experiments/raw/qwen38_original_e57.out', '부분', 'E57 owner 승인 후 원본 파일 3종류(config 3,951 B, index 137,777 B, shard 헤더 6개 약 23 KB)만 취득. 원본은 repo에 저장 안 함(sha256 앞16자리 기록)', 'shard 213개 중 6개 헤더만(down_proj 개별 shape 직접 미관측); 가중치 본체·transformers 모델링 코드 대조 미수행; HF 응답 신뢰 의존; 속도 숫자는 여전히 미보정'),
 ('V-DP22', 'L0 도구 점검', 'Profile 수치 계약', 'K32 누적·scale/FTZ·online64 타일 경계와 exact raw dot 폭', 'python3 prof/check_deepseek_numeric_gates.py; 승인 source AST·독립 Fraction/C O0/O2·frozen 반례·변이', 'source11·유한product68580/빌드·bound4·반례5·변이13 검출', 'prof/deepseek_numeric_gates.py/check_deepseek_numeric_gates.py; docs/DEEPSEEK_NUMERIC_GATES.md', '부분', 'E52 source7 hash유지, FP8×FP4 K32 exact28bit/FP8×FP8 exact42bit; reduction/scale/FTZ/tile32/denominator BF16 반례 검출', 'CPU 후보와 대안 정책의 차이. GPU tree/exp·원본 실행·모델 trace/정확도·수치 RTL·성능은 미검증. exact 폭은 scale/outer accumulator/물리구현 제외. 합성 보류'),
 ('V-DP21', 'L0 도구 점검', 'Profile AXI 전송 RTL', '독립 backend·frontend wrapper의 byte/AXI handshake·오류·reset', 'bash acc/deepseek_r0/tb_axi/run.sh; E49 burst/E48 CQ oracle + C++ AXI subordinate/monitor + RTL mutation', 'backend80742/joint740 case-runs PASS·RTL 변이9종 검출·strict lint', 'acc/deepseek_r0/r0_axi*.sv/r0_transfer_axi_top.sv/tb_axi; prof/check_deepseek_axi_transport.py', '부분', 'E50 전체COPY65536+ZERO/INDEX/경계/오류·직접protocol/reset. ACK와 예상밖R/B동시도착 버그 재현/수정,현재조건 ACK차단·isolation없이reuse금지', 'actual AXI RTL 신호 simulation. 실제SoC/isolation장치·watchdog/합성/timing/128performance/수치 연산 미검증. 기존top quick50/50 OK·exit0·cycle delta0,새wrapper미연결'),
 ('V-DP20', 'L0 도구 점검', 'Profile AXI backend 범위', '64bit/128bit byte·burst·포트·quiesce 의무와 인수 범위', 'python3 prof/check_deepseek_axi_backend_plan.py; byte coverage/pack/drain ledger/source mutations', '계획65536·byte7936·boundary512·invalid12·drain10/focused9·변이10 검출', 'prof/deepseek_axi_backend_plan.py/check_deepseek_axi_backend_plan.py; docs/DEEPSEEK_AXI_BACKEND_SCOPE.md', '부분', 'E49 software 명세 검사 통과, ports58/인수25는 proposed/planned. mixed 최대 phase9 transactions/22 beats. 첫 RTL 범위7파일 제안', '새 backend RTL/AXI 신호/물리 drain/SoC/timing 미검증. software ledger를 실제 bus 증거로 세지 않음. 기존 source·E48 quick50/50 유지, 재실행 없음'),
 ('V-DP19', 'L0 도구 점검', 'Profile 데이터 이동 제어 RTL', '독립 command/address/gather/segment/CQ/quiesce 단일-slot RTL', 'bash acc/deepseek_r0/tb/run.sh; E46 Python fixture + C++ mock service + RTL mutation', '191개×8 seed PASS, RTL 결함6종 검출, epoch wrap 거부·strict lint', 'acc/deepseek_r0/ RTL6+tb; prof/check_deepseek_transfer_control.py; deepseek_transfer_run.json', '부분', 'E48 fixture185+직접6=191×8=1528 case-runs. 64bit/4KiB/gather 사전검사/stall/오류 prefix/fence/tag/softreset ACK. 인수22 control tested/4 deferred', '실제 DMA/AXI/128 동시성·SoC/합성/timing/수치 backend 미검증. mock memory trace/digest를 실제 datapath 증거로 세지 않음. 기존 top quick50/50 OK·exit0·cycle delta0(새 RTL 통합 아님)'),
 ('V-DP18', 'L0 도구 점검', 'Profile R0 구현범위 검토', 'legacy read/write 재사용gap·R0-F/후속범위·인수사례', 'review_deepseek_r0_scope.py; source anchors/hash + existing Verilator unit', 'facts12/proposedmodules10/plannedcases26, legacyread32/write6seed PASS·semantic mutations2 FAIL 검출', 'prof/review_deepseek_r0_scope.py, deepseek_r0_*.csv/review_run.json, docs/DEEPSEEK_R0_SCOPE.md', '부분', 'E47 기존read M16/WT3/C48/TD8 normal21+inject11,write6seed 확인. R0-F는독립command/64bitbounds/segmentplanner/CQ/quiesce·mocktransport한slot권고', '새R0RTL미작성·26사례전부planned. legacy32bit/RREADY1/CPUstore단일beat라drop-in불가. actualtransport/AXI/128pipeline/SoC/R1는후속. legacyPASS를R0통과로세지않음·quick없음'),
 ('V-DP17', 'L0 도구 점검', 'Profile A 실행/명령 명세', '한token DAG·coarse/tile·192B ABI·DMA software model', 'check_deepseek_execution_contract.py; 호출/MAC·의존/수명hint·codec/address·fault/stall/epoch', 'fullnodes2939·examples473/resources487/matrix18/context4, graph9+ABI9소스변이18·stale제거', 'prof/deepseek_execution_contract.py, deepseek_command_contract.py, check_deepseek_execution_contract.py, deepseek_execution_*.csv/run.json', '부분', 'E46 even1470matrixjobs/2057376internaltile·MAC일치. 명령192B/CQ64B,128credit/64bit>4GiB·largeEngramrow/범위·gather·backpressure/error/fence/epoch검사', '논리SSA/control모델만. MATRIX수치실행미지원REJECTED. realbus reset/drain/주소lowering/fusion/RTLnumerics/성능미검증·R0/R1검토범위일뿐RTL미승인'),
 ('V-DP16', 'L0 도구 점검', 'Profile A 시스템결정자료', '목표순서·fast/backing·lookup granule/latency·무차원비용', 'check_deepseek_system_envelope.py; 용량보존·alignment·pin/hit·batch·rate·cost·변이', 'inventory1/lookupIO6/latency24/targets216/cost48/milestone4·변이12·stale제거', 'prof/deepseek_system_envelope.py, check_deepseek_system_envelope.py, deepseek_system_*.csv/run.json', '부분', 'E45 A유지·F1권고.1M/B1fast505.55→301.468GB·lookupbacking204.082GB;4KiBlookup405504 B/token.16GiBstaticroutecache예backing44.424GB/s(10tps)', 'F1/P0목표순서는권고·owner미승인. 열거용량최소값아님. 가격은단가비index로시장가격/TCO아님. source/runtime/trace/hit/physical/BW/실제비용미검증·RTL/GPU보류'),
 ('V-DP15', 'L0 도구 점검', 'Profile 요구사항 v0.2', '잔여연산/traffic·service예약·DMA/port·시스템조건·후보통합', 'check_deepseek_requirements_v02.py; 독립anchor·자원식·role·batch·rate·변이', 'work140/precision18/nonlinearIO3/supp4/resource18/demand324/ceiling288/DMA36+108/bank27/cache108/vector420/candidate3/req12; 변이12·stale제거', 'prof/deepseek_requirements_v02.py, check_deepseek_requirements_v02.py, deepseek_v02_*.csv/run.json', '부분', 'E44 소유자A선택: g8/작은tile/외부QO/full-logits/hostsampling/512KiB검토. named data336/codebit상당378KiB. 1M10tps예200.7233642GB/s·DMA200ns256B126요청. routerFP32·localbank보완', '목표1M10tps미승인·MACproxy형식동일처리율가정. streaming/fusion/batch/cache/physicaltraffic/wholechip/성능/면적미검증. 임시/port상당량은실측/실제bank개수아님·GPU연기·RTL보류'),
 ('V-DP14', 'L0 도구 점검', 'Profile phase buffer map', '40층phase lifetime·fixedoffset·private/shared·출력배치', 'check_deepseek_buffer_map.py; 923event·role합계·동시live주소·변이', '48안, 상세6안slots366/phase최대156, 소스변이9종·stale제거', 'prof/deepseek_buffer_map.py, check_deepseek_buffer_map.py, deepseek_buffer_*.csv/run.json', '부분', 'E43: smalltile/한벌/aux보존 QO/logits외부 g8/g16 고정주소합계283.1875/363.5KiB. E36 queryAV예약role교차·HCpost old/new·fulloutput계약검사', '선택역할계산만. greedy span은최소SRAM아님·privatebank상시예약. g8pool하한240.59375KiB로256불가단정못함. fusion/streamTopK/ports/runtime/수치/wholechip미검증·sampling제외·GPU연기'),
 ('V-DP13', 'L0 도구 점검', 'Profile 메모리 장부', 'activation·KV append·score/concat 임시값 및 공존 사례 보완', 'check_deepseek_memory_accounting.py; config 소유층/ratio 독립순회·산술 anchor·변이', 'matrix18/cache4/vector3/score8/capacity8/envelope24 및 소스변이11종 검출·stale 제거', 'prof/deepseek_memory_accounting.py, check_deepseek_memory_accounting.py, deepseek_memory_*.csv/run.json', '부분', 'E42: activation경계63,945,600 B/token, even packed KVwrite22544 B. g8/1M조건부소계16.045609360~16.109554960 GB/token. fullQ/output/res168KiB·LMinput/logits525KiB사례', '정적부분합·배치가정이며물리traffic상하한/전체chip peak아님. BF16/FP32score가정분리. 최초빠져나간window변이는component검사보강후검출. GPU대조연기·runtime/RTL미검증·quick없음'),
 ('V-DP12', 'L0 도구 점검', 'Profile backend 대조 준비', '고정 입력·C 후보 출력·원본 GPU adapter·비교기', 'deepseek_backend_contract.py prepare/preflight; check_deepseek_backend_contract.py offline·변이', 'quant24/dot4/attention9 C-Python 대조·offline mirror 및 결함20종 검출, stale 출력제거', 'prof/deepseek_backend_contract.py, check_deepseek_backend_contract.py, deepseek_backend_preparation_run.json', '부분', 'E41 37개 고정fixture. dim512/16·64heads/63~640 indices. RTX3060 SM86·12GiB 실측, torch/TileLang없음. metadata/수치·환경 결함20종 검출', '원본 GPU adapter compile/API/runtime 미검증. synthetic mirror는GPU결과아님. SM89 FP8 MMA 필요조건일뿐FP4/E8M0전체호환미확인. 새취득/설치/upstream실행/RTL/quick없음'),
 ('V-DP11', 'L0 도구 점검', 'Profile 수치 기준 후보', 'FP4/FP8/BF16/scale·K32 dot·online64 attention 독립 C/Python 대조', 'python3 prof/check_deepseek_numeric_ref.py; 자체 C O0/O2·유리수 형식 기준·변이 compile', '각 빌드 형식328792/packing256/quant52/dot4/attention15 통과; 변이9종 검출', 'prof/deepseek_numeric_ref.c, check_deepseek_numeric_ref.py, deepseek_numeric_run.json', '부분', 'E40 후보 RNE/SAT/직렬 FP32·host expf. attention BF16출력 및 C O0/O2 일치, denominator 최대 상대오차0. 승인 cache7개 재대조', 'GPU/upstream 실행·TensorCore reduction/exp/cast·모델정확도·RTL bit-exact 미검증. FP8×FP8 GEMM미포함. E35와 별도 후보이며R02확정아님. quick미실행(E31근거)'),
 ('V-DP10', 'L0 도구 점검', 'Profile 실제 source 정적 대조', '고정source7개 byte/config/AST 및원본정밀도경로 대조', 'prof/deepseek_source_audit.py --source-dir <외부폴더>; deepseek_source_semantics.py --check-mutations; requirement 산술 재검사', '7개107164 B/Git blob/SHA256/config31/정의 일치, 선택AST변이5종·산술변이5종 검출', 'prof/deepseek_source_audit_result.json, deepseek_source_semantics.py, deepseek_source_static_findings.json', '부분', 'E39 승인취득·정적대조완료. 원본attention64행online/BF16 probability/sink 및FP8 activation×FP4 weight확인. R02/R03/R06 표현보충, numeric CSV3종동일', 'JSON/AST/text만검사. upstream import/실행·모델정확도·runtime graph/shape·전체alias·RTL미검증. E35 FP32OptionA는원본golden아님. quick이번미실행(E31근거)'),
 ('V-DP9', 'L0 도구 점검', 'Profile source 검증 준비', '고정 소스 명세·byte/hash/config/AST 검사기 준비', 'python3 prof/check_deepseek_source_audit.py; 자체fixture, network차단, config31·심볼종류·stale report·다운로드전guard', '고정HEAD7개107164 B 기록; fixture검사와오류9종·사전guard3종 검출', 'prof/deepseek_source_audit.py, check_deepseek_source_audit.py, deepseek_source_manifest.json', '부분', 'E38 준비 완료. source7개 HEAD의revision/ETag/size만 확인. 자체합성fixture config31/AST 및 오류9종, 승인/저장소내부/비어있지않은폴더 guard3종 확인', 'E38당시실제source검사미실행, 후속E39에서승인취득·정적대조. R01전체완료아님. graph/alias/dtype의미/실행shape/모델/RTL미검증. quick이번미실행(E31근거)'),
 ('V-DP8', 'L0 도구 점검', 'Profile 요구사항 통합', 'expert/projection·attention·indexer·capacity·목표율 요구사항 초안', 'python3 prof/check_deepseek_requirements.py; E29/E36 교차·1M 독립수치·dtype 소계·efficiency·tile·주소 폭 검사', 'envelope12/목표가정72/tile8/draft요구12 및 소스변이5종 검출', 'prof/deepseek_requirements.py, check_deepseek_requirements.py, docs/DEEPSEEK_ACCELERATOR_REQUIREMENTS.md', '부분', 'E37: packed g8 1M 집계28.746448896 GMAC/token·16.045586816 GB/token. 비교용10 token/s·효율0.8에서200.5698352 GB/s. 요구R01~R12 전부draft', '실제모델·전체시스템성능·source hash·저정밀도정확도·면적/전력/주파수 미검증. 목표1/10/30은가정. capacity504.077GB는distinct열거합계이며DRAM최소요구가아님. quick이번미실행(E31근거)'),
 ('V-DP7', 'L0 도구 점검', 'Profile 공급 계산', 'gather/decode·SRAM operand/carry·단일/이중 buffer 비용 연결', 'python3 prof/check_deepseek_supply_cost.py; 일정 닫힌식, E33 관측, E34 carry, head 공유/대역폭/발행 sweep', '일정72조합·비용176조합·관측11행 교차, 소스 변이7종 검출', 'prof/deepseek_supply_cost.py, check_deepseek_supply_cost.py', '부분', 'E36 계산 완료. packed shared 예약 group8단일120.94 KiB, group16이중213.38 KiB + engine private별도. head 공유없는 operand173342720 B/층 및 AV carry10223616 B/층', '가상별도ingress bank/operand port 및 처리율 가정. 실제 decoder/정확도/RTL/주파수/면적/전력/보드/모델성능 미검증. E33 CPU관측을 DMA속도로 사용하지 않음. quick이번미실행(E31근거)'),
 ('V-DP6', 'L0 도구 점검', 'Profile C 수치 기준', 'global softmax·순차 AV carry의 chunk별 상태 보존', 'python3 prof/check_deepseek_attention_contract.py; 비분할/분할 C O2/O0, 640행64-head 및 odd chunk, E33 host/dump 교차', '정상35+host 교차9 bit-exact, 소스 변이9종 검출, 잘못된 입력10종 거부', 'prof/deepseek_attention_reference.c, deepseek_attention_chunked.c, check_deepseek_attention_contract.py', '부분', 'E35: 정상35/35, E33 host9/9, 보관 E33 dump1건 일치(새 RTL 아님), 변이9/9, 입력거부10종. output/SUM 전 비트 일치', 'host C 합성 FP32 Option A만 확인. 실제모델·저정밀도·RTL carry/global softmax·SRAM group 배치·성능·면적/전력/보드 미검증. quick이번미실행(E31 이전근거)'),
 ('V-DP5', 'L0 도구 점검', 'Profile 계산', '512/640행·64-head SRAM 및 공급/분할 비용 산정', 'python3 prof/check_deepseek_attention_sizing.py; dtype/group/buffer/score spill sweep, E29/E33 교차, 분할 수치 반례', '용량288·cycle 기본항486조합, 소스 변이5종 검출, 집계·scale·spill·carry 검사', 'prof/deepseek_attention_sizing.py, check_deepseek_attention_sizing.py', '부분', 'E34 계산 검증 완료. 640행 group8 단일112.69 KiB, group16 이중196.88 KiB. 512+128 AV 부분합 재결합의 FP32 반례7 vs0', '산술 검사만 수행. 실제640행·64-head·dtype 정확도·carry/global softmax·gather/decode/overlap·면적/전력/보드 미검증. cycle은 비용 누락을 명시한 하한/기본항이며 전체 token/s가 아님'),
 ('V-DP4', 'L2 통합', 'Profile RTL 측정', 'head 재사용·score spill 및 기존 GEMV AV', 'prof/deepseek_heads.py / deepseek_heads_avhw.py: P2 128 KiB, 64/65행×512, head1/4/16, group1/4/16, host C 전 출력·SUM bit-exact 및 guard/AXI/busy 검사', 'CPU AV 9/9 + GEMV AV 4/4, 펌웨어 변이 5+2 검출; SRAM 계산 변이 1종 검출', 'prof/deepseek_heads*, docs/DEEPSEEK_HEAD_REUSE_RESULTS.md', '통과', 'E33: 정상 13/13, 변이 7/7. 4-head 전체 cycle: 행별 CPU AV 8612684, SRAM pack CPU AV 5705232, DDR cache GEMV AV 2596028', '합성 FP32 선택64/65행. 실제640행·64-head·FP8/FP4·trace·전체모델 미검증. 512/640행 SRAM은 계산만, VFU/AV의512 한계 별도. quick 이번 미실행(E31 근거 유지)'),
 ('V-DP3', 'L2 통합', 'Profile RTL 측정', 'P2 128 KiB 분할 staging과 마지막 나머지 행', 'prof/check_deepseek_tiles.py --p2: 64/65행, chunk 1/4/16/32 및 대조군, DDR latency 40/80; 주소/N/output/packing guard 변이', 'P2 24/24, 변이 4/4, legacy 선택 3/3, build 파라미터/guard/출력/전송량/명령 수 일치', 'prof/deepseek_tiles.py, deepseek_tiles.c, deepseek_tiles_p2.ld, check_deepseek_tiles.py', '통과', '24/24, 변이 4/4, legacy 3/3(E32). 64행 chunk16/32의 기본 firmware cycles=1617559/1616099, staging=32/64 KiB. 65행 나머지 출력과 guard 일치', '128 KiB 실제 파라미터의 합성 component 시험. 단일 query만 측정. 원본 모델·FP8/FP4·다중 head·overlap·전체 모델 SRAM liveness 미검증. quick은 이번에 재실행하지 않음(E31 이전 근거 유지)'),
 # ---- timing
 ('V-M1', 'L3 타이밍', '타이밍', '온칩 top 125 MHz (OOC)', 'fpga/run_chip.sh 단독 배치 합성', 'WNS ≥ 0', 'fpga/run_chip.sh', '통과', 'WNS +0.249 ns', ''),
 ('V-M2', 'L3 타이밍', '타이밍', 'DDR top 125 MHz (OOC)', 'int8 모드 + 외부 FIFO 포함', 'WNS ≥ 0', 'fpga/run_chip.sh (WITH_DDR=1)', '통과', 'WNS +0.155 ns', ''),
 ('V-M3', 'L3 타이밍', '타이밍', 'PS 연결 비트스트림 125 MHz', 'Vivado GUI에서 구현 후 보고서 확인', 'WNS, WHS ≥ 0', 'E:/fpga_work/board_release_125_int8/', '통과', 'WNS +0.100, WHS +0.008, WPWS 2.5, LUT 60,179, URAM 64, DSP 93', '사용자가 GUI에서 구현. 스크립트 경로는 불안정'),
 ('V-M4', 'L3 타이밍', '타이밍', '150 MHz', 'OOC 반복 합성', 'WNS ≥ 0', 'fpga/run_chip.sh', '제외', '최선 −0.001 ns, 미달', '사용자가 150 MHz 불필요로 결정'),
 # ---- post-synthesis
 ('V-S1', 'L4 합성 후', 'RTL', '합성 후 전체 칩 네트리스트 기능 시뮬레이션', 'soc_chip 합성(fpga/synth.tcl의 NETLIST 토큰)으로 기능 네트리스트를 만들어 같은 이미지에 실행하고 덤프 비교', '덤프 일치, DONE 도달', 'fpga/xsim/run_xsim_net.sh, fpga/xsim/net_verilator/', '미실행', '합성은 완료(5분 45초, 네트리스트 45 MB, LUT 60,189, URAM 64, DSP 93). xsim은 시작 못 함: BASIC 라이선스의 인스턴스 한도 50,000개 < 네트리스트 107,091개. Verilator도 막힘: 변환만으로 6.5 GB 이상(호스트 7.9 GB)이고 10분 넘게 끝나지 않아 중단. FPU 단위만 네트리스트로 확인(3,896/3,896)', '막힌 이유와 선택지는 결정 D4. 11-26: 회사 Linux 서버에서 Verilator로 실행하기로 함. 준비 완료(fpga/xsim/net_verilator/: net_sim.cpp 포트 드라이버를 RTL soc_chip에서 시험해 run_cycles=157,433, 덤프 일치 확인, pack_handoff.sh로 묶음 5 MB, run_net_vl.sh). 네트리스트 변환 자체는 이 PC에서 돌리지 못해 미확인(README.md 참조). 하드웨어가 Verilator와 같다는 근거를 보강하는 가장 큰 빈칸으로 남음. 실험 E11'),
 ('V-B6', 'L5 보드', '실제 DDR 연결 준비', 'ZCU104 DM 포함 DDR top·HPM0/HP0 BD·buffer 소유권', 'acc/tb_ddr_board/run.sh/run_model.sh; host unittest·변이; Vivado validate_bd_design', 'CPU/DM/STOP drain functional·P2 logits/KV bit-exact·BD 검증', 'docs/ZCU104_DDR_BOARD_PREP.md; acc/tb_ddr_board; fpga/bd/*ddr*; pynq/*ddr*', '부분', 'E51 focused414 checks·P2 ctx1/128/512 logits/KV 동일·RTL 변이2/host9+변이5·실제 Vivado BD 검증(reset low/120MHz/HP0 128bit)', 'E60 합성 지시·실행 script 준비, 메모리 부족으로 Vivado 미착수. 합성/timing/bitstream/실제 DDR/PYNQ·OpenOCD 미검증. 구 OOC +0.442ns를 새 top의 증거로 사용하지 않음. 외부 isolation 없음'),
 ('V-B0', 'L5 보드', '보드', '보드 준비', 'bit와 hwh 이름 정리, 기준 덤프 생성, SHA256 기록', '파일과 체크섬 목록', 'docs/BOARD_BRINGUP.md 3절 step 0', '부분', '', '11-26: 묶음 폴더 준비(pynq/pack_board_kit.sh -> /mnt/e/fpga_work/board_kit: bit, hwh, run_chip.py, image_1/128/512, Verilator 기준 덤프, SHA256SUMS; 기준 DONE 157,437 / 214,257 / 382,970 cycle, 저장된 덤프와 일치). 확인 필요: (1) bit는 커밋 d3b41bf에서 빌드, 이후 acc/gemv_acc.sv와 soc_top.sv가 바뀜(CTRL bit2 tiled, 버퍼 파라미터; 기본값에서 동작 동일하다고 읽었으나 해당 bit로 증명하지 않음), (2) .hwh가 .bit와 같은 블록 디자인에서 나왔는지, (3) docs/BOARD_BRINGUP.md 0, 3, 4절은 11-26에 정정함(image_N은 문맥 길이 N에서 한 단계이며 image_512는 382,970 cycle, 이전 문서의 512토큰 약 4.5M cycle은 다른 실행)'),
 ('V-B1', 'L5 보드', '보드', 'PYNQ 부팅과 오버레이', 'Overlay("board.bit"), ip_dict 확인, base 0xA000_0000, PL 125 MHz', '오류 없이 로드', 'docs/BOARD_BRINGUP.md step 1', '미실행', '', '보드와 PYNQ 이미지 확보 필요'),
 ('V-B2', 'L5 보드', '보드', 'AXI 경로만(CTRL=0)', 'SRAM과 imem에 패턴을 쓰고 읽기', '읽은 값이 쓴 값과 동일', 'docs/BOARD_BRINGUP.md step 2', '미실행', '', ''),
 ('V-B3', 'L5 보드', '보드', 'image_1 실행(문맥 길이 1에서 한 단계)', 'python3 run_chip.py board.bit image_1.bin dump_sim_1.bin', '2 MiB 덤프 바이트 동일, DONE_V 동일, CYCLES는 시뮬레이터 값(157,437과 157,433)과 나란히 기록', 'pynq/run_chip.py', '미실행', '', 'run_chip.py는 한 번도 실행된 적 없음'),
 ('V-B4', 'L5 보드', '보드', 'image_128과 image_512 실행(문맥 길이 128, 512에서 한 단계)', 'sim.cpp 기준 214,257과 382,970 cycle(125 MHz에서 약 1.7 ms와 3.1 ms, 계산값)', '위와 같은 세 가지 기준', 'docs/BOARD_BRINGUP.md step 4', '미실행', '', ''),
 ('V-B5', 'L5 보드', '보드', '결과 기록', 'cycle, 시간, 일치 여부를 PROGRESS.md와 P1_REPORT.md에 반영', '문서 갱신', 'docs/BOARD_BRINGUP.md step 5', '미실행', '', ''),
 # ---- gaps
 ('V-G1', '격차', 'RTL', '`assign` 안에서 함수가 인자가 아닌 변수를 읽는 패턴 전수 탐색', 'python3 -I fpga/xsim/func_scan.py <합성 작업 폴더> (files.tcl의 파일 전체)', '해당 패턴 없음', 'fpga/xsim/func_scan.py', '통과', '합성에 쓰이는 67개 파일의 함수 28개, DM과 acc 파일 29개의 함수 20개에서 모듈 신호를 읽는 함수 0건. 양성 대조: rd_ok 수정 전의 vfu.sv에서 rd_ok를 후보로 검출(assign 호출 2곳)', '텍스트 기반 휴리스틱이라 파서가 아님(패키지 파일은 제외, 구조체 멤버와 타입 이름 오탐은 제외하도록 보정). 후보 판정은 사람이 읽는 것을 전제로 함. 읽은 신호 이름이 rd_st_q까지 모두 나오지는 않음(rd_elem_q, rd_v_q만 표시)'),
 ('V-G2', '격차', 'RTL', '저장소 RTL의 `rd_ok` 수정 여부', '인자로 넘기거나 인라인한 뒤 회귀와 재합성 확인', 'reproduce quick 42/42 + 타이밍 영향 없음', 'acc/vfu.sv', '통과', '11-27 rd_ok를 저장소 RTL에서 인라인함. reproduce.sh quick 42/42 OK, xsim(FPU 표 패치만)이 끝까지 가서 157,433 cycle, 덤프 Verilator와 동일(수정 전에는 멈춤). 120 MHz(8.333 ns) 일반 빌드 배치배선 WNS +0.191 ns, TNS 0, 실패 끝점 0(E16)', '125 MHz 기준(V-M1 +0.249 ns)과 같은 클럭의 직접 비교는 아님. 가드와 관찰 레지스터가 같이 들어간 빌드의 결과이므로 rd_ok만의 영향은 분리하지 못함. 함수 형태(인자 전달)는 xsim 구문 오류로 불가, 직접 인라인으로 구현'),
 ('V-G3', '격차', 'RTL', '커버리지, 어서션, 형식 검증', '', '', '', '미실행', '현재 사용하지 않음', '도입 여부는 별도 결정'),
 ('V-G4', '격차', 'RISC-V', '15M 모델용 펌웨어와 RTL 주소 일반화', '15M 주소 맵대로 펌웨어와 RTL 파라미터 수정', '15M 시뮬레이션 통과', 'docs/15M_ADDRESS_MAP.md, acc/soc_chip.sv, acc/chip_axi_ddr_top.sv, gen/firmware_gen.c', '부분', 'RTL의 DDR 창 크기와 SRAM 크기가 매개변수가 되었고(E20), 펌웨어에 레이아웃 매크로(SB, KVB)와 KV_DDR이 있음. 260K로 검증. 15M 펌웨어와 시뮬레이션은 없음', '15M의 구성값(dim 288, hidden 768, 6층, vocab 32,000)은 stories15M.bin 헤더로 확인했으나 펌웨어는 260K 상수(64, 172, 5, ...)가 박혀 있음. 모델 파일과 범위 결정(D2) 대기'),
 ('V-G5', '격차', 'RTL', 'KV cache를 DDR에 두는 쓰기 경로', 'AXI write 경로 설계와 시험', 'CPU 저장 후 가속기와 CPU 읽기가 새 값을 보고, 260K 한 스텝이 칩 안 구성과 비트 일치', 'acc/axi_ext_wr.sv, acc/axi_ext_rd.sv (hold_i), acc/chip_axi_ddr_top.sv, gen/firmware_gen.c (KV_DDR)', '통과', '쓰기 경로 시험 통과(V-A6, V-A7). P2: ctx 1, 128, 512에서 로짓과 KV 10개 블록이 칩 안 구성과 비트 일치(E20), 120 MHz 합성 통과(V-M5, V-M6)', '한 스텝만 검증(연속 생성은 이 구조에서 미실행). 줄 단위 단일 beat 쓰기만. DDR 모델은 가정이고 보드 DDR은 미확인'),
 ('V-G6', '격차', 'RTL', '정수 lane(I2: int8×int8 MAC + 활성화 양자화)', '고정소수점 C 기준부터 새로 시작', '', '', '미실행', '', '별도 세션에서 진행하기로 결정'),
 ('V-G7', '격차', '도구', '이전 xsim 불일치에서 패치별 기여 분리', '같은 이미지로 전체 칩 xsim을 (A) 패치 없음, (B) rd_ok 인라인만, (C) FPU 표 패치만으로 실행(MAXCYC=600000, 40분 상한)하고 DONE과 덤프를 비교', '각 패치의 효과 정량화', 'fpga/xsim/run_xsim.sh, xsim_workaround.py (XW), .scratch/vg7.sh', '통과', 'A 패치 없음: 600,000 cycle까지 DONE 없음. B rd_ok만: DONE 149,074 cycle, 덤프 5,718 바이트 다름. C FPU 표만: 600,000 cycle까지 DONE 없음. 두 패치 모두(E04): 157,433 cycle, 덤프 일치', '멈춤은 rd_ok, 틀린 값은 FPU 표 때문으로 분리됨(E13). 실행 중 도구 오류 발견: 환경변수가 Windows vivado에 전달되지 않아 MAXCYC가 적용 안 됨, plusargs.txt로 수정'),
 ('V-D3', '격차', 'RTL', '펌웨어 출력 채널과 코어 관찰 레지스터', 'acc/tb_dbgregs: 펌웨어가 0x2000_0010에 3번 쓰고 종료(시나리오 0), 3번 쓴 뒤 불법 명령어 실행(시나리오 1). 보드 최상위 시뮬레이션이 출력하는 DBGREGS 줄 확인', '출력 값과 횟수, 불법 명령어에서 trap_cnt 1과 trap_pc가 불법 명령어 근처, 정상 종료는 trap_cnt 0', 'acc/tb_dbgregs/run_test.py, acc/chip_axi_top.sv (0x200_0040..)', '통과', '시나리오 0: out=0xabcd0003, out_cnt=3, trap_cnt=0, DONE. 시나리오 1: trap_cnt=1, trap_pc=0x010000f8(불법 명령어 0x010000f0의 8바이트 앞), last_pc=0x01000000, fetch_cnt 계속 증가. 정상 펌웨어(image_1): out_cnt=0, trap_cnt=0. 기본 cycle과 덤프 불변', '합성 타이밍 영향 미확인(주소는 먼저 레지스터에 담도록 구현함). trap_pc는 프리페처가 앞서 가므로 근사값. 보드에서는 실행하지 않음. 실험 E16'),
 ('V-D1', '격차', 'RTL', 'RISC-V 디버그 모듈과 JTAG(DM_EN)', 'dbg/tb_dm: JTAG 핀 구동으로 IDCODE, dmactive, 실행 중 6번 halt와 레지스터 읽기/쓰기, resume, 끝까지 실행 후 덤프 비교', '모든 확인 통과, 덤프는 cycle 워드 외 동일, 변이 시험 검출', 'dbg/, acc/soc_chip.sv, dbg/tb_dm/run.sh', '통과', '모든 검사 통과(IDCODE, DTMCS, 6회 halt/resume, x5 쓰기 복원), 덤프 차이는 0x1aff00과 0x1ad000 두 워드(cycle), 변이 시험 검출. 기본 빌드(DM_EN=0)는 image_1/128/512 cycle과 덤프 불변', '단일 스텝 4회, 하드웨어 breakpoint(재개 직후, 그리고 실행하다가 도달하는 주소), ebreak(이미지에서 c.lui를 c.ebreak로 교체)는 통과. BSCANE2 변형은 시뮬레이션 불가(합성만), OpenOCD 연결, 가속기 동작 중 중간 메모리 비교는 미확인. SBA는 오류 응답. 실험 E14, docs/DEBUG_MODULE.md'),
 ('V-D2', '격차', '타이밍', 'DM 포함 합성(OOC, chip_axi_top, DM_BUILD)', 'DM=1 PERIOD=<ns> fpga/run_chip.sh <dir> DM_BUILD', 'WNS, WHS >= 0', 'fpga/run_chip.sh, fpga/prepare.py (DM=1), fpga/synth.tcl (DM_BUILD)', '통과', '120 MHz(8.333 ns), 현재 RTL(보호, 관찰 레지스터, 코어 클럭 게이트 직결, imem 포트를 rst_ni로 선택, 실제 JTAG TAP): WNS +0.752 ns, TNS 0, 실패 끝점 0, WHS +0.010, LUT 60,355, 레지스터 22,269(E17). 수정 전 같은 클럭은 WNS -3.114 ns로 실패(E16). DM 없는 빌드는 WNS +0.673 ns(통과)', 'OOC 합성이며 보드 PS 연결 구현이 아님. 직결한 클럭 게이트와 실제 JTAG 핀은 보드에서 확인하지 않았고(JTAG 구동은 D8로 결정: PS EMIO GPIO, 구현과 OpenOCD 접속 미확인), 클럭 게이트 직결은 시뮬레이션에 쓰이지 않음. 한 번의 통과이며 imem 포트 선택 변경의 기여는 분리하지 못함'),
 # ---- new tests (gaps found in the block-by-block review)
 ('V-F1', '격차', 'FPU', 'FPU 경계값 벡터(subnormal, Inf, NaN, ±0)', '17개 특수 피연산자의 모든 쌍을 ADD, SUB, MUL, DIV, 비교에, 특수값을 SQRT, I2F, F2I에 입력(1,494개). NaN 결과는 정규 NaN 0x7fc00000, F2I는 포화 규칙', 'RISC-V F 규칙의 기대값과 비트 일치', 'fpga/xsim/fpu_vectors.py (edge-*)', '통과', 'xsim RTL, 네트리스트, Verilator RTL(AFTER, DISTRIBUTED) 모두 3896/3896. 변이 시험(SUB→ADD 등 4건)이 모두 검출됨', '예외 플래그는 비교하지 않음(V-F2)'),
 ('V-F2', '격차', 'FPU', 'FPU 예외 플래그(rflags) 비교', 'fpga/xsim/run_fpu_verilator.sh: 3,896개 벡터의 플래그를 호스트 IEEE 연산(fpu_flags_expect.c)과 비교', '플래그 일치, 변이 시험에서 검출', 'fpga/xsim/fpu_flags_expect.c, fpu_flags_compare.py, fpu_verilator.cpp', '통과', '4개 구성(AFTER, DISTRIBUTED 각각 한 개씩과 stream) 모두 3,896/3,896 일치. 플래그 5종이 모두 기대값에 포함(NV 256, DZ 20, OF 30, UF 41, NX 많음). 변이 3종(전부 0, 비트 뒤집기, 기대값 변조) 모두 검출(E27)', '기대값은 x86 SSE 동작 기준(RISC-V 기준 구현과는 비교 안 함). RNE와 F2I의 RTZ만. 펌웨어가 fflags를 읽는 CSR 경로와 가속기 FPU의 플래그는 대상 아님'),
 ('V-F3', '격차', 'FPU', '펌웨어가 쓰지만 벡터에 없던 연산: SUB(fsub.s), F2I(fcvt.w.s, RTZ), 비교(flt.s, RTZ)', '정상 범위 SUB 300, F2I 300, FLT 400(무작위, 동일 값, 이웃 값)을 numpy와 비교. 펌웨어는 FMA, fmin, fmax를 쓰지 않음(fw.dis 0건)', '일치', 'fpga/xsim/fpu_vectors.py', '통과', 'xsim RTL, 네트리스트, Verilator RTL 모두 일치', 'fw.dis 사용 횟수: fsub 36, flt 27, fcvt.w.s 1'),
 ('V-F4', '격차', 'FPU', 'FPU 연속 요청(back-to-back, 파이프라인 중첩)', '같은 연산 그룹(ADDMUL, DIVSQRT, NONCOMP, CONV)의 요청을 gnt가 허용하는 매 cycle 입력하고 결과를 순서대로 수집(발행과 수집을 분리한 fork)', '순서 보존, 값 일치, 요청 없는 결과 0', 'fpga/xsim/fpu_verilator.cpp(stream), fpga/xsim/tb_fpu.sv(STREAM)', '통과', 'Verilator RTL(AFTER, DISTRIBUTED), xsim RTL, xsim 합성 네트리스트 모두 3896/3896, 요청 없는 결과 0. ADDMUL, NONCOMP, CONV 1.00 cycle/op, DIVSQRT 13.4 cycle/op. 합성 네트리스트는 그룹마다 1 cycle 길고 동시 진행이 1 더 많음(1,771→1,772 cycle, 3→4)', '서로 다른 그룹 사이 중첩은 시험하지 않음. 네트리스트의 1 cycle 차이 원인은 미확인(가설: 시험대 샘플 시점, 실험 E09)'),
 ('V-R1', '격차', 'RISC-V', '코어 ISA 적합성(펌웨어가 쓰는 RV32IMFC 부분집합)', 'riscv-arch-test 2.7.4의 I, M, C, F 시험을 CPU 시뮬레이터에서 실행해 참조 서명과 비교(isa_conf/run_isa.py)', '서명 일치', 'isa_conf/run_isa.py, isa_conf/model_test.h, isa_conf/link.ld', '부분', '219개 중 218개 통과(I 37 + PASS-PATCHED 1, M 8, C 26, F 146). C/cebreak-01은 시간 초과. 변이(add를 sub로, fadd를 fsub로) 모두 검출(E28)', 'cebreak-01은 원인 미규명(코어 문제인지 시험 환경인지 구분 못 함). jalr-01은 소스의 la x0 한 줄을 바꿔서 통과(PASS-PATCHED). 특권 동작(trap, 인터럽트, CSR)은 시험하지 않음. 시험 모음은 저장소 밖에 있고 사용자가 내려받아야 함'),
 ('V-A1', '격차', 'RTL', 'GEMV, VFU 버퍼 한계 경계', 'GEMV 모드 D: 한계(n 또는 d = XBUF/YBUF)와 초과(+1, +8, 2배, 양쪽 동시)를 하나씩 실행해 소프트웨어 기준과 비교. VFU softmax, divsoftmax, softmax2: 청크 길이 512, 513, 520, 1024. 11-27 이후 초과 시작은 거부되므로 판정은 acc/tb_conc 시나리오 5, 6', '한계 안은 일치, 초과는 정의된 동작(오류 신호 또는 안전한 거부)', 'w8/overlimit.sh, vfu/overlimit.sh, acc/tb_conc/run_test.py (시나리오 5, 6)', '통과', '11-23: 한계 안 통과, 초과는 전부 조용히 틀림(GEMV 512 빌드 7/7, 1024 빌드 6/6, VFU 513 불일치 3,115, 520 5,887, 1024 12,279). 11-27 RTL 보호 추가 후: GEMV N=513 시작 거부(STATUS bit1), D=513 거부, VFU n=513 거부, 각 거부 뒤 정상 시작은 수락되고 오류가 지워지며 결과 일치(시나리오 5, 6 통과)', '초과 값은 513 한 점만 시험(조건은 단조 비교). w8/overlimit.sh, vfu/overlimit.sh는 보호 추가 후 다시 돌리지 않음(이제 출력이 쓰이지 않아 불일치가 정상). 15M 빌드(XBUF 1024)는 미시험. 펌웨어가 STATUS bit1을 확인하는 코드는 아직 없음. 실험 E16'),
 ('V-A2', '격차', 'RTL', 'AXI 외부 읽기 경계: 4 KB 경계, 슬레이브 지연·정지·beat 간격, 오류 응답', '무작위 AXI 슬레이브(ready 확률 1/0.5/0.1과 긴 정지, 지연 0~200 cycle, R beat 간격)에 가속기 line 요청(4 KB 경계 걸침, 긴 연속, 점프, 반복, 내림차순)과 CPU word 읽기를 섞어 입력. 오류 주입 시험은 한 beat에 SLVERR/DECERR', '매 cycle 프로토콜 검사 통과(16 B 정렬, 4 KB 비횡단, arlen≤MAXB, AR 안정, TD, CRED+1), 응답 데이터가 주소 해시와 일치, 오류 시 err_o 설정 후 리셋으로 해제', 'acc/tb_axi_ext_rd/run.sh, checks.sh', '통과', '5개 구성(MAXB/CRED/TD = 16/48/8, 8/16/2, 4/8/2, 32/48/8, 48/63/4) × 일반 21 seed(약 10.8만 line, 6,562 CPU 읽기, burst 약 2.4만) + 오류 주입 11 seed 모두 PASS. 변이 5건(4 KB 검사, 오류 플래그, 크레딧, CPU word 선택, TD 한도 제거)을 모두 검출', '구성 제약(시험으로 확인): CRED ≥ MAXB(아니면 deadlock), TD는 2 이상의 2의 거듭제곱(TD=1, 3, 6은 응답이 밀림). 마스터 쪽 백프레셔는 rready=1이라 없음. 오류 정책은 현재 동작(sticky 플래그, 실행 계속)을 확인한 것이고 더 엄격한 정책 여부는 결정 대기(D7). 전체 칩에서의 오류 주입은 미시험'),
 ('V-A3', '격차', 'RTL', 'CPU, GEMV, VFU 동시 메모리 접근 충돌', '펌웨어 시험(acc/tb_conc): 호출 전에 GEMV(256×128 int8), VFU softmax(512), CPU 계산을 각각 블로킹으로 측정(보정)한 뒤 시나리오를 시뮬레이터 실행 하나씩. 1 GEMV 중 CPU 계산, 2 VFU 중 CPU 계산, 3 GEMV 실행 중(⅓ 지점) VFU 시작, 4 VFU 실행 중(⅓ 지점) GEMV 시작, 5와 6은 한계 초과 시작(V-A1)', '1, 2: 결과가 순차 실행과 동일하고 실제로 겹침. 3: VFU 시작이 거부되고 GEMV는 정상 완료, VFU 데이터 불변. 4: 직렬화되어 정상', 'acc/tb_conc/run_test.py, test_conc.c', '통과', '1, 2 통과(불일치 0, 겹침 확인). 4 정상(직렬화). 3: 11-24에는 GEMV가 멈추고 결과 훼손(GEMV 128/128, VFU 508/512 틀림); 11-27 보호 추가 후 VFU 시작 거부(VFU STATUS bit1, err 0x2), GEMV 128/128 일치, 시간 초과 없음, VFU 데이터 변경 0워드. 보호를 막은 변이 시험은 GEMV 128/128 틀림, 시간 초과, VFU 데이터 512워드 변경으로 FAIL(검출)', '펌웨어가 busy를 먼저 확인하므로 정상 사용에서는 거부가 일어나지 않음(회귀 42/42 불변). CPU가 거부를 확인하는 코드는 아직 없음. 실험 E10, E16'),
 ('V-A6', '격차', 'RTL', 'axi_ext_wr 단위 시험: 무작위 저장, 줄 결합, AXI 지연, 순서 성질', 'acc/tb_axi_ext_wr/run.sh (6 시드, 시드당 20만 사이클)', 'busy_o = 0인 모든 사이클에서 메모리 = 이전 저장의 기준 모델, 끝에서 메모리 일치, err 0', 'acc/tb_axi_ext_wr/, acc/axi_ext_wr.sv', '통과', '6 시드 PASS, 순서 검사 5,849 ~ 123,728회, 위반 0, 저장 1.86 ~ 2.29개당 AXI 쓰기 1회. 변조 2종(busy_o에서 B 대기 구간 제거, 열린 줄 제거)이 모두 위반으로 잡힘', '메모리 모델은 B 응답 시점에 반영(AXI가 보장하는 가장 약한 순서). 처음 모델은 AW와 W 수락 즉시 반영해서 B 대기 변조를 못 잡았음(E19). 단일 beat 쓰기만'),
 ('V-A7', '격차', 'RTL', 'CPU 저장 직후 가속기와 CPU 읽기: 쓰기 후 읽기 순서 (시스템)', 'python3 acc/tb_kvwr/run_test.py (SIM_DDR_WLAT 20과 300), 변조 빌드 HOLD_EN=0', '보류 켬: QK, AV, CPU 되읽기 불일치 0. 보류 끔: 실패', 'acc/tb_kvwr/, acc/chip_axi_ddr_top.sv (HOLD_EN)', '통과', '64회 반복(K 행, V 행 저장 직후 QK와 AV, 단어 저장 직후 CPU 되읽기, 반단어 저장 포함). 보류 켬: 쓰기 지연 20과 300 모두 PASS. 보류 끔: 지연 20에서 되읽기 64 불일치, 지연 300에서 QK 64, AV 436, 되읽기 64 불일치', '한 이미지와 한 메모리 모델(DDR 읽기 데이터를 AR 수락 시점에 확정, 쓰기는 B 시점에 반영). 보드 DDR의 순서는 미확인. 앞 버전 시험들은 변조를 못 잡았음(E19)'),
 ('V-M7', 'L3 타이밍', '타이밍', 'DM 포함 정식 빌드의 클럭 스윕 133, 143, 150 MHz (OOC, 현재 RTL)', 'DM=1 PERIOD=<ns> fpga/run_chip.sh <dir> DM_BUILD', 'WNS, WHS ≥ 0', 'fpga/run_chip.sh, fpga/prepare.py (DM=1)', '부분', '133 MHz(7.5 ns) 통과 WNS +0.129 ns. 143 MHz(7.0 ns) 근소 미달 WNS -0.049 ns(끝점 5개). 150 MHz(6.667 ns) 미달 WNS -0.155 ns(끝점 158개). 세 점 모두 최악 경로는 SRAM의 URAM288에서 시작', '각 점 한 번의 합성, EXPLORE 없음, OOC. 7.5 ns는 첫 실행이 절전으로 추정되는 6시간 멈춤으로 실패해 재실행(E21). 133 MHz와 143 MHz 사이의 한계는 미측정'),
 ('V-M5', 'L3 타이밍', '타이밍', 'DDR top + 쓰기 마스터 120 MHz (OOC)', 'WITH_DDR=1 TOP=chip_axi_ddr_top PERIOD=8.333 fpga/run_chip.sh', 'WNS, WHS ≥ 0', 'fpga/run_chip.sh, fpga/prepare.py (WITH_DDR=1)', '통과', 'WNS +0.164 ns, WHS +0.019, 실패 끝점 0, LUT 59,532, 레지스터 21,833, URAM 32, BRAM 7, DSP 93. axi_ext_wr는 LUT 234, 레지스터 634. 최악 경로는 CPU의 FPU 내부', '125 MHz의 V-M2(WNS +0.155 ns, LUT 59,272)와는 클럭과 RTL이 달라 직접 비교가 아님. DM은 포함하지 않은 빌드. 한 번의 통과'),
 ('V-P5', 'L2 통합', '성능', 'KV를 DDR에 둔 비용: 가중치만 DDR 대 P2 구성(전체 이미지 실행 사이클)', 'python3 acc/tb_p2/run_p2.py 와 이전 구성(obj_axi_ddr)을 SIM_DDR_LAT 40과 80에서', '비용을 숫자로 얻음(합격 기준 없음)', 'acc/tb_p2/run_p2.py', '통과', '지연 40: +3.0 / +3.5 / +4.0 %(ctx 1 / 128 / 512). 지연 80: +3.3 / +6.3 / +11.4 %', 'DDR 모델 가정. 한 번의 측정(결정적)'),
 ('V-M6', 'L3 타이밍', '타이밍', 'DDR top P2 구성(DDR 창 2 MiB, SRAM 128 KiB, 쓰기 마스터) 120 MHz (OOC)', 'WITH_DDR=1 TOP=chip_axi_ddr_top PERIOD=8.333 fpga/run_chip.sh <dir> DDR_WIN:2097152 SRAM_LINES:8192', 'WNS, WHS ≥ 0', 'fpga/run_chip.sh', '통과', 'WNS +0.442 ns, WHS +0.019, 실패 끝점 0, LUT 59,255, 레지스터 21,826, URAM 4, BRAM 7, DSP 93', 'OOC, DM 미포함, 한 번의 통과'),
 ('V-S2', 'L3 타이밍', '기능', 'DDR top P2 구성의 Vivado xsim(RTL, AXI4-Lite 적재, SV DDR 모델)', 'fpga/xsim/run_xsim_ddr.sh .scratch/p2/image_1.bin', '로짓과 KV 캐시가 Verilator와 동일', 'fpga/xsim/tb_ddr.sv, run_xsim_ddr.sh', '통과', 'xsim(RTL, 120 MHz 클럭 주기, ctx 1 이미지): TB DONE run_cycles=209178, AXI 쓰기 80회(bad 0), 로짓 equal, KV 캐시 equal, 전체 덤프에서 Verilator와 다른 바이트 4개(사이클 워드)', 'ctx 1 이미지만. 합성 후 네트리스트(V-S1)는 아님. 시험대의 DDR 모델은 SV로 새로 쓴 것(Verilator 모델과 규칙은 같음)'),
 ('V-C1', 'L2 통합', '기능', 'FPGA용 직결 클럭 게이트(fpga/cv32e40p_clock_gate_fpga.sv)의 시뮬레이션', '매니페스트의 래치 모델을 직결 파일로 바꿔 soc_chip을 빌드하고 같은 이미지 3개를 실행', '덤프와 사이클이 래치 모델과 동일', '.scratch/check_fpga_clock_gate.sh (FPU_MANIFEST 지원은 build_sim.sh)', '통과', 'ctx 1, 128, 512에서 덤프 동일, 사이클 동일(157,437 / 214,257 / 382,970)', 'Verilator(soc_chip) 수준. xsim과 보드에서는 미확인. wfi가 없는 펌웨어라 게이팅 동작(잠들기와 깨우기)은 시험하지 않음'),
 ('V-N2', 'L2 통합', '수치', '15M 모델 파일 점검과 호스트 기준 실행(P4 첫 단계)', 'm15/ref15.c를 stories15M.bin으로 실행', '모델 헤더 구성값 확인, 탐욕 생성이 이야기 전개로 나옴', 'm15/ref15.c', '통과', '구성 dim 288, hidden 768, 6층, 6헤드, vocab 32,000, seq 256. 토큰 9038 2501 263 931 ...(Once upon a time ...), 24스텝 0.85초', '공개 해시와 대조하지 않음, 토크나이저로 번호를 텍스트로 바꾸어 확인하지 않음, fp32만'),
 ('V-N3', 'L2 통합', '수치', '15M의 int8 가중치 정확도(호스트 모델, 토크나이저 없이)', 'python3 m15/eval15.py stories15M.bin 255', 'nll_delta <= 0.01, argmax 일치 >= 0.97 (D1, 11-29 확정)', 'm15/eval15.py, w8/make_run_w8.py', '통과', 'nll_delta +0.0008, argmax 일치 0.995, 로짓 상대 L2 0.0219 (프롬프트 4개 x 255스텝)', 'D1은 사용자 결정 전. 프롬프트가 토큰 번호 목록 4개이고 fp32 탐욕 스트림이라 실제 말뭉치가 아님. KV와 임베딩은 fp32'),
 ('V-N4', 'L2 통합', '수치', '15M의 Option A 수치(exp2q softmax/SiLU)와 숨은 260K 상수 OPTA_K', 'python3 m15/eval15.py stories15M.bin 255 k48 (대조: 인자 없이)', 'Option A가 fp32와 같음(nll_delta 약 0)', 'm15/make_opta15.py, opta/exp2q.h', '통과', 'OPTA_K가 260K 값이면 nll_delta +0.7718, argmax 0.644(실패). head_size 48 값이면 +0.0000, 1.000, 로짓 상대 L2 약 0(통과). 하드웨어 구성(Option A + int8, K48): +0.0008, 0.995', '펌웨어 상수만 바꾸면 되고 RTL 변경은 없음(OPTA_K는 VFU의 런타임 스칼라). vfu_exp2 RTL의 [-8, -0.5] 밖 범위 동작과 15M의 softmax 인자 범위는 미확인. 호스트 모델 결과이며 RISC-V나 RTL 실행은 아님'),
 ('V-P4', 'L2 통합', 'DDR', '로짓을 DDR 배열에 남기는 청크 분류기(-DLOGITS_DDR), 260K', 'P2_LOGITS=1 python3 acc/tb_p2/run_p2.py 1 128 512', '로짓과 KV가 기존 결과와 비트 일치, 변이에서 실패', 'gen/firmware_gen.c, acc/tb_p2/run_p2.py', '통과', '세 컨텍스트 로짓 일치, KV 차이 0/10, 변이(LOGB 어긋남)는 실패, 사이클 +4.8 %(ctx 1) ~ +2.0 %(ctx 512)', 'W8 청크 매크로는 실행하지 않음. 15M 비용은 외삽(어휘 32000: 토큰당 약 52만 사이클, 미측정)'),
 ('V-P5', 'L2 통합', 'DDR', 'int8(W8) 청크 분류기와 DDR 로짓 배열, 260K', 'python3 acc/tb_p2/run_p5_w8.py 1 128', '한 번 호출 결과와 로짓 비트 일치, 변이에서 실패', 'gen/firmware_gen.c, acc/tb_p2/run_p5_w8.py', '통과', 'ctx 1과 128 로짓 일치, LCH=96(나머지 청크)도 일치, 변이는 실패, 사이클 +3.7~5.1 %', '기준은 같은 펌웨어의 한 번 호출 결과(호스트 모델 아님). ctx 512와 15M은 미실행'),
 ('V-A4', '격차', 'RTL', '가속기 레지스터 인터페이스 경계: busy 중 쓰기, 잘못된 CTRL 값', 'python3 acc/tb_a4/run_test.py (6 시나리오: GEMV와 VFU 각각 실행 중 쓰기와 두 번째 시작, 시작 비트 없는 CTRL, 미정의 오프셋)', '실행 중 쓰기와 두 번째 시작은 무시되어 결과와 사이클이 보정 실행과 같고, 시작 비트 없는 CTRL은 시작하지 않고, 미정의 오프셋 쓰기는 영향이 없음', 'acc/tb_a4/, acc/gemv_acc.sv, acc/vfu.sv', '통과', '6 시나리오 모두 PASS(결과 불일치 0, 실행 중 사이클 차이 -3 ~ +4, 되읽기 불일치 0, 오류 비트 0). 변조(gemv_acc에서 실행 중 쓰기를 허용)에서 시나리오 1이 FAIL(결과 16개 불일치)', 'MMIO 창(0x30000000 ~ 0x3000007F) 밖의 접근은 외부 데이터 포트로 가며 Verilator 시뮬레이터가 미할당 주소에서 멈춤(시험하지 않음). 의도한 동작은 RTL의 IDLE 조건에서 읽었고 문서화된 규격은 아님. VFU 변조는 하지 않음'),
]

# registry of the NEW tests (rows V-F1.. in ROWS): priority, work estimate (ESTIMATE, not measured), prerequisite decision, last update.
# Status and result text are taken from ROWS (single source). Update the ROWS entry (status, evidence) when a result comes in and the date in NEW_META, then rerun this script.
NEW_META = {
 'V-DP29': (1, '합성image·CPU전송검사; 실제연결/연산ABI미구현', '소유자 go: PR53 후속 사전배치/scale/COPY계약', '2026-12-10'),
 'V-DP35': (1, '표집 완료(상한 추정); down_proj·라우팅 가중 없음', '소유자 승인(2026-12-10, 약 160 MB 표집)', '2026-12-10'),
 'V-DP34': (1, '깊은 층 표본 비교 완료; 표본 6텐서·task 정확도 없음', '소유자 승인(2026-12-10, 302 MB 다운로드 포함)', '2026-12-10'),
 'V-DP33': (1, 'E4M3 scale 구현·정수 상한 검증 완료; 곱셈기 면적 미검토', '소유자 결정(2026-12-10)에 따른 구현', '2026-12-10'),
 'V-DP32': (1, '실제 가중치 6텐서 비교 완료; 깊은 층·task 정확도 없음', '소유자 승인(2026-12-10, 302 MB 다운로드 포함)', '2026-12-10'),
 'V-DP31': (1, '합성 데이터 수치 기준 완료; 실제 가중치·GPU 일치 없음', '소유자 승인(2026-12-10, 수치 기준 모델)', '2026-12-10'),
 'V-DP30': (1, '이론 완료; 실측 링크 대역·expert 인기도 없음', '소유자 승인(2026-12-10, GPU 없이 가능한 분석)', '2026-12-10'),
 'V-DP28': (1, '이론 민감도 완료; 실측 라우팅·링크 지연 없음', '소유자 분석 3건 승인(2026-12-10)', '2026-12-10'),
 'V-DP27': (1, 'offline 형식/port/phase 모델; 물리 구현 미착수', '소유자 go: PR50 후속 형식/packing/phase 확장', '2026-12-10'),
 'V-DP26': (1, '원본 config/index/헤더 대조 완료(shard 6/213); 모델링코드·가중치 미대조', '소유자 원본 파일 취득 승인', '2026-12-10'),
 'V-DP25': (1, 'C 후보·대표tile software mapping; RTL 미착수', '소유자 go: FP8×FP8보완/P0첫기준/대표mapping', '2026-12-10'),
 'V-DP23': (1, '실측속성+조건부자원계산; 원본커널 미실행', '소유자 RTX3060 설치 전 BF16점검 승인', '2026-12-09'),
 'V-DP24': (1, '이론 모델·사전등록 보정 불합격; 연산항/DDR5 미검증', '소유자 Qwen 정적 profile 지시서 go', '2026-12-09'),
 'V-DP22': (1, '수치 경계·폭·반례 분석; R02 미완료', '소유자 합성 보류·Profile 우선', '2026-12-09'),
 'V-B6': (1, 'RTL/P2/BD 준비 검증; 실제 보드 미실행', '소유자 합성 지시; host 메모리 확보 후 실행', '2026-12-09'),
 'V-DP21': (1, 'AXI backend+연결 RTL simulation; SoC 미통합', '소유자 go: E49 standalone7파일+시험기 구현 승인', '2026-12-08'),
 'V-DP20': (1, 'backend 포트/명세 검사; RTL 미구현', '소유자 go: 전송부 범위 명세', '2026-12-08'),
 'V-DP19': (1, '독립 제어 RTL 검증; DMA/SoC 미통합', '소유자 go: E47 R0-F 구현 승인', '2026-12-08'),
 'V-DP18': (1, '범위 검토/legacy확인; 새R0RTL 미구현', 'R0범위검토go; 새RTL착수 전', '2026-12-08'),
 'V-DP17': (1, '논리DAG/ABI/control검사; 실제실행 미검증', '초안/검사기go; 신규RTL착수 아님', '2026-12-08'),
 'V-DP16': (1, '결정자료 산술완료; 목표/tier/실비용 미정', 'A유지·추가분석go; 목표/가격/RTL승인 아님', '2026-12-08'),
 'V-DP15': (1, '통합 계산 완료·A선택; 실제구현 미검증', '자율분석go·A선택; RTL/새취득승인 아님', '2026-12-08'),
 'V-DP14': (1, '선택버퍼 lifetime/주소 검증; 물리구현 미검증', '승인cache 읽기·자체계산만; GPU연기', '2026-12-08'),
 'V-DP13': (1, '산술/장부 보완; 실제 trace·전체peak 미검증', 'GPU대조 연기; 승인cache 읽기만', '2026-12-08'),
 'V-DP12': (1, '대조 준비 통과; 실제 GPU 미실행', '승인 cache 재사용; 새취득/설치 없음', '2026-12-08'),
 'V-DP11': (1, '독립 후보 통과; GPU/모델/RTL 미검증', '승인 cache7개 읽기만; 새 취득/설치 없음', '2026-12-07'),
 'V-DP10': (1, '정적 대조 완료; 수치/runtime 미검증', 'source7개 107164 B 사용자 승인', '2026-12-07'),
 'V-DP9': (1, '준비 완료; 후속 E39 정적확인', 'AGENTS.md21 범위 E39 승인취득', '2026-12-07'),
 'V-DP8': (1, '초안/계산 완료; 시스템 미검증', '소유자 목표·계층 결정 전 RTL 보류', '2026-12-07'),
 'V-DP7': (1, '계산 완료; 실제 공급 미검증', 'Profile 우선; 신규 RTL 보류', '2026-12-07'),
 'V-DP6': (1, 'host C 완료; RTL 미검증', 'Profile 우선; 신규 RTL 보류', '2026-12-07'),
 'V-DP5': (1, '계산 완료; 수치/RTL 미검증', 'Profile 우선; 신규 RTL 보류', '2026-12-07'),
 'V-DP4': (1, '— (측정 완료)', 'Profile 우선; 기존 RTL만 사용', '2026-12-06'),
 # id: (priority, estimate, prerequisite / decision, last update)
 'V-DP2': (1, '— (측정 완료)', 'Profile 우선 지시; 기존 RTL만 사용', '2026-12-06'),
 'V-DP3': (1, '— (측정 완료)', 'P2 기존 파라미터; 신규 RTL 없음', '2026-12-06'),
 'V-F3': (1, '0.5일', '없음', '2026-11-23'),
 'V-F1': (2, '0.5일', '없음', '2026-11-23'),
 'V-F4': (3, '0.5일(xsim 포함 1일)', '없음', '2026-11-24'),
 'V-A2': (2, '1일', '없음(오류 정책은 현재 동작을 확인, 변경 여부는 결정 D7)', '2026-11-23'),
 'V-A1': (3, '0.5일', '확인 결과: 하드웨어는 막지 않음(조용한 오류). 어서션 추가는 결정 D7', '2026-11-23'),
 'V-A3': (3, '1일', '없음(가속기끼리 겹침의 하드웨어 보호 여부는 결정 D7)', '2026-11-24'),
 'V-F2': (4, '1일', '플래그 기준 구현 선택(softfloat 등)', ''),
 'V-A4': (4, '0.5일', 'busy 중 쓰기 등 정의되지 않은 동작의 정책', ''),
 'V-R1': (5, '1~2일', '툴체인과 riscv-arch-test 환경 준비', ''),
}

# block-by-block review: what each block is checked for, how, and where it is still open
# (block, item, what is checked, coverage, evidence/location, linked IDs)   coverage: 확인 / 간접 / 없음 / 제외
BLOCKS = [
 ('FPU', 'ADD, MUL', 'numpy float32(정확한 반올림)와 비트 일치', '확인', 'fpga/xsim/fpu_vectors.py, 각 300 이상 + 경계값', 'V-T1'),
 ('FPU', 'DIV, SQRT', '위와 동일', '확인', '같은 벡터 파일', 'V-T1'),
 ('FPU', 'I2F(정수→실수)', '부호 있는 정수 200개', '확인', '같은 벡터 파일', 'V-T1'),
 ('FPU', '반올림 모드', 'RNE(연산), RTZ(F2I, 비교)', '간접', '펌웨어가 쓰는 모드만. RDN, RUP, RMM은 시험하지 않음', ''),
 ('FPU', '피연산자 범위', 'subnormal, Inf, NaN(조용한/신호), ±0, 최대·최소 정규수', '확인', '경계값 1,494개, xsim RTL, 네트리스트, Verilator 모두 일치', 'V-F1'),
 ('FPU', '예외 플래그(rflags)', '플래그 비교', '있음(11-30)', '3,896개 벡터, 4개 구성 일치(E27)', 'V-F2'),
 ('FPU', 'SUB, F2I, 비교(펌웨어가 쓰는 연산)', 'numpy와 RISC-V 규칙 기준 일치', '확인', 'fw.dis: fsub 36, flt 27, fcvt.w.s 1 사용. 3곳 시뮬레이터 모두 일치', 'V-F3'),
 ('FPU', 'FMA, fmin, fmax', '펌웨어가 쓰지 않음', '제외', 'fw.dis 0건', ''),
 ('FPU', '지연(latency)', 'FPU_LAT 0과 4에서 동작', '간접', 'D1(0), D2(4) 설정 회귀', 'V-I1'),
 ('FPU', '연속 요청 핸드셰이크', 'req→gnt→rvalid 중첩, 결과 순서', '확인', 'Verilator RTL, xsim RTL, 합성 네트리스트 모두 3896/3896(네트리스트는 1 cycle 길게 보임, E09)', 'V-F4'),
 ('FPU', '합성 후 네트리스트', '같은 벡터', '확인', '3,896/3,896', 'V-T1'),
 ('RISC-V 코어', '명령 I, M, F, C', '펌웨어가 쓰는 범위 실행', '간접', 'HOLD 회귀, E2E 덤프 일치', 'V-I1, V-I4'),
 ('RISC-V 코어', '부팅', '_start, bss 초기화, imem 0x0100_0000', '간접', 'chip sim, xsim 실행', 'V-I1, V-I8'),
 ('RISC-V 코어', 'CSR', 'mstatus FS, mcountinhibit, mcycle', '간접', '시작 코드에서 사용', ''),
 ('RISC-V 코어', '트랩', '예기치 않은 예외', '간접', 'sim.cpp가 TRAP mepc를 감지해 중단', ''),
 ('RISC-V 코어', '데이터 포트', '바이트 마스크, 크기, 정렬', '간접', 'xsim과 Verilator trace가 9,910 cycle까지 4,462 이벤트 동일', 'V-I8'),
 ('RISC-V 코어', '스택', '최소 스택 주소', '간접', '실행 로그의 min_stack_write', ''),
 ('RISC-V 코어', '외부 인터럽트', '사용하지 않음', '제외', '', ''),
 ('RISC-V 코어', 'ISA 적합성(riscv-arch-test 등)', '명령 하나하나', '있음(12-01)', 'I, M, C, F 218/219 통과, 특권 동작 제외(E28)', 'V-R1'),
 ('가속기', 'GEMV 모드 A(fp32)', '온칩과 DDR에서 일치', '확인', '', 'V-I5, V-I6'),
 ('가속기', 'GEMV 모드 D(int8 + scale)', '무작위 366건, 불일치 0', '확인', 'w8/test_w8_gemv.c', 'V-U3'),
 ('가속기', 'GEMV 15M 형태, pre-tiled(bit2)', '일치', '확인', '', 'V-U4, V-U5'),
 ('가속기', 'GEMV 행 stride 16 B 배수, scale 16 B 라인 적재', '오류 없이 동작', '확인', 'LOADS 상태 수정 후 비트 비교', ''),
 ('가속기', 'GEMV, VFU 버퍼 한계', '한계 안 일치, 한계 초과 시 동작', '확인', '한계 안 통과(버퍼 512, 1024 빌드). 초과는 조용히 틀림(오류 신호, 어서션 없음). 실험 E08', 'V-A1'),
 ('가속기', '레지스터 인터페이스', 'CTRL, W_ADDR, SC_ADDR, busy 폴링', '간접', '펌웨어가 사용. 경계 입력은 미시험', 'V-A4'),
 ('가속기', 'VFU 명령 1~7', 'exp, softmax, SiLU, 나눗셈, 나눗셈+softmax, softmax2, SiLU2를 소프트웨어와 비트 일치', '확인', 'vfu/run_test.py', 'V-U1'),
 ('가속기', 'VFU 벡터 길이 경계', 'softmax 계열 길이 1, 2, 8, 512, 무작위 1~512', '확인', 'vfu/run_test.py (53행 부근)', 'V-U1'),
 ('가속기', 'VFU 연속 명령, 상태 전이', '명령 사이 상태 정리', '간접', 'E2E에서 확인', ''),
 ('가속기', 'AXI 외부 읽기', '버스트 병합, 크레딧, 태그 FIFO, 지연', '확인', 'DDR top 시뮬레이션', 'V-U6'),
 ('가속기', 'AXI 4 KB 경계, 슬레이브 정지·지연, 오류 응답', '프로토콜 검사와 데이터 일치, 오류 시 err_o', '확인', 'acc/tb_axi_ext_rd (5개 구성, 변이 5건 검출). 구성 제약 CRED≥MAXB, TD=2의 거듭제곱', 'V-A2'),
 ('가속기', '성능 카운터', '6종 값이 모델과 일치', '확인', '', 'V-P1'),
 ('가속기', 'CPU, GEMV, VFU 동시 접근', 'CPU와 가속기 겹침, 가속기끼리 겹침', '확인', 'CPU와 가속기 겹침 통과. VFU 실행 중 GEMV 시작은 직렬화되어 정상. GEMV 실행 중 VFU 시작은 멈춤과 오류(보호 없음, 실험 E10)', 'V-A3'),
]

DECISIONS = [
 ('D1', 'int8 합격 기준', '확정(11-29, 사용자): nll_delta ≤0.01 nats/토큰, argmax 일치 ≥0.97. 단 토크나이저와 실제 말뭉치로 재측정하기 전까지는 호스트 모델의 4개 토큰열에서의 값이며, 말뭉치에서 nll_delta가 0.01을 넘으면 그룹 scale 양자화를 검토', 'V-N1'),
 ('D2', '15M 모델 파일과 범위(임베딩 int8 조회, KV 위치, 주소 맵 Option I/II)', '미정', 'V-G4, V-G5'),
 ('D3', '저장소 RTL의 rd_ok 수정 여부', '결정함(11-27): 인라인으로 수정함(E16). 타이밍 영향은 합성 결과 대기', 'V-G2'),
 ('D4', '합성 후 전체 칩 시뮬레이션: 막힌 경로를 어떻게 풀지', '승인되어 진행했으나 막힘: xsim BASIC 라이선스 한도(인스턴스 50,000개, 네트리스트 107,091개), Verilator 메모리(변환만 6.5 GB 이상, 호스트 7.9 GB). 선택지: (a) xsim 라이선스 상향(사용자 작업), (b) WSL 메모리 상향(.wslconfig, 사용자 작업), (c) 소자를 assign/always로 바꾸는 변환기를 직접 작성(수 시간, 변환 오류 위험은 FPU 네트리스트 교차 검증으로 관리). 권고: (a) 또는 (b)를 먼저 확인', 'V-S1'),
 ('D5', '보드 확보와 PYNQ 이미지', '미정(보드 없음)', 'V-B0..V-B5'),
 ('D6', '커버리지, 어서션, 형식 검증 도입 여부', '미정', 'V-G3'),
 ('D8', 'DM의 JTAG 핀을 보드에서 구동하는 방식', '결정함(11-28): 실제 TAP의 5핀을 Zynq PS의 EMIO GPIO에 연결하고 PYNQ(Linux)의 OpenOCD가 GPIO를 구동. 외부 어댑터와 PL 핀 제약이 필요 없음. E51에서 별도 DDR BD의 EMIO/TAP Tcl 연결과 IDCODE helper를 구현·simulation/BD 검증. OpenOCD 접속·실제 GPIO/보드는 미검증. 보드 없음(D5). 어댑터와 PMOD 핀 사용(2안)은 속도가 부족하면 재검토', 'V-D1, V-D2'),
 ('D9', 'DDR 중심 구조: 가중치와 KV를 DDR에, 칩 안 RAM은 CPU용 최소로, 260K와 15M을 같은 구조에서 실행', '결정함(11-28): 사용자 목표. 단계별 계획과 통과 기준은 docs/DDR_ARCH_PLAN.md. 15M 모델 파일은 아직 없음', 'V-G4, V-G5'),
 ('D7', 'AXI 외부 읽기 오류 응답 정책, 버퍼 한계와 가속기 겹침 보호', '결정함(11-27): 오류 정책은 현재 동작(sticky err_o, 실행 계속) 유지. 파라미터 제약은 시뮬레이션 전용 어서션, 버퍼 한계 초과와 GEMV 실행 중 VFU 시작은 하드웨어가 시작을 거부하고 STATUS bit1 오류를 켬(E16). 펌웨어가 오류 비트를 확인하는 코드는 아직 없음', 'V-A1, V-A2, V-A3'),
]

GATES = [
 ('Gate A: 시뮬레이션 완료', 'L0~L2 전 항목 통과, quick 50/50, xsim 일치', '대부분 통과. V-U2, V-P3 부분/미실행, V-N1 기준 미정'),
 ('Gate B: 합성 후 확인', 'V-M1~M3 통과 + V-S1 통과', 'V-M 통과, V-S1 미실행'),
 ('Gate C: 보드 확인', 'V-B0~B5 통과(DONE_V, CYCLES, 2 MiB 덤프 일치)', '미실행'),
]

RULES = [
 '실행 전에 `tasklist.exe`로 남은 `vivado.exe`, `xsimk.exe`를 확인하고, Vivado와 대형 시뮬레이션은 직렬로 돌린다.',
 'xsim 결과는 V-T1(FPU 1,402 벡터)을 먼저 통과시킨 뒤에만 신뢰한다.',
 '장시간 실행은 로그의 단위와 예상 종료 시점을 계산해 두고, 상한을 넘으면 중단한다.',
 'RTL을 바꾸면 V-I9(quick 50/50)를 다시 돌린다. 시험을 새로 만들면 V-T3(변이 시험)로 검출력을 확인한다.',
 '"통과"는 시뮬레이션 또는 합성 보고서 기준이며 보드 결과가 아니다. 보고할 때 둘을 구분한다.',
 '결과 파일을 재사용하는 시험 스크립트는 입력이 바뀌면 낡은 결과를 비교하지 않는지 확인한다(`run_fpu_test.sh`는 실행 시작 때 결과 파일을 지운다).',
]


def md_cell(x):
    return str(x).replace('|', '\\|').replace('\n', ' ')


def write_md():
    out = []
    out.append('# 검증 계획서 (Verification Plan)\n')
    out.append('이 파일은 `docs/gen_verification_plan.py`가 생성한다(데이터 원본은 그 스크립트). 같은 내용이 `docs/VERIFICATION_PLAN.xlsx`에 있다. 직접 고치지 말고 스크립트를 고친 뒤 다시 실행한다.\n')
    out.append('"통과"는 **시뮬레이션 또는 합성 보고서에서 통과**했다는 뜻이다. **보드에서는 아무것도 실행하지 않았다.**\n')
    cnt = {s: sum(1 for r in ROWS if r[7] == s) for s in STATUS}
    out.append('## 1. 요약\n')
    out.append(f'전체 {len(ROWS)}개: ' + ', '.join(f'{s} {cnt[s]}' for s in STATUS) + '\n')
    out.append('| 단계 | 통과 | 부분 | 미실행 | 미정 | 제외 |\n|---|---|---|---|---|---|')
    levels = []
    for r in ROWS:
        if r[1] not in levels:
            levels.append(r[1])
    for lv in levels:
        out.append(f'| {lv} | ' + ' | '.join(str(sum(1 for r in ROWS if r[1] == lv and r[7] == s)) for s in STATUS) + ' |')
    out.append('\n## 2. 게이트\n')
    out.append('| 게이트 | 조건 | 현재 |\n|---|---|---|')
    for g in GATES:
        out.append('| ' + ' | '.join(md_cell(x) for x in g) + ' |')
    out.append('\n## 3. 검증 항목 (단계별)\n')
    for lv in levels:
        out.append(f'### {lv}\n')
        out.append('| ID | 분류 | 점검 항목 | 방법 / 자극 | 합격 기준 | 실행 위치 | 상태 | 근거 | 비고 |\n|---|---|---|---|---|---|---|---|---|')
        for r in ROWS:
            if r[1] == lv:
                out.append('| ' + ' | '.join(md_cell(x) for i, x in enumerate(r) if i != 1) + ' |')
        out.append('')
    out.append('## 4. 신규 시험 등록부\n')
    out.append('블록별 점검에서 빈칸으로 나온 시험의 계획과 결과. 상태와 결과는 3절의 같은 ID와 같은 값이다. 작업량은 추정이며 측정값이 아니다.\n')
    out.append('| ID | 시험 | 분류 | 우선순위 | 추정 작업량 | 선행 결정 | 상태 | 결과 / 근거 | 구현 위치 | 갱신일 |\n|---|---|---|---|---|---|---|---|---|---|')
    byid = {r[0]: r for r in ROWS}
    for k, m in sorted(NEW_META.items(), key=lambda kv: (kv[1][0], kv[0])):
        r = byid[k]
        out.append('| ' + ' | '.join(md_cell(x) for x in (k, r[3], r[2], m[0], m[1], m[2], r[7], r[8] or '-', r[6], m[3] or '-')) + ' |')
    out.append('\n## 5. 블록별 점검 (FPU, RISC-V 코어, 가속기)\n')
    out.append('"확인" = 시험 코드나 기록에서 확인, "간접" = 펌웨어/E2E 실행으로만 확인, "없음" = 확인한 범위에서 시험 없음, "제외" = 대상 아님. "연결 ID"는 3절의 항목이다.\n')
    blocks = []
    for b in BLOCKS:
        if b[0] not in blocks:
            blocks.append(b[0])
    for bl in blocks:
        out.append(f'### {bl}\n')
        out.append('| 점검 항목 | 확인 내용 | 현재 | 근거와 위치 | 연결 ID |\n|---|---|---|---|---|')
        for b in BLOCKS:
            if b[0] == bl:
                out.append('| ' + ' | '.join(md_cell(x) for x in b[1:]) + ' |')
        out.append('')
    out.append('## 6. 사용자 결정 대기\n')
    out.append('| ID | 결정 | 현재 | 관련 항목 |\n|---|---|---|---|')
    for d in DECISIONS:
        out.append('| ' + ' | '.join(md_cell(x) for x in d) + ' |')
    out.append('\n## 7. 실행 규칙 (LESSONS_LEARNED 반영)\n')
    for i, t in enumerate(RULES, 1):
        out.append(f'{i}. {t}')
    out.append('\n## 8. 한계\n')
    out.append('- 이 표는 `reproduce.sh`, `docs/`, 이번 세션 기록에서 확인한 것만 담았다. 저장소의 모든 시험을 찾아본 것은 아니다.')
    out.append('- "근거" 열의 수치는 저장소 문서와 세션 기록에서 옮겼고, 이번 세션에서 다시 측정한 것은 V-I8(xsim 전체 칩)과 V-T1뿐이다.')
    out.append('- 단위 시험으로 따로 분리되지 않은 항목(V-U6)은 통합 시험으로 확인했다고 표시했다.\n- 4절 "블록별 점검"의 "없음"은 코드를 검색해 찾지 못했다는 뜻이며, 다른 위치에 시험이 있을 가능성을 완전히 배제하지는 않는다.\n- V-F1~V-A4(신규 시험)의 "추정 N일"은 작업량 추정이며 측정값이 아니다.')
    (D / 'VERIFICATION_PLAN.md').write_text('\n'.join(out) + '\n')
    print('wrote', D / 'VERIFICATION_PLAN.md')


def write_log_md():
    keys = ['id', 'date', 'topic', 'purpose', 'setup', 'result', 'observation', 'opinion', 'caveat', 'impact', 'raw']
    out = ['# 실험 기록 (Experiment Log)\n',
           '이 파일은 `docs/gen_verification_plan.py`가 `docs/experiments/experiment_log_data.py`에서 생성한다. 같은 내용이 `docs/VERIFICATION_PLAN.xlsx`의 "실험 기록", "판단 이력" 시트에 있다. 직접 고치지 말고 데이터 파일을 고친 뒤 스크립트를 다시 실행한다.\n',
           '합격/불합격만이 아니라 **구성, 측정값, 관찰, 사용자에게 드린 의견(확신도)과 정정, 영향, 원본 데이터 위치**를 실험마다 남긴다. 원본 출력은 `docs/experiments/raw/`(설명: `raw/INDEX.md`)에 보존한다. 수치는 원본 출력에서 옮긴 것이다.\n',
           '## 1. 실험 목록\n', '| ID | 날짜 | 주제 | 결과 요약(첫 줄) | 원본 |', '|---|---|---|---|---|']
    for e in XL.EXPERIMENTS:
        first = e['result'].split('\n')[0]
        out.append(f"| {e['id']} | {e['date']} | {md_cell(e['topic'])} | {md_cell(first[:150])} | {md_cell(e['raw'])} |")
    out.append('\n## 2. 실험별 기록\n')
    labels = dict(purpose='목적', setup='구성 / 명령', result='결과 (측정값)', observation='관찰', opinion='의견 / 해석 (확신도)',
                  caveat='정정 · 한계', impact='영향 · 후속', raw='원본 데이터 (docs/experiments/raw/)')
    for e in XL.EXPERIMENTS:
        out.append(f"### {e['id']} {e['topic']} ({e['date']})\n")
        for k in keys[3:]:
            v = e[k]
            if '\n' in v:
                out.append(f'- **{labels[k]}**')
                for ln in v.split('\n'):
                    out.append(f'  - {ln}')
            else:
                out.append(f'- **{labels[k]}**: {v}')
        out.append('')
    out.append('## 3. 판단 이력 (제가 드린 의견의 정정)\n')
    out.append('| 날짜 | 당시의 말 또는 추정 | 확인된 사실 | 기록 위치 |\n|---|---|---|---|')
    for c in XL.CORRECTIONS:
        out.append('| ' + ' | '.join(md_cell(x) for x in c) + ' |')
    out.append('\n## 4. 11-22 이전 실험\n')
    out.append('상세는 이 기록에 다시 옮기지 않았고 아래 문서와 원본 파일에 있다. 해당 문서에 빠진 세부가 있을 수 있다.\n')
    out.append('| 주제 | 상세 위치 |\n|---|---|')
    for t, w in XL.EARLIER:
        out.append(f'| {md_cell(t)} | {md_cell(w)} |')
    out.append('\n## 5. 새 실험을 기록하는 방법 (규칙 R12)\n')
    out.append('1. 실험을 돌린 직후 `python3 docs/experiments/archive_raw.py`로 원본 출력을 보존한다(`.scratch`는 git에 올라가지 않는다).')
    out.append('2. `docs/experiments/experiment_log_data.py`의 `EXPERIMENTS`에 기록을 추가한다: 구성, 측정값, 관찰, 해석과 확신도, 정정과 한계, 영향, 원본 파일 이름.')
    out.append('3. 의견을 정정하면 `CORRECTIONS`에 추가한다.')
    out.append('4. `python3 docs/gen_verification_plan.py`로 이 문서와 엑셀을 다시 만들고 시험 코드와 같은 커밋에 넣는다.')
    (D / 'EXPERIMENT_LOG.md').write_text('\n'.join(out) + '\n')
    print('wrote', D / 'EXPERIMENT_LOG.md')


def write_xlsx():
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill, Border, Side
        from openpyxl.worksheet.datavalidation import DataValidation
        from openpyxl.formatting.rule import CellIsRule
    except ImportError:
        print('openpyxl not installed: .xlsx not written'); return
    wb = Workbook()
    thin = Side(style='thin', color='BBBBBB'); border = Border(left=thin, right=thin, top=thin, bottom=thin)
    head_fill = PatternFill('solid', fgColor='1F3864'); head_font = Font(bold=True, color='FFFFFF')
    wrap = Alignment(wrap_text=True, vertical='top')

    ws = wb.active; ws.title = '검증 항목'
    ws.append(COLS)
    for r in ROWS:
        ws.append(list(r))
    widths = [8, 14, 9, 34, 40, 30, 34, 9, 36, 36]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[chr(64 + i)].width = w
    for c in ws[1]:
        c.fill = head_fill; c.font = head_font; c.alignment = Alignment(wrap_text=True, vertical='center'); c.border = border
    n = len(ROWS) + 1
    for row in ws.iter_rows(min_row=2, max_row=n):
        for c in row:
            c.alignment = wrap; c.border = border
    ws.freeze_panes = 'E2'
    ws.auto_filter.ref = f'A1:{chr(64 + len(COLS))}{n}'
    dv = DataValidation(type='list', formula1='"' + ','.join(STATUS) + '"', allow_blank=False)
    ws.add_data_validation(dv); dv.add(f'H2:H{n}')
    colors = {'통과': 'C6EFCE', '부분': 'FFEB9C', '미실행': 'F8CBAD', '미정': 'D9D2E9', '제외': 'D9D9D9'}
    for s, col in colors.items():
        ws.conditional_formatting.add(f'H2:H{n}', CellIsRule(operator='equal', formula=[f'"{s}"'], fill=PatternFill('solid', bgColor=col, fgColor=col)))

    sm = wb.create_sheet('요약')
    sm.append(['단계'] + STATUS + ['합계'])
    levels = []
    for r in ROWS:
        if r[1] not in levels:
            levels.append(r[1])
    for i, lv in enumerate(levels, 2):
        sm.append([lv] + [f"=COUNTIFS('검증 항목'!$B$2:$B${n},$A{i},'검증 항목'!$H$2:$H${n},{chr(66 + j)}$1)" for j in range(len(STATUS))] + [f'=SUM(B{i}:{chr(65 + len(STATUS))}{i})'])
    t = len(levels) + 2
    sm.append(['합계'] + [f'=SUM({chr(66 + j)}2:{chr(66 + j)}{t - 1})' for j in range(len(STATUS) + 1)])
    sm.append([])
    sm.append(['"통과"는 시뮬레이션 또는 합성 보고서 기준이다. 보드에서는 아무것도 실행하지 않았다. 상태를 바꾸면 이 표가 자동으로 다시 계산된다.'])
    for c in sm[1]:
        c.fill = head_fill; c.font = head_font; c.border = border
    sm.column_dimensions['A'].width = 18
    for j in range(2, len(STATUS) + 3):
        sm.column_dimensions[chr(64 + j)].width = 10

    ns = wb.create_sheet('신규 시험', 1)
    ns.append(['ID', '시험', '분류', '우선순위', '추정 작업량', '선행 결정', '상태', '결과 / 근거', '구현 위치', '갱신일'])
    order = sorted(NEW_META.items(), key=lambda kv: (kv[1][0], kv[0]))
    rng_id = f"'검증 항목'!$A$2:$A${n}"
    for k, m in order:
        r = len(ns['A']) + 1
        look = lambda col: f"=INDEX('검증 항목'!${col}$2:${col}${n},MATCH($A{r},{rng_id},0))"
        ns.append([k, look('D'), look('C'), m[0], m[1], m[2], look('H'), look('I'), look('G'), m[3]])
    for i, w in enumerate([8, 44, 9, 9, 18, 36, 9, 52, 36, 12], 1):
        ns.column_dimensions[chr(64 + i)].width = w
    for c in ns[1]:
        c.fill = head_fill; c.font = head_font; c.border = border
    nn = len(order) + 1
    for row in ns.iter_rows(min_row=2, max_row=nn):
        for c in row:
            c.alignment = wrap; c.border = border
    ns.freeze_panes = 'C2'
    ns.auto_filter.ref = f'A1:J{nn}'
    for s_, col in colors.items():
        ns.conditional_formatting.add(f'G2:G{nn}', CellIsRule(operator='equal', formula=[f'"{s_}"'], fill=PatternFill('solid', bgColor=col, fgColor=col)))

    bs = wb.create_sheet('블록별 점검', 2)
    bs.append(['블록', '점검 항목', '확인 내용', '현재', '근거와 위치', '연결 ID'])
    for x in BLOCKS:
        bs.append(list(x))
    for i, w in enumerate([14, 38, 44, 8, 52, 14], 1):
        bs.column_dimensions[chr(64 + i)].width = w
    for c in bs[1]:
        c.fill = head_fill; c.font = head_font; c.border = border
    nb = len(BLOCKS) + 1
    for row in bs.iter_rows(min_row=2, max_row=nb):
        for c in row:
            c.alignment = wrap; c.border = border
    bs.freeze_panes = 'C2'
    bs.auto_filter.ref = f'A1:F{nb}'
    dv2 = DataValidation(type='list', formula1='"확인,간접,없음,제외"', allow_blank=False)
    bs.add_data_validation(dv2); dv2.add(f'D2:D{nb}')
    for s_, col in {'확인': 'C6EFCE', '간접': 'FFEB9C', '없음': 'F8CBAD', '제외': 'D9D9D9'}.items():
        bs.conditional_formatting.add(f'D2:D{nb}', CellIsRule(operator='equal', formula=[f'"{s_}"'], fill=PatternFill('solid', bgColor=col, fgColor=col)))

    g = wb.create_sheet('게이트'); g.append(['게이트', '조건', '현재'])
    for x in GATES:
        g.append(list(x))
    d = wb.create_sheet('결정 대기'); d.append(['ID', '결정', '현재', '관련 항목'])
    for x in DECISIONS:
        d.append(list(x))
    ru = wb.create_sheet('실행 규칙'); ru.append(['#', '규칙'])
    for i, x in enumerate(RULES, 1):
        ru.append([i, x])
    for sh, ws_ in ((g, [26, 52, 52]), (d, [8, 56, 34, 24]), (ru, [5, 120])):
        for i, w in enumerate(ws_, 1):
            sh.column_dimensions[chr(64 + i)].width = w
        for c in sh[1]:
            c.fill = head_fill; c.font = head_font
        for row in sh.iter_rows(min_row=2):
            for c in row:
                c.alignment = wrap; c.border = border
    ex = wb.create_sheet('실험 기록', 3)
    ex.append(XL.FIELDS)
    for e in XL.EXPERIMENTS:
        ex.append([e[k] for k in ['id', 'date', 'topic', 'purpose', 'setup', 'result', 'observation', 'opinion', 'caveat', 'impact', 'raw']])
    for i, w in enumerate([6, 11, 26, 30, 44, 70, 36, 44, 50, 34, 30], 1):
        ex.column_dimensions[chr(64 + i)].width = w
    for c in ex[1]:
        c.fill = head_fill; c.font = head_font; c.border = border
    for row in ex.iter_rows(min_row=2):
        for c in row:
            c.alignment = wrap; c.border = border
    ex.freeze_panes = 'D2'
    jh = wb.create_sheet('판단 이력', 4)
    jh.append(['날짜', '당시의 말 또는 추정', '확인된 사실', '기록 위치'])
    for c_ in XL.CORRECTIONS:
        jh.append(list(c_))
    for i, w in enumerate([8, 52, 70, 22], 1):
        jh.column_dimensions[chr(64 + i)].width = w
    for c in jh[1]:
        c.fill = head_fill; c.font = head_font; c.border = border
    for row in jh.iter_rows(min_row=2):
        for c in row:
            c.alignment = wrap; c.border = border
    wb.save(D / 'VERIFICATION_PLAN.xlsx')
    print('wrote', D / 'VERIFICATION_PLAN.xlsx')


if __name__ == '__main__':
    write_md()
    write_log_md()
    write_xlsx()
