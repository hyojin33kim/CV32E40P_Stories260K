# DeepSeek 진행 상태 — 2026-12-15

기준: 1→10 순서. 후보/검토본 완료와 실제 chip 구현·검증 완료를 구분한다.
소유자 지시로 260K DDR 전환은 진행하지 않고 DeepSeek로 복귀했다.
**후속 소유자 결정:** [DDR5 chip-level simulation 우선·DDR4 FPGA 후속](DEEPSEEK_DDR_VALIDATION_STRATEGY.md).
자사 PHY 부재는 물리 sharing 검증의 열린 조건으로 남기고 공통 chip 기능 통합은 계속한다.

| 단계 | 이번까지 진행한 것 | 남은 완료 조건 |
|---|---|---|
| 1 chip 경계 | 기능19개 책임·기존 파일·공통구조·port·주소/clock/reset 검토본 | chip/tile 수·실제 binding·주소맵 최종 동결 |
| 2 수치 계약 | N01~N14 입력/누적/scale/rounding·예외·GPU gate7개 | 원본 대조·adapter 확장·정책 채택(R02 open) |
| 3 SRAM | 선택62역할446960B·용량8안·handoff40안, native SRAM+AXI bridge 실제 저장체 subsystem | whole-chip 저장 역할·실제 macro/port/ECC·제품용량/MB-MiB 선택·CPU/R1 연결 |
| 4 DDRC/PHY | E83 취득/실행, E84 native64·변이4, E85 한정AXI128/주소64guard·backpressure4seed/변이6·E86 DMA/SRAM 연결 통과 | init-training·chip연결·controller최종채택. Q01~Q09 물리 sharing/h 별도gate |
| 5 공통 core 통합 | E86 실제R0 frontend/DMA↔DDR5↔SRAM 통합4seed·변이8 통과. E87 CPU/DM/FW smoke·E88 warm reset56case/52회 통과 | cold isolation·실lease/decoder/consumer·R1/attention·memory/DDR binding 전체 연결 |
| 6 ABI/FW | E87 FW descriptor 제출·CQ/IRQ·DECERR/reset·재실행 확인 | 복수queue·제품driver·초기화/training·MATRIX_JOB·비행렬 연산·image/fence 구현 |
| 7 scheduler/KV/TP | E75 소프트웨어 계약·E78~80 local job 후보 존재 | 실제 layer/expert/head/global KV/lookup/index/collective 구현 |
| 8 FPGA 전체 검증 | DDR4 backend 사용, DDR5 daughterboard는 향후 확장으로 방향 확정 | 같은 공통 core RTL/FW로 실동작 검증. DDR5 controller 검증 근거는 우선 simulation |
| 9 ASIC 가능성 | binding/clock/reset/DFT hook 검토 항목 지정 | 실제 IP·macro·공정 조건의 합성/STA/CDC/RDC/면적·전력 |
| 10 최적화·chip 마무리 | 아직 미착수 | 실제 traffic/stall·성능 병목 후 최적화, DFT/P&R/signoff |

다음 작업은 **공개 DDR5 controller·PHY model/adapter·DRAM model의 실제 경계 검토**다.
실 ASIC PHY 및 two-PHY 공유 gate를 기능 simulation과 분리해5번 chip 통합을 진행한다.
현재 h를0이나 공개 IP의 다른 전환 시간으로 대체하지 않는다. GPU 원본 대조는 별도 수치 gate다.

주요 위험: h100µs/소비율89.6GB/s의 조건부 모델에서는 named 저장 역할18469360B로16MB/MiB를 초과한다.
이는 h 실측이나32MB 제품 선택의 근거가 아니다. 실제 consumption·stall 허용·h·whole-chip 역할을 받아 다시 산정한다.

근거:
- [1번 경계](DEEPSEEK_CHIP_CORE_BOUNDARY.md)
- [2번 수치 계약](DEEPSEEK_NUMERIC_CONTRACT_REVIEW.md)
- [3번 SRAM 구현·검증 범위](DEEPSEEK_SRAM_FOUNDATION.md)
- [4번 자료·gate](DEEPSEEK_DDR_PHY_READINESS.md)

기존 production 회귀의 최종 상태는 최신 인계 및 E82 raw를 따른다.
standalone SRAM 시험이 production SoC 전체 통합 시험을 대신하지 않는다.
