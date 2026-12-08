# DeepSeek Profile: gather/decode·SRAM 공급 비용 연결 (E36)

**권고:** attention 경로의 다음 구조 검토는 외부 gather뿐 아니라 **SRAM의 head 간 KV 공유와 명령 묶음**을 함께 대상으로 한다. shared SRAM을128→256 KiB로 늘리는 것만으로 head별 operand 재읽기가 사라지지는 않는다. 아래 수치는 E35 수치 순서를 요구하는 **가상 자원·일정 모델**이며 RTL 성능 예측의 검증 결과가 아니다. 신규 RTL·P5·V-G6는 보류한다.

## 저장소 상태와 근거

- 소유자가 #30/#31/#32를 병합한 사실을 확인했다. #30은 main에, #31은 `profile/deepseek-head-reuse`에, #32는 `profile/deepseek-attention-sizing`에 병합되었다. 확인한 main `c84ef04`에는 E34/E35 두 커밋이 없다. 이번 브랜치 `profile/deepseek-supply-costs`는 `0bf16c4`에서 이어가며 **main 대상 PR에 E34/E35/E36을 함께 포함**한다. 기존 브랜치 변경·삭제·강제 push·직접 병합은 하지 않는다.
- 현재 production 소스는 E31과 동일하다. E33의 기존 CSV11행을 읽어 scalar copy 비용을 정리했으며 새로운 RTL/보드/모델 실행은 없다. E35의 host 수치 계약은 참조했지만 decode의 실제 반올림·모델 정확도를 검증하지 않았다.
- 완료: 일정의 독립 닫힌식72개, 가정별 비용176조합, E33 관측11개, 비용/슬롯/의존성 오류 주입7종 검출. V-DP7은 **부분: 계산 검증 완료, 구현·성능 미검증**이다.

## E33에서 직접 읽은 값과 가정의 경계

| 기존 측정 경로 | 유효 FP32 값 하나를 복사하는 cycle | 적용 범위 |
|---|---:|---|
| CPU DDR→SRAM packing | 48.0245~48.0248 | 기존64/65행 synthetic 커널, 두 pass/group 비용을 복사 값 수로 나눈 값 |
| CPU DDR→DDR 선택 KV cache | 71.0020 | 기존65행 cache 생성, 읽기·쓰기·drain 포함 |

이 값은 소프트웨어 copy 경로의 관측이며 DMA나 FP4 unpack 처리율로 사용하지 않는다. softmax/정규화 phase의 관측 비용도 observations CSV에 보존하되 65행에서640행으로 맞춘 실측식으로 취급하지 않는다. 이번 schedule은 아래 명시한 별도 처리율 가정을 사용한다.

## 일정과 자원 가정

- 대상은 한 층의 **선택640행(global512+window128)·head64·dim512**, group8/16이다. 전체 모델·projection·expert·indexer·Engram·prefill은 범위 밖이다.
- QK 전 행 → 전체 global max → 원래 위치 modulo4 SUM/exp → 원래 행 순서의 AV carry → 마지막 정규화 순서를 유지한다. group 및 QK/softmax/AV 사이에는 barrier를 둔다. 부동소수점 부분합 순서를 바꾸는 최적화는 계산하지 않는다.
- tile16행, FP32 operand staging. 입력 **원본 tile ingress bank**와 operand SRAM을 분리한다. 원본 bank의 전체 tile을 예약하고 FP32로 풀어 staging에 쓴다. packed는 global288 B/행, window528 B/행이며 decoder 반올림·형식 구현은 미검증이다.
- ingress fetch는 별도 link/bank를 사용해 다른 tile의 operand 처리와 겹칠 수 있다. 같은 slot은 앞 tile 처리가 끝나기 전에 덮어쓰지 않는다. 단일 buffer는 직렬이고 이중 buffer는 최대 한 tile을 미리 읽는다.
- decoder의 ingress read와 staging write가 겹칠 수 있다고 가정해 공급 블록을 `max(decode, ingress-read, FP32-stage-write)`로 센다. compute 블록은 `max(MAC, operand-SRAM)`으로 세며 같은 operand port를 해당 블록 전체 시간 동안 점유한다. AV carry 저장/복원 및 head별 명령 발행은 그 뒤에 직렬로 더한다. 이 포트 분리는 현재 monolithic SRAM의 동작을 측정한 것이 아니다.
- 외부 fetch는 `max(유효byte/(BW×효율), ceil(행수/outstanding)×row_latency, raw byte/ingress port BW)`다. row latency40·outstanding8은 **행 요청 batch에 대한 가정**이며 실제 controller·row/bank 추적 모델이 아니다. query/output은 연속 요청으로 계산한다.
- 기준점: MAC256/cycle, 외부16 B/cycle·유효 효율0.5, decode64값/cycle, operand/ingress 각64 B/cycle, compare/exp/sum 각4값/cycle, divide4값/cycle, head별 명령64 cycle. 모두 미래 구현의 가정이다. 특히 divide4값/cycle을 기존 VFU의 관측 처리율로 해석하면 안 된다.
- 144개 SRAM/decode/MAC 조합 외에 외부 BW·효율18조합, 발행6조합, 비선형 처리율8조합을 별도 sweep했다. 단순한 best-case `max(전체연산,전체전송)`이 아니라 위 tile 일정의 직렬·중첩 구간을 합친다. 그래도 실제 arbitration·bank 충돌·제어 비용을 모두 포함한 상한이나 달성 성능은 아니다.

