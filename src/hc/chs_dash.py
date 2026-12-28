"""hc.chs_dash — Day20 지역사회건강조사(KOSIS) 시군구 지표 → 서울 긴 표.

2교시 노트북에서 한 줄씩 해 본 일을 함수로 묶은 파일입니다(함수만 있음).
실행은 scripts/day20_build.py 가 합니다. 4·5·6교시에 함수를 파일 끝에 덧붙입니다.
"""
from pathlib import Path  # 경로를 / 로 이어 붙이는 도구(🪟·🍎 공통)

import pandas as pd  # 표 계산

# 파일 이름(영어) → 화면에 보일 지표 이름. 1교시 D20-07에서 이 이름으로 저장했다.
INDICATORS = {
    "smoking": "현재흡연율",
    "walking": "걷기실천율",
    "obesity": "비만율(자가보고)",
}
# KOSIS 2번째 머리글 → 짧은 영어 열 이름(코드에서 쓰기 쉽게)
COLS = {
    "응답자수 (명)": "n",          # 그 해 그 구에서 답한 사람 수
    "조율 (%)": "crude",           # 나이 구조를 맞추지 않은 비율
    "조율표준오차": "crude_se",     # 조율이 흔들리는 정도
    "표준화율 (%)": "std",          # 나이 구조를 표준인구로 맞춘 비율(지역 비교용)
    "표준화율표준오차": "std_se",   # 표준화율이 흔들리는 정도
}
SEOUL = "서울특별시"
REF = "서울 전체"  # KOSIS의 '소계' 줄 = 서울 전체 값(구들과 비교할 기준)
ORDER = ["indicator", "gu", "year", "n", "crude", "crude_se", "std", "std_se", "lo", "hi"]


def read_kosis(path):
    """KOSIS 넓은 표(머리글 2줄) 하나 → 한 줄 = 한 지역·한 해인 긴 표."""
    wide = pd.read_csv(path, header=[0, 1], na_values="-")  # 머리글 2줄, '-' = 빈 값
    wide = wide.set_index(list(wide.columns[:3]))            # 앞 3칸(시도·시군구·세부)을 행 이름으로
    wide.index.names = ["sido", "gu", "sub"]
    long = wide.stack(level=0, future_stack=True).reset_index()  # 연도(머리글 1줄째)를 행으로 내림
    long = long.rename(columns={"level_3": "year", **COLS})
    long["year"] = long["year"].astype(int)                  # '2025'(글자) → 2025(숫자): 순서·비교가 맞게
    long["n"] = long["n"].astype("Int64")                    # 사람 수는 정수(빈 값 허용 Int64)
    return long


def load_long(raw_dir, sido=SEOUL):
    """세 지표 파일을 읽어 한 시도의 긴 표로 합친다(95% 신뢰구간 lo·hi 포함)."""
    parts = []
    for key, name in INDICATORS.items():
        df = read_kosis(Path(raw_dir) / f"{key}.csv")
        df = df[(df["sido"] == sido) & (df["sub"] == "소계")].copy()  # 서울 26줄(소계 + 25개 구)
        df.insert(0, "indicator", name)
        parts.append(df)
    out = pd.concat(parts, ignore_index=True)
    out["gu"] = out["gu"].replace({"소계": REF})
    out["lo"] = (out["std"] - 1.96 * out["std_se"]).round(2)  # 95% 신뢰구간 아래 끝
    out["hi"] = (out["std"] + 1.96 * out["std_se"]).round(2)  # 95% 신뢰구간 위 끝
    out = out.sort_values(["indicator", "gu", "year"], kind="stable")  # R1: 연도는 오름차순
    return out[ORDER].reset_index(drop=True)


# ───────── 4교시에 덧붙임: 판정(R2) ─────────
LABELS = ("확실히 높음", "확실히 낮음", "차이 불분명", "자료 없음")


