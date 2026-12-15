"""오늘 산책 추천 — 실행: uv run streamlit run app/health_now_plus.py

서울 주요 공원·한강공원 20곳의 실시간 도시데이터(citydata)를 한꺼번에 불러
'사람이 적고 · 공기가 좋고 · 비가 안 오고 · 따릉이가 있고 · 우리 구에서 가까운' 곳을 점수로 골라 준다.
"""
import json
import os
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

from hc.seoul import load_rows, tidy_places

API_HOST = os.environ.get("API_HOST", "http://openapi.seoul.go.kr:8088")

# 산책 후보: citydata 장소 이름(2026-12-14 응답 확인) → 소재 구
# 낙산공원·청계천·경의선숲길은 지금 ERROR-500이라 뺐고, 서울대공원은 과천시라 뺐다
WALK_PLACES = {
    "여의도한강공원": "영등포구", "양화한강공원": "영등포구", "망원한강공원": "마포구",
    "난지한강공원": "마포구", "월드컵공원": "마포구", "이촌한강공원": "용산구",
    "노들섬": "용산구", "국립중앙박물관·용산가족공원": "용산구", "반포한강공원": "서초구",
    "잠실한강공원": "송파구", "올림픽공원": "송파구", "뚝섬한강공원": "광진구",
    "어린이대공원": "광진구", "광나루한강공원": "강동구", "서울숲공원": "성동구",
    "남산공원": "중구", "덕수궁길·정동길": "중구", "창덕궁·종묘": "종로구",
    "보라매공원": "동작구", "북서울꿈의숲": "강북구",
}

# 점수표 — 화면 아래 '점수 계산법'에 그대로 보여 준다
CONGEST_SCORE = {"여유": 3, "보통": 2, "약간 붐빔": 1, "붐빔": 0}
AIR_SCORE = {"좋음": 2, "보통": 1, "나쁨": -2, "매우나쁨": -4}


def seoul_key() -> str:
    for line in Path(".env").read_text(encoding="utf-8").splitlines():
        if line.startswith("SEOUL_KEY="):
            return line.split("=", 1)[1].strip()
    raise RuntimeError(".env에 SEOUL_KEY가 없습니다")


def get_json(path: str) -> dict:
    """서울 API를 불러 JSON으로 돌려준다. 오류는 XML로 올 때가 있어 견딘다."""
    url = f"{API_HOST}/{seoul_key()}/json/{path}"
    try:
        with urllib.request.urlopen(url, timeout=20) as r:
            text = r.read().decode("utf-8")
        return json.loads(text)
    except (OSError, json.JSONDecodeError) as e:   # 네트워크 끊김·시간 초과·XML 오류
        return {"RESULT": str(e)[:200]}


def one_place(name: str) -> dict:
    """장소 하나의 citydata에서 산책에 필요한 값만 뽑는다. 실패하면 '오류' 칸에 이유를 남긴다."""
    body = get_json(f"citydata/1/5/{urllib.parse.quote(name)}")
    c = body.get("CITYDATA")
    if not c:
        return {"장소": name, "오류": str(body.get("RESULT", body))[:80]}
    live = c["LIVE_PPLTN_STTS"][0]
    w = c["WEATHER_STTS"][0] if c.get("WEATHER_STTS") else {}
    bikes = pd.DataFrame(c.get("SBIKE_STTS") or [])
    if len(bikes):
        bikes["자전거"] = pd.to_numeric(bikes["SBIKE_PARKING_CNT"], errors="coerce").fillna(0).astype(int)
    fc = pd.DataFrame(live.get("FCST_PPLTN") or [])
    return {
        "장소": name,
        "구": WALK_PLACES[name],
        "혼잡": live["AREA_CONGEST_LVL"],
        "인구": f"{live['AREA_PPLTN_MIN']}~{live['AREA_PPLTN_MAX']}명",
        "2시간뒤혼잡": fc["FCST_CONGEST_LVL"].iloc[1] if len(fc) > 1 else None,
        "기온": pd.to_numeric(w.get("TEMP"), errors="coerce"),
        "강수": w.get("PRECPT_TYPE", "없음"),
        "초미세먼지": w.get("PM25_INDEX"),
        "PM2.5": pd.to_numeric(w.get("PM25"), errors="coerce"),
        "일몰": w.get("SUNSET"),
        "따릉이": int(bikes["자전거"].sum()) if len(bikes) else 0,
        # 장소 좌표가 응답에 없어서, 주변 따릉이 대여소 좌표의 평균을 장소 위치로 쓴다
        "위도": bikes["SBIKE_Y"].astype(float).mean() if len(bikes) else np.nan,
        "경도": bikes["SBIKE_X"].astype(float).mean() if len(bikes) else np.nan,
        "_bikes": bikes,
        "_fc": fc,
    }


