"""지역사회건강조사 시군구 지표 5개 → data/processed/chs_indicators.csv(+ .parquet) — Day19 7교시.

실행: uv run python scripts/build_chs_indicators.py
- 지표마다: 2025 지역 258곳 · 2025 중앙값(소수 첫째 자리) = 요약 PDF 공식값
- 하나라도 틀리면 저장하지 않고 종료 코드 1
"""
import sys
from pathlib import Path

import pandas as pd

from hc.chs import COLUMNS, read_sheet_tidy

ROOT = Path(__file__).resolve().parents[1]               # scripts/ 의 한 칸 위 = 과정 폴더
SRC = ROOT / "data/raw/chs/2025/sgg_morbidity.xlsx"      # 1교시에 받은 원본(바꾸지 않음)
OUT = ROOT / "data/processed/chs_indicators.csv"
# 시트 이름: 2025 전국 대푯값(258개 시군구 중앙값, 질병관리청 2025 지역건강통계 한눈에 보기 요약 9쪽)
OFFICIAL = {
    "28.혈압인지": 62.8,
    "29.고혈압진단": 21.2,
    "30.고혈압치료": 93.5,
    "35.당뇨병진단": 9.6,
    "36.당뇨병치료": 93.2,
}


def main() -> int:
    parts, ok = [], True
    for sheet, official in OFFICIAL.items():
        t = read_sheet_tidy(SRC, sheet)
        y = t[t["year"] == 2025]
        med = y["std"].median()
        good = len(y) == 258 and abs(med - official) <= 0.05          # 반올림 표기라 ±0.05 까지 같은 값
        ok = ok and good
        print(f"{'✅' if good else '❌'} {sheet:8} {len(t):5,}줄 · 2025 {len(y)}곳 · 중앙값 {med:.2f} (공식 {official})")
        parts.append(t.assign(indicator=sheet))
    if not ok:
        print("계약 위반 — 저장하지 않음")
        return 1
    df = pd.concat(parts, ignore_index=True)[["indicator"] + COLUMNS]
    df = df.sort_values(["indicator", "sido", "sgg", "year"]).reset_index(drop=True)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(OUT, index=False)                                       # 바이트까지 같은지 비교할 파일
    df.to_parquet(OUT.with_suffix(".parquet"), index=False)           # 다음 Day 에서 빨리 읽을 파일
    print(f"저장 {len(df):,}줄 → {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())