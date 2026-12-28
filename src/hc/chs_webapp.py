"""hc.chs_webapp — 지역사회건강조사(CHS) 2025 원본 엑셀을 대시보드용 표로 바꾸는 함수 모음.

원본(data/raw/chs/2025/*.xlsx)은 읽기만 한다. openpyxl은 33MB짜리 DATA 시트에서 너무 느려서
xlsx(zip) 안의 XML을 표준 라이브러리 iterparse로 직접 읽는다(전체 약 10초).

원칙(분석표 data/raw/chs/2025/analysis.md):
- 시군구 값은 sgg_behavior.xlsx의 DATA 시트만 쓴다(지표별 시트 23·24·46번 오류 회피).
- 지역 비교는 표준화율(2005년 추계인구 기준 연령표준화). 전국 대푯값 = 최하위 시군구 표준화율의 중앙값.
- 31–33·39–41번은 시군구 단위로 공표하지 않으므로 시도 단위로만 쓴다.
- 문항 변경으로 '연도비교 시 제외'된 해는 추세·변화 계산에서 뺀다.
- 값 끝의 * / ** 는 변동계수 25–50% / 50% 이상. ** 값은 순위·변화 판정에서 뺀다.
"""
from __future__ import annotations

import hashlib
import math
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pandas as pd

YEARS = list(range(2008, 2026))
LATEST = 2025
Z95 = 1.96

