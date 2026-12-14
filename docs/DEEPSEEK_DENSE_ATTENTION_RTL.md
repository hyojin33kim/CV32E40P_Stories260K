# FP8/BF16/router 및 online64 attention RTL — E79/E80

**구현 범위:** FP8×FP8, BF16×BF16, FP32×BF16 router의 native consumer·실제 산술과 R0 연결 top,
그리고 per-head BF16 latent-KV QK→online64 softmax→AV→sink/divide의 실제 산술 RTL을 추가했다.
기준 `5590324`(E78), 브랜치 `feature/deepseek-multiformat-attention`.
소유자가 2026-12-14에 후보1·2·3 모두 착수를 지시했다.

**CPU 수치 후보를 구현한 것이며 R02/GPU golden 또는 최종 정책 채택은 아니다.**
기존 FP4 E78, production CPU/GEMV/VFU/firmware/DM/FPGA top은 수정하지 않았다.
원본 GPU reduction/FTZ/exp/TF32 정책과 다르면 수치 계약과 RTL을 재검토해야 한다.

## 1. Dense 세 경로와 기존 R0 연결 (E79 / V-DP47)

| local format | X / W | scale·누적·출력 |
|---|---|---|
|0: FP8×FP8|E4M3 / E4M3|activation K32, weight **32행×32K 공유** E8M0; K32 raw→sa→sw→FP32 partial, 최종 BF16 RNE|
|1: BF16 matrix|BF16 / BF16|scale 없음. 전체 K 순서 FP32 multiply/add, 최종 BF16 RNE|
|2: router|FP32 / BF16|weight를 FP32로 exact 확장, activation FP32 유지. 전체 K FP32 multiply/add 및 FP32 출력|

`r1_numeric_pkg.sv`는 E4M3/E8M0 decode·BF16 RNE, `r1_fp32_unit.sv`는 기존 FPnew FP32 unit의
MUL/ADD/SUB를 제공한다. `r1_dense_math.sv`는 단일 unit을 직렬 공유하며 separate MUL/ADD를 유지한다.
`r1_dense_consumer.sv`는 실제 native 요청·scale preload·operand snapshot·FP32 checkpoint·hold/stop을 처리한다.
처리율 최적화나 면적·주파수 달성 주장은 하지 않는다.

`r1_dense_top.sv`는 기존 R0 AXI COPY/CQ→native bridge/arbiter/lease→새 consumer/math를 실제 연결한다.
job admission과 lease start를 같은 handshake에 묶고, host result 수락 뒤 done을 ready까지 유지한다.
native/consumer fault와 host discard는 전체 stop/drain/epoch 경로로 전달하며, protocol fatal에는 ACK를 허용하지 않는다.
기존 production SoC에 연결한 top은 아니다.

### Canonical bank와 source stride

- FP8: `bank=r//4, word=k, lane=r%4`. bank4의 첫16 byte에 현재 K512 tile의 공유 weight scale을 둔다.
  source scale 주소는 `(global_row//32)*(full_N//32)+global_K//32`이며 K-tail에도 full-N stride를 유지한다.
  M16 정렬 tile은 하나의 32행 scale block 안에 있다. FP4의 행별 scale256B와 호환되지 않는다.
- BF16/router: `bank=(r//2)%4, word=(r//8)*512+k, halfword=r%2`.
  row8..15는 K-tail에도 word512부터 시작한다. COPY image span에는 이 고정 stride의 hole이 포함될 수 있다.
- `prof/deepseek_dense_contract.py`가 원본 row-major weight/scale에서 canonical tile을 만든다.
  실제 전체 모델 이미지 변환이나 CPU driver를 구현한 것은 아니다. global source scale stride는 이 host 계약의 책임이다.
- native bank는 기존 논리4×8KiB + scale256B window이며 실제 SRAM macro가 아니다.
  X는 최대512×FP32=2048B의 wide sideband snapshot이다. activation quantizer·X/partial/result DMA는 미구현이다.

### Local job / checkpoint

