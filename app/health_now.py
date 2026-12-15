"""지금 우리 동네 건강 알리미 — 실행: uv run streamlit run app/health_now.py"""
import json
import os
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import pandas as pd
import streamlit as st

from hc.seoul import DAY_NAMES, check_result, load_rows, tidy_places

API_HOST = os.environ.get("API_HOST", "http://openapi.seoul.go.kr:8088")


def seoul_key() -> str:
    for line in Path(".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SEOUL_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(".env에 SEOUL_KEY가 없습니다")


def get_json(path: str) -> dict:
    """서울 API를 불러 JSON으로 돌려준다. path 예: 'RealtimeCityAir/1/25/'"""
    url = f"{API_HOST}/{seoul_key()}/json/{path}"
    with urllib.request.urlopen(url, timeout=20) as r:
        text = r.read().decode("utf-8")
    try:
        return json.loads(text)
    except json.JSONDecodeError:              # 오류는 JSON이 아니라 XML로 올 때가 있다
        return {"RESULT": text[:200]}


@st.cache_data(ttl=600)                      # 10분 동안은 다시 부르지 않음(호출 아끼기)
def live_air() -> pd.DataFrame:
    body = get_json("RealtimeCityAir/1/25/")
    check_result(body, "RealtimeCityAir")
    return pd.DataFrame(body["RealtimeCityAir"]["row"])


@st.cache_data
def places(service: str) -> pd.DataFrame:
    return load_rows(service)


st.set_page_config(page_title="우리 동네 건강 알리미", page_icon="🏥")
st.title("🏥 지금 우리 동네 건강 알리미")

now = datetime.now()
day = st.sidebar.selectbox("요일", list(DAY_NAMES), index=now.isoweekday() - 1, format_func=DAY_NAMES.get)
hhmm = st.sidebar.slider("시각", 0, 23, now.hour) * 100

pharm_raw = places("TbPharmacyOperateInfo")
gu_list = sorted(pharm_raw["DUTYADDR"].str.split().str[1].dropna().unique())
gu = st.selectbox("어느 구인가요?", gu_list, index=gu_list.index("영등포구") if "영등포구" in gu_list else 0)
st.caption(f"기준: {now:%Y-%m-%d %H:%M} · 출처: 서울 열린데이터광장(실시간 대기환경 · 약국 운영시간 · 병의원 정보)")

# ① 실시간 대기질 (지금 API를 부른다)
air = live_air()
mine = air[air["MSRSTN_NM"] == gu]
st.subheader("① 지금 공기")
if mine.empty:
    st.warning(f"{gu} 측정값이 지금 응답에 없습니다(점검 중일 수 있음).")
else:
    row = mine.iloc[0]
    c1, c2, c3 = st.columns(3)
    c1.metric("미세먼지 PM10", f"{row['PM']} ㎍/㎥" if pd.notna(row["PM"]) else "점검중")
    c2.metric("초미세먼지 PM2.5", f"{row['FPM']} ㎍/㎥" if pd.notna(row["FPM"]) else "점검중")
    c3.metric("통합대기등급", row["CAI_GRD"])
    fpm = pd.to_numeric(row["FPM"], errors="coerce")
    if pd.notna(fpm) and fpm > 35:
        st.error("초미세먼지 '나쁨' — 외출 때 보건용 마스크(KF80 이상)를 권합니다. 아래 지금 문 연 약국에서 살 수 있어요.")

# ② 지금 문 연 약국 (오늘 받아 둔 원본으로 계산)
st.subheader("② 지금 문 연 약국")
pharm = tidy_places(pharm_raw, day, hhmm)
open_now = pharm[(pharm["구"] == gu) & pharm["지금영업"]].dropna(subset=["위도", "경도"])
st.write(f"{gu} 약국 {int((pharm['구'] == gu).sum())}곳 중 **지금 영업 {len(open_now)}곳**")
if len(open_now):
    st.map(open_now.rename(columns={"위도": "lat", "경도": "lon"}), size=30)
    st.dataframe(open_now[["이름", "주소", "전화", "영업시간"]], hide_index=True)

# ③ 응급실 운영 병원
st.subheader("③ 응급실 운영 병원")
hosp_raw = places("TbHospitalInfo")
er = hosp_raw[(hosp_raw["DUTYERYN"].astype(str) == "1") & (hosp_raw["DUTYADDR"].str.split().str[1] == gu)]
st.dataframe(er[["DUTYNAME", "DUTYDIVNAM", "DUTYADDR", "DUTYTEL1"]]
             .rename(columns={"DUTYNAME": "병원", "DUTYDIVNAM": "종별", "DUTYADDR": "주소", "DUTYTEL1": "전화"}),
             hide_index=True)
st.caption("⚠️ 등록된 운영시간 기준입니다. 방문 전 전화로 확인하세요. 응급 상황은 119.")

# ── 확장 A: 따릉이 ─────────────────────────────
@st.cache_data(ttl=300)
def live_bikes() -> pd.DataFrame:
    rows = []
    for start in range(1, 5001, 1000):                 # 1000건씩, 빈 쪽이 나오면 멈춤
        body = get_json(f"bikeList/{start}/{start + 999}/")
        if "rentBikeStatus" not in body:
            break
        rows += body["rentBikeStatus"]["row"]
    df = pd.DataFrame(rows)
    df["lat"] = pd.to_numeric(df["stationLatitude"])
    df["lon"] = pd.to_numeric(df["stationLongitude"])
    df["자전거"] = pd.to_numeric(df["parkingBikeTotCnt"])
    return df

st.subheader("④ 약국 근처 따릉이")
if len(open_now):
    target = st.selectbox("어느 약국 근처?", open_now["이름"])
    p = open_now[open_now["이름"] == target].iloc[0]
    bikes = live_bikes()
    bikes["거리m"] = (((bikes["lat"] - p["위도"]) * 111000) ** 2 + ((bikes["lon"] - p["경도"]) * 88000) ** 2) ** 0.5
    near = bikes.nsmallest(5, "거리m")[["stationName", "자전거", "거리m"]].round({"거리m": 0})
    st.dataframe(near, hide_index=True)

# ── 확장 B: 혼잡도 ─────────────────────────────
st.subheader("⑤ 가볼 곳 혼잡도")
place = st.text_input("장소 이름(서울 주요 장소 120곳 중)", "여의도")
city = get_json(f"citydata/1/5/{urllib.parse.quote(place)}")
if "CITYDATA" in city:
    live = city["CITYDATA"]["LIVE_PPLTN_STTS"][0]
    st.metric(f"{live['AREA_NM']} 지금", live["AREA_CONGEST_LVL"], f"{live['AREA_PPLTN_MIN']}~{live['AREA_PPLTN_MAX']}명", delta_color="off")
    fc = pd.DataFrame(live["FCST_PPLTN"])
    fc["예상인구"] = pd.to_numeric(fc["FCST_PPLTN_MAX"])
    st.line_chart(fc, x="FCST_TIME", y="예상인구")
else:
    st.warning(f"장소를 찾지 못했습니다: {city.get('RESULT')}")

# ══ [추가] ⑥ 응급실 사각지대 — service.md "응급실 사각지대 지도" ═══════════════
# [추가] 무엇: 서울을 약 1km 칸으로 나누고, 칸마다 가장 가까운 응급실까지 직선거리를 잰다.
# [추가] 왜 칸인가: 행정동 경계 자료가 아직 없다. 그래서 약국·병의원이 있는 칸(사람이 사는 곳)을 '동네' 대신 쓴다.
# [추가] 화면 숫자 1개: 응급실이 가장 먼 칸과 그 거리(km)
import numpy as np                                     # [추가] 칸 × 응급실 거리를 한 번에 계산


def km_between(lat1, lon1, lat2, lon2):
    """[추가] 두 지점 사이 직선거리(km, 하버사인 공식). 배열을 넣으면 배열로 계산한다."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


@st.cache_data
def er_gap_cells() -> tuple[pd.DataFrame, pd.DataFrame]:
    """[추가] (칸 표, 응급실 표)를 만든다. 칸 표에는 가장 가까운 응급실 이름과 거리(km)가 들어 있다."""
    hosp_all = places("TbHospitalInfo")
    # [추가] 약국·병의원 좌표를 모두 모은다. 요일·시각은 거리 계산과 상관없어서 아무 값(월 0시)이나 넣는다
    pts = pd.concat([tidy_places(places("TbPharmacyOperateInfo"), 1, 0), tidy_places(hosp_all, 1, 0)])
    pts = pts.dropna(subset=["위도", "경도", "구"])
    pts = pts[pts["위도"].between(37.40, 37.72) & pts["경도"].between(126.76, 127.19)]   # [추가] 서울 밖으로 찍힌 잘못된 좌표 제외
    # [추가] 위도·경도를 0.01도(약 1.1km × 0.9km) 단위로 잘라 칸 번호를 만든다
    pts["칸"] = (pts["위도"] / 0.01).round().astype(int).astype(str) + "_" + (pts["경도"] / 0.01).round().astype(int).astype(str)
    cells = pts.groupby("칸").agg(
        위도=("위도", "mean"), 경도=("경도", "mean"),   # [추가] 칸 대표점 = 칸 안 시설의 평균 위치(사람이 몰린 쪽)
        구=("구", lambda s: s.mode().iloc[0]),          # [추가] 칸이 구 경계에 걸치면 시설이 더 많은 구로
        시설수=("이름", "size"),
    ).reset_index()

    # [추가] 응급실 운영 병원(DUTYERYN=1)은 내가 고른 구만이 아니라 서울 전체에서 찾는다. 가장 가까운 응급실이 옆 구에 있을 수 있다
    er_all = tidy_places(hosp_all[hosp_all["DUTYERYN"].astype(str) == "1"], 1, 0).dropna(subset=["위도", "경도"])
    d = km_between(cells["위도"].values[:, None], cells["경도"].values[:, None],
                   er_all["위도"].values[None, :], er_all["경도"].values[None, :])   # [추가] (칸 수 × 응급실 수) 거리표
    cells["가까운응급실"] = er_all["이름"].values[d.argmin(axis=1)]
    cells["거리km"] = d.min(axis=1).round(2)
    return cells, er_all


st.subheader("⑥ 응급실 사각지대 — 응급실이 가장 먼 동네")
cells, er_all = er_gap_cells()

# [추가] 화면 숫자 1개: 서울에서 응급실이 가장 먼 칸
worst = cells.loc[cells["거리km"].idxmax()]
st.metric(f"응급실이 가장 먼 곳: {worst['구']} 일대", f"{worst['거리km']} km",
          f"가장 가까운 응급실: {worst['가까운응급실']}", delta_color="off")

# [추가] 지도: 칸을 거리에 따라 색칠(초록 2km 미만 / 주황 2~3km / 빨강 3km 이상). 파란 점은 응급실
cells["color"] = np.select([cells["거리km"] >= 3, cells["거리km"] >= 2], ["#d62728", "#ff7f0e"], "#2ca02c")
map_df = pd.concat([
    cells[["위도", "경도", "color"]].assign(size=250),
    er_all[["위도", "경도"]].assign(color="#1f77b4", size=120),
]).rename(columns={"위도": "lat", "경도": "lon"})
st.map(map_df, color="color", size="size")

# [추가] 구별 취약도 표: 응급실 수, 평균·최대 거리, 3km 넘는 칸 수. 최대 거리가 먼 구부터
gu_tbl = cells.groupby("구").agg(**{
    "평균거리km": ("거리km", "mean"),
    "최대거리km": ("거리km", "max"),
    "3km밖 칸수": ("거리km", lambda s: int((s >= 3).sum())),
})
gu_tbl["응급실수"] = er_all.groupby("구").size().reindex(gu_tbl.index).fillna(0).astype(int)
# [추가] 대기질 연결: 지금 공기가 나쁜 구는 호흡기 응급이 늘 수 있으니 함께 보여 준다
gu_tbl["지금대기"] = air.set_index("MSRSTN_NM")["CAI_GRD"].reindex(gu_tbl.index)
gu_tbl = gu_tbl.round(2).sort_values("최대거리km", ascending=False)
st.dataframe(gu_tbl)

# [추가] 내가 고른 구 요약 + 경고(응급실이 멀고 공기도 나쁜 경우)
if gu in gu_tbl.index:
    g = gu_tbl.loc[gu]
    st.write(f"**{gu}**: 응급실 {g['응급실수']}곳 · 가장 먼 칸 {g['최대거리km']} km · 3km 넘는 칸 {g['3km밖 칸수']}개")
    if g["최대거리km"] >= 3 and g["지금대기"] in ("나쁨", "매우나쁨"):
        st.error(f"{gu}: 응급실이 먼 칸이 있고 지금 공기도 '{g['지금대기']}'입니다. 호흡기 증상이 있으면 일찍 진료를 받으세요.")

    # [추가] 약국 대안: 내 구에서 응급실이 가장 먼 칸 근처에 지금 문 연 약국(②의 open_now 재사용)
    my_worst = cells[cells["구"] == gu].nlargest(1, "거리km").iloc[0]
    if len(open_now):
        alt = open_now.assign(거리km=km_between(my_worst["위도"], my_worst["경도"], open_now["위도"], open_now["경도"]).round(2))
        st.write(f"{gu}에서 응급실이 가장 먼 칸({my_worst['거리km']} km) 근처의 지금 문 연 약국")
        st.dataframe(alt.nsmallest(3, "거리km")[["이름", "주소", "전화", "거리km"]], hide_index=True)

st.caption("⚠️ 한계: 직선거리라 한강·산·도로 사정은 반영하지 못합니다. 응급실 운영(DUTYERYN=1)이 지금 진료 가능하다는 뜻은 아닙니다. "
           "서울 밖 응급실은 빠져 있어 외곽 칸의 거리가 실제보다 멀게 나옵니다. 응급 상황은 119.")
# ══ [추가 끝] ⑥ 응급실 사각지대 ═══════════════════════════════════════════════
