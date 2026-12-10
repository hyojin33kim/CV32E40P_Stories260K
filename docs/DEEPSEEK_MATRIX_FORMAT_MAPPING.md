# DeepSeek 행렬 형식·port·phase mapping 확장 — E58

2026-12-10. 기준 main `ec26bd0`(#50/#52 병합), `profile/deepseek-matrix-format-mapping`.
P0=4K/B1/1tps는 첫 검토 workload이며 달성 성능이 아니다. A/group8/512KiB,
외부 Q/O·full logits/host sampling 선택을 유지한다. 신규 RTL·GPU·합성·설치·다운로드는 없다.

**권고:** 선택한 버퍼의 용량 계산은 512KiB 안에 남지만, 32KiB arena를 모든 형식에
공통 적용하거나 모든 형식을 같은 16lane 처리율로 계산하면 안 된다. 다음은 외부 weight를
사전 K-major 배치하는 계약과 R0 전송 순서를 검토해 매 타일 packing 비용을 줄이는 일이다.
원본 row-major를 유지하는 안은 비교 기준으로 남긴다. 실제 bank/port/timing과 수치 정책이
확정되기 전 연산 RTL에 착수하지 않는다.

## 1. 범위와 수치 계약

E56의 FP8 대표 타일을 아래 5개 저장/연산 조합으로 확장했다. 형식과 18개 shape는
기존 `deepseek_budget.matrix_rows()` 및 `deepseek_v02_precision.csv` 기록에 따른다.
upstream 소스 cache는 없어 이번 hash/AST 재감사는 하지 않았다. 기존 정적 계약에 대한
후속 분석이며 새 소스를 실행하거나 실제 weight를 사용하지 않았다.

| 경로 | 외부 X / W 저장 | bank W | 출력 후보 |
|---|---|---|---|
| FP8×FP4 | FP8+K32 scale / packed E2M1+행별 K32 scale | FP8로 exact decode | BF16 |
| FP8×FP8 | FP8+K32 scale / E4M3+32행×32K 공유 scale | FP8 | BF16 |
| BF16 | BF16 / BF16 | BF16 | BF16 |
| FP32 | FP32 / FP32 | FP32 | FP32 |
| router | FP32 / BF16 | BF16, register에서 FP32 cast | FP32 |

새 `deepseek_matrix_formats.c`는 별도 CPU 후보다. E40/E56 구현 본문을 수정하지 않는다.
quantized 경로는 K32 raw 순차 FP32 sum → activation scale → weight scale → outer FP32 sum,
그 밖에는 product와 각 add를 FP32 RNE로 반올림하는 전체 K 순차 sum이다. K512 사이
partial은 FP32로 유지하고 job 끝에만 지정 출력형식으로 변환한다. FMA는 사용하지 않는다.
BF16/FP32의 GPU reduction tree·TF32/FTZ·FMA 정책 또는 모델 정확도는 검증하지 않았다.

CPU의 원본 저장형식 dot, bank byte 재배치 후 K512 분할 dot, 독립 Fraction binary32 RNE
기준을 대조했다. 형식마다 (rows,K)=(3,640),(1,1280),(2,512), 총 15개 행렬/30개 행 출력,
C O0/O2가 일치한다. 길이 오류·비유한 입력·scale 오류 10개와 output canary도 확인했다.
이는 finite synthetic 입력에 대한 후보 검증이며 전체 수치 경로의 golden 확정이 아니다.

## 2. output16×K512와 고정 4×32bit bank

원본 row-major raw W와 compute용 banked W를 함께 예약한다. E56의 고정 offset 대신
각 slot을 64B 정렬해 이어 붙인 **새 micro-arena 제안**이므로 FP8 span도 E56과 다르다.

| 경로 | 외부 load B | raw W+scale B | banked W B | arena span B | packing local read+write B | 16 weight/K 공급 issue |
|---|---:|---:|---:|---:|---:|---:|
| FP4 |4,880|4,352|8,192|13,216|12,288|1|
| FP8 |8,736|8,208|8,192|17,120|16,384|1|
| BF16 |17,408|16,384|16,384|33,888|32,768|2|
| FP32 |34,816|32,768|32,768|67,712|65,536|4|
| router |18,432|16,384|16,384|34,944|32,768|2|

arena에는 X/scale, raw W/scale, banked W, FP32 partial, output이 포함된다.
외부 store는 BF16 출력32B, FP32 출력64B다. FP4 scale은16행×16개=256B이며,
FP8의 32행 공유16B와 구분한다. FP4→FP8 decode와 router cast는 각각8192요소다.
decode/cast 회로·명령·cycle은 미확정이며 무료 처리로 가정하지 않는다.

scale 공급도 weight 공급과 구분한다. K512의 FP4 Wscale256B와 Xscale16B를
code cache register에 preload하는 제안은 각각128bit read16회/1회, code storage272B가
필요하다. FP8은각1회/1회·32B다. 이는 SRAM arena 외의 추가 register 제안이며 구현 검증이 아니다.
FP4의 row-major scale을 현재K32마다16행에서 직접 읽는 방식과 같은 port비용으로 보지 않는다.
scale decode용 현재 FP32 값·accumulator 등 추가 register/연산은 이code byte수에 포함하지 않는다.

고정4×32bit bank에서는 BF16 8개/issue, FP32 4개/issue를 읽는다. 16개 output에
한꺼번에 공급하려면 BF16은8 bank, FP32는16 bank가 필요하다. 표의 issue수는
**MAC II·FP latency·실효 처리율이 아니다**. X broadcast·scale hold·partial/output port·
arbitration과의 중첩은 별도 검토 사항이다.

raw128bit read와 단일 bank32bit write로 pack하는 직렬 모델이다. packing/compute가
분리된1RW/bank를 가정하며 DMA/compute overlap은 없다. M tail은16행으로pad,
K tail은32의 배수만 지원한다. padded row도pack read/write에 세며 zero-fill과
partial read/write는 별도 열이다. packing열만을 전체 local traffic으로 부르지 않는다.

## 3. 18 shape와 traffic 범위

`deepseek_format_shapes.csv`는 E29의18개 행을 M16/K512로 분할한다. q_b의K1280은
512/512/256, routed.w2의K2304는512×4+256, HC mix의M24는16+8이다.
전체shape 예산은 산술 집계이며 실모델 모든 행의 수치 실행 결과가 아니다.

FP8 Wscale은 M16 tile마다 읽으므로32행의 같은scale을2회 읽는 경우가 있다.
scale plane stride는 full K/32이며 FP4는output행마다scale을 읽는다.
X도 M tile마다 읽는 **reuse 없는 비교 기준**이다. activation quantization 자체의
입력read·연산과 matrix 후단norm/nonlinear/attention/KV/lookup은 포함하지 않는다.

18행×calls 합계 계산값:

- 외부matrix input/weight/scale load **17,007,353,856B/token**, output store **10,046,464B/token**.
- raw→banked packing read+write **35,269,902,336B/token**. zero-fill/checkpoint/compute read는 별도다.
- FP4 decode **8,493,465,600요소/token**, router cast **78,643,200요소/token**.

외부load는 기존cold weight traffic을 **포함**한다. 기존15,729,942,528B에 위17,007,353,856B를
다시 더하면 중복이다. local packing을DDR traffic에 더해서도 안 된다.
기존v0.2 traffic CSV는 수정하지 않았다. 이 부분값을 전체token traffic·tps·전력으로
환산할 근거는 없으며 zero-fill·reuse·사전배치 정책에 따라 값이 달라진다.

## 4. A의 coarse phase/lifetime 반영

E43의 Q/O·logits외부, M16/K512, 한 query/AV pair, aux보존,40층×23phase+head의
923event를 재사용한다. 기존native weight slot을compute bank로 유지하고, FP4 raw slot을
다음 공통slot으로 대체한다.

- raw ingress **32KiB**: FP32 raw32KiB 또는 FP4 raw+scale4352B 등을 직렬 재사용.
- input tile **2048B**, output tile **64B** 추가. 기존quant입력 예약도 남기는 보수적 안이다.
- 모든native matrix phase mask를union해 예약하고 attention phase에서는 해제한다.

| group | 기존 고정배치 B | 기존offset 유지+추가 B | greedy 재배치 B |
|---|---:|---:|---:|
|8|289,984|324,864 (317.25KiB)|322,944 (315.375KiB)|
|16|372,224|407,104 (397.5625KiB)|372,224 (363.5KiB)|

모든event에서 동시live 주소 충돌을 검사했다. group16의 재배치 차이0은dead phase의 빈 공간을
활용한 배치를 찾았다는 뜻이며 추가 회로나port가 필요 없다는 뜻이 아니다.
selected live peak는group8=228,384B/group16=331,232B로attention이 지배해 변하지 않았다.
**선택한 역할의 용량은512KiB 안**이지만 coarse phase·shared/private pool·논리 연속주소 계산이다.
실bank할당·crossbar·DMA queue/CQ·ECC·stack상한·전체code/제어·inter-phase overlap,
physical SRAM·whole-chip peak를 증명하지 않는다. 기존E43 산출물도 수정하지 않았다.

## 5. 검증과 다음 gate

```bash
mkdir -p .scratch
python3 -u prof/check_deepseek_matrix_formats.py > .scratch/deepseek_matrix_formats_e58.out 2>&1
```

원본source cache 없이 재현한다. C O0/O2/Fraction, 모든bank byte좌표의비alias,
18shape의cold weight/scale/X/packing 합계,64bit src/dst양쪽4KiB·256B DMA분할,
group8/16×추가/재배치×923event를 검사한다. C변이3(nibble/scale/조기BF16),
모델변이8(bank alias/nibble/FP4행scale/port폭/pack read탈락/raw예약부족/phase누락/
fullK scale stride)을 전부 검출했다.

E58/V-DP27은 부분이다. CSV5/JSON1, C/모델/검사기3, raw를 같은commit에 기록한다.
기존production/firmware/RTL은 불변이다. 직전main의E56 quick50/50 OK·exit0·cycle delta0을
참조하며 이번offline분석만의 변경에서quick을 재실행하지 않았다.

다음 권고gate는 **사전배치weight의 외부layout·scale ownership·R0 연속COPY순서 명세**다.
runtime pack을 줄이는 대신 모델image변환·ABI정합이 필요하다. 원본layout을 변경할 수 없거나
실측에서pack비용이 무시할 만하면row-major 비교 기준을 유지하고 용량·port안을 재검토한다.
이 권고는 신규RTL·모델취득·GPU실행·SoC통합 승인을 뜻하지 않는다.

후속 E61: [사전배치 weight image·scale 소유권·COPY 계약](DEEPSEEK_PREPACKED_WEIGHT_CONTRACT.md).
