# DeepSeek SRAM 수명·포트·backend — 로드맵 3번

2026-12-15. 기준 `1a1aa09`, 로컬 `feature/deepseek-sram-foundation`.
**현재 진행 범위는 선택 역할 장부와 공통 native weight SRAM backend의 기능 검증이다.**
전체 chip SRAM peak, 16~128MB 제품 용량 선택, 실제 ASIC macro/ECC/STA 완료를 뜻하지 않는다.

## 1. 권고 구성과 확인된 차이

- 최초 기능 통합은 DMA→FP4 decode→matrix consumer가 같은 weight bank를 순차 독점하는 기존 lease 계약을 유지한다.
- native 저장체는 4×8KiB weight +256B scale, bank당32bit request/response다. scale도11bit word 주소를 끝까지 검사한다.
- attention은 현재 E80 per-head online64의 named arrays를 별도 장부로 둔다. 과거 E43 group8 2-pass buffer와 중복 가산하지 않는다.
- SRAM16/32/64/128 MB 및 MB/MiB 옵션을 모두 남긴다. 남는 주소 공간을 실제 cache 용량이나 model 수용 증거로 승격하지 않는다.
- ECC/port/latency는 실제 macro 자료 전까지 미정이다. generic backend는 ECC 없는 기능 기준이다.

기존 `acc/sram_dp.sv`는 합성 시 `xpm_memory_tdpram`을 사용하는 FPGA binding을 포함한다.
따라서 그 파일을 그대로 ASIC 공통 저장체라고 부르지 않는다. 기존 timing/보드 경로는 바꾸지 않고,
이번에 FPGA primitive 없는 별도 native backend를 추가했다. macro binding은 후속으로 분리해야 한다.

## 2. 수명·용량 장부

[생성기](../prof/deepseek_sram_foundation.py)는 E43 `qo_logits_external/group8/M16/1buffer/1copy/aux유지`
수명 제안을 출발점으로 삼는다. E43 전체 모델 실행을 재현한 것이 아니다.
범위는 제안된 decode 한 token의 선택 역할이다. prefill·batch 확장·speculative/MTP 실행의 SRAM peak는 포함하지 않는다.

1. 과거 `weight_*`, matrix partial, 2-pass attention staging/score/sum/continuation/query/AV 역할을 제거한다.
2. 나머지 shared tensor의 event lifetime을 보존하고 64B 정렬로 재배치한다. 같은 pool에서 수명이 겹치면 주소 재사용을 금지한다.
3. 현재 weight storage와 E80 named arrays, E79 snapshot·math raw/total은 독립 pool로 예약한다. 이들 사이 phase alias를 가정하지 않는다.
4. code64KiB, command/CQ32개, TP payload2벌은 제안 예약으로 별도 계상한다. 실제 boot FW·queue·TP 구현 크기가 아니다.

| Pool | 선택 span (B) | 포함 범위·상태 |
|---|---:|---|
| shared | 224112 | E43의 잔여 tensor·persistent carry·control/stack/guard 가정. E80에서 제거한 2-pass 역할 제외 |
| weight | 33024 | 4×8192B+scale256B. FP4 compact는 같은 weight bank 안에서 확장하므로 raw tile을 다시 더하지 않음 |
| attention | 72576 | E80 KV65536 +query1024 +output1024 +indices2560 +AV2048 +score256 +prob128 |
| matrix | 2560 | E79 named snapshot2304 +E78/E79 math raw/total256. 기타 control/consumer state 전체를 센 값 아님 |
| code | 65536 | 1번 주소맵의 code 예약. 기존 IMEM16KiB나 실제 DeepSeek FW 크기와 구분 |
| control | 8192 | 제안 command32×192B+CQ32×64B. MATRIX_JOB·CPU queue 구현 증거 아님 |
| TP | 40960 | 제안 FP32 payload20480B×2. handoff 시간에 따른 전체 TP workspace는 별도 |
| **선택 역할 합계** | **446960** | **62개 역할의 pool span 합. whole-chip SRAM peak·제품 용량 확정 아님** |

[역할/주소/수명 CSV](../prof/deepseek_sram_roles.csv), [용량8안 CSV](../prof/deepseek_sram_options.csv),
[요약 JSON](../prof/deepseek_sram_summary.json), [검사 기록](../prof/deepseek_sram_review_run.json).
pool의 offset0은 서로 다른 저장 영역이다. 이 offset을 그대로 CPU 주소나 SRAM macro 좌표로 쓰지 않는다.

### 공유 DDR handoff에 따른 조건부 추가 보존량

E75의 conservative transport 모델을 새 장부와 연결한 [40행 민감도 CSV](../prof/deepseek_sram_handoff_sensitivity.csv)를 제공한다.
E81의 TP payload2벌40960B를 먼저 빼고 E75의 양쪽 이웃3역할씩 `6P`로 교체한다. 두 예약을 단순 가산하지 않는다.
`P=20480B`, 소비율 `B=89.6GB/s`(DDR pair raw112GB/s×효율80% 가정), peer dwell0에서:

