# DeepSeek Profile: 기존 RTL의 타일·행 접근 측정

작성: 2026-12-06. **정상 54/54회와 펌웨어 변이 3/3종 검출 완료**(E30, V-DP2). 기존 quick 회귀도 **50/50 OK, 종료 코드 0**으로 재확인했다(E31, [raw](experiments/raw/deepseek_quick_e31.out)).

후속 [P2 128 KiB 분할 시험](DEEPSEEK_128K_RESULTS.md)은 E32에 기록한다. 아래 E30 수치와 SRAM 제약 설명은 당시 1 MiB 구성에 관한 과거 결과다. 다중 query head의 KV 재사용은 두 시험 모두 아직 측정하지 않았다.

## 결론과 측정값

**현재 CPU word-read packing을 큰 gather의 해결책으로 삼기 어렵다.** 같은 64×512 연산에서 기본 DDR 조건의 연속 한 명령은 11,061 cycle, 행별 호출은 172,567 cycle, CPU packing 후 GEMV는 1,582,682 cycle이다. CPU packing 경로의 AXI 읽기량은 4배다. 임의 index를 burst로 공급하고 query head 사이에 KV를 공유하는 경로를 차기 구조의 요구사항으로 검토한다. 이것이 전체 모델의 최우선 병목이라는 뜻은 아니며, 실제 trace와 indexer 측정으로 우선순위를 확정해야 한다.

| 256×512 tile, DDR latency / B/cycle | FP32 engine cycle | W8 engine cycle | FP32/W8 cycle 비 |
|---|---:|---:|---:|
| 40 / 12.8 | 41,905 | 33,886 | 1.237 |
| 80 / 12.8 | 62,408 | 34,067 | 1.832 |
| 40 / 4.0 | 131,992 | 34,383 | 3.839 |

이 표는 GEMV busy 구간 비교다. 전체 firmware 구간은 CSV에 있다. 같은 MAC 수에서 W8은 scale을 포함해 132,096 B, FP32는 524,288 B를 읽었다. 기본 조건의 유효 MAC/cycle은 각각 3.868과 3.128이며 이론 peak 4 대비 약 96.7%, 78.2%다. 이는 load·scale·write와 stall까지 포함하는 엔진 처리율이며 MAC 레인의 실제 활성 cycle 카운터가 아니다.

| 64×512 row 접근, 40 / 12.8 | firmware cycle | engine cycle | CPU pack cycle(앞 열에 포함) | AXI read B |
|---|---:|---:|---:|---:|
| 연속 한 명령 | 11,061 | 10,993 | 0 | 131,072 |
| 불연속 행별 명령 | 172,567 | 168,256 | 0 | 131,072 |
| 불연속 CPU pack → SRAM GEMV | 1,582,682 | 8,901 | 1,573,713 | 524,288 |

행별 명령의 firmware 구간은 연속 경로의 약 15.60배이고 packing 경로는 약 143.09배다. packing 뒤의 GEMV만 보면 빨라 보이므로 copy를 제외해 성능으로 제시해서는 안 된다. 현재 CPU 경로는 4 B를 소비할 때마다 AXI 16 B beat를 읽는다. 이 4배는 AXI 전송량 비교이며 실제 DDR PHY의 전송 증폭을 측정한 값이 아니다.

연속/행별 경로의 외부 byte 수는 같지만 AR 개수는 1,086/7,232, beat/AR은 약 7.54/1.13이다. 가속기 read-line 카운터(SRAM 포함)는 8,704/40,960이다. 코드에서 XBUF는 명령마다 재적재되므로 64개 명령에서는 X 읽기도 반복된다. 단일 행 호출은 여러 출력 행의 파이프라인 병렬성도 활용하지 못한다. 따라서 이 차이를 순수 DDR 대역폭 부족으로 해석하지 않는다.

