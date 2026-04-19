# Claude Code 적용 가이드

최신 상세 가이드: `docs/PLATFORM_APPLY_GUIDE_KR.md`

## 번들 경로
- 원본: `skills/rfp-time-attack-risk-scanner/`
- 동기화본: `platform_packages/claude/skills/rfp-time-attack-risk-scanner/`
- 동기화 명령: `python3 scripts/sync_platform_skills.py`

## Claude Code 설치 경로 (권장)
- 프로젝트 범위: `.claude/skills/rfp-time-attack-risk-scanner`
- 사용자 범위: `~/.claude/skills/rfp-time-attack-risk-scanner`

## 설치 예시
```bash
mkdir -p .claude/skills/rfp-time-attack-risk-scanner
cp -R skills/rfp-time-attack-risk-scanner/* .claude/skills/rfp-time-attack-risk-scanner/
```

## 호출 방식
- 명시 호출: `/rfp-time-attack-risk-scanner samples/public/demo_rfp.pdf`
- 자동 호출: 설명(description)과 일치하는 요청

## 스모크 테스트
```bash
python3 .claude/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```
