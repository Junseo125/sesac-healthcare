"""hc.regions 테스트 — 손으로 계산할 수 있는 작은 표로 확인한다 (Day08)"""
import pandas as pd
import pytest

from hc.regions import build_summary, clean_hospitals, clean_population, count_by_sgg, count_dup_keys, norm_sido, per_100k


@pytest.mark.parametrize("count, population, expected", [
    (50, 100000, 50.0),          # 10만 명에 50곳 → 그대로 50
    (234, 254840, 91.8),         # 한빛구 크기의 숫자
    (1, 300000, 0.3),            # 작은 값도 소수 첫째 자리
    (0, 50000, 0.0),             # 기관이 0곳이면 0
])
def test_per_100k_value(count, population, expected):
    assert per_100k(count, population) == expected


@pytest.mark.parametrize("population", [0, -5, None, float("nan")])
def test_per_100k_bad_population(population):
    with pytest.raises(ValueError):          # 분모가 0·음수·빈칸이면 멈춰야 한다
        per_100k(10, population)


def test_per_100k_series():
    out = per_100k(pd.Series([10, 20]), pd.Series([100000, 400000]))
    assert out.tolist() == [10.0, 5.0]
    with pytest.raises(ValueError):
        per_100k(pd.Series([10, 20]), pd.Series([100000, 0]))


@pytest.mark.parametrize("name, expected", [
    ("서울특별시", "서울"), ("강원특별자치도", "강원"), ("강원도", "강원"), (" 전북특별자치도 ", "전북"), ("경기", "경기"),
])
def test_norm_sido(name, expected):
    assert norm_sido(name) == expected


def test_norm_sido_unknown():
    with pytest.raises(ValueError):
        norm_sido("서울시")


def test_count_dup_keys():
    df = pd.DataFrame({"시도": ["서울", "서울", "부산"], "시군구명": ["한빛구", "한빛구", "한빛구"]})
    assert count_dup_keys(df, ["시도", "시군구명"]) == 2     # 서울 한빛구 두 줄
    assert count_dup_keys(df.drop_duplicates(), ["시도", "시군구명"]) == 0
    assert count_dup_keys(df, ["시군구명"]) == 3             # 이름만 보면 부산 한빛구까지 겹친다


def small_tables():
    """기관 6행(중복 1·공백 1·'명' 1·의원 500명 1)과 인구 6행(합계 2·지난달 1·공백 1)."""
    hosp = pd.DataFrame({
        "요양기호": ["S1", "S2", "S2", "S3", "S4", "S5"],
        "요양기관명": ["가의원", "나의원", "나의원", "다병원", "라의원", "마한의원"],
        "종별코드": ["31", "31", "31", "21", "31", "93"],
        "종별코드명": ["의원", "의원 ", "의원 ", "병원", "의원", "한의원"],
        "시도코드명": ["서울", "서울", "서울", "서울", "부산", "부산"],
        "시군구코드": ["110001", "110001", "110001", "110001", "210001", "210001"],
        "시군구코드명": ["한빛구", "한빛구", "한빛구", "한빛구", "한빛구", "한빛구"],
        "총의사수": ["1", "2명", "2명", "10", "500", None],
    })
    pop = pd.DataFrame({
        "시도명": ["전국", "서울특별시", "서울특별시", "서울특별시", "부산광역시", "부산광역시"],
        "시군구명": [None, None, "한빛구", "한빛구 ", None, "한빛구"],
        "총인구수": ["300,000", "200,000", "199,000", "200,000", "100,000", "100,000"],
        "기준월": ["2026-11", "2026-11", "2026-10", "2026-11", "2026-11", "2026-11"],
    })
    return hosp, pop


def test_clean_hospitals():
    hosp, _ = small_tables()
    clean, check = clean_hospitals(hosp)
    assert len(clean) == 5                                   # 완전 중복 1행 제거
    assert sorted(clean["종별코드명"].unique()) == ["병원", "의원", "한의원"]
    assert check["요양기호"].tolist() == ["S4"]              # 의원인데 500명 → 확인 목록
    assert int(clean["총의사수"].sum()) == 13                # 1 + 2 + 10 (500과 빈칸은 빠짐)


def test_summary_small():
    hosp, pop = small_tables()
    clean, _ = clean_hospitals(hosp)
    sgg = count_by_sgg(clean)
    assert sgg["시도코드명"].tolist() == ["부산", "서울"]      # 묶은 결과는 키 순서(가나다)
    assert sgg["기관수"].tolist() == [2, 3] and sgg["병원급이상"].tolist() == [0, 1]
    p = clean_population(pop)
    assert len(p) == 2 and count_dup_keys(p, ["시도", "시군구명"]) == 0
    s = build_summary(sgg, p)
    assert len(s) == len(sgg) == 2                           # 병합 뒤 행 수가 늘지도 줄지도 않는다
    assert s["시도"].tolist() == ["부산", "서울"]            # 부산 2곳/10만 = 2.0 이 서울 3곳/20만 = 1.5 보다 높다
    assert s["기관_10만명당"].tolist() == [2.0, 1.5] and s["전국순위"].tolist() == [1, 2]


def test_summary_stops_when_population_missing():
    hosp, pop = small_tables()
    clean, _ = clean_hospitals(hosp)
    p = clean_population(pop)
    with pytest.raises(ValueError):                          # 인구를 못 찾은 시군구가 있으면 조용히 넘어가지 않는다
        build_summary(count_by_sgg(clean), p[p["시도"] == "서울"])
