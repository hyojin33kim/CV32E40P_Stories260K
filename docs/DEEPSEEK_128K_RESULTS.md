# DeepSeek Profile: P2 128 KiB 구성의 분할 packing

작성: 2026-12-06. **P2 정상 24/24, 펌웨어 변이 4/4 검출, legacy 호환 3/3 통과**(E32, V-DP3). E30의 1 MiB SRAM 시험을 P2 용량의 component 시험으로 확장했다. 신규 RTL·P5·V-G6 작업은 아니다.

## 결론과 측정값

**분할 staging을 사용하면 이 합성 커널은 P2의 실제 128 KiB 주소 공간에 들어간다. 단일 query에서 CPU copy가 병목인 점은 그대로다.** 계측 기준으로는 16행·32 KiB를 권고한다. 32행·64 KiB 대비 전체 시간 차이가 기본 조건에서 약 0.09%이기 때문이다. 이 권고는 현재 CPU packing 경로에 한정한다. DMA/다중 head 재사용으로 copy 비용이 줄면 32행 이상 묶음의 가치를 다시 측정해야 한다.

| 64행 처리: chunk | staging KiB | GEMV 호출 | firmware cycle(lat 40) | firmware cycle(lat 80) | engine cycle |
|---:|---:|---:|---:|---:|---:|
| 1 | 2 | 64 | 1,776,367 | 3,087,087 | 164,736 |
| 4 | 8 | 16 | 1,649,359 | 2,960,079 | 41,616 |
| 16 | 32 | 4 | 1,617,559 | 2,928,279 | 10,836 |
| 32 | 64 | 2 | 1,616,099 | 2,926,819 | 9,546 |

64행일 때 모든 chunk의 유용 데이터는 131,072 B, AXI 읽기는 524,288 B로 같다. 16행의 copy는 1,606,372 cycle로 전체의 약 99.3%다. 분할은 용량과 engine 효율을 개선하지만 CPU의 word 읽기를 burst로 바꾸지는 않는다.

| 65행: chunk | 호출 수 | 마지막 행 수 | firmware cycle(lat 40) | firmware cycle(lat 80) |
|---:|---:|---:|---:|---:|
| 1 | 65 | 1 | 1,804,122 | 3,135,322 |
| 4 | 17 | 1 | 1,677,112 | 3,008,312 |
| 16 | 5 | 1 | 1,645,312 | 2,976,512 |
| 32 | 3 | 1 | 1,643,852 | 2,975,052 |

모든 65행 사례에서 AXI read 532,480 B, 출력 65개와 guard가 일치했다. 64행에서 65행으로 증가하면 한 행의 데이터와 마지막 작은 GEMV 호출 비용이 추가된다.

현재 단일 query에서 바로 쓸 경로만 비교하면 행별 GEMV(기본 172,632 cycle)가 CPU pack16(1,617,559 cycle)보다 빠르다. 따라서 16행 packing을 현재 소프트웨어의 성능 개선책으로 추천하는 것은 아니다. 16행은 작은 staging을 이용한 후속 dataflow/DMA 비교의 기준점이다.

head 재사용에 대한 **계산 가정**: copy 1회 + 같은 staging으로 R회 GEMV가 가능하고 query/중간값·spill 비용이 추가되지 않는다고 단순화하면, `1,606,372 + R×(1,617,559−1,606,372)`와 `R×172,632`의 교차점은 약 R=10이다. 이는 실행한 다중 head 결과가 아니다. 실제 QK/AV 순서와 128 KiB 안의 query/score/누적값을 포함하는 다음 시험에서 확인해야 한다.

전체 수치는 [CSV](../prof/deepseek128_results.csv), 빌드·source hash와 조건은 [metadata](../prof/deepseek128_run.json), 출력은 [E32 raw](experiments/raw/deepseek128_e32.out)에 보관한다. 측정 RTL 기준은 `1308a4a`, Verilator 5.038/RISC-V GCC 13.2.0이다. legacy 세 사례의 engine cycle은 E30과 같고, firmware cycle의 1~2 cycle 차이는 시험 펌웨어 변경 범위이므로 과거 CSV를 덮어쓰지 않았다.

## 목적과 범위

기존 RTL의 DDR 창 **2 MiB**, SRAM **128 KiB** 파라미터에서 합성 KV 행 접근이 실제 주소 공간에 들어가는지 확인한다. CPU가 packing하는 행 묶음 크기를 1·4·16·32로 바꿔 staging 용량과 명령 발행·GEMV·copy 비용을 분리한다.

