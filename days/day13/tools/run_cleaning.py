"""run_cleaning.py — 방문검진 기록 정제 파이프라인 (Day13 5교시, 수업용)

실행: uv run python days/day13/tools/run_cleaning.py
입력: data/synthetic/day13_visits_raw.csv              (1교시 생성기가 만든 합친 기록 — 바꾸지 않는다)
출력: data/processed/day13_visits_clean.csv            정제본(분석팀에 넘김)
      data/processed/day13_visits_clean.parquet        정제본(자료형까지 저장 — 날짜는 날짜, 정수는 정수)
      reports/day13_cleaning_log.csv                   정제 기록(어느 행을 어떤 규칙으로 무엇을 했나)
      reports/day13_check_list.csv                     확인 목록(동에 다시 물어볼 것)
몇 번을 다시 돌려도 같은 입력이면 같은 파일이 나와야 한다(지문으로 확인).
"""
import hashlib
from pathlib import Path

import pandas as pd

from hc.clean import clean_visits

RAW = Path("data/synthetic/day13_visits_raw.csv")
OUT = Path("data/processed/day13_visits_clean.csv")
PARQ = Path("data/processed/day13_visits_clean.parquet")
LOG = Path("reports/day13_cleaning_log.csv")
CHECK = Path("reports/day13_check_list.csv")


def fingerprint(path):
    """파일 지문(SHA-256 앞 12자)."""
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def main():
    raw = pd.read_csv(RAW, dtype=str, keep_default_na=False)      # ① 받은 그대로 읽기(모든 칸 글자)
    clean, log = clean_visits(raw)                                  # ② 규칙 R01~R10
    OUT.parent.mkdir(parents=True, exist_ok=True)
    LOG.parent.mkdir(parents=True, exist_ok=True)
    opts = {"index": False, "lineterminator": "\n"}                 # 줄바꿈 고정 → OS가 달라도 같은 지문
    clean.to_csv(OUT, date_format="%Y-%m-%d", **opts)               # ③ 저장
    clean.to_parquet(PARQ, index=False)
    log.to_csv(LOG, **opts)
    log[log["action"] == "확인 필요"].to_csv(CHECK, **opts)
    # ④ 숫자 검증 — 정제 후 행 = 받은 행 − 같은 행 삭제 − 번호 중복 보류
    dropped = (log["rule"] == "R10").sum()
    print(f"받은 행 {len(raw):,} - R10 {dropped} = 정제 후 {len(clean):,}행 · 검증: {'통과' if len(raw) - dropped == len(clean) else '실패'}")
    print(f"정제 기록 {len(log)}줄 · 확인 필요 {(log['action'] == '확인 필요').sum()}건")
    for p in (OUT, LOG, CHECK):
        print(f"{p} · 지문 {fingerprint(p)}")


if __name__ == "__main__":
    main()
