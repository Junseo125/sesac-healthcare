"""hc.surveillance 테스트 — 손으로 계산할 수 있는 작은 합성 시계열로 확인한다."""
import numpy as np
import pandas as pd
import pytest

from hc.surveillance import (baseline_threshold, cusum, ears, evaluate, rolling_baseline,
                             run_all, season_onsets, season_thresholds, stl_flags)


def make_df(seasons, peak_week=18, peak=60.0, base=5.0, weeks=52):
    """절기마다 평탄한 바닥(base, 작은 흔들림) + peak_week 주변 유행 하나."""
    rows, date = [], pd.Timestamp("2017-09-03")
    rng = np.random.default_rng(0)
    for s in seasons:
        for w in range(1, weeks + 1):
            bump = peak * np.exp(-0.5 * ((w - peak_week) / 2.0) ** 2) if peak else 0.0
            rows.append({"season": s, "season_label": f"{s}-{s + 1}", "season_week": w,
                         "week": (35 + w - 1) % 52 + 1, "date": date,
                         "ili": round(base + rng.normal(0, 0.3) + bump, 2)})
            date += pd.Timedelta(days=7)
    return pd.DataFrame(rows)


# --- 유행기준선 ---------------------------------------------------------
def test_baseline_threshold_flat_series():
    thr, mu, sd = baseline_threshold([4, 6] * 10)            # 평균 5, 표준편차 ≈1.026
    assert mu == pytest.approx(5.0)
    assert thr == pytest.approx(5 + 2 * np.std([4, 6] * 10, ddof=1))


def test_baseline_threshold_ignores_epidemic_weeks():
    quiet = [4, 6] * 20
    thr_quiet, *_ = baseline_threshold(quiet)
    thr_mixed, *_ = baseline_threshold(quiet + [80, 90, 70])  # 유행 주를 넣어도 기준선은 그대로
    assert thr_mixed == pytest.approx(thr_quiet)


def test_baseline_threshold_needs_three_weeks():
    with pytest.raises(ValueError):
        baseline_threshold([1, 2])


def test_season_thresholds_official_wins_and_covid_excluded():
    df = make_df([2017, 2018, 2019, 2020, 2021, 2022])
    df.loc[df["season"].isin([2020, 2021]), "ili"] = 1.0      # 코로나기: 바닥이 낮다
    thr = season_thresholds(df, official={2022: 9.9})
    assert thr.loc[2022, "threshold"] == 9.9
    assert thr.loc[2022, "source"] == "질병관리청 공식"
    assert "2020" not in thr.loc[2022, "source"]
    assert thr.loc[2017, "source"] == "자기 절기(참고)"


# --- EARS --------------------------------------------------------------
def test_ears_c1_flags_jump_after_flat_baseline():
    x = [5.0, 5.5] * 5 + [20.0]
    e = ears(x, "C1")
    assert bool(e["flag"].iloc[-1]) is True
    assert not e["flag"].iloc[:-1].any()


def test_ears_c2_uses_two_week_gap():
    # 7주 바닥 + 2주 상승 + 판정 주. C2 기준선(t-9..t-3)은 바닥만 본다.
    x = [5.0, 5.5, 5.0, 5.5, 5.0, 5.5, 5.0, 15.0, 18.0, 20.0]
    e = ears(x, "C2")
    base = np.array(x[:7])
    expected = (20.0 - base.mean()) / max(base.std(ddof=1), 0.5)
    assert e["score"].iloc[-1] == pytest.approx(expected)


def test_ears_c3_sums_last_three_c2_parts():
    x = [5.0, 5.5] * 6 + [8.0, 9.0, 10.0]
    c2 = ears(x, "C2")["score"]
    c3 = ears(x, "C3")["score"]
    part = (c2 - 1).clip(lower=0)
    assert c3.iloc[-1] == pytest.approx(part.iloc[-3:].sum())


def test_ears_sd_floor_prevents_explosion():
    x = [5.0] * 10 + [5.2]                                    # 기준선 표준편차 0
    assert ears(x, "C1")["score"].iloc[-1] == pytest.approx(0.2 / 0.5)


def test_ears_bad_method():
    with pytest.raises(ValueError):
        ears([1, 2, 3], "C4")


# --- CUSUM -------------------------------------------------------------
def test_cusum_accumulates_and_resets_after_alarm():
    # z = (x-0)/1 = 2 → 매주 2-0.5 = 1.5씩 쌓임: 1.5, 3.0, 4.5(>3 경보, 0으로) …
    c = cusum([2, 2, 2, 2], mean=0.0, sd=1.0, k=0.5, h=3.0)
    assert list(c["score"]) == [1.5, 3.0, 4.5, 1.5]
    assert list(c["flag"]) == [False, False, True, False]


def test_cusum_reset_at_season_start():
    c = cusum([2, 2, 2], mean=0.0, sd=1.0, k=0.5, h=10, reset=[False, False, True])
    assert list(c["score"]) == [1.5, 3.0, 1.5]


def test_cusum_nan_baseline_counts_as_zero():
    c = cusum([9, 9], mean=[np.nan, 0.0], sd=[np.nan, 1.0], k=0.5, h=100)
    assert list(c["score"]) == [0.0, 8.5]


def test_rolling_baseline_lag():
    mu, sd = rolling_baseline(range(12), window=8, lag=2)
    assert np.isnan(mu.iloc[8])
    assert mu.iloc[9] == pytest.approx(np.mean(range(8)))   # t=9 → 0..7


# --- STL ---------------------------------------------------------------
def test_stl_flags_spike():
    t = np.arange(52 * 10)                                   # 실제 자료처럼 약 10개 절기
    x = 10 + 5 * np.sin(2 * np.pi * t / 52) + np.random.default_rng(1).normal(0, 0.2, len(t))
    x[300] += 30
    st = stl_flags(x)
    assert bool(st["flag"].iloc[300]) is True
    assert st["score"].iloc[300] == st["score"].max()
    assert st["flag"].mean() < 0.05                           # 잡음만 있는 주의 오탐은 5% 미만


# --- 종합·평가 ----------------------------------------------------------
def test_run_all_levels_and_onsets():
    df = make_df([2017, 2018, 2019, 2020])
    t = run_all(df)
    assert set(t["alert_level"].unique()) <= {0, 1, 2, 3}
    assert (t.loc[t["ili"] >= 3 * t["threshold"], "alert_level"] == 3).all()
    assert (t.loc[t["early_flag"] & ~t["above"], "alert_level"] == 1).all()
    on = season_onsets(t)
    assert on.loc[2018] < 18                                  # 정점(18주) 전에 유행 시작


def test_evaluate_counts():
    df = make_df([2017, 2018, 2019, 2020])
    t = run_all(df)
    t["always"] = True
    r = evaluate(t, {"기준선": "above", "항상": "always"})
    assert r.loc["기준선", "오경보 주"] == 0
    assert r.loc["기준선", "선행 주수(중앙값)"] == 0
    assert r.loc["항상", "오경보 주"] == r.loc["항상", "비유행 주"]
    assert r.loc["항상", "탐지"] == r.loc["항상", "유행 절기"]
