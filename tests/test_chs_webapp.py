"""hc.chs_webapp(지역건강 대시보드 빌드) 단위 테스트 — 원본 엑셀 없이 작은 입력으로 규칙을 확인한다."""
import json
import math
import re
from pathlib import Path

import pandas as pd
import pytest

from hc import chs_webapp as chs

ROOT = Path(__file__).resolve().parents[1]


# ── 값 파싱 ──
@pytest.mark.parametrize("raw, want", [
    ("19.8(1.3)", (19.8, 1.3, "")),
    ("16.8(3.9)*", (16.8, 3.9, "*")),
    ("1.0(0.5)**", (1.0, 0.5, "**")),
    (" 24.2 (0.3) ", (24.2, 0.3, "")),
    (".", (None, None, "")),
    ("", (None, None, "")),
    (None, (None, None, "")),
    ("#N/A", (None, None, "")),
    ("21,913", (None, None, "")),
])
def test_parse_cell(raw, want):
    assert chs.parse_cell(raw) == want


def test_parse_n_and_ci():
    assert chs.parse_n("2,737") == 2737
    assert chs.parse_n("851") == 851
    assert chs.parse_n(".") is None and chs.parse_n("#N/A") is None
    assert chs.parse_ci("13.5-14.5") == (13.5, 14.5)
    assert chs.parse_ci("") == (None, None)


def test_fmt_cell_roundtrip():
    s = chs.fmt_cell(19.8, 1.3, "*")
    assert s == "19.8(1.3)*"
    assert chs.parse_cell(s) == (19.8, 1.3, "*")
    assert chs.fmt_cell(17.9, None) == "17.9"
    assert chs.fmt_cell(float("nan"), 1.0) == ""


# ── 지표 사전 ──
def test_indicator_dictionary_complete():
    assert [d["no"] for d in chs.INDICATORS] == list(range(1, 47))
    assert {d["no"] for d in chs.INDICATORS if not d["sgg"]} == {31, 32, 33, 39, 40, 41}
    assert all(d["domain"] in chs.DOMAINS for d in chs.INDICATORS)
    assert all(d["direction"] in (-1, 0, 1) for d in chs.INDICATORS)
    assert len(chs.IND_BY_DATA_NAME) == 46


def test_comparable_respects_breaks():
    assert not chs.comparable(10, 2018) and chs.comparable(10, 2019) and not chs.comparable(10, 2008)
    assert not chs.comparable(44, 2018) and chs.comparable(44, 2019)
    assert chs.comparable(1, 2008)


# ── DATA 시트 ──
def _data_header():
    h = ["name_kor", "city_semi", "SIGNGU_NM", "ABC"]
    for y in chs.YEARS:
        yy = f"{y % 100:02d}"
        h += [f"n_{yy}", f"me{yy}", f"s_me{yy}"]
    return h


def _data_row(name, sido, sgg, values: dict):
    r = [name, sido, sgg, name + sido + sgg]
    for y in chs.YEARS:
        n, me, sme = values.get(y, (".", "", ""))
        r += [n, me, sme]
    return r


def test_data_sheet_long_parses_and_drops_blank_rows():
    h = _data_header()
    rows = [
        _data_row("현재흡연율", "서울", "강남구", {2024: ("900", "10.8(0.9)", "11.7(1.1)"), 2025: ("916", "9.0(1.0)", "9.4(1.0)*")}),
        [None, None, None, None],
    ]
    long = chs.data_sheet_long(h, rows)
    assert len(long) == 2
    r = long[long.year == 2025].iloc[0]
    assert (r["no"], r["region"], r["n"], r["crude"], r["std"], r["std_se"], r["cv"]) == (1, "서울 강남구", 916, 9.0, 9.4, 1.0, "*")


def test_data_sheet_long_rejects_unknown_indicator():
    with pytest.raises(ValueError, match="사전에 없는"):
        chs.data_sheet_long(_data_header(), [_data_row("새 지표", "서울", "강남구", {2025: ("1", "1.0(0.1)", "1.0(0.1)")})])


