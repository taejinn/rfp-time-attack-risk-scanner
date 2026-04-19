# Claude Cowork 적용 가이드

최신 상세 가이드: `docs/PLATFORM_APPLY_GUIDE_KR.md`

## 번들 경로
- 원본: `skills/rfp-time-attack-risk-scanner/`
- 동기화본: `platform_packages/claude-cowork/skills/rfp-time-attack-risk-scanner/`
- 동기화 명령: `python3 scripts/sync_platform_skills.py`

## 설치 기본 원칙
- Cowork 환경에서도 스킬 번들 구조는 동일합니다.
- 워커가 `python3 scripts/run_scan.py`를 실행할 수 있어야 합니다.
- `UPSTAGE_API_KEY`는 런타임 환경변수로 주입합니다.

## 스모크 테스트
```bash
python3 platform_packages/claude-cowork/skills/rfp-time-attack-risk-scanner/scripts/run_scan.py samples/public/demo_rfp.pdf --dummy
```

## AI 자동 설치 프롬프트
- `docs/AI_AUTO_INSTALL_PROMPTS_KR.md` 참고
