"""지역사회건강조사 통계표(엑셀) → 한 행 = 한 관측(tidy) 표 도구 — Day19.

3교시 노트북(D19-25~30)에서 한 줄씩 한 일을 함수 셋으로 묶었다.
- is_aggregate(sido, sgg): '수원시'처럼 아래 구들을 합친 '합계 줄'인지 True/False
- read_sheet_tidy(path, sheet): 시군구별 통계표 시트 하나 → tidy 표(COLUMNS 9열, 합계 줄 제외)
- judge(value, se, ref): 95% 신뢰구간으로 기준값보다 '높음'·'낮음'·'불분명'
"""
from pathlib import Path

import numpy as np
import pandas as pd

# 칸 모양: 22.3(1.4) · 9.9(1.2)* · 2,347   → 묶음 1 값 · 묶음 2 표준오차(없을 수 있음) · 묶음 3 변동계수 표시
CELL_PATTERN = r"^([\d.,]+)(?:\(([\d.]+)\))?(\**)$"
# 계약 열 9개(순서까지 약속) — 3교시 D19-31 과 같음
COLUMNS = ["sido", "sgg", "year", "n", "crude", "crude_se", "std", "std_se", "cv_flag"]


def is_aggregate(sido: pd.Series, sgg: pd.Series) -> pd.Series:
    """같은 시도 안에 '내 이름 + 빈칸'으로 시작하는 다른 줄이 있으면 합계 줄(True)."""
    base = sgg.str.split("(").str[0]                       # '청주시(통합 후)' → '청주시'
    flags = []
    for s, n, b in zip(sido, sgg, base):
        others = sgg[(sido == s) & (sgg != n)]               # 같은 시도의 다른 이름들
        flags.append(bool(others.str.startswith(b + " ").any()))   # 빈칸까지 봐야 다른 이름과 안 섞임
    return pd.Series(flags, index=sgg.index)


def read_sheet_tidy(path: Path, sheet: str) -> pd.DataFrame:
    """시군구별 통계표 시트 하나를 tidy 표로. 칸은 글자로 읽어 직접 쪼갠다(dtype=str)."""
    raw = pd.read_excel(path, sheet_name=sheet, header=None, dtype=str)   # 아무것도 고치지 않고 읽기
    years = raw.iloc[11, 4:].ffill()                                      # 12행 연도(병합) → 오른쪽으로 채움
    kinds = raw.iloc[12, 4:].map({"N": "n", "조율": "crude", "표준화율": "std"})   # 13행 칸 종류
    body = raw.iloc[13:, 2:].copy()                                       # 14행부터 · C열부터
    body.columns = ["sido", "sgg"] + [f"{y}|{k}" for y, k in zip(years, kinds)]
    body = body[body["sgg"].notna()].copy()                               # 각주 줄 빼기
    body["sido"] = body["sido"].ffill()                                   # 시도는 첫 줄에만 → 아래로
    body = body[~is_aggregate(body["sido"], body["sgg"])]                 # 합계 줄 빼기
    long = body.melt(id_vars=["sido", "sgg"], var_name="col", value_name="raw").dropna(subset=["raw"])
    long[["year", "kind"]] = long["col"].str.split("|", expand=True)     # '2025|std' → 2025 · std
    part = long["raw"].str.extract(CELL_PATTERN)
    if part[0].isna().any():                                              # 모르는 모양이면 조용히 버리지 않고 멈춤
        bad = long.loc[part[0].isna(), "raw"].unique()[:5]
        raise ValueError(f"{sheet}: 모양을 모르는 칸 {list(bad)}")
    long["value"] = pd.to_numeric(part[0].str.replace(",", ""))           # 쉼표 지우고 숫자로
    long["se"] = pd.to_numeric(part[1])                                   # N 칸은 NaN
    long["flag"] = part[2]                                                # '' · '*' · '**'
    key = ["sido", "sgg", "year"]
    val = long.pivot(index=key, columns="kind", values="value")           # 키가 겹치면 여기서 오류(함정 ⑥ 검사)
    se = long.pivot(index=key, columns="kind", values="se")[["crude", "std"]].add_suffix("_se")
    flag = long.groupby(key)["flag"].max().rename("cv_flag")
    tidy = val.join(se).join(flag).reset_index()
    tidy["year"] = tidy["year"].astype(int)
    tidy["n"] = tidy["n"].astype("Int64")
    return tidy[COLUMNS].sort_values(key).reset_index(drop=True)          # 순서를 고정해야 두 번 빌드해도 같은 파일


def judge(value, se, ref: float) -> np.ndarray:
    """값 ± 1.96×표준오차 구간이 기준값보다 위 '높음', 아래 '낮음', 걸치면 '불분명'. 반올림 전 값으로."""
    lo = np.asarray(value, dtype=float) - 1.96 * np.asarray(se, dtype=float)
    hi = np.asarray(value, dtype=float) + 1.96 * np.asarray(se, dtype=float)
    return np.where(lo > ref, "높음", np.where(hi < ref, "낮음", "불분명"))