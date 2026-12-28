# scripts/day20_build.py — 원본 세 파일 → 서울 긴 표(data/processed/day20_seoul_long.csv)
# 실행: uv run python scripts/day20_build.py
from pathlib import Path

from hc import chs_dash as cd

RAW = Path("data/raw/kosis/20261228")              # 1교시에 원본을 둔 날짜 폴더
OUT = Path("data/processed/day20_seoul_long.csv")  # 대시보드가 읽을 단 하나의 파일

OUT.parent.mkdir(parents=True, exist_ok=True)      # 폴더가 없으면 만듦
long = cd.load_long(RAW)                           # 세 지표 → 서울 긴 표
long.to_csv(OUT, index=False)                      # 같은 입력이면 늘 같은 바이트
print(f"저장: {OUT} · {len(long)}줄 · 지표 {long['indicator'].nunique()} · "
      f"구 {long['gu'].nunique()} · 연도 {long['year'].min()}~{long['year'].max()}")