# ── 지역 계층 ──
@pytest.mark.parametrize("sgg, names, want", [
    ("수원시 장안구", {"수원시", "수원시 장안구"}, "수원시"),
    ("청주시 상당구", {"청주시(통합 후)", "청주시 상당구"}, "청주시(통합 후)"),
    ("(통합 전) 청주시 상당구", {"청주시(통합 전)", "(통합 전) 청주시 상당구"}, "청주시(통합 전)"),
    ("강남구", {"강남구"}, None),
    ("화성시 동탄", {"화성시 동탄"}, None),
])
def test_parent_of(sgg, names, want):
    assert chs.parent_of(sgg, names) == want


def _long(rows):
    return pd.DataFrame(rows, columns=chs.LONG_COLS)


def test_build_regions_and_lowest_units():
    long = _long([
        (1, "경기", "수원시", "경기 수원시", 2025, 100, 20.0, 1.0, 20.0, 1.0, ""),
        (1, "경기", "수원시 장안구", "경기 수원시 장안구", 2025, 50, 22.0, 1.0, 22.0, 1.0, ""),
        (1, "경기", "수원시 권선구", "경기 수원시 권선구", 2025, 50, 18.0, 1.0, 18.0, 1.0, ""),
        (1, "충남", "연기군", "충남 연기군", 2011, 50, 30.0, 1.0, 30.0, 1.0, ""),
    ])
    reg = chs.build_regions(long)
    agg = reg.set_index("region").is_agg
    assert agg["경기 수원시"] and not agg["경기 수원시 장안구"]
    assert reg.set_index("region").parent["경기 수원시 권선구"] == "경기 수원시"
    assert reg.set_index("region").parent["경기 수원시"] == ""      # 상위가 없으면 빈 문자열(NaN·"nan" 금지)
    assert reg.set_index("region").parent["충남 연기군"] == ""
    assert not reg.set_index("region").active["충남 연기군"]
    assert sorted(chs.lowest_units(reg)) == ["경기 수원시 권선구", "경기 수원시 장안구"]


def test_national_median_excludes_aggregates_and_rounds_half_up():
    long = _long([
        (1, "경기", "수원시", "경기 수원시", 2025, 1, 99.0, 1, 99.0, 1, ""),          # 합계 행 — 중앙값에서 빠져야 함
        (1, "경기", "수원시 장안구", "경기 수원시 장안구", 2025, 1, 48.7, 1, 48.7, 1, ""),
        (1, "경기", "수원시 권선구", "경기 수원시 권선구", 2025, 1, 48.8, 1, 48.8, 1, ""),
    ])
    med = chs.national_median(long, chs.build_regions(long))
    assert med.std_median.iloc[0] == 48.8      # (48.7+48.8)/2 = 48.75 → 48.8
    assert med.units.iloc[0] == 2


# ── 변화 ──
def test_change_z():
    assert chs.change_z(10.0, 1.0, 13.0, 1.0) == pytest.approx(3 / math.sqrt(2))
    assert chs.change_z(10.0, None, 13.0, 1.0) is None
    assert chs.change_z(10.0, 0.0, 13.0, 0.0) is None


def test_base_year_skips_non_comparable():
    assert chs.base_year(10, {2017, 2018, 2024}, "prev") == 2024
    assert chs.base_year(10, {2017, 2018}, "4y") == 2017          # 2018은 문항 변경으로 제외
    assert chs.base_year(23, {2019, 2021, 2023}, "prev") == 2023  # 2년 주기
    assert chs.base_year(44, {2018}, "4y") is None                 # 2019 이전 비교 제외


