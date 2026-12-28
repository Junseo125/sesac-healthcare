# tests/test_day20_dashboard.py — 보건소장의 과업 5개를 브라우저 없이 자동으로 시험
# 실행: uv run pytest -q tests/test_day20_dashboard.py
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

from hc import chs_dash as cd

ROOT = Path(__file__).resolve().parents[1]           # 과정 폴더(tests/ 의 한 단계 위)
APP = ROOT / "apps" / "dashboard" / "app.py"         # 시험할 앱


def open_app(**choices):
    """앱을 열고(choices 가 있으면 사이드바에서 고른 뒤) 화면 상태를 돌려준다."""
    at = AppTest.from_file(str(APP), default_timeout=30).run()
    for key, value in choices.items():
        at.selectbox(key=key).set_value(value).run()
    assert not at.exception, at.exception  # 빨간 오류 상자가 없어야
    return at


def test_task1_opens_with_our_gu():
    """과업 1: 열자마자 영등포구 · 가장 최근 해가 보인다."""
    at = open_app()
    gu, year = at.selectbox(key="gu").value, at.selectbox(key="year").value
    assert gu == "영등포구", f"기본 구가 {gu}"
    assert year == 2025, f"기본 연도가 {year}"


def test_task2_kpi_has_judgement():
    """과업 2: 강북구 흡연율 — 숫자와 판정이 함께 나온다(R2)."""
    at = open_app(gu="강북구")
    value, verdict = at.metric[0].value, at.info[0].value
    assert value == "23.6%", f"강북구 흡연율이 {value}(2025년 값은 23.6%)"
    assert "확실히 높음" in verdict, f"판정 문장: {verdict}"


def test_task3_trend_years_in_order():
    """과업 3: 추이의 연도가 일어난 순서다(R1) — 그래프가 쓰는 표를 직접 확인."""
    long = pd.read_csv(ROOT / "data" / "processed" / "day20_seoul_long.csv")
    t = cd.trend(long, "현재흡연율", "영등포구")
    for _, part in t.groupby("gu"):
        assert part["year"].is_monotonic_increasing, "연도 순서가 섞임"  # 2021 → 2025
    assert t["year"].dtype.kind == "i", "연도가 정수가 아님"          # 글자가 아니라 정수


def test_task4_source_and_definition_follow():
    """과업 4: 출처·기준연도·정의가 화면에 있다(R5)."""
    at = open_app(indicator="걷기실천율", year=2023)
    text = " ".join(c.value for c in at.caption)
    for word in ["지역사회건강조사", "기준연도: 2023", "걷기실천율 ="]:
        assert word in text, f"화면 꼬리표에 '{word}' 없음"


def test_task5_counts_in_one_glance():
    """과업 5: '확실히 높은 구가 몇 곳?'에 화면 한 줄로 답한다(개선 1건)."""
    at = open_app()
    side = " ".join(m.value for m in at.sidebar.markdown)
    assert "확실히 높음 5곳" in side, f"사이드바 판정 줄: {side or '(없음)'}"