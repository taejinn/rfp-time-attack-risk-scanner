# Example Prompts

## Full scan
- "이 HWP RFP 문서 리스크 요약해줘"
- "Analyze this RFP and return Go/No-Go with three risk factors"

## Selective capture
- "4페이지 표만 캡처해줘"
- "평가 항목 표만 캡처해서 경로 알려줘"
- "capture only tables on page 2"

## Expected result shape (summary)
- `go_no_go_recommendation`: `Go` | `No-Go`
- `risk_factors`: list of `Qualification` / `Personnel` / `Legal`
- `is_fact_checked`: boolean
- Optional `captures` object with artifact paths.