def test_significant_changes_direction_and_weak_values():
    ch = pd.DataFrame([
        (1, "A", "prev", 2024, 2025, 20.0, 25.0, 5.0, 3.0, False),   # 흡연 증가 → 악화
        (11, "A", "prev", 2024, 2025, 40.0, 45.0, 5.0, 3.0, False),  # 걷기 증가 → 개선
        (14, "A", "prev", 2024, 2025, 60.0, 65.0, 5.0, 3.0, False),  # 중립 지표 → 증가
        (1, "B", "prev", 2024, 2025, 20.0, 25.0, 5.0, 3.0, True),    # ** 값 → 제외
        (1, "C", "prev", 2024, 2025, 20.0, 21.0, 1.0, 0.5, False),   # 유의하지 않음 → 제외
    ], columns=["no", "region", "kind", "y0", "y1", "v0", "v1", "diff", "z", "weak"])
    s = chs.significant_changes(ch)
    assert s[["no", "region", "verdict"]].values.tolist() == [[1, "A", "악화"], [11, "A", "개선"], [14, "A", "증가"]]


# ── 시도 블록 ──
def _sido_table():
    years = [str(y) for y in chs.YEARS]
    t = {12: [None, None, "구분", None, None] + years + ["95% CI"]}
    rn = 13
    for sido, base in (("서울", 20.0), ("제주", None)):
        def row(a, b, c, v, ci=""):
            return [None, None, a, b, c] + [v] * len(years) + [ci]
        if base is None:
            t[rn] = row(sido, "N", "(명)", "#N/A"); t[rn + 1] = row(None, "전체", "(조율)", "#N/A")
            rn += 2
            continue
        t[rn] = row(sido, "N", "(명)", "21,913")
        t[rn + 1] = row(None, "전체", "(조율)", f"{base}(0.3)", "19.4-20.6")
        t[rn + 2] = row(None, None, "(표준화율)", f"{base + 1}(0.3)", "20.4-21.6")
        t[rn + 3] = row(None, "남", None, "35.0(0.6)", "33.8-36.2")
        t[rn + 4] = row(None, "70이상", None, "10.1(0.7)", "8.7-11.5")
        rn += 5
    return t


def test_sido_sheet_long_blocks_ci_and_na():
    v, ci, na = chs.sido_sheet_long(1, _sido_table())
    seoul = v[(v.sido == "서울") & (v.year == 2025)].set_index("group")
    assert seoul.loc["N", "est"] == 21913
    assert seoul.loc["전체", "est"] == 20.0 and seoul.loc["표준화", "est"] == 21.0
    assert seoul.loc["남", "se"] == 0.6 and "70이상" in seoul.index
    assert ci[(ci.sido == "서울") & (ci.group == "전체")].ci_lo.iloc[0] == 19.4
    assert v[v.sido == "제주"].empty and na == {"제주": 2 * len(chs.YEARS)}


def test_indicator_meta_reads_definition_rows():
    t = {3: [None, None, "10. 중강도 이상 신체활동 실천율", None, None, "정의", "최근 1주일 ..."],
         4: [None, None, None, None, None, "분자", "실천한 사람의 수"],
         5: [None, None, None, None, None, "분모", "조사대상 응답자 수"],
         6: [None, None, None, None, None, "단위", "%"],
         7: [None, None, None, None, None, "비고", "○ 2018년 결과 제외"]}
    m = chs.indicator_meta(t)
    assert m["title"] == "중강도 이상 신체활동 실천율" and m["분모"] == "조사대상 응답자 수" and "2018" in m["비고"]


def test_sheet_equal_detects_copied_sheet():
    a = {14: [None] * 6 + ["1.0(0.1)"], 15: [None] * 6 + ["2.0(0.1)"]}
    assert chs.sheet_equal(a, {k: list(v) for k, v in a.items()})
    assert not chs.sheet_equal(a, {14: [None] * 6 + ["1.0(0.1)"], 15: [None] * 6 + ["2.1(0.1)"]})


def test_sheet46_gap_rows():
    head = [None, "구분", None, "2022", None, None, "2024", None, None, "2025", None, None]
    t = {12: head, 13: [None] * 12,
         14: [None, "서울", "강남구", "900", "15.0(1.0)", "15.1(1.0)", None, None, None, None, None, None],
         15: [None, None, "강동구", "900", "16.0(1.0)", "16.1(1.0)", "900", "17.0(1.0)", "17.1(1.0)", "900", "18.0(1.0)", "18.1(1.0)"]}
    assert chs.sheet46_gap_rows(t) == 1