## shared SRAM과 별도 engine buffer

E34의 shared SRAM 예약에 **전체 raw tile ingress bank 수만큼 추가**했다. packed ingress는16×528=8448 B/buffer다. phase/cursor8 B/head는 기존2 KiB 제어 여유에 속한다고 가정한다. MAC 내부의 query/AV buffer는 shared SRAM과 별도로 표시한다.

| packed 후보 | 기존 E34 shared 예약 | ingress 추가 | 새 shared 예약 | 가정한 engine private (head 공유 없음 / 있음) |
|---|---:|---:|---:|---:|
| shared128 KiB / group8 / 단일 | 112.69 KiB | 8.25 KiB | **120.94 KiB** | 4 / 32 KiB |
| shared256 KiB / group16 / 이중 | 196.88 KiB | 16.50 KiB | **213.38 KiB** | 4 / 64 KiB |

이는 shared 용량과 engine 전용 저장량의 분리 장부이며, imem·CPU·다른 model 활성값·메타데이터를 합친 칩 총 메모리나 면적이 아니다. head 공유를 위해 group의 query/AV state를 별도 engine buffer에 유지하는 가정을 두었다. 실제 buffer 중복 제거·bank 수·multicast fanout·주파수·면적은 미검증이다.

같은 full-tile ingress 방식이면 BF16 group8단일은128.69 KiB로 shared128 KiB를 넘고, FP32 group16이중은260.88 KiB로 shared256 KiB를 넘는다. 더 작은 FIFO나 streaming/in-place 변환으로 줄일 가능성은 있지만 이 모델에는 구현하지 않았다. 따라서 이는 형식 자체의 불가능 판정이 아니며 CSV의 `fits_shared_budget`를 함께 읽어야 한다. packed group8의 남는 shared 용량도7.06 KiB로 줄어든다.

## SRAM 읽기와 AV 상태 이동

E34의 외부 KV 재읽기와 E35의 순서를 유지한 한 층 비용이다. SRAM head 공유는 **한 KV operand를 읽어 group의 여러 head에 전달하는 가정**이며 현재 GEMV 기능이 아니다.

| group / head 공유 | QK+AV operand SRAM byte | AV carry byte (별도) | FP32 staging write byte (별도) |
|---|---:|---:|---:|
| 8 / 없음 | 173,342,720 | 10,223,616 | 20,971,520 |
| 16 / 없음 | 173,342,720 | 10,223,616 | 10,485,760 |
| 8 / 있음 | 26,542,080 | 10,223,616 | 20,971,520 |
| 16 / 있음 | 16,056,320 | 10,223,616 | 10,485,760 |

- operand byte에는 KV 읽기와 tile별 query load/QK score write/AV score read를 포함한다. 공유하지 않으면 두 KV pass만으로167,772,160 B/층이다. SRAM 증설로 외부 재읽기는 줄어도 이 내부 traffic은 유지된다.
- AV carry는 첫 tile restore와 마지막 tile save를 제외한 FP32 상태의 write/read다. E34의10,223,616 B와 교차했다. compute 블록과 별도로 SRAM 시간을 더하며, E35 native snapshot의 전체 struct memcpy 시간을 그대로 가져온 것은 아니다.
- softmax는 score의 max read·exp read/write 및 live max/lane/cursor checkpoint를 계산한다. 비교/exp/lane add/최종 lane 합산/정규화/명령 발행도 별도 rate로 더한다.

