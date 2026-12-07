# DeepSeek R01 소스 정적 검증 준비

**현재 상태:** 공식 파일의 HEAD 메타데이터와 검사기를 준비했다. 실제 소스 다운로드·byte hash 대조·실제 config/AST 검사는 아직 수행하지 않았다. R01은 완료가 아니다. 초기 context/token-s/batch·시스템 경계도 미확정이며 신규 RTL·P5·V-G6는 보류한다.

## 다운로드 명세와 승인 경계

대상은 [공식 inference 폴더의 고정 revision](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/tree/314113f8a7dadb388215396ba5fbee2c610a04d6/inference)다. 웹 열람 및 HTTPS HEAD로 목록·Content-Length·ETag·X-Repo-Commit만 확인했다. 소스 본문을 로컬에 받지는 않았다.

| 파일(inference/) | HEAD Content-Length(B) |
|---|---:|
| config.json | 1982 |
| model.py | 61669 |
| kernel.py | 23790 |
| engram.py | 8138 |
| convert.py | 9458 |
| README.md | 2029 |
| requirements.txt | 98 |
| **합계** | **107164 (약0.11 MB)** |

revision은 `314113f8a7dadb388215396ba5fbee2c610a04d6`로 고정한다. 실제 URL과 기대 Git blob SHA1은 [manifest](../prof/deepseek_source_manifest.json)에 있다. HEAD의 ETag는 실제 payload와 아직 대조하지 않은 기대값이며, SHA-256 실측값이 아니다.

[AGENTS.md](../AGENTS.md)의 “Downloading code or data needs approval (say what and how large)” 규칙에 따라 별도 승인이 필요하다. 기존 의존 패키지 승인을 소스 승인으로 사용하지 않는다. 승인 범위는 위7개 text이며 저장소 밖 새 빈 임시 폴더에 보관한다. 가중치 다운로드·패키지 설치·upstream 코드 실행은 포함하지 않는다. `requirements.txt`도 내용 확인 대상일 뿐 설치 지시가 아니다.

## 검사기와 현재 검증 범위

[deepseek_source_audit.py](../prof/deepseek_source_audit.py)의 기본 동작은 offline plan이다. 이미 받은 외부 폴더에는 `--source-dir`로 검사만 실행한다. `--download-approved`는 사용자에게 위 범위의 명시적 승인을 받은 뒤에만 호출한다.

- 다운로드 경로·revision·파일7개·합계 byte cap200000을 고정하고 파일별 기대 크기·Git blob을 비교한다. downloaded body의 SHA-256도 기록한다.
- local byte의 Git hash는 `SHA1("blob "+byte수+NUL+body)`로 계산해 manifest와 비교한다. fetch 응답의 revision/ETag도 기대값과 같아야 한다. 별도 publisher 서명·공식 SHA-256을 검증한 것으로 표시하지 않는다.
- config31개 필드를 기존 profile 전사값과 대조한다. `ModelArgs`의 작은 default를 공개 config로 대체하지 않는다. JSON 숫자/boolean/list 형식 차이도 검사한다.
- model/Engram의 class, kernel의 function과 정의 line을 AST로 확인한다. Python을 import하거나 실행하지 않는다. symbol 존재가 graph·alias·실제 dtype/반올림의 의미 검증은 아니다.
- hash에 맞는 파일은 보관하고 정적 config/심볼 검사가 실패하면 그 차이를 조사한다. source bytes를 고치거나 `main` revision으로 자동 fallback하지 않는다.

지금 실행한 것은 **자체 작성 합성 fixture**다.7개 fake text, config31개, class/function 심볼, CLI·stale report 제거를 검증했다. fixture의 top-level `raise`가 실행되지 않았고 network 호출은 차단했다. 크기·Git blob·config 값/type·심볼 이름/type·revision·URL·합계 byte의 오류9종과 다운로드 전 승인/저장소 내부/비어 있지 않은 폴더 거부3종을 확인했다. 이는 실제 DeepSeek source 검증 결과가 아니다.

```sh
python3 prof/check_deepseek_source_audit.py
python3 prof/deepseek_source_audit.py --plan
# 명시적 승인 후, 저장소 밖의 새 빈 폴더에서만:
# python3 prof/deepseek_source_audit.py --download-approved <empty external folder> --out .scratch/source_audit.json
```

## 실제 파일 확보 뒤 해야 할 일

1. byte/hash·config/심볼 대조 결과를 기록하고 E29 전사값 차이가 있으면 기존 계산에 미치는 영향을 보고한다.
2. Linear/quantizer·KV/SWA·indexer·Engram·변환 코드의 scale/activation dtype와 alias/tie를 코드 위치별로 추적한다.
3. graph/실행 shape와 저정밀도 oracle는 별도 검증한다. 정적 hash/config 검사가 통과해도 R01/R02·실제 모델 지원을 완료로 표시하지 않는다.

실제 파일은 아직 없어 분석 source hash·shape·dtype 의미·alias/tie·실행 검증이 남아 있다. 현재 플랫폼 production RTL/공용 firmware 변경, 모델/보드/합성·quick 실행은 없다. E31의 동일 production 소스50/50은 이전 근거로 유지한다.