R0 연결 top은 E73과 같은12×32bit **local sideband 폭**을 사용하지만 format word와 policy label을 분리한다.
format word는 FP8 `0x02010303`, BF16 `0x03020210`, router `0x03020220`, policy label은2다.
기존 E78 FP4 `0x01010304`/label1은 별도 top에 남긴다. `MATRIX_JOB` 192B ABI 지원을 추가한 것이 아니다.

M≤129280, N≤20480/32배수, M-start16 정렬, K-offset512 정렬, rows=min(16,M−start), K=min(512,N−offset)를 검사한다.
wide32bit rows/K는 축소하기 전에 범위를 검사한다. checkpoint key는 job/epoch/M-total/M-start/N/rows/format과 next-K/generation을 포함한다.
다음 tile은 이전 FP32 partial 전체가 일치해야 하며 K512 중간에는 BF16으로 변환하지 않는다.
result가 소비되고 lease가 반납되기 전에는 연결 top의 checkpoint-valid를 노출하지 않는다.
stop은 offered native 요청을 유지하고 수락한 응답을 소비한 뒤 local FPU를 flush한다.
held result 취소에는 ready+discard가 필요하며, 취소 결과의 정상 commit은 protocol fatal이다.

재현: `bash acc/deepseek_r1/tb_dense/run.sh`

- C O0/O2·Fraction: **65 matrix, 77 tile, 275 row-tile**. 세 format, 모든 K32..512 tail,
  N640/1024/1280 checkpoint, global row16/32 scale block·full-N stride, FP8 tiny scale 재확대·반대 부호 overflow/NaN을 포함한다.
- native consumer **4 seeds×77=308 tile-runs**, 실제 R0/CQ/native/lease/math 연결도 **4 seeds×77=308 tile-runs**.
  snapshot·inactive NaN/scale255 padding·result hold·stop/epoch2 recovery·native fault·checkpoint mismatch를 검사한다.
- RTL 변이 **11종**: scale, bank page, router FP32 보존, 비양자화 K32 reset, checkpoint seed,
  조기 BF16, hold, offered request drain, lineage, BF16 cast, wide-header truncation guard.
  compile 실패나 timeout을 검출로 세지 않는다.

[E79 JSON](../prof/deepseek_dense_rtl_run.json), [E79 raw](experiments/raw/deepseek_dense_e79.out).

## 2. QK / online64 / AV / sink / divide (E80 / V-DP48)

`acc/deepseek_attention/attention_online64.sv`는 **한 head 전체 job**을 처리한다.
BF16 query/latent KV, dim1..512, local KV pool1..640행, gathered index0..rows−1 또는−1(mask), count0..640을 받는다.
global context1M의 KV 주소 lowering·sparse selection·multi-head dispatcher는 구현하지 않았다.
32bit native row 요청으로 local KV pool을 읽으며 한 요청만 outstanding이다. 응답은 BF16 vector wide sideband다.
실제 DDR 버스/대역폭/CDC adapter를 구현한 인터페이스가 아니다.

1. 64행 단위로 gather하고, 각 valid row에서 QK를 K 증가 순서 별도 FP32 MUL/ADD로 계산한다.
   caller가 제공한 FP32 `1/sqrt(dim)`을 곱한다. sqrt 계산 회로는 포함하지 않으며 시험에서는 기존 C와 동일한 값을 사용한다.
2. 이전 max를 포함한 새 max, `alpha=exp(old_max−new_max)`, 각 FP32 probability와 FP32 denominator를 계산한다.
   **denominator는 BF16으로 내리지 않는다.**
3. 이전 FP32 AV accumulator를 alpha로 재조정하고, probability만 BF16 RNE로 내린 후 latent KV와 FP32 MUL/ADD한다.
   QK와 AV에 같은 latent-KV vector를 쓰는 E40 후보 계약이며 임의의 별도 K/V 두 tensor API는 아니다.
4. 마지막에 sink의 exp 기여만 denominator에 더하고, 실제 FP32 divide 후 BF16 RNE 결과를 출력한다.
   empty/all-masked 사례도 기존 C 후보와 대조한다.

