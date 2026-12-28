"""forecast_ili.py — 주간 ILI 1~4주 예측(SARIMAX · LightGBM · 앙상블)과 롤링 검증

실행:  uv run python scripts/forecast_ili.py            # 시트 읽기 → 학습·검증 → 시트 쓰기
       uv run python scripts/forecast_ili.py --dry-run  # 시트에 쓰지 않고 exports/forecast/ CSV만

역할 분담: Apps Script에서는 statsmodels·LightGBM을 돌릴 수 없으므로 이 스크립트가 학습·예측·검증을
하고 결과를 appsscripts_test 스프레드시트의 D17_* 시트에 쓴다. 웹앱은 그 시트를 읽어 보여 주기만 한다.

입력: 시트 flu_ili10(질병관리청 감염병포털 ILI 10개 절기, 웹앱 자동화가 갱신). 인증 키가 없으면
      data/processed/day17_ili_weekly.csv(같은 원자료)로 대신한다.
      검출률·ARI·SARI·NEDIS 등 선행 신호는 주별 장기 자료가 없어 쓰지 않는다(임의 값 금지).

인증: 서비스 계정 JSON 키. 경로는 환경변수 GOOGLE_APPLICATION_CREDENTIALS 또는
      ~/.config/gspread/service_account.json. 시트를 서비스 계정 이메일에 '편집자'로 공유해야 한다.
      키 파일은 저장소 밖에 두고 커밋하지 않는다.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import warnings
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from hc.surveillance import season_thresholds  # noqa: E402  (유행기/비유행기 구분에 같은 기준선을 쓴다)

SHEET_ID = os.environ.get("HC_SHEET_ID", "1BdDc54Kplm3M3XCytWwzTxFxjdwbRhToXf9gBHpWqoo")
INPUT_SHEET = "flu_ili10"
LOCAL_CSV = ROOT / "data" / "processed" / "day17_ili_weekly.csv"
OUT_DIR = ROOT / "exports" / "forecast"
KST = timezone(timedelta(hours=9))

SEED = 42
HORIZONS = (1, 2, 3, 4)
QUANTILES = (0.1, 0.5, 0.9)          # 중앙값 + 80% 예측구간
ALPHA = 0.2
COVID_SEASONS = (2020, 2021)         # 2020-21·2021-22 절기 = 코로나19 방역기 → 더미 변수
VALID_FROM_SEASON = 2022             # 롤링 검증은 2022-23 절기 첫 주부터
TUNE_SEASON = 2022                   # 2022-23 = SARIMAX 차수·K 선택과 앙상블 가중치 산정에만 쓰는 구간
PERIOD_PERWEEK = 365.25 / 7          # 푸리에 주기(주)

SHEETS = {"pred": "D17_예측", "val": "D17_예측검증", "hist": "D17_예측이력", "info": "D17_예측정보"}
MODELS = ("SARIMAX", "LightGBM", "앙상블")
BASELINES = ("단순기준", "계절단순기준")


# ───────────────────────────── 입력 ─────────────────────────────
def kdca_week_start(year: int, week: int) -> date:
    """질병관리청 주차의 시작일(일요일). 1주 = 1월 1일이 들어 있는 일~토 주.

    이 규칙이면 2022년만 53주(2022-12-25~31)가 생기고, 2026년 37주 = 2026-09-06(K-SenS 37주호와 같음)이다.
    """
    jan1 = date(year, 1, 1)
    first = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)   # 1월 1일 이전(포함) 일요일
    return first + timedelta(weeks=week - 1)


def season_of(label: str) -> int:
    return int(str(label).strip()[:4])


def long_from_wide(header: list[str], rows: list[list]) -> pd.DataFrame:
    """flu_ili10 시트(주 × 절기 표)를 (season, week, date, ili) 긴 표로."""
    out = []
    for r in rows:
        wk = int(str(r[0]).replace("주", "").strip())
        for lab, v in zip(header[1:], r[1:]):
            if v in ("", None) or str(v).strip() in ("", "집계 중"):
                continue
            s = season_of(lab)
            year = s if wk >= 36 else s + 1
            out.append({"season": s, "week": wk, "date": pd.Timestamp(kdca_week_start(year, wk)), "ili": float(v)})
    return pd.DataFrame(out)


def load_sheet(gc) -> pd.DataFrame:
    ws = gc.open_by_key(SHEET_ID).worksheet(INPUT_SHEET)
    values = ws.get_all_values()
    return long_from_wide(values[0], values[1:])


def load_csv(path: Path = LOCAL_CSV) -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["시작일"])
    df["season"] = df["절기"].str.extract(r"(\d{4})-\d{4}")[0].astype(int)
    df = df.rename(columns={"주": "week", "시작일": "date"})[["season", "week", "date", "ili"]]
    # 시작일이 주차 규칙과 맞는지 확인(맞지 않으면 날짜 처리가 틀린 것)
    calc = [pd.Timestamp(kdca_week_start(s if w >= 36 else s + 1, w)) for s, w in zip(df.season, df.week)]
    bad = (pd.Series(calc, index=df.index) != df["date"]).sum()
    if bad:
        raise ValueError(f"시작일과 주차 규칙이 {bad}건 어긋남")
    return df


def prepare(df: pd.DataFrame) -> pd.DataFrame:
    """날짜순 정렬 → 빈 주는 결측(NaN)으로 채운 규칙적 주간 시계열. 끝의 '집계 중'은 잘라 낸다."""
    df = df.dropna(subset=["ili"]).sort_values("date").drop_duplicates("date")
    full = pd.date_range(df["date"].min(), df["date"].max(), freq="7D")
    s = df.set_index("date").reindex(full)
    s.index.name = "date"
    # 결측 주의 절기·주 복원
    for d in s.index[s["season"].isna()]:
        dd = d.date()
        for y in (dd.year, dd.year + 1):
            w = (dd - kdca_week_start(y, 1)).days // 7 + 1
            if 1 <= w <= 53 and kdca_week_start(y, w) == dd:
                wk, yr = w, y
        s.loc[d, "week"] = wk
        s.loc[d, "season"] = yr if wk >= 36 else yr - 1
    s["season"] = s["season"].astype(int)
    s["week"] = s["week"].astype(int)
    s["covid"] = s["season"].isin(COVID_SEASONS).astype(float)
    s["y"] = np.log1p(s["ili"])
    return s.reset_index()


# ───────────────────────────── 특성(누수 없음) ─────────────────────────────
def fourier(dates: pd.Series | pd.DatetimeIndex, K: int) -> np.ndarray:
    t = (pd.DatetimeIndex(dates) - pd.Timestamp("2000-01-02")).days.to_numpy() / 7.0
    cols = []
    for k in range(1, K + 1):
        cols += [np.sin(2 * np.pi * k * t / PERIOD_PERWEEK), np.cos(2 * np.pi * k * t / PERIOD_PERWEEK)]
    return np.column_stack(cols) if cols else np.empty((len(t), 0))


LGB_FEATURES = ["lag0", "lag1", "lag2", "lag3", "d1", "tsin", "tcos", "covid"]


def make_features(y: np.ndarray, dates: pd.DatetimeIndex, covid: np.ndarray, i: int, h: int) -> list[float]:
    """예측 시점 i에서 h주 뒤를 예측하는 특성. y[:i+1]만 쓴다(i 이후 값은 절대 읽지 않는다).

    tsin/tcos는 대상 주(i+h)의 달력 위치다. 달력은 미리 알 수 있는 값이라 누수가 아니다.
    """
    lags = [y[i - k] if i - k >= 0 else np.nan for k in range(4)]
    d1 = lags[0] - lags[1]
    tgt = dates[i] + pd.Timedelta(weeks=h)
    ang = 2 * np.pi * tgt.day_of_year / 365.25
    return lags + [d1, np.sin(ang), np.cos(ang), float(covid[i])]


def training_rows(y, dates, covid, origin: int, h: int):
    """시점 origin에서 쓸 학습 표: 대상(j+h)이 origin 이하인 행만 → 미래 값 사용 없음."""
    X, t, idx = [], [], []
    for j in range(3, origin - h + 1):
        if np.isnan(y[j]) or np.isnan(y[j + h]):
            continue
        f = make_features(y, dates, covid, j, h)
        if any(np.isnan(f[:5])):
            continue
        X.append(f); t.append(y[j + h] - y[j]); idx.append(j)
    return np.asarray(X), np.asarray(t), np.asarray(idx)


# ───────────────────────────── 모델 ─────────────────────────────
@dataclass(frozen=True)
class SarimaxSpec:
    p: int
    d: int
    q: int
    K: int

    def label(self) -> str:
        return f"ARIMA({self.p},{self.d},{self.q}) + 푸리에 K={self.K}"


def sarimax_fit(y: np.ndarray, dates, covid, spec: SarimaxSpec, start=None):
    from statsmodels.tsa.statespace.sarimax import SARIMAX
    exog = np.column_stack([fourier(dates, spec.K), covid])
    mod = SARIMAX(y, exog=exog, order=(spec.p, spec.d, spec.q), trend="c" if spec.d == 0 else "n",
                  enforce_stationarity=True, enforce_invertibility=True)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        try:
            res = mod.fit(disp=False, maxiter=200, start_params=start)
        except Exception:
            res = mod.fit(disp=False, maxiter=200)
    return res


def sarimax_forecast(res, last_date: pd.Timestamp, spec: SarimaxSpec, H: int = 4):
    fut = pd.DatetimeIndex([last_date + pd.Timedelta(weeks=h) for h in range(1, H + 1)])
    exog = np.column_stack([fourier(fut, spec.K), np.zeros(H)])   # 예측 기간은 방역기가 아니다
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        fc = res.get_forecast(steps=H, exog=exog)
        m = np.asarray(fc.predicted_mean)
        ci = np.asarray(fc.conf_int(alpha=ALPHA))
    return np.expm1(ci[:, 0]), np.expm1(m), np.expm1(ci[:, 1])   # 로그 정규 → 중앙값과 80% 구간


LGB_PARAMS = dict(objective="quantile", learning_rate=0.05, num_leaves=7, max_depth=3, min_data_in_leaf=15,
                  bagging_fraction=0.8, bagging_freq=1, feature_fraction=0.9, lambda_l2=1.0,
                  seed=SEED, deterministic=True, force_col_wise=True, num_threads=1, verbose=-1)
LGB_MAX_TREES = 300
LGB_ES_ROUNDS = 30
LGB_INNER_VALID = 26                 # 시간 순서상 마지막 26행으로 조기 종료


def lgb_fit_predict(X, t, x_new, alpha: float) -> tuple[float, int]:
    """조기 종료로 트리 수를 정한 뒤(시간순 마지막 행이 검증), 그 트리 수로 전체 학습 표에 다시 학습."""
    import lightgbm as lgb
    n_val = LGB_INNER_VALID if len(X) > LGB_INNER_VALID * 4 else max(len(X) // 5, 1)
    p = dict(LGB_PARAMS, alpha=alpha)
    dtr = lgb.Dataset(X[:-n_val], t[:-n_val], free_raw_data=False)
    dva = lgb.Dataset(X[-n_val:], t[-n_val:], reference=dtr)
    m = lgb.train(p, dtr, num_boost_round=LGB_MAX_TREES, valid_sets=[dva],
                  callbacks=[lgb.early_stopping(LGB_ES_ROUNDS, verbose=False)])
    best = max(int(m.best_iteration or LGB_MAX_TREES), 10)
    m2 = lgb.train(p, lgb.Dataset(X, t), num_boost_round=best)
    return float(m2.predict(np.asarray([x_new]))[0]), best


def lgb_forecast(y, dates, covid, origin: int):
    """h별로 따로 학습한 직접 예측. 반환: {h: (하한, 중앙, 상한)}, 사용 트리 수."""
    out, trees = {}, []
    for h in HORIZONS:
        X, t, _ = training_rows(y, dates, covid, origin, h)
        x_new = make_features(y, dates, covid, origin, h)
        qs = []
        for a in QUANTILES:
            v, best = lgb_fit_predict(X, t, x_new, a)
            qs.append(v); trees.append(best)
        qs = np.sort(qs)                                    # 분위 교차 방지
        out[h] = tuple(np.expm1(y[origin] + np.asarray(qs)))
    return out, trees


def baseline_forecast(y, dates, origin: int, kind: str):
    """단순기준 = 이번 주 값 유지, 계절단순기준 = 작년 같은 주(대상 주 −52주).
    구간은 학습 기간의 같은 방식 로그 오차 분위수(10%·90%)로 만든다(WIS·적중률 비교용)."""
    out = {}
    for h in HORIZONS:
        if kind == "단순기준":
            ref = lambda j: j                                       # noqa: E731
        else:
            ref = lambda j: j + h - 52                              # noqa: E731
        r = ref(origin)
        if r < 0 or np.isnan(y[r]):
            out[h] = (np.nan, np.nan, np.nan); continue
        errs = [y[j + h] - y[ref(j)] for j in range(0, origin - h + 1)
                if ref(j) >= 0 and not np.isnan(y[j + h]) and not np.isnan(y[ref(j)])]
        lo, hi = (np.quantile(errs, [0.1, 0.9]) if len(errs) >= 20 else (0.0, 0.0))
        out[h] = (np.expm1(y[r] + lo), np.expm1(y[r]), np.expm1(y[r] + hi))
    return out


# ───────────────────────────── 지표 ─────────────────────────────
def wis(y: float, lo: float, med: float, hi: float, alpha: float = ALPHA) -> float:
    """구간 1개(80%) + 중앙값의 가중 구간 점수(Bracher et al. 2021). 낮을수록 좋다."""
    is_ = (hi - lo) + 2 / alpha * max(lo - y, 0) + 2 / alpha * max(y - hi, 0)
    return (0.5 * abs(y - med) + alpha / 2 * is_) / 1.5


def summarize(bt: pd.DataFrame) -> pd.DataFrame:
    rows = []
    naive = bt[bt.model == "단순기준"].set_index(["origin", "h"])["pred"]
    snaive = bt[bt.model == "계절단순기준"].set_index(["origin", "h"])["pred"]
    for (period, model, h), g in bt.groupby(["period", "model", "h"]):
        g = g.dropna(subset=["pred", "actual"])
        if g.empty:
            continue
        ae = (g.pred - g.actual).abs()
        nk = g.set_index(["origin", "h"]).index
        nae = (naive.reindex(nk).to_numpy() - g.actual.to_numpy())
        sae = (snaive.reindex(nk).to_numpy() - g.actual.to_numpy())
        rows.append({
            "모델": model, "h": h, "검증기간": period, "예측수": len(g),
            "MAE": ae.mean(),
            "WIS": np.mean([wis(a, l, m, u) for a, l, m, u in zip(g.actual, g.lo, g.pred, g.hi)]),
            "구간적중률": ((g.actual >= g.lo) & (g.actual <= g.hi)).mean() * 100,
            "유행기MAE": ae[g.epi].mean() if g.epi.any() else np.nan,
            "비유행기MAE": ae[~g.epi].mean() if (~g.epi).any() else np.nan,
            "유행기주수": int(g.epi.sum()),
            "기준모델MAE": np.nanmean(np.abs(nae)),
            "계절기준MAE": np.nanmean(np.abs(sae)),
        })
    return pd.DataFrame(rows)


# ───────────────────────────── 롤링 검증 ─────────────────────────────
def sarimax_candidates(s: pd.DataFrame, cutoff: int, top_per_d: int = 2):
    """검증 시작 전 자료로 AIC를 계산해 후보를 줄인다. d가 다르면 AIC를 직접 비교할 수 없어 d별로 고른다."""
    y, dates, covid = s.y.to_numpy()[:cutoff], s.date.iloc[:cutoff], s.covid.to_numpy()[:cutoff]
    grid = []
    for d in (0, 1):
        for p in (0, 1, 2, 3):
            for q in (0, 1, 2):
                if p == 0 and q == 0:
                    continue
                for K in (1, 2, 3, 4):
                    spec = SarimaxSpec(p, d, q, K)
                    try:
                        res = sarimax_fit(y, dates, covid, spec)
                        grid.append({"spec": spec, "aic": float(res.aic)})
                    except Exception:
                        pass
    g = pd.DataFrame(grid)
    g["d"] = [x.d for x in g.spec]
    picked = [x for _, sub in g.sort_values("aic").groupby("d") for x in sub.spec.head(top_per_d)]
    return picked, g


def rolling(s: pd.DataFrame, log=print):
    y, dates, covid = s.y.to_numpy(), pd.DatetimeIndex(s.date), s.covid.to_numpy()
    last_obs = int(np.where(~np.isnan(y))[0].max())
    first = int(s.index[(s.season == VALID_FROM_SEASON)].min())          # 2022-23 첫 주
    origins = [i for i in range(first - 1, last_obs) if not np.isnan(y[i])]
    tune_end = int(s.index[s.season == TUNE_SEASON].max())               # 2022-23 마지막 주(이 주까지가 대상이면 선택 구간)
    thr = season_thresholds(s.dropna(subset=["ili"])[["season", "ili"]])["threshold"]

    t0 = time.time()
    cands, aic_tbl = sarimax_candidates(s, first)
    log(f"SARIMAX AIC 후보 {len(aic_tbl)}개 → 롤링 비교 {len(cands)}개: " + ", ".join(c.label() for c in cands)
        + f" ({time.time() - t0:.0f}초)")

    rec = []

    def add(model, i, fc):
        for h in HORIZONS:
            j = i + h
            if j > last_obs or np.isnan(y[j]):
                continue
            lo, med, hi = fc[h]
            season = int(s.season.iloc[j])
            rec.append({"model": model, "origin": i, "h": h, "target": j, "pred": med, "lo": lo, "hi": hi,
                        "actual": float(s.ili.iloc[j]), "epi": float(s.ili.iloc[j]) >= float(thr.get(season, np.inf)),
                        "period": "선택(2022-23)" if j <= tune_end else "평가(2023-24~)"})

    # 1) SARIMAX 후보: 선택 구간(대상 ≤ 2022-23 끝)에서만 비교
    t0 = time.time()
    tune_origins = [i for i in origins if i + 1 <= tune_end]
    cand_err = {}
    for c in cands:
        errs, start = [], None
        for i in tune_origins:
            res = sarimax_fit(y[:i + 1], dates[:i + 1], covid[:i + 1], c, start)
            start = res.params
            lo, med, hi = sarimax_forecast(res, dates[i], c)
            errs += [abs(med[h - 1] - s.ili.iloc[i + h]) for h in HORIZONS
                     if i + h <= tune_end and not np.isnan(y[i + h])]
        cand_err[c] = float(np.mean(errs))
    best = min(cand_err, key=cand_err.get)
    log("SARIMAX 선택 구간 MAE: " + ", ".join(f"{c.label()}={v:.2f}" for c, v in cand_err.items())
        + f" → 선택 {best.label()} ({time.time() - t0:.0f}초)")

    # 2) 선택된 SARIMAX · LightGBM · 기준 모델로 전체 롤링
    t0 = time.time()
    start, trees = None, []
    for n, i in enumerate(origins):
        res = sarimax_fit(y[:i + 1], dates[:i + 1], covid[:i + 1], best, start)
        start = res.params
        lo, med, hi = sarimax_forecast(res, dates[i], best)
        add("SARIMAX", i, {h: (lo[h - 1], med[h - 1], hi[h - 1]) for h in HORIZONS})
        fc, tr = lgb_forecast(y, dates, covid, i)
        trees += tr
        add("LightGBM", i, fc)
        for b in BASELINES:
            add(b, i, baseline_forecast(y, dates, i, b))
        if n % 40 == 0:
            log(f"  롤링 {n + 1}/{len(origins)} ({time.time() - t0:.0f}초)")
    bt = pd.DataFrame(rec)

    # 3) 앙상블: 가중치는 선택 구간(2022-23) MAE의 역수 → 평가 구간에는 미래 정보가 들어가지 않는다
    w_tune = ens_weights(bt[bt.period == "선택(2022-23)"])
    bt = pd.concat([bt, ensemble_rows(bt, w_tune)], ignore_index=True)
    log(f"롤링 검증 {len(origins)}개 시점 완료 ({time.time() - t0:.0f}초)")
    return bt, best, cand_err, aic_tbl, w_tune, trees, thr


def ens_weights(bt: pd.DataFrame) -> dict:
    w = {}
    for h in HORIZONS:
        mae = {m: (bt[(bt.model == m) & (bt.h == h)].pred - bt[(bt.model == m) & (bt.h == h)].actual).abs().mean()
               for m in ("SARIMAX", "LightGBM")}
        inv = {m: 1 / v for m, v in mae.items()}
        tot = sum(inv.values())
        w[h] = {m: inv[m] / tot for m in inv}
    return w


def ensemble_rows(bt: pd.DataFrame, w: dict) -> pd.DataFrame:
    a = bt[bt.model == "SARIMAX"].set_index(["origin", "h"])
    b = bt[bt.model == "LightGBM"].set_index(["origin", "h"])
    j = a.join(b[["pred", "lo", "hi"]], rsuffix="_l", how="inner")
    ws = np.array([w[h]["SARIMAX"] for h in j.index.get_level_values("h")])
    out = j.copy()
    for c in ("pred", "lo", "hi"):
        out[c] = ws * j[c] + (1 - ws) * j[c + "_l"]          # 분위수끼리 같은 가중치로 평균(Vincentization)
    out["model"] = "앙상블"
    return out.reset_index()[bt.columns]


# ───────────────────────────── 운영 예측 ─────────────────────────────
def final_forecast(s: pd.DataFrame, spec: SarimaxSpec, w_all: dict):
    y, dates, covid = s.y.to_numpy(), pd.DatetimeIndex(s.date), s.covid.to_numpy()
    i = int(np.where(~np.isnan(y))[0].max())
    res = sarimax_fit(y[:i + 1], dates[:i + 1], covid[:i + 1], spec)
    lo, med, hi = sarimax_forecast(res, dates[i], spec)
    fc = {"SARIMAX": {h: (lo[h - 1], med[h - 1], hi[h - 1]) for h in HORIZONS}}
    fc["LightGBM"], _ = lgb_forecast(y, dates, covid, i)
    fc["앙상블"] = {h: tuple(w_all[h]["SARIMAX"] * np.asarray(fc["SARIMAX"][h]) + w_all[h]["LightGBM"] * np.asarray(fc["LightGBM"][h]))
                  for h in HORIZONS}
    return i, fc, res


# ───────────────────────────── 시트 ─────────────────────────────
def r2(v):
    return None if v is None or (isinstance(v, float) and not np.isfinite(v)) else round(float(v), 2)


def season_label(s: int) -> str:
    return f"{s}-{str(s + 1)[2:]}"


def webapp_config():
    """.env(커밋 제외) 또는 환경변수의 HC_WEBAPP_URL·HC_FORECAST_TOKEN. 둘 다 있어야 쓴다."""
    vals = {}
    env = ROOT / ".env"
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                vals[k.strip()] = v.strip().strip('"').strip("'")
    url = os.environ.get("HC_WEBAPP_URL") or vals.get("HC_WEBAPP_URL")
    token = os.environ.get("HC_FORECAST_TOKEN") or vals.get("HC_FORECAST_TOKEN")
    return {"url": url, "token": token} if url and token else None


def webapp_post(web: dict, action: str, **body) -> dict:
    import requests
    r = requests.post(web["url"], json={"token": web["token"], "action": action, **body}, timeout=180)
    r.raise_for_status()
    try:
        out = r.json()
    except ValueError:
        raise RuntimeError(f"웹앱 응답이 JSON이 아닙니다(HTTP {r.status_code}): {r.text[:200]}")
    if not out.get("ok"):
        raise RuntimeError(f"웹앱 오류({action}): {out.get('error')}")
    return out


def gspread_client():
    import gspread
    key = os.environ.get("GOOGLE_APPLICATION_CREDENTIALS") or str(Path.home() / ".config" / "gspread" / "service_account.json")
    if not Path(key).exists():
        return None, key
    return gspread.service_account(filename=key), key


def write_sheet(sh, name: str, header: list, rows: list):
    import gspread
    try:
        ws = sh.worksheet(name)
        ws.clear()
    except gspread.WorksheetNotFound:
        ws = sh.add_worksheet(title=name, rows=max(len(rows) + 10, 50), cols=len(header) + 2)
    vals = [header] + [["" if v is None else v for v in r] for r in rows]
    if ws.row_count < len(vals):
        ws.add_rows(len(vals) - ws.row_count)
    ws.update(values=vals, range_name="A1", value_input_option="RAW")


HIST_HEADER = ["구분", "예측기준일", "기준주", "모델", "h", "대상주 시작일", "예측값", "하한", "상한", "실측", "생성시각"]


def merge_history(old: list[list], new_rows: list[list], backtest_rows: list[list], actual_by_date: dict) -> list[list]:
    """운영 예측은 누적 보존(같은 기준일·모델·h는 새 값으로 교체), 롤링검증 행은 매번 새로 쓴다. 실측은 다시 채운다."""
    keep = {}
    for r in old:
        if len(r) >= 6 and r[0] == "운영":
            keep[(r[1], r[3], str(r[4]))] = r[:11] + [""] * (11 - len(r[:11]))
    for r in new_rows:
        keep[(r[1], r[3], str(r[4]))] = r
    rows = list(keep.values()) + backtest_rows
    for r in rows:
        a = actual_by_date.get(r[5])
        r[9] = a if a is not None else ""
    rows.sort(key=lambda r: (r[0] != "운영", r[1], r[3], int(r[4])))
    return rows


# ───────────────────────────── main ─────────────────────────────
def main(argv=None):
    ap = argparse.ArgumentParser(description="주간 ILI 1~4주 예측과 롤링 검증")
    ap.add_argument("--source", choices=["auto", "sheet", "csv"], default="auto")
    ap.add_argument("--csv", type=Path, default=LOCAL_CSV)
    ap.add_argument("--dry-run", action="store_true", help="시트에 쓰지 않는다")
    args = ap.parse_args(argv)
    np.random.seed(SEED)
    t_all = time.time()

    gc, key = gspread_client()
    web = webapp_config()
    if args.source == "sheet" and gc is None and web is None:
        sys.exit(f"시트에 접근할 방법이 없습니다: 서비스 계정 키({key})도, .env의 HC_WEBAPP_URL·HC_FORECAST_TOKEN도 없습니다")
    if args.source != "csv" and gc is not None:
        raw, src = load_sheet(gc), f"시트 {INPUT_SHEET}(서비스 계정)"
    elif args.source != "csv" and web is not None:
        resp = webapp_post(web, "read_ili")
        raw, src = long_from_wide(resp["header"], resp["rows"]), f"시트 {INPUT_SHEET}(웹앱)"
    else:
        raw, src = load_csv(args.csv), str(args.csv.relative_to(ROOT)).replace("\\", "/")
    s = prepare(raw)
    obs = s.dropna(subset=["ili"])
    print(f"입력 {src}: {len(obs)}주 ({obs.date.min():%Y-%m-%d} ~ {obs.date.max():%Y-%m-%d}), 결측 주 {s.ili.isna().sum()}개")

    bt, spec, cand_err, aic_tbl, w_tune, trees, thr = rolling(s)
    w_all = ens_weights(bt[bt.model.isin(["SARIMAX", "LightGBM"])])
    val = summarize(bt)
    val_all = summarize(bt.assign(period="전체(2022-23~)"))
    val = pd.concat([val, val_all], ignore_index=True)

    i_last, fc, res = final_forecast(s, spec, w_all)
    now = datetime.now(KST).strftime("%Y-%m-%d %H:%M")
    base_date = s.date.iloc[i_last]
    base_label = f"{season_label(int(s.season.iloc[i_last]))} {int(s.week.iloc[i_last])}주"

    pred_rows = []
    for m in MODELS:
        for h in HORIZONS:
            lo, med, hi = fc[m][h]
            pred_rows.append([f"{base_date:%Y-%m-%d}", base_label, m, h, f"{base_date + pd.Timedelta(weeks=h):%Y-%m-%d}",
                              r2(med), r2(lo), r2(hi), now])
    val_cols = ["모델", "h", "검증기간", "MAE", "WIS", "구간적중률", "유행기MAE", "비유행기MAE", "기준모델MAE",
                "계절기준MAE", "예측수", "유행기주수"]
    order = {m: k for k, m in enumerate(MODELS + BASELINES)}
    val = val.sort_values(["검증기간", "h", "모델"], key=lambda c: c.map(order) if c.name == "모델" else c)
    val_rows = [[r["모델"], int(r["h"]), r["검증기간"]] + [r2(r[c]) for c in val_cols[3:10]] + [int(r["예측수"]), int(r["유행기주수"])]
                for _, r in val.iterrows()]

    # 이력: 롤링검증 마지막 26개 대상 주(평가 구간)를 함께 넣어 '지난 예측 vs 실측'을 바로 볼 수 있게 한다
    dstr = lambda j: f"{s.date.iloc[j]:%Y-%m-%d}"                     # noqa: E731
    recent = bt[(bt.model.isin(MODELS)) & (bt.target > i_last - 26)]
    bt_rows = [["롤링검증", dstr(r.origin), f"{season_label(int(s.season.iloc[r.origin]))} {int(s.week.iloc[r.origin])}주", r.model,
                int(r.h), dstr(r.target), r2(r.pred), r2(r.lo), r2(r.hi), None, now] for r in recent.itertuples()]
    new_hist = [["운영"] + p[:2] + p[2:4] + [p[4], p[5], p[6], p[7], None, now] for p in pred_rows]
    actual_by_date = {f"{d:%Y-%m-%d}": r2(v) for d, v in zip(s.date, s.ili) if np.isfinite(v)}

    elapsed = time.time() - t_all
    ev = val[val["검증기간"] == "평가(2023-24~)"]
    info = [
        ["생성시각", now], ["입력", src], ["자료 범위", f"{obs.date.min():%Y-%m-%d} ~ {obs.date.max():%Y-%m-%d} ({len(obs)}주)"],
        ["마지막 학습 주", f"{base_label} (시작일 {base_date:%Y-%m-%d}, 잠정치일 수 있음)"],
        ["SARIMAX", f"log1p(ILI) = 상수 + 푸리에(주기 365.25/7주) + 코로나 더미 + {spec.label()} 오차 · 52주 계절 차수 없음"],
        ["SARIMAX 선택", f"AIC로 {len(aic_tbl)}개 중 d별 상위 2개 → 2022-23 롤링 MAE 최소: "
                       + "; ".join(f"{c.label()} {v:.2f}" for c, v in cand_err.items())],
        ["LightGBM", f"h별 직접 예측 · 분위 회귀 0.1/0.5/0.9 · 목표 = log1p(ILI) h주 변화 · 특성 {', '.join(LGB_FEATURES)} · "
                     f"num_leaves {LGB_PARAMS['num_leaves']}, max_depth {LGB_PARAMS['max_depth']}, 학습률 {LGB_PARAMS['learning_rate']}, "
                     f"트리 ≤{LGB_MAX_TREES}(시간순 마지막 {LGB_INNER_VALID}주로 조기 종료, 실제 중앙값 {int(np.median(trees))}개) · seed {SEED}"],
        ["선행 신호", "검출률·ARI·SARI·NEDIS는 주별 장기 자료가 없어 쓰지 않음(K-SenS 37주호 4~10주치뿐) — ILI만 사용"],
        ["앙상블", "SARIMAX·LightGBM 중앙값과 10%·90% 분위를 h별 가중치 w∝1/MAE로 같은 가중 평균(분위 평균). "
                  "검증 때는 2022-23 MAE로, 운영 예측은 2022-23~최근 전체 MAE로 가중치 산정"],
        ["앙상블 가중치(운영)", "; ".join(f"h{h} SARIMAX {w_all[h]['SARIMAX']:.2f}/LightGBM {w_all[h]['LightGBM']:.2f}" for h in HORIZONS)],
        ["코로나19", "2020-21·2021-22 절기는 방역기 더미 변수(1)로 처리 · 예측 기간은 0"],
        ["검증", "2022-23 첫 주부터 매주 예측 시점을 옮기는 롤링(매 시점 그때까지 자료로 재학습). "
                 "2022-23 = SARIMAX 차수·앙상블 가중치 선택용, 2023-24~ = 평가(성능 주장은 이 구간)"],
        ["유행기 구분", "대상 주 ILI ≥ 그 절기 유행기준(공식값 2025-26 9.1·2026-27 12.9, 그 밖은 과거 3개 절기 추정) — hc.surveillance와 같음"],
        ["평가 시점 수", str(int(ev[ev["모델"] == "앙상블"]["예측수"].max()) if len(ev) else 0)],
        ["소요시간(초)", f"{elapsed:.0f}"],
        ["실행 명령", "uv run python scripts/forecast_ili.py"],
    ]

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(pred_rows, columns=["예측기준일", "기준주", "모델", "h", "대상주 시작일", "예측값", "하한", "상한", "생성시각"]).to_csv(OUT_DIR / "D17_예측.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(val_rows, columns=val_cols).to_csv(OUT_DIR / "D17_예측검증.csv", index=False, encoding="utf-8-sig")
    pd.DataFrame(info, columns=["항목", "값"]).to_csv(OUT_DIR / "D17_예측정보.csv", index=False, encoding="utf-8-sig")
    bt.to_csv(OUT_DIR / "backtest_detail.csv", index=False, encoding="utf-8-sig")
    hist_local = merge_history([], new_hist, bt_rows, actual_by_date)
    pd.DataFrame(hist_local, columns=HIST_HEADER).to_csv(OUT_DIR / "D17_예측이력.csv", index=False, encoding="utf-8-sig")
    (OUT_DIR / "summary.json").write_text(json.dumps({"spec": spec.label(), "w_tune": w_tune, "w_all": w_all, "elapsed_s": round(elapsed)},
                                                     ensure_ascii=False, indent=1), encoding="utf-8")

    print("\n[평가(2023-24~) h별 MAE / WIS / 80% 적중률]")
    print(ev.pivot_table(index="h", columns="모델", values=["MAE", "WIS", "구간적중률"]).round(2).to_string())

    if args.dry_run or (gc is None and web is None):
        why = "--dry-run" if args.dry_run else f"서비스 계정 키({key})와 .env 웹앱 설정 모두 없음"
        print(f"\n시트 쓰기 미실행: {why}. CSV는 {OUT_DIR}")
        return 0
    if gc is None:
        # 웹앱(doPost)이 토큰을 확인하고 D17_* 시트에 쓴다. 이력 병합(운영 예측 보존·실측 채우기)은 Apps Script가 한다.
        hdr = ["예측기준일", "기준주", "모델", "h", "대상주 시작일", "예측값", "하한", "상한", "생성시각"]
        sheets = {SHEETS["pred"]: {"header": hdr, "rows": pred_rows},
                  SHEETS["val"]: {"header": val_cols, "rows": val_rows},
                  SHEETS["hist"]: {"header": HIST_HEADER, "rows": new_hist + bt_rows},
                  SHEETS["info"]: {"header": ["항목", "값"], "rows": info}}
        resp = webapp_post(web, "write_forecast", sheets=sheets, actuals=actual_by_date)
        print(f"\n웹앱으로 시트 갱신 완료: {resp.get('written')} ({time.time() - t_all:.0f}초). 웹앱에서 '새로고침'을 누르면 반영됩니다.")
        return 0
    sh = gc.open_by_key(SHEET_ID)
    try:
        old_hist = sh.worksheet(SHEETS["hist"]).get_all_values()[1:]
    except Exception:
        old_hist = []
    write_sheet(sh, SHEETS["pred"], ["예측기준일", "기준주", "모델", "h", "대상주 시작일", "예측값", "하한", "상한", "생성시각"], pred_rows)
    write_sheet(sh, SHEETS["val"], val_cols, val_rows)
    write_sheet(sh, SHEETS["hist"], HIST_HEADER, merge_history(old_hist, new_hist, bt_rows, actual_by_date))
    write_sheet(sh, SHEETS["info"], ["항목", "값"], info)
    print(f"\n시트 4개 갱신 완료 ({time.time() - t_all:.0f}초). 웹앱에서 '새로고침'을 누르면 반영됩니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
