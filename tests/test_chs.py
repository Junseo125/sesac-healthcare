"""Day19 규칙 5개를 테스트로 고정 — 원본 엑셀이 없으면 건너뜀(skip)."""
from pathlib import Path

import pandas as pd
import pytest

from hc.chs import is_aggregate, judge, read_sheet_tidy

SRC = Path(__file__).resolve().parents[1] / "data/raw/chs/2025/sgg_morbidity.xlsx"
need_raw = pytest.mark.skipif(not SRC.exists(), reason="원본 엑셀 없음(1교시 D19-07~09)")


def test_합계줄_판정():
    # 수원시는 아래 구들의 합계, 고성군은 강원·경남에 같은 이름이 있어도 합계가 아님
    sido = pd.Series(["경기", "경기", "경기", "강원", "경남"])
    sgg = pd.Series(["수원시", "수원시 권선구", "수원시 영통구", "고성군", "고성군"])
    assert is_aggregate(sido, sgg).tolist() == [True, False, False, False, False]


def test_판정_경계는_반올림_전_값으로():
    # 18.8 + 1.96×1.2 = 21.152 < 21.2 → 낮음(반올림해 21.2 로 보면 '불분명'으로 잘못 바뀜)
    assert judge([18.8], [1.2], 21.2).tolist() == ["낮음"]
    assert judge([20.6, 24.2], [1.3, 1.4], 21.2).tolist() == ["불분명", "높음"]


@need_raw
def test_계약_열과_키():
    t = read_sheet_tidy(SRC, "29.고혈압진단")
    assert list(t.columns) == ["sido", "sgg", "year", "n", "crude", "crude_se", "std", "std_se", "cv_flag"]
    assert t.duplicated(subset=["sido", "sgg", "year"]).sum() == 0


@need_raw
def test_2025_258곳_중앙값_공식값():
    y = read_sheet_tidy(SRC, "29.고혈압진단").query("year == 2025")
    assert len(y) == 258
    assert round(y["std"].median(), 1) == 21.2


@need_raw
def test_영등포구_2025_엑셀칸과_같음():
    # 엑셀 칸: 800 · 25.1(1.6) · 20.6(1.3)
    r = read_sheet_tidy(SRC, "29.고혈압진단").query("sgg == '영등포구' and year == 2025").iloc[0]
    assert (r["n"], r["crude"], r["crude_se"], r["std"], r["std_se"]) == (800, 25.1, 1.6, 20.6, 1.3)