exp/subexp와 divide는 **기존 `vfu_lane`의 실제 RTL**이다. exp는 기존 `vfu/ref/sf_exp.c`의 fdlibm/Picolibc 순서다.
새 checker는 기존 C 파일을 그대로 보존하면서 scratch에 portability macro와 unsigned exponent-shift shim을 붙여 host에서 빌드한다.
`nr_attention`의 host-libm exp만 이 함수로 치환한 별도 CPU 후보를 사용하며 기존 E40 파일·기록은 바꾸지 않는다.
원본 GPU exp 또는 host glibc exp와 bit-exact라고 주장하지 않는다.

선택한 **21 head-job, BF16 출력1233개**에서는 host/Python 기준과 BF16 출력 차이가0개였다.
host와 FP32 denominator의 최대 상대차는 **1.0083987515e−7**이었다.
이는 측정된 차이의 기록이며 새로운 GPU 허용오차나 정책 채택 기준이 아니다.
RTL은 fdlibm CPU 후보의 BF16 출력과 FP32 denominator를 정확히 대조한다.

64×512×BF16 tile cache(64KiB), query/index snapshot, FP32 acc/score와 BF16 probability를 사용한다.
cache array는 유효 응답을 받은 slot만 읽으며 실제 SRAM macro·포트·물리 peak 검증은 아니다.
stop은 offered KV 요청/응답과 이미 실행 중인 전용 VFU 연산을 끝까지 drain한다.
global FPU/reset을 건드리지 않으며, held result 취소에는 명시적인 discard가 필요하다.
unsolicited native response는 reset/격리가 필요한 protocol fatal로 유지한다.

재현: `bash acc/deepseek_attention/tb/run.sh`

- C O0/O2 일치, host/Python 독립 비교, 0/1/63/64/65/127/128/511/512/513/640 count 및 dim1/8/16/64/512,
  masked/duplicate index, 두 tile의 max 변경, sink, query/KV snapshot·tail padding을 검사한다.
- **4 seeds×21=84 head-job**, seed당 stop9 phase·invalid10·native/비유한KV/score-overflow fault3·unsolicited1.
- RTL 변이 **9종**: alpha 재조정, BF16 probability, sink, QK scale, tile32 경계,
  denominator BF16화, result hold, native drain, mask. compile 실패나 timeout은 검출 성공이 아니다.
- 기존 `cv32e40p-master` 하위 lint는 제외하며, 이 설정으로 남는 WIDTHCONCAT/UNOPTFLAT과 기존 VFU O_DIV UNUSEDPARAM도 해당 파일에 한정해 제외한다.
  새 RTL의 combinational-loop 경고를 억제하지 않는다. 모든 결과의 source hash는 JSON에 기록한다.

[E80 JSON](../prof/deepseek_attention_rtl_run.json), [E80 raw](experiments/raw/deepseek_attention_e80.out).

## 3. 회귀 및 남은 범위

기존 production `CCACHE_DISABLE=1 ./reproduce.sh quick`: **50/50 OK, exit0, 보고된 cycle delta0**.
[raw](experiments/raw/deepseek_extended_quick_e80.out). 새 standalone top의 production SoC 통합 시험과 구분한다.

미완료/미검증: 원본 GPU 대조·R02·최종 수치정책, 실제 모델 trace/정확도, activation quantizer,
norm/RoPE/SiLU·routing TopK/lookup 등 잔여 연산, full-model scheduler/command ABI·multi-head dispatch,
global KV address lowering, 실제 SRAM/DDR/SoC/CDC/격리/operand-result DMA, ASIC macro/DFT/STA,
합성·P&R·120MHz timing·면적·전력·token/s다. NaN은 후보 계약에서 분류만 비교하며 sign/payload 동등성을 주장하지 않는다.
새 다운로드/설치/GPU/합성/유료 자원/외부 게시 작업 없이 기존 소스·도구를 재사용했다.
