
# Day20 · 서울 구별 건강지표 대시보드

받는 사람: 영등포구 보건소장님 · 자료: 질병관리청 지역사회건강조사(KOSIS 시·군·구별 표) 2021~2025

## 다시 돌리는 명령 3줄

```
uv run python scripts/day20_build.py                     # 원본(data/raw/kosis/20261228) → 서울 긴 표
bash days/day20/tools/honesty_check.sh                    # 속이지 않기 점검 8/8
uv run streamlit run apps/dashboard/app.py --server.port 8021   # 화면(끌 때 Ctrl+C)
```

## 원본 받기

KOSIS → '시·군·구별 현재흡연율' · '시·군·구별 걷기 실천율' · '시·군·구별 비만율(자가보고)'
→ 조회설정(항목 5개 · 시점 2021~2025) → 다운로드(CSV · UTF-8) → data/raw/kosis/20261228/ 에 smoking·walking·obesity.csv

## 규칙(설계 메모 apps/dashboard/DESIGN.md)

R1 연도 순서 · R2 신뢰구간·판정 · R3 판정 먼저 · R4 표준화율 · R5 출처·기준연도·정의 · R6 빈 값은 '자료 없음'
