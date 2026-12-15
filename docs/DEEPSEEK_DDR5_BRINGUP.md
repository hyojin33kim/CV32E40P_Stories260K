# DDR5 controller/model 로컬 bring-up — E83

**후속 E84:** [native 검증과 PHY simulation 보정](DEEPSEEK_DDR5_NATIVE_VALIDATION.md). 아래 실패는 E83 당시의 원본 기록이며, 현재 실행 코드/상태는 E84와 결과 JSON을 따른다.

2026-12-15, 기준 `9e7daa9`, `feature/deepseek-ddr5-smoke`.

**취득·격리 설치·Verilog 생성·Verilator 실행 완료. A2 read/write는 실패했고 chip 연결은 아직 하지 않았다.**
상용/ASIC DDR5 controller 선정이나 기능 검증 완료로 해석하지 않는다.
소유자는 고정 revision 3개와 최소 Python 의존성의 총 다운로드 100MB 이내 취득·전용 `/tmp` venv 설치·실행을 승인했다.
실측 수신량은 PyPI JSON까지 **12,081,477 bytes**다. 원본 소스·패키지·생성 RTL·빌드는 저장소 밖에 있다.

## 고정 소스와 실행 경계

Antmicro rowhammer-tester의 submodule 기준 revision은 `9e0561b3359c0532e31dc3a3c512214114627a62`다.
상위 프로젝트 전체는 받지 않았다. 다음 세 archive만 취득했다.