```text
fixed_selected = 446960 − 40960 = 406000 B
blackout       = 2h + P/B
prefetch       = ceil(B × blackout)
required_named = fixed_selected + 6P + prefetch
```

| 편도 h 가정 | required named B | 16MB/MiB 선택 역할 fit | 의미 |
|---|---:|---|---|
| 0µs | 549360 | 둘 다 fit | 이상적 지연0 민감도 사례, 실제 h=0이라는 뜻 아님 |
| 1µs | 728560 | 둘 다 fit | 미실측 입력 |
| 10µs | 2341360 | 둘 다 fit | 미실측 입력 |
| 100µs | 18469360 | 둘 다 초과 | 이 가정에서32MB/MiB 이상은 named 역할만 fit |
| 1000µs | 179749360 | 128MB/MiB도 초과 | 이 소비율을 계속 유지하려는 조건 자체를 재검토해야 함 |

실제 consumption·handoff·peer dwell·compute overlap·전체 runtime state는 미확인이다.
89.6GB/s를 새32bit SRAM endpoint의 처리율로 주장하지 않는다. 소비율이 낮아지거나 stall을 허용하면 보존 요구가 달라진다.
실제 `h_min/h_max=null`, PHY/whole-chip fit은 false로 남긴다.32MB를 선택하거나 전체 chip 수용을 보증한 결과가 아니다.

각16/32/64/128 MB/MiB 옵션에 selected span을 빼서 `remaining_unassigned_bytes`를 제공하지만,
이는 전체 chip 여유 용량을 측정한 값이 아니다. full Q/O/logits 외부화, 후보-only index,
expert 직렬화, serial attention 등의 제안이 바뀌면 다시 산정한다.

### 아직 포함 범위를 닫지 못한 저장 역할

| 항목 | 남은 일 |
|---|---|
| 전체 RTL state | E78 consumer snapshot 등 모든 control/flop/FIFO와 동시에 존재하는 복사본 전수 분류 |
| FW/boot | 실제 DeepSeek code·stack high-water·heap·예외 context·DM/debug 접근 |
| scheduler/ABI | 실제 queue depth·region/ownership table·DMA pending·completion·error metadata |
| KV/index/lookup | 실제 model trace·shard·tier·ring/append/carry 및 cache replacement 상태 |
| TP | 실제 collective FP 연산·호출 빈도·payload·handoff h·backpressure에 따른 보존 수명 |
| macro | port 수·aspect ratio·bank 내부 fragmentation·repair/spare·ECC/checkbit·clock/power domain |
| workload 확장 | prefill·batch>1·speculative/MTP·병렬 expert/head의 추가 tensor와 공존 수명 |

따라서 446960B만 보고 SRAM16MB 제품안을 확정하지 않는다. 지금 선택하지 않아도 포트 기능 검증은 진행할 수 있다.

## 3. 공통 native port 계약

| 항목 | 계약 | 현재 구현/제약 |
|---|---|---|
| 요청 | bank one-hot valid/ready, word11, write, wdata32, be4 | shared command bus. multihot은 sticky protocol fault로 신규 admission 금지 |
| 읽기 | handshake된 word의32bit를 response로 반환 | bank 내부 요청 시점의 synchronous read. 읽기 전 초기화는 caller 책임 |
| 쓰기 | BE가1인 byte만 commit. BE0은 no-op | commit은 request 수락 edge, response는 그 이후 latency 계약에 따라 반환 |
| 완료 | rsp_valid/ready, data32/error | write도 response를 소비해야 완료. backpressure 중 payload/error/valid 유지 |
| 범위 | weight word0..2047, scale0..63 | scale64..2047은 error, no write/no alias. 상위 주소 bit 검사 후 index 축소 |
| 동시성 | bank마다 한 요청/held response | 같은 bank는 response 소비 다음 cycle에 재수락. 기존 arbiter는 전체 한 word씩 직렬화 |
| latency | parameter `READ_LATENCY>=1`, ready가 계속1일 때 요청 handshake→최단 응답 handshake까지의 clock 수 | L=1이면 수락 edge 직후 valid를 제시하고 다음 edge에 응답 소비 가능. L=3이면 수락 후3번째 edge에 최단 소비. generic1/3/8 시험, 실제 macro latency/BW 수치 아님 |
| reset | controller state만 reset, memory array 초기화 안 함 | outstanding을 없애므로 hard reset 전 외부 drain/isolation 필수. warm reset에 묶지 않음 |
| quiet | outstanding·현재 offered request·protocol fault가 모두 없음 | backend quiet만으로 R0 CQ·lease·DDR·전체 chip drain 완료로 판정하지 않음 |
| ECC | 현재 없음. bounds/protocol error만 반환 | 향후 UE→error, CE 관찰 CSR·scrub·partial write 절차 별도 설계 |

구현 파일:
- [sram_word_port.sv](../acc/deepseek_mem/sram_word_port.sv): reset 없는 memory array·byte write·latency·held completion.
- [native_weight_sram.sv](../acc/deepseek_mem/native_weight_sram.sv): 5-bank 저장체·one-hot guard·quiet.
- [native_weight_store.sv](../acc/deepseek_mem/native_weight_store.sv): 기존 E69 AXI→native bridge와 새 저장체를 실제 연결한 subsystem.

