# Codex 적용 가이드

최신 상세 가이드: `docs/PLATFORM_APPLY_GUIDE_KR.md`

## 번들 경로
- 원본: `skills/rfp-time-attack-risk-scanner/`
- 동기화본: `platform_packages/codex/skill/rfp-time-attack-risk-scanner/`
- 동기화 명령: `python3 scripts/sync_platform_skills.py`

## Codex 설치 경로 (권장)
- 저장소 범위: `.agents/skills/rfp-time-attack-risk-scanner`
- 사용자 범위: `~/.agents/skills/rfp-time-attack-risk-scanner`

## 설치 예시
```bash
mkdir -p .agents/skills/rfp-time-attack-risk-scanner
cp -R skills/rfp-time-attack-risk-scanner/* .agents/skills/rfp-time-attack-risk-scanner/
```

## 호출 방식
- 명시 호출: `/skills` 확인 후 `$rfp-time-attack-risk-scanner`
- 암시 호출: "RFP 리스크 요약", "표만 캡처" 같은 요청

## 스모크 테스트
```bash
python3 .agents/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```
