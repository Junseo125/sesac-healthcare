"""tests/test_clean.py — 정제 규칙 R01~R10 테스트 (Day13 6교시)

정상(평소 값) · 경계(허용 범위의 맨 끝) · 이상(일부러 틀린 값) 세 가지를 규칙마다 확인한다.
파일을 읽지 않는다 — 테스트 안에서 작은 표를 직접 만든다(파일이 없어도, 누가 돌려도 같은 결과).
"""
import io

import pandas as pd
import pytest

from hc.clean import (clean_visits, fix_height_unit, out_of_range, parse_date, standardize_dong,
                      standardize_sex, strip_text, swap_bp, to_missing, to_number)


def S(*values):
    """값 몇 개짜리 글자 열을 만든다(테스트용)."""
    return pd.Series(list(values), dtype="str")


def test_r01_strip():
    assert strip_text(S(" 가람동", "나래동 ")).tolist() == ["가람동", "나래동"]


@pytest.mark.parametrize("token", ["", "-", "모름", "N/A", "999"])
def test_r02_hidden_missing(token):
    assert to_missing(S(token)).isna().all()


def test_r02_keeps_real_values():
    assert to_missing(S("120", "99")).tolist() == ["120", "99"]


@pytest.mark.parametrize("text, expected", [("123mmHg", 123.0), ("158.2cm", 158.2), ("64,5", 64.5), ("72kg", 72.0)])
def test_r03_units_and_comma(text, expected):
    assert to_number(S(text)).iloc[0] == expected


def test_r03_not_a_number_becomes_missing():
    assert to_number(S("13O")).isna().all()


@pytest.mark.parametrize("text", ["2026.11.03", "2026/11/3", "20261103", "2026-11-03"])
def test_r04_date_formats(text):
    assert parse_date(S(text)).iloc[0] == pd.Timestamp("2026-11-03")


@pytest.mark.parametrize("text, ok", [("2026-09-01", True), ("2026-11-30", True), ("2026-08-31", False),
                                      ("2026-12-01", False), ("2026-09-31", False)])
def test_r04_period_boundary(text, ok):
    assert parse_date(S(text)).notna().iloc[0] == ok


def test_r05_sex():
    assert standardize_sex(S("남", "여", "m", "F", "Female", "남자", "?")).tolist()[:6] == ["M", "F", "M", "F", "F", "M"]
    assert standardize_sex(S("?")).isna().all()


def test_r06_dong():
    assert standardize_dong(S("가람 동", "나래", "다솜동", "하늘동")).tolist()[:3] == ["가람동", "나래동", "다솜동"]
    assert standardize_dong(S("하늘동")).isna().all()


@pytest.mark.parametrize("h, expected", [(1.62, 162.0), (1.2, 120.0), (2.1, 210.0), (162.0, 162.0), (2.5, 2.5)])
def test_r07_height_unit_boundary(h, expected):
    assert fix_height_unit(pd.Series([h])).iloc[0] == expected


def test_r08_swap_only_when_wrong():
    s, d = swap_bp(pd.Series([74, 130, 120]), pd.Series([113, 85, 120]))
    assert s.tolist() == [113, 130, 120] and d.tolist() == [74, 85, 120]


@pytest.mark.parametrize("v, bad", [(19, False), (110, False), (18, True), (111, True), (None, False)])
def test_r09_age_range_boundary(v, bad):
    assert bool(out_of_range(pd.Series([v], dtype="Float64"), 19, 110).iloc[0]) == bad


@pytest.fixture
def mini():
    """문제를 하나씩 심은 4행짜리 받은 기록(모든 칸 글자)."""
    rows = [["V-1", "가람동 ", "2026.10.01", "남", "70", "1.62", "60", "130", "80", "999"],
            ["V-1", "가람동 ", "2026.10.01", "남", "70", "1.62", "60", "130", "80", "999"],
            ["V-2", "나래", "2026-10-02", "F", "720", "155", "55kg", "80", "120", "100"],
            ["V-2", "나래동", "2026-10-02", "F", "72", "155", "55", "120", "80", "100"]]
    cols = ["id", "dong", "visit_date", "sex", "age", "height_cm", "weight_kg", "sbp", "dbp", "fpg"]
    return pd.DataFrame(rows, columns=cols, dtype="str")


def test_r10_and_pipeline_counts(mini):
    clean, log = clean_visits(mini)
    assert len(clean) == 2                                     # 같은 행 1개 삭제 + 번호 중복 1개 보류
    assert clean.loc[0, "height_cm"] == 162.0 and clean.loc[0, "sex"] == "M"
    assert pd.isna(clean.loc[0, "fpg"]) and pd.isna(clean.loc[1, "age"])   # 999 → 결측, 720세 → 결측
    assert (clean.loc[1, "sbp"], clean.loc[1, "dbp"]) == (120, 80)         # 뒤바뀐 혈압
    assert set(log.loc[log["action"] == "확인 필요", "rule"]) == {"R09", "R10"}


def test_input_not_changed_and_idempotent(mini):
    before = mini.copy()
    clean, _ = clean_visits(mini)
    assert mini.equals(before)                                 # 원본을 바꾸지 않는다
    buf = io.StringIO()                                        # 파일 대신 메모리에 CSV 로 썼다가
    clean.to_csv(buf, index=False, date_format="%Y-%m-%d")
    buf.seek(0)                                                # 처음으로 되감아 다시 읽는다(5교시 스크립트와 같은 길)
    again, log2 = clean_visits(pd.read_csv(buf, dtype=str, keep_default_na=False))
    assert len(again) == len(clean) and (log2["action"] == "고침").sum() == 0