이 backend는 합성 가능한 generic array 표현이다. 특정 FPGA BRAM/URAM 또는 ASIC SRAM macro가
실제로 추론·배치됐다는 증거는 없다. AXI slave→bridge→SRAM 연결까지 이번에 검증하며,
R0 전체 frontend/CQ·R1 consumer/native arbiter·CPU와의 연결은 5번 통합 작업이다.
`dma_permit`은 주소 수락 시점에 검사한다. 이후 permission을 내리는 것으로 이미 받은 거래를 취소하지 않는다.
상위 lease는 native/AXI 완료까지 유지하고 stop/drain을 수행해야 한다.

## 4. ECC·포트 선택 시 주의

| 검토안 | 장점 | 닫아야 할 조건 |
|---|---|---|
| ECC 없음 | 현재 기능 기준과 단순 byte enable 유지 | 제품 신뢰성 요구를 만족한다는 결론 아님 |
| 32bit 단위 SECDED | 32bit native word와 정렬 | 일반적인 Hamming SECDED는32data+7check. byte write마다 parity 재계산/원자 RMW 필요 |
| 64bit 단위 SECDED | 일반적인64data+8check 단위로 검토 가능 | 32bit/byte write의64bit RMW·다른 half 접근 중재·UE 시 쓰기 정책 필요 |

checkbit 산술을 macro 면적 증가율로 바로 환산하지 않는다. 실제 제공되는 macro 폭/port와 repair 기능이 필요하다.
ECC 초기화 전에 미기록 word를 읽으면 올바른 codeword가 아니다. boot scrub/valid state와 reset 의미를 함께 정해야 한다.
향후 variable latency를 fixed1cycle로 가정하지 않도록 ready/valid를 유지한다. response 전 실제 commit/UE 판정 완료가 필요하다.

## 5. 이번 검증과 한계

역할 장부 검사는 독립 live-pair 겹침/단위/합계를 확인하고 KV 크기·scale 누락·MB/MiB 혼동·허위 fit·pool 합계·과거 장부 중복의
소스 변이6종을 검출한다. 추가로 blackout 시간 누락·TP 중복 가산·unknown h=0 대체·허위 PHY qualification의4종을 검출해 총10종이다.
live overlap 오류도 거부한다. 실제 model schedule/PHY 검증이 아니다.

native RTL 시험은 latency1/3/8×seed4, 실행당836거래로 byte write/no-op·경계 word·held response 중 동일 bank READY=0·scale 상위 주소 error·
bank 분리·5-bank 동시 pending/역순 response 소비·drained reset 후 내용 보존·multihot fault를 검사한다.
AXI joint는 latency1/3×seed4, 실행당116 read transaction으로 SIZE0..4·16beat burst·W-before-AW·BE·held B/R·STOP/drain·
scale extent/64bit low alias DECERR·permission SLVERR 및 오류 후 data 보존을 검증한다.
BE/주소 guard/response hold/AXI quiet 변이는 실제 functional failure만 검출로 센다.
최종 실행 수치와 상태는 [RTL JSON](../prof/deepseek_native_sram_run.json) 및 raw에 기록한다.
최초 mutation BE/GUARD와 기존 bridge ADDR32 변이 build는 unused input lint로 중단돼 검출로 세지 않았다.
최종 시험은 byte-enable 회전·경계 off-by-one·held response 유실·AXI quiet 조기 판정의 functional failure를 검사한다.

```sh
python3 prof/check_deepseek_sram_foundation.py
python3 acc/deepseek_mem/tb/run.py
```

미검증: ASIC macro/ECC/CDC·SoC/R0/R1 실제 연결·synthesis/STA/area/power·FPGA/전체 모델 성능.
기존 production `sram_dp`·CPU/DM/GEMV/VFU/firmware와 FPGA top은 변경하지 않았다.
기존 production `CCACHE_DISABLE=1 ./reproduce.sh quick`은 **50/50 OK·exit0·보고 cycle delta0**다.
[production 회귀 raw](experiments/raw/deepseek_sram_quick_e82.out)는 새 SRAM subsystem의 SoC 통합 시험과 구분한다.

## 6. 다음 단계

3번의 기능 기준과 선택 장부를 마련했으며 SRAM 제품 용량/macro/port/ECC 최종 동결은 남겨 둔다.
다음 순서는 [4번 DDRC/PHY 자료·지원 gate](DEEPSEEK_DDR_PHY_READINESS.md)다.
후속 소유자 결정에 따라 [DDR5 controller/model chip simulation](DEEPSEEK_DDR_VALIDATION_STRATEGY.md)을 우선하고 DDR4 FPGA로 공통 core를 검증한다.
실 IP 자료가 없으면 physical sharing 지원·clock/refresh/context·h를 임의로 채우지 않지만, 기능 통합을 중단하지 않는다.
공통 SRAM backend가 있다고 chip 전체 RTL이 통합된 것은 아니다.