# ───────────────────────────── 지표 사전 ─────────────────────────────
# no, 시도 시트명, DATA 시트 name_kor, 짧은 이름, 영역, 방향(+1 높을수록 나쁨 · -1 높을수록 좋음 · 0 중립),
# 시군구 공표 여부, 비교 가능 시작 연도, 비교에서 뺄 연도, 해석 주의(대시보드용 짧은 문장)
_IND = [
    (1, "1.현재흡연", "현재흡연율", "현재흡연", "흡연", 1, True, 2008, (), ""),
    (2, "2.남자흡연", "남자 현재흡연율", "남자 현재흡연", "흡연", 1, True, 2008, (), "남자만 대상"),
    (3, "3.담배제품사용", "담배제품 현재사용률", "담배제품 사용", "흡연", 1, True, 2019, (), "2019년 신규"),
    (4, "4.남자담배제품사용", "남자 담배제품 현재사용률", "남자 담배제품 사용", "흡연", 1, True, 2019, (), "2019년 신규 · 남자만 대상"),
    (5, "5.금연시도", "담배제품 현재사용자의 금연시도율", "금연시도", "흡연", -1, True, 2020, (), "2020년 문항 변경으로 이전 연도 비교 제외"),
    (6, "6.간접흡연", "담배제품 현재 미사용자의 직장실내 간접흡연 노출률", "직장 간접흡연", "흡연", 1, True, 2020, (),
     "2020년 문항 변경 · 시군구 변동계수 경고가 많음"),
    (7, "7.월간음주", "월간음주율", "월간음주", "음주", 1, True, 2008, (), ""),
    (8, "8.고위험음주", "고위험음주율", "고위험음주", "음주", 1, True, 2008, (), ""),
    (9, "9.음주자의고위험음주", "연간음주자의 고위험음주율", "음주자 고위험음주", "음주", 1, True, 2008, (), "분모 = 최근 1년 음주자"),
    (10, "10.중강도이상", "중강도 이상 신체활동 실천율", "중강도 신체활동", "신체활동", -1, True, 2009, (2018,), "2018년 문항 변경으로 2018년 비교 제외"),
    (11, "11.걷기실천", "걷기 실천율", "걷기 실천", "신체활동", -1, True, 2008, (), ""),
    (12, "12.건강생활", "건강생활실천율", "건강생활실천", "신체활동", -1, True, 2008, (), "금연·절주·걷기를 모두 실천"),
    (13, "13.비만율", "비만율(자가보고)_비만", "비만(자가보고)", "비만·영양", 1, True, 2008, (2018,),
     "2019년 미조사 · 2018년 신체계측 병행으로 비교 주의"),
    (14, "14.체중조절", "연간 체중조절 시도율", "체중조절 시도", "비만·영양", 0, True, 2008, (), "높고 낮음의 좋고 나쁨이 정해져 있지 않음"),
    (15, "15.아침식사", "아침 식사 실천율", "아침식사 실천", "비만·영양", -1, True, 2019, (), "2019년 문항 변경으로 이전 연도 비교 제외"),
    (16, "16.영양표시", "영양표시 활용률", "영양표시 활용", "비만·영양", -1, True, 2014, (), "분모 = 영양표시를 읽는 사람"),
    (17, "17.스트레스", "스트레스 인지율", "스트레스 인지", "정신건강", 1, True, 2008, (), ""),
    (18, "18.우울감", "연간 우울감 경험률", "우울감 경험", "정신건강", 1, True, 2008, (), ""),
    (19, "19.우울증상", "우울증상유병률", "우울증상 유병", "정신건강", 1, True, 2017, (), "2017년 신규 · 시군구 변동계수 경고가 많음"),
    (20, "20.저작불편", "저작불편호소율(65세 이상)", "저작불편(65세+)", "구강건강", 1, True, 2008, (), "65세 이상만 대상"),
    (21, "21.칫솔질", "어제 점심식사 후 칫솔질 실천율", "점심 후 칫솔질", "구강건강", -1, True, 2014, (),
     "2014년 이전 비교 제외 · 2020년 문항 변경으로 2019→2020 비교 주의"),
    (22, "22.건강인지", "주관적 건강인지율", "주관적 건강인지", "건강인지", -1, True, 2008, (), "'매우 좋음·좋음' 응답 분율"),
    (23, "23.손씻기", "외출 후 손 씻기 실천율", "외출 후 손씻기", "감염예방", -1, True, 2013, (), "2년 주기 조사 · 원본 지표 시트 오류로 DATA 값 사용"),
    (24, "24.비누사용", "비누, 손 세정제 사용률", "비누·세정제 사용", "감염예방", -1, True, 2013, (), "2년 주기 조사 · 원본 지표 시트 오류로 DATA 값 사용"),
    (25, "25.운전자석벨트", "운전자석 안전벨트 착용률", "운전석 안전벨트", "안전", -1, True, 2008, (), "분모 = 자동차 운전자"),
    (26, "26.뒷좌석벨트", "동승차량 뒷좌석 안전벨트 착용률", "뒷좌석 안전벨트", "안전", -1, True, 2014, (), "2014년 신규"),
    (27, "27.음주운전", "자동차 또는 오토바이 운전자의 연간음주운전경험률", "음주운전 경험", "안전", 1, True, 2009, (),
     "시군구 변동계수 경고가 가장 많음(2025년 표준화율 176건)"),
    (28, "28.혈압인지", "혈압수치 인지율", "혈압수치 인지", "고혈압", -1, True, 2011, (), "2011년 신규 · 2012·2015년 미조사"),
    (29, "29.고혈압진단", "고혈압 진단 경험률_30", "고혈압 진단(30세+)", "고혈압", 1, True, 2008, (),
     "진단 경험률은 유병과 발견(검진) 수준을 함께 반영"),
    (30, "30.고혈압치료", "고혈압 진단 경험자의 치료율_30", "고혈압 치료", "고혈압", -1, True, 2008, (), "분모 = 고혈압 진단 30세 이상"),
    (31, "31.고혈압남자흡연", "고혈압 진단 경험자(30세이상)의 남자현재흡연율", "고혈압 진단자 남자흡연", "고혈압", 1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (32, "32.고혈압고위험음주", "고혈압 진단 경험자(30세이상)의 고위험음주율", "고혈압 진단자 고위험음주", "고혈압", 1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (33, "33.고혈압걷기실천", "고혈압 진단 경험자(30세이상)의 걷기실천율", "고혈압 진단자 걷기", "고혈압", -1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (34, "34.혈당인지", "혈당수치 인지율", "혈당수치 인지", "당뇨병", -1, True, 2011, (), "2011년 신규 · 2012·2015년 미조사"),
    (35, "35.당뇨병진단", "당뇨병 진단 경험률_30", "당뇨병 진단(30세+)", "당뇨병", 1, True, 2008, (),
     "진단 경험률은 유병과 발견(검진) 수준을 함께 반영"),
    (36, "36.당뇨병치료", "당뇨병 진단 경험자의 치료율_30", "당뇨병 치료", "당뇨병", -1, True, 2009, (), "2008년은 산출식이 달라 비교 제외"),
    (37, "37.안질환검사", "연간 당뇨성 안질환 합병증검사 수진율_30", "당뇨 안질환 검사", "당뇨병", -1, True, 2008, (), "분모 = 당뇨병 진단 30세 이상"),
    (38, "38.신장질환검사", "연간 당뇨성 신장질환 합병증검사 수진율_30", "당뇨 신장질환 검사", "당뇨병", -1, True, 2011, (),
     "2008–2010년 비교 제외 · 분모 = 당뇨병 진단 30세 이상"),
    (39, "39.당뇨병남자흡연", "당뇨병 진단 경험자(30세이상)의 남자현재흡연율", "당뇨병 진단자 남자흡연", "당뇨병", 1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (40, "40.당뇨병고위험음주", "당뇨병 진단 경험자(30세이상)의 고위험음주율", "당뇨병 진단자 고위험음주", "당뇨병", 1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (41, "41.당뇨병걷기실천", "당뇨병 진단 경험자(30세이상)의 걷기실천율", "당뇨병 진단자 걷기", "당뇨병", -1, False, 2008, (),
     "분모가 작아 시도 단위로만 공표"),
    (42, "42.뇌졸중인지", "뇌졸중(중풍) 조기증상 인지율", "뇌졸중 조기증상 인지", "심뇌혈관", -1, True, 2017, (), "2017년 신규"),
    (43, "43.심근경색인지", "심근경색증 조기증상 인지율", "심근경색 조기증상 인지", "심뇌혈관", -1, True, 2017, (), "2017년 신규"),
    (44, "44.미충족의료", "연간 미충족의료율(병의원)", "미충족의료", "의료이용", 1, True, 2019, (), "2019년 문항 변경으로 이전 연도 비교 제외"),
    (45, "45.예방접종", "연간 인플루엔자 예방접종률", "독감 예방접종", "감염예방", -1, True, 2008, (), ""),
    (46, "46.보건기관", "연간 보건기관 이용률", "보건기관 이용", "의료이용", 0, True, 2009, (),
     "2020·2021년 코로나19로 중단 · 2023년 미조사 · 높고 낮음의 좋고 나쁨이 정해져 있지 않음"),
]
INDICATORS = [dict(zip(["no", "sheet", "data_name", "short", "domain", "direction", "sgg", "from_year", "exclude", "caution"], r))
              for r in _IND]
IND_BY_NO = {d["no"]: d for d in INDICATORS}
IND_BY_DATA_NAME = {d["data_name"]: d["no"] for d in INDICATORS}
DOMAINS = ["흡연", "음주", "신체활동", "비만·영양", "정신건강", "구강건강", "건강인지", "감염예방", "안전",
           "고혈압", "당뇨병", "심뇌혈관", "의료이용"]
SIDO_ORDER = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기", "강원",
              "충북", "충남", "전북", "전남", "경북", "경남", "제주"]
# 시도 시트 성·연령 그룹 표시 순서
GROUP_ORDER = ["N", "전체", "표준화", "남", "여", "19-29", "30-39", "40-49", "50-59", "60-69", "70이상",
               "65-69", "70-74", "75-79", "80이상"]


def comparable(no: int, year: int) -> bool:
    """그 지표의 그 연도 값을 추세·변화 비교에 써도 되는가(원본 비고의 '연도비교 시 제외' 반영)."""
    d = IND_BY_NO[no]
    return year >= d["from_year"] and year not in d["exclude"]


# ───────────────────────────── 값 파싱 ─────────────────────────────
CELL_RE = re.compile(r"^\s*(?P<est>-?\d+(?:\.\d+)?)\s*\(\s*(?P<se>\d+(?:\.\d+)?)\s*\)\s*(?P<cv>\*{0,2})\s*$")
MISSING = {None, "", ".", "-", "#N/A", "N/A"}


def parse_cell(v):
    """'19.8(1.3)*' → (19.8, 1.3, '*'). 결측·형식 밖 값은 (None, None, '')."""
    if v is None:
        return None, None, ""
    s = str(v).strip()
    if s in MISSING:
        return None, None, ""
    m = CELL_RE.match(s)
    if not m:
        return None, None, ""
    return float(m.group("est")), float(m.group("se")), m.group("cv")


def parse_n(v):
    """'2,737' → 2737. 결측은 None."""
    if v is None:
        return None
    s = str(v).strip().replace(",", "")
    if s in MISSING:
        return None
    try:
        return int(float(s))
    except ValueError:
        return None


def parse_ci(v):
    """'13.5-14.5' → (13.5, 14.5)."""
    if v is None:
        return None, None
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)\s*-\s*(-?\d+(?:\.\d+)?)\s*$", str(v))
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)


def fmt_cell(est, se, cv=""):
    """(19.8, 1.3, '*') → '19.8(1.3)*' — 시트에 원본과 같은 모양으로 쓴다."""
    if est is None or (isinstance(est, float) and math.isnan(est)):
        return ""
    se_s = "" if se is None or (isinstance(se, float) and math.isnan(se)) else f"({se:.1f})"
    return f"{est:.1f}{se_s}{cv or ''}"


# ───────────────────────────── 빠른 xlsx 읽기 ─────────────────────────────
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_RNS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col_index(ref: str) -> int:
    n = 0
    for ch in ref:
        if ch.isalpha():
            n = n * 26 + ord(ch.upper()) - 64
        else:
            break
    return n - 1


class Xlsx:
    """xlsx 하나를 열어 시트 이름 → 행 목록을 준다(값은 글자 그대로, 빈 칸은 None)."""

    def __init__(self, path):
        self.path = Path(path)
        self.zip = zipfile.ZipFile(self.path)
        wb = ET.fromstring(self.zip.read("xl/workbook.xml"))
        rels = ET.fromstring(self.zip.read("xl/_rels/workbook.xml.rels"))
        target = {r.get("Id"): r.get("Target") for r in rels}
        self.sheets = {}
        for s in wb.iter(_NS + "sheet"):
            t = target[s.get(_RNS + "id")].lstrip("/")
            self.sheets[s.get("name")] = t if t.startswith("xl/") else "xl/" + t
        self._shared = None

    @property
    def shared(self):
        if self._shared is None:
            self._shared = []
            if "xl/sharedStrings.xml" in self.zip.namelist():
                for _, el in ET.iterparse(self.zip.open("xl/sharedStrings.xml")):
                    if el.tag == _NS + "si":
                        self._shared.append("".join(t.text or "" for t in el.iter(_NS + "t")))
                        el.clear()
        return self._shared

    def rows(self, sheet: str):
        """(행 번호, [값...]) 를 차례로 낸다. 값이 하나도 없는 행은 원본에 없으면 건너뛴다."""
        ss = self.shared
        for _, el in ET.iterparse(self.zip.open(self.sheets[sheet])):
            if el.tag != _NS + "row":
                continue
            cells = {}
            for c in el.findall(_NS + "c"):
                t, v = c.get("t"), c.find(_NS + "v")
                if t == "s" and v is not None:
                    val = ss[int(v.text)]
                elif t == "inlineStr":
                    val = "".join(x.text or "" for x in c.iter(_NS + "t"))
                elif v is not None:
                    val = v.text
                else:
                    val = None
                cells[_col_index(c.get("r"))] = val
            width = max(cells) + 1 if cells else 0
            yield int(el.get("r")), [cells.get(i) for i in range(width)]
            el.clear()

    def table(self, sheet: str) -> dict[int, list]:
        return dict(self.rows(sheet))


def sha256(path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


# ───────────────────────────── 시군구(DATA 시트) ─────────────────────────────
LONG_COLS = ["no", "sido", "sgg", "region", "year", "n", "crude", "crude_se", "std", "std_se", "cv"]


def data_sheet_long(header: list, rows: list[list]) -> pd.DataFrame:
    """DATA 시트(머리글 + 행) → 긴 형식. name_kor가 빈 행은 버리고, 사전에 없는 지표 이름은 오류."""
    idx = {h: i for i, h in enumerate(header)}
    for key in ("name_kor", "city_semi", "SIGNGU_NM"):
        if key not in idx:
            raise ValueError(f"DATA 시트에 {key} 열이 없습니다")
    out = []
    unknown = set()
    for r in rows:
        def get(k, r=r):
            return r[idx[k]] if idx[k] < len(r) else None

        name = get("name_kor")
        if name is None or str(name).strip() == "":
            continue
        no = IND_BY_DATA_NAME.get(str(name).strip())
        if no is None:
            unknown.add(name)
            continue
        sido, sgg = str(get("city_semi")).strip(), str(get("SIGNGU_NM")).strip()
        for y in YEARS:
            yy = f"{y % 100:02d}"
            n = parse_n(get(f"n_{yy}")) if f"n_{yy}" in idx else None
            c, cse, _ = parse_cell(get(f"me{yy}")) if f"me{yy}" in idx else (None, None, "")
            s, sse, cv = parse_cell(get(f"s_me{yy}")) if f"s_me{yy}" in idx else (None, None, "")
            if c is None and s is None:
                continue
            out.append((no, sido, sgg, f"{sido} {sgg}", y, n, c, cse, s, sse, cv))
    if unknown:
        raise ValueError(f"지표 사전에 없는 DATA 지표 이름: {sorted(unknown)}")
    return pd.DataFrame(out, columns=LONG_COLS)


def read_sgg_long(path) -> pd.DataFrame:
    x = Xlsx(path)
    rows = [r for _, r in x.rows("DATA")]
    return data_sheet_long(rows[0], rows[1:])


# ───────────────────────────── 지역 계층 ─────────────────────────────
def parent_of(sgg: str, names: set[str]) -> str | None:
    """같은 시도 안의 이름 목록에서 상위(합계) 지역을 찾는다.
    '수원시 장안구' → '수원시', '청주시 상당구' → '청주시(통합 후)', '(통합 전) 청주시 상당구' → '청주시(통합 전)'."""
    if sgg.startswith("(통합 전) "):
        base = sgg[len("(통합 전) "):].split(" ")[0]
        cand = [f"{base}(통합 전)"]
    elif " " in sgg:
        base = sgg.split(" ")[0]
        cand = [base, f"{base}(통합 후)"]
    else:
        return None
    for c in cand:
        if c in names:
            return c
    return None


def build_regions(long: pd.DataFrame) -> pd.DataFrame:
    """지역 목록: region, sido, sgg, parent(region), is_agg, first_year, last_year, active(최신 연도 값 있음)."""
    base = long.groupby(["region", "sido", "sgg"], sort=False).year.agg(["min", "max"]).reset_index()
    names_by_sido = base.groupby("sido").sgg.apply(set).to_dict()
    # 리스트로 계산한다: None이 섞인 열을 거치면 NaN이 되어 "경기 nan" 같은 값이 생긴다.
    parent_sgg = [parent_of(s, names_by_sido[d]) for d, s in zip(base.sido, base.sgg)]
    base["parent"] = [f"{d} {p}" if isinstance(p, str) and p else "" for d, p in zip(base.sido, parent_sgg)]
    parents = set(base.parent) - {""}
    base["is_agg"] = base.region.isin(parents)
    base = base.rename(columns={"min": "first_year", "max": "last_year"})
    base["active"] = base.last_year == LATEST
    order = {s: i for i, s in enumerate(SIDO_ORDER)}
    base["_o"] = base.sido.map(order)
    base = base.sort_values(["_o"], kind="stable").drop(columns=["_o"]).reset_index(drop=True)
    return base[["region", "sido", "sgg", "parent", "is_agg", "first_year", "last_year", "active"]]


def lowest_units(regions: pd.DataFrame, year: int = LATEST) -> list[str]:
    """그 해 값이 있는 최하위(합계가 아닌) 지역 — 중앙값·순위의 대상(2025년 258곳)."""
    r = regions[(~regions.is_agg) & (regions.first_year <= year) & (regions.last_year >= year)]
    return r.region.tolist()


# ───────────────────────────── 중앙값·변화 ─────────────────────────────
def aggregate_rows(long: pd.DataFrame, regions: pd.DataFrame) -> pd.Series:
    """행마다 '그 해의 합계 행인가'. 하위 지역이 그 해(지표 기준)에 값이 있을 때만 상위 시를 합계로 본다.
    화성시(하위 지역 2022~)·남양주시(2019~)는 그 전 해에는 최하위 단위로 중앙값에 들어간다."""
    parent = dict(zip(regions.region, regions.parent))
    child_years = {(parent[r], no, y) for r, no, y in zip(long.region, long.no, long.year) if parent.get(r)}
    return pd.Series([(r, no, y) in child_years for r, no, y in zip(long.region, long.no, long.year)], index=long.index)


def national_median(long: pd.DataFrame, regions: pd.DataFrame) -> pd.DataFrame:
    """지표·연도별 최하위 시군구의 표준화율·조율 중앙값(질병관리청 '전국 대푯값'과 같은 정의)."""
    d = long[~aggregate_rows(long, regions)]
    g = d.groupby(["no", "year"])
    m = g.agg(std_median=("std", "median"), crude_median=("crude", "median"), units=("std", "count")).reset_index()
    for c in ("std_median", "crude_median"):
        m[c] = m[c].map(lambda v: _round_half_up(v, 1))
    return m


def _round_half_up(v, d=1):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return float("nan")
    q = 10 ** d
    return math.floor(v * q + 0.5 + 1e-9) / q


def change_z(v0, se0, v1, se1):
    """두 해 추정치 차이의 z = (v1 - v0) / sqrt(se0² + se1²). SE가 없거나 0이면 None(독립 표본 가정)."""
    if None in (v0, se0, v1, se1) or any(isinstance(x, float) and math.isnan(x) for x in (v0, se0, v1, se1)):
        return None
    den = math.sqrt(se0 ** 2 + se1 ** 2)
    return None if den == 0 else (v1 - v0) / den


def base_year(no: int, years_with_value: set[int], kind: str) -> int | None:
    """변화 기준 연도. 'prev' = 최신 직전의 비교 가능한 조사 연도, '4y' = 2021년 이하 중 가장 가까운 비교 가능 연도."""
    cand = sorted(y for y in years_with_value if y < LATEST and comparable(no, y))
    if kind == "prev":
        return cand[-1] if cand else None
    if kind == "4y":
        c = [y for y in cand if y <= LATEST - 4]
        return c[-1] if c else None
    raise ValueError(kind)


def changes(long: pd.DataFrame, regions: pd.DataFrame) -> pd.DataFrame:
    """시군구 공표 지표 × 최하위 지역(2025 활성)의 표준화율 변화 — 직전 조사연도 대비, 4년 전 대비.
    ** 값(변동계수 50% 이상)이 끼면 판정하지 않는다."""
    units = set(lowest_units(regions))
    d = long[long.region.isin(units) & long.no.isin([i["no"] for i in INDICATORS if i["sgg"]])]
    out = []
    for (no, region), g in d.groupby(["no", "region"], sort=False):
        by = {int(r.year): r for r in g.itertuples()}
        if LATEST not in by or not comparable(no, LATEST):
            continue
        r1 = by[LATEST]
        for kind in ("prev", "4y"):
            y0 = base_year(no, {y for y, r in by.items() if r.std == r.std and r.std is not None}, kind)
            if y0 is None:
                continue
            r0 = by[y0]
            z = change_z(r0.std, r0.std_se, r1.std, r1.std_se)
            weak = "**" in (r0.cv or "") or "**" in (r1.cv or "")
            # z는 반올림하지 않고 둔다: 판정(|z| ≥ 1.96)은 원값으로, 반올림은 시트에 쓸 때만
            out.append((no, region, kind, y0, LATEST, r0.std, r1.std, round(r1.std - r0.std, 1), z, weak))
    cols = ["no", "region", "kind", "y0", "y1", "v0", "v1", "diff", "z", "weak"]
    return pd.DataFrame(out, columns=cols)


def significant_changes(ch: pd.DataFrame) -> pd.DataFrame:
    """|z| ≥ 1.96 이고 ** 값이 끼지 않은 변화에 '악화/개선/변화'를 붙인다(지표 방향 기준)."""
    s = ch[(ch.z.abs() >= Z95) & (~ch.weak)].copy()

    def verdict(r):
        d = IND_BY_NO[r.no]["direction"]
        if d == 0:
            return "증가" if r["diff"] > 0 else "감소"
        return "악화" if r["diff"] * d > 0 else "개선"

    s["verdict"] = [verdict(r) for _, r in s.iterrows()]   # 빈 표에서도 동작(apply는 빈 표에서 DataFrame을 돌려준다)
    return s.reset_index(drop=True)


# ───────────────────────────── 시도 × 성·연령 ─────────────────────────────
SIDO_COLS = ["no", "sido", "group", "year", "est", "se"]


def sido_sheet_long(no: int, table: dict[int, list]) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """시도 지표 시트 하나 → (긴 형식 값, 2025 95% CI, 시도별 '#N/A' 셀 수).
    블록: 시도명 행(N) → 전체(조율) → (표준화율) → 남·여 → 연령대. 지표마다 블록 행 수가 다르다."""
    head_rn = next(rn for rn, r in table.items() if "구분" in [str(x).strip() if x is not None else "" for x in r])
    head = table[head_rn]
    year_col = {}
    ci_col = None
    for i, h in enumerate(head):
        hs = str(h).strip() if h is not None else ""
        if re.fullmatch(r"20\d\d", hs):
            year_col[int(hs)] = i
        elif hs.replace(" ", "") == "95%CI":
            ci_col = i
    first_year_col = min(year_col.values())
    label_cols = list(range(first_year_col))
    sido_col = next(i for i, h in enumerate(head) if h is not None and str(h).strip() == "구분")
    vals, cis = [], []
    na_cells: dict[str, int] = {}
    sido = None
    for rn in sorted(table):
        if rn <= head_rn:
            continue
        r = table[rn] + [None] * (len(head) - len(table[rn]))
        labels = [str(r[i]).strip() if r[i] is not None and str(r[i]).strip() != "" else None for i in label_cols]
        if labels[sido_col] in SIDO_ORDER:
            sido = labels[sido_col]
        tail = [x for x in labels[sido_col + 1:] if x]
        if sido is None or not tail:
            continue
        if tail[0] == "N":
            group = "N"
        elif tail[0] == "전체":
            group = "전체"
        elif tail[0] == "(표준화율)":
            group = "표준화"
        elif tail[0] in GROUP_ORDER:
            group = tail[0]
        else:
            continue
        for y, ci in year_col.items():
            v = r[ci]
            if v is not None and str(v).strip() == "#N/A":
                na_cells[sido] = na_cells.get(sido, 0) + 1
            if group == "N":
                n = parse_n(v)
                if n is not None:
                    vals.append((no, sido, group, y, float(n), None))
            else:
                est, se, _ = parse_cell(v)
                if est is not None:
                    vals.append((no, sido, group, y, est, se))
        if ci_col is not None and group != "N":
            lo, hi = parse_ci(r[ci_col])
            if lo is not None:
                cis.append((no, sido, group, LATEST, lo, hi))
    return (pd.DataFrame(vals, columns=SIDO_COLS),
            pd.DataFrame(cis, columns=["no", "sido", "group", "year", "ci_lo", "ci_hi"]), na_cells)


def indicator_meta(table: dict[int, list]) -> dict:
    """지표 시트 3–7행의 이름·정의·분자·분모·단위·비고."""
    out = {"title": "", "정의": "", "분자": "", "분모": "", "단위": "", "비고": ""}
    for rn in range(3, 8):
        r = [x for x in table.get(rn, []) if x is not None and str(x).strip() != ""]
        for i, x in enumerate(r):
            xs = str(x).strip()
            if xs in out and i + 1 < len(r):
                out[xs] = re.sub(r"\s+", " ", str(r[i + 1])).strip() if xs != "비고" else str(r[i + 1]).strip()
        if rn == 3 and r:
            out["title"] = re.sub(r"^\d+\.\s*", "", re.sub(r"\s+", " ", str(r[0]))).strip()
    return out


def read_sido(paths) -> tuple[pd.DataFrame, pd.DataFrame, dict, dict]:
    """시도 파일 두 개 → (값, 2025 CI, 지표 메타, 시트별 '#N/A' 셀 수)."""
    vals, cis, meta, na = [], [], {}, {}
    for p in paths:
        x = Xlsx(p)
        for d in INDICATORS:
            if d["sheet"] not in x.sheets:
                continue
            t = x.table(d["sheet"])
            v, c, n_na = sido_sheet_long(d["no"], t)
            vals.append(v)
            cis.append(c)
            meta[d["no"]] = indicator_meta(t)
            for s, k in n_na.items():
                na[f"{Path(p).name}:{d['sheet']}:{s}"] = k
    missing = [d["no"] for d in INDICATORS if d["no"] not in meta]
    if missing:
        raise ValueError(f"시도 파일에서 찾지 못한 지표: {missing}")
    return pd.concat(vals, ignore_index=True), pd.concat(cis, ignore_index=True), meta, na


# ───────────────────────────── 원본 품질 점검 ─────────────────────────────
def sheet_equal(a: dict[int, list], b: dict[int, list], from_row: int = 14) -> bool:
    """두 지표 시트의 값 영역(14행부터)이 셀 단위로 같은가(분석표 Q1)."""
    ka = [rn for rn in a if rn >= from_row]
    if ka != [rn for rn in b if rn >= from_row]:
        return False
    return all([x for x in a[rn][6:]] == [x for x in b[rn][6:]] for rn in ka)


def sheet46_gap_rows(table: dict[int, list]) -> int:
    """시군구 46번 시트에서 2022년 조율은 있는데 2024·2025년 조율이 비어 있는 지역 행 수(분석표 Q2).
    연도 머리글은 병합 셀이라 그 연도의 N 열에 있고, 조율은 바로 오른쪽 열이다."""
    head_rn = next(rn for rn, r in table.items() if "구분" in [str(x).strip() if x is not None else "" for x in r])
    col = {int(str(h).strip()): i for i, h in enumerate(table[head_rn]) if h is not None and re.fullmatch(r"20\d\d", str(h).strip())}

    def val(r, y):
        j = col[y] + 1
        return r[j] if j < len(r) and r[j] is not None and str(r[j]).strip() != "" else None

    return sum(1 for rn, r in table.items() if rn > head_rn + 1 and val(r, 2022) and not val(r, 2024) and not val(r, 2025))


def official_medians(pdf_path) -> dict[str, list]:
    """요약 PDF 8–9쪽 '258개 시·군·구 중앙값' 표 → {지표명: [2016..2025 값]}. 값이 '-'면 None."""
    import pymupdf

    doc = pymupdf.open(pdf_path)
    out = {}
    for p in range(len(doc)):
        text = doc[p].get_text()
        if "258개 시·군·구 중앙값" not in text or "지표명" not in text:
            continue
        toks = [t.strip() for t in text.split("\n")]
        try:
            i = toks.index("지표명")
        except ValueError:
            continue
        if toks[i + 1] != "258개 시·군·구 중앙값":   # 11쪽 '중앙값·최댓값·격차' 표는 모양이 달라 뺀다
            continue
        start = toks.index("2025", i) + 1
        name, nums = [], []
        for t in toks[start:]:
            if t.startswith(("[", "전국 분석")):
                break
            if re.fullmatch(r"-|\d+(?:\.\d+)?", t):
                nums.append(None if t == "-" else float(t))
                if len(nums) == 10:
                    out[re.sub(r"\s+", "", "".join(name))] = nums
                    name, nums = [], []
            elif t:
                if nums:
                    name, nums = [], []
                name.append(t)
    return out


def _norm(s: str) -> str:
    return re.sub(r"[\s·,]", "", s)


def compare_official(med: pd.DataFrame, meta: dict, official: dict) -> pd.DataFrame:
    """계산한 2016–2025 중앙값과 PDF 공식 중앙값 대조표."""
    rows = []
    by_norm = {_norm(meta[no]["title"]): no for no in meta}
    for name, vals in official.items():
        no = by_norm.get(_norm(name))
        if no is None:
            no = next((n for k, n in by_norm.items() if _norm(name) in k or k in _norm(name)), None)
        if no is None:
            continue
        for y, v in zip(range(2016, 2026), vals):
            if v is None:
                continue
            m = med[(med.no == no) & (med.year == y)]
            calc = float(m.std_median.iloc[0]) if len(m) else float("nan")
            rows.append((no, name, y, v, calc, None if math.isnan(calc) else round(calc - v, 1)))
    return pd.DataFrame(rows, columns=["no", "official_name", "year", "official", "calc", "diff"])


# ───────────────────────────── 시군구 지도(2013 KOSTAT 경계) ─────────────────────────────
SIDO_CODE = {"11": "서울", "21": "부산", "22": "대구", "23": "인천", "24": "광주", "25": "대전", "26": "울산", "29": "세종",
             "31": "경기", "32": "강원", "33": "충북", "34": "충남", "35": "전북", "36": "전남", "37": "경북", "38": "경남", "39": "제주"}
# 2013 경계와 2025 조사 단위가 다른 곳(이름이 바뀌었거나 합쳐지고 나뉜 곳)
MAP_ALIAS = {
    "23030": "인천 미추홀구",       # 2013 남구 → 2018 미추홀구
    "37310": "대구 군위군",         # 2023년 경북 → 대구 편입
    "29010": "세종 세종시",
    "38114": "경남 창원시 마산", "38113": "경남 창원시 마산", "38115": "경남 창원시 진해",
    "38112": "경남 창원시 창원", "38111": "경남 창원시 창원",
    "35011": "전북 전주시", "35012": "전북 전주시",
    # 2014년 청주·청원 통합 후 구 경계가 바뀌어 2013 경계 3곳을 청주시 전체 값으로 칠한다
    "33011": "충북 청주시(통합 후)", "33012": "충북 청주시(통합 후)", "33310": "충북 청주시(통합 후)",
}


def map_codes(regions: pd.DataFrame, kostat: pd.DataFrame) -> dict[str, list[str]]:
    """2025 활성 지역 → 2013 경계 코드 목록. 하위 단위에 경계가 없으면(화성 동탄 등) 상위 시 값으로 칠한다."""
    active = regions[regions.active]
    names = {(r.sido, r.sgg.replace(" ", "")): r.region for r in active.itertuples()}
    out: dict[str, list[str]] = {}
    for code, name in zip(kostat.code.astype(str), kostat.name):
        region = MAP_ALIAS.get(code) or names.get((SIDO_CODE[code[:2]], name.replace(" ", "")))
        if region is None:
            raise ValueError(f"2013 경계 {code} {name}에 맞는 2025 조사 지역이 없습니다")
        out.setdefault(region, []).append(code)
    return out


# ───────────────────────────── 시트 표 만들기 ─────────────────────────────
def _num(v, d=1):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return None
    return round(float(v), d)


def build_tables(raw_dir) -> dict:
    """원본 폴더 → 대시보드 시트(CHS_*)용 표와 점검 결과. 쓰기는 하지 않는다."""
    raw = Path(raw_dir)
    files = {k: raw / f"{k}.xlsx" for k in ("sgg_behavior", "sgg_morbidity", "sido_behavior", "sido_morbidity")}
    for p in files.values():
        if not p.exists():
            raise FileNotFoundError(p)
    hashes = {p.name: sha256(p) for p in files.values()}
    pdfs = sorted(raw.glob("2025*/*.pdf"))

    long = read_sgg_long(files["sgg_behavior"])
    regions = build_regions(long)
    med = national_median(long, regions)
    ch = changes(long, regions)
    sig = significant_changes(ch)
    sido, sido_ci, meta, na_cells = read_sido([files["sido_behavior"], files["sido_morbidity"]])

    # 품질 점검(원본 문제 재확인)
    xb = Xlsx(files["sgg_behavior"])
    t22, t23, t24 = (xb.table(s) for s in ("22.건강인지", "23.손씻기", "24.비누사용"))
    q1 = sheet_equal(t22, t23) and sheet_equal(t22, t24)
    xm = Xlsx(files["sgg_morbidity"])
    t46 = xm.table("46.보건기관")
    empty46 = sheet46_gap_rows(t46)
    official = official_medians(next(p for p in pdfs if "요약" in p.name)) if pdfs else {}
    cmp = compare_official(med, meta, official) if official else pd.DataFrame()

    # 지도 코드
    kostat_path = Path(__file__).resolve().parents[2] / "data" / "reference" / "kostat2013_sgg.csv"
    kostat = pd.read_csv(kostat_path, dtype={"code": str})
    codes = map_codes(regions, kostat)

    checks = {
        "rows_long": len(long),
        "regions": len(regions),
        "aggregates_2025": int((regions.is_agg & regions.active).sum()),
        "lowest_2025": len(lowest_units(regions)),
        "seoul_n_2025_ind1": int(long[(long.no == 1) & (long.sido == "서울") & (long.year == LATEST)
                                      & ~long.region.isin(set(regions.loc[regions.is_agg, 'region']))].n.sum()),
        "q1_sheets_23_24_equal_22": q1,
        "q2_sheet46_empty_2024_25_rows": empty46,
        "sido_na_cells": na_cells,
        "official_compared": len(cmp),
        "official_exact": int((cmp["diff"] == 0).sum()) if len(cmp) else 0,
        "official_max_absdiff": float(cmp["diff"].abs().max()) if len(cmp) else None,
        "official_2025_compared": int((cmp.year == LATEST).sum()) if len(cmp) else 0,
        "official_2025_exact": int(((cmp.year == LATEST) & (cmp["diff"] == 0)).sum()) if len(cmp) else 0,
        "hashes": hashes,
    }
    return {"long": long, "regions": regions, "median": med, "changes": ch, "sig": sig,
            "sido": sido, "sido_ci": sido_ci, "meta": meta, "checks": checks, "official": cmp, "codes": codes}


# 시트 머리글(Apps Script CHS_HEADERS와 같아야 한다)
SHEET_HEADERS = {
    "CHS_지표": ["번호", "지표명", "짧은이름", "영역", "방향", "시군구공표", "비교시작", "비교제외", "정의", "분자", "분모", "단위", "비고", "주의"],
    "CHS_지역": ["지역ID", "시도", "시군구", "상위지역", "합계여부", "첫해", "끝해", "2025활성", "지도코드"],
    "CHS_2025": ["번호", "지역ID", "N", "조율", "조율SE", "표준화율", "표준화율SE", "CV"],
    "CHS_추세": ["번호", "지역ID"] + [str(y) for y in YEARS],
    "CHS_시도": ["번호", "시도", "구분"] + [str(y) for y in YEARS] + ["CI하한", "CI상한"],
    "CHS_변화": ["번호", "지역ID", "기간", "기준연도", "비교연도", "기준값", "비교값", "차이", "z", "판정"],
    "CHS_정보": ["항목", "값"],
}
MEDIAN_ID = "전국 중앙값"
SIDO_PREFIX = "시도 "


def to_sheets(t: dict, generated_at: str) -> dict:
    """build_tables 결과 → {시트명: {header, rows}}. 셀은 숫자·글자·None만."""
    regions, long, med, sido = t["regions"], t["long"], t["median"], t["sido"]
    sheets = {}

    rows = []
    for d in INDICATORS:
        m = t["meta"][d["no"]]
        rows.append([d["no"], m["title"] or d["data_name"], d["short"], d["domain"], d["direction"], "Y" if d["sgg"] else "N",
                     d["from_year"], ",".join(str(y) for y in d["exclude"]), m["정의"], m["분자"], m["분모"], m["단위"] or "%",
                     m["비고"], d["caution"]])
    sheets["CHS_지표"] = rows

    sheets["CHS_지역"] = [[r.region, r.sido, r.sgg, r.parent, "Y" if r.is_agg else "N", int(r.first_year), int(r.last_year),
                          "Y" if r.active else "N", ",".join(t["codes"].get(r.region, []))] for r in regions.itertuples()]

    sgg_nos = [d["no"] for d in INDICATORS if d["sgg"]]
    snap = long[(long.year == LATEST) & long.no.isin(sgg_nos)].sort_values(["no"], kind="stable")
    order = {r: i for i, r in enumerate(regions.region)}
    snap = snap.assign(_o=snap.region.map(order)).sort_values(["no", "_o"]).drop(columns="_o")
    snap_rows = [[int(r.no), r.region, None if pd.isna(r.n) else int(r.n), _num(r.crude), _num(r.crude_se), _num(r.std),
                  _num(r.std_se), r.cv or ""] for r in snap.itertuples()]
    # 대시보드 첫 화면이 이 시트 하나만 읽도록 2025년 시도 값(46개 지표 전부)과 전국 중앙값도 같은 모양으로 붙인다.
    s25 = {(r.no, r.sido, r.group): (r.est, r.se) for r in sido[sido.year == LATEST].itertuples()}
    for d in INDICATORS:
        for s in SIDO_ORDER:
            n = s25.get((d["no"], s, "N"))
            c = s25.get((d["no"], s, "전체"))
            st = s25.get((d["no"], s, "표준화"))
            if c is None and st is None:
                continue
            snap_rows.append([d["no"], SIDO_PREFIX + s, None if n is None else int(n[0]), _num(c[0]) if c else None,
                              _num(c[1]) if c else None, _num(st[0]) if st else None, _num(st[1]) if st else None, ""])
    for r in med[(med.year == LATEST) & med.no.isin(sgg_nos)].itertuples():
        snap_rows.append([int(r.no), MEDIAN_ID, int(r.units), _num(r.crude_median), None, _num(r.std_median), None, ""])
    sheets["CHS_2025"] = snap_rows

    # 추세: 지표별로 묶어 쓴다(Apps Script가 지표 블록만 잘라 읽음). 시군구 → 시도 전체 표준화율 → 전국 중앙값 순.
    trend = []
    lk = long[long.no.isin(sgg_nos)]
    cells = {(r.no, r.region, r.year): fmt_cell(r.std, r.std_se, r.cv) for r in lk.itertuples()}
    reg_by_no = lk.groupby("no").region.apply(set).to_dict()
    sd = sido[sido.group == "표준화"]
    sido_cells = {(r.no, r.sido, r.year): fmt_cell(r.est, r.se) for r in sd.itertuples()}
    med_cells = {(r.no, r.year): ("" if math.isnan(r.std_median) else f"{r.std_median:.1f}") for r in med.itertuples()}
    for no in sgg_nos:
        have = reg_by_no.get(no, set())
        for reg in regions.region:
            if reg in have:
                trend.append([no, reg] + [cells.get((no, reg, y), "") for y in YEARS])
        for s in SIDO_ORDER:
            trend.append([no, SIDO_PREFIX + s] + [sido_cells.get((no, s, y), "") for y in YEARS])
        trend.append([no, MEDIAN_ID] + [med_cells.get((no, y), "") for y in YEARS])
    sheets["CHS_추세"] = trend

    ci = {(r.no, r.sido, r.group): (r.ci_lo, r.ci_hi) for r in t["sido_ci"].itertuples()}
    srows = []
    gorder = {g: i for i, g in enumerate(GROUP_ORDER)}
    sv = {(r.no, r.sido, r.group, r.year): (r.est, r.se) for r in sido.itertuples()}
    keys = sorted({(r.no, r.sido, r.group) for r in sido.itertuples()},
                  key=lambda k: (k[0], SIDO_ORDER.index(k[1]), gorder.get(k[2], 99)))
    for no, s, g in keys:
        row = [no, s, g]
        for y in YEARS:
            e = sv.get((no, s, g, y))
            row.append("" if e is None else (str(int(e[0])) if g == "N" else fmt_cell(e[0], e[1])))
        lo, hi = ci.get((no, s, g), (None, None))
        srows.append(row + [lo, hi])
    sheets["CHS_시도"] = srows

    kind = {"prev": "직전", "4y": "4년"}
    sheets["CHS_변화"] = [[int(r.no), r.region, kind[r.kind], int(r.y0), int(r.y1), _num(r.v0), _num(r.v1), _num(r.diff),
                          _num(r.z, 2), r.verdict] for r in t["sig"].itertuples()]

    c = t["checks"]
    info = [
        ["출처", "질병관리청 「2025 지역건강통계 한눈에 보기」 부록 엑셀(sgg_behavior·sgg_morbidity·sido_behavior·sido_morbidity)"],
        ["조사", "지역사회건강조사(지역보건법 제4조) · 만 19세 이상 약 23만 명 · 매년 5.16–7.31 가구방문 1:1 면접"],
        ["값의 뜻", "표준화율 = 2005년 추계인구로 연령표준화한 값(지역 비교용) · 조율 = 가중 추정치(실제 수준) · 괄호 = 표준오차"],
        ["전국 대푯값", "최하위 시군구(2025년 258곳) 표준화율의 중앙값 — 질병관리청 공식 정의와 같다"],
        ["유의성", "95% 신뢰구간 = 값 ± 1.96×표준오차. 변화 z = 차이 ÷ √(SE₀² + SE₁²), |z| ≥ 1.96이면 유의"],
        ["CV 경고", "* 변동계수 25–50% · ** 50% 이상(순위·변화 판정에서 제외)"],
        ["생성시각", generated_at],
        ["점검_시군구행", str(c["rows_long"])],
        ["점검_2025최하위지역", str(c["lowest_2025"])],
        ["점검_2025상위시", str(c["aggregates_2025"])],
        ["점검_서울N합계", str(c["seoul_n_2025_ind1"])],
        ["점검_Q1_손씻기시트오류", "재현됨(23·24번 시트 = 22번 시트)" if c["q1_sheets_23_24_equal_22"] else "재현 안 됨"],
        ["점검_Q2_보건기관시트빈행", str(c["q2_sheet46_empty_2024_25_rows"])],
        ["점검_시도NA셀", "; ".join(f"{k} {v}칸" for k, v in c["sido_na_cells"].items()) or "없음"],
        ["점검_공식중앙값대조", (f"요약 PDF의 258개 시군구 중앙값(2016–2025)과 대조: 2025년 {c['official_2025_exact']}/{c['official_2025_compared']}건, "
                          f"전체 {c['official_exact']}/{c['official_compared']}건 일치, 최대 차이 {c['official_max_absdiff']}%p "
                          "(짝수 개 중앙값의 반올림·과거 연도 지역 구성 차이)")],
    ] + [[f"SHA256_{k}", v] for k, v in c["hashes"].items()]
    sheets["CHS_정보"] = info

    return {name: {"header": SHEET_HEADERS[name], "rows": rows} for name, rows in sheets.items()}
