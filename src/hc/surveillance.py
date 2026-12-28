"""surveillance.py — 주간 ILI 이상탐지(감염병 감시) 알고리즘 (Day17)

네 가지 방법을 같은 입력(주간 ILI 시계열)에 적용하고, 절기별 유행 시작을 얼마나 빨리
잡는지(선행 주수)와 비유행기 오경보가 몇 번인지로 비교한다.

1. 유행기준선   : 과거 3개 절기 비유행기 평균 + 2×표준편차. 공식값이 있으면 공식값을 쓴다.
2. EARS C1~C3  : 최근 7주 기준선 대비 표준화 점수(미국 CDC EARS를 주간 자료에 맞게 적용).
3. CUSUM       : 기준선 대비 초과분을 누적해 작은 상승이 이어지는 것을 감지.
4. STL 잔차    : 계절성·추세를 뺀 잔차의 강건 z 점수 > 3. 전체 기간을 보고 계산하므로
                 실시간 경보가 아니라 사후 점검용이다.

Isolation Forest 같은 머신러닝은 쓰지 않는다. 자료가 약 480주·변수 1개라 통계적
방법보다 나은 점이 없고 경보 이유를 설명하기 어렵다.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

# 질병관리청 공식 유행기준(외래 1,000명당). 출처는 days/day16/tools/build_dashboard.py 와 같다.
#   12.9 = docs/day04_src_flu.txt, 9.1 = day16 노트북 셀 D16-21
OFFICIAL_THRESHOLD = {2025: 9.1, 2026: 12.9}
# 코로나19 방역기: 유행이 사라져 기준선 계산의 과거 자료에서 뺀다.
COVID_SEASONS = (2020, 2021)


# ---------------------------------------------------------------------------
# 입력
# ---------------------------------------------------------------------------
def load_weekly(path) -> pd.DataFrame:
    """day17_ili_weekly.csv(절기, 주, 시작일, ili)를 읽어 분석용 열을 붙인다.

    붙는 열: season(절기 시작 연도, int), season_label('2017-2018'), season_week(절기 내 1부터).
    """
    df = pd.read_csv(path, parse_dates=["시작일"])
    df["season_label"] = df["절기"].str.extract(r"(\d{4}-\d{4})")[0]
    df["season"] = df["season_label"].str[:4].astype(int)
    df = df.sort_values("시작일").reset_index(drop=True)
    df["season_week"] = df.groupby("season").cumcount() + 1
    return df.rename(columns={"시작일": "date", "주": "week"})[
        ["season", "season_label", "season_week", "week", "date", "ili"]
    ]


# ---------------------------------------------------------------------------
# 1. 유행기준선
# ---------------------------------------------------------------------------
def baseline_threshold(values, k: float = 2.0, max_iter: int = 100) -> tuple[float, float, float]:
    """비유행기 평균 + k×표준편차. 반환: (기준선, 비유행기 평균, 비유행기 표준편차).

    '비유행기'는 기준선 아래 주로 정의한다. 기준선이 다시 비유행기를 정하므로
    값이 더 바뀌지 않을 때까지 반복한다(고정점). 유행 주가 평균을 끌어올리는 것을 막는다.
    """
    x = pd.Series(values, dtype=float).dropna()
    if len(x) < 3:
        raise ValueError("기준선을 만들려면 3주 이상 필요하다")
    thr = x.mean() + k * x.std()
    for _ in range(max_iter):
        below = x[x < thr]
        new = below.mean() + k * below.std()
        if np.isclose(new, thr):
            break
        thr = new
    below = x[x < thr]
    return float(thr), float(below.mean()), float(below.std())


def season_thresholds(df: pd.DataFrame, n_prev: int = 3, k: float = 2.0,
                      official: dict | None = None) -> pd.DataFrame:
    """절기마다 유행기준선을 정한다. 공식값이 있으면 공식값, 없으면 과거 n_prev개 절기로 추정.

    과거 절기에서 코로나 방역기(COVID_SEASONS)는 뺀다. 과거 절기가 하나도 없으면
    (첫 절기) 그 절기 자신으로 추정하고 source='자기 절기(참고)'로 표시한다.
    """
    official = OFFICIAL_THRESHOLD if official is None else official
    seasons = sorted(df["season"].unique())
    rows = []
    for s in seasons:
        prev = [p for p in seasons if p < s and p not in COVID_SEASONS][-n_prev:]
        hist = df.loc[df["season"].isin(prev), "ili"] if prev else df.loc[df["season"] == s, "ili"]
        est, mu, sd = baseline_threshold(hist, k=k)
        if s in official:
            thr, source = official[s], "질병관리청 공식"
        else:
            thr, source = est, ("추정(과거 " + ",".join(map(str, prev)) + ")") if prev else "자기 절기(참고)"
        rows.append({"season": s, "threshold": round(thr, 2), "estimate": round(est, 2),
                     "base_mean": mu, "base_sd": sd, "source": source})
    return pd.DataFrame(rows).set_index("season")


# ---------------------------------------------------------------------------
# 2. EARS C1 / C2 / C3
# ---------------------------------------------------------------------------
def ears(values, method: str = "C2", baseline: int = 7, sd_floor: float = 0.5,
         c12_limit: float = 3.0, c3_limit: float = 2.0) -> pd.DataFrame:
    """EARS 점수와 경보. 반환 열: score, flag.

    C1: 바로 앞 7주(t-7..t-1)가 기준선. C2: 2주 띄운 7주(t-9..t-3).
    C3: 최근 3주 C2 점수에서 1을 넘는 만큼을 더한 값(작은 상승의 누적).
    표준편차가 0에 가까우면 점수가 폭발하므로 sd_floor 아래로 내리지 않는다.
    """
    x = pd.Series(values, dtype=float).reset_index(drop=True)
    method = method.upper()
    if method not in {"C1", "C2", "C3"}:
        raise ValueError("method는 C1, C2, C3 중 하나")
    lag = 1 if method == "C1" else 3
    base = x.shift(lag).rolling(baseline, min_periods=baseline)
    mu, sd = base.mean(), base.std().clip(lower=sd_floor)
    z = (x - mu) / sd
    if method == "C3":
        part = (z - 1).clip(lower=0)
        score = part + part.shift(1) + part.shift(2)
        flag = score > c3_limit
    else:
        score = z
        flag = score > c12_limit
    return pd.DataFrame({"score": score, "flag": flag.fillna(False)})


# ---------------------------------------------------------------------------
# 3. CUSUM
# ---------------------------------------------------------------------------
def cusum(values, mean, sd, k: float = 0.5, h: float = 3.0, reset=None,
          sd_floor: float = 0.5) -> pd.DataFrame:
    """단측(상승) CUSUM. S_t = max(0, S_{t-1} + (x_t - mean_t)/sd_t - k), S_t > h 이면 경보.

    mean, sd는 숫자 하나 또는 values와 같은 길이의 배열이다(NaN인 주는 0으로 본다).
    k = 무시할 작은 흔들림(표준편차 단위), h = 경보 문턱.
    경보가 나면 누적을 0으로 되돌린다. reset(불리언 배열)이 True인 주에도 0에서 다시 시작한다
    (절기 시작). 되돌리지 않으면 코로나 이후처럼 기준선보다 높은 시기가 길 때 끝없이 쌓인다.
    """
    x = np.asarray(values, dtype=float)
    mu = np.broadcast_to(np.asarray(mean, dtype=float), x.shape)
    s = np.broadcast_to(np.asarray(sd, dtype=float), x.shape)
    rs = np.zeros(x.shape, bool) if reset is None else np.asarray(reset, bool)
    score = np.zeros_like(x)
    flag = np.zeros(x.shape, bool)
    acc = 0.0
    for i in range(len(x)):
        if rs[i]:
            acc = 0.0
        if np.isnan(x[i]) or np.isnan(mu[i]) or np.isnan(s[i]):
            z = 0.0
        else:
            z = (x[i] - mu[i]) / max(s[i], sd_floor)
        acc = max(0.0, acc + z - k)
        score[i] = acc
        if acc > h:
            flag[i] = True
            acc = 0.0
    return pd.DataFrame({"score": score, "flag": flag})


def rolling_baseline(values, window: int = 8, lag: int = 2) -> tuple[pd.Series, pd.Series]:
    """lag주 띄운 window주의 평균·표준편차. 지금 막 오르는 값이 기준선에 섞이지 않게 띄운다."""
    x = pd.Series(values, dtype=float).reset_index(drop=True)
    base = x.shift(lag).rolling(window, min_periods=window)
    return base.mean(), base.std()


# ---------------------------------------------------------------------------
# 4. STL 잔차
# ---------------------------------------------------------------------------
def stl_flags(values, period: int = 52, z_limit: float = 3.0) -> pd.DataFrame:
    """STL(로그 변환)로 계절성·추세를 뺀 잔차의 강건 z 점수. 위로 튄 주만 경보.

    강건 z = (잔차 - 중앙값) / (1.4826 × MAD). 평균·표준편차는 유행 주에 끌려가므로 쓰지 않는다.
    robust=False 인 이유: statsmodels STL을 robust=True로 돌리면 튄 주의 가중치가 0이 되면서
    그 값이 계절 성분으로 흡수되어 잔차가 거의 0이 된다(합성 급증 +30을 못 잡음, 테스트 참고).
    """
    from statsmodels.tsa.seasonal import STL

    x = pd.Series(values, dtype=float).reset_index(drop=True)
    res = STL(np.log1p(x), period=period, robust=False).fit()
    r = pd.Series(res.resid)
    mad = 1.4826 * (r - r.median()).abs().median()
    z = (r - r.median()) / (mad if mad > 0 else 1.0)
    return pd.DataFrame({"trend": np.expm1(res.trend), "seasonal": res.seasonal,
                         "resid": r, "score": z, "flag": z > z_limit})


# ---------------------------------------------------------------------------
# 감시 표: 모든 방법을 한 번에
# ---------------------------------------------------------------------------
EARLY_GUARD = 0.7   # 조기신호는 ILI가 기준선의 70% 이상일 때만 낸다(바닥 근처 잔물결 무시)
HIGH_MULT = 3.0     # 기준선의 3배 이상 = 고강도


def run_all(df: pd.DataFrame, thresholds: pd.DataFrame | None = None,
            guard: float = EARLY_GUARD, high_mult: float = HIGH_MULT) -> pd.DataFrame:
    """주마다 각 방법의 점수·경보와 종합 경보 단계를 붙인 표를 만든다.

    종합 단계(alert_level): 0 정상 · 1 조기신호 · 2 유행(기준선 이상) · 3 고강도(기준선×3 이상).
    조기신호 = (EARS C2 또는 CUSUM) 그리고 ILI ≥ guard×기준선. 2017-18~2025-26 백테스트에서
    이 조합이 선행 2주(중앙값)·오경보 1주/221주로 가장 균형이 좋았다(day17 노트북 참고).
    STL은 사후 점검용이라 단계에 넣지 않고 stl_flag 열로만 둔다.
    """
    thr = season_thresholds(df) if thresholds is None else thresholds
    out = df.copy().reset_index(drop=True)
    out["threshold"] = out["season"].map(thr["threshold"])
    out["base_mean"] = out["season"].map(thr["base_mean"])
    out["base_sd"] = out["season"].map(thr["base_sd"])
    out["above"] = out["ili"] >= out["threshold"]
    for m in ("C1", "C2", "C3"):
        e = ears(out["ili"], m)
        out[f"ears_{m.lower()}"] = e["score"]
        out[f"ears_{m.lower()}_flag"] = e["flag"]
    mu, sd = rolling_baseline(out["ili"])
    c = cusum(out["ili"], mu, sd, reset=out["season_week"] == 1)
    out["cusum"], out["cusum_flag"] = c["score"], c["flag"]
    st = stl_flags(out["ili"])
    out["stl_trend"], out["stl_z"], out["stl_flag"] = st["trend"], st["score"], st["flag"]
    out["early_flag"] = ((out["ears_c2_flag"] | out["cusum_flag"])
                         & (out["ili"] >= guard * out["threshold"]))
    level = np.where(out["ili"] >= high_mult * out["threshold"], 3,
            np.where(out["above"], 2, np.where(out["early_flag"], 1, 0)))
    out["alert_level"] = level
    return out


# ---------------------------------------------------------------------------
# 성능 비교(백테스트)
# ---------------------------------------------------------------------------
def season_onsets(table: pd.DataFrame, run: int = 2) -> pd.Series:
    """절기별 유행 시작 주(season_week). 기준선 이상이 run주 연속된 첫 주. 없으면 NaN."""
    onsets = {}
    for s, g in table.groupby("season"):
        a = g["above"].to_numpy()
        wk = g["season_week"].to_numpy()
        hit = [wk[i] for i in range(len(a) - run + 1) if a[i:i + run].all()]
        onsets[s] = hit[0] if hit else np.nan
    return pd.Series(onsets, name="onset_week")


def evaluate(table: pd.DataFrame, flag_cols: dict, window: int = 8) -> pd.DataFrame:
    """방법별 선행 주수와 오경보를 센다.

    - 탐지 성공: 유행 시작 전 window주 ~ 시작 주 사이에 경보가 한 번이라도 있음.
    - 선행 주수: 유행 시작 주 - 그 구간 첫 경보 주(클수록 빨리 잡음).
    - 오경보: 기준선 아래이면서 '유행 시작 전 window주 ~ 유행 끝' 바깥인 주의 경보 수,
      그리고 유행이 없던 절기(코로나기 등)의 모든 경보.
    마지막(진행 중) 절기는 유행 끝을 모르므로 평가에서 뺀다.
    """
    onsets = season_onsets(table)
    last = table["season"].max()
    rows = []
    for name, col in flag_cols.items():
        leads, detected, n_epi, fa, quiet_weeks = [], 0, 0, 0, 0
        for s, g in table[table["season"] < last].groupby("season"):
            on = onsets.get(s, np.nan)
            wk, flag, above = g["season_week"], g[col].astype(bool), g["above"]
            if np.isnan(on):
                quiet = pd.Series(True, index=g.index)
            else:
                n_epi += 1
                end = wk[above].max()
                quiet = (wk < on - window) | (wk > end)
                pre = flag & (wk >= on - window) & (wk <= on)
                if pre.any():
                    detected += 1
                    leads.append(on - wk[pre].min())
            quiet &= ~above
            fa += int((flag & quiet).sum())
            quiet_weeks += int(quiet.sum())
        rows.append({"방법": name, "유행 절기": n_epi, "탐지": detected,
                     "선행 주수(중앙값)": float(np.median(leads)) if leads else np.nan,
                     "오경보 주": fa, "비유행 주": quiet_weeks,
                     "오경보율(%)": round(100 * fa / quiet_weeks, 1) if quiet_weeks else np.nan})
    return pd.DataFrame(rows).set_index("방법")
