# AI 자동 적용 프롬프트

이 문서는 AI 에이전트에게 "이 스킬을 자동으로 설치하고 검증"시키기 위한 복사용 프롬프트 모음입니다.

검증 기준일: 2026-04-19

## 공통 변수
- `{SKILL_SRC}`: `skills/rfp-time-attack-risk-scanner`
- `{DEMO_FILE}`: `samples/public/demo_rfp.pdf`
- `{SKILL_NAME}`: `rfp-time-attack-risk-scanner`

## 1) Codex용 자동 설치 프롬프트
아래를 그대로 붙여넣으세요.

```text
현재 워크스페이스에서 아래 작업을 순서대로 수행해.

목표:
- 이 저장소의 스킬 번들 `skills/rfp-time-attack-risk-scanner`를 Codex가 자동 인식하는 경로에 설치하고, 실행 검증까지 완료한다.

작업 지시:
1. 대상 경로를 `.agents/skills/rfp-time-attack-risk-scanner`로 사용한다.
2. 대상 폴더를 만들고, `skills/rfp-time-attack-risk-scanner`의 파일/하위 폴더를 모두 복사한다.
3. `SKILL.md`가 존재하는지 확인한다.
4. 더미 스모크 테스트를 실행한다.
   - `python3 .agents/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy`
5. 실행이 성공하면 결과 JSON의 핵심 필드(`go_no_go_recommendation`, `risk_factors`, `is_fact_checked`) 존재 여부를 확인한다.
6. 실패 시 원인과 수정 명령을 제시하고, 자동 재시도 가능한 항목은 재시도한다.
7. 마지막에 아래를 요약 보고한다.
   - 설치 경로
   - 실행 명령
   - 성공/실패 여부
   - 다음 실행 예시(실 API 모드)

추가 규칙:
- 기존 파일이 있으면 덮어쓰기 전에 diff를 확인하고 요약해.
- 민감정보를 파일에 하드코딩하지 마.
- `UPSTAGE_API_KEY`가 없으면 설정 방법만 안내하고 중단해.
```

## 2) Claude Code용 자동 설치 프롬프트
아래를 그대로 붙여넣으세요.

```text
현재 프로젝트에서 아래 작업을 수행해.

목표:
- `skills/rfp-time-attack-risk-scanner`를 Claude Code 프로젝트 스킬로 등록하고 검증한다.

작업 지시:
1. 설치 경로를 `.claude/skills/rfp-time-attack-risk-scanner`로 사용한다.
2. 원본 번들(`skills/rfp-time-attack-risk-scanner`)을 대상 경로로 복사한다.
3. `SKILL.md` frontmatter의 `name`, `description`이 비어있지 않은지 확인한다.
4. 더미 스모크 테스트를 실행한다.
   - `python3 .claude/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy`
5. 테스트 성공 시, 슬래시 커맨드 호출 예시를 제시한다.
   - `/rfp-time-attack-risk-scanner samples/public/demo_rfp.pdf`
6. 실패 시 수정 가능한 항목은 자동 수정 후 1회 재검증한다.

추가 규칙:
- 민감정보 하드코딩 금지
- 결과는 "변경 파일", "실행 명령", "검증 결과" 3개 섹션으로 요약
```

## 3) 환경 자동 판별(공통) 프롬프트
아래 프롬프트는 Codex/Claude Code를 자동 판별해서 설치 경로를 선택합니다.

```text
네가 실행 중인 환경이 Codex인지 Claude Code인지 먼저 판별하고, 그 결과에 따라 스킬 설치 경로를 선택해.

- Codex면 `.agents/skills/rfp-time-attack-risk-scanner`
- Claude Code면 `.claude/skills/rfp-time-attack-risk-scanner`

그 다음 아래를 수행해:
1. `skills/rfp-time-attack-risk-scanner`를 대상 경로에 복사
2. `SKILL.md` 존재 확인
3. 더미 실행
   - `python3 <설치경로>/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy`
4. 성공 시 실제 실행 커맨드 예시 출력
   - `python3 <설치경로>/scripts/run_scan.py samples/public/demo_rfp.pdf`
5. 실패 시 원인/해결 방법/재시도 결과를 보고

보고 형식:
- Detected Environment
- Install Path
- Validation Command
- Validation Result
- Next Command
```

## 4) 실 API 모드 실행 프롬프트
`UPSTAGE_API_KEY`를 설정한 이후 실제 분석을 시키고 싶을 때 사용합니다.

```text
`UPSTAGE_API_KEY`가 설정되어 있는지 먼저 확인하고, 설정되어 있으면 아래 순서로 실행해.

1. 기본 분석
   - `python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf`
2. 선택 캡처 분석
   - `python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --capture-output-dir .artifacts/captures --capture-request "4페이지 표만 캡처"`
3. 결과를 한국어로 간단 요약
   - Go/No-Go
   - 핵심 리스크 3개
   - 생성된 캡처 파일 경로
```
