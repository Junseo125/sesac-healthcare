"""지역사회건강조사(CHS) 2025 원본 → 대시보드 시트(CHS_*) 만들기.

    uv run python scripts/build_chs.py            # 표를 만들고 검증해 data/processed/chs2025/ 에 CSV로 저장
    uv run python scripts/build_chs.py --push     # + 스프레드시트 CHS_* 시트 7개에 쓴다

시트 쓰기 경로는 scripts/forecast_ili.py와 같다:
  1) 서비스 계정 키(GOOGLE_APPLICATION_CREDENTIALS 또는 ~/.config/gspread/service_account.json)가 있으면 gspread로 직접,
  2) 없으면 .env 의 HC_WEBAPP_URL · HC_FORECAST_TOKEN 으로 웹앱 doPost(action=write_chs)에 시트 하나씩 보낸다.
원본 엑셀은 읽기만 한다(작업 전후 SHA-256을 비교해 바뀌었으면 멈춘다).
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from hc import chs_webapp as chs

RAW = ROOT / "data" / "raw" / "chs" / "2025"
OUT = ROOT / "data" / "processed" / "chs2025"
KST = timezone(timedelta(hours=9))


def validate(t: dict) -> list[str]:
    """분석표(analysis.md)와 공식 PDF로 확인된 사실과 다르면 문제 목록을 돌려준다(비어 있어야 통과)."""
    c, bad = t["checks"], []
    if c["regions"] != 281:
        bad.append(f"지역 행 {c['regions']} ≠ 281")
    if c["lowest_2025"] != 258:
        bad.append(f"2025 최하위 지역 {c['lowest_2025']} ≠ 258")
    if c["aggregates_2025"] != 17:
        bad.append(f"2025 상위 시 {c['aggregates_2025']} ≠ 17")
    if c["seoul_n_2025_ind1"] != 22889:
        bad.append(f"서울 2025 N 합 {c['seoul_n_2025_ind1']} ≠ 22,889(시도 표)")
    if c["official_2025_compared"] < 20:
        bad.append(f"PDF 공식 중앙값을 {c['official_2025_compared']}개 지표밖에 읽지 못함")
    if c["official_max_absdiff"] is not None and c["official_max_absdiff"] > 0.5:
        bad.append(f"공식 중앙값과 차이가 큼(최대 {c['official_max_absdiff']}%p)")
    sgg_nos = {d["no"] for d in chs.INDICATORS if d["sgg"]}
    got = set(t["long"][t["long"].year == chs.LATEST].no)
    if not sgg_nos <= got:
        bad.append(f"2025 값이 없는 시군구 지표: {sorted(sgg_nos - got)}")
    return bad


def write_csvs(sheets: dict, checks: dict, official, out: Path):
    out.mkdir(parents=True, exist_ok=True)
    for name, t in sheets.items():
        with open(out / f"{name}.csv", "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(t["header"])
            w.writerows([["" if v is None else v for v in r] for r in t["rows"]])
    (out / "checks.json").write_text(json.dumps(checks, ensure_ascii=False, indent=2), encoding="utf-8")
    if len(official):
        official.to_csv(out / "official_median_check.csv", index=False, encoding="utf-8-sig")


def push(sheets: dict):
    from forecast_ili import (
        SHEET_ID,
        gspread_client,
        webapp_config,
        webapp_post,
        write_sheet,
    )

    gc, key = gspread_client()
    web = webapp_config()
    if gc is not None:
        sh = gc.open_by_key(SHEET_ID)
        for name, t in sheets.items():
            t0 = time.time()
            write_sheet(sh, name, t["header"], t["rows"])
            print(f"  {name}: {len(t['rows']):,}행 ({time.time() - t0:.0f}초, 서비스 계정)")
        # gspread는 Apps Script 캐시를 모른다 → 웹앱에 캐시 무효화를 요청한다(없으면 대시보드 '새로고침'을 누르라고 알린다)
        if web is not None:
            webapp_post(web, "chs_bump")
            print("  웹앱 CHS 캐시를 비웠습니다")
        else:
            print("  주의: 웹앱 설정이 없어 캐시를 비우지 못했습니다. 대시보드에서 '새로고침'을 누르세요")
        return
    if web is None:
        sys.exit(f"시트에 쓸 방법이 없습니다: 서비스 계정 키({key})도, .env의 HC_WEBAPP_URL·HC_FORECAST_TOKEN도 없습니다")
    for name, t in sheets.items():
        t0 = time.time()
        resp = webapp_post(web, "write_chs", sheet=name, header=t["header"], rows=t["rows"])
        print(f"  {name}: {resp.get('written')}행 ({time.time() - t0:.0f}초, 웹앱)")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="CHS 2025 원본 → CHS_* 시트")
    ap.add_argument("--raw", type=Path, default=RAW)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--push", action="store_true", help="스프레드시트 CHS_* 시트에 쓴다")
    args = ap.parse_args(argv)

    t0 = time.time()
    before = {p.name: chs.sha256(p) for p in sorted(args.raw.glob("*.xlsx"))}
    t = chs.build_tables(args.raw)
    after = {p.name: chs.sha256(p) for p in sorted(args.raw.glob("*.xlsx"))}
    if before != after:
        sys.exit("원본 엑셀이 작업 중에 바뀌었습니다. 멈춥니다.")
    c = t["checks"]
    print(f"원본 읽기 {time.time() - t0:.0f}초: 시군구 {c['rows_long']:,}행 · 지역 {c['regions']}곳"
          f"(2025 최하위 {c['lowest_2025']} · 상위 시 {c['aggregates_2025']}) · 유의 변화 {len(t['sig']):,}건")
    print(f"공식 중앙값 대조: 2025년 {c['official_2025_exact']}/{c['official_2025_compared']} 일치, "
          f"전체 {c['official_exact']}/{c['official_compared']} 일치, 최대 차이 {c['official_max_absdiff']}%p")
    print(f"원본 문제 재확인: Q1(23·24번 시트=22번) {c['q1_sheets_23_24_equal_22']} · Q2(46번 2024·25 빈 행) "
          f"{c['q2_sheet46_empty_2024_25_rows']} · 시도 #N/A {sum(c['sido_na_cells'].values())}칸")

    bad = validate(t)
    if bad:
        sys.exit("검증 실패:\n  - " + "\n  - ".join(bad))

    sheets = chs.to_sheets(t, datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"))
    write_csvs(sheets, c, t["official"], args.out)
    print("CSV 저장: " + str(args.out.relative_to(ROOT)).replace("\\", "/") + " — "
          + ", ".join(f"{k} {len(v['rows']):,}행" for k, v in sheets.items()))

    if args.push:
        print("시트 쓰기:")
        push(sheets)
        print("완료. 대시보드에서 '새로고침'을 누르면 반영됩니다.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
