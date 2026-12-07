# DeepSeek R01 소스 정적 대조 (E38 준비 / E39 실행)

**현재 상태(E39):** 사용자의7개파일107164 B 취득·정적검사 승인을 받아 저장소 밖 새 `/tmp/deepseek-source-audit-*` 폴더에 받았다.7개 size/Git blob/SHA-256·config31개·AST 정의 대조가 일치했다. 원본 수치 경로의 선택적 AST 조건과 in-memory 변이5종도 확인했다. **정적 source 대조 완료이며 실행 graph/shape·모델 수치·RTL 검증은 아니다.** 초기 목표/시스템 경계와 신규RTL·P5·V-G6 보류는 유지한다.

실제 파일 hash는 [audit result](../prof/deepseek_source_audit_result.json), 선택적 AST 결과는 [static findings](../prof/deepseek_source_static_findings.json), 실행 범위는 [run](../prof/deepseek_source_audit_run.json)에 있다. 소스 본문은 저장소에 넣지 않았다. 로컬 취득 경로는 추적하지 않는 `.scratch/deepseek_source_audit/source_directory.txt`에 기록했다.

### E39에서 요구사항을 보충한 핵심

| 정적 확인 | 고정 source 위치 | 영향 |
|---|---|---|
| FP4/FP8 weight Linear 모두 FP8 activation quant | model.py181~204 | INT8 또는 BF16×FP4 지원으로 대체하지 않는다 |
| FP4 kernel:K32 scale·FP32 accumulate/BF16 output 기본값 | kernel.py478~557 | R03의 실제 oracle는 operator별 block/scale 순서를 포함해야 한다 |
| attention:64행 online softmax·BF16 q/KV/output·BF16 probability·sink | kernel.py311~387 | E35 FP32/OptionA/global-max 두pass는 별도 실험 계약이며 원본 golden이 아니다 |
| 전체 index einsum 이후 candidate mask | model.py555~580 | E29/E37 candidate-only 비용은 최적화 제안으로 유지 |
| KV inplace quant/dequant·prefix concat | model.py740~781, kernel.py98~124 | packed 저장/concat 제거는 원본 allocation·실측과 구분 |
| main embed/head 별도 생성·head명시FP32·MTP는main공유 | model.py999~1008,1204~1216 | MTP 중복 계상은 제외; checkpoint alias/실제 bytes는 미검증 |
| embedding/일부cache는caller의torch default dtype의존 | model.py166,523,667,674,1299 | 별도 constructor 사실만으로 모든 runtime BF16 allocation을 증명하지 않음 |
| Engram tableFP8/E8M0 scale·lookup후BF16변환 | model.py296~320 |264 B/row 가정과 대조되나 실제 hash/locality/체크포인트는 미검증 |

E35의 통과 결과와 E36 두pass 일정은 폐기하지 않는다. **동일 FP32/OptionA 실험 경로에 대한 근거로 한정**한다. 원본online attention의재스케일·BF16중간반올림·sink를 포함하는 독립 oracle가 다음 수치 검증 대상이다. 원본kernel을실행하거나bit-exact 재현한 것은 아니다.


## 다운로드 명세와 승인 경계

