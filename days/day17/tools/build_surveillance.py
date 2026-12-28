"""build_surveillance.py — 주간 ILI 이상탐지 감시 대시보드(HTML 한 파일)를 만든다 (Day17)

실행: uv run python days/day17/tools/build_surveillance.py
읽는 것: data/processed/day17_ili_weekly.csv (2017-18 ~ 2026-27절기 주간 ILI)
쓰는 것: reports/day17/ili_surveillance.html (인터넷 없이 열리는 한 파일)
         reports/day17/method_backtest.csv  (방법별 백테스트 표)

알고리즘은 src/hc/surveillance.py 에 있다. 이 파일은 결과를 JSON으로 묶어 템플릿에 넣기만 한다.
"""
import json
import math
from pathlib import Path

from hc.surveillance import (EARLY_GUARD, HIGH_MULT, evaluate, load_weekly, run_all,
                             season_onsets, season_thresholds)

SRC = Path("data/processed/day17_ili_weekly.csv")
TEMPLATE = Path(__file__).with_name("surveillance_template.html")
OUT = Path("reports/day17/ili_surveillance.html")
OUT_CSV = Path("reports/day17/method_backtest.csv")

METHODS = {  # 표시 이름: (경보 열, 설명)
    "유행기준선": ("above", "과거 3절기 비유행기 평균+2SD · 공식값 우선"),
    "EARS C1": ("ears_c1_flag", "직전 7주 기준선, z>3"),
    "EARS C2": ("ears_c2_flag", "2주 띄운 7주 기준선, z>3"),
    "EARS C3": ("ears_c3_flag", "최근 3주 C2 초과분 합>2"),
    "CUSUM": ("cusum_flag", "8주 이동 기준선, k=0.5, h=3"),
    "STL 잔차": ("stl_flag", "계절·추세 제거 잔차 강건 z>3 (사후)"),
    "종합 조기신호": ("early_flag", f"(C2 또는 CUSUM) 그리고 ILI≥{EARLY_GUARD}×기준선"),
}


def clean(v):
    if isinstance(v, float) and math.isnan(v):
        return None
    return v


def main():
    df = load_weekly(SRC)
    thr = season_thresholds(df)
    t = run_all(df, thr)
    ev = evaluate(t, {k: v[0] for k, v in METHODS.items()})
    OUT_CSV.parent.mkdir(parents=True, exist_ok=True)
    ev.to_csv(OUT_CSV, encoding="utf-8-sig")
    onsets = season_onsets(t)

    weeks = [[r.date.strftime("%Y-%m-%d"), r.ili, r.threshold, int(r.alert_level),
              int(r.ears_c1_flag), int(r.ears_c2_flag), int(r.ears_c3_flag),
              int(r.cusum_flag), int(r.stl_flag), int(r.early_flag),
              clean(round(r.ears_c2, 2)), round(r.cusum, 2), round(r.stl_z, 2),
              int(r.season), int(r.season_week)]
             for r in t.itertuples()]
    data = {
        "source": "질병관리청 감염병포털 인플루엔자 의사환자분율(ILI) 주간, 외래 1,000명당",
        "file": str(SRC).replace("\\", "/"),
        "lastDate": weeks[-1][0],
        "guard": EARLY_GUARD, "highMult": HIGH_MULT,
        "cols": ["date", "ili", "thr", "level", "c1", "c2", "c3", "cusum", "stl", "early",
                 "c2z", "cusumS", "stlz", "season", "sw"],
        "weeks": weeks,
        "seasons": [{"season": int(s), "label": f"{s}-{s + 1}", "threshold": r.threshold,
                     "estimate": r.estimate, "source": r.source,
                     "onset": clean(float(onsets.get(s, float("nan"))))}
                    for s, r in thr.iterrows()],
        "methods": [{"name": k, "col": v[0], "desc": v[1],
                     **{c: clean(float(ev.loc[k, c])) for c in ev.columns}}
                    for k, v in METHODS.items()],
    }
    html = TEMPLATE.read_text(encoding="utf-8").replace(
        "/*__DATA__*/null", json.dumps(data, ensure_ascii=False))
    OUT.write_text(html, encoding="utf-8")
    print(f"썼다: {OUT} ({len(weeks)}주) · {OUT_CSV}")
    print(ev.to_string())


if __name__ == "__main__":
    main()
