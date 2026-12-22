"""Day17 주간 예측 카드 — 감염병포털 ILI 절기 파일 하나로 다음 4주 예측 + 백테스트 MAE.

쓰는 법(과정 폴더에서):
    uv run python scripts/day17_forecast.py --file data/raw/kdca/20261222/ili_10seasons.csv
    uv run python scripts/day17_forecast.py --file 파일 --cutoff 2025-11-02   # 과거 시점으로 돌아가 예측
"""
import argparse                                   # 명령줄 옵션(--file, --cutoff) 읽기
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from statsmodels.tsa.statespace.sarimax import SARIMAX

warnings.filterwarnings("ignore")                 # SARIMAX 수렴 알림 숨기기


def load_series(path):
    """포털 ILI 절기 파일(CP949·머리글 없음) → 주 시작일(일요일) 색인 주간 시리즈. 2교시 단계 그대로."""
    raw = pd.read_csv(path, header=None, encoding="cp949", usecols=range(54))
    raw.columns = ["절기"] + list(range(36, 54)) + list(range(1, 36))
    d = raw.melt(id_vars=["절기"], var_name="주", value_name="ili")
    d["ili"] = pd.to_numeric(d["ili"], errors="coerce")          # '집계 중'·빈칸 → NaN
    d = d.dropna(subset=["ili"])
    d["주"] = d["주"].astype(int)
    y1 = d["절기"].str.extract(r"(\d{4})-")[0].astype(int)
    year = y1.where(d["주"] >= 36, y1 + 1)                          # 1~35주는 다음 해
    jan1 = pd.to_datetime(year.astype(str) + "-01-01")
    d["시작일"] = (jan1 - pd.to_timedelta((jan1.dt.day_of_week + 1) % 7, unit="D")
                   + pd.to_timedelta((d["주"] - 1) * 7, unit="D"))
    s = d.sort_values("시작일").set_index("시작일")["ili"]
    gaps = s.index.to_series().diff().dropna().dt.days
    if not (gaps == 7).all():                                      # 한 주라도 빠지면 멈춤
        raise ValueError(f"끊긴 주가 있음: 간격 {sorted(set(gaps))}일")
    return s


def forecast(s, cutoff, h=4):
    """cutoff 주까지의 자료만으로 다음 h주를 직전값·SARIMAX로 예측(6교시 predict와 같은 약속)."""
    hist = s[s.index <= cutoff]                                    # ★ 그날까지만 — 누수 테스트가 지키는 줄
    targets = [hist.index[-1] + pd.Timedelta(weeks=k) for k in range(1, h + 1)]
    fit = SARIMAX(np.log1p(hist.values), order=(2, 1, 0)).fit(disp=False)
    return pd.DataFrame({
        "대상주": targets,
        "몇주앞": range(1, h + 1),
        "직전값": hist.iloc[-1],
        "SARIMAX": np.expm1(fit.forecast(h)).round(1),
    })


def backtest_mae(s, start, end):
    """start~end 사이 매주를 시점으로 예측해 몇 주 앞별 MAE를 낸다(6교시 백테스트와 같은 방법)."""
    rows = []
    for o in s[start:end].index:
        p = forecast(s, o)
        p["실제"] = s.reindex(p["대상주"]).values
        rows.append(p.dropna(subset=["실제"]))
    bt = pd.concat(rows)
    mae = pd.DataFrame({m: (bt[m] - bt["실제"]).abs().groupby(bt["몇주앞"]).mean() for m in ["직전값", "SARIMAX"]})
    return mae.round(1)


def main():
    ap = argparse.ArgumentParser(description="ILI 다음 4주 예측 카드")
    ap.add_argument("--file", required=True, help="포털에서 받은 ILI 절기 CSV")
    ap.add_argument("--cutoff", default=None, help="이 날짜(주 시작 일요일)까지만 안다고 가정. 없으면 가장 최근 주")
    ap.add_argument("--out", default="reports/tables/day17_forecast_card.csv")
    a = ap.parse_args()

    s = load_series(a.file)
    cutoff = pd.Timestamp(a.cutoff) if a.cutoff else s.index[-1]
    seen = s[s.index <= cutoff]
    # 채점: cutoff 전 118주 ~ 4주 전(6교시와 같은 116시점) — 이것도 cutoff 뒤 자료는 쓰지 않는다
    start = seen.index[-1] - pd.Timedelta(weeks=118)
    mae = backtest_mae(seen, start, seen.index[-4])
    card = forecast(s, cutoff)
    card["직전값_MAE"] = card["몇주앞"].map(mae["직전값"])
    card["SARIMAX_MAE"] = card["몇주앞"].map(mae["SARIMAX"])
    card.insert(0, "기준주", seen.index[-1].date())
    card["대상주"] = pd.to_datetime(card["대상주"]).dt.date
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    card.to_csv(a.out, index=False, encoding="utf-8-sig")
    print(f"자료 {len(s)}주 · 기준 주 {seen.index[-1].date()} · 그 주 값 {seen.iloc[-1]}")
    print(card.drop(columns="기준주").to_string(index=False))
    print("저장:", a.out)


if __name__ == "__main__":
    main()