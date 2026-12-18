# DeepSeek 한 경로 통합 — 기존 계약 대조 (E89 준비, 소스 읽기만)

작성: 2026-12-16, 기준 commit `b15eb5b`. RTL 변경·시험 실행 없음. 아래는 소스를 읽어 확인한 사실과, 그로부터의 추정을 구분한다.

## 목표
DDR weight → DMA → SRAM → decoder → consumer/연산 → 결과 저장을 실제 RTL 한 경로로 실행한다. SRAM 응답을 C++로 대신하지 않는다.

## 확인한 사실 (소스)
1. 두 개의 shell이 같은 `r0_top`(descriptor, epoch, soft_reset/quiesce 핸드셰이크)을 공유한다.
   - **E86 shell** `acc/deepseek_mem/r0_ddr_sram_subsystem.sv`: `r0_transfer_axi_top`(DMA master, AXI128/addr64) → 라우터(`addr[63:32]==4`이면 SRAM, 아니면 DDR guard) → `native_weight_store`(= `r0_native_bank_bridge` + `native_weight_sram`). `decoder_quiet_i`, `consumer_quiet_i`가 `1'b1`로 고정돼 있다. 호스트(CPU) AXI가 같은 라우터로 SRAM/DDR에 접근한다. E88 warm reset은 이 shell의 `quiesce/quiescent/isolation` 핸드셰이크에 의존한다.
   - **E70~E73 shell** `acc/deepseek_r0/r0_native_controller.sv`: 내부에 `r0_top`+`r0_axi_backend`+`r0_native_bank_bridge`+`r0_native_port_arb`+`r0_native_tile_lease`를 갖는다. SRAM native port(5 bank, 공유 word/wdata)는 arbiter가 DMA/decoder/consumer에 단독 소유권으로 배분한다. 외부로는 DDR read master(`m_ar*`/`m_r*`)와 native port(`n_*`)만 낸다. stop은 `stop_i`/`stop_ack_o` 한 쌍이고, 내부에서 `stop_i && !stop_q`를 `r0_top.soft_reset_i`로 쓴다.
2. cmd/cpl 폭은 두 shell이 같다(cmd 1536b, cpl 512b). cfg 포트도 같다.
3. `r1_consumer_top`은 controller + FP4 decoder + consumer control을 묶고, 산술(`math_*`)은 외부에 남겨 둔다. `r1_matrix_top`/`r1_dense_top`이 산술 후보다.
4. controller의 AXI master는 DDR **read** 전용이다. DMA의 AXI write는 controller 안에서 bridge로 직결된다. 결과를 DDR/SRAM에 쓰는 경로는 controller에 없다.
5. 현재 두 shell 모두 `native_weight_sram`의 native port를 쓰지만, 한 shell에서 bridge(DMA)와 decoder/consumer가 같이 접근하는 구성은 E86 shell에 없다. native port는 word/wdata가 5 bank 공유이고, `native_weight_sram`은 요청이 둘 이상 동시에 valid이면 protocol fault로 처리한다. 즉 arbiter 없이 두 master를 직접 붙일 수 없다.

## 추정 (미검증)
- **방안 A (권고)**: E86 shell을 유지하고, `native_weight_store` 안의 bridge와 decoder/consumer 사이에 `r0_native_port_arb`+`r0_native_tile_lease`를 넣는다. 근거: E87(CPU/FW)과 E88(warm reset) 시험이 이 shell의 포트와 핸드셰이크에 묶여 있어 재사용된다. 위험: lease/arb의 stop·quiet를 E86 `quiesce/quiescent`와 합치는 접합부가 새 결함의 주 후보다.
- **방안 B**: E86의 DMA/fabric/store를 `r0_native_controller`로 교체한다. 위험: E87/E88의 호스트 AXI 경로와 warm reset 핸드셰이크를 다시 맞춰야 하고, 위 사실 4 때문에 결과 쓰기 경로를 따로 추가해야 한다.
- 결과 저장은 어느 방안이든 새 경로가 필요하다. 후보는 consumer 출력 → SRAM scale/예비 영역 write 후 기존 DMA로 DDR 쓰기, 또는 DMA write 채널 재사용이다. 선택은 아직 하지 않았다.

## 반증 조건
- lease/arb의 소유권 전이가 E86의 quiesce 순서와 모순되면(예: arb가 응답 보류 중에 DMA drain이 완료로 판정) 방안 A는 접합이 아니라 재설계가 된다. 그때는 방안 B 또는 decoder 단독 부분 통합으로 쪼갠다.

## 다음 단계 (아직 시작 안 함)
1. 작은 단위: E86 shell의 `decoder_quiet_i/consumer_quiet_i`를 실제 `r0_native_port_arb` 기반으로 바꾸는 unit 시험과 변이.
2. decoder만 붙여 DDR→SRAM→decoder 출력 비교.
3. consumer/산술(`r1_matrix_top`)과 결과 저장 경로.

미검증: 위 모든 통합. 시험 실행 0건.
