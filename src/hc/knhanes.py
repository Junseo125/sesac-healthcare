"""hc.knhanes — KNHANES(형식) 원시자료 전처리 함수 (Day22, 서울헬스데이터랩 수업용)

노트북 1~5교시에서 손으로 한 일을 함수로 옮긴 것이다. 실행기는 scripts/prep_knhanes.py, 테스트는 tests/test_knhanes.py.
  read_knhanes      확장자가 아니라 파일 앞 4바이트로 형식을 알아내 읽는다(1교시)
  standardize_names 변수 이름을 소문자로(4교시 — 2024 파일의 DM_age 같은 이름)
  load_rules        특수코드 규칙표 CSV → {변수: {코드: 조치}} (3교시)
  apply_special     규칙표대로 결측·0·유지 → (자료, 처리 건수)
  pool_years        여러 해 합치기 + 완전히 같은 행 제거 + 통합가중치 wt_pool = wt ÷ 연도 수(4교시)
  Flow              포함·제외 단계마다 N 을 적는 기록(5교시, 논문의 Figure 1)
  define_analysis   성인 분석 대상 정의 → (성인 자료 + in_analysis 표시, Flow)
  validate          넘기기 전 점검 → 문제 목록(비어 있으면 통과)(7교시)
변수 이름(strata·cluster·wt·dm_·bh_·ex_·dx_)은 Day21·22 대체본의 이름이다. 실제 원시자료는 이용지침서와 대조해 이름을 바꿔 쓴다.
"""
from pathlib import Path

import pandas as pd
import pyreadstat

def detect_format(path):
    """파일 앞 4바이트로 형식을 알아낸다: '$FL2'·'$FL3' → sav, 0 네 개 → sas7bdat, 그 밖 → unknown."""
    with open(path, "rb") as f:
        head = f.read(4)
    if head in (b"$FL2", b"$FL3"):
        return "sav"
    if head == b"\x00\x00\x00\x00":
        return "sas7bdat"
    return "unknown"


def read_knhanes(path, usecols=None, metadataonly=False):
    """SAS·SPSS 원시자료를 실제 형식에 맞는 함수로 읽는다. (자료, 메타데이터)를 돌려준다."""
    kind = detect_format(path)
    if kind == "unknown":
        raise ValueError(f"알 수 없는 형식: {path}")
    reader = pyreadstat.read_sav if kind == "sav" else pyreadstat.read_sas7bdat
    return reader(str(path), usecols=usecols, metadataonly=metadataonly)


def standardize_names(df):
    """변수 이름을 모두 소문자로 바꾼 새 표를 돌려준다(원본은 그대로)."""
    return df.rename(columns=str.lower)


def load_rules(path):
    """규칙표 CSV(var,code,meaning,action,reason) → {변수: {코드: 조치}}."""
    t = pd.read_csv(path, dtype={"var": str, "code": int, "action": str})
    rules = {}
    for r in t.itertuples():
        rules.setdefault(r.var, {})[int(r.code)] = r.action
    return rules


def apply_special(df, rules):
    """규칙표대로 특수코드를 처리한다. 조치 '결측' → NA · '0' → 0 · '유지' → 그대로. (새 자료, 처리 건수 표)."""
    out, rows = df.copy(), []
    for var in sorted(rules):
        if var not in out.columns:
            continue
        for code, action in sorted(rules[var].items()):
            hit = out[var] == code
            n = int(hit.sum())
            if action == "결측":
                out.loc[hit, var] = float("nan")
            elif action == "0":
                out.loc[hit, var] = 0.0
            rows.append({"var": var, "code": code, "action": action, "n": n})
    return out, pd.DataFrame(rows, columns=["var", "code", "action", "n"])


def leftover_codes(df, rules):
    """규칙표에서 '결측'·'0'으로 정한 코드가 아직 남은 칸 수(0 이어야 정상). 8시간 수면의 8 같은 진짜 값은 세지 않는다."""
    left = 0
    for var, codes in rules.items():
        if var in df.columns:
            todo = [c for c, a in codes.items() if a != "유지"]
            left += int(df[var].isin(todo).sum())
    return left