def judge(lo, hi, ref):
    """구의 95% 신뢰구간 [lo, hi]를 기준값 ref(서울 전체)와 비교해 한 낱말로."""
    if pd.isna(lo) or pd.isna(hi) or pd.isna(ref):
        return "자료 없음"        # R6: 빈 값은 0이 아니라 '자료 없음'
    if lo > ref:
        return "확실히 높음"      # 구간 전체가 기준보다 위
    if hi < ref:
        return "확실히 낮음"      # 구간 전체가 기준보다 아래
    return "차이 불분명"          # 구간이 기준을 품음


def add_judgement(long):
    """긴 표에 같은 지표·같은 해의 서울 전체 값(ref)과 판정(judge) 열을 붙인다."""
    ref = long[long["gu"] == REF][["indicator", "year", "std"]].rename(columns={"std": "ref"})
    out = long.merge(ref, on=["indicator", "year"], how="left", validate="many_to_one")
    out["diff"] = (out["std"] - out["ref"]).round(1)  # 기준과의 차이(%p)
    out["judge"] = [judge(a, b, c) for a, b, c in zip(out["lo"], out["hi"], out["ref"])]
    return out


def kpi(long, indicator, gu, year):
    """KPI 카드에 쓸 한 줄(dict): 우리 구 값·서울 값·차이·신뢰구간·판정."""
    df = add_judgement(long)
    row = df[(df["indicator"] == indicator) & (df["gu"] == gu) & (df["year"] == year)]
    if row.empty:
        raise KeyError(f"{indicator}·{gu}·{year} 줄이 없습니다")
    return row.iloc[0][["std", "ref", "diff", "lo", "hi", "judge", "n"]].to_dict()


# ───────── 5교시에 덧붙임: 추이·순위 ─────────
def trend(long, indicator, gu):
    """한 구의 연도별 표준화율(오름차순) + 같은 해 서울 전체."""
    df = add_judgement(long)
    df = df[(df["indicator"] == indicator) & (df["gu"].isin([gu, REF]))]
    return df.sort_values(["gu", "year"]).reset_index(drop=True)


def rank_table(long, indicator, year):
    """한 해 25개 구를 값 순서로 + 판정. 순위(rank)는 참고로만(R3)."""
    df = add_judgement(long)
    df = df[(df["indicator"] == indicator) & (df["year"] == year) & (df["gu"] != REF)].copy()
    df = df.sort_values("std", ascending=False).reset_index(drop=True)
    df.insert(0, "rank", range(1, len(df) + 1))  # 1 = 값이 가장 큼
    return df[["rank", "gu", "std", "lo", "hi", "ref", "diff", "judge"]]
# ───────── 6교시에 덧붙임: 꼬리표(R5) ─────────
SOURCE = "질병관리청 「지역사회건강조사」, KOSIS 국가통계포털(시·군·구별 표), 2026-12-28 내려받음"
DEFINITIONS = {
    "현재흡연율": "평생 담배 5갑(100개비) 이상 피웠고 현재 피우는 사람의 분율(일반담배 기준)",
    "걷기실천율": "최근 1주일 동안 하루 30분 이상 걷기를 주 5일 이상 실천한 사람의 분율",
    "비만율(자가보고)": "스스로 답한 키·몸무게로 계산한 체질량지수(BMI) 25 이상인 사람의 분율",
}
NOTE = "표준화율 = 2005년 추계인구로 나이 구조를 맞춘 값 · 95% 신뢰구간 = 표준화율 ± 1.96 × 표준오차"


def tag_lines(indicator, year):
    """숫자가 어디로 가든 따라갈 꼬리표 4줄(# 으로 시작)."""
    return [
        f"# 출처: {SOURCE}",
        f"# 기준연도: {year}",
        f"# 정의: {indicator} = {DEFINITIONS[indicator]}",
        f"# 비고: {NOTE}",
    ]


def tagged_csv(table, indicator, year):
    """표 + 꼬리표를 한 덩어리 CSV 글자로(내려받기 버튼·파일 저장 공용)."""
    head = "\n".join(tag_lines(indicator, year)) + "\n"
    return head + table.to_csv(index=False)