대상은 [공식 inference 폴더의 고정 revision](https://huggingface.co/deepseek-ai/DeepSeek-V4.1-Flash/tree/314113f8a7dadb388215396ba5fbee2c610a04d6/inference)다. 웹 열람 및 HTTPS HEAD로 목록·Content-Length·ETag·X-Repo-Commit만 확인했다. 이 표는 E38의 HEAD 관측값이며 E39에서 실제 body와도 대조했다.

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

revision은 `314113f8a7dadb388215396ba5fbee2c610a04d6`로 고정한다. 실제 URL과 기대 Git blob SHA1은 [manifest](../prof/deepseek_source_manifest.json)에 있다. HEAD ETag는 E38의 기대값이었다. E39에서 payload Git blob과 대조했고 SHA-256도 기록했다. 별도 publisher 서명을 확인한 것은 아니다.

[AGENTS.md](../AGENTS.md)의 “Downloading code or data needs approval (say what and how large)” 규칙에 따라 별도 승인이 필요하다. E39의 별도 승인 범위는 위7개 text이며 저장소 밖 새 빈 임시 폴더에 보관한다. 가중치 다운로드·패키지 설치·upstream 코드 실행은 포함하지 않는다. `requirements.txt`도 내용 확인 대상일 뿐 설치 지시가 아니다.

## 검사기와 현재 검증 범위

[deepseek_source_audit.py](../prof/deepseek_source_audit.py)의 기본 동작은 offline plan이다. 이미 받은 외부 폴더에는 `--source-dir`로 검사만 실행한다. `--download-approved`는 사용자에게 위 범위의 명시적 승인을 받은 뒤에만 호출한다.

- 다운로드 경로·revision·파일7개·합계 byte cap200000을 고정하고 파일별 기대 크기·Git blob을 비교한다. downloaded body의 SHA-256도 기록한다.
- local byte의 Git hash는 `SHA1("blob "+byte수+NUL+body)`로 계산해 manifest와 비교한다. fetch 응답의 revision/ETag도 기대값과 같아야 한다. 별도 publisher 서명·공식 SHA-256을 검증한 것으로 표시하지 않는다.
- config31개 필드를 기존 profile 전사값과 대조한다. `ModelArgs`의 작은 default를 공개 config로 대체하지 않는다. JSON 숫자/boolean/list 형식 차이도 검사한다.
- model/Engram의 class, kernel의 function과 정의 line을 AST로 확인한다. Python을 import하거나 실행하지 않는다. symbol 존재가 graph·alias·실제 dtype/반올림의 의미 검증은 아니다.
- hash에 맞는 파일은 보관하고 정적 config/심볼 검사가 실패하면 그 차이를 조사한다. source bytes를 고치거나 `main` revision으로 자동 fallback하지 않는다.

E38에서 실행한 것은 **자체 작성 합성 fixture**다.7개 fake text, config31개, class/function 심볼, CLI·stale report 제거를 검증했다. fixture의 top-level `raise`가 실행되지 않았고 network 호출은 차단했다. 크기·Git blob·config 값/type·심볼 이름/type·revision·URL·합계 byte의 오류9종과 다운로드 전 승인/저장소 내부/비어 있지 않은 폴더 거부3종을 확인했다. 이는 실제 DeepSeek source 검증 결과가 아니다.

```sh
python3 prof/check_deepseek_source_audit.py
python3 prof/deepseek_source_audit.py --plan
# 명시적 승인 후, 저장소 밖의 새 빈 폴더에서만:
# python3 prof/deepseek_source_audit.py --download-approved <empty external folder> --out .scratch/source_audit.json
```

## 실제 파일 확보 후 남은 검증

1. 완료: byte/hash·config31·심볼을 대조했다. 수치 입력이 일치해 E37 수치 CSV3종을 변경하지 않았다.
2. 선택적정적검토: 위 표의Linear/quantizer·KV/indexer/Engram·생성/공유 관계를코드위치별로확인했다. 전체alias/tie·실제runtime장부는미검증이다.
3. graph/실행 shape와 저정밀도 oracle는 별도 검증한다. 정적 hash/config 검사가 통과해도 R01/R02·실제 모델 지원을 완료로 표시하지 않는다.

E39에서 실제 byte/config/정의 대조와 선택적 static 사실 확인을 마쳤다. 실행 shape/graph·전체 alias/tie·연산 반올림/정확도 검증은 남아 있다. 현재 플랫폼 production RTL/공용 firmware 변경, 모델/보드/합성·quick 실행은 없다. E31의 동일 production 소스50/50은 이전 근거로 유지한다.

E39에서는 source module을 import/실행하지 않고 JSON/AST/text만 읽었다. AST 변이는 activation종류, attention block, probability cast, sink, main embed/head 생성의5종을 메모리 안에서만 바꿔 검출했고 원본파일 hash를 다시 확인했다. R01/R02 전체 완료나 모델지원으로 표시하지 않는다.
