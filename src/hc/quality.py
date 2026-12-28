"""hc.quality — 검사 결과 접수 파일 품질 검사기 (Day14 5교시)

사용: uv run python -m hc.quality 파일.csv            → 한 파일 검사. 통과 종료코드 0 · 실패 1
      uv run python -m hc.quality --report 폴더        → 폴더의 접수 파일을 모두 검사하고 리포트(md)를 쓴다
행 수는 같은 폴더의 manifest.csv(보낸 쪽이 적은 행 수)와 맞춰 본다.
"""
import sys
from pathlib import Path

import pandas as pd
import pandera.pandas as pa

LABS = ["L01", "L02", "L03", "L04", "L05", "L06", "L07", "L08"]   # 접수 약속에 적힌 검사기관 코드
DATE = r"^\d{4}-\d{2}-\d{2}$"

SCHEMA = pa.DataFrameSchema(
    {
        "result_id": pa.Column(str, pa.Check.str_matches(r"^R-\d{6}-\d{5}$"), unique=True),
        "report_date": pa.Column(str, pa.Check.str_matches(DATE)),
        "lab_code": pa.Column(str, pa.Check.isin(LABS)),
        "specimen_date": pa.Column(str, pa.Check.str_matches(DATE)),
        "sex": pa.Column(str, pa.Check.isin(["F", "M"])),
        "age": pa.Column(int, pa.Check.in_range(0, 120)),
        "dong": pa.Column(str),
        "test_type": pa.Column(str, pa.Check.isin(["PCR", "신속항원"])),
        "result": pa.Column(str, pa.Check.isin(["양성", "음성", "미결정"])),
        "ct_value": pa.Column(float, pa.Check.in_range(10, 45), nullable=True),
    },
    checks=[
        pa.Check(lambda df: df["specimen_date"] <= df["report_date"], name="채취일<=보고일"),
        pa.Check(lambda df: (df["result"] == "양성") | df["ct_value"].isna(), name="Ct는 양성에만"),
    ],
    strict=True,
)


def violations(df):
    """스키마 위반을 (규칙, 행) 한 줄씩으로 정리한 표. 위반이 없으면 빈 표."""
    try:
        SCHEMA.validate(df, lazy=True)
        return pd.DataFrame(columns=["column", "check", "failure_case", "index"])
    except pa.errors.SchemaErrors as e:
        fc = e.failure_cases[["schema_context", "column", "check", "failure_case", "index"]]
        wide = fc["schema_context"] == "DataFrameSchema"
        one = fc[wide & fc["index"].notna()].drop_duplicates(["check", "index"]).assign(column="(행 전체)")
        return pd.concat([fc[~wide | fc["index"].isna()], one]).drop(columns="schema_context").reset_index(drop=True)


def declared_rows(path):
    """같은 폴더 manifest.csv 에 적힌 이 파일의 행 수. 대장에 없으면 None."""
    m = Path(path).parent / "manifest.csv"
    if not m.exists():
        return None
    man = pd.read_csv(m, dtype=str)
    hit = man.loc[man["file"] == Path(path).name, "declared_rows"]
    return int(hit.iloc[0]) if len(hit) else None


def check_file(path):
    """파일 하나를 검사해 결과(dict)를 돌려준다: 행 수 · 대장 행 수 · 문제(규칙: 건수) · 통과 여부."""
    df = pd.read_csv(path)
    problems = violations(df).groupby("check").size().to_dict()
    declared = declared_rows(path)
    if declared is None:
        problems["대장에 없음"] = 1
    elif len(df) != declared:
        problems["행 수≠대장"] = abs(len(df) - declared)
    return {"file": Path(path).name, "rows": len(df), "declared": declared,
            "problems": problems, "passed": len(problems) == 0}


def one_line(r):
    """결과 한 줄 요약(화면·리포트 공용)."""
    head = "✅ 통과" if r["passed"] else "❌ 실패"
    detail = " · ".join(f"{k} {v}" for k, v in sorted(r["problems"].items()))
    return f'{head} {r["file"]} · {r["rows"]}행 (대장 {r["declared"]})' + (f" · {detail}" if detail else "")


def write_report(results, out):
    """검사 결과를 마크다운 표로 저장한다(같은 입력이면 같은 파일 — 시각을 넣지 않음)."""
    lines = ["# 검사 결과 접수 파일 품질 리포트 (Day14 · 합성 대체본)", "",
             "| 파일 | 행 수 | 대장 | 문제(규칙 건수) | 판정 |", "| --- | --- | --- | --- | --- |"]
    for r in results:
        detail = " · ".join(f"{k} {v}" for k, v in sorted(r["problems"].items())) or "없음"
        lines.append(f'| {r["file"]} | {r["rows"]} | {r["declared"]} | {detail} | {"통과" if r["passed"] else "실패"} |')
    ok = sum(r["passed"] for r in results)
    lines += ["", f"통과 {ok}/{len(results)} 파일 — 실패한 파일은 집계에 넣지 않고 보낸 기관에 재전송을 요청한다.", ""]
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return ok


def main(argv):
    if len(argv) == 2 and argv[0] == "--report":
        files = sorted(Path(argv[1]).glob("lab_results_*.csv"))
        results = [check_file(f) for f in files]
        for r in results:
            print(one_line(r))
        out = Path("reports/quality/day14_quality_report.md")
        ok = write_report(results, out)
        print(f"리포트: {out.as_posix()} · 통과 {ok}/{len(results)}")
        return 0 if ok == len(results) else 1
    if len(argv) == 1:
        r = check_file(argv[0])
        print(one_line(r))
        return 0 if r["passed"] else 1
    print("사용: python -m hc.quality 파일.csv | --report 폴더")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
