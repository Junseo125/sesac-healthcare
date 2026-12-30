"""tests/test_knhanes.py — hc.knhanes 전처리 함수 테스트 (Day22 6교시)

작은 가짜 표(몇 행)로 함수 하나씩 확인한다. 실행: uv run pytest -q tests/test_knhanes.py
"""
from pathlib import Path

import pandas as pd
import pyreadstat
import pytest

from hc.knhanes import (Flow, apply_special, define_analysis, detect_format, leftover_codes, load_rules,
                        pool_years, read_knhanes, standardize_names, validate)

ROOT = Path(__file__).resolve().parents[1]
RULES = {"bh_cig_day": {888: "0", 999: "결측"}, "bh_sleep_wd": {88: "결측", 99: "결측"},
         "dx_htn": {8: "결측", 9: "결측"}, "bh_smk_now": {8: "유지", 9: "결측"}}


def small(year=2023, n=4, wt=10.0):
    return pd.DataFrame({"id": [f"SYN-{year % 100}{i:02d}" for i in range(n)], "year": [float(year)] * n,
                         "strata": [1.0] * n, "cluster": [1.0] * n, "wt": [wt] * n,
                         "dm_age": [8.0, 25.0, 40.0, 70.0][:n], "part_ex": [1.0] * n,
                         "ex_sbp": [None, 118.0, 131.0, 142.0][:n], "dx_htn": [8.0, 2.0, 9.0, 1.0][:n],
                         "bh_smk_now": [8.0, 1.0, 8.0, 3.0][:n], "bh_cig_day": [888.0, 15.0, 888.0, 999.0][:n],
                         "bh_sleep_wd": [88.0, 8.0, 9.0, 99.0][:n]})


@pytest.mark.parametrize("writer,ext,kind", [(pyreadstat.write_sav, ".sav", "sav"),
                                              (pyreadstat.write_sav, ".sas7bdat", "sav"),
                                              (pyreadstat.write_sas7bdat, ".sas7bdat", "sas7bdat")])
def test_detect_format_reads_bytes_not_extension(tmp_path, writer, ext, kind):
    p = tmp_path / f"x{ext}"
    writer(small(), p)
    assert detect_format(p) == kind
    df, _ = read_knhanes(p)
    assert df.shape == (4, 12)


def test_standardize_names_lowercase_and_keeps_original():
    raw = pd.DataFrame({"DM_age": [30.0], "wt": [1.0]})
    assert list(standardize_names(raw).columns) == ["dm_age", "wt"]
    assert list(raw.columns) == ["DM_age", "wt"]


def test_888_becomes_zero_and_999_becomes_missing():
    out, counts = apply_special(small(), RULES)
    assert out["bh_cig_day"].tolist()[:3] == [0.0, 15.0, 0.0]
    assert pd.isna(out["bh_cig_day"].iloc[3])
    assert int(counts.loc[(counts["var"] == "bh_cig_day") & (counts["code"] == 888), "n"].iloc[0]) == 2


def test_real_values_8_and_9_hours_of_sleep_stay():
    out, _ = apply_special(small(), RULES)
    assert out["bh_sleep_wd"].tolist()[1:3] == [8.0, 9.0]


def test_keep_rule_leaves_code_and_no_leftover():
    out, _ = apply_special(small(), RULES)
    assert out["bh_smk_now"].tolist() == [8.0, 1.0, 8.0, 3.0]
    assert leftover_codes(small(), RULES) == 7
    assert leftover_codes(out, RULES) == 0


def test_pool_years_drops_exact_duplicates_and_divides_weight():
    a, b = small(2022, wt=30.0), small(2023, wt=30.0)
    b2 = pd.concat([b, b.iloc[[1]]], ignore_index=True)
    b2.columns = [c.upper() if c.startswith("dm_") else c for c in b2.columns]
    df, info = pool_years([a, b2])
    assert (info["rows_raw"], info["dup_rows"], info["rows"]) == (9, 1, 8)
    assert df["wt_pool"].sum() == pytest.approx(a["wt"].sum())


def test_flow_numbers_add_up():
    f = Flow("시작", 10)
    f.add("성인", pd.Series([True] * 7 + [False] * 3), "19세 미만")
    f.add("검진", pd.Series([True] * 5 + [False] * 5), "미참여")
    assert f.table()["excluded"].tolist() == [0, 3, 2]
    assert f.check()


def test_define_analysis_and_validate():
    out, _ = apply_special(small(), RULES)
    out["wt_pool"] = out["wt"]
    adult, flow = define_analysis(out)
    assert len(adult) == 3 and adult["in_analysis"].tolist() == [True, False, True]
    assert flow.table()["n"].tolist()[-1] == 2
    assert validate(adult, RULES) == []
    assert "19세 미만이 섞임" in validate(out, RULES)


def test_rules_file_says_888_is_zero():
    rules = load_rules(ROOT / "docs" / "data_dictionary" / "special_rules.csv")
    assert rules["bh_cig_day"][888] == "0"
    assert rules["bh_sleep_wd"] == {88: "결측", 99: "결측"}
    assert sum(len(v) for v in rules.values()) == 40
