# P0 대표 행렬 타일 mapping과 FP8×FP8 C 후보 — E56

2026-12-09 작성, 2026-12-10 기록 ID 정리. PR #51의 Qwen 기록과 번호가 겹쳐 종전 E54/V-DP24를 E56/V-DP25로 변경했다.

소유자가 다음 순서에 `go`: FP8×FP8 block32 C 기준 보완 → 첫 workload 선택 → A안 대표 tile의 상세 mapping. **P0=4K context/batch1/1 token/s를 첫 mapping 검토 기준으로 선택**했고, 최종 제품 목표·달성 성능과 구분한다. A/group8/M16K512/512KiB 검토 범위는 유지한다. GPU·합성은 계속 보류하며 신규 RTL은 작성하지 않았다.

기준 main9f0da71(PR48까지), branch `profile/deepseek-p0-matrix-mapping`. E53의 GPU 사전점검과 독립인 변경이다.

## 1. 전체 Profile 범위와 이번 위치

![Profile 전체 범위](figures/deepseek_profile_scope_v1.png)

사용자 요청으로 built-in image_gen에서 만든 범위표다. 원본 프롬프트는 [prompt](figures/deepseek_profile_scope_v1.prompt.txt). 첫 작업 시점의 상태를 나타내며, 이번 E56은 표의③ 수치 기준과⑥ 상세 HW mapping 진입을 보완한다. GPU 동등성·실제 HW 성능은 아직 미확인이다. 이미지의 ‘분석 완료’는 해당 정적 분석의 완료이며 Profile 전체 완료를 뜻하지 않는다.

## 2. FP8×FP8 수치 기준 후보

`prof/deepseek_fp8_ref.c`는 E40 `deepseek_numeric_ref.c`를 포함하는 별도 확장이다. E40 본문·E41 adapter/corpus는 수정하지 않았다.

- 유한 FP8 E4M3 activation/weight, E8M0 scale, K는32의 배수·최대20480.
- 각K32에서 FP32 **순차** dot → activation scale → weight scale → FP32 outer sum. K512 경계에서는 FP32 partial을 보존하고 전체job 끝에만 BF16로 변환한다.
- `nr_dot8_accumulate`는 초기 FP32 state와 K32별 trace를 지원한다. `nr_dot8`는 초기0·최종BF16 wrapper다.
- FP8 NaN code/scale255·잘못된길이·null 필수포인터를 거부한다. validation을 끝낸 후 계산하며 invalid 입력은 output/trace를 바꾸지 않는다.
- finite출력은 bit-exact 대조, overflow는Inf 부호, invalid Inf 합산은NaN 분류를 확인한다. **NaN payload/sign은 후보 계약에서 미지정**이다. 동일 PC O0/O2 출력·trace는 일치했다.

독립 Python 기준은 Fraction 유리수에서 직접 binary32 RNE를 계산한다. normal/subnormal·ties-to-even·overflow·signed-zero 경계를 처리하고 각 product/합산/scale 단계에서 반올림한다. Python double 연산을 단순히float로 cast한 oracle가 아니다. source AST/hash는 다시 확인했지만 원본 커널을 실행한 것은 아니다. TensorCore tree·FMA/FTZ·cast와의 원본 GPU 동등성은 R02 후속이다.

12개 입력: K32/64/96/512/640/1280/20480 고정seed 입력7개와signedzero/취소/tiny/overflow/overflow후NaN 5개. K32별 FP32 state와 최종BF16를 C O0/O2와 대조했다. 길이오류4·format/scale오류4 및 출력canary도 확인했다. 이 범위가 전체 수치 경로·모델 정확도 검증은 아니다.

## 3. 대표 타일과 local 주소 mapping

수학식 `y[o]=sum_k x[k]×W[o,k]`의 **출력16개×K512**다. ABI의M은output행이고, 원본GPU GEMM 표기의M=batch와 혼동하지 않는다. FP8 weight scale은 **32개 output행×32개 K**마다1개다. 16행 정렬된 타일은 한32행 scale block 안에 있으므로 Wscale16B를 공유한다. scale plane의 row stride는 **전체 K/32**이며 Ktile tail에서도16으로 줄이지 않는다.

다음은 **전용32KiB software arena의 논리 offset 제안**이다. 기존 SoC 주소나 실제 SRAM macro에 연결하지 않았다. A 전체512KiB 주소할당도 아니다.

| Slot | Offset | 예약량 | 역할 |
|---|---:|---:|---|
| X FP8 |0x0000|512B|한byte를16 lane에 broadcast|
| activation scale |0x0200|16B|K32당 E8M0 1개|
| weight scale |0x0300|16B|현재32행 group의K32당scale|
| FP32 partial |0x0400|64B|K512 사이 checkpoint|
| BF16 output |0x0500|32B|job 마지막 출력|
| row-major raw W |0x1000|8192B|DMA의 연속 row 수신|
| banked W |0x3000|8192B|compute용4×32bit bank|

예약payload합계17024B, 최고end0x5000=20KiB로32KiB 안에 들어간다. 별도로 raw/outer FP32 accumulator 각16개=128B register state와 packing용 임시register가 필요하다. ECC·decoder·control·alignment macro·면적/전력은 산정하지 않았다.

## 4. 왜 W 재배치가 필요한가

row-major W에서 같은k의16개 output weight는512B 간격이다. 단일128bit SRAM read로 동시에 꺼낼 수 없다. 이 mapping은 **4개의32bit bank**를 제안한다:

`bank = output_lane // 4`, `word = k`, `byte_lane = output_lane % 4`

