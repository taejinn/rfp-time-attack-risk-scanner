<div align="center">
  <img src="docs/assets/upstage-logo.png" alt="Upstage Logo" width="92" />
  <h1>Doc Intent Capture</h1>
  <p>Upstage API 기반 문서 분석·위험요소 정리·선택 캡처 스킬</p>
  <p>
    <a href="README.md"><strong>한국어</strong></a> |
    <a href="README.en.md"><strong>English</strong></a>
  </p>
  <p>
    <img src="https://img.shields.io/badge/version-v1.0.0-2563eb" alt="Version" />
    <img src="https://img.shields.io/badge/license-MIT-16a34a" alt="License" />
    <img src="https://img.shields.io/badge/python-3.10%2B-0ea5e9" alt="Python" />
  </p>
</div>

## 소개
공공 문서(PDF/HWP/HWPX)를 파싱하고, 핵심 위험요소를 구조화해 `Go/No-Go` 판단을 돕는 스킬입니다.
요청 문장(예: "4페이지 표만 캡처")을 해석해 필요한 영역만 선택 캡처할 수 있습니다.

## 주요 기능

### 1) 문서 파싱
- 입력 형식: `.pdf`, `.hwp`, `.hwpx`
- 문서의 텍스트/요소를 분석 가능한 형태로 변환

### 2) 위험요소 분석
- `Go/No-Go` 추천 생성
- 위험 항목을 아래 카테고리로 구조화
  - `Qualification`
  - `Personnel`
  - `Legal`

### 3) 근거 검증
- 결과가 원문 근거와 일치하는지 `is_fact_checked`로 반환
- 기본은 엄격 모드(검증 실패 시 에러)

### 4) 요청 기반 선택 캡처
- 예: `표만 캡처`, `4페이지 표만 캡처`
- 선택 결과 저장
  - `captures.json`
  - `captures.md`
  - `images/*`
  - `tables/*.csv`, `tables/*.json`

## 출력 스키마 (핵심)
- `go_no_go_recommendation`
- `risk_factors`
- `is_fact_checked`
- `captures` (선택 캡처 실행 시)

## 설치
```bash
python3 -m pip install -r requirements.txt
```

## Upstage API Key 설정

### macOS / Linux (bash, zsh)
```bash
export UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"
```

영구 적용(zsh):
```bash
echo 'export UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"' >> ~/.zshrc
source ~/.zshrc
```

### Windows PowerShell
```powershell
$env:UPSTAGE_API_KEY="YOUR_UPSTAGE_API_KEY"
```

## 실행 예시

### 예시 1) 기본 분석
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf
```

### 예시 2) 선택 캡처
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf \
  --capture-output-dir .artifacts/captures \
  --capture-request "4페이지 표만 캡처"
```

### 예시 3) 더미 모드 (API 없이 출력 확인)
```bash
python3 skills/rfp-time-attack-risk-scanner/scripts/run_scan.py \
  samples/public/demo_rfp.pdf \
  --dummy
```

## 환경변수
- `UPSTAGE_API_KEY`: Upstage API 인증 키 (필수)
- `RFP_MAX_FILE_SIZE_MB`: 입력 파일 크기 제한(MB), 기본 `50`
- `GROUNDEDNESS_CHAT_FALLBACK`: 근거 검증 대체 모드(로컬 개발용)
- `RFP_SCANNER_DUMMY`: 더미 출력 모드

## 버전 관리
- 현재 버전: `v1.0.0`
- 변경 이력: [CHANGELOG.md](CHANGELOG.md)
- 정책: [Semantic Versioning](https://semver.org/lang/ko/)
  - `MAJOR`: 호환성 깨짐
  - `MINOR`: 기능 추가(하위 호환)
  - `PATCH`: 버그 수정

## 문서 가이드
- AI 자동 설치 프롬프트: `docs/AI_AUTO_INSTALL_PROMPTS_KR.md`
- Codex/Claude Code 적용 가이드: `docs/PLATFORM_APPLY_GUIDE_KR.md`
- Codex 간단 가이드: `platform_packages/codex/README.md`
- Claude Code 간단 가이드: `platform_packages/claude/README.md`

## 품질 게이트
```bash
python3 scripts/run_quality_gates.py
```

## 공개 저장소 원칙
- 실제 고객 문서/민감 산출물은 포함하지 않음
- 공개용 합성 샘플(`samples/public/demo_rfp.pdf`)만 포함

## 로고/상표 안내
- Upstage 로고 및 상표는 각 권리자에게 권리가 있습니다.
- 이 저장소의 로고 이미지는 제품 연동 설명 목적이며, 공식 브랜드 정책을 우선합니다.