Engram 크기의 48×264 B copy는 기본 조건에서 **152,714 cycle**, 유용 byte 12,672 B에 AXI 50,688 B를 읽었다. 지연을 80으로 늘리면 279,434 cycle이다. 실제 Engram의 hash·dequant·projection·cache·선행 조회는 포함하지 않는다. 실제 lookup을 앞선 층과 겹칠 수 있다면 전체 token 지연 영향은 달라진다.

전체 54회는 [측정 CSV](../prof/deepseek_tiles_results.csv), source/binary hash와 조건은 [실행 metadata](../prof/deepseek_tiles_run.json), 원시 출력은 [E30 raw](experiments/raw/deepseek_tiles_e30.out)에 보관한다. 측정된 RTL의 기준 commit은 `c08b219`이며, 시험 당시 새 시험 소스는 별도 hash로 식별했다. Verilator 5.038, RISC-V GCC 13.2.0을 사용했다.

## 차기 구조에 반영할 요구사항과 미확인 조건

1. **행 단위 burst/gather 지원:** CPU가 모든 원소를 word load해 packing하는 경로를 피할 수 있어야 한다. 우선 row descriptor 또는 index-list 기반 전송을 요구사항으로 적는다. 이번 row는 FP32 2,048 B이므로 FP4 KV의 288 B row 성능으로 그대로 환산하지 않는다.
2. **128 KiB 안의 staging과 재사용:** 현재 64행 packing은 staging만 128 KiB다. 작은 행 묶음·double buffering·여러 query head의 KV 재사용을 함께 산정한다. 이번에는 그 구성의 동작·overlap을 측정하지 않았다.
3. **정밀도와 공급량을 함께 결정:** W8의 이득은 메모리 조건에 따라 1.24~3.84배였다. FP8/FP4 MAC·scale 비용은 별도 시험이 필요하다. dense W8이 전체 시간을 지배한다는 trace가 나오면 MAC 증설 우선순위가 올라갈 수 있다.

지금 확정한 것은 기존 경로의 비용과 지원 공백이다. 신규 DMA/gather RTL, 정수 레인, P5, 합성은 착수하지 않았다.

## 무엇을 측정하는가

DeepSeek 원본 모델을 실행하지 않고, 현재 `chip_axi_ddr_top`의 GEMV와 CPU 메모리 경로를 합성 입력으로 측정한다. FP32와 기존 W8(int8 weight/fp32 MAC)만 사용한다. FP8/FP4, expert routing, CSA2, quantizer, 임의 index gather DMA는 구현하거나 실행하지 않았다.

RTL·공용 펌웨어는 변경하지 않는다. 새 시험 펌웨어와 linker script는 `prof/deepseek_tiles.*`에 격리한다. 기존 quick 회귀는 별도 job으로 실행하며, 프로파일용 simulator는 전용 scratch build를 사용한다.

## 구성과 범위

- D2: 4 MAC lanes, CPU/ACC/VFU FPU latency 4, RUN 8, FIFO 256, XBUF/YBUF 512.
- DDR top 기본 파라미터: DDR 창 1 MiB, SRAM 1 MiB. 호스트 적재·덤프만 SRAM 첫 256 KiB로 제한하며, 시험의 코드·데이터·스택은 해당 영역에 들어간다.
- 이는 P2의 DDR 2 MiB/SRAM 128 KiB 전체 모델 배치 시험이 아니다. 특히 64×512 FP32 CPU packing은 staging만 128 KiB를 사용하므로 128 KiB SRAM 구성에는 추가 분할이 필요하다. 이번 결과로 그 구성의 면적·timing·전체 실행 가능성을 주장하지 않는다.
- fixed-latency DDR 모델: latency 40/80 cycle, sustained bandwidth 12.8/4 B/cycle, outstanding AR 8, MAXB 16, CRED 48. row/bank 모델과 cache는 사용하지 않는다.
- 형상 18종 × 메모리 조건 3종 = 54회. 서로 다른 workload군의 결과를 합산해 전체 모델 token/s로 환산하지 않는다.