## 기준 가정의 cycle 결과 (계산)

| 후보 | head 공유 없음 | head 공유 있음 |
|---|---:|---:|
| shared128/group8/단일 | 4,059,832 | 1,766,072 |
| shared256/group16/이중 | 3,470,516 | 1,012,916 |

같은 MAC·외부 BW를 가정해도 head 공유가 없으면 shared 증설·group 증가의 효과는 제한된다. 표의 비율은 가정하의 일정 비교이며 기존 RTL 대비 speedup이 아니다.

shared256/group16/이중·head 공유 있음에서 한 항목씩 바꾸면 다음과 같다.

| 변경 | cycle |
|---|---:|
| 기준 가정 | 1,012,916 |
| SRAM64→16 B/cycle | 2,778,128 |
| SRAM64→256 B/cycle | 672,736 |
| 외부16 B/cycle·효율0.5 →64 B/cycle·효율1 | 980,248 |
| 발행64→0 cycle/head-command | 664,756 |
| 발행64→256 cycle/head-command | 2,057,396 |
| compare/exp/sum4→0.25값/cycle, divide4→0.125값/cycle | 1,728,148 |

decode16→64값/cycle에서는 기준점의 총 cycle이 같다. 64 B/cycle FP32 staging write가16값/cycle로 제한하고 operand port도 점유되기 때문이다. 이 수치는 decoder64가 실제로 구현 가능하다는 뜻이 아니며 더 빠른 SRAM 가정에서는 decode 민감도가 달라진다. 외부 BW만 키우는 방안이나 MAC 레인만 키우는 방안으로 attention 비용을 설명하면 부족하다.

## 검증·재현·남은 결정

```sh
python3 prof/check_deepseek_supply_cost.py
python3 prof/deepseek_supply_cost.py --out .scratch/deepseek_supply
```

동일 tile의 단일 buffer는 `N×(fetch+supply+body)`, 이중 buffer는 `fetch+supply+body+(N−1)×max(fetch,supply+body)`로 독립 대조했다(72조합). slot 덮어쓰기, operand port 중복, tile 순서, phase 합계, ingress bank 읽기/쓰기량과 port 상한, E34 carry byte, E33 관측 CSV11행을 검사한다. ingress port 상한·slot 재사용·ingress 용량·head operand 재읽기·AV carry·decode 속도·global phase barrier의 소스 변이7종은 모두 실패로 검출했다.

[비용 CSV](../prof/deepseek_supply_scenarios.csv), [E33 관측 CSV](../prof/deepseek_supply_observations.csv), [가정/집계](../prof/deepseek_supply_summary.json), [source/artifact hash](../prof/deepseek_supply_run.json), [raw](experiments/raw/deepseek_supply_e36.out)에 기록한다. production RTL·공용 firmware 변경, 새 다운로드, 신규 RTL/모델/보드/합성 실행은 없다. quick도 이번에는 재실행하지 않았다(E31 50/50 이전 동일 소스 근거 유지).

다음은 **attention의 공급 조건을 기존 expert/projection·indexer 비용표와 통합해 차기 가속기 요구사항 초안**으로 정리하는 것이다. attention 내부의 이번 우선순위를 모델 전체의 우선순위로 일반화하지 않는다. 실제 decoder 정확도·SRAM bank/engine buffer 면적·목표 주파수·명령 인터페이스가 검증되기 전에는 128/256 KiB 후보를 확정하지 않는다.

E37의 통합 요구사항 초안·시스템 조건은 [DEEPSEEK_ACCELERATOR_REQUIREMENTS.md](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md) 참고. E36 일정 cycle을 aggregate MAC에 더하지 않았으며 목표1/10/30 token/s는 비교 가정이다.

E39 source 대조에서 원본attention은online/BF16/sink 경로임을 확인했다([source audit](DEEPSEEK_SOURCE_AUDIT.md)). 위두pass·재읽기 일정은E35 FP32/OptionA 경로의조건부시나리오이며원본의필수KV pass수나실제latency가아니다.