source는 FP32 256행×512열 중 고정 seed 17로 고른 64행 또는 65행이다. 65행은 마지막 나머지 묶음 검증용이다. 실제 DeepSeek index trace·FP4 KV·전체 모델의 동시 SRAM 사용량은 측정하지 않는다.

## 주소 공간 예약

| 구간 | 주소 | 예약 크기 | 사용 |
|---|---|---:|---|
| staging | 0x200000..0x20ffff | 64 KiB | 최대 32행×512×4 B, 같은 버퍼를 순차 재사용 |
| scratch/control words | 0x210000..0x213fff | 16 KiB | staging guard, X, Y, index, 결과, 설정 |
| linker CTRL | 0x214000..0x21ffff | 48 KiB | .rodata/.data/.bss와 stack, stack 여유 4 KiB linker assertion |

합계 128 KiB다. `X=0x210100`으로 두어 최대 staging 뒤의 32 B guard와 분리한다. W8 scale은 external-weight routing과 같은 DDR 경로인 `0x0f0000`에 둔다. imem은 별도의 기존 16 KiB다. 위 값은 예약 주소 공간이며 실측 peak liveness가 아니다.

staging은 묶음당 2/8/32/64 KiB다. double buffering이나 copy/GEMV overlap은 구현하지 않았다. 64행 전체를 한 번에 staging하는 입력은 거부한다.

같은 KV를 여러 query head가 공유하면 packing을 재사용할 여지가 있다. 단일 query에서 CPU packing이 느리다는 사실만으로 다중 head 경로의 우열을 확정하지 않는다. query/score/누적값 저장과 spill, head별 X 적재, QK와 AV의 실행 순서를 포함하는 별도 측정이 필요하다.

## 검증 구성

- 12종 × DDR latency 40/80 = 24회. bandwidth 12.8 B/cycle, OUT 8, row/bank와 cache는 꺼 둔다.
- 8개 분할 사례: 64/65행 각각 chunk 1/4/16/32. 대조군은 연속 GEMV, 행별 GEMV, W8 타일, Engram 크기 CPU copy다.
- 명령 수는 `ceil(D/chunk)`여야 한다. 모든 출력·output guard·staging guard·DONE/AXI 상태·busy/line/beat를 확인한다.
- 주소/N/output sentinel/staging overrun의 펌웨어 변이 4종을 먼저 검출해야 정상 sweep을 실행한다.
- legacy 배치의 FP32 타일/행별 접근/W8 세 사례를 따로 실행해 공통 harness 변경의 호환성을 확인한다. E30 수치는 당시 source hash의 과거 결과로 보존한다.
- 실행 전에 Verilator `__verFiles.dat`의 15개 `-G` 파라미터를 검사한다. 잘못된 SRAM/DDR 용량·D2 설정과 오래된 metadata의 재사용을 거부한다.

## 재현

새 scratch 디렉터리를 만들고 `<run>`을 상대 경로로 치환한다. 아래 build는 기존 RTL의 파라미터 선택이며 합성이 아니다. compiler cache가 읽기 전용이면 세션용 `CCACHE_DIR`/`CCACHE_TEMPDIR`를 사용한다.

```sh
TOP=chip_axi_ddr_top DDR_WIN=2097152 SRAM_LINES=8192 MDIR=<run>/obj LOG=<run>/build.log ./build_sim.sh
python3 -u prof/check_deepseek_tiles.py --p2 --sim <run>/obj/Vchip_axi_ddr_top --out <run>/suite
```

E32에서는 E31 quick이 빌드한 `obj_axi_ddr_p2`를 사용하고 그 binary hash와 파라미터를 확인한다. 이번 변경은 Profile용 C/Python/linker에 한정한다. 전체 quick은 재실행하지 않으며 E31의 50/50은 기준 RTL의 이전 실행 근거로 유지한다. 이번 focused 시험 결과와 섞어 새 quick 통과로 표시하지 않는다.

후속 E33의 query/softmax/AV/normalize/output 및 score spill 포함 실측은 [DEEPSEEK_HEAD_REUSE_RESULTS.md](DEEPSEEK_HEAD_REUSE_RESULTS.md) 참고. 위 R≈10은 QK-only 계산 가정으로 유지하며 E33의 전체 경로 실측과 구분한다.
