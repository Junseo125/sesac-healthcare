"""scripts/forecast_ili.py 검사: 주차→날짜 규칙, 미래 값 누수 없음, 재현성."""
import importlib.util
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("forecast_ili", ROOT / "scripts" / "forecast_ili.py")
F = importlib.util.module_from_spec(spec)
sys.modules["forecast_ili"] = F
spec.loader.exec_module(F)


@pytest.fixture(scope="module")
def series():
    return F.prepare(F.load_csv())


def test_week_rule_matches_kdca():
    assert F.kdca_week_start(2026, 37) == date(2026, 9, 6)        # K-SenS 37주호 2026.9.6.~9.12.
    assert F.kdca_week_start(2022, 53) == date(2022, 12, 25)      # 53주는 2022-23 절기에만
    assert F.kdca_week_start(2023, 1) == date(2023, 1, 1)
    assert F.kdca_week_start(2017, 36) == date(2017, 9, 3)


def test_series_is_regular_weekly(series):
    d = series["date"].diff().dropna().dt.days
    assert (d == 7).all()
    assert series["ili"].notna().sum() == 484
    assert series.loc[series["date"] == "2022-12-25", "week"].item() == 53
    assert set(series.loc[series["covid"] == 1, "season"]) == {2020, 2021}


def test_features_do_not_use_future(series):
    """시점 i 이후 값을 모두 바꿔도 i의 특성·학습 표는 그대로여야 한다."""
    y, dates, covid = series.y.to_numpy(), pd.DatetimeIndex(series.date), series.covid.to_numpy()
    rng = np.random.default_rng(0)
    for i in (50, 260, 300, 420):
        for h in F.HORIZONS:
            y2 = y.copy()
            y2[i + 1:] = rng.normal(10, 5, len(y2) - i - 1)
            assert F.make_features(y, dates, covid, i, h) == F.make_features(y2, dates, covid, i, h)
            X1, t1, idx1 = F.training_rows(y, dates, covid, i, h)
            X2, t2, idx2 = F.training_rows(y2, dates, covid, i, h)
            np.testing.assert_array_equal(X1, X2)
            np.testing.assert_array_equal(t1, t2)
            assert idx1.max() + h <= i                               # 학습 목표도 i까지만


def test_baselines_do_not_use_future(series):
    y, dates = series.y.to_numpy(), pd.DatetimeIndex(series.date)
    i = 300
    y2 = y.copy(); y2[i + 1:] = 99.0
    for kind in F.BASELINES:
        a, b = F.baseline_forecast(y, dates, i, kind), F.baseline_forecast(y2, dates, i, kind)
        for h in F.HORIZONS:
            np.testing.assert_allclose(a[h], b[h])


def test_sarimax_forecast_ignores_future(series):
    y, dates, covid = series.y.to_numpy(), pd.DatetimeIndex(series.date), series.covid.to_numpy()
    i, sp = 280, F.SarimaxSpec(1, 0, 1, 2)
    r1 = F.sarimax_fit(y[:i + 1], dates[:i + 1], covid[:i + 1], sp)
    y2 = y.copy(); y2[i + 1:] = 0.0
    r2 = F.sarimax_fit(y2[:i + 1], dates[:i + 1], covid[:i + 1], sp)
    np.testing.assert_allclose(F.sarimax_forecast(r1, dates[i], sp), F.sarimax_forecast(r2, dates[i], sp))


def test_lightgbm_is_reproducible(series):
    y, dates, covid = series.y.to_numpy(), pd.DatetimeIndex(series.date), series.covid.to_numpy()
    a, _ = F.lgb_forecast(y, dates, covid, 330)
    b, _ = F.lgb_forecast(y, dates, covid, 330)
    for h in F.HORIZONS:
        assert a[h] == b[h]
        assert a[h][0] <= a[h][1] <= a[h][2]                          # 분위 교차 없음


def test_wis_known_values():
    assert F.wis(10, 8, 10, 12) == pytest.approx((0 + 0.1 * 4) / 1.5)
    assert F.wis(20, 8, 10, 12) == pytest.approx((0.5 * 10 + 0.1 * (4 + 10 * 8)) / 1.5)
