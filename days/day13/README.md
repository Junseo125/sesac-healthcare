# Day13 · 보건소 파견 — 더러운 데이터가 통계를 어떻게 망치나 (2026-12-16)

> 합성 자료 — 실제 검진 기록 아님. 동 이름과 숫자는 수업용 가짜 자료다.

## 분석팀에 넘긴 것
- docs/cleaning_rules.md — 정제 규칙표 R01~R10(조건 → 조치 → 근거)
- src/hc/clean.py + tests/test_clean.py — 규칙 함수와 테스트 (36 passed)
- days/day13/tools/run_cleaning.py — 받은 기록 → 정제본·정제 기록·확인 목록(두 번 돌려도 같은 지문)
- reports/tables/day13_before_after.csv · day13_dong_compare.csv — 정제 전후 비교
- reports/day13_check_list.csv — 동에 다시 물어볼 32건 + 라온동 60건 재전송 요청

## 내 숫자
- 받은 3,182행 → 정제 후 (     )행 · 확인 필요 (   )건
- 당뇨 의심 1위: 정제 전 (     ) → 정제 후 (     )

## 막힌 점과 해결

## 내일 확인할 것(Day14 품질 게이트)