## 자극과 비교 경로

| 군 | 자극 | 비교 |
|---|---|---|
| GEMV tile | M×N=64×128, 16×512, 64×512, 256×512 | FP32와 W8, 각각 한 명령 |
| selected row | 256개 FP32 source row 중 64개, row당 512원소 | 연속/stride 4/고정 seed의 정렬된 불연속 index |
| 접근 방법 | regular stride 한 명령, 선택 행마다 한 명령, CPU packing 후 SRAM GEMV | regular stride 경로에는 임의 index가 입력되지 않음 |
| Engram 크기 copy | 512개 row 중 48개 ×264 B | 불투명한 packed byte의 CPU copy만, lookup hash·dequant·projection 제외 |

실제 expert ID나 attention index trace를 사용하지 않는다. 불연속 index의 seed는 17이다. fixed-latency 모델에서 주소 국소성에 따른 실제 DRAM row miss나 cache 이득은 측정할 수 없다.

FP32/W8 데이터는 같은 값이 되도록 구성한다. 가중치는 정수/32, 활성값은 정수/16이며 host는 정수 누적 후 /512로 기대값을 만든다. 테스트 범위에서 모든 중간 합이 FP32로 정확히 표현된다. 따라서 주소·전달·연산 길이의 오류를 검출할 수 있지만 일반적인 반올림·overflow·NaN 검증은 아니다.

W8 scale은 DDR에 배치한다. 기존 엔진의 LOADS 경로도 그 명령의 external-weight routing을 따르므로, external 가중치와 scale을 서로 다른 메모리 경로에 둘 수 있다고 가정하지 않는다.

## 측정·검증 기준

- `firmware_cycles`: 명령 발행/packing/상태 확인을 포함하는 구간. 초기 PS 적재와 종료 후 dump 제외.
- `engine_cycles`: GEMV LAST_CYCLES의 합. 누적 GEMV busy 카운터와 일치해야 한다.
- `pack_cycles`: CPU copy 구간. kind 2의 전체 firmware 구간에 포함된 값이므로 다시 더하지 않는다.
- AXI bytes: simulator의 실제 R beat 수 ×16 B. 유용 데이터, W8 scale, SRAM read line, CPU read를 구분한다.
- 모든 출력 byte와 뒤의 8개 sentinel을 검사한다. Engram copy는 목적지 전체 byte와 guard를 검사한다.
- DONE marker·AXI 오류·가속기 상태·명령 수·예상 외부 read line/beat 수를 검사한다. 덤프는 매 실행 전에 삭제한다.
- 주소, N 길이, sentinel을 바꾼 펌웨어를 각각 실행해 올바른 이유로 실패해야 정상 sweep에 진입한다. RTL 변이는 아니다.
- `metadata.json`에 source/binary hash, 기준 commit, 메모리 가정, 완료 여부를 기록한다. 완료되지 않은 결과는 부분 결과다.

## 재현

새 scratch 디렉터리를 만들고 아래의 `<run>`을 그 상대 경로로 치환한다. `CCACHE_DIR`와 `CCACHE_TEMPDIR`는 쓰기 가능한 세션 전용 경로를 지정할 수 있다. 전역 cache가 읽기 전용이면 compiler cache만 scratch 또는 임시 폴더로 옮긴다.

```sh
MDIR=<run>/obj LOG=<run>/build.log TOP=chip_axi_ddr_top ./build_sim.sh
python3 -u prof/check_deepseek_tiles.py --sim <run>/obj/Vchip_axi_ddr_top --out <run>/suite
```

장시간 실행은 timestamp 로그·PID/세션 핸들을 보관한다. `suite/suite.complete`와 `suite/sweep/metadata.json`의 완료 여부를 확인하고, 일부 PASS 출력만 보고 전체 통과로 판정하지 않는다. `results.csv`의 수치는 해당 simulator/config와 함께 해석한다.
