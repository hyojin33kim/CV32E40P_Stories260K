# 실험 기록 (Experiment Log)

이 파일은 `docs/gen_verification_plan.py`가 `docs/experiments/experiment_log_data.py`에서 생성한다. 같은 내용이 `docs/VERIFICATION_PLAN.xlsx`의 "실험 기록", "판단 이력" 시트에 있다. 직접 고치지 말고 데이터 파일을 고친 뒤 스크립트를 다시 실행한다.

합격/불합격만이 아니라 **구성, 측정값, 관찰, 사용자에게 드린 의견(확신도)과 정정, 영향, 원본 데이터 위치**를 실험마다 남긴다. 원본 출력은 `docs/experiments/raw/`(설명: `raw/INDEX.md`)에 보존한다. 수치는 원본 출력에서 옮긴 것이다.

## 1. 실험 목록

| ID | 날짜 | 주제 | 결과 요약(첫 줄) | 원본 |
|---|---|---|---|---|
| E01 | 2026-11-22 | FPU: xsim RTL vs 합성 네트리스트 | xsim RTL 671/1402 (틀린 것: MUL 301/301, I2F 201/201, ADD 229/300; DIV, SQRT는 모두 정확. 첫 오류 #0: 0x3d1d9db1 × 0x3d1d9db1 = 0x7f800000, 기대 0x3ac21598). 합성 네트 | fpu_after.out, fpu_net.out |
| E02 | 2026-11-22 | xsim 최소 재현: 포맷 표의 변수 인덱스 읽기 | 변수 인덱스: 5개 포맷 모두 exp=7, man=7, bias=63 (기대 exp 8/11/5/5/8, man 23/52/10/2/7). 상수 인덱스: exp 8, 11, 5, 5, 8로 정확. case 함수: 정확. 연결 상수 표도 변수 인덱스에서 exp=7. | fpfmt_repro.txt |
| E03 | 2026-11-22 | FPU: 우회 패치 효과 | xsim RTL 1402/1402, 합성 네트리스트 1402/1402. | fpu_workaround.out |
| E04 | 2026-11-23 | 전체 칩 xsim: 멈춤 추적과 해결 | (a) FPU 패치만: 약 15시간 뒤에도 DONE 없음, 로그 "TB running 232,500,000"에서 수동 종료(정상은 약 157,000 cycle). | trace_compare.txt, trace_compare2.txt, xsim_hang_window_trace.txt, xsim_fix.out, xsim_probe.out, xsim_vfu.out, xsim_pc.out, xsim_trace.out, xsim_full.out |
| E05 | 2026-11-23 | FPU 벡터 확장(경계값, SUB/F2I/비교), 연속 요청, 변이 시험 | xsim RTL 3896/3896, 합성 네트리스트 3896/3896, Verilator RTL 3896/3896(일반 2구성 + 연속 2구성 = 4회). | fpuv_run.out, fpu_xsim_new2.out |
| E06 | 2026-11-23 | 사고: 낡은 결과 파일과 비교 | "rtl: 1402/3896 correct (result lines 1402, expected 3896)"와 카테고리별 전부 오류, 네트리스트는 3896/3896. | fpu_xsim_new.out |
| E07 | 2026-11-23 | AXI 외부 읽기 master(axi_ext_rd) 단독 시험 | 5개 구성 모두 PASS (구성 MAXB/CRED/TD: acc line 합계 107,914, CPU 읽기 6,562, beat 114,476): | axi_ext_rd_1.out, axi_checks.out |
| E08 | 2026-11-23 | GEMV, VFU 버퍼 한계 초과 동작 | GEMV 버퍼 512 빌드: 512×8 통과, 8×512 통과. 초과: 513×8 실패(출력 8개 전부 틀림), 520×8(7개), 1024×4(4개), 8×513(4개), 8×520(8개), 4×1024(512개), 513×513(452개). 모두 종료 표식 0x60 | a1_overlimit_512.out, a1_overlimit_1024.out, a1_vfu_overlimit.out |
| E09 | 2026-11-24 | FPU 연속 요청: xsim RTL과 합성 네트리스트 | rtl 3896/3896, net 3896/3896, rtl-stream 3896/3896, net-stream 3896/3896, 요청 없는 결과 0건(소요 1분 42초). | fpu_xsim_stream.out |
| E10 | 2026-11-24 | CPU, GEMV, VFU 동시 접근 (V-A3) | 시나리오 1(GEMV 중 CPU 계산): 불일치 0, CPU 6회 중 2회가 GEMV 실행 중에 끝남, 17,781 cycle. 통과. | a3_conc.out |
| E11 | 2026-11-24 | 합성 후 전체 칩 시뮬레이션(D4)의 준비와 막힘 | 합성: 5분 45초, 네트리스트 45,394,243 바이트(약 789,000줄), LUT 60,189, 레지스터 20,675, URAM 64, DSP 93, BRAM 7, 합성 단계 WNS −0.499 ns(구현 전 값). 소자 25종 89,803개(LUT6 28,05 | xsim_net_license_error.txt, net_speed_a.out, net_lint.out, net_lint2.out, net_lint3.out |
| E12 | 2026-11-25 | exp2 RTL 전 입력 전수 확인 (V-U2) | 0x00000000~0x3fffffff: 1,073,741,824개, 불일치 0, 1분 13초. 0x40000000~0x7fffffff: 1,073,741,824개, 불일치 0, 1분 19초. 0x80000000~0xbfffffff: 1,073,741,824개, 불일치 | exp2_q1.out, exp2_q2.out, exp2_q3.out, exp2_q4.out |
| E13 | 2026-11-25 | xsim 패치별 기여 분리 (V-G7) | (A) 600,000 cycle까지 DONE 없음(상한 도달), 덤프 없음. (B) DONE run_cycles=149,074(정상 157,433), 덤프가 Verilator와 5,718 바이트 다름. (C) 600,000 cycle까지 DONE 없음(상한 도달), 덤 | vg7.out, vg7_a_unbounded.out |
| E14 | 2026-11-26 | RISC-V Debug Module + JTAG: 시뮬레이션과 125 MHz 합성 (V-D1, V-D2) | 시뮬레이션: IDCODE 0x00000DB3, DTMCS version 1 abits 7, dmstatus.version 2; 6번 halt(run cycle 약 25k~135k, 매번 다른 dpc), dcsr.cause 3, abstract 레지스터 읽기/쓰기, re | dm_chip_route_summary.txt |
| E15 | 2026-11-27 | NPU 확장 분석: 성능 카운터로 본 병목 | 문맥 1: 전체 157,433, GEMV 79,846(50.7 %), VFU 14,365(9.1 %), 나머지 63,222(40.2 %), 0.743 line/cycle. 문맥 128: 214,253, 120,486(56.2 %), 29,605(13.8 %), 64,1 | npu_perf.out |
| E16 | 2026-11-27 | RTL 보호 장치와 관찰 레지스터, rd_ok 수정 (D3, D7, V-A1, V-A3, V-D3) | D3: 인라인 후 xsim(XW=fmt, rd_ok 패치 없음)이 끝까지 가서 TB DONE run_cycles=157433, 덤프가 Verilator와 동일(수정 전 E13의 변형 C는 600,000 cycle까지 멈춤). 보호: 시나리오 3은 VFU 시작이 거부되고 | repro_d7.out, axi_checks_d7.out, g120_route_summary.txt, dm120_route_summary.txt |
| E17 | 2026-11-28 | DM 포함 120 MHz 타이밍 수정: 코어 클럭 게이트 직결, imem 읽기 포트 선택, 실제 JTAG TAP | 회귀 42/42 OK, 사이클 수 변화 +0. DM JTAG 시뮬레이션 PASSED(체크 실패 0), 덤프 차이는 사이클 카운터 2워드뿐(기존 기록과 동일). 합성(배치배선 후): (B) DM 포함 WNS +0.752 ns, TNS 0, 실패 끝점 0, WHS +0.0 | dm120b_route_summary.txt, g120b_route_summary.txt, repro_e17.out, dm_sim_e17.out |
| E18 | 2026-11-28 | KV 캐시를 DDR에 둘 때의 어텐션 읽기: 배치 [t][kv_dim] 대 head-major (DDR 구조 P0) | ctx 512, DDR: [t][kv_dim] 268,536사이클(QK 134,766, AV 133,770, 버스트 40,960, 평균 2.00줄), head-major 183,496(QK 77,006, AV 106,490, 버스트 5,120, 평균 16.00줄, -3 | kvddr_p0.out |
| E19 | 2026-11-29 | DDR 구조 P1: CPU 저장을 DDR에 쓰는 경로(axi_ext_wr)와 쓰기 후 읽기 순서 보장 | 단위 시험 6 시드 PASS, 순서 검사 5,849 ~ 123,728회, 위반 0, 변조 2종 모두 위반으로 잡힘. 시스템 시험: 보류 켬은 쓰기 지연 20과 300에서 모두 PASS(QK, AV, CPU 되읽기 불일치 0, AXI 쓰기 1,088회와 704회). 보류 | axi_ext_wr_unit_p1.out, kvwr_p1.out, p1_regress.out, ddr_wr120_route_summary.txt |
| E20 | 2026-11-29 | DDR 구조 P2와 P3: 260K를 가중치와 KV 캐시가 모두 DDR에 있는 구조로 실행, 합성, xsim | P2: ctx 1, 128, 512 모두 로짓 동일, KV 10개 블록 모두 동일(PASS), AXI 쓰기 토큰당 80회(K와 V를 번갈아 쓰면 320회, 줄 결합으로 4분의 1). 실행 사이클(전체 이미지, 지연 40): 가중치만 DDR인 이전 구성 207,446 / | p2_latency.out, xsim_ddr_full_e20.out, ddr_p2_120_route_summary.txt, a4_p2.out, fpga_gate_check.out, func_scan.out |
| E21 | 2026-11-29 | DM 포함 빌드의 클럭 스윕: 133, 143, 150 MHz (E17 이후 RTL) | 7.5 ns(133 MHz): WNS +0.129 ns, TNS 0.000, 실패 끝점 0, WHS +0.019, LUT 60792, 레지스터 22269, 최악 경로 논리 18단 데이터 지연 7.297 ns(논리 3.233, 배선 4.064), 클럭 skew -0.06 | clock_sweep_summary.txt |
| E22 | 2026-11-29 | 15M 준비(P4)의 첫 단계: 모델 파일 점검과 호스트 기준 실행 | 구성: dim 288, hidden 768, 층 6, 헤드 6, KV 헤드 6, vocab 32,000, seq 256(헤더). 생성된 토큰 번호: 9038 2501 263 931 29892 727 471 263 2217 7826 4257 365 2354 29889 2 | m15_ref_tokens.out |
| E23 | 2026-11-29 | Stories15M의 int8 정확도와 Option A 수치(토크나이저 없이), 숨은 260K 상수 OPTA_K | int8 가중치(q): nll_delta +0.0008(프롬프트별 0.0007 ~ 0.0008), argmax 일치 0.995, 로짓 상대 L2 0.0219. Option A, OPTA_K가 260K 값(sqrt(8)): nll_delta +0.7718, argmax  | m15_eval.out |
| E24 | 2026-11-29 | P5: 로짓을 DDR 배열에 남기는 청크 분류기(-DLOGITS_DDR), 260K에서 비트 일치와 비용 | 로짓이 기존 결과와 비트 일치, KV 블록 차이 0/10, 잘못된 AXI 쓰기 0, 세 컨텍스트 모두 통과. 변이(LOGB를 0x40바이트 어긋나게) 시 로짓 불일치로 실패. 토큰당 펌웨어 사이클: 175,235 -> 183,654(컨텍스트 1, +8,419 = +4. | p5_logits_ddr.out |
| E25 | 2026-11-29 | P5: int8(W8) 분류기를 청크로 나눠 로짓을 DDR에 남기는 경로, 260K에서 비트 일치 | 로짓 비트 일치, 토큰 403 대 403, 컨텍스트 1과 128 통과. LCH=96도 통과. 변이는 로짓 불일치로 실패. 토큰당 펌웨어 사이클은 +5.1 %(ctx 1), +3.7 %(ctx 128), LCH=96에서 +4.0 %. | p5_w8_logits.out |
| E26 | 2026-11-30 | V-P3: AXI 읽기 버스트 길이(MAXB)와 동시 요청 줄 수(CRED)가 DDR 구조의 사이클에 미치는 영향 | 모든 구성에서 로짓과 KV가 비트 일치. 컨텍스트 512, MAXB 16 / CRED 48(기본) 대비: MAXB 4는 +3.6 %(지연 40), +18.7 %(80), MAXB 8은 -0.1 %, -2.5 %, MAXB 32는 +6.3 %, +16.8 %, MAXB  | v_p3_maxb.out |
| E27 | 2026-11-30 | V-F2: CPU FPU의 예외 플래그(rflags)를 IEEE 계산과 비교 | 4개 구성 모두 3,896/3,896 플래그 일치. 기대 플래그 분포: 없음 1,504, NX 2,045, UF+NX 41, OF+NX 30, DZ 20, NV 256(NV는 DIV 41개 등). 시험 자체의 변이 3종이 모두 FAIL로 검출됨: 모든 플래그를 0으로  | v_f2_flags.out |
| E28 | 2026-12-01 | V-R1: 코어 ISA 적합성(riscv-arch-test 2.7.4의 I, M, C, F) | 219개 중 218개 통과: I 38개 중 37 통과와 1개 PASS-PATCHED(jalr-01), M 8/8, C 27개 중 26개, F 146/146. 통과하지 못한 것은 C/cebreak-01 하나(시간 초과). 시험 자체의 변이: add를 전부 sub로 바꾸면 | v_r1_isa.out |
| E29 | 2026-12-06 | DeepSeek Profile: batch1 decode 정적 비용표와 산술 검사 | 정적 계산: 행렬 16,129,982,464 MAC/token, reference 형식 cold 가중치 15,729,942,528 B/token. 1M context global KV는 packed 가정 933,232,640 B 대 reference BF16 3,355 | deepseek_static_e29.out |
| E30 | 2026-12-06 | DeepSeek Profile: 기존 RTL GEMV 타일·행 접근 54회 | 정상 54/54 PASS. 주소/N/sentinel 펌웨어 변이 3종이 각각 출력/출력/guard 불일치로 검출됨. 기본 조건 64×512: 연속 GEMV 11061 cycle, 행별 172567, CPU pack 후 GEMV 1582682. CPU pack AXI r | deepseek_tiles_e30.out |
| E31 | 2026-12-06 | Profile 기준 RTL의 기존 quick 회귀 재확인 | 50/50 OK, 종료 코드 0. 기준 cycle delta +0. 선행 G0 HOLD 9회와 host 기준 파일 비교도 통과. vfu_exp2 33,554,432개 입력 불일치 0, VFU 28,672원소 불일치 0. DDR 로짓·KV와 W8 청크 경로, 8-toke | deepseek_quick_e31.out |
| E32 | 2026-12-06 | DeepSeek Profile: P2 128 KiB의 분할 packing | P2 24/24 PASS, 주소/N/output guard/packing guard 펌웨어 변이 4/4 검출, legacy FP32/행별/W8 선택 3/3 통과. 64행 chunk16/32: staging 32/64 KiB, 기본 전체 1617559/1616099 cy | deepseek128_e32.out |
| E33 | 2026-12-06 | Profile: head 재사용·score spill·기존 GEMV AV | 정상9+4=13/13, 펌웨어 변이5+2=7/7 검출, 각17행 파일럿 통과. 4-head 행별/pack CPU AV/DDR cache GEMV AV 전체 cycle 8612684/5705232/2596028. 16-head SRAM group4/16 22820538/ | deepseek_heads_e33.out |
| E34 | 2026-12-07 | Profile: 512/640행·64-head 자원·cycle 기본항 | 계산 용량288조합/cycle기본항486조합, 소스 변이5/5 검출. E29 attention MAC1,610,612,736/token 및 이상적packed KV8,306,688 B/token 일치. group8 두pass 재읽기는132,907,008 B/token.  | deepseek_sizing_e34.out |
| E35 | 2026-12-07 | Profile: global softmax·AV carry 독립 C 기준 | 정상35/35, E33 host geometry9/9에서 output/SUM 전 bit-exact. 보관 E33 RTL dump h4/s64의 입력/config/guard/completion/output까지1건 일치(새 RTL 실행아님). localmax/SUM초기화/ | deepseek_contract_e35.out |
| E36 | 2026-12-07 | Profile: attention 공급·SRAM operand·명령 비용 연결 | 일정72·비용176조합 및 입력rate/slot/phase/합계검사 통과, 소스 변이7/7 검출. head공유없음 operand173342720 B/층, AVcarry10223616 B/층. packed shared예약123840/218496 B. 기준가정MAC256/ | deepseek_supply_e36.out |
| E37 | 2026-12-07 | Profile: 차기 가속기 요구사항 초안v0.1 | envelope12/목표가정72/tile8/draft요구12, 소스변이5/5 검출. 1M packed g8 집계28,746,448,896 MAC/token,16,045,586,816 B/token; 10token/s효율0.8조건peak200,569,835,200 B/s | deepseek_requirements_e37.out |
| E38 | 2026-12-07 | Profile R01: source검증 준비·고정명세 | HEAD메타7개총107164 B와Git blob ETag/commit기록. fixture config31/AST심볼종류검사, 크기/hash/config값·type/심볼이름·type/revision/URL/합계 오류9종과사전승인/저장소내부/비어있지않은폴더거부3종 확인.  | deepseek_source_prep_e38.out |
| E39 | 2026-12-07 | Profile R01: 승인 source취득·hash/config/AST대조 | 7/7총107164 B가명세size/Git blob과일치, SHA256기록. 실제config31/필요정의일치. AST정적조건확인과activation/block/cast/sink/alias의in-memory변이5/5 검출. 원본파일hash재확인. requirements산 | deepseek_source_audit_e39.out |
| E40 | 2026-12-07 | Profile R02: 독립 C 수치 기준 후보 | 각 O0/O2 형식328792/packing256/quant52/K32dot4/attention15 통과. attention C/Python BF16 출력일치, denominator 최대 상대오차0(기준2e-6). 자체 C O0/O2 attention 출력/den bi | deepseek_numeric_e40.out |
| E41 | 2026-12-08 | Profile R02: GPU backend 대조 묶음 준비 | quant24/K32dot4/attention9 총37 fixture C/Python 대조. N512/20480, K32/64/512/20480, attention dim512/16·64heads/indices63~640. bundle約33.8MB scratch JSO | deepseek_backend_e41.out |
| E42 | 2026-12-08 | Profile: activation·KV 쓰기·중간buffer 요구량 보완 | matrix18/cache4/vector3/score8/capacity8/envelope24. 행렬activation37,403,520+HC/attention벡터26,542,080=63,945,600 B/token 경계. evenKVwrite BF1646080/pack | deepseek_memory_e42.out |
| E43 | 2026-12-08 | Profile: phase별 buffer map·출력배치 | 48안lifetime/event/주소alias/HCpost old-new/output계약/E36역할대조, 소스변이9/9·stale제거통과. 상세6안slots366·phase최대156. smalltile/한벌/aux보존 QO/logits외부 g8 shared257216+ | deepseek_buffers_e43.out |
| E44 | 2026-12-08 | Profile 자율분석묶음: 요구사항v0.2·후보비교/A선택 | CSV14종: work140/precision18/nonlinearIO3/supplements4/resources18/demands324/ceilings288/DMA36+DMAceiling108/bank27/cache108/vector420/candidates3/req | deepseek_v02_e44.out |
| E45 | 2026-12-08 | A 기준 목표·계층·비용 결정 자료 | CSV6종inventory1/lookupIO6/latency24/targets216/cost48/milestone4, 소스변이12/12·stale제거. 1M/B1 F0fast505550285840B→F1fast301468426240+backing204081859600B | deepseek_system_e45.out |
| E46 | 2026-12-08 | A 한token 실행 DAG·DMA/coarse matrix ABI 초안 | evenDAG2939nodes,matrix18그룹1470jobs/2057376tiles,MAC16129982464/index/attention기존식일치. oddmatrix1467jobs/MAC16129785856. 대표nodes473·logicalresource487/ | deepseek_execution_e46.out |
| E47 | 2026-12-08 | R0 RTL 범위검토·legacy 재사용 근거 갱신 | read MAXB16/WT3/CRED48/TD8 normal21+errorinject11=32seeds통과,write6seeds×200000cycles기본ordering/finalmemory통과. readRRESPerrorflag제거scratch복사와writeMUT_B | deepseek_r0_scope_e47.out |
| E48 | 2026-12-08 | 독립 데이터 이동 제어부 RTL 구현 | ABI fixture185+직접 protocol6=191개×8 seeds(1528 case-runs) PASS. 요청 trace/64B CQ/mock memory digest 대조. strict lint(UNUSEDSIGNAL 제외), 별도 최대 epoch build의 | deepseek_transfer_e48.out; deepseek_transfer_quick_e48.out |
| E49 | 2026-12-08 | 실제 AXI 전송부 포트·범위 및 byte/drain 명세 | COPY 계획65536(16×16×256), COPY/ZERO/INDEX byte 조립7936, 경계512, invalid12, drain10/focused9, software source 변이10종 검출. source2/CSV3 hash 보존. ports58/인수25 | deepseek_axi_backend_e49.out |
| E50 | 2026-12-08 | 독립 AXI 전송부 RTL·frontend 연결 검증 | backend oracle71196+직접21=71217 cases(seed1),subset3154+직접21=3175×3seed,합80742 case-runs PASS. joint179+직접6=185×4seed=740 PASS. strictlint(UNUSEDSIGNAL | deepseek_axi_transport_e50.out; deepseek_axi_transport_race_e50.out; deepseek_axi_transport_quick_e50.out |
| E51 | 2026-12-09 | ZCU104 실제 PS DDR 연결 준비 steps1–4 | focused414 checks PASS/2626 cycles; pin TAP ID0xdb3·DMI ndmreset·AR/AW/W/B/R STOP drain/거부·CPU DDR/SRAM/DONE. RTL 변이2종 functional FAIL 검출. host9 PASS/ | zcu104_ddr_board_e51.out; zcu104_ddr_board_quick_e51.out |
| E52 | 2026-12-09 | DeepSeek 수치 계약·raw 누적 폭·민감도 Profile | source AST11·finite product68580쌍/빌드·bound4·반례5 확인. FP8×FP4 K32 raw exact signed28bit, FP8×FP8 K32 exact42bit(K128 30/44). C serial/tree BF16 3a80/000 | deepseek_numeric_gates_e52.out |
| E53 | 2026-12-09 | RTX3060 BF16 attention 설치 전 적합성·원격 GPU 대조 절차 | RTX3060 SM86·shared기본49152/optin101376/SM전체102400B·threads1024·register/block65536실측. sourceblock64/dim512/h16·64/KV1·2사본 조건별 선언98/162/200/264KiB,출력re | deepseek_bf16_preflight_e53.out |
| E54 | 2026-12-09 | Qwen3.8-2.4T-A95B 정적(이론) 프로파일·Stories260K held-out 보정 | 파라미터 합 2,446,182,725,504=total_size/2 차이0, 활성93.25B/token, op43행. 32T/4bit/3p 26.8/20.5/19.2 tok/s(eff100/75/70), 2p 18.3/13.9/13.0; reference_calc와 비 | qwen38_profile_e54.out |
| E55 | 2026-12-09 | Qwen3.8 연산·장문맥 항 검토와 Stories260K ctx 선형성 진단 | Stories260K: ctx 증가는 stage별 선형(총 -0.6%, softmax -0.8%, AV -0.8%, QK +1.0%), softmax 약2,187 cycle/위치. Qwen 32T/3p/70%: 262K에서 이상적 shard 18.0 tok/s, KV를 | qwen38_compute_term_e55.out |
| E56 | 2026-12-09 | FP8×FP8 C 후보·P0 대표 행렬 타일 mapping·범위표 이미지 | dot12사례 K32별FP32state와최종BF16·O0/O2 일치(Inf부호/NaN분류,NaNpayload미지정). invalid8/canary. matrix16×512/8×640/3×1280 세경우전체K독립기준일치. C변이3/mapping변이5 총8검출. 대표819 | deepseek_p0_mapping_e56.out; deepseek_p0_quick_e56.out |
| E57 | 2026-12-10 | Qwen3.8 전사 config·연산표를 원본 config/index/shard 헤더와 대조 | config 21개 키 불일치 0. layer_types=4층마다 full(23)/linear(69), 92층 모두 텐서 계열 일치. index 텐서 1,609개·shard 213개가 config에서 독립 유도한 이름집합과 같고 total_size 4,892,365,4 | qwen38_original_e57.out |
| E58 | 2026-12-10 | DeepSeek 행렬 형식·bank port·phase mapping 확장 | formats5·matrix15/row30 O0/O2·독립기준 일치,invalid/canary10. byte좌표/DMA256B·양쪽4KiB/18shape·3692event 검사, C변이3+모델변이8 총11검출. FP4/FP8/BF16/FP32/router span132 | deepseek_matrix_formats_e58.out |
| E59 | 2026-12-10 | Qwen3.8 타일 모델의 세 가정 민감도: 라우팅 편향, 가중치 포트 대 ring 링크, MTP 실효 배수 | A: s=1.0에서 clustered 4.28(10.0/14.1 tok/s), random 평균 1.85(19.3/26.9)·16순열 최악 2.01(18.2/25.4), balanced 1.69(20.5/28.6); s=1.5 최악 2.14, balanced 1.44. | qwen38_sensitivity_e59.out |
| E67 | 2026-12-10 | Qwen3.8 거의 0인(dead) gate/up 중간 채널의 모델 전체 표집: 층 20 x expert 4 | 80 expert, 채널 5120개: dead 비율 평균 27.9%(expert 기준 표준오차 3.7%, sd 32.8%), expert별 분포는 양극화: 정확히 0%가 22개, 5% 미만 12, 5~25% 14, 25~50% 11, 50~75% 12, 75% 이상 9 | qwen38_dead_channel_e67.out |
| E66 | 2026-12-10 | Qwen3.8 4-bit 가중치 형식 비교를 깊은 층(layer 45, 91)에서 반복, 거의 0인 gate/up 채널의 구조 확인 | 깊은 층 6텐서 평균 출력 상대 RMSE: FP4+E8M0 올림 0.1172(BF16 scale 대비 x1.18), E8M0 최근접 0.1228(x1.24), FP4+BF16 scale 0.0991, INT4+BF16 0.0956(x0.965), E8M0 16블록 0. | qwen38_weight_format_deep_e66.out |
| E65 | 2026-12-10 | Qwen3.8 수치 기준 v0.2: E4M3 가중치 block scale + 텐서 FP32 scale 구현과 정수 상한 재검증, 실제 텐서 동적 범위 | 정수 상한 32 x 229376 x 12 x 15 = 1,321,205,760 < 2^31 (산술 확인). R=X 일치(합성 6행, 실제 gate_up K=8192 3행·down K=2048 3행), 실제 행의 최대 블록 정수항 1.13e8/3.2e7, seq32와 정 | qwen38_numeric_ref_v02_e65.out |
| E64 | 2026-12-10 | Qwen3.8 4-bit 가중치 형식 비교: 실제 expert 가중치 6개 텐서(layer 0)에서 FP4/INT4, E8M0/BF16/E4M3 scale | 6개 텐서 평균 출력 상대 RMSE(bit/weight): FP4+E8M0 올림 32블록 0.1143(4.25), E8M0 최근접 0.1318(4.25), FP4+BF16 scale 0.0817(4.5), INT4+BF16 scale 0.0803(4.5), FP4+E8 | qwen38_weight_format_real_e64.out |
| E63 | 2026-12-10 | Qwen3.8 수치 기준 v0.1: FP8xFP4 block32 GEMV, GDN delta rule 상태 형식, 라우터 동점 규칙, exp LUT (합성 데이터) | N1: R=X 일치(인코딩 996점, GEMV 4~6행), 블록 dot은 int32 안의 정수(최대 8.8e7). K=8192 24행에서 seq32와 정확합의 BF16 출력 동일, 반올림 전 최대 상대차 1.28e-7. N2 상태 형식별 최대 상대 출력 오차: FP32 | qwen38_numeric_ref_e63.out |
| E62 | 2026-12-10 | Qwen3.8 링크 payload 직렬화와 hot expert 복제 분석, E59 Part B hop 오류 정정 | D: 직렬화 0.293us/hop. cut-through는 phase당 +0.29us뿐이라 tok/s -0.1~-0.3%; store-and-forward는 hop마다 부과되어 B(3+2) 26.8->26.2(t_hop 1us, eff100), 3+1 단방향 24.9- | qwen38_link_repl_e62.out |
| E60 | 2026-12-09 | 260K DDR board 합성 실행 준비·host 자원 점검 | shell syntax PASS, manifest89개 생성·복사 hash 확인. Vivado process0, AC/DC sleep0. Windows free physical1960940KiB/free virtual1516124KiB로 부족하여 실제 Vivado는 실 | zcu104_ddr_synth_preflight_e60.out |
| E61 | 2026-12-10 | DeepSeek 사전배치 weight image·scale 소유권·COPY 계약 | 6경로×4shape image24 lossless왕복·COPY773·C O2/Fraction 수치18행 일치. header/scale/소유권·초중마지막CQ오류·4GiB초과주소 검사,변이12검출. K-tail초과COPY변이가수치검사에서탈출해정확byte예산검사보강후검출.  | deepseek_weight_image_e61.out |
| E68 | 2026-12-11 | DeepSeek native bank commit·tile lease·stop 계약 | 5endpoint lane/strobe465, 형식6×full/tail tile12, AXI burst460의 consumer bank/scale bytes 일치. native 첫/중간/마지막 오류·held B/R·CQ 순서·소유권·stop 경계 검사, 소스변이13/1 | deepseek_native_bank_e68.out |
| E69 | 2026-12-11 | DeepSeek native bank bridge·tile lease·R0 transport 연결 RTL | strict lint 통과. 4seeds bridge2244 case-runs, E61 packed/native image48tile·1840burst의 전체native bytes/guard 일치, 실제 R0transport joint7196case-runs, leas | deepseek_native_bank_rtl_e69.out, deepseek_native_bank_quick_e69.out |
| E70 | 2026-12-11 | DeepSeek frontend/CQ·native controller·port 중재 연결 RTL | strictlint/4seeds controller6224 case-runs·E61 image48tile/COPY432 descriptor-runs의 전체native bytes/guard·consumer read 일치. RTL변이11/11 semantic failure | deepseek_native_controller_e70.out, deepseek_native_controller_quick_e70.out |
| E71 | 2026-12-12 | DeepSeek compact FP4 decoder RTL·native controller 연결 | 단독54×4=216/연결17×4=68 case-runs, 6경로full-tail image12×4=48/COPY432, RTL변이12/12 검출·source27 hash 동일. compactFP4 실제decoder image는8/48. 기존productionquick5 | deepseek_fp4_decoder_e71.out; deepseek_fp4_decoder_quick_e71.out |
| E72 | 2026-12-12 | DeepSeek FP4 matrix consumer layout·scale·partial·port 계약 | 5shape×3stallseed matrix15/row129/Ktile27, gradualunderflow·overflow·zero경계5, control36, semantic source변이16/16 검출·source14hash. 기존acc/CPU/gen/fpga/ba | deepseek_matrix_consumer_e72.out |
| E73 | 2026-12-13 | DeepSeek R1-C0 consumer 제어·입출력·fault→stop RTL | 단독hold5, 62사례×4seed=248case-runs/정상·tail·복구104tile-runs, RTL변이17/17·source25hash PASS. 기존productionquick50/50 OK·exit0·보고cycle delta0. checkpoint노출·ma | deepseek_consumer_control_e73.out; deepseek_consumer_checkpoint_prefx_e73.out; deepseek_consumer_start_fault_prefx_e73.out; deepseek_consumer_quick_e73.out |
| E74 | 2026-12-13 | DeepSeek 요구사항1.0-review·수치qualification 준비 | CPU보충17(FP8×FP8 12/FP4반례3/attention2) C O0/O2·독립기준일치, quant52/build 및음성3. invalidguard19·semantic변이14/14검출·요구12/예산12. E41 schema1기존37불변·GPU실행아님. | deepseek_profile_v1_e74.out |
| E75 | 2026-12-13 | 공유DDR two-PHY 소유권인계·선형TP 소프트웨어계약 | protocol 거부52·opaqueu32 collective36(N2/4/8/16×길이1/17/5120×seed3)/message468/handoff936·semantic변이16/16·source6hash PASS. topology16/capacity8/schedul | deepseek_shared_ddr_e75.out |
| E76 | 2026-12-13 | DDRC/PHY 인계지원 조사·지연요구 역산 | 공개source4·vendor질문9·구간6template·h요구216행. 실제h상하한null·실제지원미확정유지. 구간/역산/E75forward경계교차·invalid15·semantic변이9/9·source3hash PASS. | deepseek_phy_handoff_e76.out |
| E77 | 2026-12-14 | ZCU104 DDR1 논리mailbox 실RTL/host 검증·실보드kit | 정상15/음성3 RTL18·payload17112u32/check234005·기존E51STOP/drain414통과. FW변이XOR/ACK/OUT/STRIDE/BOUND5검출, host15tests/결과오류7모드·기존host변이5/SIGTERMfault검출·source1 | zcu104_mailbox_e77.out; zcu104_mailbox_rtl_e77.out; zcu104_mailbox_host_e77.out; zcu104_mailbox_counter_prefx_e77.out |
| E78 | 2026-12-14 | DeepSeek R1-C1 FP8×FP4 산술RTL 후보·실제consumer연결 | C O0/O2+독립Fraction279사례4234행·유한FP8×FP4 product4064조합. 단독RTL같은사례/행+stop48/invalid8. 실제R0/CQ/compactdecoder/native/consumer/math연결4seed×32=128case/tile1 | deepseek_matrix_math_e78.out; deepseek_matrix_math_padding_prefx_e78.out; deepseek_matrix_math_quick_e78.out |
| E79 | 2026-12-14 | FP8×FP8·BF16/router 실제산술/native consumer·R0연결 RTL | C O0/O2/Fraction65matrix/77tile/275rowtile. 4seed native308tile 및실제AXI COPY/CQ/native/lease/math joint308tile. RTL변이11/11·전체top lint·source전후hash JSON | deepseek_dense_e79.out; deepseek_extended_quick_e80.out |
| E80 | 2026-12-14 | per-head BF16 latentKV QK/online64/AV/sink/divide 실제RTL 후보 | 21head/1233BF16 C O0/O2일치·host/PythonBF16차이0·hostden최대상대차1.0083987515e-7(새GPU허용오차승인아님). 실제RTL4seed84head·각stop9phase/invalid10/native비유한KV·scoreoverfl | deepseek_attention_e80.out; deepseek_extended_quick_e80.out |
| E81 | 2026-12-15 | SRAM 수명·선택 역할 재산정과 MB/MiB 후보 검토 | 62역할·poolspan합446960B(shared224112/attention72576/weight33024/matrix2560/code65536/control8192/TP40960).16/32/64/128 MB/MiB8안·handoff민감도40안. h100us/B8 | deepseek_sram_roles_e81.out |
| E82 | 2026-12-15 | 공통 native SRAM backend와 AXI bridge 실제저장체 연결 RTL | native latency1/3/8×4seed=12runs 각836거래. 실제AXI bridge+SRAM latency1/3×4seed=8runs 각116read. BE/GUARD/HOLD/AXI_QUIET functional RTL변이4종 검출·source7hash. | deepseek_native_sram_e82.out; deepseek_native_sram_mutation_lint_e82.out; deepseek_native_sram_define_lint_e82.out; deepseek_sram_quick_e82.out |
| E83 | 2026-12-15 | DDR5 고정 소스 취득·격리 실행과 미통과 smoke 재현 | 네트워크12081477B(JSON포함), source3/wheel12 digest15·설치된주요source4hash확인. offline pip check/RTL생성/빌드 성공. smoke exit1, read16/16불일치(최상위byte0), tINIT2 ERROR1· | deepseek_ddr5_e83.out; deepseek_ddr5_smoke_e83.out; deepseek_ddr5_diagnostics_e83.out |
| E84 | 2026-12-15 | DDR5 native64 정렬·초기화 오류 해결과 x8 mask 기능 검증 | 4seed(1/7/23/101) 모두exit0. 각131주소/1703write/1703read/1703모델저장check·REF101·불일치0·ERROR/WARN0,합계write/read/check각6812건. TX/RX UI제거·maskFIFOread제거·mask폭축소 | deepseek_ddr5_native_e84.out; deepseek_ddr5_native_diagnostics_e84.out |
| E85 | 2026-12-16 | DDR5 AXI128·64bit 주소 guard·backpressure 실제 RTL 검증 | AXI4seed(1/7/23/101) 모두exit0:각132write/130read/negative31,총write528/read520·negative124포함,모델byte580560비교·불일치0·ERROR/WARN0. 각AW/AR/Wstall8/89/8·backend | deepseek_ddr5_axi_e85.out; deepseek_ddr5_axi_diagnostics_e85.out; deepseek_ddr5_axi_native_regression_e85.out; deepseek_ddr5_guard_lint_e85.out; deepseek_ddr5_guard_define_lint_e85.out |
| E86 | 2026-12-16 | 실제 R0 DMA와 DDR5 controller/model 및 SRAM 통합 | 4seed 각CQ271/의도오류5/reset7/CQheld4607cycle/hostwrite196/read667/byte595968비교. 합계CQ1084/byte2383872·불일치0·모델ERROR/WARN0. 실제RTL변이8/8컴파일후exit1 의미오류검출. stri | deepseek_ddr5_dma_e86.out; deepseek_ddr5_dma_diagnostics_e86.out; deepseek_ddr5_dma_axi_regression_e86.out; deepseek_ddr5_dma_lint_e86.out; deepseek_ddr5_dma_define_lint_e86.out |
| E87 | 2026-12-16 | 실제 CV32E40P/DM/FW 제어와 DDR5 memory subsystem 통합 | 4seed CQ/IRQ각4(총16)·실제DECERR각1/reset각1·독립DRAM257byte각비교·SRAMword각1·ERROR/WARN0·JTAGhalt/DPC/resume각1·변이5/5검출 | deepseek_cpu_e87.out; deepseek_cpu_diagnostics_e87.out; deepseek_cpu_doorbell_prefx_e87.out; deepseek_cpu_tag_prefx_e87.out |
| E88 | 2026-12-16 | DMA 비행 중 DM/global warm reset drain과 실제 CPU 재부팅 | 4seed×14case=56실행·warmreset52회·저장byte71456비교·ACKproperty2848회·모델ERROR/WARN0·제어부unit90조건·실RTL변이4/4+unit조기flush변이검출·E87CPU4seed회귀통과 | deepseek_reset_e88.out; deepseek_reset_diagnostics_e88.out; deepseek_reset_cpu_regression_e88.out; deepseek_reset_unit_e88.out; deepseek_reset_unit_mut_e88.out; deepseek_reset_lint_e88.out; deepseek_reset_redundant_mut_e88.out |
| E89 | 2026-12-16 | 공통 SRAM native port를 DMA bridge·decoder·consumer가 arbiter로 공유 | latency1/3/8×seed4=12실행전부통과. 실행당decode6(K32/64/96/512 및 동시scale읽기·permit0 write)·AXI약381burst·consumer260접근·STOP4회. strict -Wall/SYNTHESIS define lint | deepseek_shared_store_e89.out |
| E90 | 2026-12-17 | E86 shell에 shared SRAM store 연결(DMA 단독 client)과 permit 철회 의미 보존 | 1차(arbiter dma_allow=dma_permit_i): E87/E88 통과, E86 DMA 4seed 전부 실패(CQ status=2 bytes=0, 기대2/256; prof/deepseek_ddr5_dma.cpp:277). 원인확인 실험: arbiter al | deepseek_shell_shared_e90.out |
| E91 | 2026-12-19 | E86 shell에 실제 FP4 decoder 연결(lease 없이 외부 권한) | 기준 통과(seed1): decode5·거부5·soft reset1·job44·store바이트1347584 일치·decoder 읽기2432/쓰기4864(=4*K/2, 4*K, K합1216와 일치). 변이 9/9 검출. 회귀: E86 DMA 4seed ERROR/WARN | deepseek_decode_e91.out |

## 2. 실험별 기록

### E01 FPU: xsim RTL vs 합성 네트리스트 (2026-11-22)

- **목적**: 전체 칩 xsim과 Verilator의 cycle 차이(4,347,318 vs 4,501,912)가 FPU에서 오는지 분리한다.
- **구성 / 명령**: fpga/xsim/run_fpu_test.sh. 벡터 1,402개(MUL 301, ADD 300, DIV 300, SQRT 300, I2F 201; numpy float32 기준, 정상 범위, RNE), FPU_LAT 4, flags 0x400 고정.
- **결과 (측정값)**: xsim RTL 671/1402 (틀린 것: MUL 301/301, I2F 201/201, ADD 229/300; DIV, SQRT는 모두 정확. 첫 오류 #0: 0x3d1d9db1 × 0x3d1d9db1 = 0x7f800000, 기대 0x3ac21598). 합성 네트리스트(xsim) 1402/1402. Verilator RTL은 1402/1402로 확인했음(원본 출력 파일 없음).
- **관찰**: MUL과 I2F는 전부 틀리고 ADD는 일부만 틀리며 DIV, SQRT는 맞다. 지수를 계산하는 경로가 의심된다.
- **의견 / 해석 (확신도)**: 합성 결과는 맞고 xsim RTL만 틀리므로 하드웨어 결함이 아니라 시뮬레이터 평가 문제로 본다. 확신: 높음(E02, E03에서 입증).
- **정정 · 한계**: Verilator 1402/1402의 원본 출력은 보존되지 않았다.
- **영향 · 후속**: 원인 추적을 E02로 이어감. 전체 칩 불일치의 원인이 FPU 하나라는 뜻은 아니었음(E04에서 확인).
- **원본 데이터 (docs/experiments/raw/)**: fpu_after.out, fpu_net.out

### E02 xsim 최소 재현: 포맷 표의 변수 인덱스 읽기 (2026-11-22)

- **목적**: FPU 오류의 원인을 가장 작은 코드로 특정한다.
- **구성 / 명령**: fpga/xsim/tb_fpfmt.sv: fpnew_pkg의 FP_ENCODINGS와 같은 구조(packed array of packed struct)를 변수 인덱스, 상수 인덱스, 연결 상수, case 함수로 읽어 비교.
- **결과 (측정값)**: 변수 인덱스: 5개 포맷 모두 exp=7, man=7, bias=63 (기대 exp 8/11/5/5/8, man 23/52/10/2/7). 상수 인덱스: exp 8, 11, 5, 5, 8로 정확. case 함수: 정확. 연결 상수 표도 변수 인덱스에서 exp=7.
- **관찰**: bias 63 = 2^6−1이라 지수 합이 64 어긋나며, 이것은 MUL, ADD, I2F의 오류 양상과 맞는다.
- **의견 / 해석 (확신도)**: xsim이 packed array of packed struct의 변수 인덱스 읽기를 잘못 평가한다. 확신: 높음(상수 인덱스와 case는 정확).
- **정정 · 한계**: xsim이 왜 7을 돌려주는지(내부 평가 방식)는 모른다. 벤더에 보고할지는 사용자 판단.
- **영향 · 후속**: 우회 패치 fpga/xsim/xsim_workaround.py. docs/XSIM_VS_VERILATOR.md의 원인 1.
- **원본 데이터 (docs/experiments/raw/)**: fpfmt_repro.txt

### E03 FPU: 우회 패치 효과 (2026-11-22)

- **목적**: E02의 원인이 맞는지 패치 전후 결과로 확인한다.
- **구성 / 명령**: xsim_workaround.py가 fp_width, exp_bits, man_bits, bias를 상수 인덱스 case로 바꾼 작업 복사본으로 run_fpu_test.sh 재실행.
- **결과 (측정값)**: xsim RTL 1402/1402, 합성 네트리스트 1402/1402.
- **관찰**: 패치 전 671/1402가 패치 후 1402/1402로 바뀜.
- **의견 / 해석 (확신도)**: 원인 확정. 확신: 높음.
- **정정 · 한계**: 패치는 xsim 작업 복사본에만 적용한다. 저장소의 RTL은 바꾸지 않았다.
- **영향 · 후속**: run_xsim.sh가 기본으로 패치를 적용(FIXFMT=0으로 끔).
- **원본 데이터 (docs/experiments/raw/)**: fpu_workaround.out

### E04 전체 칩 xsim: 멈춤 추적과 해결 (2026-11-23)

- **목적**: FPU 패치 후에도 전체 칩 xsim이 DONE에 도달하지 못하는 원인을 찾는다.
- **구성 / 명령**: 이미지 prof/chip_full_opta_d2/image_1.bin(Verilator는 157,437 cycle에 DONE). fpga/xsim/run_xsim.sh, TRACE_N, PC_FROM/PC_TO, tb_chip.sv의 IF, VFU, XSPROBE 추적, compare_trace.py.
- **결과 (측정값)**
  - (a) FPU 패치만: 약 15시간 뒤에도 DONE 없음, 로그 "TB running 232,500,000"에서 수동 종료(정상은 약 157,000 cycle).
  - (b) CPU 데이터 포트 trace(20만 cycle, Verilator 20,133 이벤트): 처음에는 18 cycle에서 "Verilator 0 / xsim x" 차이로 보였으나 저장(store) 응답의 의미 없는 값이었다. 이를 제외하면 4,462 이벤트가 동일하고 cycle 9,910 이후 xsim은 요청이 없다(Verilator는 10,085에 다음 요청).
  - (c) 명령 fetch 9,900~10,300: 0x0100013c~0x01000148 루프 반복(acc_vfu_sum의 busy 폴링, 레지스터 0x30000044). FPU(APU) 요청 없음.
  - (d) VFU: 10,032~10,035 st=1(LOAD) cmd=6(softmax2) n=1, 10,036에 st=6(XS) 진입 후 계속 6 (rsp=1, iss=1, rd_v=1, max=0x3ffe90a4).
  - (e) XSPROBE: 10,036에는 rd_ok=0(rd_st_q가 아직 1), 10,037부터 st==XS, src<n, rd_ok(식 직접 계산도 1), 크레딧(0<32) 모두 참인데 x_req=0. 테스트벤치에서 직접 부른 rd_ok는 1.
  - (f) vfu.sv의 rd_ok를 작업 복사본에서 인라인(5곳): DONE run_cycles=157,433(3분 30초), 덤프 2 MiB가 Verilator와 동일(sim.cpp는 157,437).
- **관찰**: 원소 1개(n=1)의 softmax2에서 멈춘다. 상태가 XS로 들어간 다음 cycle에 rd_st_q가 바뀌는데, 그 사이 assign의 인자(상태 상수, src_q)는 바뀌지 않는다.
- **의견 / 해석 (확신도)**: assign이 함수 인자만 감시하고 함수가 읽는 모듈 변수(rd_v_q, rd_st_q, rd_elem_q)의 변화에는 재평가하지 않는다고 해석한다. 인라인 패치로 해결된 것이 이 해석을 지지한다. 확신: 중간~높음.
- **정정 · 한계**: 이것이 xsim 버그인지 표준(LRM)이 허용하는 동작인지는 확인하지 않았다. 중간에 "SRAM 0 워드 미적재가 원인"이라고 추정했으나 근거가 의미 없는 차이였고 철회했다. xsim 15시간 대기는 로그 단위(cycle)와 예상 종료를 확인하지 않은 제 오판이다. 이전 불일치(4,347,318 vs 4,501,912)에서 패치별 기여는 분리하지 않았다. 합성 후 전체 칩과 보드는 미확인.
- **영향 · 후속**: docs/XSIM_VS_VERILATOR.md 원인 2, 규칙 R2, R10. 저장소 RTL의 rd_ok 수정 여부는 결정 D3(미정).
- **원본 데이터 (docs/experiments/raw/)**: trace_compare.txt, trace_compare2.txt, xsim_hang_window_trace.txt, xsim_fix.out, xsim_probe.out, xsim_vfu.out, xsim_pc.out, xsim_trace.out, xsim_full.out

### E05 FPU 벡터 확장(경계값, SUB/F2I/비교), 연속 요청, 변이 시험 (2026-11-23)

- **목적**: V-F1, V-F3, V-F4: 펌웨어가 쓰는 연산과 경계 피연산자, 파이프라인 중첩을 확인하고 시험이 틀림을 잡는지 본다.
- **구성 / 명령**: fpga/xsim/fpu_vectors.py(5열: op a b c flags), fpu_compare.py, fpu_verilator.cpp(stream 모드: 같은 연산 그룹을 매 cycle 요청). 벡터 3,896 = 기존 1,402 + 정상 범위 1,000 + 경계값 1,494. Verilator는 파이프라인 구성 AFTER, DISTRIBUTED 각각. 기대값: numpy float32와 RISC-V F 규칙(NaN은 0x7fc00000, fcvt.w.s 포화, NaN 비교는 0).
- **결과 (측정값)**
  - xsim RTL 3896/3896, 합성 네트리스트 3896/3896, Verilator RTL 3896/3896(일반 2구성 + 연속 2구성 = 4회).
  - 연속 요청: ADDMUL 1,768 ops / 1,771 cycles(1.00 cycle/op), NONCOMP 689 / 692(1.00), CONV 533 / 536(1.01), 동시 진행 최대 3개. DIVSQRT 906 ops / 12,172 cycles(13.43 cycle/op), 동시 1개. 요청 없는 결과 0건.
  - 변이 시험(입력만 바꾸고 기대값은 그대로): SUB를 ADD로 보내면 3505/3896(SUB 273/300 오류), F2I의 RTZ를 RNE로 바꾸면 3773/3896(F2I 119/300), 비교를 LT에서 LE로 바꾸면 3780/3896(FLT 100/400), I2F를 부호 없음으로 바꾸면 3891/3896(edge-I2F 5/13).
  - 기대값에 들어 있는 특수 결과: 정규 NaN 399개, Inf 219개, subnormal 76개.
- **관찰**: 경계값까지 모두 일치했고, 연속 요청은 ADDMUL, NONCOMP, CONV에서 실제로 겹쳤다(동시 진행 3개).
- **의견 / 해석 (확신도)**: 이전에 우려한 subnormal, Inf, NaN, ±0과 펌웨어가 쓰는 SUB, F2I, 비교 연산이 RISC-V F 규칙과 일치한다. 확신: 중간~높음(기대값은 제가 규칙으로 만든 것).
- **정정 · 한계**: 예외 플래그는 비교하지 않았다(V-F2). 기대값은 독립 기준기(Spike 등)와 대조하지 않았다. xsim과 합성 네트리스트의 연속 요청은 구현하지 않았다. 서로 다른 연산 그룹 사이의 중첩은 시험하지 않았다. 처음에 FPU 빈칸을 "FMA, min, max"로 짚었으나 펌웨어는 쓰지 않았고(fw.dis 0건) 실제 빈칸은 SUB, F2I, 비교였다.
- **영향 · 후속**: V-F1, V-F3 통과, V-F4 부분. 검증 계획서와 규칙 R11.
- **원본 데이터 (docs/experiments/raw/)**: fpuv_run.out, fpu_xsim_new2.out

### E06 사고: 낡은 결과 파일과 비교 (2026-11-23)

- **목적**: (의도하지 않은 결과) E05의 첫 xsim 실행 결과를 어떻게 해석할지 기록한다.
- **구성 / 명령**: run_fpu_test.sh를 3,896 벡터로 실행. run_fpu_test.tcl은 fpu_out_rtl.hex가 있으면 RTL 시뮬레이션을 건너뛴다.
- **결과 (측정값)**: "rtl: 1402/3896 correct (result lines 1402, expected 3896)"와 카테고리별 전부 오류, 네트리스트는 3896/3896.
- **관찰**: 결과 줄 수(1,402)가 기대값 줄 수(3,896)와 달랐다. 이전 1,402 벡터 실행의 결과 파일을 읽은 것이다.
- **의견 / 해석 (확신도)**: RTL 결과는 무의미하다. 네트리스트 시뮬레이션은 매번 새로 돌므로 3896/3896은 유효. 제 확인 부족이다.
- **정정 · 한계**: RTL 쪽 새 결과는 스크립트를 고친 뒤 다시 돌려 얻었다(E05).
- **영향 · 후속**: run_fpu_test.sh가 실행 시작 때 결과 파일을 지움. 규칙 R11.
- **원본 데이터 (docs/experiments/raw/)**: fpu_xsim_new.out

### E07 AXI 외부 읽기 master(axi_ext_rd) 단독 시험 (2026-11-23)

- **목적**: V-A2: 4 KB 경계, 슬레이브 지연과 정지, 오류 응답, 파라미터 범위를 확인한다.
- **구성 / 명령**: acc/tb_axi_ext_rd/(tb.cpp, run.sh, checks.sh). 무작위 AXI 슬레이브(ready 확률 1/0.5/0.1, 긴 정지, 지연 0~200 cycle, R beat 간격)와 가속기 line 요청(4 KB 경계 걸침, 긴 연속, 점프, 반복, 내림차순) + CPU word 읽기. 매 cycle 프로토콜 검사와 주소 해시 데이터 비교. 일반 21 seed, 오류 주입 11 seed.
- **결과 (측정값)**
  - 5개 구성 모두 PASS (구성 MAXB/CRED/TD: acc line 합계 107,914, CPU 읽기 6,562, beat 114,476):
  - 16/48/8: burst 24,788, 최대 동시 burst 8, 최대 미해결 line 49. 오류 주입 burst 29,248.
  - 8/16/2: burst 32,616 (오류 주입 32,678), 최대 미해결 line 16.
  - 4/8/2: burst 44,979 (36,299), 8.   32/48/8: burst 22,205 (28,901), 49(오류 주입은 48).   48/63/4: burst 19,520 (24,991), 64(오류 주입은 62).
  - 평균 burst 길이(= 107,914 / burst 수): 4.35, 3.31, 2.40, 4.86, 5.53 line.
  - 오류 주입: 오류 beat 뒤 err_o가 켜지고(3 cycle 이내) 데이터 경로가 멈추지 않으며 리셋으로 지워짐.
  - 구성 제약 탐침: TD=1, 3, 6은 실패(응답 데이터가 한 칸씩 밀림), MAXB 64/CRED 48은 요청 190/3,399 발행 후 정지(deadlock), MAXB 16/CRED 8은 66/3,399 후 정지.
  - 변이 5건 모두 검출: 4 KB 검사 제거("burst 401aafc0 len 7 crosses 4 KB"), 오류 플래그 제거(오류 주입에서 "err_o not set"), 크레딧 제거("50 lines outstanding > CRED+1 49"), CPU word 선택 오류, TD 한도 제거("9 bursts outstanding > TD 8").
- **관찰**: 미해결 line이 CRED+1까지 쓰인다(CPU 읽기는 크레딧 제한 밖). 무작위 계획의 평균 burst 길이는 2.4~5.5 line으로 짧다.
- **의견 / 해석 (확신도)**: 파라미터 제약 2개(CRED ≥ MAXB, TD는 2 이상의 2의 거듭제곱)는 RTL 결함이라기보다 허용 범위 문제이고 기본값에서는 안전하다. TD=1, 3에서 응답이 밀리는 이유는 태그 포인터 폭 가설이며 확인하지 않았다. 확신: 제약의 존재는 높음, 원인은 낮음.
- **정정 · 한계**: 평균 burst 길이는 무작위 계획 기준이라 실제 가중치 스트림의 값이 아니다. 전체 칩에서의 오류 주입은 하지 않았다. 마스터 쪽 백프레셔는 rready=1이라 없다. 첫 실행은 빌드 폴더가 없어 시험이 한 번도 돌지 못했는데 알림은 "completed"였다(출력을 확인해 발견).
- **영향 · 후속**: V-A2 통과. V-P3는 MAXB를 늘릴 때 CRED와 외부 FIFO(64 line)도 키워야 함. 결정 D7(오류 정책과 파라미터 어서션).
- **원본 데이터 (docs/experiments/raw/)**: axi_ext_rd_1.out, axi_checks.out

### E08 GEMV, VFU 버퍼 한계 초과 동작 (2026-11-23)

- **목적**: V-A1: 한계 안과 한계 초과에서 하드웨어가 어떻게 동작하는지, 보호가 있는지 확인한다.
- **구성 / 명령**: 코드 확인: acc/gemv_acc.sv와 acc/vfu.sv에 $error, assert, 클램프가 없음(문서상 한계는 N ≤ XBUF, D ≤ YBUF, VFU n ≤ BUF). w8/overlimit.sh(run_test_w8.py에 TEST_CASES, TEST_MAXCYC 추가)와 vfu/overlimit.sh(run_test.py에 TEST_LN 추가). 시뮬레이터 obj_soc(버퍼 512)와 obj_soc_big(버퍼 1024, TEST_BIG=1). 사례: 한계, +1, +8, 2배, 양쪽 동시. VFU는 softmax, divsoftmax, softmax2에 청크 길이 512, 513, 520, 1024(테스트당 4,096 원소).
- **결과 (측정값)**
  - GEMV 버퍼 512 빌드: 512×8 통과, 8×512 통과. 초과: 513×8 실패(출력 8개 전부 틀림), 520×8(7개), 1024×4(4개), 8×513(4개), 8×520(8개), 4×1024(512개), 513×513(452개). 모두 종료 표식 0x600d600d, 센티널 위반 0, 소요 3분.
  - GEMV 버퍼 1024 빌드: 1024×8, 8×1024 통과. 초과: 1025×8(7개), 1032×8(6개), 2048×4(4개), 8×1025(4개), 8×1032(8개), 4×2048(953개) 실패. 1025×1025는 크기 필터(n×d > 1 MiB)로 사례 0개, 판정 없음.
  - VFU 버퍼 512: 길이 512는 불일치 0. 길이 513: softmax 14, divsoftmax 3,080, softmax2 21(그중 합계 불일치 7), 합 3,115. 길이 520: 2,128 / 3,640 / 119(합계 7), 합 5,887. 길이 1024: 4,096 / 4,096 / 4,087(합계 4), 합 12,279. 하드웨어 cycle은 한계 안과 거의 같음(약 348,000 / 374,000 / 160,000)이라 멈추지 않음.
- **관찰**: 모든 초과 사례에서 시뮬레이션이 정상 종료하고 cycle 수가 거의 달라지지 않으며 오류 신호가 없다. 한 칸만 넘어도(513) 틀린 값이 나온다. GEMV 513×8에서는 출력이 전부 틀렸다.
- **의견 / 해석 (확신도)**: 버퍼 인덱스 폭($clog2(512) = 9비트)에서 인덱스가 되감겨 앞쪽 원소를 덮는다는 가설이 관찰과 맞는다(513×8 전부 틀림, VFU에서 한 칸 초과에도 다수 불일치). 확신: 중간(내부 신호는 보지 않았다). 펌웨어 규칙을 어기면 조용히 틀리는 설계이므로 시뮬레이션 전용 어서션을 권고한다.
- **정정 · 한계**: 되감김은 직접 확인하지 않은 가설이다. VFU는 softmax 계열(2, 5, 6)만 시험했다(silu, 나눗셈 계열은 미시험). 512 빌드의 시험 메모리 배치는 d, n = 1024까지 영역을 침범하지 않지만(4 KB 영역), 이보다 큰 사례는 1024 빌드의 BIG 배치로만 시험했다. 한계 초과 시험은 펌웨어가 지켜야 하는 규칙을 일부러 어긴 것이며, 현재 펌웨어가 어기는 경우가 있다는 뜻이 아니다.
- **영향 · 후속**: V-A1은 "부분"(한계 안 통과, 초과는 정의되지 않음). 결정 D7을 버퍼 한계 어서션까지 확장. 15M 펌웨어 포팅(V-G4)에서 한계 규칙(분류기 청크 1024)을 확인해야 함.
- **원본 데이터 (docs/experiments/raw/)**: a1_overlimit_512.out, a1_overlimit_1024.out, a1_vfu_overlimit.out

### E09 FPU 연속 요청: xsim RTL과 합성 네트리스트 (2026-11-24)

- **목적**: V-F4의 남은 부분: 연속 요청 모드를 xsim RTL과 합성 네트리스트에서도 확인한다.
- **구성 / 명령**: fpga/xsim/tb_fpu.sv에 STREAM 정의 모드 추가(요청 발행 process와 결과 수집 process를 fork로 분리, 같은 연산 그룹을 매 cycle 요청, 결과는 원래 벡터 순서로 저장). fpga/xsim/run_fpu_test.tcl이 rtl, rtl_stream, net, net_stream 4개 시뮬레이션을 실행. 벡터 3,896개(E05와 동일).
- **결과 (측정값)**
  - rtl 3896/3896, net 3896/3896, rtl-stream 3896/3896, net-stream 3896/3896, 요청 없는 결과 0건(소요 1분 42초).
  - RTL 연속 통계: ADDMUL 1,768 ops / 1,771 cycles (동시 진행 최대 3), DIVSQRT 906 / 12,172 (1), NONCOMP 689 / 692 (3), CONV 533 / 536 (3). Verilator(E05)와 cycle 수까지 같다.
  - 합성 네트리스트 연속 통계: ADDMUL 1,772 cycles (최대 4), DIVSQRT 12,173 (1), NONCOMP 693 (4), CONV 537 (4).
- **관찰**: 네트리스트는 모든 그룹에서 RTL보다 1 cycle 길고, 파이프라인 그룹은 동시 진행이 하나 더 많다(3→4). 결과 값과 순서는 모두 맞다.
- **의견 / 해석 (확신도)**: 값과 순서가 맞으므로 V-F4는 통과로 본다. 1 cycle 차이는 UNISIM 플립플롭의 출력 지연(약 100 ps로 추정)과 시험대의 결과 샘플 시점(#0.1 ns)이 겹쳐 결과가 한 cycle 늦게 보이는 시험대 효과일 가능성이 있다. 확신: 낮음(확인하지 않음). 합성된 파이프라인의 실제 지연이 1 cycle 다를 가능성은 배제하지 못했다.
- **정정 · 한계**: 서로 다른 연산 그룹 사이의 중첩은 시험하지 않았다. 1 cycle 차이의 원인은 미확인이다. 샘플 시점을 클럭 하강 에지로 바꾸어 다시 재면 구분할 수 있다.
- **영향 · 후속**: V-F4 통과. D4(합성 후 전체 칩 시뮬레이션)의 시험대는 결과 샘플을 posedge+0.1 ns가 아니라 negedge에서 하도록 설계한다.
- **원본 데이터 (docs/experiments/raw/)**: fpu_xsim_stream.out

### E10 CPU, GEMV, VFU 동시 접근 (V-A3) (2026-11-24)

- **목적**: CPU와 가속기, 그리고 가속기끼리 동시에 활동할 때 결과가 순차 실행과 같은지 확인한다.
- **구성 / 명령**: 펌웨어 시험 acc/tb_conc/test_conc.c와 run_test.py, SoC 시뮬레이터 obj_soc/Vsoc_top. 데이터: GEMV 256×128 int8(모드 D), VFU softmax 512, CPU 계산은 256워드 6회 반복(별도 메모리). 먼저 세 작업을 블로킹으로 실행해 시간을 잰다(보정: GEMV 8,780 cycle, VFU 24,991, CPU 17,723). 시나리오마다 시뮬레이터를 새로 실행. 가속기를 실행하지 않은 쪽은 비교에서 제외.
- **결과 (측정값)**
  - 시나리오 1(GEMV 중 CPU 계산): 불일치 0, CPU 6회 중 2회가 GEMV 실행 중에 끝남, 17,781 cycle. 통과.
  - 시나리오 2(VFU 중 CPU 계산): 불일치 0, 6회 모두 VFU 실행 중에 끝남, 25,000 cycle. 통과.
  - 시나리오 3(GEMV 실행 ⅓ 지점에서 VFU 시작, 그때 GEMV busy=1): GEMV 시간 초과(busy가 풀리지 않음), GEMV 출력 128/128 틀림, VFU 출력 508/512 틀림, CPU 불일치 0, 1,770,760 cycle.
  - 시나리오 4(VFU 실행 ⅓ 지점에서 GEMV 시작, 그때 VFU busy=1): 불일치 0, 시간 초과 없음, 51,461 cycle(순차 합 8,780 + 24,991 + 17,723 = 51,494와 거의 같음).
  - 같은 시험을 두 번 실행해 결과가 같았다(결정적).
- **관찰**: 가속기끼리의 겹침은 비대칭이다. VFU 실행 중 GEMV를 시작하면 GEMV의 요청이 막혔다가 풀려 직렬화되어 정상이고, GEMV 실행 중 VFU를 시작하면 GEMV가 멈추고 두 결과 모두 틀린다.
- **의견 / 해석 (확신도)**: 코드 읽기(acc/soc_top.sv)로 세운 가설과 맞는다: GEMV와 VFU가 메모리 포트를 하나 공유하고 소유권을 vfu_busy 하나로 정하므로, GEMV가 읽기 응답을 기다리는 중에 VFU가 시작되면 그 응답이 GEMV에서 막히고 VFU로 전달된다. 확신: 중간(내부 신호는 보지 않았다). 펌웨어는 매번 busy를 폴링하고 다음 명령을 시작하므로 정상 동작에서는 이 경우가 생기지 않는다. 하드웨어가 이를 막지는 않는다.
- **정정 · 한계**: 한 가지 크기와 한 가지 시작 시점(⅓)만 시험했다. CPU가 가속기와 같은 메모리 영역을 동시에 접근하는 경우는 정의되지 않은 동작이라 시험하지 않았다. CPU와 두 가속기를 모두 동시에 돌리는 경우도 시험하지 않았다. 첫 실행은 시험 오류로 판정할 수 없었다(실행하지 않은 가속기를 비교, 겹침 여부를 기록하지 않음). 보정을 넣고 고쳐서 이 결과를 얻었다.
- **영향 · 후속**: V-A3 "부분". 결정 D7에 "GEMV 실행 중 VFU 시작을 하드웨어가 막거나 대기시킬지"를 추가. 펌웨어 규칙(항상 busy 폴링 후 다음 명령)은 지켜야 하는 요구사항이 됨.
- **원본 데이터 (docs/experiments/raw/)**: a3_conc.out

### E11 합성 후 전체 칩 시뮬레이션(D4)의 준비와 막힘 (2026-11-24)

- **목적**: V-S1: 합성된 하드웨어(소자 수준 네트리스트)가 Verilator RTL과 같은 결과를 내는지 전체 칩과 같은 이미지(157,437 cycle)로 확인한다.
- **구성 / 명령**: fpga/synth.tcl에 NETLIST 토큰 추가, soc_chip을 125 MHz 목표로 합성(구현 없음, FPU 레지스터 DISTRIBUTED, 작업 폴더 /mnt/e/fpga_work/chip_net). xsim: fpga/xsim/run_xsim_net.sh, run_xsim_net.tcl, tb_chip.sv(NETLIST 조건: 내부 신호 추적 제외, GSR 200 ns 대기, +LOADMAX, +MAXCYC). Verilator: fpga/xsim/net_verilator/(prep.py, prim_models.v, net_top.sv)로 lint.
- **결과 (측정값)**
  - 합성: 5분 45초, 네트리스트 45,394,243 바이트(약 789,000줄), LUT 60,189, 레지스터 20,675, URAM 64, DSP 93, BRAM 7, 합성 단계 WNS −0.499 ns(구현 전 값). 소자 25종 89,803개(LUT6 28,051, FDCE 18,083, LUT5 13,397, LUT3 8,063, LUT4 7,089, LUT2 6,313, LUT1 2,693, FDRE 2,468, CARRY8 1,554, MUXF7 904, MUXF8 397, RAM64M8 176, RAM32M16 139, FDSE 95, DSP48E2 93, SRL16E 93, RAM32M 65, URAM288 64, 그 외 소수), 시뮬레이터 인스턴스 107,091개.
  - xsim: 3분 31초 후 오류 "Vivado Simulator license tier BASIC ... Number of instances in this design, 107091, exceed maximum allowed 50000". 시뮬레이션이 시작되지 않음.
  - Verilator 1차 lint(4초): 오류 10건 = FDRE, FDSE, FDCE, FDPE, SRL16E 모델의 Verilog-1995 deassign 미지원 5건, URAM288, RAMB18E2, RAMB36E2, SRL16E의 specify 블록(PATHPULSE$ 식별자) 문법 오류 4건, 제 주석이 Verilator 지시어로 오인된 1건.
  - 조치: FF 5종은 직접 동작 모델(prim_models.v), 나머지 모델은 specify 블록 제거. 2차 lint(27초): 오류 51건으로 줄었고 모두 CARRY8(3,708건)과 DSP48E2(1,292건) 입력의 "tristate in top-level IO"(모델의 X !== 1'bz 연결 판별). 조치: 판별을 상수로 치환.
  - 3차 lint: 변환 단계가 10분을 넘겨 메모리 6.5 GB(호스트 7.9 GB, 여유 88 MB)에 도달해 메모리 부족 위험으로 중단. 결과 없음.
- **관찰**: xsim은 라이선스 한도에, Verilator는 메모리에 막힌다. 작은 FPU 네트리스트는 xsim에서 정상(3,896/3,896).
- **의견 / 해석 (확신도)**: Verilator 메모리 급증의 원인은 소자마다 INIT 파라미터가 달라서 인스턴스마다 모듈 사본이 만들어지기 때문으로 추정한다(미검증). 선택지: (a) xsim 라이선스 상향(사용자 작업, 이미 만든 run_xsim_net.sh로 바로 실행 가능), (b) WSL 메모리 상향(사용자 작업), (c) LUT, 플립플롭, 캐리 소자를 assign/always 문장으로 바꾸는 변환기를 직접 작성해 모듈 사본을 없앰(수 시간 작업, 변환 오류 위험은 같은 방식으로 변환한 FPU 네트리스트를 xsim 결과 3,896/3,896과 대조해 관리). 권고: (a) 또는 (b)를 먼저 확인. 확신: 선택지의 작업량은 낮음(추정), 메모리 원인은 낮음.
- **정정 · 한계**: 3차 lint를 중단했기 때문에 메모리를 더 주면 Verilator가 끝까지 변환하는지는 모른다. 직접 만든 FF 모델과 상수로 치환한 모델이 벤더 모델과 같은 동작이라는 것은 FPU 네트리스트 교차 검증으로 아직 확인하지 않았다. 합성 단계 WNS −0.499 ns는 구현 전 값이며 타이밍 판단에 쓰지 않는다(PS 연결 구현 결과는 WNS +0.100).
- **영향 · 후속**: V-S1은 "미실행(막힘)". 결정 D4를 막힌 경로의 선택으로 바꿈. fpga/synth.tcl의 NETLIST 토큰, run_xsim_net.sh 등은 라이선스가 풀리면 그대로 사용 가능.
- **원본 데이터 (docs/experiments/raw/)**: xsim_net_license_error.txt, net_speed_a.out, net_lint.out, net_lint2.out, net_lint3.out

### E12 exp2 RTL 전 입력 전수 확인 (V-U2) (2026-11-25)

- **목적**: Option A의 exp2 파이프라인(acc/vfu_exp2.sv)이 C 모델(opta/exp2q.h)과 모든 입력에서 비트 단위로 같은지 확인한다.
- **구성 / 명령**: acc/tb_exp2/tb.cpp(Verilator, 모듈 vfu_exp2 단독). 32비트 입력 패턴 2^32개 전부(inf, NaN 포함, 모델도 이들을 정의함)를 한 cycle에 하나씩 넣고, 5 cycle 뒤 valid_o와 함께 나오는 결과를 exp2q_bits(입력)과 비교. 4개 구간을 4개 프로세스로 병렬 실행.
- **결과 (측정값)**: 0x00000000~0x3fffffff: 1,073,741,824개, 불일치 0, 1분 13초. 0x40000000~0x7fffffff: 1,073,741,824개, 불일치 0, 1분 19초. 0x80000000~0xbfffffff: 1,073,741,824개, 불일치 0, 1분 18초. 0xc0000000~0xffffffff: 1,073,741,824개, 불일치 0, 1분 18초. 합계 4,294,967,296개 불일치 0.
- **관찰**: 첫 구간(0x00000000~0x3fffffff)은 저장소의 이전 기록(acc/tb_exp2/q2.txt, q3.txt, q4.txt)에 없던 구간이다. 나머지 세 구간은 이전 기록과 같은 결과.
- **의견 / 해석 (확신도)**: "모든 입력"은 이 모듈의 32비트 입력 공간 전체라는 뜻이고, 비교 대상은 C 모델이다. RTL이 모델과 같다는 것을 완전하게 보인 것이며, 모델 자체가 수학적 2^y와 얼마나 가까운지는 보여 주지 않는다(그 정확도는 opta/test_exp2q.c가 별도로 측정). 확신: 높음(전 입력 비교).
- **정정 · 한계**: 입력을 매 cycle 연속으로 넣는 경우만 시험했다(valid가 끊기거나 리셋이 중간에 걸리는 경우는 아님). vfu_exp2 단독 시험이라 VFU 안에서 앞단 연산(fsub, fmul)과 연결된 상태는 V-U1이 확인한다. 합성된 네트리스트에서는 시험하지 않았다(2^32개를 네트리스트로 돌리는 것은 현재 xsim 라이선스 한도로 불가, D4).
- **영향 · 후속**: V-U2 "통과". 이 시험은 이후 exp2 RTL을 바꿀 때마다 약 5분(4구간 병렬)이면 다시 돌릴 수 있다.
- **원본 데이터 (docs/experiments/raw/)**: exp2_q1.out, exp2_q2.out, exp2_q3.out, exp2_q4.out

### E13 xsim 패치별 기여 분리 (V-G7) (2026-11-25)

- **목적**: 전체 칩 xsim에서 두 평가 문제(FP_ENCODINGS 변수 인덱스, rd_ok 연속 할당)가 각각 무엇을 일으키는지 분리한다. 가설: rd_ok는 멈춤, FPU 표는 틀린 값.
- **구성 / 명령**: 같은 이미지(prof/chip_full_opta_d2/image_1.bin)로 fpga/xsim/run_xsim.sh를 세 번: (A) FIXFMT=0, 패치 없음. (B) XW=rd, rd_ok 인라인만. (C) XW=fmt, FPU 표 패치만. 각각 MAXCYC=600000(정상은 약 157,000 cycle)과 40분 시간 상한. 단계마다 새 작업 폴더(/mnt/e/fpga_work/xsim_vg7_a, b, c). 실행: .scratch/vg7.sh.
- **결과 (측정값)**: (A) 600,000 cycle까지 DONE 없음(상한 도달), 덤프 없음. (B) DONE run_cycles=149,074(정상 157,433), 덤프가 Verilator와 5,718 바이트 다름. (C) 600,000 cycle까지 DONE 없음(상한 도달), 덤프 없음. 실행 시간: A 3분 31초, B 3분 21초, C 3분 27초(합계 약 10분).
- **관찰**: rd_ok 인라인이 없으면(A, C) 멈추고, FPU 표 패치가 없으면(B) 끝까지 가지만 값이 틀리다. 두 패치를 모두 적용한 경우(E04)만 Verilator와 비트 단위로 같다.
- **의견 / 해석 (확신도)**: 두 문제는 서로 독립이고 각각 필요하다. B의 cycle이 8,359(5%) 적은 것은 FPU 표가 틀려 분기, 반복 횟수가 달라졌기 때문으로 추정(미검증). 확신: 멈춤과 틀린 값의 분리는 높음(세 변형이 가설과 맞음), B의 cycle 차이 원인은 낮음.
- **정정 · 한계**: A와 C가 "멈춤"이라는 것은 600,000 cycle(정상의 약 3.8배)까지 DONE이 없었다는 뜻이며, 무한히 멈춘다는 증명은 아니다. 한 이미지(image_1)에서만 했다. B의 틀린 5,718바이트가 어떤 텐서인지는 분석하지 않았다.
- **영향 · 후속**: V-G7 "통과". D3(rd_ok RTL 변경)의 근거 강화: rd_ok 문제는 xsim에서 실제로 멈춤을 만든다(Verilator에는 영향 없음). 도구 문제 발견: 아래 정정 참조.
- **원본 데이터 (docs/experiments/raw/)**: vg7.out, vg7_a_unbounded.out

### E14 RISC-V Debug Module + JTAG: 시뮬레이션과 125 MHz 합성 (V-D1, V-D2) (2026-11-26)

- **목적**: 코어의 디버그 기능(halt, 레지스터 접근, resume)을 JTAG으로 쓸 수 있게 riscv-dbg를 붙이고, 기본 동작을 바꾸지 않으면서 125 MHz 타이밍을 유지하는지 확인한다.
- **구성 / 명령**: dbg/(riscv-dbg 643607e, common_cells v1.24.0 일부, tc_clk), acc/soc_chip.sv(DM_EN, dm_* 버스), dbg/soc_chip_dm.sv, acc/chip_axi_top.sv(DM_BUILD). 시험: dbg/tb_dm(JTAG 핀을 비트 단위로 구동, image_1, 6번 halt와 resume). 합성: DM=1 PERIOD=8.0 fpga/run_chip.sh <dir> DM_BUILD (합성과 배치배선, Vivado 2026.1).
- **결과 (측정값)**: 시뮬레이션: IDCODE 0x00000DB3, DTMCS version 1 abits 7, dmstatus.version 2; 6번 halt(run cycle 약 25k~135k, 매번 다른 dpc), dcsr.cause 3, abstract 레지스터 읽기/쓰기, resume, DONE까지 실행, 덤프는 cycle 워드 2개(0x1aff00, 0x1ad000)만 다름; 변이 시험(데이터 응답 경로 고장)은 실패로 검출; 이어서 추가한 시험: 단일 스텝 4회(매번 dcsr.cause 4, dpc 이동), 하드웨어 breakpoint(트리거, dpc 주소에 설정, 재개 직후 cause 2로 같은 주소에서 정지), 실행하다가 도달하는 주소의 breakpoint(루프의 다른 주소 0x01000102, 정지 확인), ebreak(이미지의 c.lui를 c.ebreak로 바꾸고 reset 직후 halt, dcsr.ebreakm 설정, cause 1과 dpc 0x01000088 확인, 대체된 명령어를 디버거로 대신 수행 후 정상 종료, 덤프 차이는 cycle 워드 2개). 기본 빌드(DM_EN=0): image_1/128/512가 157,437/214,257/382,970 cycle, 덤프 동일. 합성 반복(모두 DM=1, 125 MHz): v1(영역 판별이 grant와 DM 앞 경로에 직결): 합성 단계 WNS -1.651 ns, 중단. v2a(DM 요청을 한 단계 레지스터에 담음, imem 읽기 enable에도 영역 판별): 합성 단계 -0.992 ns, 중단. v2b(imem 읽기 enable의 판별 제거): 합성 단계 -0.468 ns, 배치배선 WNS -2.579 ns(TNS -2105, 실패 끝점 3,785, 최악 경로 8.19 ns: 코어 트리거 일치 레지스터에서 dm_busy_i_q의 D까지). v3(명령어 grant가 레지스터 값만으로 결정, 명령어와 데이터 stage 분리): 합성 단계 -0.468 ~ -0.589 ns, 배치배선 WNS +0.110 ns, TNS 0, 실패 끝점 0, WHS +0.012 ns, LUT 60,456, 레지스터 21,932, BRAM 7, URAM 64, DSP 93.
- **관찰**: v1은 코어의 트리거 일치 레지스터에서 명령어 주소, DM 영역 판별을 거쳐 DM 내부로 가는 28단 조합 경로가 임계가 되었다. DM 앞에 레지스터를 넣어도(v2b) 영역 판별이 명령어 grant에 남아 있으면 배치배선이 -2.579 ns로 실패했고, grant를 레지스터 값만으로 정하자(v3) 통과했다. imem 읽기 enable에서 영역 판별을 빼는 것만으로도 합성 단계 WNS가 -1.651에서 -0.992 ns로 개선되었다(v2 중간 단계).
- **의견 / 해석 (확신도)**: 125 MHz 유지가 가능하다. 기준(DM 없음, V-M1)의 WNS는 +0.249 ns였으므로 DM이 여유를 약 0.14 ns 줄였다. 단 두 실행은 같은 흐름이지만 별개의 배치배선이며, 배치배선 결과의 변동이 0.1 ns 정도일 수 있어(측정한 것은 아니고 추정) 이 차이를 DM의 비용이라고 단정하지는 않는다. 확신: 타이밍 통과는 높음(보고서), DM의 비용 크기는 낮음.
- **정정 · 한계**: BSCANE2 변형(실제 FPGA JTAG 사슬)은 합성만 했고 시뮬레이션하지 못했다(Verilator에 BSCANE2 없음). 보드에서 OpenOCD로 붙여 본 적 없음(보드 JTAG 사슬의 위치, IR 코드 미확인). ebreak는 이미지를 바꿔(c.lui를 c.ebreak로) 시험했고, 일반 펌웨어의 ebreak(ebreakm 없이 breakpoint 예외)는 시험하지 않았다. 트리거는 1개(코어가 가진 수)와 한 가지 유형만 시험했다. SBA는 연결하지 않아 실행 중 메모리 읽기 불가. 이 변경 후 reproduce.sh quick은 42/42 OK(약 28분, raw/repro_dm.out). Vivado가 같은 RTL(v3)에서 배치배선 포함 실행을 두 번 합성 도중 비정상 종료(EXCEPTION_ACCESS_VIOLATION, Start Timing Optimization 단계)했고 세 번째 실행과 합성만 한 실행은 정상이었다. 원인 미확인(간헐적 도구 오류로 추정).
- **영향 · 후속**: V-D1(디버그 모듈 시뮬레이션) 통과, V-D2(125 MHz 합성) 통과. 기본 흐름에는 영향 없음(DM_EN=0, DM_BUILD 없음). 정식 비트스트림에 넣을지는 별도 결정(면적 +약 1,200 LUT는 합성 단계 값, 하드웨어 breakpoint는 임계 경로와 관련).
- **원본 데이터 (docs/experiments/raw/)**: dm_chip_route_summary.txt

### E15 NPU 확장 분석: 성능 카운터로 본 병목 (2026-11-27)

- **목적**: 가속기(gemv_acc, vfu)가 부족해 늘릴 때 어디가 병목인지 이미 있는 성능 카운터로 확인한다.
- **구성 / 명령**: 보드 최상위 시뮬레이션(obj_axi/Vchip_axi_top)으로 prof/chip_full_opta_d2/image_1, image_128, image_512를 실행하고 DONE cycle과 PERF 줄(gemv_busy, vfu_busy, acc_stall, acc_rd_lines, tq_full, eq_max)을 읽음. 계산은 전체 - gemv - vfu = CPU만 도는 구간(겹침이 없다고 가정)과 읽은 line / (gemv+vfu busy).
- **결과 (측정값)**: 문맥 1: 전체 157,433, GEMV 79,846(50.7 %), VFU 14,365(9.1 %), 나머지 63,222(40.2 %), 0.743 line/cycle. 문맥 128: 214,253, 120,486(56.2 %), 29,605(13.8 %), 64,162(29.9 %), 0.669. 문맥 512: 382,966, 243,366(63.5 %), 75,685(19.8 %), 63,915(16.7 %), 0.604. acc_stall, tq_full, eq_max는 모두 0.
- **관찰**: CPU만 도는 구간은 문맥 길이와 무관하게 약 63~64k cycle로 거의 일정하다. 가속기 구간에서 SRAM 포트 B는 읽기 line 기준 60~74 % 사용된다.
- **의견 / 해석 (확신도)**: 연산기만 늘리면 한계가 낮다(문맥 512에서 GEMV 무한 가속도 2.74배, 문맥 1에서 2.03배). 권고 순서: CPU 고정 구간 줄이기, int8 모드로 line당 MAC 수 늘리기, 레인 증가, 메모리 대역 확장, 엔진 복수화. 확신: 병목 수치는 높음(측정과 산술), 순서는 중간(CPU 구간이 어떤 함수인지 모름).
- **정정 · 한계**: 이미지의 가중치 형식(fp32 또는 int8)을 확인하지 않았다. 가속기와 CPU가 겹치지 않는다는 가정으로 나머지를 계산했다. line 수는 읽기만 센 근사다. 레인 증가가 비트 일치를 유지한다는 판단은 코드를 읽은 추정이며 시험하지 않았다.
- **영향 · 후속**: 확장 방향 결정에 사용. 다음 단계는 CPU 고정 구간의 함수별 프로파일. 상세: docs/NPU_SCALING.md.
- **원본 데이터 (docs/experiments/raw/)**: npu_perf.out

### E16 RTL 보호 장치와 관찰 레지스터, rd_ok 수정 (D3, D7, V-A1, V-A3, V-D3) (2026-11-27)

- **목적**: 지금까지 "조용히 틀리거나 멈춤"이던 경우(버퍼 한계 초과, GEMV 실행 중 VFU 시작, AXI 파라미터 제약 위반)를 하드웨어나 어서션이 잡게 하고, xsim 멈춤의 원인이던 rd_ok를 저장소 RTL에서 고친다. 보드에서 멈춘 위치를 JTAG 없이 알 수 있는 관찰 레지스터를 추가한다.
- **구성 / 명령**: acc/vfu.sv: rd_ok 함수를 직접 인라인(논리 동일). acc/gemv_acc.sv: 시작 시 N > XBUF 또는 D > YBUF이면 시작하지 않고 STATUS bit1(sticky err), 다음 정상 시작에서 지워짐. acc/vfu.sv: n > BUF 또는 gemv_acc busy이면 시작 거부, STATUS bit1. acc/soc_top.sv: other_busy_i 연결. acc/axi_ext_rd.sv: CRED >= MAXB와 TD(2의 거듭제곱, 2 이상) 시뮬레이션 전용 어서션. acc/chip_axi_top.sv: 0x200_0040 OUT, OUT_CNT, LAST_PC, FETCH_CNT, TRAP_CNT, TRAP_PC(주소는 먼저 레지스터에 담고 다음 cycle에 판별). 시험: acc/tb_conc 시나리오 3, 5, 6, acc/tb_dbgregs, acc/tb_axi_ext_rd/checks.sh, xsim FPU 표 패치만(XW=fmt), reproduce.sh quick.
- **결과 (측정값)**: D3: 인라인 후 xsim(XW=fmt, rd_ok 패치 없음)이 끝까지 가서 TB DONE run_cycles=157433, 덤프가 Verilator와 동일(수정 전 E13의 변형 C는 600,000 cycle까지 멈춤). 보호: 시나리오 3은 VFU 시작이 거부되고(err 0x2) GEMV 128/128 일치, 시간 초과 없음, VFU 데이터 변경 0워드(이전 E10: GEMV 멈춤, 둘 다 틀림). 보호 입력을 0으로 막은 변이 시험은 GEMV 128/128 틀림, 시간 초과, VFU 데이터 512워드 변경, 오류 비트 0으로 FAIL(검출). 시나리오 5는 N=513 시작 거부(err 1), 다음 정상 시작 수락(err 0), D=513 시작 거부(err 1), 다음 정상 시작 수락(err 0), 결과 일치. 시나리오 6은 VFU n=513 거부와 복구, 결과 일치. axi_ext_rd: 지원 설정 5종 PASS, TD=1, 3, 6과 MAXB>CRED(CRED=48, MAXB=64, 그리고 CRED=8, MAXB=16)에서 원인을 밝히는 어서션 메시지와 함께 정지, 변이 5종은 모두 FAIL(검출). 관찰 레지스터: 정상 종료 시 out=0xabcd0003, out_cnt=3, trap_cnt=0; 불법 명령어를 실행하면 trap_cnt=1, trap_pc는 불법 명령어(0x010000f0)보다 8바이트 앞인 0x010000f8, last_pc=0x01000000(trap 벡터에 머무름), fetch_cnt 계속 증가. 정상 펌웨어(image_1): out_cnt=0, trap_cnt=0, fetch_cnt=110,199. 기본 칩과 보드 최상위의 cycle과 덤프는 불변(157,437/214,257/382,970 cycle, 보드 최상위 157,433/214,253/382,966). reproduce.sh quick 42/42 OK(약 29분, 실패 0건).
- **관찰**: 가드는 정상 사용에서 한 번도 작동하지 않는다(회귀 불변). 펌웨어는 STATUS의 bit0만 확인(r[1] & 1)하므로 bit1 오류 비트는 기존 동작에 영향이 없다. 그러나 펌웨어가 거부(bit1)를 확인하는 코드는 아직 없다.
- **의견 / 해석 (확신도)**: 남은 "조용한 오류"를 모두 거부와 오류 신호로 바꿨다. 합성 타이밍 영향은 아직 모른다(아래). 확신: 기능은 높음(시험과 변이 시험), 타이밍은 미확인.
- **정정 · 한계**: 버퍼 한계 초과 값은 513 한 점만 시험했고(조건은 단조 비교), 15M 빌드(XBUF 1024)와 w8/overlimit.sh, vfu/overlimit.sh는 보호 추가 후 다시 돌리지 않았다(이제 초과 시작은 출력을 쓰지 않으므로 불일치가 정상). 합성: 120 MHz(8.333 ns) 일반 빌드의 합성 단계는 WNS +0.062 ns, LUT 60,173, 레지스터 21,097(최악 경로는 코어 트리거 일치에서 imem 주소, 기존과 같음). 배치배선은 처음 두 번 실패(시도 1: Vivado가 100분 멈춤, 시도 2: route_design의 메모리 부족, 최대 9.1 GB 요구, 호스트 Windows 가용 5 GB대, 커밋 여유 5 GB대). 세 번째 실행(호스트 가용 메모리 7.8 GB, 커밋 여유 10.3 GB로 시작, Vivado 최대 13.1 GB 사용)은 성공: 120 MHz(8.333 ns) 일반 빌드(DM 없음) 배치배선 WNS +0.191 ns, TNS 0, 실패 끝점 0, WHS +0.011 ns, LUT 58,938(25.6 %), 레지스터 21,079, BRAM 7, URAM 64, DSP 93. 최악 경로는 코어 트리거 일치 레지스터에서 imem BRAM enable(기존과 같음). 이 실행의 중간 타이밍(재배선 단계 WNS -0.519 ns)은 실패한 실행과 같았으므로 메모리가 부족하지 않을 때 같은 경로로 끝까지 간다. 같은 120 MHz의 DM 포함 빌드(B)는 타이밍 실패: 배치배선 WNS -3.114 ns, TNS -4,204.8, 실패 끝점 5,095개, WHS +0.011 ns, LUT 60,309, 레지스터 22,210. 최악 경로는 (A)와 같은 코어 트리거 일치 레지스터에서 imem BRAM 주소(ADDRBWRADDR)까지이며 지연 8.814 ns(논리 1.6 ns, 배선 7.2 ns, 22단)로, (A)의 약 6.05 ns보다 배선만 길어졌다. 배치가 나빠진 것으로 추정하나 배치는 직접 확인하지 않았다. 앞서 125 MHz에서 이번 보호와 레지스터가 없던 RTL의 DM 포함 빌드는 WNS +0.110 ns로 통과했으므로 DM이 원리상 불가능한 것은 아니고 이번 조합에서 배치가 크게 나빠졌다. 합성 단계 WNS는 (B) -0.257 ns, (A) +0.062 ns. 소요: (A) 약 26분, (B) 약 39분(재시도 없이 1회에 성공적으로 끝남), Vivado 최대 메모리 (A) 13.1 GB. 앞서 Vivado가 같은 RTL에서 합성 도중 비정상 종료한 일(E14)도 호스트 메모리 부족과 관련될 가능성이 있으나 확정하지 못했다. 재시도 스크립트가 로그 문구로 성공을 잘못 판정한 오류를 고쳤다(R14).
- **영향 · 후속**: D3, D7 결정 사항을 구현함(V-G2 부분, V-A1, V-A3 통과, V-D3 통과). 정식 비트스트림에 반영하려면 재합성과 비트스트림 재생성이 필요(사용자 GUI 작업). 일반 빌드는 120 MHz에서 타이밍 통과(+0.191 ns). DM 포함 빌드는 120 MHz에서 실패(WNS -3.114 ns): 정식 비트스트림에 DM을 넣으려면 배치를 개선해야 한다(Explore 디렉티브, 트리거 제거, 기타 미시도).
- **원본 데이터 (docs/experiments/raw/)**: repro_d7.out, axi_checks_d7.out, g120_route_summary.txt, dm120_route_summary.txt

### E17 DM 포함 120 MHz 타이밍 수정: 코어 클럭 게이트 직결, imem 읽기 포트 선택, 실제 JTAG TAP (2026-11-28)

- **목적**: E16에서 DM 포함 빌드가 120 MHz에서 WNS -3.114 ns로 실패했다. 최악 경로를 읽어 원인을 찾고, FPGA 전용 요소를 줄이는 방향(ASIC 전 단계라는 원칙)으로 RTL을 고쳐 DM 포함 빌드가 타이밍을 만족하는지 확인한다.
- **구성 / 명령**: (1) fpga/cv32e40p_clock_gate_fpga.sv: BUFGCE를 clk_o = clk_i 직결로 교체(펌웨어에 wfi가 없음을 두 이미지의 디스어셈블리에서 확인). (2) acc/soc_chip.sv: imem 읽기 enable과 주소 선택을 늦은 i_req 대신 rst_ni로(im_ren = rst_ni || 로더 읽기, im_raddr = rst_ni ? i_addr : ld_addr). (3) DM 빌드의 JTAG을 BSCANE2 대신 실제 TAP(dmi_jtag_tap.sv)으로: chip_axi_top에 DM_BUILD일 때만 jtag_tck/tms/trst_n/tdi/tdo 포트 추가, fpga/prepare.py의 BSCANE2 치환 제거. 검증: reproduce.sh quick, dbg/tb_dm(image_1, +HALTS=6 +FIRST=20000 +STEP=22000), 120 MHz(8.333 ns) 합성 (B) DM=1 DM_BUILD와 (A) DM 없음, fpga/run_chip.sh를 run_syn_retry.sh로 순차 실행(디렉터리 /mnt/e/fpga_work/chip_dm120b, chip_g120b).
- **결과 (측정값)**: 회귀 42/42 OK, 사이클 수 변화 +0. DM JTAG 시뮬레이션 PASSED(체크 실패 0), 덤프 차이는 사이클 카운터 2워드뿐(기존 기록과 동일). 합성(배치배선 후): (B) DM 포함 WNS +0.752 ns, TNS 0, 실패 끝점 0, WHS +0.010, LUT 60,355, 레지스터 22,269, 약 22분, 재시도 없음. (A) DM 없음 WNS +0.673 ns, TNS 0, 실패 끝점 0, WHS +0.019, LUT 58,850, 레지스터 21,078, 약 18분. 진단: 수정 전 (B)의 최악 경로는 코어 트리거 일치 레지스터에서 imem BRAM 주소까지였고 클럭 skew가 -2.293 ns(출발 클럭이 BUFGCE를 거쳐 2.33 ns, 도착 BRAM 클럭은 0.04 ns)였다. 수정 후 skew는 -0.009 ns이고 (A)와 (B) 모두 최악 경로가 VFU 안의 FPU 내부 경로로 바뀌었다.
- **관찰**: 수정 후 두 빌드 모두 120 MHz를 통과했다. (B)가 (A)보다 WNS가 높은 것은 배치 차이로 보이며 DM이 타이밍을 개선한다는 뜻이 아니다. DM 포함 비용은 LUT 약 1,500, 레지스터 약 1,190.
- **의견 / 해석 (확신도)**: 원인은 코어만 별도 BUFGCE 클럭 그물을 타서 메모리 클럭과 지연이 어긋난 것이라는 판단이 합성 결과로 지지된다. skew 변화(-2.293에서 -0.009 ns)가 WNS 개선(-3.114에서 +0.752 ns)의 대부분을 설명하나, imem 포트 선택 변경의 기여는 분리하지 못했다. 120 MHz에서 DM을 포함한 정식 빌드가 가능해졌다.
- **정정 · 한계**: 합성은 OOC(블록 외 단독)이고 보드의 PS 연결 구현이 아니다. 클럭 게이트 직결은 Verilator 시뮬레이션에 쓰이지 않는다(시뮬레이션은 래치 모델): 직결한 FPGA용 RTL을 시뮬레이션하지 않았다(xsim 합성 후 단계와 보드에서 확인 필요). 실제 JTAG 핀이 ZCU104 어디에 연결되는지, OpenOCD로 붙는지는 미확인. 배치 결과는 실행마다 달라질 수 있어 한 번의 통과다. 보드 비트스트림은 새로 만들지 않았다. 이 변경 이후 클럭 게이팅(wfi)을 쓰는 펌웨어는 FPGA에서 전력 절감을 못 한다.
- **영향 · 후속**: V-D2(DM 포함 합성)를 120 MHz에서 통과로 바꾼다. ASIC 방향(BSCANE2와 BUFGCE 제거)과 일치. 다음: DM 포함 비트스트림 구현(GUI), JTAG 구동 방식 결정(D8: PS EMIO GPIO), OpenOCD 접속.
- **원본 데이터 (docs/experiments/raw/)**: dm120b_route_summary.txt, g120b_route_summary.txt, repro_e17.out, dm_sim_e17.out

### E18 KV 캐시를 DDR에 둘 때의 어텐션 읽기: 배치 [t][kv_dim] 대 head-major (DDR 구조 P0) (2026-11-28)

- **목적**: docs/DDR_ARCH_PLAN.md의 가설 확인: 지금의 KV 배치는 어텐션이 16~32 B 조각을 흩어 읽게 해 DDR에서 느리고, 헤드마다 연속으로 놓으면 긴 버스트가 되어 칩 안 메모리에 가까워진다.
- **구성 / 명령**: acc/tb_kvddr/test_kv.c(RISC-V 펌웨어)와 run_test.py. Stories260K 형상(5층, 질의 헤드 8, KV 헤드 4, head_size 8, kv_dim 32)으로 층마다 헤드 8개의 QK(gemv 행 = 시간)와 AV(열 = 시간)를 호출, 합계 80회. 배치 0: [t][kv_dim](지금), 배치 1: [kv헤드][t][head_size](w stride 32, j stride 32). 컨텍스트 128과 512. DDR 쪽은 obj_axi_ddr/Vchip_axi_ddr_top(DDR 모델 지연 40, 12.8 B/사이클, row/bank 타이밍), 기준은 같은 패턴을 칩 안 SRAM에서. 데이터는 메모리에 있던 값(0)이라 결과는 확인하지 않고 사이클과 버스트 수만 본다.
- **결과 (측정값)**: ctx 512, DDR: [t][kv_dim] 268,536사이클(QK 134,766, AV 133,770, 버스트 40,960, 평균 2.00줄), head-major 183,496(QK 77,006, AV 106,490, 버스트 5,120, 평균 16.00줄, -31.7 %), 칩 안 169,176(head-major 168,856). ctx 128, DDR: 72,696 / 52,936(-27.2 %) / 칩 안 46,296(45,976). 읽은 줄 수는 배치와 무관하게 같음(ctx 512 81,920줄, ctx 128 20,480줄). 오류 비트 0, 80회 모두 끝남.
- **관찰**: 배치가 같은 줄 수를 읽는데 버스트 수가 8배 차이(2줄 대 16줄)이고 사이클이 27~32 % 차이난다. head-major는 칩 안 대비 ctx 512에서 +8.5 %(14,320사이클), ctx 128에서 +15 %. 현재 배치는 칩 안 대비 +59 %. 읽은 줄은 KV 크기(0.625 MiB)의 2배인 1.31 MB(ctx 512)이다: 질의 헤드 2개가 KV 헤드 하나를 각각 읽는다(GQA 재사용 없음).
- **의견 / 해석 (확신도)**: 가설이 시뮬레이션에서 지지된다(확신 높음, 이 모델 가정 안에서). 앞서 계획서에 적은 "KV 읽기 추가 비용 상한 약 51K사이클"은 읽는 양을 절반으로 잘못 잡은 것이다(실제 읽는 양은 2배). 다만 실측 증가분이 14K사이클이라 상한을 넘지는 않았다. KV 헤드당 한 번만 읽어 두 질의 헤드에 쓰는 방법과 MAXB 증가는 추가 이득 후보(미측정).
- **정정 · 한계**: 어텐션 80회만 측정했고 토큰 전체나 정확성(값 비교)이 아니다. DDR 모델은 지연 40과 12.8 B/사이클을 가정한 것이며 보드 DDR의 실제 값은 모름(지연 80이면 이미 측정된 대로 악화). 쓰기 경로가 없어 KV를 DDR에 쓰는 비용은 포함되지 않았다. 한 번의 실행이다(시뮬레이션이라 결정적). 시험 첫 실행은 이미지 버퍼 크기 오류(코드가 imem 주소 0x0100_0000에 놓이지 않음)로 멈췄고 상한 없이 10분을 낭비했다. 이제 기본 사이클 상한 300만.
- **영향 · 후속**: DDR 구조의 KV는 head-major 배치로 간다(결정). 다음은 P1(쓰기 경로 axi_ext_wr와 인터락). 펌웨어 firmware_gen.c의 KV 주소와 stride를 바꾸는 것은 P2.
- **원본 데이터 (docs/experiments/raw/)**: kvddr_p0.out

### E19 DDR 구조 P1: CPU 저장을 DDR에 쓰는 경로(axi_ext_wr)와 쓰기 후 읽기 순서 보장 (2026-11-29)

- **목적**: KV 캐시를 DDR에 두려면 CPU가 새 K, V 행을 DDR 창에 써야 한다(지금까지 그 쓰기는 버려졌다). 쓰기 마스터를 만들고, 쓰기가 끝나기 전에 가속기나 CPU가 읽는 일이 없음을 하드웨어가 보장하는지 시험으로 확인한다.
- **구성 / 명령**: acc/axi_ext_wr.sv: 4단 저장 FIFO, 줄(16 B) 결합 버퍼(같은 줄 저장은 합치고 다른 줄이 오거나 4사이클 쉬면 쓴다), 단일 beat AXI 쓰기(AWLEN 0, 바이트 스트로브), busy_o(저장이 메모리에 반영되기 전까지 1). acc/axi_ext_rd.sv에 hold_i를 추가해 busy_o 동안 AR을 내지 않는다. acc/chip_axi_ddr_top.sv에 AW/W/B 포트와 연결(CPU 저장은 FIFO에 자리가 있고 CPU의 DDR 읽기가 진행 중이 아닐 때만 승인, 응답 순서 유지). sim_axi_ddr.cpp: 쓰기 채널(AW/W 수락, SIM_DDR_WLAT 후 B, 데이터는 B가 나갈 때 DDR 배열에 반영), 읽기 데이터는 AR 수락 시점의 배열에서 확정. 시험: acc/tb_axi_ext_wr(무작위 저장, 지연, 순서 성질, 변조 2종), acc/tb_kvwr(저장 직후 가속기 QK와 AV, CPU 되읽기, 반단어 저장, 보류를 끄는 변조 빌드 HOLD_EN=0). 합성: WITH_DDR=1 TOP=chip_axi_ddr_top PERIOD=8.333 (Vivado 2026.1, OOC).
- **결과 (측정값)**: 단위 시험 6 시드 PASS, 순서 검사 5,849 ~ 123,728회, 위반 0, 변조 2종 모두 위반으로 잡힘. 시스템 시험: 보류 켬은 쓰기 지연 20과 300에서 모두 PASS(QK, AV, CPU 되읽기 불일치 0, AXI 쓰기 1,088회와 704회). 보류 끔은 지연 20에서 되읽기 64 불일치(FAIL), 지연 300에서 QK 64, AV 436, 되읽기 64 불일치(FAIL). 회귀: axi_ext_rd 단위 시험 전 구성 PASS, P0(E18) 사이클 수 동일(ctx 512: 268,536 / 183,496 / 169,176), DDR 보드 흐름 이미지 ctx 1, 128, 512가 207,446 / 264,266 / 432,979사이클이고 덤프 차이 바이트 6, 6, 8(사이클 카운터와 스택 워드만, 기록과 같음). 통합 직전 커밋도 같은 이미지에서 207,446사이클이므로 통합은 사이클을 바꾸지 않았다. 합성 120 MHz: WNS +0.164 ns, TNS 0, 실패 끝점 0, WHS +0.019, LUT 59,532, 레지스터 21,833, URAM 32, BRAM 7, DSP 93, 재시도 없이 26분. axi_ext_wr는 LUT 234, 레지스터 634.
- **관찰**: 순서 보장은 busy_o와 hold_i 조합으로 성립한다. 시험이 이를 구분하게 되기까지 세 번 고쳤다: (1) 첫 단위 시험의 메모리 모델이 AW와 W를 받자마자 반영해서 busy_o에서 B 대기 구간을 빼도 통과했다(B 시점 반영으로 수정). (2) 첫 시스템 시험은 보류를 꺼도 통과했고 사이클 수도 같았다: DDR 모델이 읽기 데이터를 응답 beat를 내보낼 때 가져와 읽기 지연(40)이 쓰기 지연(20)보다 길어 항상 새 값을 보았고, K와 V 저장이 번갈아 일어나 줄 결합이 안 되었고(AXI 쓰기 1,024회), 저장과 읽기 사이에 다른 작업이 끼어 읽기가 늦게 시작되었다(읽기 데이터를 AR 시점에 확정, 저장 직후 시작, 쓰기 지연 300으로 수정). (3) 고친 시험이 처음에는 보류를 켜도 AV 476개가 틀렸는데, 되읽기 시험의 주소(float 단위 0x4000 = 바이트 0x10000)가 V 영역과 겹쳐 V 데이터를 덮어쓴 시험 버그였다(별도 영역으로 수정). 쓰기 후 읽기 보류 대기는 쓰기 마스터가 줄을 낼 때까지 최대 4사이클과 B 응답 시간만큼의 읽기 지연이다.
- **의견 / 해석 (확신도)**: 쓰기 후 읽기 순서는 이 모델 가정(B 이후에만 새 값 보장) 안에서 하드웨어가 지킨다는 근거가 있다(확신 중상). 변조가 실패한다는 점이 시험의 힘을 보인다. 합성 여유(+0.164 ns)는 작지만 최악 경로가 CPU의 FPU 내부여서 새 쓰기 경로가 임계 경로를 만든 것은 아니다.
- **정정 · 한계**: 단일 beat 쓰기만 구현(줄마다 AXI 쓰기 한 번, 버스트 결합 없음)이라 큰 행(15M의 192 B)에서는 쓰기 횟수가 많다. 토큰 전체에서 KV를 DDR에 쓰는 비용과 정확성은 측정하지 않았다(펌웨어가 아직 KV를 DDR에 두지 않음, P2). 메모리 모델은 가정이고 보드 DDR 컨트롤러의 읽기와 쓰기 순서는 미확인이다(AXI 규칙상 B 이전에 낸 읽기가 옛 값을 볼 수 있다는 가장 보수적인 가정을 사용). 합성은 OOC이고 DM을 포함하지 않은 빌드이며 한 번의 통과다. 이전 기록(207,376)과 DDR 이미지 사이클이 +70 다른 것은 그 사이 RTL 변경(E16, E17)에서 온 것이고 어느 변경인지는 분리하지 않았다. 호스트 가용 메모리 5.1 GB로 시작했으나 합성은 재시도 없이 끝났다.
- **영향 · 후속**: V-G5를 부분으로 올렸고(V-A6, V-A7, V-M5 신설) P1 단계가 끝났다. 다음은 P2: 펌웨어의 KV 주소와 stride를 head-major 배치로 바꾸고 KV를 DDR에 두어 260K를 같은 구조로 실행(현재 SRAM 구성과 비트 일치, 사이클 증가량 측정, 칩 안 RAM 축소).
- **원본 데이터 (docs/experiments/raw/)**: axi_ext_wr_unit_p1.out, kvwr_p1.out, p1_regress.out, ddr_wr120_route_summary.txt

### E20 DDR 구조 P2와 P3: 260K를 가중치와 KV 캐시가 모두 DDR에 있는 구조로 실행, 합성, xsim (2026-11-29)

- **목적**: docs/DDR_ARCH_PLAN.md P2: KV 캐시를 head-major 배치로 DDR에 두고 CPU 저장으로 쓰며(P1의 쓰기 경로), 칩 안 RAM을 128 KiB로 줄인 구성에서 한 스텝 결과가 지금의 칩 안 구성과 비트 단위로 같은지, 비용이 얼마인지 확인한다. P3: 그 구성의 120 MHz 합성과 xsim.
- **구성 / 명령**: RTL: soc_chip에 SRAM_BASE_X, SRAM_LINES_X, chip_axi_ddr_top에 DDR_WIN, SRAM_LINES 매개변수(기본값은 이전과 같음). 시뮬레이터 sim_axi_ddr.cpp는 SIM_WIN, SIM_SRAM 환경변수. 펌웨어 gen/firmware_gen.c: 레이아웃 매크로 SB, KVB(기본값 = 이전 주소, 기본 빌드의 기계어가 이전과 같음을 디스어셈블리 비교로 확인), -DKV_DDR이면 K, V를 SRAM 스크래치에 계산한 뒤 K 단어 전부, V 단어 전부 순으로 head-major DDR 캐시에 CPU 저장하고 QK는 행 간격 head_size*4, AV는 열 간격 head_size*4로 호출. link_ddr.ld(SRAM 0x200000..0x220000). 이미지와 비교: acc/tb_p2/run_p2.py(ctx 1, 128, 512, 기존 칩 안 결과 prof/chip_full_opta_d2/dump_<t>.bin과 로짓과 KV 10개 블록(되돌려 변환)을 비교). DDR 모델 지연 40/쓰기 20 및 80/100. P3: WITH_DDR=1 TOP=chip_axi_ddr_top PERIOD=8.333 DDR_WIN:2097152 SRAM_LINES:8192 (Vivado 2026.1, OOC). xsim: fpga/xsim/tb_ddr.sv, run_xsim_ddr.sh(AXI4-Lite 적재, SV AXI4 DDR 모델).
- **결과 (측정값)**: P2: ctx 1, 128, 512 모두 로짓 동일, KV 10개 블록 모두 동일(PASS), AXI 쓰기 토큰당 80회(K와 V를 번갈아 쓰면 320회, 줄 결합으로 4분의 1). 실행 사이클(전체 이미지, 지연 40): 가중치만 DDR인 이전 구성 207,446 / 264,266 / 432,979, P2 213,721 / 273,621 / 450,174(+3.0 / +3.5 / +4.0 %). 지연 80/쓰기 100: 이전 280,348 / 337,168 / 505,881, P2 289,703 / 358,563 / 563,396(+3.3 / +6.3 / +11.4 %). P3 합성 120 MHz: WNS +0.442 ns, WHS +0.019, 실패 끝점 0, LUT 59,255, 레지스터 21,826, URAM 4(P1 구성은 32), BRAM 7, DSP 93, 재시도 없이 17분. xsim(RTL, 120 MHz 클럭 주기, ctx 1 이미지): TB DONE run_cycles=209178, AXI 쓰기 80회(bad 0), 로짓 equal, KV 캐시 equal, 전체 덤프에서 Verilator와 다른 바이트 4개(사이클 워드). 함께 한 것: 직결 클럭 게이트를 Verilator에서 시뮬레이션(파일 교체 빌드)해 ctx 1, 128, 512의 덤프가 바이트 단위로 같고 사이클도 같음(157,437 / 214,257 / 382,970). V-A4 시험 6개 시나리오 PASS(실행 중 쓰기와 두 번째 시작은 무시, 시작 비트 없는 CTRL은 시작하지 않음, 미정의 오프셋 쓰기 무영향), 실행 중 쓰기를 허용하는 변조에서 시나리오 1이 FAIL(결과 16개 불일치). V-G1: 합성에 쓰이는 67개 파일의 함수 28개와 DM 파일 29개의 함수 20개에서 모듈 신호를 읽는 함수 0건(양성 대조로 rd_ok 수정 전 vfu.sv에서는 1건 검출). 펌웨어 -DCHECK_ERR(기본 꺼짐): 정상 실행에서 오류 비트 0, 단계당 약 1,100사이클(+0.6 %) 증가.
- **관찰**: KV를 DDR에 두는 추가 비용은 지연 40에서 3~4 %이고 지연이 80이 되면 컨텍스트가 길수록 커진다(ctx 512에서 +11.4 %). K와 V를 번갈아 저장하는 것보다 따로 저장하는 쪽이 AXI 쓰기를 4분의 1로 줄이지만 단계 사이클은 오히려 616 늘었다(0.35 %, 쓰기가 마지막에 몰려 가속기 읽기 전의 대기가 길어진 것으로 추정, 분리 측정은 하지 않음). 칩 안 RAM을 1 MiB에서 128 KiB로 줄이자 URAM이 32개에서 4개가 되었다.
- **의견 / 해석 (확신도)**: DDR 구조의 260K 구현이 시뮬레이션과 합성에서 확인되었다(확신 높음, 이 DDR 모델 가정 안에서). 비용은 가중치만 DDR일 때보다 3~4 %(지연 40) 늘어난다.
- **정정 · 한계**: DDR 모델의 지연과 대역폭은 가정이고 보드 DDR은 미확인이다. 한 스텝(ctx 1, 128, 512)만 검증했고 연속 생성(여러 토큰)은 이 구조에서 돌리지 않았다. 합성은 OOC, DM 미포함, 한 번의 통과다. 시험대 개발 중 두 번의 시간 낭비가 있었다: (1) 첫 xsim 실행은 시험대의 AXI-Lite 핸드셰이크 경쟁 조건(awready를 구동과 같은 시각에 읽음)으로 교착되어 약 1시간을 CPU만 쓰고 멈춰 있었고 출력이 없어 멈춤을 늦게 알았다(시간 상한과 출력 flush를 넣고 2 us 제한 실행으로 원인 확인, R13과 R14의 반복), (2) always 블록 안의 선언 초기화(int n = ...)는 한 번만 실행되는 버그였다. 이전 기록(207,376)과의 +70사이클 차이는 그 사이 RTL 변경에서 온 것이고 분리하지 않았다. 호스트 가용 메모리는 6 GB대였다.
- **영향 · 후속**: P2와 P3(합성, xsim)을 끝냈다. 다음은 15M 준비(P4)이고 사용자 결정(D1)이 필요하다. V-G5, V-A4, V-G1을 통과로 올렸다.
- **원본 데이터 (docs/experiments/raw/)**: p2_latency.out, xsim_ddr_full_e20.out, ddr_p2_120_route_summary.txt, a4_p2.out, fpga_gate_check.out, func_scan.out

### E21 DM 포함 빌드의 클럭 스윕: 133, 143, 150 MHz (E17 이후 RTL) (2026-11-29)

- **목적**: 120 MHz에서 DM 포함 빌드의 여유가 +0.752 ns였고 새 최악 경로가 VFU의 FPU 내부여서(E17), 120 MHz보다 높은 클럭이 가능한지, 가능하다면 어디까지인지 현재 RTL로 확인한다. 이 프로젝트의 정식 후보 빌드(DM 포함)를 대상으로 한다.
- **구성 / 명령**: fpga/run_chip.sh(DM=1, DM_BUILD, OOC, 기본 흐름, EXPLORE 없음)를 주기 7.5, 7.0, 6.667 ns로 순차 실행. 같은 RTL(E17의 클럭 게이트 직결, imem 포트 선택 변경 포함, P1과 P2 변경은 chip_axi_top에 영향 없음). 감시 래퍼 .scratch/run_syn_retry.sh(7.5 ns 재실행은 수정본 run_syn_retry2.sh). Vivado 2026.1.
- **결과 (측정값)**: 7.5 ns(133 MHz): WNS +0.129 ns, TNS 0.000, 실패 끝점 0, WHS +0.019, LUT 60792, 레지스터 22269, 최악 경로 논리 18단 데이터 지연 7.297 ns(논리 3.233, 배선 4.064), 클럭 skew -0.063 ns. 7.0 ns(143 MHz): WNS -0.049 ns, TNS -0.156, 실패 끝점 5, WHS +0.019, LUT 61270, 레지스터 22269, 최악 경로 논리 18단 데이터 지연 6.976 ns(논리 3.402, 배선 3.574), 클럭 skew -0.063 ns. 6.667 ns(150 MHz): WNS -0.155 ns, TNS -7.108, 실패 끝점 158, WHS +0.019, LUT 61291, 레지스터 22269, 최악 경로 논리 18단 데이터 지연 6.748 ns(논리 3.228, 배선 3.520), 클럭 skew -0.063 ns. 세 점 모두 최악 경로의 출발점이 chip_i/sram_i의 URAM288(XPM 메모리의 쓰기 포트 쪽 URAM)이다. 통과한 가장 높은 클럭은 133 MHz(7.5 ns)이다.
- **관찰**: 한계가 120 MHz 근처의 FPU 내부 경로(E17)에서 SRAM(URAM) 경로로 옮겨 갔다. 7.5 ns의 여유 +0.129 ns로 추정한 최대 주파수는 약 136 MHz, 7.0 ns의 -0.049 ns로 추정한 값은 약 142 MHz로 서로 조금 다르다(배치 변동 때문으로 추정). 따라서 이 RTL과 기본 흐름의 한계는 133 MHz 이상 143 MHz 미만이다. 150 MHz는 158개 끝점이 미달이라 기본 흐름으로는 멀다.
- **의견 / 해석 (확신도)**: DM을 포함한 정식 빌드의 운영 클럭으로 133 MHz는 가능한 것으로 보이고(한 번의 통과, 여유 0.129 ns), 120 MHz는 여유가 충분하다(E17: +0.752 ns). 143 MHz의 미달은 49 ps 수준이라 EXPLORE 흐름이나 URAM 경로의 파이프라인(읽기 지연 증가)으로 해소될 가능성이 있다(추정, 시도하지 않음). 더 올리려면 URAM 경로가 다음 장벽이다.
- **정정 · 한계**: 각 점은 한 번의 합성이고 배치에 따라 달라진다(7.5 ns의 추정값과 7.0 ns의 추정값이 다른 것이 그 증거). OOC 합성이며 보드의 PS 연결 구현이 아니다. EXPLORE는 쓰지 않았다. 7.5 ns의 첫 실행은 12:54에 배치 단계에서 로그가 멈춘 채 6시간이 지나 18:53에 감시 스크립트가 멈춤으로 판정해 종료했다(PC가 절전에 들어갔다가 깨어난 것으로 추정, Vivado가 실제로 멈춘 것인지는 구분하지 못함). 이어진 시도 2에서 5까지가 몇 초 만에 멈춤으로 끝난 것은 감시 스크립트의 결함이었다(이전 시도의 낡은 chip.out을 지우지 않음). 수정본으로 7.5 ns를 다시 돌렸고 그 결과를 쓴다. 이 결함은 이전 합성 실행에는 영향이 없었다(모두 첫 시도에서 성공).
- **영향 · 후속**: DM 포함 정식 빌드의 클럭 선택지: 120 MHz(여유 큼, 현재 결정) 또는 133 MHz(여유 +0.129 ns). 다음 개선 지점은 SRAM(URAM) 읽기와 쓰기 경로. 보드 비트스트림의 PL 클럭은 사용자가 정한다.
- **원본 데이터 (docs/experiments/raw/)**: clock_sweep_summary.txt

### E22 15M 준비(P4)의 첫 단계: 모델 파일 점검과 호스트 기준 실행 (2026-11-29)

- **목적**: 사용자가 저장소 루트에 받아 둔 stories15M.bin이 온전한지, 260K와 같은 llama2.c의 forward()로 호스트 기준을 낼 수 있는지 확인한다(토크나이저 없이).
- **구성 / 명령**: m15/ref15.c: run.c의 forward()를 reference.c와 같은 방식으로 쓰는 호스트 프로그램(cc -O2 -ffp-contract=off). 시작 토큰 1에서 탐욕 생성 24스텝, 구성값은 모델 헤더에서 읽음. 모델 SHA-256 cd590644d963867a2b6e5a1107f51fad663c41d79c149fbecbbb1f95fa81f49a.
- **결과 (측정값)**: 구성: dim 288, hidden 768, 층 6, 헤드 6, KV 헤드 6, vocab 32,000, seq 256(헤더). 생성된 토큰 번호: 9038 2501 263 931 29892 727 471 263 2217 7826 4257 365 2354 29889 2296 18012 304 1708 5377 297 278 6575 845 457. 24스텝 0.85초.
- **관찰**: 첫 4개 토큰 9038 2501 263 931은 Llama 2 토크나이저에서 "Once upon a time"에 해당하는 번호로 기억하는 값과 같고, 이어지는 번호들도 ", there was a little girl named Lily."에 해당하는 이야기로 보이는 전개다(번호와 단어의 대응은 기억에 의한 것이고 토크나이저로 확인하지 않았다).
- **의견 / 해석 (확신도)**: 모델 파일은 온전하고 호스트 기준 프로그램이 동작한다고 본다(확신 중상). 게시된 해시와 대조한 것이 아니라 동작으로 확인한 것이다.
- **정정 · 한계**: fp32 모델만이다(int8 양자화 전). SHA-256은 공개된 값과 대조하지 않았다. 토크나이저가 없어서 문장 입력과 텍스트 출력은 확인하지 못했다(비트 일치 검증에는 불필요). 260K용 도구(w8/quantize.py, image.py, gen/firmware_gen.c의 구성값 64, 172, 5, 8, 4, 512, 512)는 15M에 맞게 일반화되지 않았다.
- **영향 · 후속**: P4의 다음 단계: int8 양자화(D1 합격 기준 필요, 제안값으로 임시 진행), 15M용 펌웨어와 이미지(dim 288, vocab 32,000, 로짓 125 KiB, KV 3.375 MiB fp32 또는 int8)와 DDR 레이아웃.
- **원본 데이터 (docs/experiments/raw/)**: m15_ref_tokens.out

### E23 Stories15M의 int8 정확도와 Option A 수치(토크나이저 없이), 숨은 260K 상수 OPTA_K (2026-11-29)

- **목적**: 15M에서 하드웨어 수치(Option A softmax/SiLU + int8 가중치)가 fp32 llama2.c와 얼마나 다른지 확인한다. 합격 기준 D1은 사용자 결정 전이라 제안값(nll_delta <= 0.01, argmax 일치율 >= 0.97)을 임시로 쓴다.
- **구성 / 명령**: m15/eval15.py: gen/host_gen.c(모델 헤더에서 구성을 읽음)를 네 변형으로 빌드: f(llama2.c fp32, 기준), q(int8 가중치, 행별 scale, w8/make_run_w8.py의 수치 정의), o(Option A), qo(Option A + int8). 프롬프트 4개를 토큰 번호 목록으로 만듦(bos, once, girl, lily: E22에서 본 이야기의 토큰 번호). fp32의 탐욕 생성 255스텝을 공통 토큰열로 모든 변형에 교사 강제로 넣고, 변형마다 nll_delta(스트림 토큰의 평균 NLL 증가), argmax 일치율, 로짓 상대 L2를 fp32와 비교. 두 번 실행: opta/exp2q.h의 OPTA_K 그대로(= log2(e)/sqrt(8), head_size 8), 그리고 m15/make_opta15.py로 OPTA_K = log2(e)/sqrt(48)(head_size 48)로 바꾼 복사본(원본 opta/는 불변, 같은 식이 head_size 8에서 원래 상수를 재현함을 확인).
- **결과 (측정값)**: int8 가중치(q): nll_delta +0.0008(프롬프트별 0.0007 ~ 0.0008), argmax 일치 0.995, 로짓 상대 L2 0.0219. Option A, OPTA_K가 260K 값(sqrt(8)): nll_delta +0.7718, argmax 일치 0.644, 로짓 상대 L2 0.3375. Option A + int8, 같은 260K 상수: +0.7647, 0.641, 0.3377. OPTA_K를 head_size 48 값(0.208235)으로 바꾸면 Option A: nll_delta +0.0000, argmax 일치 1.000, 로짓 상대 L2 약 0(소수 넷째 자리까지 0.0000). Option A + int8: +0.0008, 0.995, 0.0219(int8 단독과 같음). 각 실행 약 1분 30초.
- **관찰**: Option A의 정확도 붕괴는 수치 방식의 한계가 아니라 head_size 8 전용 상수 하나(OPTA_K에 합쳐 둔 1/sqrt(head_size))였다. 어텐션 점수가 sqrt(48)/sqrt(8) = 2.45배 크게 들어간 것이다. 상수를 맞추면 Option A는 fp32와 사실상 같고(260K의 호스트 일치와 같은 수준), 손실은 int8 가중치에서만 나온다(nll +0.0008). 하드웨어는 OPTA_K를 VFU의 런타임 스칼라 인자로 받으므로(acc_vfu_sum(6, ..., OPTA_K)) RTL 변경은 필요 없고 펌웨어의 상수만 바꾸면 된다.
- **의견 / 해석 (확신도)**: int8 가중치와 Option A 구성은 제안한 D1 기준을 15M에서 충족한다(nll_delta +0.0008 <= 0.01, argmax 0.995 >= 0.97; 확신 중상, 한정된 프롬프트에서의 값이다). 260K의 수치 상수가 다른 모델로 옮길 때 소리 없이 틀리는 위험이 실제로 있음을 확인했다(R15).
- **정정 · 한계**: 토큰열은 fp32 탐욕 생성이라 반복적일 수 있고 프롬프트 4개는 짧은 토큰 번호 목록이다(실제 문장 말뭉치가 아니고 토크나이저로 텍스트를 확인하지 않았다). D1은 사용자가 아직 정하지 않았다(제안값 임시 사용). KV 캐시와 활성값은 fp32이고 int8 KV, int8 임베딩 조회는 평가하지 않았다(15M의 KV fp32 3.375 MiB는 DDR에 두는 구조에서 가능). vfu_exp2 RTL의 전수 검증은 quick 모드에서 [-8, -0.5] 범위만 했고 15M의 softmax 인자가 그 범위 안에 있는지, 범위 밖의 RTL 동작이 C 모델과 같은지는 이번에 확인하지 않았다. 호스트 소프트웨어 모델의 결과이며 15M을 RISC-V나 RTL에서 실행한 것이 아니다.
- **영향 · 후속**: P4의 int8 단계(수치 정확도)를 끝냈다. P5(15M 펌웨어와 시뮬레이션)에서 바꿔야 할 260K 전용 값 목록: 구성 튜플(64, 172, 5, 8, 4, 512, 512), 가중치 절대 주소와 오프셋(0x20000, 55040 등), RMS 가중치 복사 개수 704와 위치, 어휘 크기 512 루프, RoPE 표 인덱싱 pos*8(head_size 8)과 표 크기(15M은 위치당 48개), sqrt(8) 상수(비 Option A 경로 3곳), OPTA_K(m15/opta15 사용), 이미지 빌더 image.py와 KV 주입. RoPE 표가 커지므로(15M: 256 x 48 x 4 = 48 KiB) 칩 안 RAM 계획을 다시 계산해야 한다.
- **원본 데이터 (docs/experiments/raw/)**: m15_eval.out

### E24 P5: 로짓을 DDR 배열에 남기는 청크 분류기(-DLOGITS_DDR), 260K에서 비트 일치와 비용 (2026-11-29)

- **목적**: 15M의 로짓(32000 x 4 B = 125 KB)은 128 KiB SRAM에 들어가지 않는다. 사용자 결정(2026-11-29): 장기적으로 비트 일치 비교를 유지하려고 로짓 전체를 DDR에 남긴다. 260K에서 먼저 같은 경로를 검증한다.
- **구성 / 명령**: gen/firmware_gen.c -DLOGITS_DDR: 분류기를 LCH(128)행씩 가속기로 계산해 SRAM 스크래치 청크에 쓰고, CPU 저장(axi_ext_wr)으로 DDR 로짓 배열 LOGB(0x1a0000)에 복사하며 같은 루프에서 argmax(첫 최댓값, 엄격한 >)를 누적(lg_best). acc/tb_p2/run_p2.py에 P2_LOGITS=1 추가(DDR 배열을 기존 기준 로짓과 비교). 컨텍스트 1, 128, 512, 지연 40.
- **결과 (측정값)**: 로짓이 기존 결과와 비트 일치, KV 블록 차이 0/10, 잘못된 AXI 쓰기 0, 세 컨텍스트 모두 통과. 변이(LOGB를 0x40바이트 어긋나게) 시 로짓 불일치로 실패. 토큰당 펌웨어 사이클: 175,235 -> 183,654(컨텍스트 1, +8,419 = +4.8 %), 235,135 -> 243,554(128, +3.6 %), 411,688 -> 420,107(512, +2.0 %). 로짓당 약 16.4 사이클.
- **관찰**: 행들이 서로 독립이라 청크로 나눠도 값이 같고, 비용은 로짓 하나당 CPU 저장 약 16 사이클이다. 이 비용은 어휘 크기에 비례한다.
- **의견 / 해석 (확신도)**: 15M(어휘 32000)에 선형으로 외삽하면 토큰당 약 52만 사이클이다(추정). 15M의 토큰당 총 사이클은 측정 전이지만 260K의 수십 배 이상일 것이므로 비율은 작을 것으로 본다(확신 중).
- **정정 · 한계**: 15M에서 측정하지 않았다(외삽). 260K 어휘는 512라 청크 4개뿐이다. 기본 빌드(LOGITS_DDR 없음)의 기계어는 바뀌지 않았다고 확인하지 않았다(코드는 #ifdef로 분리). W8 경로의 청크 매크로(F_W8_CLS_CHUNK)는 컴파일과 실행을 하지 않았다. 호스트 로짓 덤프 등 시뮬레이터 쪽 변경은 없다.
- **영향 · 후속**: P5의 로짓 문제를 해결하는 방식이 확정되어 260K에서 검증되었다. 다음: W8 경로 검증, 15M 이미지 빌더와 DDR 창 확대, 스크래치 SRAM 배치 계산.
- **원본 데이터 (docs/experiments/raw/)**: p5_logits_ddr.out

### E25 P5: int8(W8) 분류기를 청크로 나눠 로짓을 DDR에 남기는 경로, 260K에서 비트 일치 (2026-11-29)

- **목적**: E24에서 실행하지 않은 W8 청크 매크로(F_W8_CLS_CHUNK)를 검증한다. 15M은 int8 가중치를 쓰므로 이 경로가 실제 대상이다.
- **구성 / 명령**: acc/tb_p2/run_p5_w8.py: 같은 W8 펌웨어를 두 번 빌드(기본: 분류기 한 번 호출, 로짓은 SRAM / -DLOGITS_DDR: 128행 청크, 로짓은 DDR). 같은 이미지(w8/quantize.py pack), 같은 주입 KV(컨텍스트 1과 128), DDR 레이아웃. 두 로짓 배열과 탐욕 토큰을 비교. 추가로 LCH=96(512가 96의 배수가 아니라 마지막 청크 32행)과 변이(LOGB 0x40바이트 어긋남).
- **결과 (측정값)**: 로짓 비트 일치, 토큰 403 대 403, 컨텍스트 1과 128 통과. LCH=96도 통과. 변이는 로짓 불일치로 실패. 토큰당 펌웨어 사이클은 +5.1 %(ctx 1), +3.7 %(ctx 128), LCH=96에서 +4.0 %.
- **관찰**: int8 경로도 행 독립이라 청크로 나눠도 값이 같다. 청크 크기를 바꿔도(나누어떨어지지 않는 경우 포함) 결과가 같다.
- **의견 / 해석 (확신도)**: 분류기의 청크 방식은 fp32와 int8 모두 260K에서 확인되었다(확신 높음, 이 구성 한정).
- **정정 · 한계**: 기준은 같은 펌웨어의 한 번 호출 결과이고 호스트 W8 모델과의 비교는 아니다(호스트와의 일치는 이전 W8 시험이 이미 다룸). 컨텍스트 512는 돌리지 않았다. 15M의 어휘 32000, 스크래치 청크 배치는 미검증.
- **영향 · 후속**: P5의 로짓 처리 방식(fp32, int8)이 260K에서 검증되었다. 남은 것: 15M 이미지 빌더, DDR 창 확대, 스크래치 SRAM 배치 계산, 260K 전용 값(Config, 주소, RoPE 인덱스) 일반화.
- **원본 데이터 (docs/experiments/raw/)**: p5_w8_logits.out

### E26 V-P3: AXI 읽기 버스트 길이(MAXB)와 동시 요청 줄 수(CRED)가 DDR 구조의 사이클에 미치는 영향 (2026-11-30)

- **목적**: 계획서의 가설 "버스트가 6~8줄에서 늘어남, 더 길게 하면 이득"을 DDR 구조(가중치와 KV 캐시가 DDR 창)에서 측정으로 확인한다.
- **구성 / 명령**: acc/tb_p2/run_p2.py(컨텍스트 128과 512, 한 스텝, 주입 KV, 로짓과 KV 비트 일치 판정)를 AXI_MAXB와 AXI_CRED를 바꿔 빌드한 chip_axi_ddr_top 시뮬레이터로 실행. DDR 읽기 지연 40과 80. 1부: MAXB 4~48에 CRED 48, MAXB 64/128/256에 CRED = MAXB+32. 2부(대조): MAXB 16과 64에 CRED 96과 288. 3부: MAXB 16, CRED 96, 외부 줄 FIFO EQ 128. MAXB 64 이상과 CRED 48 초과는 soc_chip.sv의 외부 줄 FIFO(EQ=64)를 임시로 키워야 해서(EQ 512, 3부는 128) 그 줄만 수정해 시험하고 되돌림. 사이클은 펌웨어 한 스텝(firmware step cycles).
- **결과 (측정값)**: 모든 구성에서 로짓과 KV가 비트 일치. 컨텍스트 512, MAXB 16 / CRED 48(기본) 대비: MAXB 4는 +3.6 %(지연 40), +18.7 %(80), MAXB 8은 -0.1 %, -2.5 %, MAXB 32는 +6.3 %, +16.8 %, MAXB 48은 +8.4 %, +14.0 %(CRED 48 고정이라 동시에 날릴 수 있는 버스트가 1개). 대조: MAXB 16에 CRED 96이면 지연 40에서 0 %, 지연 80에서 -12.5 %(컨텍스트 128은 -11.5 %), CRED 288도 같은 값(96에서 포화). MAXB 64에 CRED 96은 +1.0 %, -6.8 %, CRED 288은 +1.0 %, -11.7 %. EQ 128(CRED 96, MAXB 16)은 EQ 512와 사이클이 같음. 평균 버스트 길이는 MAXB를 256까지 키워도 컨텍스트 128에서 9~10줄, 512에서 11~15줄에 머묾.
- **관찰**: 이득은 버스트 길이가 아니라 동시에 날리는 줄 수(CRED)에서 나온다. MAXB를 키워도 접근 패턴이 연속 줄을 9~15줄만 만들어서 버스트가 길어지지 않고, 같은 CRED에서는 MAXB 16이 64보다 같거나 낫다. CRED가 지연을 덮을 만큼 크지 않은 지연 80에서만 효과가 나타나고, 지연 40에서는 CRED 48이 이미 충분하다. MAXB 32와 48이 나쁜 것은 CRED 48에서 버스트 하나가 CRED를 거의 다 차지하기 때문으로 보이나 버스트 겹침을 직접 관측하지는 않았다.
- **의견 / 해석 (확신도)**: 가설(MAXB를 키우면 이득)은 반증되었다. DDR 읽기 지연이 80 사이클 이상일 수 있는 보드(ZCU104의 PS DDR은 지연 값이 이 모델보다 클 수 있음)를 대비하면 CRED를 48에서 96으로, 외부 줄 FIFO(EQ)를 64에서 128로 올리는 것이 후보이며 지연 80에서 약 -12 %다(확신 중: 한 스텝 시험의 시뮬레이터 DDR 모델 값). MAXB는 16을 유지한다.
- **정정 · 한계**: 시뮬레이터의 DDR 모델(고정 지연 40과 80, 대역폭 모델)에서만 측정했고 보드의 실제 DDR 지연 분포는 모른다. 한 스텝 시험(컨텍스트 128과 512)이고 연속 생성이 아니다. fp32 가중치(DDR 구조의 P2 구성)이며 int8 가중치 구성이 아니다. EQ와 CRED를 키운 RTL은 합성하지 않았다: 120 MHz 타이밍과 자원(EQ 128줄 x 128 bit)에 대한 영향은 모른다. 기본값은 바꾸지 않았다. 버스트 겹침 수를 직접 세지는 않았다.
- **영향 · 후속**: V-P3 완료. RTL 기본값 변경(CRED 96, EQ 128)은 제안일 뿐이며 합성으로 타이밍 확인 후 결정해야 한다(사용자 결정 필요).
- **원본 데이터 (docs/experiments/raw/)**: v_p3_maxb.out

### E27 V-F2: CPU FPU의 예외 플래그(rflags)를 IEEE 계산과 비교 (2026-11-30)

- **목적**: FPU의 결과값은 비교했지만 예외 플래그(NV, DZ, OF, UF, NX)는 기대값이 없어 검증하지 않았다(계획서 V-F2).
- **구성 / 명령**: fpga/xsim/fpu_verilator.cpp가 apu_rflags_o를 <결과>.flg에 기록하도록 확장. 기대 플래그는 fpga/xsim/fpu_flags_expect.c(호스트 x86-64 SSE의 IEEE-754 binary32 연산: ADD, SUB, MUL, DIV, SQRT, I2F는 fenv 플래그, FLT는 NaN이면 NV, F2I(RTZ)는 NaN과 범위 밖이면 NV, 범위 안의 비정수는 NX). 비교는 fpga/xsim/fpu_flags_compare.py. 같은 3,896개 벡터(정상 범위 2,402 + 특수값 1,494)를 fpga/xsim/run_fpu_verilator.sh로 두 파이프라인 구성(AFTER, DISTRIBUTED)에서 한 개씩과 연속 요청(stream) 방식으로 실행.
- **결과 (측정값)**: 4개 구성 모두 3,896/3,896 플래그 일치. 기대 플래그 분포: 없음 1,504, NX 2,045, UF+NX 41, OF+NX 30, DZ 20, NV 256(NV는 DIV 41개 등). 시험 자체의 변이 3종이 모두 FAIL로 검출됨: 모든 플래그를 0으로 만들면 1,504/3,896 일치, 3개 결과의 플래그 비트를 뒤집으면 3,893/3,896, 기대값에서 edge-DIV의 NV를 빼면 41개 불일치.
- **관찰**: CPU FPU(cv32e40p_fp_wrapper, FPnew)의 예외 플래그는 이 벡터 집합에서 호스트의 IEEE 결과와 같다. 결과값 비교와 같은 벡터를 쓰므로 정상 범위와 특수값(0, 비정규, 최대, Inf, 조용한 NaN과 신호 NaN)을 모두 포함한다.
- **의견 / 해석 (확신도)**: 플래그에 관한 검증 공백(V-F2)은 닫혔다(확신 높음, 이 벡터 집합 한정).
- **정정 · 한계**: 기대값은 x86 SSE의 동작에 의존한다(언더플로 판정은 반올림 후, RISC-V와 같다고 가정). RISC-V 기준 구현(Spike나 SoftFloat)과는 비교하지 않았다. 반올림 모드는 RNE와 F2I의 RTZ만 시험했다. 소프트웨어(펌웨어)가 fflags를 읽는 경로(CSR)는 시험하지 않았다. 가속기 쪽 FPU(gemv_acc, VFU)의 플래그는 대상이 아니다(결과값만 쓰고 플래그는 버린다).
- **영향 · 후속**: V-F2 완료. 계획서 격차 표의 FPU 예외 플래그 행을 갱신.
- **원본 데이터 (docs/experiments/raw/)**: v_f2_flags.out

### E28 V-R1: 코어 ISA 적합성(riscv-arch-test 2.7.4의 I, M, C, F) (2026-12-01)

- **목적**: 코어는 펌웨어 실행으로만 간접 확인했다(계획서 V-R1). 펌웨어가 쓰는 RV32IMFC 명령군을 표준 적합성 시험의 참조 서명과 비교한다.
- **구성 / 명령**: riscv-non-isa/riscv-arch-test 태그 2.7.4(커밋 96e3589)를 사용자 승인 후 저장소 밖 임시 폴더에 내려받았다(저장소에 포함하지 않음). 2.x판은 참조 서명(references/*.reference_output)이 들어 있어 Spike나 Sail 없이 비교할 수 있다(3.x는 참조 서명이 없고 이 PC에 참조 모델이 없음). isa_conf/(model_test.h: 종료는 0x20000000 저장, link.ld: 코드 0x01000080, 데이터와 서명 1 MiB 아래, run_isa.py)로 확장마다 -march를 따로 컴파일(I: rv32i, M: rv32im, C: rv32ic, F: rv32if; C를 켜면 어셈블러가 시험 대상 명령을 압축 명령으로 바꿈), -mno-relax, -DFLEN=32. CPU 시뮬레이터(sim.cpp, 메모리를 -DMEMSZ로 64 MiB로 키운 빌드 obj_isa)에서 실행하고 2 MiB 덤프의 begin_signature~end_signature를 참조와 단어 단위로 비교. sim.cpp에 MEMSZ 빌드 옵션과 SIM_NO_TRAP_GUARD(0x1000000 영역 명령 인출 감시 끄기)를 추가(기본 동작 불변).
- **결과 (측정값)**: 219개 중 218개 통과: I 38개 중 37 통과와 1개 PASS-PATCHED(jalr-01), M 8/8, C 27개 중 26개, F 146/146. 통과하지 못한 것은 C/cebreak-01 하나(시간 초과). 시험 자체의 변이: add를 전부 sub로 바꾸면 서명 588단어 중 561이 달라지고, fadd.s를 전부 fsub.s로 바꾸면 1,156단어 중 237이 달라지며, add 한 개만 sub로 바꾼 31개 변이가 31개 모두 검출됨.
- **관찰**: F 확장 146개와 M 8개가 모두 참조 서명과 같다. 이 환경에서 처음에는 65/219였던 것은 모두 시험 환경 문제였다: FLEN 정의 누락(F 145개), 시뮬레이터 메모리가 코드 영역 128 KiB뿐이라 분기 시험 코드(최대 1.75 MB)가 잘림(7개), 최신 어셈블러(binutils 2.42)가 시험 소스의 la x0,label을 거부(jalr-01, 이 한 줄을 같은 의미의 두 명령으로 바꿔 PASS-PATCHED로 표시). cebreak-01에서는 시험 초기화 코드가 mtvec을 옮기지 못하는 경우의 경로로 가서 처리기를 0x1000000에 복사하고, 시뮬레이터의 감시가 그 영역의 명령 인출을 트랩으로 보고 종료했다. 감시를 끄면 이제 종료하지 않고 시간 초과다.
- **의견 / 해석 (확신도)**: 펌웨어가 쓰는 정수, 곱셈나눗셈, 압축, 단정밀도 부동소수점 명령군은 표준 서명과 일치한다(확신 높음, 이 시험 모음 한정). cebreak-01은 c.ebreak의 예외와 처리기 복귀를 보는 시험이고 이 펌웨어는 트랩을 쓰지 않으므로 우선순위가 낮지만, 코어 문제인지 시험 환경 문제인지는 구분하지 못했다.
- **정정 · 한계**: 참조 서명은 2.7.4에 들어 있는 값이다(2022년). 이후 버전의 시험과 수정은 포함하지 않는다. 특권 동작(트랩, 인터럽트, CSR, privilege 시험)은 돌리지 않았다. jalr-01은 소스를 고쳐서 통과했고 cebreak-01은 통과하지 못했다. F 시험은 반올림 모드와 예외 플래그를 서명으로 보는 것까지만 확인(플래그는 V-F2에서 별도). 시험 대상은 CPU 단독 최상위(obj_isa, cv32e40p_top)이고 FPU 지연은 build_sim.sh의 기본값(CFG default)이다. 가속기가 붙은 SoC 구성은 아니다. 압축 명령은 C 확장 시험에서만 확인했다. Zifencei와 B, K 같은 다른 확장은 대상이 아니다.
- **영향 · 후속**: V-R1을 부분 통과로 기록한다(218/219). 남은 것: cebreak-01 원인 규명, 특권 동작 시험 여부(사용자 결정).
- **원본 데이터 (docs/experiments/raw/)**: v_r1_isa.out

### E29 DeepSeek Profile: batch1 decode 정적 비용표와 산술 검사 (2026-12-06)

- **목적**: 차기 가속기의 연산·메모리 요구량 산정에 앞서 연산별 비용과 reference/배포 최적화의 차이를 분리한다.
- **구성 / 명령**: 공식 Hugging Face revision 314113f8a7dadb388215396ba5fbee2c610a04d6의 설정·model.py 웹 열람, kernel.py와 engram.py는 main에서 열람(revision 본문·hash 교차확인은 남음). prof/deepseek_budget.py --check 및 prof/check_deepseek_budget.py. 원본 코드·가중치 다운로드와 모델 실행 없음. 사용자 승인한 openpyxl 3.1.5·et-xmlfile 2.0.0만 저장소 밖 임시 venv에 설치(wheel 268,969 B).
- **결과 (측정값)**: 정적 계산: 행렬 16,129,982,464 MAC/token, reference 형식 cold 가중치 15,729,942,528 B/token. 1M context global KV는 packed 가정 933,232,640 B 대 reference BF16 3,355,443,200 B. 독립 산술·경계 검사 PASS; scale 누락, expert 수, grouped output의 계산값 오류 주입 3종 모두 검출.
- **관찰**: reference는 양자화한 KV를 BF16 배열에 보관하고 index 전체 점수 계산 뒤 candidate mask를 적용하며, 각 CSA2층의 torch.cat이 전체 compressed prefix를 복사한다. 최적화 목표와 reference 비용을 같은 값으로 쓰면 안 된다.
- **의견 / 해석 (확신도)**: 신규 정수 MAC RTL보다 혼합 정밀도 행렬과 메모리 접근 비용을 먼저 profile한다. 연산 소계 산술에는 확신이 높으나 실제 처리량·cache 효과는 미확인이다.
- **정정 · 한계**: 계산기 검사가 upstream 모델·RTL의 정확성을 입증하지 않는다. shape·가중치 dtype는 실행과 비교하지 않았다. 소계는 비선형/양자화/attention·index 점수 연산/임시 traffic을 제외. source hash·실제 trace·prefill·보드·quick 회귀 미실행. 8 GB/token은 전부 4bit라는 앞선 개략 가정이었으며 실제 mixed dtype 산정에 사용하지 않는다.
- **영향 · 후속**: V-DP1 부분으로 등록. 정적 CSV와 시험·trace 항목 정의. P5·V-G6는 보류 유지. 다음은 타일/gather 시험 또는 승인 후 소스 취득·shape 교차확인.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_static_e29.out

### E30 DeepSeek Profile: 기존 RTL GEMV 타일·행 접근 54회 (2026-12-06)

- **목적**: MAC 확대 전 기존 엔진과 CPU 데이터 공급 경로의 비용을 실측한다. 전체 모델 성능으로 환산하지 않는다.
- **구성 / 명령**: prof/check_deepseek_tiles.py; D2 chip_axi_ddr_top, 4 MAC lanes, FPU latency 4, RUN 8, CRED 48, MAXB 16, DDR 창 1 MiB/SRAM 1 MiB 기본 파라미터. host 적재·dump만 256 KiB. fixed DDR latency/BW=(40,12.8),(80,12.8),(40,4). row/bank와 cache 없음. Verilator 5.038, RISC-V GCC 13.2.0. 기준 c08b219, 주요 시험/RTL source 및 simulator hash를 metadata에 기록.
- **결과 (측정값)**: 정상 54/54 PASS. 주소/N/sentinel 펌웨어 변이 3종이 각각 출력/출력/guard 불일치로 검출됨. 기본 조건 64×512: 연속 GEMV 11061 cycle, 행별 172567, CPU pack 후 GEMV 1582682. CPU pack AXI read 524288 B 대 direct 131072 B. 256×512 FP32/W8 engine cycle=41905/33886(기본), 62408/34067(lat80), 131992/34383(BW4). Engram 크기 48×264 B CPU copy 152714 cycle, AXI 50688 B.
- **관찰**: CPU packing 구간이 bulk GEMV 자체보다 훨씬 크다. W8 이득은 기본 1.237배, 지연 80에서 1.832배, BW4에서 3.839배로 달라진다. CPU copy의 AXI 읽기량은 유용 byte의 4배. 전체 출력 byte·sentinel·line/beat 수·engine busy/명령 수가 일치한다.
- **의견 / 해석 (확신도)**: 차기 구조에는 row burst/gather와 SRAM staging/reuse 요구사항을 우선 명시한다. 전체 모델의 병목 순위나 신규 MAC 형식은 실제 trace와 FP8/FP4/indexer 비용을 본 뒤 결정한다.
- **정정 · 한계**: 원본 모델·실제 index trace가 아닌 합성 입력이며 FP32와 기존 W8만 시험. dyadic 입력이라 반올림·NaN/overflow 검증이 아니다. 64행 CPU pack staging만 128 KiB여서 P2 SRAM 128 KiB 구성에는 추가 분할 필요. fixed-latency 모델에서 주소 국소성에 따른 실제 DRAM/cache 효과는 알 수 없다. 신규 RTL·P5·V-G6·합성/보드 실행 없음.
- **영향 · 후속**: V-DP2 통과로 등록. 측정 CSV·metadata·재현 시험·원시 출력 보관. 기존 quick 회귀도 별도 job에서 50/50 OK로 재확인(E31).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_tiles_e30.out

### E31 Profile 기준 RTL의 기존 quick 회귀 재확인 (2026-12-06)

- **목적**: 기준 스냅샷 이후 병합된 코드의 quick 미재실행 공백을 닫고 신규 Profile component 시험과 구분해 보존한다.
- **구성 / 명령**: ./reproduce.sh quick를 timestamp 로그와 도구 세션 핸들로 실행. 기준 RTL c08b219. 신규 시험은 별도 firmware/linker와 전용 simulator 디렉터리를 사용하며 RTL·공용 firmware는 변경하지 않았다. 회귀는 기본 simulator 경로와 repro/를 사용한다.
- **결과 (측정값)**: 50/50 OK, 종료 코드 0. 기준 cycle delta +0. 선행 G0 HOLD 9회와 host 기준 파일 비교도 통과. vfu_exp2 33,554,432개 입력 불일치 0, VFU 28,672원소 불일치 0. DDR 로짓·KV와 W8 청크 경로, 8-token 생성 비교 통과.
- **관찰**: 기존 50개 비교 항목이 커밋된 값과 같다. E30의 54개 합성 component 시험과 별도 결과다.
- **의견 / 해석 (확신도)**: 기존 RTL의 회귀와 Profile component 시험이 모두 통과했다. 기존 기능에 관한 새 회귀 실패는 확인되지 않았다.
- **정정 · 한계**: 모델은 기존 Stories260K이며 15M/DeepSeek 원본 실행을 뜻하지 않는다. 보드·합성·ISA 전체 적합성 시험은 이번 quick 범위가 아니다. c08b219에서 실행했으며 이후 문서·시험 추가 커밋을 보드 검증 릴리스로 취급하지 않는다.
- **영향 · 후속**: V-I9의 현재 기준을 50개 항목으로 갱신하고 실측 근거를 추가. E30 결과와 함께 후속 Profile PR로 보관한다.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_quick_e31.out

### E32 DeepSeek Profile: P2 128 KiB의 분할 packing (2026-12-06)

- **목적**: E30의 SRAM 1 MiB component 시험에서 남긴 용량 제약을 확인하고 staging 크기와 copy/GEMV 비용을 분리한다.
- **구성 / 명령**: 기준 main 1308a4a, 기존 obj_axi_ddr_p2 재사용. DDR_WIN 2097152/SRAM_LINES 8192, D2 15개 build 파라미터를 __verFiles.dat에서 검증. 64/65행×512 FP32, chunk 1/4/16/32 및 대조군 4종, latency 40/80, BW12.8. prof/check_deepseek_tiles.py --p2. 소스·binary hash와 결과 CSV 기록.
- **결과 (측정값)**: P2 24/24 PASS, 주소/N/output guard/packing guard 펌웨어 변이 4/4 검출, legacy FP32/행별/W8 선택 3/3 통과. 64행 chunk16/32: staging 32/64 KiB, 기본 전체 1617559/1616099 cycle, engine 10836/9546 cycle. chunk16 copy 1606372 cycle(약99.3%). 65행 마지막 나머지와 guard 모두 일치.
- **관찰**: 128 KiB 주소 공간에 component가 들어간다. 같은 행 수에서 모든 chunk의 AXI 읽기량이 같으며 CPU word-read 비용이 유지된다. 단일 query의 행별 GEMV 172632 cycle이 CPU pack16보다 빠르다. 잘못된 build layout·오래된 metadata·32행 초과 packing도 거부했다.
- **의견 / 해석 (확신도)**: 후속 계측 기준은 16행/32 KiB(32행 대비 전체 차이 약0.09%). 현재 소프트웨어의 단일 query 최적 경로로 packing을 권하는 것은 아니다. 같은 KV의 head 재사용이 있으면 비용을 상쇄할 수 있으므로 query/score/누적값과 spill을 포함한 시험이 다음 단계다.
- **정정 · 한계**: 단일 query, 합성 index, 기존 FP32/W8만 시험. 실제 모델·FP8/FP4·다중 head·double buffering/overlap·전체 모델 SRAM liveness·합성/보드 미검증. R≈10 재사용 교차점은 query/spill 비용이 없다는 단순 계산이지 실행 결과가 아니다. RTL·공용 firmware 변경 없음. 전체 quick은 재실행하지 않았고 동일 RTL의 E31 50/50을 이전 근거로 유지한다.
- **영향 · 후속**: V-DP3 통과. 128 KiB용 linker와 chunk/guard 시험 추가, harness가 실제 build 파라미터를 검사하도록 보강. 신규 RTL·P5·V-G6 보류 유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek128_e32.out

### E33 Profile: head 재사용·score spill·기존 GEMV AV (2026-12-06)

- **목적**: query/softmax/AV/normalize/output 및 gather/spill을 포함해 경로를 비교하고 128 KiB의 적용 한계를 구분한다.
- **구성 / 명령**: main 7a6e4e1, P2 DDR 2 MiB/SRAM 128 KiB, LAT40 BW12.8 OUT8 WLAT20. 합성 FP32 shared KV, dim512, 선택64/65행, head1/4/16와 group1/4/16. CPU AV 대조군9종 및 한번 만든 DDR cache를 GEMV QK/AV로 공유하는4종. 독립 host C golden, FMA 없음, K512=0x3d8293ee.
- **결과 (측정값)**: 정상9+4=13/13, 펌웨어 변이5+2=7/7 검출, 각17행 파일럿 통과. 4-head 행별/pack CPU AV/DDR cache GEMV AV 전체 cycle 8612684/5705232/2596028. 16-head SRAM group4/16 22820538/13229002; DDR cache GEMV AV 3294246. 전 출력·SUM bits, guard, AXI 전송량, 명령/busy 합 일치.
- **관찰**: 1-head SRAM packing은 느리고4-head에서는 행별 CPU AV 대비 1.510배 빠르다. 4-head GEMV AV 경로는 pack CPU AV 대비 2.198배. DDR cache 생성비 포함. CPU AV만으로 경로 우열을 고정하면 안 된다.
- **의견 / 해석 (확신도)**: 차기 요구량은 gather와 AV 가속 및 head 재사용률을 함께 산정한다. 실제 shape512/640·64-head와 dtype/group sweep의 자원/지연 계산이 다음 단계다. 새 RTL은 시작하지 않는다.
- **정정 · 한계**: 실제 모델·RoPE·SWA/sink·FP8/FP4·실제index·overlap·합성/보드·전체token/s 미검증. 640행은 기존 VFU BUF512와 AV XBUF512 범위 밖. SRAM 계산: group16/512행159808 B, group16/640행168512 B, group8/640행115232 B; 계산 변이1종 검출, 실제640 실행 아님. E32의 R≈10은QK-only 가정. quick은 이번 미실행, production 소스 변경없어 E31 50/50 이전 근거 유지.
- **영향 · 후속**: V-DP4 통과. component 실측과 SRAM 계산 CSV/원시 결과 보관. 신규 RTL·P5·V-G6 보류 유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_heads_e33.out

### E34 Profile: 512/640행·64-head 자원·cycle 기본항 (2026-12-07)

- **목적**: 외부 dtype와 내부 FP32 state를 분리하고 gather 재읽기·score spill·AV carry·중첩 용량을 산정한다.
- **구성 / 명령**: 기준4502901(PR30 열림). 자체 Python 계산, head64/dim512/16행 staging, FP32/BF16/packed 외부 KV, group1/4/8/16/32/64, query FP32/BF16, staging1/2, score SRAM/spill. MAC/cycle4/64/256, B/cycle4/16/64, 효율1/0.5/0.25. 코드·데이터 다운로드 없음.
- **결과 (측정값)**: 계산 용량288조합/cycle기본항486조합, 소스 변이5/5 검출. E29 attention MAC1,610,612,736/token 및 이상적packed KV8,306,688 B/token 일치. group8 두pass 재읽기는132,907,008 B/token. 640행 SRAM: group8단일115392 B, 이중148160 B, group16이중201600 B. 512+128 AV 독립 부분합 결합 반례: 순차7 vs결합0.
- **관찰**: 외부 packed 저장만으로 FP32 staging/score/누적값 SRAM은 줄지 않는다. group8·640행 packed 선택210 KiB, KV재읽기3,440,640 B/층. AV tile 상태를 매번 저장/복원하면 SRAM10,223,616 B/층이 추가된다. 기존512 buffer로 분할할 때 global softmax 및 AV 순서/carry가 필요하다.
- **의견 / 해석 (확신도)**: 후속 수치/공급 기준은128 KiB/group8단일과256 KiB/group16이중으로 압축한다. 192 KiB는 중간 후보로 유지. 면적이나 실제 성능으로 확정한 설계 선택은 아니다. 독립 C global softmax/AV carry 기준을 먼저 검증한다.
- **정정 · 한계**: 계산만 검증. 실제640행/64-head·dtype 수치·trace·decode/softmax/SRAM/발행 latency·overlap·합성/보드·면적/전력 미검증. 완전중첩max(Cmac,Cmem)은 하한, 무중첩합도 누락비용이 있는 기본항이다. 모든층640으로 집계하지 않음(38global+window,2window-only). quick이번미실행; production 변경없어 E31 이전근거 유지.
- **영향 · 후속**: V-DP5 부분(산술완료,실행미검증). 신규 RTL·P5·V-G6 보류. PR30 의존 후속 브랜치에서 계산기/CSV/원시기록/문서 제공.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_sizing_e34.out

### E35 Profile: global softmax·AV carry 독립 C 기준 (2026-12-07)

- **목적**: 640행의 분할 처리에서 global max/SUM lane/원래 AV 순서를 보존하는 수치 기준을 검증한다.
- **구성 / 명령**: 기준8520ca1(PR31 열림), 별도 reference/chunk C, 공통 fixture I/O와 기존exp2q. RNE FP32, FMA/vectorization 비활성, O2/O0 4개 binary. 합성dim512, 선택1/17/64/65/511/512/513/639/640, 최대64head, chunk1/3/16/31/127/128/511/512. 매chunk snapshot을volatile byte로 저장/live상태덮어쓰기/복원 후 cursor로 진행.
- **결과 (측정값)**: 정상35/35, E33 host geometry9/9에서 output/SUM 전 bit-exact. 보관 E33 RTL dump h4/s64의 입력/config/guard/completion/output까지1건 일치(새 RTL 실행아님). localmax/SUM초기화/lane위치초기화/AV초기화/부분합재결합/조기정규화/K512/cursor/guard 변이9/9 검출. 잘못된입력10종을 두O2구현 모두거부.
- **관찰**: 512+128 경계 외에 modulo4가 바뀌는127/3/31 chunk에서도 lane 누적을 계속해야 한다. 상쇄입력에서 AV 순차누적7과 부분합재결합0의 차이를 검출했다. 저장/복원에서 phase/cursor/max/lane4/AV512가 보존된다.
- **의견 / 해석 (확신도)**: global max→원래위치4-lane SUM→원래행순서 AV carry→마지막1회정규화를 후속 비용모델과 구현의 수치 계약으로 사용한다. 다음은 gather/decode·SRAM checkpoint 공급률을 붙인 자원 후보 비교다.
- **정정 · 한계**: host 합성FP32 Option A 시험이며 실제 DeepSeek 수치정확도나 RTL 지원완료가 아니다. host raw/prob/전체KV배열 사용; SRAM liveness·group8/16재사용·DDR spill·DMA/interrupt/프로세스재시작·이기종 snapshot ABI 미검증. 실제모델·RoPE/SWA/sink·저정밀도·특수값/overflow전수·면적/전력/보드/전체token/s 미검증. quick이번미실행, production 동일 E31 이전근거 유지.
- **영향 · 후속**: V-DP6 부분(host C완료,RTL미검증). PR31 의존 후속브랜치. 신규 RTL·P5·V-G6 보류 유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_contract_e35.out

### E36 Profile: attention 공급·SRAM operand·명령 비용 연결 (2026-12-07)

- **목적**: E35 순서를 전제로 E34에서 제외한 gather/decode/SRAM operand/carry/비선형/발행 비용과 buffer 중첩을 연결한다.
- **구성 / 명령**: 기준0bf16c4, 실제main c84ef04. #31/#32는옛feature branch로병합되어 E34/E35가main에없음을확인; 이번main대상PR로함께반영. 합성640행64head16행tile, group8단일128 KiB/group16이중256 KiB, 별도ingressbank, blocking operand port. E33 CSV11행 관측정리. 비용176가정, 일정닫힌식72조합. 신규실측없음.
- **결과 (측정값)**: 일정72·비용176조합 및 입력rate/slot/phase/합계검사 통과, 소스 변이7/7 검출. head공유없음 operand173342720 B/층, AVcarry10223616 B/층. packed shared예약123840/218496 B. 기준가정MAC256/BW16eff0.5/decode64/SRAM64/발행64에서 g8단일/g16이중 cycle=4059832/3470516, head공유가정=1766072/1012916. engine전용buffer는별도4 KiB 또는32/64 KiB가정.
- **관찰**: E33 CPU→SRAM복사48.0245~48.0248 cycle/값, CPU→DDR71.0020(64/65행기존관측). DMA/decoder처리율로사용하지않음. 새모델에서외부읽기만줄여도 head별SRAM재읽기는남는다. g16공유가정 SRAM64→16 B/cycle이면1012916→2778128, 발행64→256이면2057396. ingress원본tile저장도용량에추가됨.
- **의견 / 해석 (확신도)**: attention 내부에서는 SRAM operand공유·engine buffer·명령묶음과 gather/decode를 함께설계검토해야한다. shared128/256 KiB의전체칩면적/성능은미확정. 다음은expert/projection/indexer와통합한차기가속기요구사항초안이다. 모델전체우선순위로일반화하지않는다.
- **정정 · 한계**: 계산된가상일정이며실제RTL성능예측검증아님. bank분리·raw tile ingress·MAC/SRAM동시스트리밍·head multicast·E35 AVcarry와정밀도를요구한다. decode/반올림·trace·포트arbitration·bank/engine면적·주파수·모델전체token/s 미검증. 새RTL/보드/모델/합성·quick실행없음, production동일E31이전근거유지.
- **영향 · 후속**: V-DP7부분. E34/E35누락main통합과E36을main대상PR로제시. 기존브랜치변경/삭제/forcepush/직접병합안함. 신규RTL·P5·V-G6보류.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_supply_e36.out

### E37 Profile: 차기 가속기 요구사항 초안v0.1 (2026-12-07)

- **목적**: E29~E36의연산/저장/전송/상태계약을통합하고목표context/tps/메모리계층결정에필요한조건을제시한다.
- **구성 / 명령**: main eb87a91(PR33병합, E34/E35/E36모두반영). text batch1 decode 4K/32K/128K/1M, BF16full-index+concat진단 및packedcandidate g8/g16 두pass가정. 목표1/10/30token/s·링크효율0.5/0.8은비교가정. 기존행렬/attention/index공식과E36capacity재사용, schedule cycle은MAC에더하지않음.
- **결과 (측정값)**: envelope12/목표가정72/tile8/draft요구12, 소스변이5/5 검출. 1M packed g8 집계28,746,448,896 MAC/token,16,045,586,816 B/token; 10token/s효율0.8조건peak200,569,835,200 B/s. matrixcold15,729,942,528 B/token. weight dtype별MAC소계교차. distinct parameter열거504,077,478,928 B, flat주소39bit 가정, innerN20480/outputM129280/logits517120 B.
- **관찰**: cold가중치공급이packed진단전송량을지배한다. 긴context candidate index도1M에서11.005853696 GMAC/token이남는다. shared SRAM128/256과engine buffer만으로전체모델저장/주소/LM출력을설명할수없다. source/형식oracle·matrixcarry·주소·indexstream·메모리계층을별도요구로고정해야한다.
- **의견 / 해석 (확신도)**: 다음결정은우선context/token-s/batch와memory tier/system경계다. 요구R01~R12는draft이며RTL착수승인이아니다. source/정밀도와시스템경계를고정한뒤최소RTL범위를정한다. 실제목표없이특정레인/clock/메모리부품을선택하지않는다.
- **정정 · 한계**: 공식source파일hash/실제모델shape 미교차, 별도dtype별실행처리율미정. MAC/s합계를nativeTOPS로해석하지않음. traffic은cold·논리경계조건부부분합이며activation/KVwrite/통신/TopK/nonlinear/allocator/cache등누락. parameter504GB는distinct열거합계로alias/tie/실제dtype/tiers미검증; 체크포인트나필수DRAM최소값아님. 시스템token/s·prefill·면적/전력/주파수·모델정확도미검증. 새RTL/모델/보드/합성/quick실행없음; production동일E31근거유지.
- **영향 · 후속**: V-DP8부분. Profile요구사항v0.1/CSV/원시근거/검증표·엑셀제공. 소유자목표/계층결정대기, 신규RTL·P5·V-G6보류유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_requirements_e37.out

### E38 Profile R01: source검증 준비·고정명세 (2026-12-07)

- **목적**: 공식source실제byte검증에필요한범위/기대metadata/검사기를review가능하게준비한다.
- **구성 / 명령**: main d937732(PR34병합). 고정revision314113f8a7dadb388215396ba5fbee2c610a04d6의inference/config.json/model.py/kernel.py/engram.py/convert.py/README.md/requirements.txt7개를웹/HEAD로조회. 본문은다운로드하지않음. 자체합성fixture에서stdlib JSON/AST/hash검사, urlopen차단. 다운로드승인은별도요청하여대기.
- **결과 (측정값)**: HEAD메타7개총107164 B와Git blob ETag/commit기록. fixture config31/AST심볼종류검사, 크기/hash/config값·type/심볼이름·type/revision/URL/합계 오류9종과사전승인/저장소내부/비어있지않은폴더거부3종 확인. CLI plan/audit/낡은report제거 검사통과. 실제source검증결과는없음.
- **관찰**: HEAD ETag는기대Git blob값이며실제payload hash대조나SHA256실측이아니다. 검사기는upstreamimport/실행없이JSON/AST를읽는다. requirements파일은확인대상이지패키지설치승인이아니다. 별도빈외부폴더에만취득하도록명세했다.
- **의견 / 해석 (확신도)**: 목표context/tps/시스템범위와독립인R01정적준비를먼저진행한다. 사용자승인후7개0.11MB만취득해byte/config/심볼대조하고alias/형식의미를코드위치별검토한다. R01/모델지원완료로표시하지않는다.
- **정정 · 한계**: 실제source다운로드·hash/config/AST미실행. 합성fixture성공은DeepSeeksource검증아님. graph/alias/tie/정밀도/runtime shape/모델정확도/RTL성능미검증. 목표성능·메모리계층미정, 신규RTL/P5/V-G6보류. 새본문source/가중치/패키지다운로드·설치·실행없음; production동일E31이전근거, quick미실행.
- **영향 · 후속**: V-DP9부분(preparation only). AGENTS.md21에따라107164 B·7개고정text의저장소밖새임시폴더다운로드승인요청. 검사기·manifest·fixture근거보관.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_source_prep_e38.out

### E39 Profile R01: 승인 source취득·hash/config/AST대조 (2026-12-07)

- **목적**: E38의고정7개파일을승인범위에서취득해실제bytes와전사값을대조하고수치경로차이를요구사항에반영한다.
- **구성 / 명령**: 기준80f0b8d, 기존PR35갱신. 사용자가7파일107164 B 요청에go로승인. 별도새/tmp폴더에서고정revision314113f8a7dadb388215396ba5fbee2c610a04d6파일7개만취득. response commit/ETag·Git blob·SHA256·config31·AST대조. upstreamimport/실행·weights·설치없음.
- **결과 (측정값)**: 7/7총107164 B가명세size/Git blob과일치, SHA256기록. 실제config31/필요정의일치. AST정적조건확인과activation/block/cast/sink/alias의in-memory변이5/5 검출. 원본파일hash재확인. requirements산술변이5/5 재검사, envelope/target/tile CSV3종이전과byte동일. R01/R02/R03/R06증거/표현갱신.
- **관찰**: 원본Linear는FP4/FP8 weight모두FP8 activation/32를쓴다. FP4kernel은K32 scale누적·FP32 accumulator/BF16output기본값. attention은64행online softmax/BF16 probability/sink로E35 FP32OptionA두pass와다름. mainembed/head별도생성, MTP공유확인. embedding/cache defaultdtype는caller의존, checkpointalias/실제bytes는미검증. indexfull계산후candidate mask확인.
- **의견 / 해석 (확신도)**: E35/E36은해당FP32OptionA실험경로의근거로보존하고원본DeepSeek golden/필수두pass로표시하지않는다. 다음은원본mixedprecision/online attention의독립oracle를고정하는R02다. 전체연산/전송량추정값은수치변경없이조건부범위유지.
- **정정 · 한계**: 정적AST조건은graph/실제tensor결과/rounding/성능증명이아니다. 원본kernel/Cgolden/GPU비교미실행, runtime shape·전체alias/tie·모델정확도·RTL/면적/전력/보드미검증. canonicalloader는승인7개범위밖이므로defaultdtype경로확정안함. source본문저장소미포함. 신규RTL/P5/V-G6보류·quick미실행(E31동일production근거).
- **영향 · 후속**: V-DP10부분(실제byte/정적대조완료,수치/runtime미검증). PR35승인대기표현해소,source결과/지문/원시근거보관. requirements원본수치경로보충.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_source_audit_e39.out

### E40 Profile R02: 독립 C 수치 기준 후보 (2026-12-07)

- **목적**: 원본 mixedprecision/online attention 구조를 반영한 후보 정책과 형식 경계 검사를 고정한다.
- **구성 / 명령**: 기준51380fb, profile/deepseek-numeric-reference. 승인된 source7개 cache hash/config 재대조만 수행. 독립 C O0/O2, RNE/SAT·직렬 FP32·host expf·BF16 probability·online64/sink. Python 유리수 형식 열거 및 독립 대조. 새 다운로드/설치/upstream import·실행 없음.
- **결과 (측정값)**: 각 O0/O2 형식328792/packing256/quant52/K32dot4/attention15 통과. attention C/Python BF16 출력일치, denominator 최대 상대오차0(기준2e-6). 자체 C O0/O2 attention 출력/den bit일치. tie/zero/scale bias/floor/nibble/weight scale/rescale/probability/sink 변이9/9 검출. FMA contraction/vectorization off, objdump FMA 부재검사.
- **관찰**: 형식 encode는 C 비트 반올림과 Python 표현값 유리수 거리 비교로 대조했다. 양자화 길이16~20480, attention 64행경계와64heads×640×512 포함. 큰 fixture2개는 구조입력, 실제 모델trace아님. FP4 packed code8 signed zero와 converter Python codebook0의 backend 대조 필요.
- **의견 / 해석 (확신도)**: C 후보를 형식/상태 요구 검토에 쓰되 원본 GPU golden으로 쓰지 않는다. 다음 gate는 동일 입력 backend cast·packing·K32 GEMM·attention exp/reduce 비교이며 환경/실행범위를 먼저 정한다. R02와 신규RTL 착수는 확정하지 않는다.
- **정정 · 한계**: RNE/SAT/NaN·누적순서·sqrt/exp/FTZ/FMA backend 미검증. FP8×FP8 GEMM 미포함. fixture 일치는 전체 IEEE/모델정확도/메모리안전/RTL bit-exact 보증아님. production RTL/공용 firmware 변경·quick 재실행 없음(E31 동일production근거). 신규RTL/P5/V-G6보류, 시스템목표미정.
- **영향 · 후속**: V-DP11부분. C/Python 후보·hash/실행정책·attention digest·원시출력·검증표/엑셀·인계 보관. R02 backend 수치검증 남음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_numeric_e40.out

### E41 Profile R02: GPU backend 대조 묶음 준비 (2026-12-08)

- **목적**: GPU 대조가 가능한 환경에서 재사용할 고정 fixture·C 후보 출력·비교기를 준비하고 현재 실행 가능성을 확인한다.
- **구성 / 명령**: 기준e01c823, profile/deepseek-backend-contract. 승인 source7개 cache 재대조. RTX3060/12288MiB/SM86/driver610.88 read-only 조회. torch/TileLang없음, 기본경로nvcc없음. source·패키지 새취득/설치/upstream실행없음. 자체 C/Python 입력과 합성결과로 offline검사.
- **결과 (측정값)**: quant24/K32dot4/attention9 총37 fixture C/Python 대조. N512/20480, K32/64/512/20480, attention dim512/16·64heads/indices63~640. bundle約33.8MB scratch JSON/hash만보관. offline mirror통과·metadata/provenance/shape/hash/수치·환경 결함20종 검출 및 stale success 출력제거. GPU adapter작성만, 실제compile/runtime미실행.
- **관찰**: sandbox NVML실패는 GPU부재가 아니며 sandbox밖조회에서SM86확인. NVIDIA PTX상FP8 MMA는SM89이상필요하므로현재PC에의존성부터설치하지않음. SM89조건만으로FP4cast/E8M0/TileLang전체호환보장못함. GPU결과는아직없다.
- **의견 / 해석 (확신도)**: 별도사용가능GPU서버확인후dtype/compiler/kernel smoke부터진행한다. fixture출력차이는각bit불일치로보고하고허용오차를임의승인하지않는다. synthetic비교통과를원본GPU일치로보고하지않는다.
- **정정 · 한계**: 실제torch/TileLang API·FP4packing·TensorCore reduction/exp/cast 미검증, adapter실행환경guard는mock검사. GPU자기보고metadata는실행서명아님. final출력37fixture일치로전체graph/모델정확도/성능/RTL증명불가. production/quick변경없음(E31근거), 신규RTL/P5/V-G6보류·시스템목표미정.
- **영향 · 후속**: V-DP12부분(준비완료·GPU미실행), R02부분유지. 고정corpus digest·검사코드/결과·raw·검증표/엑셀·인계보관. 별도GPU서버여부질문, 미응답은설치/비용승인으로해석하지않음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_backend_e41.out

### E42 Profile: activation·KV 쓰기·중간buffer 요구량 보완 (2026-12-08)

- **목적**: 요구량산정으로복귀해기존E37의누락항목을이름있는메모리경계와공존사례로분리하고중복합산을막는다.
- **구성 / 명령**: 소유자go로GPU대조를현재Profile선행에서제외·RTL수치계약전으로연기. 기준373e6f6, profile/deepseek-memory-accounting. 승인cache7개 hash/config 읽기, 자체stdlib산술. text batch1/world1/evencontext·BF16activation/선택FP32경로가정. 기존E3712envelope에배치2종을붙이며기존수치CSV불변.
- **결과 (측정값)**: matrix18/cache4/vector3/score8/capacity8/envelope24. 행렬activation37,403,520+HC/attention벡터26,542,080=63,945,600 B/token 경계. evenKVwrite BF1646080/packed22544, odd42240/21476 B. carry24KiB. packedg8/1M조건부소계16.045609360~16.109554960 GB/token,10tps효율.8가정200.570117~201.369437 GB/s. 소스변이11/11·stale제거확인.
- **관찰**: coldweight15.729942528GB/token지배유지. fullQ/output/HCres168KiB·LMinput/fullFP32logits525KiB는attention128/256KiB와다른공존사례. source式index A/B/C공존은1M BF16130MiB/FP32260MiB가정,concat output1,073,872,896 B. score dtype/fusion/allocator runtime미검증. 최초window component변이는총합검사에서빠져나가component소유층·합계검사를보강후검출했다.
- **의견 / 해석 (확신도)**: GPU확보/설치보다phase별buffer map·내외부배치와logits출력계약을먼저구체화한다. R05/R07/R09/R11추가근거로사용하되특정SRAM/부품/token-s는확정하지않는다. GPU대조는RTL수치계약확정전gate로남긴다.
- **정정 · 한계**: namedpartialtraffic만계산,시나리오두값은물리traffic상하한아님. 모든기존E37byte/KVwrite외부·compressorcarry내부가정. packedcandidate/no-concat/fusion/streamTopK는미구현제안. norm/RoPE/router/TopK/expert비선형/HC내부/Engramgate/allocator/cache/TP/prefill등누락. capacity사례합계는wholechippeak아님. runtime/GPU/RTL/모델정확도미검증.
- **영향 · 후속**: V-DP13부분. CSV6종·생산기/검사기·source/artifact hash·raw·검증표/엑셀·인계보관. 기존E37 CSV수치보존. 신규RTL/P5/V-G6보류,목표미정. 새다운로드/설치/upstream/GPU/RTL/quick없음(E31동일production근거).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_memory_e42.out

### E43 Profile: phase별 buffer map·출력배치 (2026-12-08)

- **목적**: E42공존사례를phase별live role/주소·shared/private로구체화하고SRAM배치와출력spill선택을비교한다.
- **구성 / 명령**: 기준5ef6fd9, profile/deepseek-buffer-map. text batch1/even/T>=1024 가정. 40층23phase+head/LM/return 총923event. QO/logits3배치·group8/16·weighttile16b1/64b2·queryAV1/2벌·aux보존유무 48안. allweights/KV외부,packed/streamTopK/fusion·serialexperts제안. 64B정렬greedy고정offset·privatebank상시예약.
- **결과 (측정값)**: 48안lifetime/event/주소alias/HCpost old-new/output계약/E36역할대조, 소스변이9/9·stale제거통과. 상세6안slots366·phase최대156. smalltile/한벌/aux보존 QO/logits외부 g8 shared257216+private32768=289984 B(283.1875KiB),g16 306688+65536=372224 B(363.5KiB). g8전용pool하한246368 B,livepeak228384 B. logits내부안g8/g16 685120/717888 B로LM지배.
- **관찰**: E36shared와private에query/AV가각각예약되어있어한벌/전달copy두벌선택으로분리했다. 한벌은operand/port/checkpoint경로가허용해야하며자동으로지울저장은아니다. config37/38/39층main_hidden snapshot30720 B와별도concat30720 B가원본forward에존재하여보존축에추가했다. candidate records는layer36까지라lateexport와겹치지않는다. QOspill10,485,760 B/token,externalfull-logitswrite517120 B+consumerread별도.
- **의견 / 해석 (확신도)**: group8 smalltile·외부QO/full-logits를다음시스템산정비교기준으로권고하되SRAM확정안아님. 목표context/tps/batch·출력/시스템경계를정하고bank/port/DMA/sampling을보완한다. g8고정배치가256KiB초과해도하한은아래라256불가능단정못함. g16은local용량과KV재읽기절감교환을비교한다.
- **정정 · 한계**: 선택한버퍼와미구현fusion/streamTopK·FP32attention계약의capacity계산뿐. greedy주소span은최적최소값/실제allocatorpeak아님. sampling/output_ids/host·hash/vision/DSpark/TP·ECC/DMAqueue/interconnect/ports등미포함. private32/64KiB는비attention에서도물리예약. 한벌인터페이스·원본수치·runtime/throughput/면적/전력미검증. wholechip peak확정아님.
- **영향 · 후속**: V-DP14부분. CSV3종/생산기/검사기/source·artifact hash/raw/검증표·엑셀·인계보관. GPU연기,신규RTL/P5/V-G6보류·목표미정. sourcecache읽기/hash와자체계산만,새취득/설치/upstream/GPU/RTL/quick없음(E31동일production근거).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_buffers_e43.out

### E44 Profile 자율분석묶음: 요구사항v0.2·후보비교/A선택 (2026-12-08)

- **목적**: 잔여연산/메모리·service/bank/port/DMA·시스템조건민감도를묶어후속가속기요구사항과우선안/대안을완성한다.
- **구성 / 명령**: 기준c15b530, profile/deepseek-requirements-v02. 소유자자율분석go후진행중우선안대로로A선택. 승인cache7 hash/config읽기·자체stdlib계산만. E37/E42/E43과거artifact불변. context4K~1M/per-seq1·10·30tps/batch1·4·16·reuse/cache축은목표미정가정. 기본runtime4/4096의override실행없음.
- **결과 (측정값)**: CSV14종: work140/precision18/nonlinearIO3/supplements4/resources18/demands324/ceilings288/DMA36+DMAceiling108/bank27/cache108/vector420/candidates3/requirements12. 소스변이12/12·stale제거확인. A selected g8/M16K512/weight1bank/queryAV1벌/외부QO·full-logits·hostsampling/main_hidden보존/512KiB검토범위. DMA128payload+descriptor·router32KiB·HCpost24KiB·granule16KiB·선택9/8codebit포함A336data/378codedKiB,B400/450,C720/810KiB.
- **관찰**: Gate는weight저장BF16이나x.float/weight.float로FP32tensor실행. 원본식전체cast추가629145600B/token은진단이며A는tile변환으로외부임시제거가정. A1Mbatch1/10tps예16.057869136GB/token·peak200.7233642GB/s(효율.8)·logical287.46448896GMAC/s,256B200ns126동시요청필요.32request는40.96GB/s서비스. named matrixlocal50.544837632GB/token은10tps/400MHz32Bport상당40개. hostsampler약1.97MiB·RoPEmaxseq1M512MiB가정.
- **의견 / 해석 (확신도)**: A를선택된후속설계기준으로고정하고B(g16)는local450KiB대비외부절감0.8306688GB/s(1M10tps예)가정당화될때대안으로남긴다. C는logits내부810KiB상당에sampling미포함으로후순위. 목표context/tps/batch·외부tier/비용이결정되면DMA깊이/대역폭/최소RTL을구체화한다. 512KiB는설계검토범위로macro/구현승인아님.
- **정정 · 한계**: 모든R01~R12draft/RTLfalse. mixedMACproxy는native형식처리율검증아님. namedservice min은비선형/host/DAG지연미포함상한. TopKheap상한/streaming/fusion/sourceprecision/원본결과/batch/cache/routing/physicaltraffic/전체capacity/bank/port/ECC/DMA/면적/전력/timing미검증. runtime기본maxbatch4/maxseq4096이며분석축override는미실행. 후처리출력/RNG상세계약남음.
- **영향 · 후속**: V-DP15부분. v0.2현재요구·상세분석·v0.1보관본·CSV14/코드/hash/raw·검증표/엑셀·인계. 자율분석묶음완료·A소유자선택반영. GPU연기·신규RTL/P5/V-G6보류. 새취득/설치/유료/upstream/GPU/RTL/quick없음(E31동일production근거).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_v02_e44.out

### E45 A 기준 목표·계층·비용 결정 자료 (2026-12-08)

- **목적**: 소유자A선택을유지하면서목표/workload순서·externalcapacity/BW·비용구조를미확정가정으로비교한다.
- **구성 / 명령**: 기준3181d48, profile/deepseek-system-envelope. A선택후go를추가분석요청으로해석하고목표/tier/비용을임의확정하지않음. 승인cache읽기/hash·stdlib산술. F0전체상주/F1matrix상주·lookupbacking/F2densepin+16/32/64/128GiBstaticroutecache·batch/context/tps·alignment/latency/단가비가정. 실제제품·가격·지출없음.
- **결과 (측정값)**: CSV6종inventory1/lookupIO6/latency24/targets216/cost48/milestone4, 소스변이12/12·stale제거. 1M/B1 F0fast505550285840B→F1fast301468426240+backing204081859600B.4KiB source-split lookup405504B/token.16GiBstatic routecache uniformhit1.55%예miss4.442GB/token→10tpsbacking44.424GB/s. cost는alpha1/4/16/64 capacity-onlyindex.
- **관찰**: matrix resident299.996GB/cold15.73GBtoken과lookup204.082GB/유효22912Btoken은다른계층요구. sourceEngram weight/scale분리read와264Bcompactrecord stride/pagecrossing을구분했다.200us/concurrency8 lookup서비스가정2.6ms이며실제latency아님. F2batch16/1M/16GiB는dense+state용량부족행을false표시. 현재DDRsim12.8Bcycle/120MHz만으로wholeDeepSeek1tps검증이가능하다고해석하지않는다.
- **의견 / 해석 (확신도)**: F1과4K/B1/1tps→32K/1tps→32K/10tps→1M/10tps 검토순서권고. 이는개발검토순서이며owner제품목표/RTL승인아님. F1lookup latency가허용되지않으면F0/cache로,actualroutinghit/backingBW가충분하면F2로재평가한다.
- **정정 · 한계**: 열거parameter/KV/RoPE가정으로DRAM최소값/실제checkpoint아님. batch스케줄·alias/hit/hash/trace/physicalfetch/BW/latency미검증. F2missbypass로fastrefillwrite제외. cost는무차원capacity-only로bandwidth/controller/packaging/host/power비용누락·시장금액/TCO아님. sourcefetchgranule/cache가정에의존하며제품추천없음.
- **영향 · 후속**: V-DP16부분. A/v0.2과거artifact유지·계층결정자료/코드/hash/raw/검증표·엑셀·인계보관. owner미정은firstworkload/finaltarget·tier·실제예산. GPU연기·신규RTL/P5/V-G6보류. 새취득/설치/유료/upstream/GPU/RTL/quick없음(E31동일production근거).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_system_e45.out

### E46 A 한token 실행 DAG·DMA/coarse matrix ABI 초안 (2026-12-08)

- **목적**: operator shape/호출/공유cache/의존·값수명과DMA·matrixtile·완료/error계약을RTL검토가능한명세로연결한다.
- **구성 / 명령**: 기준4aa611b, profile/deepseek-execution-contract. 소유자go는명세·software검사기범위,신규RTL미착수. 고정sourcecache읽기/hash. context4096/4097/32768/1M,textB1/evenodd,직렬logicalSSA. matrix는M16/K512내부tile,CPU는operatorjob단위. Pythoncontrol model은copy/gather/fence만실행,MATRIX는unsupported거부.
- **결과 (측정값)**: evenDAG2939nodes,matrix18그룹1470jobs/2057376tiles,MAC16129982464/index/attention기존식일치. oddmatrix1467jobs/MAC16129785856. 대표nodes473·logicalresource487/contexts4 CSV·machineABI. 192Bdescriptor matrixpayload282240Btoken vspertile395016192B,64BCQpayload94080B. codec/address/stall/gather/fence/128credit/4KiBsplit/buserror/epoch·소스변이18/18·stale제거통과.
- **관찰**: HCpre는previousFFNpre/같은층attnpre를구분하고indexkey가latentRoPE전에소비되며currentcachepublish뒤attention이읽는다. source20candidate·6routed+1shared·짝홀append·M/Ntail·FP32partial최종cast만을명시했다. gather는3억8400만행규모합성table/64bitbyte주소검사포함. 예시주소는실제모델할당이아니다.
- **의견 / 해석 (확신도)**: hostpertile발행대신coarsejob내nestedloop를채택하는초안이적합하다. R0standalonefront-end/DMA·R1matrixbackend로검토범위를나누고수치/주소lowering/fusion gate뒤RTL범위를승인한다. A선택은유지하고F1/P0목표는권고로남긴다.
- **정정 · 한계**: fulltensor/numeric/runtime/RTL/합성/성능미검증. ABIgeometry와numericpolicy1은모든pairgolden보증아님. modelreset은가상cancel이며실busquiesce/drain·cache/tokencheckpoint복구아님. 완전한buffer배치·weightloader·vector/index/attn명령lowering및norm/RoPE/packfusion미완으로실traffic/command수변경가능. 512KiB가상datawindow는physicalmacro/ECC검증아님. CQmodel은latch이며realdriver/coherence미구현.
- **영향 · 후속**: V-DP17부분. 명세2종/codec/control+생산기/검사기/CSV4+ABIjson/hash/raw/검증표·엑셀·인계. GPU연기·신규RTL/P5/V-G6보류,새취득/설치/upstream/GPU/RTL/quick없음(E31동일production).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_execution_e46.out

### E47 R0 RTL 범위검토·legacy 재사용 근거 갱신 (2026-12-08)

- **목적**: 새RTL착수전에기존AXI/SRAM/test의재사용gap과첫standalone구현범위/인수기준을구체화한다.
- **구성 / 명령**: 기준2e38162, profile/deepseek-r0-scope. 소유자go로범위검토만. 기존source9개hash·textanchor12개대조. 기존read/write standalone Verilator unit을timestamp scratch/PID로그로독립실행. ccachereadonly로첫build실패후CCACHE_DISABLE=1로회피,source변경없음.
- **결과 (측정값)**: read MAXB16/WT3/CRED48/TD8 normal21+errorinject11=32seeds통과,write6seeds×200000cycles기본ordering/finalmemory통과. readRRESPerrorflag제거scratch복사와writeMUT_BUSY_NO_OUT의2semantic변이가expectedFAIL/exit1로검출. source9개전후hash동일. reuse12/moduleproposal10/acceptance26CSV·raw/hash보관. 새R0case26개는전부planned,실제실행아님.
- **관찰**: read32bit·RREADY1·CRED16Bline/TD8,writeCPU32store→singlebeat/BREADY1이라R0 64bitbyte/gather/CQ/epochtransport에drop-in불가. sramacceleratorwrite32·systemwriteAWLEN0도gap. legacyTD1은지원제약위반이라R0-Fsingle slot은별도validstate로설계해야한다. 기존writeTB는BRESP0이라Berror근거가아니다.
- **의견 / 해석 (확신도)**: R0-F를standalonefront-end/regionguard/transferplanner/retire-epoch/top으로먼저구현하도록권고. actualcopy/zero/index-read는mocktransportagent에두며데이터DMA완성으로보고하지않는다. R0-Tactualdatapath/AXI,R0-P128pipeline,R0-Iintegration,R1matrix는후속분리. 소유자채택후이범위로RTL시작한다.
- **정정 · 한계**: 정적textanchor는SV전체elaboration아님. legacydefaultunit통과는새R0ABI/64bit/realquiesce/128throughput검증아님. E46reset은abstractcancel이라hardwaredrainagent추가필요. unalignedphysicalover-read/AXInarrow/independentAW-W-B·coherence/timeoutdrain/회귀·합성은미검증. A512KiB·BW조건을R0-F가충족한것으로표시하지않는다.
- **영향 · 후속**: V-DP18부분. 구현scope/신호·module/인수기준/legacy근거·검증표·엑셀·인계제공. 새R0RTL·SoC/firmware수정/GPU/model/합성/보드/quick실행없음(E31동일production). A선택유지,F1/P0권고미승인,GPU/P5/V-G6보류. 다운로드/설치/유료없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_r0_scope_e47.out

### E48 독립 데이터 이동 제어부 RTL 구현 (2026-12-08)

- **목적**: E47에서 구체화한 command/address/gather/segment/CQ/quiesce 제어를 독립 RTL로 구현하고 software ABI 기준과 대조한다.
- **구성 / 명령**: 기준219d865, feature/deepseek-transfer-control. 사용자는 R0 설명 뒤 go로 R0-F 구현 승인. package/frontend/region guard/planner/retire epoch/top 6 RTL, C++ mock byte-operation backend. 8 regions, command1/transaction1/CQ1, 64bit 주소. 실제 AXI/SoC data path는 연결하지 않음. fresh scratch build/PID, CCACHE_DISABLE=1, 다운로드/설치/유료 없음.
- **결과 (측정값)**: ABI fixture185+직접 protocol6=191개×8 seeds(1528 case-runs) PASS. 요청 trace/64B CQ/mock memory digest 대조. strict lint(UNUSEDSIGNAL 제외), 별도 최대 epoch build의 wrap 거부 PASS. PAGE/INDEX/CQ/QUIESCE/ADDR32/BOUNDS RTL 변이6종 semantic FAIL/exit1 검출. source 전후 hash 동일. 제어 인수22항목 시험, actual data/AXI/128pipeline/SoC4항목 deferred. 별도 기존 production quick50/50 OK/exit0, committed cycle delta0.
- **관찰**: 4GiB 이상/큰 Engram row/끝주소2^64, tail/page/index-list fragment, gather duplicate/mask/마지막 invalid, extent/permission/alias/overflow, malformed backend 응답·성공 prefix, CQ/request stall·zero-latency response 유지, fence/tag/dependency/fault, active/CQ reset·ACK 지연을 확인했다. ACK 전 늦은 old-epoch write는 mock backend에서만 주입했고 buffer/epoch 재사용이 막힘을 확인했다.
- **의견 / 해석 (확신도)**: 데이터 이동 제어는 standalone에서 재현 가능하게 검증됐다. 다음은 실제 128bit DMA/AXI backend의 포트·좁은/비정렬 접근·응답/오류/drain 인수 범위를 먼저 고정한다. 한 slot 결과로 128-request 처리율이나 A의 BW/512KiB 실현을 외삽하지 않는다.
- **정정 · 한계**: 실제 DMA byte data/AXI AW-W-R-B·SRAM byte enable/물리 quiesce·coherence·SoC/MMIO/합성/120MHz/면적/전력/보드·모델/수치 backend 미검증. hard reset은 외부 bus isolation 전제. MATRIX는 payload 검사 전 UNSUPPORTED, malformed header tag는 raw snapshot tag(E46 decode 실패 tag0와 차이). epoch reset은 cache/token rollback이 아니다. C++ memory agent 결과는 실제 DMA datapath 증거가 아니다.
- **영향 · 후속**: V-DP19부분(독립 제어 RTL 검증, backend/integration 미완). A 선택 유지, F1/P0 권고 미승인. P5/V-G6·기존 production/firmware 변경 없음. 검증표/엑셀·raw·source/fixture/coverage hash·인계 동시 기록. 직접 main push/병합 없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_transfer_e48.out; deepseek_transfer_quick_e48.out

### E49 실제 AXI 전송부 포트·범위 및 byte/drain 명세 (2026-12-08)

- **목적**: E48 제어부가 내는 추상 copy/zero/index 요청을 실제 AXI로 옮길 첫 backend의 범위와 검증 기준을 구체화한다.
- **구성 / 명령**: 기준953e6fd, profile/deepseek-axi-backend-scope. 소유자 go는 직전 안내한 포트/규칙/검증 범위 작업으로 진행. PR44는 소유자가 main6537c64에 병합, 기준과 tree 동일. Arm IHI0022H/AMD PG267 규칙을 web으로 확인했으며 코드/데이터를 새로 받지 않음. Python byte/burst 계획기와 의무 ledger·독립 checker, 새 backend RTL 없음.
- **결과 (측정값)**: COPY 계획65536(16×16×256), COPY/ZERO/INDEX byte 조립7936, 경계512, invalid12, drain10/focused9, software source 변이10종 검출. source2/CSV3 hash 보존. ports58/인수25 모두 proposed/planned_RTL_not_run. mixed burst 최악 phase당9 transactions/22 beats; aligned COPY256은 read1/write1 transaction·각16 beats, all-single 대안은 각16 transactions.
- **관찰**: INDEX fragment는 1..64B로4의 배수 제한을 두면 page split과 충돌한다. narrow head/tail+정렬 body burst로 논리 범위 밖 over-read 없이 byte를 옮기는 계약이다. soft quiesce에도 이미 제시한 AXI VALID를 철회하지 않고 AW/W 어느 쪽이 먼저여도 전체 burst/B 의무를 이행해야 한다. framing/ID fault나 timeout으로 drain을 추정하지 않는다.
- **의견 / 해석 (확신도)**: 단일 service/단일 AXI burst·256B staging·serial read/write backend와 E48 wrapper를 다음 독립 RTL 범위로 권고한다. actual SRAM은 native port이므로 첫 시험은 AXI memory-model의 source/destination으로 한정하고 물리 bridge/SoC/128pipeline은 후속으로 둔다.
- **정정 · 한계**: software ledger는 channel 명세일 뿐 AXI cycle simulator/RTL/formal/물리 drain 증거가 아니다. backend RTL/합성/성능/보드/SoC·controller narrow/주소폭/isolation 지원은 미확인. 최초 overfetch 변이가 비진행을 일으켜 중단했고 progress assertion·60초 wall timeout 추가 후 전체 재실행했다. timeout은 mutation 성공으로 세지 않는다. 실제 bus isolation은 외부 장치의 보증이 필요하다.
- **영향 · 후속**: V-DP20부분. 범위 문서/포트58/계획·검사기/예제CSV/인수25/hash/raw·검증표/엑셀·인계. E48 RTL/기존 production/firmware는 동일하며 quick 재실행 없음(E48 50/50 OK 유지). A/F1/P0 상태 유지, P5/V-G6·R0-P/I·수치 backend 보류. 신규 RTL 착수 전 구체 범위 제공, 새 설치/유료 없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_axi_backend_e49.out

### E50 독립 AXI 전송부 RTL·frontend 연결 검증 (2026-12-08)

- **목적**: E49 범위의 실제 byte 이동·AXI handshake/오류/quiesce를 RTL로 구현하고 E48 명령/CQ까지 연결해 검사한다.
- **구성 / 명령**: 기준3e868d1, feature/deepseek-axi-transport. 소유자 go로 standalone backend6+wrapper1·AXI시험기 승인, 작업 중 go는 계속 진행. PR45 소유자 main536e095 병합·기준과tree동일 확인. 64bit 주소/128bit AXI/ID0/256B generic register staging/한service·한burst·serialread/write. C++는 AXI subordinate와 독립 monitor, 실제 copy는 RTL. fresh timestamp scratch/PID/source hash·wall timeout, CCACHE_DISABLE=1.
- **결과 (측정값)**: backend oracle71196+직접21=71217 cases(seed1),subset3154+직접21=3175×3seed,합80742 case-runs PASS. joint179+직접6=185×4seed=740 PASS. strictlint(UNUSEDSIGNAL 제외),RTL 변이9종 semantic failure/exit1·정확한 실패사유 검출. source21/fixture3/coverage hash·raw 보존. 별도 기존 production quick50/50 OK·exit0·committed cycle delta0도 통과(새 wrapper 미연결).
- **관찰**: COPY16×16×길이256 전수, ZERO/INDEX lane·길이 전수와 큰주소/끝주소2^64/page끝, 정확한 Rlane/WSTRB/메모리guard를 대조했다. R/B 오류·AWfirst/Wfirst·stall·부분write·reset중현재burst·영구stall·wrongID/RLAST/unsolicited/조기B를 검사했다. idle quiesce/ACK held와 예상 밖 응답의 동시도착에서 ACK 선행 버그를 추가시험으로 재현했고 현재R/BVALID까지 ACK에 반영하여 수정했다.
- **의견 / 해석 (확신도)**: 추상 byte-operation 경계를 실제 RTL AXI memory-model 전송으로 옮겼다. 다음은 platform의64bit window mapping/native SRAM bridge·port/controller narrow/clock/reset/isolation 지원 점검으로 연결 범위를 정한다. 단일 service prototype에서 A BW·512KiB·128pipeline 성능을 추정하지 않는다.
- **정정 · 한계**: 기존 production SoC/DDRC/SRAM/CPU/MMIO·보드·합성/120MHz/면적/전력·128outstanding·수치 연산은 미검증. bus_isolated는 외부 장치의 보증을 시험 agent로 가정한 입력이며 실제 격리 장치가 아니다. watchdog는 미구현, timeout은 drain으로 세지 않음. joint는 E48 185개 중 abstract response tag/epoch/bytes 직접 변조6개를 제외한179개, 실제 AXI ID/framing은 별도시험. pre-fix ACK regression은 실패를 보존했고 현재 RTL은 통과한다.
- **영향 · 후속**: V-DP21부분. RTL7(backend6+wrapper1)+tb4/fixture생산·metadata/인수표/설계·raw3종·검증표/엑셀·인계. A선택/F1·P0권고 상태유지. 기존 frontend/production/firmware/DM·합성script 불변. P5/V-G6·SoC연결·128pipeline·수치backend 미착수, 신규취득/설치/유료 없음. 직접 main push/병합 없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_axi_transport_e50.out; deepseek_axi_transport_race_e50.out; deepseek_axi_transport_quick_e50.out

### E51 ZCU104 실제 PS DDR 연결 준비 steps1–4 (2026-12-09)

- **목적**: 기존 DDR master를 실제 PS HP0에 연결할 보드 wrapper/BD와 DM reset·buffer 수명·PYNQ runner를 준비한다.
- **구성 / 명령**: 기준98b504c, feature/zcu104-ddr-board-prep. 소유자 go1~4+계속go. acc/tb_ddr_board/run.sh/run_model.sh, host unittest/mutations, Vivado2026.1 validate_bd_design. 신규 취득/설치 없음.
- **결과 (측정값)**: focused414 checks PASS/2626 cycles; pin TAP ID0xdb3·DMI ndmreset·AR/AW/W/B/R STOP drain/거부·CPU DDR/SRAM/DONE. RTL 변이2종 functional FAIL 검출. host9 PASS/semantic 변이5 검출·fake API runner SIGTERM cleanup 및 handler 제거 변이 검출. DM board P2 ctx1/128/512 logits equal/KV0/10 bad, run213721/273621/450174, AXI writes80각각/bad0. 실제 Vivado BD validation/wrapper 생성 PASS·reset_high0/clock120000000/HP0width128.
- **관찰**: PS PL0 requested120MHz가 실제115.384613MHz여서 PS100MHz+board Clock Wizard120MHz로 수정. reset read-only property 직접 쓰기 제거 후 전파된 active-low 검사. 최초 quick은 ccache read-only로 DDR build exit2; CCACHE_DISABLE=1로 전체 재시도하여50/50 OK·exit0·보고된cycle delta0.
- **의견 / 해석 (확신도)**: 실제 PS DDR에 필요한 설계/호스트 연결 준비의 simulation·BD 근거다. 기존 DDR sim/OOC가 실제 보드 연결을 뜻하지 않는 구분을 유지한다.
- **정정 · 한계**: 합성/배치배선/bitstream/120MHz closure/물리 DDR/PYNQ/cache/CMA/GPIO·OpenOCD 미검증. 구 OOC+0.442ns는 DM없는 옛 top. 단일ID 정상AXI 응답 가정; 외부isolation/watchdog·SIGKILL 소유권 보호 없음. Vivado JTAG association/endpoint 수동 설정/EMIO pin override 경고 남음. HP0 USER는1bit0 명시 후 폭 경고 해소.
- **영향 · 후속**: V-B6부분. 새 DDR board top·lifecycle guard·별도 board BD/XDC·runner/IDCODE helper/시험/문서. 기존 DDR top·firmware 기본동작 유지, DM SRAM params와 read busy export는 opt-in/default 보존. P5/V-G6/DeepSeek 전송 RTL SoC 통합 미착수. 다음은 별도 합성/timing·보드 단계.
- **원본 데이터 (docs/experiments/raw/)**: zcu104_ddr_board_e51.out; zcu104_ddr_board_quick_e51.out

### E52 DeepSeek 수치 계약·raw 누적 폭·민감도 Profile (2026-12-09)

- **목적**: 사용자 합성 보류/Profile 우선 지시에 따라 연산 HW 전에 고정할 수치 경계와 backend 대조 gate를 명확히 한다.
- **구성 / 명령**: 기준main89fe4a1(E50), profile/deepseek-numeric-analysis. DDR 준비 PR47과 독립. 승인 source7 cache 정적/hash/AST, 기존 E40 C O0/O2와 독립 Fraction/Python 사용. upstream/GPU/설치/다운로드/합성/신규RTL 없음.
- **결과 (측정값)**: source AST11·finite product68580쌍/빌드·bound4·반례5 확인. FP8×FP4 K32 raw exact signed28bit, FP8×FP8 K32 exact42bit(K128 30/44). C serial/tree BF16 3a80/0000; scale overflow7f80/44c0; scaled contribution FTZ0002/0000; online64→32 40b8/40b7; rounded denominator40b1/40b0. semantic7/source계약6 총13변이 검출.
- **관찰**: 유한 raw product는 FP32 exact여도 합산 tree와scale 중간 예외는 BF16 출력을 바꾼다. denominator는 FP32 probability 합이며 AV만BF16cast다. 16heads/dim512/65행 구조 fixture2개는 전체 C와 단일성분 Python 최종출력 일치.
- **의견 / 해석 (확신도)**: K512 staging과K32 수치 단위 분리,640행은64행10단계 경계보존 검토. arithmetic·메모리 요구를 연결하는 추가근거이며 exact accumulator 채택은 아니다. 다음은C에없는FP8×FP8 block32 계약과 실제backend 대조 범위 보완.
- **정정 · 한계**: synthetic 반례이며 실제모델 빈도/정확도나GPU동작은 미확인. AST는 generated instruction tree/FTZ/FMA/exp를 증명하지 않는다. exact 폭은scale·cross-block·physical macro/면적/전력 제외. R02미완료·A/512KiB/목표가정 유지. GPU대조/새취득/설치/유료/RTL/합성없음.
- **영향 · 후속**: V-DP22부분. 분석/검사기2,CSV2/casesJSON/runJSON,수치계약문서·요구사항/후보참조·검증표/엑셀·raw·인계 갱신. 기존C/production/firmware불변;quick재실행없음(E50기준50/50). P5/V-G6미착수. DDR합성은나중에 하기로변경.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_numeric_gates_e52.out

### E53 RTX3060 BF16 attention 설치 전 적합성·원격 GPU 대조 절차 (2026-12-09)

- **목적**: 사용자가 승인한 설치 전 점검으로 BF16 명령 지원과 원본 kernel 자원 적합성을 구분하고 FP8 원본대조의 실행 조건을 설명한다.
- **구성 / 명령**: main9f0da71(PR48 소유자병합) 기준 profile/deepseek-gpu-feasibility. 승인 source7 읽기/hash/AST, 기존libcuda.so.1 driver attributes조회. torch/TileLang/nvcc설치·원본import·GPUcompile/run·원격전송·유료없음.
- **결과 (측정값)**: RTX3060 SM86·shared기본49152/optin101376/SM전체102400B·threads1024·register/block65536실측. sourceblock64/dim512/h16·64/KV1·2사본 조건별 선언98/162/200/264KiB,출력reuse가정82/146/136/200KiB. 경계검사·계산fault5/source계약3 총8변이 검출. torch/TileLang없음·PATHnvcc없음.
- **관찰**: h16 singleKV선언은99KiB안에1KiB여유지만doubleKV는초과, h64는낙관outputreuse도초과. num_stages2는실제buffer복제2의compile증거가아니다. SM86 BF16 MMA지원이원본attention 실행을보증하지않음.
- **의견 / 해석 (확신도)**: RTX3060 원본BF16attention 성공을전제로큰의존성을설치하는것은보류권고. 호환GPU에서는장치/툴체인고정→각cast/GEMM/attention최소compile/runtime→동일byte입력비교→차이분류. 현37-case corpus에는FP8×FP8/E52반례가없어추가필요.
- **정정 · 한계**: 공유메모리는선언량/가정계산이며compiled resource가아님. padding/barrier/register pressure/spill·liveness·실제KV복제·dynamicsharedoptin미검증. GPUcontext생성/메모리할당/커널실행없음. 원격endpoint/환경미제공,사용료승인없음. R02미완료·합성보류유지.
- **영향 · 후속**: V-DP23부분. probe/정적분석/검사기2·feasibilityJSON·설명/실행절차문서·기존backend참조·raw·검증표/엑셀·인계. 기존source/C/backendadapter/RTL/firmware불변;quick재실행없음(E51 50/50).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_bf16_preflight_e53.out

### E54 Qwen3.8-2.4T-A95B 정적(이론) 프로파일·Stories260K held-out 보정 (2026-12-09)

- **목적**: 소유자 지시서에 따라 DeepSeek와 별도로 연산 인벤토리, 32/64타일 이론 속도, 보정 가능성(held-out)을 계산한다.
- **구성 / 명령**: main cba3718 기준 profile/qwen38-static. 전사 config.json·인용 total_size 입력, 새 다운로드/실모델/RTL/합성/GPU 없음. 3단 절차는 결과 계산 전 docs/QWEN38_CALIBRATION_PREREG.md에 커밋(1c6928e).
- **결과 (측정값)**: 파라미터 합 2,446,182,725,504=total_size/2 차이0, 활성93.25B/token, op43행. 32T/4bit/3p 26.8/20.5/19.2 tok/s(eff100/75/70), 2p 18.3/13.9/13.0; reference_calc와 비트일치, MC는 정확해와1%이내. held-out: ctx128 213,431 vs 502,958(-57.6%), ctx512 300,769 vs 1,474,429(-79.6%) 불합격. mutation 27/27 검출(14+9+4).
- **관찰**: 불일치 증가분의 87%가 softmax, 8% AV, 5% QK(연산). 가중치 단계는 모든 ctx에서 95,879이고 DDR 없이 78,036 — lane 한계 지배라 DDR 효율을 측정하지 못한다. 이전 dim 288은 오류, 헤더는 dim64/hidden172/5층/8·4head/vocab512.
- **의견 / 해석 (확신도)**: Qwen 결과는 미보정 유지. 식의 연산한계없음 가정이 가장 큰 숨은 위험이며 attention/GDN 연산 항 검토와 DDR 배율만 보는 새 사전등록 시험을 owner가 결정할 것. 합격선은 변경하지 않음.
- **정정 · 한계**: config는 HF 원본이 아닌 전사본, total_size는 인용값이라 오라클 일치는 원본 검증이 아님. MTP fc/norm은 총량 정수일치(2H^2+3H)로만 뒷받침, 텐서명 미검증. 균일라우팅·t_rs=1us·직렬합산·이상적 shard·DDR5 70% 효율·MTP 배수는 가정. 가중치 포트3 vs ring 충돌·GDN/KV head shard 미해결.
- **영향 · 후속**: V-DP24부분. prof/qwen38_* 9개+check 3개, 사전등록/결과 문서, 검증표/엑셀/실험로그/raw/인계 갱신. 기존 production/RTL/firmware 불변; reproduce quick 결과는 인계 문서 기재.
- **원본 데이터 (docs/experiments/raw/)**: qwen38_profile_e54.out

### E55 Qwen3.8 연산·장문맥 항 검토와 Stories260K ctx 선형성 진단 (2026-12-09)

- **목적**: E54 held-out 불합격 후 owner 승인으로 Qwen 식의 연산한계없음 가정을 점검한다.
- **구성 / 명령**: E54와 같은 브랜치·입력. 사후(비블라인드) 진단: stage별 a+b(ctx-1) ctx1·128 맞춤→ctx512 예측. Qwen은 KV/attention MAC/exp/GDN 상태를 ctx 8K~262K, KV 1·2B로 계산. 새 실행/다운로드 없음.
- **결과 (측정값)**: Stories260K: ctx 증가는 stage별 선형(총 -0.6%, softmax -0.8%, AV -0.8%, QK +1.0%), softmax 약2,187 cycle/위치. Qwen 32T/3p/70%: 262K에서 이상적 shard 18.0 tok/s, KV를 4타일에만 둔 최악 12.7(2B면 9.5); 필요 MAC률 타일당 58(8K)~162 GMAC/s(262K). mutation 4/4 검출. [후속 Part C, v1 확정 구성 ctx32K·head분할] 병목타일 연산 10.81 GMAC/token/tile(expert 8.63+non-expert 1.42+attn 0.77): 겹치면 25.1(eff100)/18.0(eff70) tok/s, 완전직렬 336→13.9·500→16.3(eff100). mutation 6/6. 확정 사양 512 MAC×1GHz(삼성8nm): 연산21.1ms, 겹침 25.1/18.0, 직렬 16.4/13.0 tok/s(eff100/70).
- **관찰**: 연산 항은 위치당 비용으로 모델링 가능하나 이 구현 값은 Qwen 타일에 이전되지 않는다. 장문맥 속도는 KV shard 방식(KV head 4개)에 가장 민감하다.
- **의견 / 해석 (확신도)**: owner 확정: v1 32K·head 분할·8타일 ring 연속 배치·MAC 최소336/목표약500 GMAC/s. 가중치 스트림과 연산의 겹침이 필수 설계 요건. 대화 중 낸 평균부하 기준 직렬 손실(-15%/-10%)은 병목타일 기준(-45%/-35%)으로 정정.
- **정정 · 한계**: 사후 진단이며 사전등록 시험이 아님(E54 사전등록도 실측 표를 읽은 뒤 작성됨을 정정). KV 원소 크기·shard·타일 MAC 처리율 미검증/가정. 이론 계산이며 측정 아님.
- **영향 · 후속**: V-DP24 보강. prof/qwen38_compute_term.py, 문서 섹션, 검증표/엑셀/raw. 기존 production 불변; quick 재실행 없음(E54 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_compute_term_e55.out

### E56 FP8×FP8 C 후보·P0 대표 행렬 타일 mapping·범위표 이미지 (2026-12-09)

- **목적**: 소유자go로 FP8×FP8기준을보완하고 P0첫workload4K/B1/1tps를선택해 A안output16/K512의구체load/compute/store·bank/port를검토한다. 작업중Profile전체범위표이미지요청과go도반영.
- **구성 / 명령**: main9f0da71 기준 profile/deepseek-p0-matrix-mapping. 기존source7 audit/AST, E40본문불변의별도C확장·Fraction binary32 RNE·C O0/O2·byte software memory. GPU/RTL/합성/설치/취득/유료없음. 범위표는built-in image_gen.
- **결과 (측정값)**: dot12사례 K32별FP32state와최종BF16·O0/O2 일치(Inf부호/NaN분류,NaNpayload미지정). invalid8/canary. matrix16×512/8×640/3×1280 세경우전체K독립기준일치. C변이3/mapping변이5 총8검출. 대표8192MAC/load8736/store32/pack추가16384B;32KiB arena payload17024/span20480B. 가정직렬schedule8018/9743/16596 logicalcycles.
- **관찰**: row-major weight16개는512B간격이라단일128bitread로16lane공급불가. 4×32bit bank의K-major 배치를제안하고 raw8KiB+banked8KiB 동시보관/pack read+write 비용을명시. K512 checkpoint는FP32, job끝만BF16. fullK scale stride와M32그룹·Ktail 경계검증.
- **의견 / 해석 (확신도)**: 12-10 PR50 충돌 정리: 종전 E54/V-DP24를 E56/V-DP25로 변경, main 기록 보존. C O0/O2 수치12·행렬3·변이8 재실행 통과. 기존 production quick50/50 OK·exit0·reported cycle delta0도 재확인. source 임시 cache 소실로 hash/AST 재대조 미실행(재다운로드 승인 대기); 기존 감사 hash 보존. Profile에서구현가능한dataflow검토로한단계전진. P0는첫mapping검토기준이며최종제품목표/달성속도아님. A전체phase/lifetime에pack staging과port비용을대입하고FP4/BF16/FP32대표shape로확장하는것을다음권고.
- **정정 · 한계**: CPU순차K32후보이며GPU tree/FMA/FTZ·원본runtime/모델정확도미검증. 32KiB micro-arena는A전체512KiB물리mapping아님. 실제macro/ECC/port/timing/bridge/CQ/SoC·rate미검증. cycles는16lane/MACII4/FPlat4/DMA16B/startup24 가정이며RTL timing측정아님.
- **영향 · 후속**: V-DP25부분. C/분석/검사기3·numeric/slotsCSV·matrixcases/runJSON, mapping문서/요구사항·P0선택·검증표/엑셀·raw·인계·전체범위PNG/prompt. 기존E40/C/GPUadapter/RTL/firmware불변·quick재실행없음(E51 50/50). GPU/합성/P5/V-G6/신규연산RTL보류유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_p0_mapping_e56.out; deepseek_p0_quick_e56.out

### E57 Qwen3.8 전사 config·연산표를 원본 config/index/shard 헤더와 대조 (2026-12-10)

- **목적**: E54의 오라클 일치가 전사본과 인용값끼리의 일치였으므로(원본 미대조) 원본 파일로 닫는다.
- **구성 / 명령**: owner 승인(2026-12-10)으로 HF 원본 config.json(3,951 B)과 model.safetensors.index.json(137,777 B)을 repo 밖 빈 폴더에 받고, shard 6개의 헤더만 HTTP Range로 읽음(8바이트 길이+JSON, 합계 약 23 KB). 가중치 본체 없음. prof/check_qwen38_original.py O1-O6 + mutation 9.
- **결과 (측정값)**: config 21개 키 불일치 0. layer_types=4층마다 full(23)/linear(69), 92층 모두 텐서 계열 일치. index 텐서 1,609개·shard 213개가 config에서 독립 유도한 이름집합과 같고 total_size 4,892,365,451,008이 인용값과 같음. 유도 shape 합 2,446,182,725,504 param x2 B = total_size 정확히 일치. 헤더 194개 텐서가 전부 BF16이고 유도 shape와 일치, 연산표와 106건 대조 일치. MTP 텐서명 확정(mtp.fc [8192,16384]=2H->H, norm 3개, full attention+MoE 1층). mutation 9/9 검출.
- **관찰**: expert 가중치는 층마다 융합 텐서 2개(gate_up_proj [512,4096,8192], down_proj)로 저장되며 expert 단위 배치는 expert 축 분할이 필요하다. 체크포인트 dtype은 BF16(4-bit/FP8은 변환 가정). 연산표 구조(gate 포함 q_proj, in_proj_a/b, shared_expert_gate)가 원본 이름과 일치한다.
- **의견 / 해석 (확신도)**: E54 인벤토리를 "전사본 기준"에서 "원본 config/index/헤더 일치"로 올린다. 헤더를 읽은 shard 6개 밖의 텐서 shape는 총합 일치로만 뒷받침된다(전수 아님). 속도 숫자의 미보정 상태는 이 결과로 바뀌지 않는다.
- **정정 · 한계**: shard 213개 중 6개 헤더만 읽음(down_proj 개별 shape 직접 미관측). 원본 파일은 repo에 저장하지 않고 sha256 앞 16자리만 raw에 기록. HF 응답이 원본과 같다는 것은 HTTP 응답에 의존. 모델링 코드(transformers) 대조는 미수행.
- **영향 · 후속**: V-DP26. prof/check_qwen38_original.py, prof/qwen38_config.json 출처 표기, 검증표/엑셀/raw. 기존 production·모델·속도 계산 불변; quick 재실행 없음(E51 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_original_e57.out

### E58 DeepSeek 행렬 형식·bank port·phase mapping 확장 (2026-12-10)

- **목적**: PR50 소유자 병합 후 go에 따라 FP8×FP4/BF16/FP32와 주요shape packing·port비용을 A의 phase/lifetime에 반영한다.
- **구성 / 명령**: mainec26bd0, profile/deepseek-matrix-format-mapping. 기존 E29 18행·E43 923event·E56 후보 재사용. 새 standalone C/byte model·Fraction binary32 RNE·C O0/O2. 원본source cache없어 hash/AST 재감사없음. 설치/다운로드/GPU/합성/신규RTL 없음.
- **결과 (측정값)**: formats5·matrix15/row30 O0/O2·독립기준 일치,invalid/canary10. byte좌표/DMA256B·양쪽4KiB/18shape·3692event 검사, C변이3+모델변이8 총11검출. FP4/FP8/BF16/FP32/router span13216/17120/33888/67712/34944B; 4×32bit bank 공급1/1/2/4/2issue.
- **관찰**: 18행 matrix부분 load17007353856/store10046464B,packing local35269902336B/token 계산. FP4 scale행별K32와FP8 scale32행공유 구분; router BF16저장/FP32입력·연산. FP4 exact FP8 decode bank, FP32 partial K512보존. A g8append324864/repack322944B,g16append407104/repack372224B; 기존offset추가34880B.
- **의견 / 해석 (확신도)**: 선택버퍼는512KiB내지만32KiB 공통arena·전형식16lane동일처리율은 불가. runtime row-major pack비용이커서 다음은외부K-major 사전배치/scaleownership/R0 COPY순서를검토한다. 외부load는기존coldweight포함,localpack을DDR에더하지않음.
- **정정 · 한계**: finite synthetic·scalar CPU 후보로GPU tree/FMA/FTZ·원본runtime/모델품질·실제bank/port/timing/SoC/전체tps·전력 미검증. phase overlay는 coarse/직렬·논리pool,전체chip peak아님. zero-fill/checkpoint/compute read·quantization·attention/KV/lookup은pack열과분리/미포함. 사전배치구현미착수.
- **영향 · 후속**: V-DP27부분. C/모델/검사기3,CSV5/JSON1·형식mapping문서·raw·인계·검증표/엑셀. 기존production/firmware/RTL불변,E56 quick50/50 OK·exit0·delta0근거유지/이번재실행없음. 신규RTL/GPU/P5/V-G6보류.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_matrix_formats_e58.out

### E59 Qwen3.8 타일 모델의 세 가정 민감도: 라우팅 편향, 가중치 포트 대 ring 링크, MTP 실효 배수 (2026-12-10)

- **목적**: owner 승인(2026-12-10)으로, 균일 라우팅·포트 3 대 ring 충돌·MTP 1.5~1.8배 가정이 속도 숫자를 얼마나 흔드는지 계산한다(새 다운로드 없음).
- **구성 / 명령**: prof/qwen38_sensitivity.py(기존 tile_model·compute_term 재사용). A: Zipf s=0/0.5/1/1.5, 32T·4-bit·3포트, 배치 3종(clustered/random 16순열 평균·최악/balanced). B: 4포트 안의 5개 구성, t_rs 0.5~4us, 손익분기 닫힌식. C: 512 GMAC/s·ctx 32K, n토큰 검증(메모리=expert 합집합, 연산=토큰x expert 쌍), 연쇄 수락 p. mutation 6.
- **결과 (측정값)**: A: s=1.0에서 clustered 4.28(10.0/14.1 tok/s), random 평균 1.85(19.3/26.9)·16순열 최악 2.01(18.2/25.4), balanced 1.69(20.5/28.6); s=1.5 최악 2.14, balanced 1.44. B(t_rs 1us, eff70/100): 2+2링크 13.0/18.3, 3+2링크 19.2/26.8, 3+1링크 단방향 최악(62hop) 16.5/21.8·최선(32hop) 18.2/24.8, 2포트 1.5배속+2링크=3+2링크; 3+1링크가 2+2링크를 이기는 조건 t_rs<2.90/2.03us. C: tau=2.3(n=3 p=0.74, n=4 p=0.64)에서 독립 라우팅 x1.52/x1.34(eff100), 완전 상관 x1.35/x1.02; eff70은 x1.51/x1.33와 x1.89/x1.42; p=0.8에서 독립 n=3 x1.62·n=4 x1.72. n=2는 tau<=2라 2.3 불가. mutation 6/6 검출.
- **관찰**: 라우팅 편향의 위험은 expert id와 인기도의 배치 상관에 있다: 임의 배치 평균은 둔감하나(1.82~1.85) 한 번의 불운한 배치는 최악 2.14까지 나빠지고, 인기도를 알면 balanced 배치가 균일 가정보다 낫다. MTP는 512 GMAC/s에서 n>=3부터 연산 한계가 되어(cmp 43~85 ms) 배수가 tau보다 크게 낮다. 4포트 한도에서는 가중치 포트 3 + 링크 1(단방향 ring)이 2+2보다 빠르나 단방향 ring 지연이 손익분기(2~2.9us) 안이어야 한다.
- **의견 / 해석 (확신도)**: MTP 1.5~1.8배 가정은 하한 쪽(독립 라우팅 tau=2.3에서 1.3~1.5)이 더 현실적이다. 구성 선택은 hop 지연 측정 전에는 3+1링크(단방향)를 후보로 올리되 2+2링크를 fallback으로 둔다. expert 인기도를 측정해 balanced 배치를 만드는 profiler는 별도 과제로 제안한다.
- **정정 · 한계**: 이론 모델이며 측정 아님. Zipf 형태·층별 동일 인기도·배치 가능성, n토큰의 상관 정도(독립/완전 상관 두 극단), 1 MTP 층의 연쇄 재사용, GDN 상태 rollback 비용 미반영, t_rs 단일값, 단방향 ring 62hop 최악 규약은 가정. 완전 상관이 배수의 상한이 아니다(연산 한계로 오히려 낮음). [정정 2026-12-10, E62] B의 3+1링크 단방향 hop 수가 phase당 62로 입력되었다(62는 층당 값, phase당은 31). 정정 후 3+1링크 단방향 최악은 18.2/24.9 tok/s(eff70/100), 3+1이 2+2를 이기는 조건은 t_rs<8.9/6.2us이며 위 2.0~2.9us와 최선 32hop 사례는 폐기. A·C 결과는 영향 없음.
- **영향 · 후속**: V-DP28. prof/qwen38_sensitivity.py, 문서 섹션, 검증표/엑셀/raw. 기존 production·모델 불변; quick 재실행 없음(E51 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_sensitivity_e59.out

### E67 Qwen3.8 거의 0인(dead) gate/up 중간 채널의 모델 전체 표집: 층 20 x expert 4 (2026-12-10)

- **목적**: E66에서 gate/up/down이 같은 중간 채널에서 함께 비는 구조가 보였다. 모델 전체에서 얼마나 흔한지, 그리고 DDR에서 읽는 expert 가중치 바이트를 줄일 여지가 있는지 규모를 잰다.
- **구성 / 명령**: owner 승인 표집 다운로드(승인 약 160 MB, 실제 167,772,160 B): 층 20개(0..91 균등) x 무작위(seed 1) expert 4개의 gate_up_proj에서 연속 8채널 묶음 8개를 gate 절반과 up 절반(행 j, 2048+j)에서 HTTP Range로 읽고 행 최댓값만 남기고 바이트는 버림(prof/fetch_qwen38_rowmax.py). prof/qwen38_dead_channel_stats.py: 채널은 gate행·up행 최댓값이 모두 1e-6 미만이면 dead. 표집 오프셋은 완전 다운로드한 layer 45 expert 256과 128행 비교(불일치 0, 변조 시 검출). mutation 2.
- **결과 (측정값)**: 80 expert, 채널 5120개: dead 비율 평균 27.9%(expert 기준 표준오차 3.7%, sd 32.8%), expert별 분포는 양극화: 정확히 0%가 22개, 5% 미만 12, 5~25% 14, 25~50% 11, 50~75% 12, 75% 이상 9. 표본 채널이 전부 dead인 expert 2개(layer 81 expert 506, layer 91 expert 71), 50~100% 19개. 층별 평균 0~70%(layer 0 70%, layer 67 0%), 깊이 3등분 29.8/21.8/32.7%. gate와 up이 어긋난 채널은 5120개 중 3개. 임계값 1e-8~1e-3에서 평균 26.5~29.0%. mutation 2/2 검출.
- **관찰**: 거의 0인 중간 채널은 특정 층의 현상이 아니라 모델 전반의 현상이며 expert 단위로 매우 다르다(어떤 expert는 거의 전부, 어떤 expert는 전혀 없음). gate와 up은 거의 항상 같은 채널에서 함께 비어 있다(0.06% 불일치). 전부 비어 있는 expert도 있다.
- **의견 / 해석 (확신도)**: dead 채널을 건너뛰도록 DDR에 채널 압축 배치(인덱스 메타데이터 포함)를 하면 expert 가중치 읽기가 최대 약 28% 줄 수 있다(상한: down_proj 열도 같이 건너뛸 수 있다는 가정, 라우터 선택 확률 가중 없음). 디코드가 대역폭 지배라 설계에 큰 변수이지만 상한일 뿐이며 근거가 부족하므로 가정으로 취급하고 후속 확인을 제안한다: (1) 표집한 채널의 down_proj 열 확인, (2) 라우터가 dead expert를 얼마나 선택하는지(실제 활성 분포 필요), (3) 출력 영향(값이 정확히 0이 아님).
- **정정 · 한계**: expert 80개의 층화 무작위 표집이며 expert당 채널 64개(8x8 묶음)뿐이라 expert별 비율의 표집 오차가 있다(약 +-6%p). 평균의 표준오차는 expert를 독립으로 본 값. 연속 8채널 묶음은 E66의 3개 expert에서 채널이 흩어져 있음(자기상관 약 0)을 근거로 근사 독립으로 봄. down_proj는 표집하지 않음. 임계값 1e-6은 임의 선택(민감도 26.5~29.0%). dead 채널의 원인(pruning, 학습 결과, 저장 방식) 미확인. 가중치 접근 revision을 응답 헤더에서 얻지 못함(HF main 2026-12-10). 라우팅 확률 가중이 없어 실제 토큰당 절감과 다르다. 실제 다운로드는 승인 약 160 MB보다 5% 큰 167.8 MB.
- **영향 · 후속**: V-DP35. prof/fetch_qwen38_rowmax.py, prof/qwen38_dead_channel_stats.py, 행 최댓값 JSON 2개(숫자만), 문서, 검증표/엑셀/raw. production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_dead_channel_e67.out

### E66 Qwen3.8 4-bit 가중치 형식 비교를 깊은 층(layer 45, 91)에서 반복, 거의 0인 gate/up 채널의 구조 확인 (2026-12-10)

- **목적**: E64가 layer 0(expert 3개)뿐이고 gate_up 행의 59~73%가 거의 0이라 대표성이 의심되었다. 깊은 층에서 E4M3 scale 결정이 유지되는지, 거의 0인 행이 층 특이적인지 확인한다.
- **구성 / 명령**: owner 승인 다운로드 301,989,888 B(저장소 밖): layer 45 expert 0·256, layer 91 expert 0의 gate_up_proj·down_proj BF16(Range). prof/qwen38_weight_format_real.py에 --spec 추가, 같은 형식 6종 비교와 channel_check(gate 절반/up 절반의 거의 0인 행 인덱스 일치, 해당 down_proj 열 크기). layer 0 재실행으로 E64 수치 재현 확인. mutation 4(기존).
- **결과 (측정값)**: 깊은 층 6텐서 평균 출력 상대 RMSE: FP4+E8M0 올림 0.1172(BF16 scale 대비 x1.18), E8M0 최근접 0.1228(x1.24), FP4+BF16 scale 0.0991, INT4+BF16 0.0956(x0.965), E8M0 16블록 0.1131(x1.14), FP4+E4M3 scale 0.0997(x1.007). layer 0(E64)은 x1.40/x1.03. 가중치 첨도 3.5~13.7(layer 0은 22~118). 거의 0인 gate_up 행(최댓값<1e-6): layer 45 e0 2310/4096, e256 526, layer 91 e0 340 (down은 0). gate 절반과 up 절반의 수가 같고(1155/1155, 263/263, 170/170) 인덱스 집합이 일치하며, 그 채널의 down_proj 열 최대값은 L45에서 1e-7 이하(살아 있는 채널 열 최소 1.7e-2 이상). layer 0 재실행은 E64와 동일(0.0840, x1.028). mutation 4/4 검출.
- **관찰**: E4M3 block scale 결정은 깊은 층에서도 유지된다(BF16 scale과 0.7% 차이, E8M0는 +18%). E8M0의 불리함은 가중치가 얼마나 두꺼운 꼬리인지에 따라 달라 layer 0(+40%)보다 작다. 거의 0인 행은 layer 0만의 현상이 아니며 gate/up/down이 같은 중간 채널에서 함께 비어 있는 구조적 패턴이다(비율은 expert마다 8~73%).
- **의견 / 해석 (확신도)**: E4M3 scale 채택 근거가 더 단단해졌다. 중간 채널이 구조적으로 비어 있다면 DDR에서 읽는 가중치 바이트를 줄일 여지가 있으나, 표본이 expert 6개뿐이고 값이 정확히 0이 아니라(최댓값 1e-9~1e-6) 이득을 말할 단계가 아니다. 층·expert를 넓게 표집(행 단위 Range 소량)해 비율 분포를 재는 후속 조사를 제안한다.
- **정정 · 한계**: 표본: layer 45(2개), layer 91(1개) expert 3개로 총 6텐서; layer 0 3개와 합쳐도 12텐서. 같은 expert 인덱스 0이 여러 층에 있으나 대표성은 미확인. 오차는 백색 가우시안 활성 기준 대용치이며 task 정확도 아님, RTN만 비교. 거의 0인 채널의 원인(pruning/학습 결과/저장 방식)은 미확인이며 정확히 0이 아니다(zero_frac 0.0000). 임계값 1e-6은 임의 선택이다. layer 0의 gate 절반 수와 up 절반 수가 일부 expert에서 1~2 차이났고, layer 0과 layer 91 expert 0은 살아 있는 채널의 down 열 최솟값(1e-6 안팎)이 죽은 채널과 구분되지 않아 경계가 모호하다(layer 45만 구분이 뚜렷).
- **영향 · 후속**: V-DP34. prof/qwen38_weight_format_real.py(--spec, channel_check 추가, 기존 결과 불변), 문서, 검증표/엑셀/raw. production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_weight_format_deep_e66.out

### E65 Qwen3.8 수치 기준 v0.2: E4M3 가중치 block scale + 텐서 FP32 scale 구현과 정수 상한 재검증, 실제 텐서 동적 범위 (2026-12-10)

- **목적**: owner 결정(2026-12-10: E4M3 scale 채택, 면적 부담 시 E8M0 복귀)에 따라 수치 기준에 E4M3 weight scale을 구현하고 블록 정수 dot이 int32 안에서 정확한지 재검증한다.
- **구성 / 명령**: prof/qwen38_numeric_ref.py v0.2: 블록 항=I x 가수(1..15) x 2^(...), 텐서 scale은 누적 후 1회 곱, scale code RNE 및 최소 subnormal 클램프. 독립 구현 X(표/Fraction), E64 벡터화 양자화기와 스칼라 정책 교차검증, 합성 입력과 실제 layer 0 expert 텐서 6개(E64 다운로드, 저장소 밖)로 실행. mutation 15(신규 4).
- **결과 (측정값)**: 정수 상한 32 x 229376 x 12 x 15 = 1,321,205,760 < 2^31 (산술 확인). R=X 일치(합성 6행, 실제 gate_up K=8192 3행·down K=2048 3행), 실제 행의 최대 블록 정수항 1.13e8/3.2e7, seq32와 정확합 BF16 동일. 스칼라 정책과 벡터화 양자화기의 복원값 일치. 실제 텐서 스캔: gate_up expert 3개 모두 행의 59~73%가 최댓값<1e-6(<1e-8은 42~70%), 클램프 블록 53~72%이나 에너지 비중 1e-11 이하; down은 해당 없음. mutation 15/15 검출.
- **관찰**: E4M3 scale+텐서 scale의 동적 범위는 텐서 최댓값 대비 약 2^20(최소 block scale 약 1e-8)이며, 이 범위 밖의 행은 사실상 0으로 처리되나 layer 0 gate_up에서는 그 에너지가 1e-11 이하라 정확도 영향이 없다. 정수 정확 계산은 가수 곱을 넣어도 유지된다(상한 대비 여유 1.6배). layer 0 gate_up expert는 대부분 행이 거의 0이어서 E64의 표본이 깊은 층을 대표하지 않을 수 있다.
- **의견 / 해석 (확신도)**: E4M3 scale 채택에 이 단계에서 반대 증거는 없다. 곱셈기 면적은 별도 검토가 필요하다. 거의 0인 행이 다른 층에도 흔한지(원인 미확인)는 깊은 층 표본으로 확인할 것을 제안한다.
- **정정 · 한계**: 정수 상한은 코드 조합의 해석적 최악값이고 실제 최대는 1.1e8로 훨씬 작다. 실제 텐서 확인은 layer 0 expert 0의 행 3+3개뿐이며 정확도 비교는 하지 않았다(단일 내적 오차는 부호 상쇄로 잡음이 커서 E64의 텐서 전체 통계에 맡김). 거의 0인 행의 원인(미학습/희소화/레이아웃)은 미확인. 합성 입력 부분은 E63과 같은 한계.
- **영향 · 후속**: V-DP33. prof/qwen38_numeric_ref.py, prof/qwen38_weight_format_real.py(옵션 하나 추가, 기존 결과 불변), 문서, 검증표/엑셀/raw. production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_numeric_ref_v02_e65.out

### E64 Qwen3.8 4-bit 가중치 형식 비교: 실제 expert 가중치 6개 텐서(layer 0)에서 FP4/INT4, E8M0/BF16/E4M3 scale (2026-12-10)

- **목적**: 합성 데이터에서 본 E8M0 scale 불리함이 실제 가중치에서도 나오는지 확인하고, 같은 저장량(4.25 bit/weight)에서 더 나은 scale 형식을 찾는다.
- **구성 / 명령**: owner 승인 다운로드: model-00001/00002 safetensors에서 layer 0 experts 0/256/511의 gate_up_proj([4096,8192])·down_proj([8192,2048]) BF16을 HTTP Range로 301,989,888 B(저장소 밖 폴더, 코드 미실행). prof/qwen38_weight_format_real.py(numpy)로 K방향 block 양자화->복원, 가중치 RMSE와 y=Wx(N(0,1) 활성 64개) 출력 RMSE. 형식 6종. 양자화기를 numeric_ref의 스칼라 인코더와 교차 검증. mutation 4.
- **결과 (측정값)**: 6개 텐서 평균 출력 상대 RMSE(bit/weight): FP4+E8M0 올림 32블록 0.1143(4.25), E8M0 최근접 0.1318(4.25), FP4+BF16 scale 0.0817(4.5), INT4+BF16 scale 0.0803(4.5), FP4+E8M0 16블록 0.1107(4.5), FP4+E4M3 scale+텐서 FP32 scale 0.0840(4.25). E8M0 올림은 BF16 scale 대비 x1.40(gate_up 약 x1.16, down x1.5~2.3), E4M3 scale은 x1.03. 가중치 첨도 22~118, amax/std 17~39. 양자화기 교차검증 통과, mutation 4/4 검출.
- **관찰**: 실제 가중치도 두꺼운 꼬리라 2의 거듭제곱 scale은 오차를 약 40% 키운다(합성 15~34%보다 큼). 같은 8비트 scale이라도 E4M3 scale은 BF16 scale 수준(+3%)이고 저장은 4.25 bit/weight로 BF16 scale(4.5)보다 5.6% 작다. INT4와 FP4는 BF16 scale에서 거의 같다(INT4 -2%). 블록 16은 E8M0의 이득이 3%뿐이다.
- **의견 / 해석 (확신도)**: v1 가중치 형식 후보를 FP4(E2M1)+E4M3 block32 scale+텐서 FP32 scale로 바꿀 것을 제안한다(E8M0 후보는 철회 권고). 활성 scale은 그대로 E8M0. block dot은 정수 곱 E4M3 가수(8~15)를 곱해도 int32 안(최대 1.3e9<2.1e9)이라 정확 계산이 유지된다(산술 확인, 구현 미검증).
- **정정 · 한계**: layer 0의 expert 3개(6텐서)뿐이다: 깊은 층·다른 expert·shared expert·attention 가중치는 미확인. 출력 오차는 백색 가우시안 활성 기준 대용치이며 task 정확도 아님. 양자화는 round-to-nearest만(GPTQ/AWQ 등 보정 미포함). INT4+BF16 scale이 FP4와 같다는 결과는 정수 곱셈 하드웨어 비용 비교를 포함하지 않는다. E4M3 scale의 실제 RTL 비용 미검토. 가중치 파일은 저장소에 없고 sha256 앞 16자리만 raw에 기록.
- **영향 · 후속**: V-DP32. prof/qwen38_weight_format_real.py, docs/QWEN38_NUMERIC_REFERENCE.md, 검증표/엑셀/raw. production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_weight_format_real_e64.out

### E63 Qwen3.8 수치 기준 v0.1: FP8xFP4 block32 GEMV, GDN delta rule 상태 형식, 라우터 동점 규칙, exp LUT (합성 데이터) (2026-12-10)

- **목적**: owner 승인(2026-12-10)으로 GPU·다운로드 없이 bit-exact 소프트웨어 수치 기준의 첫 판을 만들고, 정책(블록 누적 순서, GDN 상태 형식, 동점 규칙)이 오차에 미치는 영향을 잰다.
- **구성 / 명령**: prof/qwen38_numeric_ref.py(numpy, 합성 입력 seed 1). N1 E4M3 활성 x E2M1 가중치 block32 E8M0 scale 산술 구현 R과 표/Fraction 구현 X. N2 transformers torch_recurrent_gated_delta_rule 소스 읽기 기반 FP32 순차 기준 R과 float64 행렬형 X, T=256 dk=dv=128. N3 softmax·top-10·재정규화. N4 256항 exp LUT. N5 합성 가중치 형식 비교. mutation 11.
- **결과 (측정값)**: N1: R=X 일치(인코딩 996점, GEMV 4~6행), 블록 dot은 int32 안의 정수(최대 8.8e7). K=8192 24행에서 seq32와 정확합의 BF16 출력 동일, 반올림 전 최대 상대차 1.28e-7. N2 상태 형식별 최대 상대 출력 오차: FP32 3.7e-7, FP16 3.1e-4, BF16 3.4e-3. N3 동점은 낮은 인덱스 우선, 재정규화 합 1. N4 LUT 최대 상대 오차 1.0~3.3e-6, GDN decay 적용 시 1.9e-6, softmax top-10 동일. N5 합성 상대 RMSE 가우시안 FP4+E8M0 0.116/FP4+BF16 0.101/INT4 0.096, 두꺼운 꼬리 0.139/0.104/0.131. mutation 11/11 검출.
- **관찰**: GDN 상태를 BF16으로 저장하면 FP32보다 약 9000배 나쁘다(합성 입력): 579MB/seq 상태 축소는 FP16까지가 후보이며 정확도 비용이 있다. 블록 dot이 정수 정확이라 bit-exact 쟁점은 블록 누적 순서뿐이고, 하드웨어 트리 합이면 seq32와 비트 일치가 깨질 수 있다. E8M0 scale은 합성 입력에서 BF16 scale보다 오차를 15~34% 키웠다.
- **의견 / 해석 (확신도)**: 가중치 4-bit 형식·scale은 실제 expert 조각(별도 승인)으로 비교하기 전까지 확정하지 않는다. 블록 누적 순서와 GDN 상태 FP32를 v1 기준 정책으로 제안한다.
- **정정 · 한계**: 합성 데이터, 실제 모델 값·정확도 아님. GDN 헤드 1개·시드 1개. 정책 서술은 transformers main 소스 읽기이며 체크포인트와 다를 수 있다. MTP·RMSNorm·conv1d·chunk 형식·softplus/sigmoid/SiLU 하드웨어 후보 미포함. GPU/fla 커널과의 일치 미검증. 정확합 정책은 Fraction->fp64->fp32 이중 반올림.
- **영향 · 후속**: V-DP31. prof/qwen38_numeric_ref.py, docs/QWEN38_NUMERIC_REFERENCE.md, 검증표/엑셀/raw. production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_numeric_ref_e63.out

### E62 Qwen3.8 링크 payload 직렬화와 hot expert 복제 분석, E59 Part B hop 오류 정정 (2026-12-10)

- **목적**: GPU 없이 가능한 두 분석(owner 승인): 링크 payload 16KB 직렬화가 3+1 대 2+2 결정을 바꾸는지, 타일 DDR 여유로 인기 expert를 복제하면 라우팅 편향이 얼마나 회복되는지.
- **구성 / 명령**: prof/qwen38_link_repl.py(sensitivity 재사용). D: 전달 모델 lump/cut-through/store-and-forward, payload 16KB와 64KB(4토큰), 링크 56GB/s(포트와 동일 가정), t_hop 0.1~1us, 닫힌식 손익분기. E: DDR 64GB, 예약 4GB, 4-bit expert 25.17MB x 93층, 복제 r=0/2/4/8, Zipf 0.5/1/1.5, 배치 3종, 6000 trial. mutation 6 + sensitivity 재검증 6.
- **결과 (측정값)**: D: 직렬화 0.293us/hop. cut-through는 phase당 +0.29us뿐이라 tok/s -0.1~-0.3%; store-and-forward는 hop마다 부과되어 B(3+2) 26.8->26.2(t_hop 1us, eff100), 3+1 단방향 24.9->23.9. 손익분기 t_hop(3+1<=2+2): lump/cut 8.90/6.23us, saf 8.61/5.94us(eff70/100). E: 타일 가중치 39.00GB, 여유 21.00GB, r_max=8 복제/층. s=1.0 clustered 4.27->1.98(r=8), random 1.84->1.50, balanced 1.70->1.46; s=1.5 clustered 6.59->2.07, random 1.79->1.28, 불운한 순열 1.88->1.32 (tok/s eff70 19.7 -> 24.7 at random s=1.5).
- **관찰**: 링크 payload는 결정을 바꾸지 않는다: 직렬화는 store-and-forward에서도 3~4% 이내다. E59의 3+1 대 2+2 손익분기 2.0~2.9us는 단방향 hop을 2배로 입력한 오류였고 정정값은 6.2~8.9us라 3+1(단방향 링크 1개)이 훨씬 넓은 조건에서 유리하다. 복제 8개/층(여유의 전부)이면 편향이 심해도(s=1.5 clustered 포함) 최대 부하가 2.1 이하로 내려가 균일 가정(1.86)에 근접한다.
- **의견 / 해석 (확신도)**: 3+1링크(단방향)를 1순위 구성으로 올린다(hop 지연이 수 us 이내이면 2+2보다 빠름). 복제는 인기도를 알아야 고를 수 있으므로 expert 인기도 profiler와 한 세트로 제안한다.
- **정정 · 한계**: 이론 모델. 링크 대역=포트 대역(56GB/s)은 가정이며 단방향 링크 대역·half-duplex는 미확인. 복제 expert 선택은 이상적(인기 순위를 정확히 안다)이고 라우터가 복제본 중 최소 부하 타일을 고른다고 가정(토큰 간 일관성·KV 근접성·실제 라우터 제약 미반영). 복제 시 동기화 비용 없음(가중치 정적). 예약 4GB는 가정. 인기도 Zipf 형태·층별 동일 가정은 E59와 같다. random_worst는 8순열 중 최악.
- **영향 · 후속**: V-DP30, V-DP28 정정. prof/qwen38_link_repl.py, prof/qwen38_sensitivity.py(Part B 정정), 문서, 검증표/엑셀/raw. 기존 production 불변; quick 재실행 없음(E60 PR55에서 50/50).
- **원본 데이터 (docs/experiments/raw/)**: qwen38_link_repl_e62.out

### E60 260K DDR board 합성 실행 준비·host 자원 점검 (2026-12-09)

- **목적**: 소유자의 새 DDR 보드 top 합성 지시에 따라 실제 합성 실행 절차와 host 자원을 준비한다.
- **구성 / 명령**: main9f0da71, feature/zcu104-ddr-board-synthesis. 새 단일세션 synth/route 스크립트, scratch prepare-only, Windows read-only process/memory/power query.
- **결과 (측정값)**: shell syntax PASS, manifest89개 생성·복사 hash 확인. Vivado process0, AC/DC sleep0. Windows free physical1960940KiB/free virtual1516124KiB로 부족하여 실제 Vivado는 실행하지 않음.
- **관찰**: 새 script는 synth checkpoint/util/timing/clock/check_timing/DRC 및 선택 route 지원. debug/120MHz/TAP 존재 검사 제안. bitstream/program 없음.
- **의견 / 해석 (확신도)**: 과거 최대약13GB 사용한 작업에 비해 메모리 여유가 부족하여 실행 보류가 타당하다. 사용자의 메모리 확보 응답 후 재점검한다.
- **정정 · 한계**: 실제 Vivado Tcl·합성·배치배선·timing은 미검증. source hash/shell syntax를 합성 PASS로 해석하지 않음. 타 프로세스 종료·전원/메모리 설정 변경 없음.
- **영향 · 후속**: V-B6부분 유지. generic RTL 불변·quick 재실행 없음(E51 50/50). Profile/15M/정수lane 범위 변경 없음.
- **원본 데이터 (docs/experiments/raw/)**: zcu104_ddr_synth_preflight_e60.out

### E61 DeepSeek 사전배치 weight image·scale 소유권·COPY 계약 (2026-12-10)

- **목적**: PR53 소유자병합 후 go로 runtime pack을 줄이는 외부weight layout,scaleownership,R0 COPY순서를검토한다.
- **구성 / 명령**: main86fd7d8(PR53~55), profile/deepseek-prepacked-weight-contract. 기존E58형식/phase·192B ABI CPU모델 사용, synthetic8MiB이하image만materialize. 원본weight/source 취득·재감사/설치/GPU/RTL/합성없음.
- **결과 (측정값)**: 6경로×4shape image24 lossless왕복·COPY773·C O2/Fraction 수치18행 일치. header/scale/소유권·초중마지막CQ오류·4GiB초과주소 검사,변이12검출. K-tail초과COPY변이가수치검사에서탈출해정확byte예산검사보강후검출. 대표COPY108개와schema·shape20·phase2 기록.
- **관찰**: 혼합안 matrix W+scale load15787737088/localtransform12740198400B/token,resident300054042368B 계산. E58 localpack35269902336B/token 대비감소,HC M24pad로Wload52428800B/token 증가. Ktail은유효K만파일에저장. expandedFP4대안 load20034469888/resident571844941568B. g8/g16선택배치292352/374592B로E58보다32512B감소.
- **의견 / 해석 (확신도)**: native FP8/BF16/FP32/router 직접COPY와compact FP4의in-place역순확장을우선비교안으로권고. FP4→FP8뒤에도행별scale여서일반FP8 MATRIX_JOB으로속이면안됨. COPY만기존ABI,연산layout/scale계약은미구현. 다음은native bank bridge포트/주소/중재/오류/stop·consumer반납범위검토.
- **정정 · 한계**: 합성image·CPU model만검증. decoder실행주체·R0 RTL/nativeSRAM bridge/physicaldrain/cache/실모델품질/GPU/wholechip/tps미검증. localtransform0은DMAwrite/compute read0아님,행렬W부분표는X/KV/lookup/output/전체tier용량아님. sourceimage immutable/pinned·bank단독소유 가정.
- **영향 · 후속**: V-DP29부분. 모델/검사기2,CSV3/JSON2·사전배치문서·raw·인계·검증표/엑셀. E58와production/firmware/RTL불변,E56 quick50/50 OK·exit0·delta0근거유지/이번재실행없음. 신규RTL/SoC연결·연산ABI·실모델변환미착수.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_weight_image_e61.out

### E68 DeepSeek native bank commit·tile lease·stop 계약 (2026-12-11)

- **목적**: Profile 지속 지시에 따라 E61 후속인 4bank/scale 포트·주소·중재·오류·소비자 반납을 소프트웨어로 고정한다.
- **구성 / 명령**: main cb9bb38, profile/deepseek-native-bank-contract. E50 AXI subset/E61 image 재사용, synthetic fixture, 단일 outstanding event model. 다운로드·설치·GPU·RTL·합성 없음.
- **결과 (측정값)**: 5endpoint lane/strobe465, 형식6×full/tail tile12, AXI burst460의 consumer bank/scale bytes 일치. native 첫/중간/마지막 오류·held B/R·CQ 순서·소유권·stop 경계 검사, 소스변이13/13 검출.
- **관찰**: 전용 W/scale33024B를 상시 예약하면 선택 g8/g16은325120/407360B. E61 phase재사용292352/374592B와 구분. compact M16K512 역순word decode1024read+2048write=12288B, scale32bit preload64read 계산.
- **의견 / 해석 (확신도)**: 초기 bridge는 tile 단독lease, native commit→B→CQ→READY 순서를 권고. stop은 이미 제시한 AXI를 drain하고 통합ACK 뒤 폐기·반납한다. timeout 강제해제 금지. 다음은 별도범위 nativebridge RTL/adversarial SRAM responder.
- **정정 · 한계**: 소프트웨어 event model만 검증; direct decoder/consumer word는 원자추상화. 실제 SRAM/RTL 동시simulation/physical주소/CDC/reset·isolation복구/처리율/wholechip/실모델/GPU 미검증. 260K 보드고장 원인검증 아님.
- **영향 · 후속**: V-DP36. 명세/Python2개/JSON/raw/검증표·엑셀/인계 갱신. production/RTL불변, quick재실행 없음(E56 50/50 기존근거). Qwen/보드debug worktree불변.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_native_bank_e68.out

### E69 DeepSeek native bank bridge·tile lease·R0 transport 연결 RTL (2026-12-11)

- **목적**: PR64 소유자병합 후 go로 native bridge RTL과 오류·지연 주입 SRAM 시험환경을 구현한다.
- **구성 / 명령**: main ce0a4df, profile/deepseek-native-bank-rtl. 기존 Verilator/C++/Python만 사용. standalone single transaction/word, 64bit AXI→5endpoint 32bit native; 별도lease controller. production SoC 연결·다운로드·설치·GPU·합성 없음.
- **결과 (측정값)**: strict lint 통과. 4seeds bridge2244 case-runs, E61 packed/native image48tile·1840burst의 전체native bytes/guard 일치, 실제 R0transport joint7196case-runs, lease36checks. RTL변이10/10 semantic failure 검출. source 전후hash 일치.
- **관찰**: native commit응답 전 B/service 성공 없음. 첫/중간/마지막 오류에서 SLVERR와 추가native 차단·남은AXI drain. stop은 tail요청을 유지하고 native/B/R/liveVALID/clientquiet 뒤 ACK. protocol fault는 격리 없는 재사용 금지. 최종review에서 IDLE+liveVALID quiet/publish race를 보강하고 해당변이 검출.
- **의견 / 해석 (확신도)**: 다음 gate는 bridge/lease/frontendCQ를 전체controller로 연결해 pending·done·통합ACK 생성과 오류→READY 차단을 검증하는 것이다. compact decoder와 matrix consumer 구현은 후속범위다.
- **정정 · 한계**: lease 제어시험은 CQ/quiet/pending을 직접구동; 전체controller나 frontend-CQ joint아님. image의 compact FP4는packed상태. 실제decoder/consumer·외부DDR·physicalSRAM·CDC·isolation복구·합성/timing/wholechip/모델/tps 미검증.
- **영향 · 후속**: V-DP37. 신규 standalone RTL2개·시험환경·fixture/결과도구·문서·raw·검증표/엑셀/인계. production RTL/firmware/DM/FPGA top/보드debug불변. 기존production quick50/50 OK·exit0·기록cycle delta0, 새standalone RTL 통합 아님.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_native_bank_rtl_e69.out, deepseek_native_bank_quick_e69.out

### E70 DeepSeek frontend/CQ·native controller·port 중재 연결 RTL (2026-12-11)

- **목적**: PR65 소유자병합 후 go와 작업중 go로 CQ/pending/done/stop을 실제 handshake에 연결한다.
- **구성 / 명령**: main d04e92a, profile/deepseek-native-controller. 기존 frontend/R0/bridge/lease 수정 없이 연결, 신규controller/arbiter. 외부image AXI read→native COPY subset, C++ SRAM/image/client. 다운로드·설치·GPU·합성 없음.
- **결과 (측정값)**: strictlint/4seeds controller6224 case-runs·E61 image48tile/COPY432 descriptor-runs의 전체native bytes/guard·consumer read 일치. RTL변이11/11 semantic failure 검출, source23 전후hash 일치.
- **관찰**: CQ 소비 뒤 epoch/tag/status/dstvalid/bytes 검증·tile completion 반영, pending/live request/held client응답에서 done/publish 차단. stop은 실제bus/native/CQ/client정리→epoch전진→취소pending제거→lease반납 순서. frontend reset 없는다음tile/globaltag 계속도검사.
- **의견 / 해석 (확신도)**: E69의가정입력을줄여실제controller 연결gate를검증했다. 다음은동일client포트에compactFP4 역순word decoder RTL을연결하고scale 의미·native오류·stop을검증하는것이적합하다.
- **정정 · 한계**: image manifest/count/compact metadata는신뢰하는host입력이며bytecoverage bitmap없음. compact변환은C++ client, decoder/matrix 산술RTL아님. client halted/done생성실제engine·wholeMATRIX_JOB ABI·productionSoC/physicalSRAM/DDR/CDC/격리회로/합성/timing/모델/tps미검증.
- **영향 · 후속**: V-DP38. 신규standalone RTL2개·시험환경/fixture·raw·검증표/엑셀/인계. production RTL/firmware/DM/FPGA top/보드debug불변. 기존production quick50/50 OK·exit0·기록cycle delta0, 새top production 통합회귀 아님.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_native_controller_e70.out, deepseek_native_controller_quick_e70.out

### E71 DeepSeek compact FP4 decoder RTL·native controller 연결 (2026-12-12)

- **목적**: E70 C++ 확장 client를 실제 RTL로 대체하고 역순 원본보호·scale·done·오류·stop 경계를 검증한다.
- **구성 / 명령**: main4a9f960(PR66), feature/deepseek-fp4-decoder-e71. 소유자 다음할일go=직전decoder권고 구현승인. 새 decoder+standalonewrapper, E70controller/production불변. Verilator strictlint/4stallseeds·C++ valueoracle·E61 Python expected bytes. 기존로컬wheelcache만venv재사용, 새취득/GPU/합성/유료없음.
- **결과 (측정값)**: 단독54×4=216/연결17×4=68 case-runs, 6경로full-tail image12×4=48/COPY432, RTL변이12/12 검출·source27 hash 동일. compactFP4 실제decoder image는8/48. 기존productionquick50/50 OK·exit0·보고cycle delta0.
- **관찰**: E2M1→E4M3 signedzero 포함16code, K32..512 block32/invalidK7, packedword역순read→두wordwrite로in-place source보호. scale endpoint요청없고FP4행별K32소유권유지. 오류8위치/세phase×req-rsp stop6, donehold·shape/generation/K snapshot·CQ/consumer/native byteguard검사.
- **의견 / 해석 (확신도)**: 전송/소유권 기반 위에서 첫 code변환RTL 연결gate를 통과했다. 다음은 consumer matrix의 layout/FP4 row-scale/K32 누적·partial수명·port계약을 고정하고 원본backend 수치gate와 연결하는 것이 적합하다.
- **정정 · 한계**: synthetic image/독립code oracle이며GPU golden/전체MATRIX_JOB 아님. manifest/count/compact/K 일치는trusted host입력. 물리SRAM/DDR/CDC/격리/productionSoC/CPU/수치matrix/실모델/합성/timing/면적/전력/tps·DMAcomputeoverlap 미검증.
- **영향 · 후속**: V-DP39부분. 새standaloneRTL2/전용시험·sourcefixturehash·raw·문서/검증표/엑셀·인계. 기존E70/production/firmware/DM/FPGA top/보드debug불변. 새top production통합회귀 아님.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_fp4_decoder_e71.out; deepseek_fp4_decoder_quick_e71.out

### E72 DeepSeek FP4 matrix consumer layout·scale·partial·port 계약 (2026-12-12)

- **목적**: E71 decoder 이후 consumer의 FP4행별scale·K32 수치후보·K512 partial과 결과/lease반납 경계를 명세하고 소프트웨어로 검증한다.
- **구성 / 명령**: 소유자 PR67병합 main613a2d6 확인 후 go=다음권고 계약진행. profile/deepseek-matrix-consumer-contract. typed Tile/read-onlynative eventmodel·E61syntheticbank·기존scalar C O0/O2와Fraction. 신규RTL/SoC/GPU/다운로드/설치/합성/유료없음.
- **결과 (측정값)**: 5shape×3stallseed matrix15/row129/Ktile27, gradualunderflow·overflow·zero경계5, control36, semantic source변이16/16 검출·source14hash. 기존acc/CPU/gen/fpga/baseline/vfu6subtree는E71동일, quick재실행없음(E71 50/50 OK exit0 delta0).
- **관찰**: expandedFP8byte라도FP4 ROW_K32 scale을유지. K32 rawclear→sa→rowSW→FP32outer·K512 FP32checkpoint/마지막BF16 후보. native행scale16Bpitch·readplan·Mtail·입력snapshot·partial lineage·heldresult/done·stopoffered/pending/resultdiscard·late응답검사. M16K512native2112read는계산이지처리율아님.
- **의견 / 해석 (확신도)**: 현재E70native포트만으로전체consumer연결은불충분하다. activation/partial/result sink와내부수치fault→stop경로가필요하다(E70 consumer오류입력없음). 다음R1-C0는이를standaloneRTL/mockmath로검증하는범위제안이며, 실제산술은원본backend수치gate와정책채택후다.
- **정정 · 한계**: 계약/software만. Request epoch/generation/sequence는software correlation label이며E71 native응답wire tag가아니다. 실제late-response/drain/isolation/consumer RTL·기존top연결·MATRIX_JOB지원·GPUgolden/모델정확도·물리저장·SoC/SRAM/DDR/CDC/합성/timing/면적/전력/tps미검증.
- **영향 · 후속**: V-DP40부분. softwaremodel/checker·JSON/hash·raw·문서/검증표/엑셀·인계. 기존RTL/firmware/DM/FPGA top/보드debug불변, GPU·산술RTL승인이나whole512KiB증명아님.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_matrix_consumer_e72.out

### E73 DeepSeek R1-C0 consumer 제어·입출력·fault→stop RTL (2026-12-13)

- **목적**: E72 제어계약을 실제RTL로 옮겨 E71 loader/decoder/native와 연결하고 결과소비·partial·소유권·취소/오류 경계를 검증한다. 산술은mock으로 분리한다.
- **구성 / 명령**: 소유자 PR68병합 maina18032d 확인 후 go로 R1-C0 standaloneRTL 착수승인. feature/deepseek-consumer-control. 새제어부/top2, Verilator strictlint·C++ externalimage/SRAM/opaque arithmetic mock. 12-12 전용·quick 실행,12-13 startfaultpulse 수정·전용최종재실행. 기존RTL/firmware/DM/FPGA/보드debug불변·새다운로드/설치/GPU/합성/유료없음.
- **결과 (측정값)**: 단독hold5, 62사례×4seed=248case-runs/정상·tail·복구104tile-runs, RTL변이17/17·source25hash PASS. 기존productionquick50/50 OK·exit0·보고cycle delta0. checkpoint노출·mathstart전/동시faultpulse유실pre-fix실패재현후IDLE gate·admitted-job faultlatch수정.
- **관찰**: job48B·activation512/sa16/FP32seed64B snapshot, FP4 rowK32scale·read-only native와math start/op/result handshake. K32..512모든tail/paddingFF·mask·중간FP32width bit보존·BF16field최종조건·lineage·heldresult/done·fault자동stop/epoch2재실행·late math응답ACK즉시차단확인. math는product/누적없는opaquepattern반환.
- **의견 / 해석 (확신도)**: 소프트웨어 제안을 실제제어연결증거로 옮겼다. 다음R1-C1 산술을 붙이기 전 math포트의 수치정책·독립기준·원본backend대조gate를 확정해야 한다. E72 CPU후보와이번mock을GPUgolden으로세지않는다.
- **정정 · 한계**: 수치multiply/add/BF16rounding·GPU/모델정확도/성능은검증아님. wide입출력capture이며실제operand/result DMA/물리저장/CPU/SoC/SRAM/DDR/CDC/격리/합성/timing/면적/전력/tps·MATRIX_JOB지원미검증. 미래실제engine의halted/drain생성도미구현·반드시후속검증.
- **영향 · 후속**: V-DP41부분. 신규standalone제어RTL2·시험/기록JSON·raw4·검증표/엑셀/인계. 기존E70/E71·production불변, quick은기존production근거이며새top통합회귀아님. R1-C0만신규RTL보류해제, R1-C1/P5/V-G6미착수.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_consumer_control_e73.out; deepseek_consumer_checkpoint_prefx_e73.out; deepseek_consumer_start_fault_prefx_e73.out; deepseek_consumer_quick_e73.out

### E74 DeepSeek 요구사항1.0-review·수치qualification 준비 (2026-12-13)

- **목적**: 차기가속기Profile 목표와현재부분RTL을연결하고P0조건부자원·수치backend완료gate를정리한다.
- **구성 / 명령**: PR69 소유자병합 maind8cd9a3 확인, profile/deepseek-requirements-v1. 목표/남은일설명후go로수치조건·요구사항정리진행. 기존P0만사용·최종제품/tier미선택. 신규GPU/원본취득/설치/RTL/합성/유료없음.
- **결과 (측정값)**: CPU보충17(FP8×FP8 12/FP4반례3/attention2) C O0/O2·독립기준일치, quant52/build 및음성3. invalidguard19·semantic변이14/14검출·요구12/예산12. E41 schema1기존37불변·GPU실행아님.
- **관찰**: P0 compactweight교체조건부15.934759760GB/token·eff80 peak19.918449700GB/s·256B/200ns fullburstcredits13. E44 nonmatrix고정·coldmatrix항만교체,전체traffic상하한/schedule재검증아님. SRAM역할대안비가산·whole512KiB미증명.
- **의견 / 해석 (확신도)**: R1-C1산술보다원본backend수치정책·runtime trace보정·최종workload/tier/비용결정을우선한다. CPU후보를GPUgolden으로승격하지않고요구R01..R12 partial_open·release_ready=false유지.
- **정정 · 한계**: E39 sourcehash는역사기록·재감사없음. 보충17 GPUadapter미구현/원본GPU실행·수치정책/모델정확도/성능/trace미검증. metadata자기기입은실행증명아님. P1..P3민감도뿐·최종목표미승인.
- **영향 · 후속**: V-DP42부분. 수치bundle재생성/비교CLI·checker/CSV3/JSON2·문서/검증표/엑셀/인계. v0.2보존. production6subtree불변·quick재실행없음(E73과거50/50 OK exit0 delta0). R1-C1/P5/V-G6미착수.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_profile_v1_e74.out

### E75 공유DDR two-PHY 소유권인계·선형TP 소프트웨어계약 (2026-12-13)

- **목적**: 소유자DDR/SRAM/TP입력에맞춰pair인계·DDR mailbox·linear reduce/broadcast와조건부대역폭/용량/버퍼를정리한다.
- **구성 / 명령**: PR70 소유자병합 main6840428 후go. profile/deepseek-shared-ddr-tp. 동일DDR에양쪽DDRC/PHY·좌우2개씩공유·전용없음·64bit7Gbps·16/32GB/DDRC·SRAM16~128MB·Weight/KV DDR. 작업중별도payload링크없는write→handoff→read 선형TP소유자재확인. 실제PHY/GPU/원본취득/설치/합성/RTL없음.
- **결과 (측정값)**: protocol 거부52·opaqueu32 collective36(N2/4/8/16×길이1/17/5120×seed3)/message468/handoff936·semantic변이16/16·source6hash PASS. topology16/capacity8/schedule360/buffer240. E74weightanchor·D5120/HC4검사.
- **관찰**: 공유-only openchain N타일은2(N−1)DDR:8tile14개/raw784GB/s;소유자가후속전체수확인. 타일2점유raw112GB/s·eff80가정89.6. N8/P20480/h1us collective data6.4+인계28us. h100us buffer named18,407,424B(16MB초과32MB내). C80/token은가정이며실모델TP호출수아님.
- **의견 / 해석 (확신도)**: 대역폭증설뿐아니라oneway전체handoff시간이TP통신지연을지배할수있다. 실제PHY park/release/resume/CK/refresh계약을우선하고h범위후SRAM/TP스케줄을재평가한다.
- **정정 · 한계**: 소프트웨어flag gate/uint32전달만·FP수치정책채택아님. PHY dual-master지원/SI/clock/refresh/training/실handoff·mailbox물리DMA·실제shard/연산/overlap/모델정확도/tps/wholeSRAM미검증. 용량은역사적distinct장부·MB/GiB분리·lookup상주미확정·전체DDR수2(N−1)소유자확인.
- **영향 · 후속**: V-DP43부분. Pythonmodel/checker·CSV4/JSON·raw·계약/검증표/엑셀/인계. E74기록보존·production6subtree불변·quick재실행없음(E73과거50/50 OK exit0 delta0). R02/R1-C1/P5/V-G6보류.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_shared_ddr_e75.out

### E76 DDRC/PHY 인계지원 조사·지연요구 역산 (2026-12-13)

- **목적**: 공개feature를실제two-PHY공유지원과구분하고지원확인항목·h구간·허용지연요구를구체화한다.
- **구성 / 명령**: 소유자E75게시승인/전체DDR2(N−1)확인/다음지원조건지연조사go. E75 PR71 headf08162b에서profile/deepseek-phy-handoff-qualification분리. 공개DFI/Synopsys/Cadence/AMD문서읽기만·실제IP/version질문미응답·새취득/설치/RTL/합성/GPU/유료/공급사연락없음.
- **결과 (측정값)**: 공개source4·vendor질문9·구간6template·h요구216행. 실제h상하한null·실제지원미확정유지. 구간/역산/E75forward경계교차·invalid15·semantic변이9/9·source3hash PASS.
- **관찰**: Synopsys trainedstate전환<3us는두PHY소유권h아님. DFI/retention/multiport기능만으로물리two-master지원추론불가. TP8/P20480/C80/통신10%/비교1,10,100tps의h요구상한44.414,4.236,0.218us. 실제h예측이나제품목표아님.
- **의견 / 해석 (확신도)**: Q01 topology/Q02 pin release/Q03 CK/Q06 context/Q07 data보존부터공급사문서/검증조건을확보한다. actualsupport미확인은미지원판정아니며IP명/version없이h범위확정하지않는다.
- **정정 · 한계**: 실제IP명/version/DRAM/process/package/CK조건미제공·공급사답없음·actualPHY지원/실측지연/반복인계/PVT/SI/모델정확도/성능미검증. 구간합은입력산술만·unknown을0대입하지않음. C/r/f/eff는비교가정·추가latency미반영.
- **영향 · 후속**: V-DP44부분. Python계산/checker·CSV2/JSON2·raw·문서/검증표/엑셀/인계. production6subtree불변·quick재실행없음(E73과거50/50). R02/R1-C1/P5/V-G6보류·E76게시미승인.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_phy_handoff_e76.out

### E77 ZCU104 DDR1 논리mailbox 실RTL/host 검증·실보드kit (2026-12-14)

- **목적**: 소유자ZCU104우선검증지시에따라PS privateDDR→RV32→STOP/drain→PS의데이터보존·제어와보드실행선행조건을검증한다.
- **구성 / 명령**: mainb7c66f9·profile/zcu104-shared-ddr-validation. 기존E51 top/CPU/DM/AXI Verilator+simDDR·probeasm·PYNQhostkit. boarddebugworktree읽기만·원본충돌그대로·production/추가RTL/GPU/취득/설치/보드program없음.
- **결과 (측정값)**: 정상15/음성3 RTL18·payload17112u32/check234005·기존E51STOP/drain414통과. FW변이XOR/ACK/OUT/STRIDE/BOUND5검출, host15tests/결과오류7모드·기존host변이5/SIGTERMfault검출·source16hash. standalonekit·inventory/HWH gate준비.
- **관찰**: 초기probe가CPUread에도accburstCSR>0을요구해cycle907실패, RTLissue_cpu/issue_acc확인후시험조건·출력명수정. 로컬releaseHWH chip_axi_wrap은DDR1아니라MMIO전거부. hostinventory는ZCU아님·실보드결과아님.
- **의견 / 해석 (확신도)**: ZCU104단일PS DDRC/PHY로논리write→권한인계→read와cache/buffer수명을먼저확인한다. 실제두PHY동일DDR/7Gbps/SI/ASIC h는별도gate. 먼저보드inventory·현재bit/hwh식별후DDR1실행으로간다.
- **정정 · 한계**: 실제보드접속endpoint/운영자회신없음·matchingDDR1bit/hwh/timing미확보. WindowsfreeRAM1631088KiB/virtual1603372KiB·Vivado0/sleep0으로약13GB footprint대비부족·합성/route/bit미착수. 실제program/MMIO/실측DDR/h/모델정확도/tps미검증.
- **영향 · 후속**: V-DP45부분·보드gate미실행유지. 새probefirmware/test/hostkit·JSON/raw4·문서/검증표/엑셀/인계. productionRTL/firmware/FPGA/DM불변·quick재실행없음(E73과거50/50). E77게시미승인.
- **원본 데이터 (docs/experiments/raw/)**: zcu104_mailbox_e77.out; zcu104_mailbox_rtl_e77.out; zcu104_mailbox_host_e77.out; zcu104_mailbox_counter_prefx_e77.out

### E78 DeepSeek R1-C1 FP8×FP4 산술RTL 후보·실제consumer연결 (2026-12-14)

- **목적**: 소유자의곱셈/누적/scale/BF16rounding구현지시에따라E73 opaque mock을E72 CPU후보의실제산술RTL로대체한다.
- **구성 / 명령**: mainb7c66f9 기준 feature/deepseek-matrix-arithmetic 별도worktree. 기존merge충돌보존. 사용자이번지시는후보구현승인이며E74 원본대조후정책채택방침은유지. 기존vendoredFPnew FMA unit의MUL/ADD모드·2pipeline·한unit직렬공유; 실제fusedMAC없음. 새다운로드/GPU/합성/유료/외부게시없음.
- **결과 (측정값)**: C O0/O2+독립Fraction279사례4234행·유한FP8×FP4 product4064조합. 단독RTL같은사례/행+stop48/invalid8. 실제R0/CQ/compactdecoder/native/consumer/math연결4seed×32=128case/tile128. strictlint·semanticRTL변이9/9·source42hash일치. 기존productionquick50/50 OK·exit0·보고cycle delta0.
- **관찰**: K32 rawFP32직렬MUL후ADD·activationE8M0→rowweightE8M0→FP32partial. K512중간BF16금지·최종RNE. scale0=2^-127/gradualunderflow·재확대/overflow·ties·lane/Ktail·snapshot·heldresult·faultstop/epoch2복구검증. stop의result-valid/busy조합feedback은clockedstate출력으로제거·UNOPTFLAT억제없음. 비활성scale padding변화의정상입력거부를pre-fix실패로재현·활성lane만비교하도록수정하고PADDING변이로재검출.
- **의견 / 해석 (확신도)**: 데이터공급/제어뿐이던E73에처음실제수치RTL을연결했다. 정확한표현은E72 CPU후보구현이지GPUgolden/최종수치정책채택/전체DeepSeek완료가아니다. 다음은원본backend대조·정책결정과합성/처리율평가.
- **정정 · 한계**: FP4-expanded subset만·FP8weight/BF16/FP32/router/attention/nonlinear미구현. NaNsign/payload는계약밖·분류만비교. FPexceptionstatus architectural출력없음. 단일unit직렬이라목표처리율주장없음. GPU/모델정확도/실SRAM/DDR/SoC/CDC/격리/DMA/ASICmacro/DFT/합성/timing/면적/전력/tps미검증.
- **영향 · 후속**: V-DP46부분·산술RTL+별도통합top·시험/JSON·raw·문서/검증표/엑셀. production/firmware/DM/FPGA기존파일불변, productionquick50/50은별도근거·새top통합회귀아님. R1-C1후보구현만보류해제,R02/정책채택/P5/V-G6는기존gate유지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_matrix_math_e78.out; deepseek_matrix_math_padding_prefx_e78.out; deepseek_matrix_math_quick_e78.out

### E79 FP8×FP8·BF16/router 실제산술/native consumer·R0연결 RTL (2026-12-14)

- **목적**: 소유자1/2/3 go의1·2를실제수치RTL과기존R0데이터공급경로로구현한다.
- **구성 / 명령**: 기준5590324(E78), feature/deepseek-multiformat-attention. shared E4M3/E8M0/BF16함수·FPnew FP32unit·dense math/native consumer/R0 wrapper 신규. 기존E78/production소스불변. CPU후보구현승인이고GPU정책채택아님. 새취득/설치/합성/GPU/유료/외부게시없음.
- **결과 (측정값)**: C O0/O2/Fraction65matrix/77tile/275rowtile. 4seed native308tile 및실제AXI COPY/CQ/native/lease/math joint308tile. RTL변이11/11·전체top lint·source전후hash JSON. productionquick50/50 OK exit0·보고cycle delta0.
- **관찰**: FP8 weightscale는global32행×32K공유·fullNstride, FP4행scale와분리. BF16/router는전체K직렬FP32누적·routeractivation FP32/출력FP32보존. bank row8..15는word512page·K512checkpoint key/seed·snapshot/hold/drain/epoch2재실행. wideheader축소전rows/K검사·결과수락뒤lease done유지.
- **의견 / 해석 (확신도)**: FP4외에공유expert/attention projection/BF16행렬/router를계산할독립수치경로가생겼다. 형식간scale소유권과전체K/K32누적정책을분리한후연산unit을재사용한다. 처리율/전체모델완료주장없음.
- **정정 · 한계**: GPU tree/FTZ/정책/R02/전체모델정확도·trace·SoC/실SRAM/DDR/CDC/격리/ASICmacro/합성/timing/면적/전력/tps미검증. nativecanonical이미지는host계약·CPUdriver/globalimage변환/activationquantizer/resultDMA/MATRIX_JOB미구현. NaN분류만비교.
- **영향 · 후속**: V-DP47부분. 신규RTL/packing/checker/검증JSON·raw/구현문서/검증표/엑셀/인계. E78 FP4/production/DM/FPGA불변·quick은새top통합시험아님. P5/V-G6/DDR물리IP범위불변.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_dense_e79.out; deepseek_extended_quick_e80.out

### E80 per-head BF16 latentKV QK/online64/AV/sink/divide 실제RTL 후보 (2026-12-14)

- **목적**: 소유자go의3번attention후보를mock없이실제산술및gather/stop인터페이스로구현한다.
- **구성 / 명령**: 기준5590324(E78), E79와동일branch. 기존VFU lane의실제fdlibm exp/subexp와FP32divide·별도FP32 MUL/ADD unit. 기존sf_exp.c를scratchportabilityshim으로C O0/O2빌드하고기존nr_attention의exp만대체·E40본문불변. 새다운로드/설치/GPU/합성/유료없음.
- **결과 (측정값)**: 21head/1233BF16 C O0/O2일치·host/PythonBF16차이0·hostden최대상대차1.0083987515e-7(새GPU허용오차승인아님). 실제RTL4seed84head·각stop9phase/invalid10/native비유한KV·scoreoverflow fault3/unsolicited1. RTL변이9/9·sourcehashJSON·lint통과. 기존productionquick50/50 OK exit0 delta0.
- **관찰**: dim1..512/localpool1..640/count0..640. QK직렬FP32→64행max/alpha→FP32den·BF16probability→AVrescale/누적→sinkden→실FP32divide/BF16RNE. mask/dupe/63·64·65·511·512·513·640경계·empty·snapshot·VFU취소drain검증. cache64KiB는논리배열이며실macro아님.
- **의견 / 해석 (확신도)**: 기존데이터공급제어뿐이던범위에attention계산경로를추가했다. fdlibm CPU후보와host/glibc/GPU를구분하고den차이를보존한다. 원본GPU대조/정책채택전후속처리율·물리설계를확정하지않는다.
- **정정 · 한계**: per-head localKVpool의같은latentvector를K/V로쓰는E40subset. multihead dispatcher·global1Mcontext주소lowering/선별·sqrt회로/실KV DMA/SoC/DDR/CDC/격리/physicalSRAM/ASICmacro/합성/timing/전력/tps/전체모델정확도·GPU golden미검증. vector응답을DDR버스/대역폭증거로보지않음.
- **영향 · 후속**: V-DP48부분·attentionRTL/fixture/semanticmutation/JSON·raw·문서/검증표/엑셀/인계. R02/정책채택/P5/V-G6·공유DDR물리gate유지. 기존production불변·quick은새attention top통합회귀아님.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_attention_e80.out; deepseek_extended_quick_e80.out

### E81 SRAM 수명·선택 역할 재산정과 MB/MiB 후보 검토 (2026-12-15)

- **목적**: 로드맵3: 과거 group8 two-pass 장부와 현재 online64 저장체를 중복 없이 분리하고 SRAM port/macro 검토 기반을 만든다.
- **구성 / 명령**: 기준1a1aa09, feature/deepseek-sram-foundation. E43 qo_logits_external/group8/M16/1buffer/1copy/aux의 비weight 수명 재사용, 과거attention역할 제거·현행 named arrays/weight/제안code·queue·TP 별도pool.
- **결과 (측정값)**: 62역할·poolspan합446960B(shared224112/attention72576/weight33024/matrix2560/code65536/control8192/TP40960).16/32/64/128 MB/MiB8안·handoff민감도40안. h100us/B89.6GBs가정 named18469360B로16MB/MiB초과. live-overlap거부·semantic source변이10종·source6hash.
- **관찰**: alias는같은pool·수명비중첩시에만허용. 다른pool은별도저장. 과거weight/2passattention을제거후실E80 namedarrays로대체. code64KiB/queue32개/TPpayload2벌은제안예약. E75민감도에서는2벌을먼저빼고6P+blackoutprefetch로교체하여중복방지;실제h min/max null·PHY false.
- **의견 / 해석 (확신도)**: 선택장부가작다는이유로16MB제품안을확정하지않는다. 아직전체FW/consumer/control/lookup/TP workspace/macro packing·ECC를닫지못했다. MB와MiB·selected-fit과whole-chip-fit을분리하는것이핵심.
- **정정 · 한계**: runtime/model trace·전체chip peak·제품용량선택·SRAMmacro/port/ECC/STA/area/power/성능미검증. 기존 E43schedule은제안이며현재RTL이실행한다는뜻아님.
- **영향 · 후속**: V-DP49부분. role/options CSV·summary/run JSON·SRAM문서와4번자사PHY자료gate정리. GPU/R02·SRAM용량/단위·PHY실제지원미정유지. 새다운로드/외부게시없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_sram_roles_e81.out

### E82 공통 native SRAM backend와 AXI bridge 실제저장체 연결 RTL (2026-12-15)

- **목적**: 로드맵3의 SRAM기능기준을 실제byte commit/held response/bounds와 기존AXI bridge에 연결해 검증한다.
- **구성 / 명령**: 기준1a1aa09, feature/deepseek-sram-foundation. 신규 sram_word_port/native_weight_sram/native_weight_store, 기존E69 bridge불변.32bit 4x8KiB+256B·reset없는array·param latency·ECC없음. strict -Wall Verilator 및 SYNTHESIS define lint(elaboration만, 실제합성아님).
- **결과 (측정값)**: native latency1/3/8×4seed=12runs 각836거래. 실제AXI bridge+SRAM latency1/3×4seed=8runs 각116read. BE/GUARD/HOLD/AXI_QUIET functional RTL변이4종 검출·source7hash. 기존production quick50/50 OK·exit0·보고cycle delta0, 새SRAM의production통합시험은아님.
- **관찰**: byteenable/BE0·경계word·scale64..2047거부·5bank동시pending/역순response·heldresponse중동일bank재수락금지·drainedreset후내용보존·multihotfault. AXISIZE0..4/burst16/W-before-AW·heldB/R·permission·64bitlowalias/extent guard·STOP. 저장체는실RTL이며C++는입력/독립byteoracle만수행.
- **의견 / 해석 (확신도)**: FPGAprimitive없는공통저장체기능경계를마련했다. 기존sram_dp는합성시XPM을사용하므로그대로ASIC공통macro로보지않는다. macro/ECC와전체chip통합은별도다.
- **정정 · 한계**: 최초BE/GUARD/기존ADDR32변이는unused-input lint로중단되어검출로세지않음; 최종semantic변이로대체·preliminaryraw보존. 동일clockgenericarray이며ASICmacro/ECC/CDC/STA/timing/면적/전력/보드/전체모델·R0전체frontend/R1/CPU연결미검증.
- **영향 · 후속**: V-DP50부분. RTL3+TB/runner·JSON·raw·검증표/엑셀/인계. 기존production/firmware/DM/FPGA경로불변. 4번은자사IP top/version/filelist·DRAM/CK자료가필요하며자료없이physicalbinding구현/5~10완료선언금지.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_native_sram_e82.out; deepseek_native_sram_mutation_lint_e82.out; deepseek_native_sram_define_lint_e82.out; deepseek_sram_quick_e82.out

### E83 DDR5 고정 소스 취득·격리 실행과 미통과 smoke 재현 (2026-12-15)

- **목적**: DDR5 chip-level simulation 우선 결정의 A1 소스경계/도구를 확인하고 A2 최소 controller read/write를 실행한다.
- **구성 / 명령**: 기준9e7daa9, feature/deepseek-ddr5-smoke. 사용자승인100MB cap·저장소밖새tmp/venv. Migen0fb9173/LiteXeadfa2f/LiteDRAM0f1592b, wheel12·Python3.12·기존Verilator5.038. 실제Core/DFII/crossbar→SimPHY→pin DRAM model. x8/native64/32bank/row12/col10, accelerated stage7/1N·CL22/CWL20.
- **결과 (측정값)**: 네트워크12081477B(JSON포함), source3/wheel12 digest15·설치된주요source4hash확인. offline pip check/RTL생성/빌드 성공. smoke exit1, read16/16불일치(최상위byte0), tINIT2 ERROR1·WARN0. DDR5_functional_verified=false, mutation_proof=false, chip_level_verified=false.
- **관찰**: CSR자동이름Python3.12/unsignedreset8d-1/CSRBank없는fielddecode/축소geometryAPbit11잘림을하네스에서보정. 지연21/19+DQSinc1에서는최하위byte불일치, DQSinc2는preambleERROR/Finish. fresh-run runner가단계실패·modelERROR/WARN/Finish·readback불일치를거부. 일부이전셸시도는생성실패후stale executable실행되어최종근거제외.
- **의견 / 해석 (확신도)**: A1후보경계와실행환경마련. A2인수미통과이므로 chip AXI/DMA/CPU연결전 CA→model저장byte→DQ→native word를분리해소실위치와초기화순서를확정한다. 현재불일치의직접원인을controller결함으로단정하지않는다.
- **정정 · 한계**: reset/MR/training생략fixture이며제대로실행된training검증아님. upstream DFITimingsChecker실제인스턴스없음·독립vendor모델아님·BL32없음. -Wno-fatal warning존재/strictlint미통과. semantic mutation은baseline실패로증명없음. ASICPHY/JEDEC전체timing/AXI128주소64/CPU/FW/DMA/SRAM/chip/보드미검증.
- **영향 · 후속**: V-DP51부분·A2미통과를정직하게기록. 자체acquire/generate/C++/runner·source/wheel lock·resultJSON·raw·문서추가. 취득원본/생성RTL/binary는Git밖. productionRTL/FW/DM/FPGA불변, 새quick없음(E82직전50/50 exit0 delta0근거유지). 외부게시/push없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_ddr5_e83.out; deepseek_ddr5_smoke_e83.out; deepseek_ddr5_diagnostics_e83.out

### E84 DDR5 native64 정렬·초기화 오류 해결과 x8 mask 기능 검증 (2026-12-15)

- **목적**: E83의바이트소실/tINIT2를분리해해결하고 실제controller/PHY/pinmodel의native데이터/mask정합성과시험검출력을확인한다.
- **구성 / 명령**: 기준26e47b9/feature-deepseek-ddr5-smoke. 동일고정source/외부venv·추가취득없음. simulation-only TX/RX1UI deskew·write19/DQSinc1/read22·reset warmup gate·실DFII CS/RESET순서. PHY DMFIFO re누락/x8mask폭1→2를별도compat로보정, controller/DRAM원본불변. native64/x8/128MiB·stage7/MR preset 유지.
- **결과 (측정값)**: 4seed(1/7/23/101) 모두exit0. 각131주소/1703write/1703read/1703모델저장check·REF101·불일치0·ERROR/WARN0,합계write/read/check각6812건. TX/RX UI제거·maskFIFOread제거·mask폭축소 변이4종 모두컴파일후수치3406/1703/2882/2882건불일치·exit1검출. suite exit0, source원본7/자체5hash불변·archive/wheel15 digest.
- **관찰**: E83입력0123456789abcdef→모델23456789abcdef00→native0023456789abcdef을관측해송수신손실상쇄위험분리. mask0때DFImaskff이나DMI1,고정소스BasePHYDMPath에FIFO re구동없고중간mask폭1bit임을확인했다. 수정후12mask(0/단일byte8/55/aa/ff)·모든bank·row경계·최상단두유효word와seeded주소를모델저장byte와독립native반환양쪽비교.
- **의견 / 해석 (확신도)**: A2 native부분의실제DDR5기능근거확보. physicaltiming의대신이아닌simulation PHYadapter보정이다. 다음AXI128/주소64guard·readFIFO/writepreload·backpressure와burst/error를검증한뒤A3 DMA/SRAM에연결한다.
- **정정 · 한계**: nativecrossbar RREADY/WVALID소비제어없어TB는scheduleddata공급/항상read수락. 범위밖64주소DECERR·AXI/STOP/drain/CPU/FW/chip은없다. stage7/MR preset이므로fullinit/training아님. 모델checker전체JEDEC아님·-Wno-fatal경고존재/strictlint·합성·ASICPHY·FPGA미검증. 변이도commandERROR/WARN0으로데이터oracle필수.
- **영향 · 후속**: V-DP52부분(한정native기능통과), E83실패raw보존. generator/TB/runner·compat2·JSON·문서/검증표/엑셀/인계갱신. 추가네트워크0/누적12081477B. productionRTL/FW/DM/FPGA불변·새quick없음(E82직전50/50근거유지), push/게시없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_ddr5_native_e84.out; deepseek_ddr5_native_diagnostics_e84.out

### E85 DDR5 AXI128·64bit 주소 guard·backpressure 실제 RTL 검증 (2026-12-16)

- **목적**: A2의AXI memory-service경계에서주소축소전64bit범위/overflow/alias와byte/burst·ready/valid보류를실제DDR5경로로검증한다.
- **구성 / 명령**: 기준d6e041b/feature-deepseek-ddr5-axi. 신규axi_ddr_guard→고정LiteDRAMAXI128 FIFO4→native128/64변환/controller→E84SimPHY→pinmodel,128MiB@4GiB·ID4·INCR1..16/SIZE0..4자연정렬/global1burst. writepreload16검사후backend발행. 12-15AXIsuite/12-16동일hash확인및native회귀. 추가취득0.
- **결과 (측정값)**: AXI4seed(1/7/23/101) 모두exit0:각132write/130read/negative31,총write528/read520·negative124포함,모델byte580560비교·불일치0·ERROR/WARN0. 각AW/AR/Wstall8/89/8·backendWstall10264/8459/8176/10353·Rcreditpeak4/drain0·B/Rhold. 실제guard변이6모두컴파일후response/property failure·exit1검출,timeout/Finish공로없음.
- **관찰**: 정상4GiB·SIZE0..4·partialstrobes/32bank/seeded32영역/최상단256B와1byte,동시AW/AR및W-before-AW/AW-before-W와입력poison을검사. window하단/상단/extent·64overflow/lowalias는DECERR,4KiB/정렬/길이/size/FIXED/WRAP/LOCK/WLAST/strobe는SLVERR. invalidAW/W/ARforward증가0·기존저장값불변. LEN255도256Wdrain/256errorR. guard단독strictlint/SYNTHESISdefine lint exit0.
- **의견 / 해석 (확신도)**: 한정AXI계약의A2기능경계통과로판단한다. 다음A3 실제R0 DMA→DDR5→SRAM왕복후CPU/DM/FW통합. frontend는원래alwaysOKAY/native주소축소이므로외부guard를chip공통경계에유지해야한다.
- **정정 · 한계**: C++가AXImaster/시험ready를구동하며실DMA/CPU/FWchip통합아님. nativeRREADY반환정지는없고AXIFIFOcredit로보호. singleglobalburst/INCR자연정렬제한·outstanding/reordering/coherency없음. MRpreset/stage7·fullinit/training/JEDEC전체timing/ASICPHY/합성·STA/FPGA미검증. 전체backend는-Wno-fatal,guard만strictlint통과. 발행후hardreset rollback/pinquiet보장없음.
- **영향 · 후속**: V-DP53부분(한정AXI경로통과). 원본source11/자체7hash/15archive-wheel확인·suite간소스불변. 공유generator native4seed각1703write/read/modelcheck도통과. production기존RTL/FW/DM/FPGA불변·새quick없음(E82직전50/50 exit0 delta0과거근거유지). E85raw/JSON·문서/검증표xlsx/인계동시기록. push/merge/외부게시없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_ddr5_axi_e85.out; deepseek_ddr5_axi_diagnostics_e85.out; deepseek_ddr5_axi_native_regression_e85.out; deepseek_ddr5_guard_lint_e85.out; deepseek_ddr5_guard_define_lint_e85.out

### E86 실제 R0 DMA와 DDR5 controller/model 및 SRAM 통합 (2026-12-16)

- **목적**: A3 실제 descriptor 실행으로 양방향 memory transfer와 drain/소유권을 검증한다.
- **구성 / 명령**: 기준406251d/feature-deepseek-ddr5-dma. 기존R0frontend/transport와native_weight_store를 새 공통router/master선택RTL로 E85DDR5에 연결. controller/DRAMmodel/R0/SRAM 기존소스불변. C++는초기적재/독립oracle/readback.
- **결과 (측정값)**: 4seed 각CQ271/의도오류5/reset7/CQheld4607cycle/hostwrite196/read667/byte595968비교. 합계CQ1084/byte2383872·불일치0·모델ERROR/WARN0. 실제RTL변이8/8컴파일후exit1 의미오류검출. strict/SYNTHESISdefine subsystemlint0,공유AXI4seed회귀통과.
- **관찰**: COPY양방향16alignment/8length/4KiB/끝byte/scale,GATHER실DDRindex/ZERO/FENCE,실endpoint DECERR/SLVERR,prefix256,heldAR및acceptedSRAMwrite resetdrain. CQ마다실host ARVALID17cycle차단후재개1084회. DMAaccept burst각DDRR643/DDRW631/SRAMR627/SRAMW638(오류/취소포함). stop/quiet1cycle등록으로조합feedback제거. 강화host시험의관측카운터에추가hostread1반영후재검증.
- **의견 / 해석 (확신도)**: 한정A3기능통과. 다음A4 CPU/DM/boot/CSR/IRQ/FW로실명령제출/완료/오류복구연결.
- **정정 · 한계**: mem_ready는hostSRAM도gate,ready/permit하네스입력·consumer/decoderquiet1. 실제lease/연산/CPU/FW/chip/훈련/ASICPHY/CDC/물리격리/pinquiet/합성/STA/FPGA미검증. 전체Migenbackend Wno-fatal경고유지,strictlint는새subsystem범위.
- **영향 · 후속**: V-DP54부분. source11/26hash·추가취득0/누적12081477B. production불변·새quick없음(E82과거50/50근거). raw/JSON/문서/검증표xlsx동시기록. 로컬커밋만,push/merge없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_ddr5_dma_e86.out; deepseek_ddr5_dma_diagnostics_e86.out; deepseek_ddr5_dma_axi_regression_e86.out; deepseek_ddr5_dma_lint_e86.out; deepseek_ddr5_dma_define_lint_e86.out

### E87 실제 CV32E40P/DM/FW 제어와 DDR5 memory subsystem 통합 (2026-12-16)

- **목적**: A4에서 FW가 실제 R0 descriptor 제출/CQ IRQ처리/오류복구를 수행하는지 확인한다.
- **구성 / 명령**: 기준21f00cb/feature-deepseek-cpu-control. 새control/staticCPU-memorytop,기존CV32E40P FPUlat4/DM-JTAG·E86DMA/SRAM+E85DDRC/SimPHY/pinmodel. loader는fetch전RTLbootarray만적재. CPU32wordaperture가64bitDDR/SRAM으로변환. readyadmission random4seed.
- **결과 (측정값)**: 4seed CQ/IRQ각4(총16)·실제DECERR각1/reset각1·독립DRAM257byte각비교·SRAMword각1·ERROR/WARN0·JTAGhalt/DPC/resume각1·변이5/5검출
- **관찰**: bootready전progress·DMhalt/abstractDPC/resume·CPU DDR512B적재·unaligned257B왕복·CPUreadback·실DECERR/CQ·softresetepoch2/tag1COPY32. CQ/IRQ실handshake독립계수. READY조회와doorbell사이유실 seed7 prefail을pendingVALID유지로수정,동일seed7과복원변이검출. 초기FWtag4오류는기존tag1계약에맞춰수정. 주소변이는FW자체왕복비교만으로놓치나독립SRAMarrayoracle가검출.
- **의견 / 해석 (확신도)**: A4의한정실제CPU/FW제어경로통과. 다음은비행중DM/globalreset복구gate후실lease/decoder/consumer및연산연결.
- **정정 · 한계**: 단일staging/CPUalignedLW-SW계약. ready/permit하네스·실trainingdriver없음. 비행중ndmreset/globalreset원자복구·consumer/lease/R1attention/scheduler/모델/ASICPHY/CDC/STA/FPGA/성능미검증. 새controlbuild경고0이나전체core/DM/backend Wno-fatal경고유지;strictlint/합성아님.
- **영향 · 후속**: V-DP55부분,소스187/주요설치11hash·15archive/wheel확인·신규취득0/누적12081477B. E86image/prompt,raw/JSON/검증표xlsx/인계갱신. 기존production불변·새quick없음(E82과거50/50근거),로컬커밋/push없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_cpu_e87.out; deepseek_cpu_diagnostics_e87.out; deepseek_cpu_doorbell_prefx_e87.out; deepseek_cpu_tag_prefx_e87.out

### E88 DMA 비행 중 DM/global warm reset drain과 실제 CPU 재부팅 (2026-12-16)

- **목적**: ndmreset으로CPU bridge를즉시reset하는E87경계를분리해수락/제시거래의drain과epoch/cause/소유권재사용을검증한다.
- **구성 / 명령**: 기준f48552c/feature-deepseek-warm-reset. 새warmseq+CPUcontrol cold/warm분리·공통topgate. E85 controller/SimPHY/pinmodel·E86actualR0/SRAM·E87CPU/DM/JTAG/FW. 투명B/Rgate로실제응답보류,모의dataresponder없음. 추가다운로드0.
- **결과 (측정값)**: 4seed×14case=56실행·warmreset52회·저장byte71456비교·ACKproperty2848회·모델ERROR/WARN0·제어부unit90조건·실RTL변이4/4+unit조기flush변이검출·E87CPU4seed회귀통과
- **관찰**: idle/pendingdescriptor/DMAAR-R-SRAMW-DDRB-CQ/CPUAW-B-AR/실DM/겹침/pulse14case. accepted256Bprefix완료와다음256B보존,실bank/arraybyteoracle,epoch/count/cause,oldCQ/IRQ/staging폐기후FW재실행및JTAGhalt/DPC/resume. bridgequiet삭제변이는fabricquiet의중복보호로통과해검출실적에서제외하고pulse유실로교체했다. 초기staticDUTcontext종료abort는성공에서제외하고명시적context/model수명·threads1수정후최종exit0.
- **의견 / 해석 (확신도)**: 한정A4warmreset복구경계통과. 다음공통memory에실lease/decoder/consumer·R1attention연결. coldreset은livebus drain과다르므로externalisolationgate유지.
- **정정 · 한계**: 동기globalwarm입력·coldrst는외부bus/DDR격리전제. protocolfault등CPUhold는unit90근거이고실isolation복구아님. trainingFW/clockloss/physicalpinquiet/ASICPHY/CDC/RDC/STA/FPGA/wholemodel미검증. strictlint는새reset모듈만,전체core/DM/generatedbackend Wno-fatal경고.
- **영향 · 후속**: V-DP56부분·소스191/주요설치11hash·15archive/wheel확인·추가취득0/누적12081477B. CPU4seed회귀hash일치. production불변/새quick없음(E82과거50/50근거). raw/JSON/검증표xlsx/인계동시기록·로컬커밋/push없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_reset_e88.out; deepseek_reset_diagnostics_e88.out; deepseek_reset_cpu_regression_e88.out; deepseek_reset_unit_e88.out; deepseek_reset_unit_mut_e88.out; deepseek_reset_lint_e88.out; deepseek_reset_redundant_mut_e88.out

### E89 공통 SRAM native port를 DMA bridge·decoder·consumer가 arbiter로 공유 (2026-12-16)

- **목적**: E86 shell에서 quiet 1로 묶인 decoder/consumer 자리를 실제 arbiter+client halted로 바꾸기 전, 새 공유 store를 실제 decoder와 실제 SRAM으로 단위 검증한다.
- **구성 / 명령**: 기준b15eb5b/feature-deepseek-datapath-integration. 신규native_weight_store_shared(기존E69bridge+E70arbiter+E68SRAM)와 시험top. 기존native_weight_store·E86-E88소스불변. 실r0_fp4_decoder가x client, AXI는DMA, consumer client는TB구동. C++는자극과독립E4M3 oracle(float값→부호화)뿐. 추가다운로드0.
- **결과 (측정값)**: latency1/3/8×seed4=12실행전부통과. 실행당decode6(K32/64/96/512 및 동시scale읽기·permit0 write)·AXI약381burst·consumer260접근·STOP4회. strict -Wall/SYNTHESIS define lint경고0. RTL변이14/14검출. 미검출2종 기록.
- **관찰**: 1차는변이4종(CTRL_PENDING,CTRL_NATIVE_FAULT,DEC_GENERATION,DEC_STOP_VALID)을놓쳤다. 시작후dec_generation_i변경자극과응답보류중arb non-quiet검사를추가해CTRL_PENDING·DEC_GENERATION을검출했다. 남은CTRL_NATIVE_FAULT는응답주입, DEC_STOP_VALID는요청ready보류가필요해이시험으로는검출불가하여실적에서제외(DEC_STOP_VALID는E71 decoder unit변이목록에는있음, 이번에재확인안함). decoder in-place역순확장은실SRAM에서bank0-3 byte일치, scale bank불변.
- **의견 / 해석 (확신도)**: 한정단위통과. 다음은E86 shell의 native_weight_store를 shared로 교체하고 lease permit/generation을 연결해 E86-E88회귀를 재실행한다.
- **정정 · 한계**: E86 shell미연결. consumer는TB구동이며실r1_consumer/산술/결과저장경로없음. lease는시험입력으로대체. DDR→DMA→SRAM→decoder결합·warm reset합의·CDC/합성/timing/FPGA/전체모델미검증. generic SRAM, ECC/macro없음.
- **영향 · 후속**: V-DP57부분. production불변·새quick없음(E82과거50/50근거). 로컬커밋만,push/merge없음.
- **원본 데이터 (docs/experiments/raw/)**: deepseek_shared_store_e89.out

### E90 E86 shell에 shared SRAM store 연결(DMA 단독 client)과 permit 철회 의미 보존 (2026-12-17)

- **목적**: E89 shared store를 E86 shell의 native_weight_store 자리에 넣고 decoder/consumer는 비활성으로 두어, E86-E88 결과가 불변인지 확인한다.
- **구성 / 명령**: 기준3d1aca3/feature-deepseek-datapath-integration, 결과 커밋fecc87b. r0_ddr_sram_subsystem의 store를 shared로 교체(decoder/consumer allow=0, halted=1, 요청 valid=0), 세 runner 소스 목록에 shared store·r0_native_port_arb 추가. 실행 환경은 /tmp 소실 후 영구 경로에 고정 해시로 재취득(12083018B, 한도100MB, 해시 전부 일치). E86 DMA(--dma)·E87 CPU·E88 reset(--mutations)·E89 스위트 재실행.
- **결과 (측정값)**: 1차(arbiter dma_allow=dma_permit_i): E87/E88 통과, E86 DMA 4seed 전부 실패(CQ status=2 bytes=0, 기대2/256; prof/deepseek_ddr5_dma.cpp:277). 원인확인 실험: arbiter allow를 임시로 1 고정하면 E86 DMA 통과. 수정(dma_allow=dma_permit_i||!bridge_quiet) 후 E86 DMA 4seed(CQ1084·byte2383872·ERROR/WARN0)·E87 CPU 4seed·E88 4seed(56case·warm reset52회·byte71456·ACK2848·실RTL변이4/4)·E89 스위트(12실행 통과·변이14/14·lint0) 모두 통과.
- **관찰**: 기존 bridge는 permit을 burst 승인(AW/AR) 시점에 한 번 검사하고, 새로 끼운 arbiter는 word마다 검사해 승인된 burst 도중 permit 철회 시 나머지 word가 오류가 되었다. 실제 controller에서 permit이 burst 도중 내려가는 것은 오류 경로(poison_q: cq실패·arbiter native 오류·decoder 오류)뿐이고 이때 tile은 폐기된다. 정상 넘김은 lease의 publish/decoder_done이 bridge_quiet·!native_pending을, controller가 all_quiet(bridge·arbiter·backend)을 요구한다(코드 읽기). 수정은 bridge의 기존 quiet_o를 써 승인된 burst를 끝까지 허용하며 승인 시 거부된 burst는 native 요청을 내지 않는다.
- **의견 / 해석 (확신도)**: 한정 통과. 다음 통합 방향(E86 shell 확장 vs 검증된 controller 통합 top을 DDR5에 직접 연결)은 소유자 결정 대상이며 후자를 권고했다.
- **정정 · 한계**: decoder/consumer는 비활성 tie이며 실제 연결·lease 연결은 아직 없음. E86 DMA/E87 CPU 변이시험은 재실행하지 않음(--mutations 미사용, E88만 변이 포함). 넘김 안전성은 코드 읽기이며 시험으로 확인하지 않음. 변이 ‘dma_allow=permit만’의 검출은 위 1차 실패로 보였으나 별도 변이로 정식 등록하지 않음. 합성/timing/FPGA/전체모델 미검증.
- **영향 · 후속**: V-DP58부분. production불변·새quick없음(E82과거50/50근거). 병합은 PR #74로 소유자 계정이 수행(기록은 이후 별도 브랜치로 보강).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_shell_shared_e90.out

### E91 E86 shell에 실제 FP4 decoder 연결(lease 없이 외부 권한) (2026-12-19)

- **목적**: E89에서 따로 검증한 decoder+shared store를 E86 shell(DMA+DDR5 경로) 안으로 옮겨, DDR의 FP4 tile이 DMA→SRAM→decoder→SRAM→DMA→DDR로 한 경로에서 bit 일치하는지 본다.
- **구성 / 명령**: 기준 feature/deepseek-e90-records 9572598(main 0b8cc40 병합). shell에 decoder_allow_i/arb_generation_i/dec_*/arb_quiet_o 등 13포트를 덧붙이고(0이면 기존 동작) r0_fp4_decoder를 shell 내부에 둠. r0_cpu_memory_subsystem은 0으로 묶음. 새 시험 prof/deepseek_ddr5_decode.cpp(DMA 시험 파일을 main 이름만 바꿔 include)와 runner --decode. 외부 구동 순서: dma_permit 끄고 decoder_allow 켜고 시작, 완료 후 되돌림. 환경은 E90과 같은 영구 경로·고정 해시.
- **결과 (측정값)**: 기준 통과(seed1): decode5·거부5·soft reset1·job44·store바이트1347584 일치·decoder 읽기2432/쓰기4864(=4*K/2, 4*K, K합1216와 일치). 변이 9/9 검출. 회귀: E86 DMA 4seed ERROR/WARN0·변이8/8, E87 9실행 중 통과4/검출5, E88 8실행 중 통과4/검출4, E88 CPU 4/4, E89 12통과·변이14(미검출2는 기존과 같이 미인정) — 모두 E90 기준과 동일.
- **관찰**: (1) 거부 decode(권한 없음·generation 불일치·K=48/544/0)는 SRAM을 바꾸지 않고 error로 끝남. (2) shell soft reset은 DMA 쪽만 기다려 첫 사이클에 완료되고 store stop ACK는 reset 조건이 아님; decode 중 reset하면 decoder는 stop 펄스 후 4사이클 뒤 스스로 정지(fault 없음). 처음 시험은 ACK 필수로 가정해 실패했고, 진단 trace로 가정이 틀렸음을 확인해 시험을 정정. (3) bank 변이를 읽기·쓰기 동시에 ^1로 하면 0↔1,2↔3 치환이라 결과가 같은 등가 변이였음.
- **의견 / 해석 (확신도)**: 한정 통과. 다음(E92)에서 lease/controller가 reset 해제를 decoder halted에 묶어야 한다(현재 shell은 보장하지 않음).
- **정정 · 한계**: lease 미연결로 권한 전환 순서는 시험이 소유. decode 중 reset 시 4사이클 동작은 decoder 내부 stop 처리 덕이며 shell 보장이 아님. halted 변이는 이 시나리오에서 ACK가 나오지 않아 검출 불가라 제외. seed 1개. consumer/산술·합성/timing/FPGA/전체모델 미검증.
- **영향 · 후속**: V-DP59부분. production불변·새quick없음(E82과거50/50근거).
- **원본 데이터 (docs/experiments/raw/)**: deepseek_decode_e91.out

## 3. 판단 이력 (제가 드린 의견의 정정)

| 날짜 | 당시의 말 또는 추정 | 확인된 사실 | 기록 위치 |
|---|---|---|---|
| 11-23 | xsim 전체 칩이 DONE에 도달하지 못한 원인은 SRAM 초기화 누락이라는 추정 | 철회: 근거였던 trace 차이는 저장 응답의 의미 없는 값(Verilator 0 vs xsim x). 테스트벤치가 0 워드를 적재하지 않은 것은 보드 흐름과 다른 환경이라 고쳤지만 원인이라는 증거는 없음 | E04 |
| 11-23 | xsim 로그 "TB running 2000000"을 보고 정상 진행이라고 보고 | 오판: 단위가 cycle이고 정상 종료는 약 157,000 cycle이었다. 약 15시간 헛돎 | E04, 규칙 R2 |
| 11-23 | VFU의 n=1 같은 경계 시험이 확인되지 않았다 | 틀림: vfu/run_test.py가 7개 명령 모두에서 길이 1, 2, 8, 512와 무작위 1~512를 포함한다 | E05 이전 점검, 블록별 점검 시트 |
| 11-23 | FPU 시험 빈칸은 F2I, 비교, min/max, FMA | 정정: 펌웨어는 FMA, fmin, fmax를 쓰지 않는다(fw.dis 0건). 실제 빈칸은 SUB, F2I, 비교(fsub 36, flt 27, fcvt.w.s 1) | E05 |
| 11-23 | xsim FPU 결과 "rtl: 1402/3896" | 무의미: 낡은 결과 파일(1,402줄)을 읽음. 재실행으로 3896/3896 | E06, 규칙 R11 |
| 11-23 | axi_ext_rd 시험 실행 알림 "completed" | 시험이 돌지 못함: 빌드 폴더가 없어 빌드 실패였다. 출력을 확인하지 않았다면 통과로 오해할 뻔함 | E07 |
| 11-23 | TD=1 실패는 TD 범위(2의 거듭제곱) 문제라는 가설 | 지지됨: TD=1, 3, 6 모두 응답이 밀려 실패. 단, 내부 원인(포인터 폭)은 미확인 | E07 |
| 11-25 | V-G7 첫 실행(약 3시간 헛돎)에서 XSIM_PLUS="MAXCYC=600000"이 적용되었다고 가정 | 틀림: ~/bin/vivado가 cmd.exe로 Windows vivado를 실행하고 WSLENV가 비어 있어 환경변수가 전달되지 않는다. 상한이 없는 채 약 3시간(8,500만 cycle) 돌았다. 고침: run_xsim.sh가 plusargs.txt로 전달. 또한 장시간 실행에 시계 시간 상한과 실시간 출력이 없었고, 예상 시간(20분)에 진행 확인을 하지 않았다 | E13, 규칙 R2 |
| 11-26 | DM 합성 대기 작업이 크래시를 감지하지 못함 | Vivado가 합성 도중 비정상 종료했는데 대기 조건이 정상 종료와 프로세스 소멸만 보아 약 50분을 허비했다. 크래시 파일(hs_err), 로그 갱신 정지, 종료를 모두 감지하도록 고침(R13) | E14, 규칙 R13 |
| 11-27 | 재시도 스크립트의 "ATTEMPT 2 OK" 기록 | 틀림: 로그에 "== route" 문구가 있는지로 성공을 판정했으나 이 문구는 route_design이 실패해도 run_chip.sh가 출력한다. 실제로는 라우터 메모리 부족이었다. 이제 이번 시도보다 새로운 timing_route.rpt가 있어야 성공으로 기록 | E16, 규칙 R14 |
| 11-27 | 120 MHz 합성 대기 후 약 2시간 소비 | 시도 1이 Vivado 100분 멈춤. 대기 스크립트는 21:40에 정체로 끝났지만 알림이 늦게 와서 직접 확인하지 않고 기다렸다. 멈춤 감지(25분 무출력)를 재시도 스크립트에 넣음 | E16, 규칙 R14 |

## 4. 11-22 이전 실험

상세는 이 기록에 다시 옮기지 않았고 아래 문서와 원본 파일에 있다. 해당 문서에 빠진 세부가 있을 수 있다.

| 주제 | 상세 위치 |
|---|---|
| P1: 보드 통합, 타이밍 마진, 성능 측정 | docs/P1_REPORT.md |
| S5b: 가중치를 DDR에서 AXI4로 읽기, 지연 민감도, CRED 스윕 | acc/S5B_DDR_AXI.md, raw/sweep_ddr.txt |
| I1: int8 가중치(행별 scale), 정확도와 비트 일치 | w8/W8_I1.md, raw/w8_*.out |
| PS 연결 125 MHz 비트스트림(WNS +0.100, WHS +0.008) | docs/BOARD_BRINGUP.md 0절, raw/board*.out |
| 합성 타이밍 반복(OOC, 150 MHz 시도 포함) | raw/chip_ddr*_synth.out, raw/chip_on125_synth.out, raw/cpu_*.txt, raw/soc_v2.txt |
| 15M 모델 크기, 주소 맵 | docs/15M_ADDRESS_MAP.md, docs/size_model.py |
| row/bank DRAM 모델(영향 2% 이하) | sim_axi_ddr.cpp (상세 수치는 이 기록에 없음) |
| pre-tiled 가중치 GEMV | raw/tiled_verify.txt, w8/pretile.py |
| reproduce.sh 회귀 | raw/reproduce_quick*.out, raw/repro_*.txt |

## 5. 새 실험을 기록하는 방법 (규칙 R12)

1. 실험을 돌린 직후 `python3 docs/experiments/archive_raw.py`로 원본 출력을 보존한다(`.scratch`는 git에 올라가지 않는다).
2. `docs/experiments/experiment_log_data.py`의 `EXPERIMENTS`에 기록을 추가한다: 구성, 측정값, 관찰, 해석과 확신도, 정정과 한계, 영향, 원본 파일 이름.
3. 의견을 정정하면 `CORRECTIONS`에 추가한다.
4. `python3 docs/gen_verification_plan.py`로 이 문서와 엑셀을 다시 만들고 시험 코드와 같은 커밋에 넣는다.
