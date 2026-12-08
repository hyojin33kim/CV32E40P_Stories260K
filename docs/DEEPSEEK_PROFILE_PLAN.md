# DeepSeek-V4.1-Flash 요구량 산정 계획

## 목적과 기준점

- 목적: DeepSeek-V4.1-Flash를 지원할 차기 가속기의 연산·메모리 요구량 산정.
- 현재 플랫폼은 연산별 측정과 메모리 접근 재생에 사용한다.
- 기준 태그: `baseline-pre-deepseek-profile-20261206`, 커밋 `fc0c6a0`.
- 이 태그는 현재 추적 파일의 스냅샷이다. 미추적 파일·빌드 산출물은 포함하지 않는다.
- 태그 생성 시 회귀를 재실행하지 않았다. 인계 기록의 quick 50/50은 병합 전 결과이며, 현재 커밋의 재검증 결과가 아니다.
- 기존 근거: 260K DDR 경로 비트 일치, 120 MHz OOC WNS +0.442 ns. 15M RTL 실행·보드 실행은 미완료.
- 계획·정적 분석 브랜치: `profile/deepseek-v4.1-flash`(PR #27 병합). 후속 타일 측정 브랜치: `profile/deepseek-rtl-tiles`. 사용자가 2026-12-06에 원격 보관을 승인했다. 변경은 PR로 검토하고 소유자가 병합한다.

## 초기 범위

- 2026-12-06 사용자 지시: Profile 분석 우선, P5·V-G6 구현 보류. 1차 정적 비용표·시험 설계 결과는 [DEEPSEEK_PROFILE_ANALYSIS.md](DEEPSEEK_PROFILE_ANALYSIS.md) 참고(E29, V-DP1 부분).
- 후속 합성 타일·행 접근은 기존 RTL에서 54/54회 통과, 펌웨어 변이 3종 검출(E30, V-DP2). 결과와 적용 한계는 [DEEPSEEK_TILE_RESULTS.md](DEEPSEEK_TILE_RESULTS.md)에 기록한다. 원본 모델 trace나 FP8/FP4 실행 결과가 아니다.
- PR #28 병합 후 `profile/deepseek-128k`에서 P2 128 KiB component 시험 24/24, 변이 4종, legacy 호환 3종을 확인했다(E32, V-DP3). [DEEPSEEK_128K_RESULTS.md](DEEPSEEK_128K_RESULTS.md) 참고. 당시 후속 항목은 head 재사용과 query/중간값 저장·spill을 함께 포함하는 시험이었다(E33에서 완료).
- E33에서 head 재사용·score spill과 기존 GEMV mode B AV를 포함한 합성 component 13/13, 펌웨어 변이7/7을 확인했다(V-DP4). [DEEPSEEK_HEAD_REUSE_RESULTS.md](DEEPSEEK_HEAD_REUSE_RESULTS.md) 참고. 실제640행은 VFU/AV buffer 한계 밖이며 다음은 실제 shape/dtype/group의 자원·지연 계산이다.
- E34에서 실제 shape의 자원·공급 계산 용량288/지연기본항486조합과 변이5종 검출을 완료했다(V-DP5 부분). [DEEPSEEK_ATTENTION_SIZING.md](DEEPSEEK_ATTENTION_SIZING.md) 참고. 640행 실행은 미검증이며 다음은 global softmax/AV carry 독립 C 수치 기준이다.
- E35에서 분할 global softmax/AV carry 독립 C 정상35+E33 host9 bit-exact, 변이9종 검출을 완료했다(V-DP6 부분). [DEEPSEEK_ATTENTION_CONTRACT.md](DEEPSEEK_ATTENTION_CONTRACT.md) 참고. host 수치 기준이며 RTL 지원/전체 모델 검증은 아니다. 다음은 gather/decode·SRAM 공급률 비용 연결이다.
- E36에서 gather/decode·SRAM operand/carry·발행을 포함한 가상공급일정72/비용176조합·변이7종을 검증했다(V-DP7 부분). [DEEPSEEK_SUPPLY_COST.md](DEEPSEEK_SUPPLY_COST.md) 참고. 다음은 expert/projection·indexer와 통합한 차기 가속기 요구사항 초안이다.
- E37에서 [차기 가속기 요구사항 v0.1](DEEPSEEK_ACCELERATOR_REQUIREMENTS.md), 요구12개·envelope12/목표가정72/tile8 및 변이5종 검출을 완료했다(V-DP8 부분). 목표context/token-s/batch와메모리계층은소유자결정전이며RTL확정이나실제모델지원완료가아니다.
- E38에서 [R01 source 정적검증 준비](DEEPSEEK_SOURCE_AUDIT.md)를 진행했다(V-DP9 부분). HEAD7개107164 B와manifest/검사기/합성fixture검증을준비했으나 실제source다운로드와검사는별도승인대기다.
- E39에서 사용자승인후 고정source7개107164 B의실제byte/Git blob/SHA256/config31/정의AST를확인했다(V-DP10부분). 원본online/BF16/sink와FP8×FP4 경로를요구사항에보충했다. 실제모델수치/oracle/runtime는미검증이며다음은R02다.
- 텍스트, batch 1, 단일 토큰 decode를 먼저 분석한다. Prefill은 별도 비용표로 분리한다.
- 모델 저장소와 revision, 설정·수치 형식·연산 의미를 고정한다. 최초 대화의 개략 계산은 검증된 모델 비용표로 취급하지 않는다.
- 연산량(MAC/FLOP 정의 명시), 저장 용량, 실제 전송량, peak 활성값, 요청 크기·국소성·의존 관계를 구분한다.
- 원본 전체 모델 실행, 비전, 추측 디코딩 최적화, 신규 RTL 구현은 초기 산출물 범위 밖이다.
- 기존 P5·V-G6·합성 설정 변경의 승인 대기 상태는 유지한다. 코드·가중치 다운로드와 외부 기록은 기존 승인 규칙을 따른다.

## 순서와 완료 조건

1. **정적 비용표**: 공식 설정과 연산 정의에서 DAG, shape, 호출 횟수, dtype, 가중치·활성값·KV 크기를 추출한다. MoE·attention/indexer·Engram·mHC를 누락 없이 열거하고 근거 revision을 기록한다.
2. **측정 설계**: context와 메모리 조건을 정의하고 GEMV/FFN, attention gather, Engram lookup의 재현 가능한 시험 입력과 카운터 목록을 만든다. 사용자가 목표 성능을 정하기 전에는 대역폭·연산량 대비 성능 곡선으로 제시한다.
3. **Trace 확보**: 실행 환경이 확보되면 expert ID, 희소 index, 요청 주소·크기와 데이터 의존성을 수집한다. 환경이 없으면 합성 trace를 사용하고 재사용률 등 가정을 명시한다. 메모리 footprint를 단순히 대역폭으로 나누어 실제 성능으로 보고하지 않는다.
4. **현재 플랫폼 재생**: 지원되는 연산과 메모리 요청부터 측정한다. 지원되지 않는 shape·dtype는 명시적으로 분리하고 타일링·변환 비용을 포함한다. RTL 변경 전 기준 커밋에서 `./reproduce.sh quick` 50/50을 재확인한다(시간 표시 로그와 PID 보관, 기존 실행 충돌 확인).
5. **차기 구조 산정**: MAC 병렬도, SRAM·cache 용량, 외부 메모리 대역폭·지연·outstanding 요구량을 sweep하고 병목 및 민감도를 제시한다. 신규 RTL은 이 결과로 우선순위를 정한다.

## 보고와 검증

- 실측, 실제 trace 기반 추정, 합성 trace 기반 추정, 이론 계산을 각 결과에 표시한다.
- 전체 모델 token/s는 현재 플랫폼의 작은 커널 측정만으로 확정하지 않는다. 의존 관계와 전송·연산 중첩, CPU/발행 비용을 포함한 모델로 산정한다.
- 새 측정기는 의도적인 count·주소·기대값 변이로 오류 검출 여부를 확인한다.
- 신규 시험 결과는 프로젝트 규칙에 따라 verification 데이터, experiment 데이터, raw 출력 및 생성 문서를 함께 기록한다.
- 최종 산출물: 연산별 비용표, trace/재생 사양, 병목별 측정 결과, 차기 가속기 자원·성능 요구량과 미확인 조건.

## 참고할 공식 자료

- 모델 설명: https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash
- 설정: https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/blob/main/config.json
- 기술 보고서: https://arxiv.org/abs/2609.19969

위 링크는 출발점이다. 분석 시작 시 revision을 고정하고 문서·설정·구현 간 일치를 확인한다.