# ── 지도 코드 ──
def test_map_codes_alias_and_parent_fallback():
    regions = pd.DataFrame([
        ("서울 강남구", "서울", "강남구", "", False, 2008, 2025, True),
        ("인천 미추홀구", "인천", "미추홀구", "", False, 2008, 2025, True),
        ("경기 화성시", "경기", "화성시", "", True, 2008, 2025, True),
        ("경기 화성시 동탄", "경기", "화성시 동탄", "경기 화성시", False, 2022, 2025, True),
    ], columns=["region", "sido", "sgg", "parent", "is_agg", "first_year", "last_year", "active"])
    kostat = pd.DataFrame({"code": ["11230", "23030", "31240"], "name": ["강남구", "남구", "화성시"]})
    assert chs.map_codes(regions, kostat) == {"서울 강남구": ["11230"], "인천 미추홀구": ["23030"], "경기 화성시": ["31240"]}
    with pytest.raises(ValueError):
        chs.map_codes(regions, pd.DataFrame({"code": ["11999"], "name": ["없는구"]}))


def test_kostat_reference_has_251_units():
    k = pd.read_csv(ROOT / "data" / "reference" / "kostat2013_sgg.csv", dtype={"code": str})
    assert len(k) == 251 and k.code.str.len().eq(5).all()


# ── Python 시트 머리글 = Apps Script 머리글 ──
def test_sheet_headers_match_apps_script():
    src = (ROOT / "apps_script" / "Chs.gs").read_text(encoding="utf-8")
    m = re.search(r"const CHS_HEADERS = (\{.*?\});\n", src, re.DOTALL)
    assert m, "Chs.gs에 CHS_HEADERS(JSON 리터럴)가 없습니다"
    assert json.loads(m.group(1)) == chs.SHEET_HEADERS


def test_significance_uses_unrounded_z():
    # z = 2.7676/√2 = 1.95699… → 반올림하면 1.96이지만 유의가 아니다(리뷰 지적: 반올림 뒤 판정 금지)
    long = _long([
        (1, "서울", "강남구", "서울 강남구", 2024, 1, 10.0, 1.0, 10.0, 1.0, ""),
        (1, "서울", "강남구", "서울 강남구", 2025, 1, 12.7676, 1.0, 12.7676, 1.0, ""),
    ])
    ch = chs.changes(long, chs.build_regions(long))
    assert len(ch) == 1 and 1.955 < abs(ch.z.iloc[0]) < Z95_
    assert chs.significant_changes(ch).empty


def test_median_treats_parent_as_lowest_unit_in_years_before_subunits():
    # 화성시처럼 하위 지역이 2022년에 생긴 시는 2021년까지 최하위 단위로 중앙값에 들어가야 한다
    long = _long([
        (1, "경기", "화성시", "경기 화성시", 2021, 1, 50.0, 1, 50.0, 1, ""),
        (1, "경기", "수원시 장안구", "경기 수원시 장안구", 2021, 1, 10.0, 1, 10.0, 1, ""),
        (1, "경기", "수원시 권선구", "경기 수원시 권선구", 2021, 1, 20.0, 1, 20.0, 1, ""),
        (1, "경기", "화성시", "경기 화성시", 2025, 1, 99.0, 1, 99.0, 1, ""),
        (1, "경기", "화성시 서부", "경기 화성시 서부", 2025, 1, 30.0, 1, 30.0, 1, ""),
        (1, "경기", "화성시 동부", "경기 화성시 동부", 2025, 1, 40.0, 1, 40.0, 1, ""),
    ])
    med = chs.national_median(long, chs.build_regions(long)).set_index("year")
    assert med.loc[2021, "std_median"] == 20.0 and med.loc[2021, "units"] == 3
    assert med.loc[2025, "std_median"] == 35.0 and med.loc[2025, "units"] == 2


Z95_ = 1.96
