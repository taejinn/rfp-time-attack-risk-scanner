# 플랫폼 적용 가이드 (Codex / Claude Code)

이 문서는 이 스킬을 Codex와 Claude Code에 적용하는 방법을 최신 공식 문서 기준으로 정리합니다.

검증 기준일: 2026-04-19

## 공통 준비
1. 의존성 설치
```bash
python3 -m pip install -r requirements.txt
```
2. API 키 설정
```bash
export UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"
```
3. 공개 샘플 파일
- `samples/public/demo_rfp.pdf`

## 스킬 번들 경로
- 원본 번들: `skills/rfp-time-attack-risk-scanner`
- 핵심 파일:
  - `SKILL.md`
  - `scripts/run_scan.py`
  - `runtime/rfp_scanner.py`
  - `references/upstage-for-agents.md`
  - `examples/example-prompts.md`

## Codex 적용

### 설치 위치 (권장 순서)
Codex는 아래 위치의 스킬을 자동 탐색합니다.
1. 저장소 범위: `.agents/skills/<skill-name>`
2. 사용자 범위: `~/.agents/skills/<skill-name>`

권장: 프로젝트 공유 목적이면 저장소 범위(`.agents/skills`)를 사용하세요.

### 설치 예시
```bash
mkdir -p .agents/skills/rfp-time-attack-risk-scanner
cp -R skills/rfp-time-attack-risk-scanner/* .agents/skills/rfp-time-attack-risk-scanner/
```

### 호출 방법
- 명시 호출: Codex에서 `/skills`로 목록 확인 후, `$rfp-time-attack-risk-scanner`로 지정
- 암시 호출: "RFP 리스크 요약해줘", "4페이지 표만 캡처" 같이 설명에 맞는 요청

### 스모크 테스트
```bash
python3 .agents/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```

### 비활성화(필요 시)
`~/.codex/config.toml`에 아래를 추가:
```toml
[[skills.config]]
path = ".agents/skills/rfp-time-attack-risk-scanner/SKILL.md"
enabled = false
```

## Claude Code 적용

### 설치 위치
Claude Code는 다음 위치를 지원합니다.
1. 프로젝트 스킬: `.claude/skills/<skill-name>/SKILL.md`
2. 개인 스킬: `~/.claude/skills/<skill-name>/SKILL.md`

권장: 팀 공유는 프로젝트 스킬(`.claude/skills`)을 사용하세요.

### 설치 예시
```bash
mkdir -p .claude/skills/rfp-time-attack-risk-scanner
cp -R skills/rfp-time-attack-risk-scanner/* .claude/skills/rfp-time-attack-risk-scanner/
```

### 호출 방법
- 명시 호출: `/rfp-time-attack-risk-scanner samples/public/demo_rfp.pdf`
- 자동 호출: 설명(description)과 일치하는 작업 요청 시 Claude가 자동 선택

### 스모크 테스트
```bash
python3 .claude/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```

### 최신 설치 참고(Claude Code 자체)
공식 Quickstart 기준 설치 채널:
- Native Install (권장)
- Homebrew
- WinGet

## 동작 검증 체크리스트
1. `SKILL.md` frontmatter 확인 (`name`, `description`)
2. 더미 실행 성공
3. 실 API 실행 성공 (`UPSTAGE_API_KEY` 필요)
4. 선택 캡처 산출물 생성 확인
   - `.artifacts/captures/.../captures.json`
   - `.artifacts/captures/.../captures.md`

## 트러블슈팅
1. 스킬이 호출되지 않음
- `description`이 너무 모호하면 자동 매칭이 약해집니다.
- 명시 호출(슬래시/스킬 지정)로 먼저 검증하세요.

2. 실행 시 인증 오류
- `UPSTAGE_API_KEY` 미설정 또는 오타를 확인하세요.

3. 파일 경로 오류
- 지원 포맷(`.hwp`, `.hwpx`, `.pdf`)인지 확인하세요.
- 샘플은 `samples/public/demo_rfp.pdf`를 사용하세요.

4. 파일 크기 오류
- 기본 제한은 `RFP_MAX_FILE_SIZE_MB=50`입니다.
- 큰 파일은 분할하거나 제한을 조정하세요.

## 공식 문서
- OpenAI Codex Skills: <https://developers.openai.com/codex/skills>
- Anthropic Claude Code Skills: <https://code.claude.com/docs/en/skills>
- Anthropic Claude Code Quickstart: <https://code.claude.com/docs/en/quickstart>