한 read issue에서 네 bank가 각각4개weight를 내어16개 lane에 공급한다. X는1byte broadcast, scale은K32마다register에 보존한다. phase가분리되어compute중에는read,packing중에는write만 필요하다는1RW/bank 가정이다. 실제macro port·배선·timing은 후속이다.

DMA는row-major raw W를 수신하고, pack 단계가4개row×16K block의64B를 읽어16개의32bit word로 한 bank에 쓴다. raw1R/128bit와 bank1W/32bit를 **직렬**로 사용하는 단순구현 가정이다. raw/banked W를 동시에 보관하므로8KiB의 추가 staging과 타일당 **16KiB의 local read+write** 비용이 생긴다. 무료 transpose나 기존R0에 없는strided-write가 이미 된 것으로 세지 않는다.

이 두8KiB 버퍼는32KiB micro-arena 안에 있지만, A 전체mapping에서 기존weight32KiB slot과phase/liveness로 공유할 수 있는지는 미확인이다. 모든형식이 이arena에들어간다는 뜻도 아니다. 기존v0.2 전체 traffic CSV에 새packing 비용을 전역 반영하지 않았다.

## 5. 소프트웨어 실행 순서·비용

`clear → DMA X/scale/W → pack → K32 dot/scale/outer sum → FP32 checkpoint → 다음K512 → BF16 output → store`.

64bit 외부 가상주소의 byte dictionary와32KiB arena를 사용한다. 전송은256B 이하이며 src/dst 양쪽4KiB 경계에서 분할한다. row/scale stride는원본full K를 유지한다. 실제R0 RTL·AXI·native SRAM bridge 연결은 아니다.

| 기능 시험 | MAC | K512 tile수 | external load/store | pack 추가 local traffic |
|---|---:|---:|---:|---:|
| output16/K512/행offset0 |8192|1|8736B /32B|16384B|
| output8/K640/행offset16 |5120|2|5800B /16B|20480B|
| output3/K1280/행offset32 |3840|3|5200B /6B|40960B|

세 경우 모두 전체K에 대한 독립유리수 dot와 최종출력·FP32 partial·K32 state가 일치했다. M tail은남는lane을mask하고packing은16행을zero-pad한다. K tail은32의배수만지원한다. 마지막case는두번째32행 weight scale block과512/512/256 tail을검사한다.

조건부 직렬schedule도 기록했다. **16lane/MAC II4/FP latency4/DMA16B·startup24cycle/service**를 임의 검토파라미터로 두고 zero-fill/pack/checkpoint/output까지 계산하면8018/9743/16596 logical cycles다. 이는 RTL 시뮬레이션·주파수·실측지연이 아니며 P0의1token/s 달성 근거도 아니다. II/latency/bridge 대역폭이 검증되지 않았고 reset/CQ/host제어·충돌·전체token schedule은미포함이다. 다음physical mapping에서 실제조건으로대체해야 한다.

## 6. 검증과 다음 단계

```bash
python3 prof/check_deepseek_fp8_mapping.py > .scratch/deepseek_p0_mapping_e56.out 2>&1
```

C의K32 clear누락/weight scale누락/조기BF16 변이3종, mapping의lane permutation/scale stride오류/partial BF16화/partial beat비용누락/packing traffic누락5종을검출했다. 수정본은scratch에서빌드하며source cache와기존C/RTL은건드리지않았다. GPU·합성·보드·설치·다운로드·유료 사용은없다. 기존E51 quick50/50 근거는유지하고새quick은실행하지않았다.

산출물: `prof/deepseek_fp8_ref.c/deepseek_fp8_mapping.py/check_deepseek_fp8_mapping.py`, numericCSV·slotsCSV·matrixcasesJSON·runJSON, raw `deepseek_p0_mapping_e56.out`, 전체범위표PNG/프롬프트. V-DP25부분.

**다음 권고:** 이타일에서확인한packing/port 비용을 FP8×FP4·BF16/FP32·주요matrix shape로확장하고, A 전체버퍼 phase/lifetime에대입해충돌·대역폭을검사한다. 이후연산기/bridge RTL의구체범위를정한다. 이번go는C와software mapping 승인이며R1 신규RTL착수로확대하지않는다. GPU동등성/전체모델품질/P0실현은별도gate다.

### 2026-12-10 PR #50 충돌 정리 재검증

main의 E53 및 Qwen E54/E55·V-DP24를 보존하고 DeepSeek 항목을 E56/V-DP25로 변경했다. C O0/O2 수치12·행렬3·변이8을 재실행해 같은 결과를 확인했다. 기존 원본 소스 임시 캐시가 없어 source hash/AST 재대조는 이번에 실행하지 않았다. run JSON의 source hash는 종전 감사 결과이며 `reconciliation_verification`에 재검증 범위를 구분했다. 원본 GPU 동등성과 실제 HW 성능은 여전히 미검증이다.

별도 worktree에서 `CCACHE_DISABLE=1 ./reproduce.sh quick`을 실행해 **50/50 OK, exit0, 보고된 cycle delta0**를 확인했다. raw: `deepseek_p0_quick_e56.out`. 이 회귀는 기존 production top 검증이며 새 FP8 연산 RTL이나 GPU 원본 대조의 증거는 아니다.

후속 E58: [형식·port·A phase mapping 확장](DEEPSEEK_MATRIX_FORMAT_MAPPING.md). FP4/BF16/FP32/router와18shape의 packing·bank 공급·coarse lifetime을 비교했다.