| 패키지 | 저장소 | 고정 revision |
|---|---|---|
| Migen | [m-labs/migen](https://github.com/m-labs/migen/tree/0fb91737090fe45fd764ea3f71257a4c53c7a4ae) | `0fb91737090fe45fd764ea3f71257a4c53c7a4ae` |
| LiteX | [antmicro/litex](https://github.com/antmicro/litex/tree/eadfa2f24ec5a6ab7130d96e3eade73239319452) | `eadfa2f24ec5a6ab7130d96e3eade73239319452` |
| LiteDRAM | [antmicro/litedram](https://github.com/antmicro/litedram/tree/0f1592b3534dc2b8ae74c9bf3151c777ba24b49a) | `0f1592b3534dc2b8ae74c9bf3151c777ba24b49a` |

각 archive와 wheel 12개의 SHA256/버전은 [source lock](../prof/deepseek_ddr5_sources.json)에 있다.
실행 시 15개 digest와 설치된 controller/DFII/SimPHY/DRAM model 파일 4개의 원본 일치를 확인했다.
Python 3.12의 전용 venv, 기존 Verilator 5.038·C++ compiler를 사용했다. `pip check` 통과.
LiteEth·VexRiscv·새 Verilator·모델 weight·FPGA tool은 취득하지 않았다.
setuptools/wheel/packaging, pyserial, requests와 그 의존성, param, PyYAML, colorama만 wheel로 설치했다.
소스 설치는 `--no-index --no-deps --no-build-isolation --use-pep517`로 수행했다.
초기 editable 설치는 setuptools의 nested build-isolation 때문에 실패해 일반 wheel build/install로 전환했다.

| 구성 요소 | 실제 연결/확인 | 남은 제한 |
|---|---|---|
| DDR5 controller | `LiteDRAMCore`: controller + DFIInjector + crossbar | Migen generator 구현. 최종 ASIC controller 채택·합성·DFI 호환성 미확정 |
| PHY | `DDR5SimPHY`를 거쳐 CA/CS/CK/DQ/DQS 신호 연결 | simulation 전용. ASIC PHY/IO macro가 아님 |
| DRAM | `DDR5SDRAMSimulationModel`, command FSM + bank memory | BL8/16만 지원, BL32 미지원. 독립 vendor model이 아님 |
| 테스트 입력 | native 64bit port, 독립 C++ expected-value 비교 | chip AXI128/주소64 adapter·CPU/FW·DMA/SRAM 미연결 |
| 초기화 | MR 사전설정, FSM stage7·1N, CL22/CWL20 | reset/MRW/ZQ/CSCA/data training을 실행한 검증이 아님 |
| geometry | x8, 1 rank/channel, 32 banks × 4096 rows × 1024 columns = 128MiB fixture | 전 용량 접근 시험 아님. 실제 DRAM 제품 용량 증명 아님 |
| timing/refresh | controller refresh 켬, 모델 command 검사와 오류 로그 수집 | 상위 예제의 `DFITimingsChecker`는 import만 있고 실제 인스턴스 없음. JEDEC timing 전 항목 증명 아님 |

SimPHY의 Xilinx 명칭 FIFO는 이 pin의 소스에서 behavioral Memory 기반이다. common ASIC RTL에 이 simulation PHY를 넣지 않는다.
루트 license/주요 구현의 BSD 표기는 확인했지만 ASIC 제품 적용에 대한 전체 IP/특허 검토 완료라는 뜻은 아니다.
Verilator는 `-Wno-fatal`을 사용했고 width/multi-driver/comb-loop 등의 warning을 출력했다. strict lint 통과가 아니다.

## 관측 결과와 미해결 문제

최종 재현 runner는 새 run 디렉터리를 만들고 생성·빌드 성공 후에만 executable을 실행한다.
데이터 일치, 정상 종료, model ERROR/WARN 없음이 모두 필요하다. `$finish`도 즉시 실패로 처리한다.

| 항목 | 관측 | 판정 |
|---|---|---|
| 설치/생성/빌드/실행 | 설치·생성·빌드 exit0, smoke 실행 exit1 | 도구 경로 실행 완료 |
| full-byte write/read 16 words | **16/16 불일치**, 모두 최상위 byte가 0 | **A2 미통과** |
| 대표 readback | expected `0123456789abcdef`, actual `0023456789abcdef` | scoreboard가 불일치를 보고하고 실패 |
| model 검사 | `tINIT2 violated: RESET deasserted too fast` 1건 | 초기화 오류 미해결, 무시하지 않음 |
| 지연 진단 | read21/write19 + DQS increment1에서는 최하위 byte 불일치. DQS increment2에서는 preamble 오류와 `$finish` | 설정만 바꾸어 통과시킨 결과 없음 |
| functional mutation | baseline 실패 상태 | 수행/검출 증명으로 세지 않음 |
| 기존 production | RTL/FW/DM/FPGA 코드 변경 없음 | 이 단계의 새 quick 실행 없음. 직전 E82 quick50/50·exit0·cycle delta0 근거 유지 |

**미확인:** 바이트 손실의 직접 원인이 하네스 clock/reset/설정인지, SimPHY/model 경계인지, upstream 코드 결함인지 아직 분리하지 못했다.
controller 결함이나 라이브러리 사용 불가로 확정하지 않는다. readback의 0 byte를 허용하거나 expected 값을 바꾸는 우회는 하지 않았다.

하네스 개발 중 확인하고 수정한 사항:

- Python 3.12에서 구 Migen/LiteX CSR 자동 이름 추적이 실패한다. 하네스에서 고유 이름을 부여했다. CSR 주소맵은 만들지 않았다.
- unsigned reset `-1`을 구 Migen이 잘못된 Verilog `8'd-1`로 내보낸다. unsigned reset 비트를 같은 폭의 all-ones로 정규화했다.
- SoC CSRBank를 제거하면 CSRStorage의 field decode도 누락된다. storage 입력과 원래 field-decode comb를 명시적으로 연결했다.
- rowbits를 4로 줄이면 controller address 폭도 작아져 DDR5 active-low AP bit11이 잘린다. rowbits12를 유지했다.
- 초기 셸 진단에 생성 실패 뒤 이전 executable이 실행된 시도가 있었다. 그 결과는 최종 검증 근거에서 제외했다. runner는 각 단계를 성공한 경우에만 진행한다.
- model의 SimLogger 오류는 자동 종료가 아니지만 DQS pre/postamble checker에는 직접 `Finish()`가 있다. runner는 두 경로를 모두 실패로 처리한다.

원본 archive/소스 파일은 수정하지 않았다. 호환 처리와 축소 하네스만 저장소의 generator에 있다.

## 재현

취득은 **승인된 다운로드가 필요한 명령**이다. 새 빈 저장소 밖 디렉터리에서만 실행된다.
source lock의 같은 revision/wheel/SHA256만 허용하며 수신량 제한은 100,000,000 bytes다.
현재 lock의 binary wheel은 Linux x86_64/Python3.12용이다. 다른 환경에서 임의로 대체하지 않는다.

```sh
DDR5_WORK=$(mktemp -d /tmp/deepseek-ddr5-smoke-XXXXXXXX)
python3 prof/deepseek_ddr5_acquire.py --work "$DDR5_WORK"
python3 prof/deepseek_ddr5_run.py --work "$DDR5_WORK" --install
```

기존 작업 폴더에서는 다시 받지 않고 두 번째 명령의 runner만 실행한다. **현재 기대 결과는 smoke exit1**이다.
설치·raw·실행 파일은 `$DDR5_WORK/{venv,sources,downloads,wheels,runs}`에 남고,
`last_run.json`이 마지막 run/result를 가리킨다. Git에는 자체 script·lock·결과 JSON·raw 기록만 둔다.

## 다음 행동

1. controller를 chip top에 연결하기 전에, CA 명령→DRAM 저장 byte→DQ read 반환→PHY native word를 분리 관측해 첫/마지막 byte 소실 위치를 확정한다. scoreboard와 model 오류 판정은 유지한다.
2. reset/CS/PHY FIFO 시작 순서를 정리해 tINIT2 오류 없이 동일 read/write를 통과시킨다. accelerated init 성공과 실제 reset/MR/training 성공은 각각 기록한다.
3. baseline 통과 후 byte mask·bank/row/주소 경계·backpressure·refresh 및 semantic mutation을 통과시킨 뒤 A3 AXI128/주소64·DMA→SRAM 왕복에 연결한다.

현재 A1 소스/경계 검토와 로컬 실행 환경은 마련됐다. A2는 진행 중이며 A3~A6 및 DDR4 FPGA는 미실행이다.
