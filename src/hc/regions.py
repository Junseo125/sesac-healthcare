"""hc.regions — 지역 의료자원 집계 함수 (Day08, 서울헬스데이터랩 수업용)

병의원 현황(기관 한 곳이 한 행)과 시군구 인구표를 읽어 '인구 10만 명당 의료기관 수' 요약표를 만든다.
노트북 6교시와 같은 순서·같은 계산이라, 같은 원자료를 넣으면 같은 요약표가 나와야 한다(7교시 재현 체크).
"""
import pandas as pd

CODE_COLS = {"종별코드": str, "시도코드": str, "시군구코드": str, "우편번호": str, "개설일자": str}   # 글자로 읽을 번호 열
SMALL_KINDS = ["의원", "치과의원", "한의원"]
HOSPITAL_KINDS = ["상급종합병원", "종합병원", "병원"]
CAPITAL_AREA = ["서울", "인천", "경기"]
SIDO_SHORT = {"서울특별시": "서울", "부산광역시": "부산", "대구광역시": "대구", "인천광역시": "인천", "광주광역시": "광주",
              "대전광역시": "대전", "울산광역시": "울산", "세종특별자치시": "세종", "경기도": "경기", "강원특별자치도": "강원",
              "강원도": "강원", "충청북도": "충북", "충청남도": "충남", "전북특별자치도": "전북", "전라북도": "전북",
              "전라남도": "전남", "경상북도": "경북", "경상남도": "경남", "제주특별자치도": "제주"}


def norm_sido(name):
    """시도 정식 이름을 짧은 이름으로 바꾼다(앞뒤 공백 제거). 이미 짧은 이름이면 그대로. 모르는 이름은 ValueError."""
    key = str(name).strip()
    if key in SIDO_SHORT:
        return SIDO_SHORT[key]
    if key in SIDO_SHORT.values():
        return key
    raise ValueError(f"모르는 시도 이름: {name!r}")


def count_dup_keys(df, keys):
    """키 열(들)의 값이 겹치는 행 수를 센다. 0 이어야 1:1 로 합칠 수 있다."""
    return int(df.duplicated(list(keys), keep=False).sum())


def per_100k(count, population, digits=1):
    """인구 10만 명당 값 = count ÷ population × 100,000. 숫자 하나도, 열(Series)도 받는다.

    인구가 빈칸이거나 0 이하이면 조용히 이상한 값을 내지 않고 ValueError 로 멈춘다.
    """
    if isinstance(population, pd.Series):
        if population.isna().any() or (population <= 0).any():
            raise ValueError("인구(분모)에 빈칸이나 0 이하 값이 있습니다")
        return (count / population * 100000).round(digits)
    if population is None or population != population or population <= 0:
        raise ValueError(f"인구(분모)는 0보다 커야 합니다: {population!r}")
    return round(count / population * 100000, digits)


def read_hospitals(path):
    """병의원 현황 CSV 읽기 — CP949 글자표, 코드 열은 글자로(앞자리 0 보존)."""
    return pd.read_csv(path, encoding="cp949", dtype=CODE_COLS)


def clean_hospitals(hosp):
    """정제본과 확인 목록을 돌려준다: 완전 중복 제거 · 종별 공백 제거 · 의사 수 숫자화 · 의원급 100명 이상은 값 비움."""
    clean = hosp.drop_duplicates().copy()
    clean["종별코드명"] = clean["종별코드명"].str.strip()
    clean["총의사수"] = pd.to_numeric(clean["총의사수"].str.replace("명", ""), errors="coerce")
    suspect = clean["종별코드명"].isin(SMALL_KINDS) & (clean["총의사수"] >= 100)
    check = clean.loc[suspect, ["요양기호", "요양기관명", "종별코드명", "시도코드명", "시군구코드명", "총의사수"]].sort_values("요양기호")
    check["총의사수"] = check["총의사수"].astype(int)
    clean.loc[suspect, "총의사수"] = float("nan")
    clean["총의사수"] = clean["총의사수"].astype("Int64")
    clean["수도권"] = clean["시도코드명"].isin(CAPITAL_AREA)
    return clean, check


def count_by_sgg(clean):
    """시군구 집계표(분자): 기관수 · 의사수 · 병원급이상. 키는 시도 + 시군구코드 + 시군구 이름."""
    work = clean.copy()
    work["병원급"] = work["종별코드명"].isin(HOSPITAL_KINDS)
    sgg = work.groupby(["시도코드명", "시군구코드", "시군구코드명"], as_index=False).agg(
        기관수=("요양기호", "size"), 의사수=("총의사수", "sum"), 병원급이상=("병원급", "sum"))
    sgg["의사수"] = sgg["의사수"].astype(int)
    return sgg


def clean_population(pop, month=None):
    """인구표(분모) 다듬기: 합계 행 제외 · 공백 제거 · 쉼표 숫자 → 숫자 · 시도 짧은 이름 · 한 달만(기본: 가장 최근 달)."""
    p = pop[pop["시군구명"].notna()].copy()
    p["시군구명"] = p["시군구명"].str.strip()
    p["인구"] = pd.to_numeric(p["총인구수"].str.replace(",", ""))
    p["시도"] = p["시도명"].map(norm_sido)
    month = month or p["기준월"].max()
    p = p[p["기준월"] == month]
    if count_dup_keys(p, ["시도", "시군구명"]) > 0:
        raise ValueError("인구표의 키(시도 + 시군구)가 겹칩니다")
    return p[["시도", "시군구명", "인구", "기준월"]]


def build_summary(sgg, p):
    """분자(시군구 집계표)와 분모(다듬은 인구표)를 1:1 로 합쳐 10만 명당 값과 전국 순위를 붙인다."""
    m = sgg.merge(p[["시도", "시군구명", "인구"]], left_on=["시도코드명", "시군구코드명"], right_on=["시도", "시군구명"],
                  how="left", validate="one_to_one", indicator=True)
    lost = m[m["_merge"] != "both"]
    if len(lost) > 0:
        raise ValueError(f"인구를 못 찾은 시군구 {len(lost)}곳: {lost['시군구코드명'].tolist()[:5]}")
    m["기관_10만명당"] = per_100k(m["기관수"], m["인구"])
    m["의사_10만명당"] = per_100k(m["의사수"], m["인구"])
    m["전국순위"] = m["기관_10만명당"].rank(ascending=False, method="min").astype(int)
    m["시군구"] = m["시군구명"]
    cols = ["시도", "시군구", "시군구코드", "기관수", "의사수", "병원급이상", "인구", "기관_10만명당", "의사_10만명당", "전국순위"]
    return m[cols].sort_values(["전국순위", "시군구코드"]).reset_index(drop=True)
