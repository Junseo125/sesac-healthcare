"""prep_knhanes.py — KNHANES(형식) 원시자료 3개년 → 분석용 성인 데이터셋 + 전처리 로그 (Day22 7교시, 서울헬스데이터랩 수업용)

실행: uv run python scripts/prep_knhanes.py      (두 번 돌려도 같은 파일이 나와야 한다)
입력: data/synthetic/knhanes/hn2*_syn.* (Day22 대체본) · docs/data_dictionary/special_rules.csv(규칙표)
출력: data/processed/knhanes_adult.parquet  성인(19세 이상) + in_analysis 표시 열 — Git 에 올리지 않음
      reports/knhanes/prep_log.md           연구책임자에게 넘기는 전처리 로그(입력·규칙·통합가중치·Figure 1·검증)
      reports/knhanes/flow.csv              포함·제외 단계별 N
"""
import hashlib
import sys
from pathlib import Path

from hc.knhanes import apply_special, define_analysis, detect_format, load_rules, pool_years, read_knhanes, validate

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data" / "synthetic" / "knhanes"
RULES = ROOT / "docs" / "data_dictionary" / "special_rules.csv"
OUT = ROOT / "data" / "processed" / "knhanes_adult.parquet"
LOG = ROOT / "reports" / "knhanes" / "prep_log.md"
FLOW = ROOT / "reports" / "knhanes" / "flow.csv"


def fp_text(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def main():
    files = sorted(SRC.glob("hn2*_syn.*"))
    if len(files) != 3 or not RULES.exists():
        print("❌ 입력이 없습니다 → 1교시 D22-02B(대체본)·3교시 D22-10(규칙표)부터")
        return 1
    frames, inputs = [], []
    for p in files:
        df, _ = read_knhanes(p)
        frames.append(df)
        content = df.to_csv(index=False, lineterminator="\n", float_format="%.2f")
        inputs.append(f"| {p.name} | {detect_format(p)} | {len(df):,} | {df.shape[1]} | {fp_text(content)} |")
    pooled, info = pool_years(frames)
    rules = load_rules(RULES)
    clean, counts = apply_special(pooled, rules)
    adult, flow = define_analysis(clean, info["rows_raw"])
    problems = validate(adult, rules)
    n_final = int(adult["in_analysis"].sum())

    OUT.parent.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    adult.to_parquet(OUT, index=False)
    flow.table().to_csv(FLOW, index=False, lineterminator="\n")
    by_action = counts.groupby("action")["n"].sum()
    wsum = {int(y): round(g["wt"].sum() / 1e4) for y, g in clean.groupby("year")}
    lines = [
        "# KNHANES 전처리 로그 — Day22 (서울헬스데이터랩 · 한빛구 보건소 파견)",
        "",
        "> 자료 종류: **합성 대체본**(실제 원시자료 아님 · 실제 통계 아님). 실제 원시자료로 돌리면 이 로그를 새로 만든다.",
        "",
        "## 1. 입력 파일(형식은 확장자가 아니라 파일 앞 4바이트로 판단)",
        "",
        "| 파일 | 실제 형식 | 행 | 열 | 내용 지문 |",
        "| --- | --- | --- | --- | --- |",
        *inputs,
        "",
        "## 2. 합치기와 통합가중치",
        "",
        f"- 변수 이름을 소문자로 통일 → 3개년 {info['rows_raw']:,}행 → 완전히 같은 행 {info['dup_rows']}개 제거 → {info['rows']:,}행",
        f"- 일부 연도에만 있는 변수: {', '.join(info['some_years_only']) or '없음'}",
        f"- 연도별 wt 합(만 명): {', '.join(f'{y} {w:,}' for y, w in wsum.items())}",
        f"- 통합가중치 wt_pool = wt ÷ {len(info['years'])}(연도 수) → 합 {clean['wt_pool'].sum() / 1e4:,.0f}만 명",
        "",
        "## 3. 특수코드 처리(docs/data_dictionary/special_rules.csv)",
        "",
        f"- 규칙 {len(counts)}줄 · 결측으로 {int(by_action.get('결측', 0)):,}칸 · 0으로 {int(by_action.get('0', 0)):,}칸 · 유지 {int(by_action.get('유지', 0)):,}칸",
        "",
        "## 4. 포함·제외 흐름(Figure 1)",
        "",
        flow.to_markdown(),
        "",
        f"- 흐름 숫자 검증(앞 N − 빠진 수 = 다음 N): {'통과' if flow.check() else '실패'}",
        "",
        "## 5. 넘기는 파일과 검증",
        "",
        f"- data/processed/knhanes_adult.parquet — 성인 {len(adult):,}행 × {adult.shape[1]}열 · 분석 대상(in_analysis) {n_final:,}명",
        "- 행을 지우지 않고 in_analysis 표시 열로 남겼다(하위집단 분석·표준오차 계산은 Day24).",
        f"- 넘기기 전 점검: {'통과(문제 0개)' if not problems else '실패 — ' + ' · '.join(problems)}",
        "",
    ]
    LOG.write_text("\n".join(lines), encoding="utf-8")

    print(f"입력 {len(files)}개 파일 · {info['rows_raw']:,}행 → 중복 {info['dup_rows']} 제거 → {info['rows']:,}행")
    print(f"특수코드: 결측 {int(by_action.get('결측', 0)):,} · 0 {int(by_action.get('0', 0)):,} · 유지 {int(by_action.get('유지', 0)):,}")
    print(f"성인 {len(adult):,}명 → 분석 대상 {n_final:,}명 · 흐름 검증 {'통과' if flow.check() else '실패'}")
    print(f"넘기기 전 점검: {'통과' if not problems else '실패 ' + str(problems)}")
    for p in (OUT, LOG, FLOW):
        print(f"만든 파일: {p.relative_to(ROOT).as_posix()} · 지문 {hashlib.sha256(p.read_bytes()).hexdigest()[:12]}")
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