@st.cache_data(ttl=600)                              # 10분 동안은 20곳을 다시 부르지 않음
def all_places() -> list[dict]:
    with ThreadPoolExecutor(max_workers=8) as ex:    # 20곳을 8개씩 동시에(순서대로면 20배 느림)
        return list(ex.map(one_place, WALK_PLACES))


@st.cache_data
def gu_centers() -> pd.DataFrame:
    """구의 '사람 사는 중심' = 그 구 약국 좌표의 평균(5교시 원본 재사용)."""
    ph = tidy_places(load_rows("TbPharmacyOperateInfo"), 1, 0).dropna(subset=["위도", "경도", "구"])
    ph = ph[ph["위도"].between(37.40, 37.72) & ph["경도"].between(126.76, 127.19)]
    return ph.groupby("구")[["위도", "경도"]].mean()


def km_between(lat1, lon1, lat2, lon2):
    """직선거리(km, 하버사인)."""
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * np.arcsin(np.sqrt(a))


def score(r: pd.Series) -> pd.Series:
    """항목별 점수. 합계가 클수록 지금 산책하기 좋은 곳."""
    s = {
        "혼잡점": CONGEST_SCORE.get(r["혼잡"], 0) * 2,                     # 0~6: 가장 중요
        "예측점": CONGEST_SCORE.get(r["2시간뒤혼잡"], 1),                    # 0~3: 걷는 동안 붐빌지
        "공기점": AIR_SCORE.get(r["초미세먼지"], 0),                         # -4~2
        "날씨점": (-5 if r["강수"] not in ("없음", None) else 0)
                 + (-2 if pd.notna(r["기온"]) and (r["기온"] < 0 or r["기온"] > 31) else 0),
        "따릉이점": 1 if r["따릉이"] > 0 else 0,
        "거리점": -round(r["거리km"] * 0.3, 1) if pd.notna(r["거리km"]) else -3,   # 1km마다 -0.3
    }
    s["합계"] = round(sum(s.values()), 1)
    return pd.Series(s)


# ── 화면 ──────────────────────────────────────────
st.set_page_config(page_title="오늘 산책 추천", page_icon="🚶")
st.title("🚶 오늘 산책 추천")

now = datetime.now()
centers = gu_centers()
gu = st.sidebar.selectbox("어디서 출발하나요?", list(centers.index),
                          index=list(centers.index).index("영등포구") if "영등포구" in centers.index else 0)
max_km = st.sidebar.slider("최대 거리(km)", 2, 25, 10)
st.caption(f"기준: {now:%Y-%m-%d %H:%M} · 출처: 서울 열린데이터광장 실시간 도시데이터(citydata) · 약국 운영정보(구 중심점)")

raw = all_places()
failed = [p for p in raw if "오류" in p]
ok = [p for p in raw if "오류" not in p]
if not ok:
    st.error("지금 도시데이터를 하나도 받지 못했습니다. 잠시 뒤 다시 열어 주세요.")
    st.stop()

df = pd.DataFrame([{k: v for k, v in p.items() if not k.startswith("_")} for p in ok])
home = centers.loc[gu]
df["거리km"] = km_between(home["위도"], home["경도"], df["위도"], df["경도"]).round(1)
df = df.join(df.apply(score, axis=1))
near = df[df["거리km"].isna() | (df["거리km"] <= max_km)].sort_values("합계", ascending=False)

if near.empty:
    st.warning(f"{gu}에서 {max_km}km 안에 후보가 없습니다. 왼쪽에서 최대 거리를 늘려 보세요.")
    st.stop()

# ① 화면 숫자 1개: 지금 1순위
best = near.iloc[0]
bad_weather = best["강수"] not in ("없음", None) or best["초미세먼지"] in ("나쁨", "매우나쁨")
c1, c2, c3 = st.columns(3)
c1.metric("지금 추천", best["장소"], f"{gu}에서 {best['거리km']} km", delta_color="off")
c2.metric("혼잡도", best["혼잡"], f"2시간 뒤 {best['2시간뒤혼잡']}", delta_color="off")
c3.metric("기온 · 초미세먼지", f"{best['기온']}℃", f"PM2.5 {best['초미세먼지']}", delta_color="off")