def pool_years(frames):
    """여러 해를 하나로. 이름 소문자 → 합치기 → 완전히 같은 행 제거 → wt_pool = wt ÷ 연도 수. (자료, 정보)."""
    std = [standardize_names(f) for f in frames]
    allv = pd.concat(std, ignore_index=True)
    dup = int(allv.duplicated().sum())
    df = allv.drop_duplicates().reset_index(drop=True)
    years = sorted(df["year"].dropna().astype(int).unique().tolist())
    df["wt_pool"] = df["wt"] / len(years)
    some = sorted(set().union(*[set(f.columns) for f in std]) - set.intersection(*[set(f.columns) for f in std]))
    info = {"rows_raw": len(allv), "dup_rows": dup, "rows": len(df), "years": years, "some_years_only": some}
    return df, info


class Flow:
    """포함·제외 기록 — 단계마다 (단계, 남은 N, 빠진 수, 사유)를 적는다."""

    def __init__(self, label, n):
        self.rows = [{"step": 0, "label": label, "n": int(n), "excluded": 0, "reason": ""}]

    def add(self, label, keep, reason):
        """keep(참/거짓 열)이 참인 사람만 남긴다. 남은 N 을 돌려준다."""
        n = int(keep.sum())
        prev = self.rows[-1]["n"]
        self.rows.append({"step": len(self.rows), "label": label, "n": n, "excluded": prev - n, "reason": reason})
        return n

    def table(self):
        return pd.DataFrame(self.rows, columns=["step", "label", "n", "excluded", "reason"])

    def check(self):
        """앞 N − 빠진 수 = 다음 N 이 모든 단계에서 맞으면 참."""
        r = self.rows
        return all(r[i - 1]["n"] - r[i]["excluded"] == r[i]["n"] for i in range(1, len(r)))

    def to_markdown(self):
        lines = ["| 단계 | 내용 | N | 빠진 수 | 사유 |", "| --- | --- | --- | --- | --- |"]
        for r in self.rows:
            lines.append(f"| {r['step']} | {r['label']} | {r['n']:,} | {r['excluded']:,} | {r['reason']} |")
        return "\n".join(lines)


def define_analysis(df, raw_rows=None):
    """성인 분석 대상: 19세 이상 → 검진 참여 → 혈압 값 있음 → 고혈압 진단 응답 → 흡연 응답. (성인 자료 + in_analysis, Flow)."""
    flow = Flow("3개년 원자료 행", raw_rows if raw_rows is not None else len(df))
    if raw_rows is not None:
        flow.add("완전히 같은 행 제거", pd.Series([True] * len(df)), "중복 행")
    adult = df["dm_age"] >= 19
    flow.add("만 19세 이상", adult, "19세 미만")
    keep = adult.copy()
    for label, cond, reason in [
        ("검진조사 참여", df["part_ex"] == 1, "검진 미참여"),
        ("혈압 측정값 있음", df["ex_sbp"].notna(), "혈압 측정 못 함"),
        ("고혈압 진단 응답 있음", df["dx_htn"].notna(), "모름/무응답(9)"),
        ("현재 흡연 응답 있음", df["bh_smk_now"].notna(), "모름/무응답(9)"),
    ]:
        keep = keep & cond
        flow.add(label, keep, reason)
    out = df[adult].copy()
    out["in_analysis"] = keep[adult]
    return out.reset_index(drop=True), flow


def validate(df, rules=None):
    """넘기기 전 점검. 문제를 글로 적은 목록을 돌려준다(빈 목록 = 통과)."""
    problems = []
    if not df["id"].is_unique:
        problems.append("id 가 겹침")
    if (df["dm_age"] < 19).any():
        problems.append("19세 미만이 섞임")
    if not (df["wt_pool"] > 0).all():
        problems.append("wt_pool 이 0 이하이거나 비어 있음")
    for c in ("strata", "cluster", "wt"):
        if c not in df.columns or df[c].isna().any():
            problems.append(f"설계 변수 {c} 가 없거나 비어 있음")
    if rules is not None and leftover_codes(df, rules):
        problems.append(f"처리 안 된 특수코드 {leftover_codes(df, rules)}개")
    return problems
