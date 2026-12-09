"""build_summary.py — 원자료에서 시군구 요약표까지 처음부터 다시 만들고, 노트북 결과와 같은지 확인한다 (Day08 7교시)

실행: uv run python days/day08/tools/build_summary.py
읽는 것: data/synthetic/day08_hospitals_synth_cp949.csv · data/synthetic/day08_population_synth.csv (합성 대체본)
쓰는 것: data/processed/day08_hospitals_clean.parquet · data/processed/day08_region_summary.parquet
         reports/tables/day08_checksums.json (행 수·합계·지문) · 요약표 CSV 가 없으면 새로 만든다
"""
import hashlib
import json
from datetime import datetime
from pathlib import Path

import pandas as pd

from hc.regions import build_summary, clean_hospitals, clean_population, count_by_sgg, read_hospitals

RAW_HOSP = Path("data/synthetic/day08_hospitals_synth_cp949.csv")
RAW_POP = Path("data/synthetic/day08_population_synth.csv")
CSV = Path("reports/tables/day08_region_summary.csv")
PQ_SUMMARY = Path("data/processed/day08_region_summary.parquet")
PQ_CLEAN = Path("data/processed/day08_hospitals_clean.parquet")
CHECK = Path("reports/tables/day08_checksums.json")


def digest(data):
    """바이트(또는 파일 경로)의 SHA-256 지문 앞 12자."""
    if isinstance(data, Path):
        data = data.read_bytes()
    return hashlib.sha256(data).hexdigest()[:12]


def main():
    # ① 원자료 → 정제 → 집계 → 병합(노트북 4~6교시와 같은 순서, 함수는 hc.regions)
    clean, check = clean_hospitals(read_hospitals(RAW_HOSP))
    summary = build_summary(count_by_sgg(clean), clean_population(pd.read_csv(RAW_POP)))
    text = summary.to_csv(index=False, lineterminator="\n").encode("utf-8")   # 파일로 쓰기 전, 저장될 글자를 그대로 만든다
    now = digest(text)

    # ② 노트북이 6교시에 저장한 요약표와 비교(재현 체크)
    CSV.parent.mkdir(parents=True, exist_ok=True)
    if not CSV.exists():
        CSV.write_bytes(text)
        verdict = "요약표 CSV 가 없어 새로 만듦"
    elif digest(CSV) == now:
        verdict = "일치 ✅ (노트북 결과 = 스크립트 결과)"
    else:
        keep = Path("days/day08/original") / f"day08_region_summary_{datetime.now():%Y%m%d_%H%M%S}.csv"
        keep.parent.mkdir(parents=True, exist_ok=True)
        CSV.replace(keep)                                  # 다른 결과는 지우지 않고 보관한 뒤 새로 쓴다
        CSV.write_bytes(text)
        verdict = f"다름 ⚠️ → 이전 파일을 {keep.as_posix()} 에 보관하고 스크립트 결과로 바꿈"

    # ③ parquet 저장 — 자료형(글자·정수·소수·참거짓)을 파일이 기억한다
    PQ_CLEAN.parent.mkdir(parents=True, exist_ok=True)
    clean.to_parquet(PQ_CLEAN, index=False)
    summary.to_parquet(PQ_SUMMARY, index=False)

    # ④ 체크섬 기록 — 다음에 다시 돌렸을 때 비교할 숫자
    sums = {"자료": "합성 대체본 — 실제 통계 아님", "원자료_병의원_지문": digest(RAW_HOSP), "원자료_인구_지문": digest(RAW_POP),
            "정제본_행수": int(len(clean)), "확인필요_행수": int(len(check)), "요약표_행수": int(len(summary)),
            "기관수_합계": int(summary["기관수"].sum()), "의사수_합계": int(summary["의사수"].sum()),
            "인구_합계": int(summary["인구"].sum()), "요약표_지문": now}
    CHECK.write_text(json.dumps(sums, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")

    print("합성 대체본 — 실제 통계 아님")
    print(f"정제본 {sums['정제본_행수']:,}행 · 확인 필요 {sums['확인필요_행수']}행 · 요약표 {sums['요약표_행수']}행")
    print(f"합계: 기관 {sums['기관수_합계']:,} · 의사 {sums['의사수_합계']:,} · 인구 {sums['인구_합계']:,}")
    print(f"요약표 지문: {now}")
    print(f"재현 체크: {verdict}")
    print(f"저장: {PQ_CLEAN.as_posix()} · {PQ_SUMMARY.as_posix()} · {CHECK.as_posix()}")


if __name__ == "__main__":
    main()