if bad_weather:
    st.error(f"오늘은 실내 운동을 권합니다 — 1순위인 {best['장소']}도 강수 '{best['강수']}' · 초미세먼지 '{best['초미세먼지']}'입니다.")
else:
    st.success(f"**{best['장소']}**: 지금 {best['혼잡']}({best['인구']}) · {best['기온']}℃ · 초미세먼지 {best['초미세먼지']} · "
               f"주변 따릉이 {best['따릉이']}대. 걷기 좋은 때예요!")
if best["일몰"] and now.strftime("%H:%M") > best["일몰"]:
    st.info(f"해가 졌어요(일몰 {best['일몰']}). 조명이 있는 길로 다니고 밝은 옷을 입으세요.")

# ② 지도: 후보 장소(점수 높을수록 초록) + 출발 구 중심(파랑)
st.subheader("① 후보 지도")
mp = near.dropna(subset=["위도", "경도"]).copy()
mp["color"] = np.select([mp["합계"] >= mp["합계"].quantile(0.67), mp["합계"] >= mp["합계"].quantile(0.33)],
                        ["#2ca02c", "#ff7f0e"], "#d62728")
map_df = pd.concat([mp[["위도", "경도", "color"]].assign(size=300),
                    pd.DataFrame({"위도": [home["위도"]], "경도": [home["경도"]], "color": ["#1f77b4"], "size": [200]})])
st.map(map_df.rename(columns={"위도": "lat", "경도": "lon"}), color="color", size="size")
st.caption("초록 = 점수 상위 · 주황 = 중간 · 빨강 = 하위 · 파랑 = 출발 구 중심")

# ③ 순위표
st.subheader("② 지금 산책 순위")
st.dataframe(near[["장소", "구", "합계", "혼잡", "2시간뒤혼잡", "기온", "강수", "초미세먼지", "따릉이", "거리km"]],
             hide_index=True)

# ④ 고른 장소 자세히: 12시간 혼잡 예측 + 근처 따릉이
st.subheader("③ 장소 자세히")
pick = st.selectbox("어느 곳?", near["장소"])
detail = next(p for p in ok if p["장소"] == pick)
fc = detail["_fc"]
if len(fc):
    t = pd.to_datetime(fc["FCST_TIME"])
    fc = fc.assign(예상인구=pd.to_numeric(fc["FCST_PPLTN_MAX"], errors="coerce"), 시각=t.dt.strftime("%H시"))
    st.line_chart(fc, x="시각", y="예상인구")
    daytime = fc[t.dt.hour.between(6, 21)]                # 한밤중은 산책 추천에서 뺀다
    if len(daytime):
        quiet = daytime.nsmallest(1, "예상인구").iloc[0]
        st.write(f"앞으로 12시간 중(6~21시) 가장 한산한 때: **{quiet['시각']}**"
                 f"({quiet['FCST_CONGEST_LVL']}, 최대 {int(quiet['예상인구'])}명)")
bikes = detail["_bikes"]
if len(bikes):
    st.dataframe(bikes[["SBIKE_SPOT_NM", "자전거", "SBIKE_RACK_CNT"]]
                 .rename(columns={"SBIKE_SPOT_NM": "따릉이 대여소", "SBIKE_RACK_CNT": "거치대"}), hide_index=True)

with st.expander("점수 계산법"):
    st.markdown(
        f"- 혼잡 지금 `{CONGEST_SCORE}` × 2 · 2시간 뒤 같은 표 × 1\n"
        f"- 초미세먼지 `{AIR_SCORE}`\n"
        "- 비·눈이 오면 -5 · 기온 0℃ 미만이나 31℃ 초과면 -2\n"
        "- 주변 따릉이가 1대라도 있으면 +1\n"
        "- 출발 구 중심에서 1km마다 -0.3"
    )
    st.dataframe(near[["장소", "혼잡점", "예측점", "공기점", "날씨점", "따릉이점", "거리점", "합계"]], hide_index=True)

if failed:
    st.caption("응답이 없어 뺀 곳: " + ", ".join(p["장소"] for p in failed))
st.caption("⚠️ 한계: 거리는 직선거리이고, 장소 위치는 주변 따릉이 대여소 좌표의 평균이라 실제 입구와 다를 수 있습니다. "
           "혼잡도는 휴대전화 신호로 추정한 값이고, 점수 가중치는 임의로 정한 것입니다. 몸이 불편하면 산책보다 진료가 먼저입니다.")
