# apps/dashboard/app.py — Day20 지역사회건강 대시보드(4교시 1판)
# 실행: uv run streamlit run apps/dashboard/app.py --server.port 8021
from pathlib import Path

import pandas as pd
import streamlit as st

from hc import chs_dash as cd   # 2·4교시에 만든 계산 모듈(판정은 화면이 아니라 모듈에서)

DATA = Path("data/processed/day20_seoul_long.csv")
st.set_page_config(page_title="서울 구별 건강지표", layout="wide")


@st.cache_data                       # 같은 입력이면 다시 읽지 않고 기억해 둔 결과를 씀
def load(path_text):
    print(f"[load] 파일 읽음: {path_text}", flush=True)  # 진짜로 읽을 때만 서버 터미널에 찍힘
    return pd.read_csv(path_text)


if not DATA.exists():
    st.error("데이터 파일이 없습니다 — 터미널에서 uv run python scripts/day20_build.py 를 먼저 실행하세요.")
    st.stop()
long = load(str(DATA))

# ── 사이드바: 고르는 곳 ──
st.sidebar.header("고르기")
indicator = st.sidebar.selectbox("지표", list(cd.INDICATORS.values()), key="indicator")
gus = sorted(long.loc[long["gu"] != cd.REF, "gu"].unique())
gu = st.sidebar.selectbox("우리 구", gus, index=gus.index("영등포구"), key="gu")
years = sorted(long["year"].unique())
year = st.sidebar.selectbox("연도", years, index=len(years) - 1, key="year")  # 기본 = 가장 최근 해

# ── KPI 카드: 우리 구 vs 서울 전체 ──
st.title(f"{gu} · {indicator} ({year})")
k = cd.kpi(long, indicator, gu, year)
c1, c2, c3 = st.columns(3)
c1.metric(f"{gu} 표준화율", f"{k['std']:.1f}%", help=f"95% 신뢰구간 {k['lo']:.1f}~{k['hi']:.1f}%")
c2.metric("서울 전체 표준화율", f"{k['ref']:.1f}%")
c3.metric("차이(우리 구 − 서울)", f"{k['diff']:+.1f}%p", delta_color="off")
st.info(f"판정: **{k['judge']}** — {gu}의 95% 신뢰구간 {k['lo']:.1f}~{k['hi']:.1f}%와 서울 전체 {k['ref']:.1f}% 비교 (응답자 {k['n']}명)")
# ───────── 5교시에 덧붙임: 추이·순위 ─────────
import plotly.graph_objects as go  # 그래프(마우스를 올리면 값이 보임)

tab1, tab2 = st.tabs(["📈 추이", "📊 25개 구 비교"])

with tab1:
    t = cd.trend(long, indicator, gu)
    fig = go.Figure()
    for name, part in t.groupby("gu", sort=False):
        fig.add_trace(go.Scatter(
            x=part["year"], y=part["std"], name=name, mode="lines+markers",
            error_y=dict(type="data", symmetric=False,
                         array=part["hi"] - part["std"], arrayminus=part["std"] - part["lo"]),
            connectgaps=False))             # R6: 빈 해는 선을 잇지 않음
    fig.update_layout(xaxis=dict(dtick=1, title="연도"), yaxis_title="표준화율(%)", height=380)
    st.plotly_chart(fig)
    st.caption("세로 막대 = 95% 신뢰구간 · 연도는 일어난 순서(R1)")

with tab2:
    r = cd.rank_table(long, indicator, year)
    colors = {"확실히 높음": "#d62728", "확실히 낮음": "#1f77b4", "차이 불분명": "#9e9e9e", "자료 없음": "#ffffff"}
    fig2 = go.Figure(go.Scatter(
        x=r["std"], y=r["gu"], mode="markers",
        marker=dict(color=[colors[j] for j in r["judge"]], size=10),
        error_x=dict(type="data", symmetric=False, array=r["hi"] - r["std"], arrayminus=r["std"] - r["lo"]),
        text=r["judge"], hovertemplate="%{y}: %{x:.1f}% (%{text})<extra></extra>"))
    fig2.add_vline(x=r["ref"].iloc[0], line_dash="dash", annotation_text="서울 전체")
    fig2.update_layout(yaxis=dict(autorange="reversed"), xaxis_title="표준화율(%)", height=620)
    st.plotly_chart(fig2)
    st.dataframe(r, hide_index=True)
# ───────── 6교시에 덧붙임: 꼬리표·내려받기 ─────────
st.divider()
st.caption(f"출처: {cd.SOURCE} · 기준연도: {year}")
st.caption(f"정의: {indicator} = {cd.DEFINITIONS[indicator]}")
st.caption(cd.NOTE)
st.download_button(
    "⬇️ 이 표 내려받기(CSV, 꼬리표 포함)",
    data=cd.tagged_csv(cd.rank_table(long, indicator, year), indicator, year),
    file_name=f"day20_{gu}_{year}.csv", mime="text/csv")

# ───────── 7교시에 덧붙임: 개선 1건 — 판정 개수를 사이드바 맨 아래에 ─────────
counts = cd.rank_table(long, indicator, year)["judge"].value_counts()
st.sidebar.markdown(
    f"**{year}년 25개 구 판정** — 확실히 높음 {counts.get('확실히 높음', 0)}곳 · "
    f"확실히 낮음 {counts.get('확실히 낮음', 0)}곳 · 차이 불분명 {counts.get('차이 불분명', 0)}곳")