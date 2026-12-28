"""build_dashboard.py — 질병관리청 원본 CSV로 감염병 대시보드(HTML 한 파일)를 만든다 (Day16)

실행: uv run python days/day16/tools/build_dashboard.py
읽는 것: data/raw/kdca/20261221/ili_season.csv · monthly_2025.csv · monthly_2026.csv
         data/region_*.csv (raw 폴더에 없으면 data/ 에서 찾는다)
쓰는 것: reports/day16/kdca_dashboard.html (인터넷 없이 열리는 한 파일)

원본 특징: 글자표 CP949 · 머리글 없음 · 줄 끝 쉼표(빈 칸 1개) · ILI 결측은 '집계 중' 글자.
검증: 월별 행은 '연간 합계 = 1~12월 합', 지역 행은 '전국 = 시도 합'이 맞지 않으면 멈춘다.
"""
import csv
import hashlib
import json
import re
import sys
from pathlib import Path

RAW = Path("data/raw/kdca/20261221")
REGION_DIRS = [RAW, Path("data")]
TEMPLATE = Path(__file__).with_name("dashboard_template.html")
OUT = Path("reports/day16/kdca_dashboard.html")

PORTAL_UPDATED = "2026-12-17 23:59"   # data/안내.txt: 포털 최종 업데이트
PARTIAL_MONTH = 12                     # 2026년 12월은 17일까지만 집계(잠정)

# 유행기준(외래 1,000명당). 12.9 = docs/day04_src_flu.txt, 9.1 = day16 노트북 셀 D16-21.
# 2024-2025 절기 기준은 저장소에 출처가 없어 넣지 않는다.
ILI_THRESHOLD = {"2025-2026": 9.1, "2026-2027": 12.9}

# 지역 파일의 시도 열 순서(머리글이 없어 추정). 2025년 '건수 ÷ 10만명당'으로 거꾸로 구한 인구가
# 각 시도 인구와 맞는지로 확인했다(세종≈39만, 제주≈67만, 전북≈173만, 전남≈178만 등).
# 14번째 열은 2025년 모든 파일에서 0(비율 0.00)이라 이름을 붙이지 않는다.
REGIONS = ["서울", "부산", "대구", "인천", "광주", "대전", "울산", "세종", "경기",
           "강원", "충북", "충남", "전북", "미상(14번째 열)", "전남", "경북", "경남", "제주"]
REGION_FILES = {  # 질병명: {계열: 파일}
    "수두": {"2025_n": "region_varicella_2025_n.csv", "2025_rate": "region_varicella_2025_rate.csv"},
    "성홍열": {"2025_n": "region_scarlet_2025_n.csv", "2025_rate": "region_scarlet_2025_rate.csv"},
    "쯔쯔가무시증": {"2025_n": "region_tsutsu_2025_n.csv", "2025_rate": "region_tsutsu_2025_rate.csv",
                 "2026_n": "region_tsutsu_2026_n.csv"},
}


def read_rows(path):
    """CP949·머리글 없음·줄 끝 빈 칸을 처리해 행 목록으로 읽는다."""
    with open(path, encoding="cp949", newline="") as f:
        rows = list(csv.reader(f))
    return [r[:-1] if r and r[-1] == "" else r for r in rows if r]


def num(s):
    try:
        return float(s) if "." in s else int(s)
    except ValueError:
        return None


def find(name):
    for d in REGION_DIRS:
        if (d / name).exists():
            return d / name
    sys.exit(f"없음: {name} ({', '.join(map(str, REGION_DIRS))} 확인)")


def load_monthly():
    by_name = {}
    for year in (2025, 2026):
        for r in read_rows(RAW / f"monthly_{year}.csv"):
            grade, raw_name, total, months = r[0], r[1], num(r[2]), [num(v) for v in r[3:15]]
            if len(months) != 12 or None in months or total != sum(months):
                sys.exit(f"monthly_{year}: '{raw_name}' 연간 합계 {total} ≠ 월 합 {sum(m or 0 for m in months)}")
            name = raw_name.lstrip("@")
            d = by_name.setdefault(name, {"name": name, "grade": grade, "mark": raw_name.startswith("@")})
            d[str(year)] = {"total": total, "m": months}
    return list(by_name.values())


def load_ili():
    seasons = []
    for r in read_rows(RAW / "ili_season.csv"):
        label = re.search(r"\((\d{4}-\d{4})", r[0]).group(1)
        vals = [num(v) for v in r[1:53]]
        vals += [None] * (52 - len(vals))
        seasons.append({"label": label, "values": vals,
                        "pending": next((i for i, v in enumerate(r[1:53]) if v and num(v) is None), None)})
    weeks = [(35 + i) % 52 + 1 for i in range(52)]   # 36,37,…,52,1,…,35
    return {"weeks": weeks, "seasons": seasons, "thresholds": ILI_THRESHOLD}


def load_regions():
    out = {}
    for disease, files in REGION_FILES.items():
        series = {}
        for key, fname in files.items():
            (r,) = read_rows(find(fname))
            if r[0] != disease:
                sys.exit(f"{fname}: 질병명 '{r[0]}' ≠ '{disease}'")
            total, vals = num(r[1]), [num(v) for v in r[2:]]
            if len(vals) != len(REGIONS):
                sys.exit(f"{fname}: 시도 칸 {len(vals)}개 (기대 {len(REGIONS)})")
            if key.endswith("_n") and total != sum(vals):
                sys.exit(f"{fname}: 전국 {total} ≠ 시도 합 {sum(vals)}")
            series[key] = {"total": total, "values": vals}
        out[disease] = series
    return out


def main():
    monthly, ili, regions = load_monthly(), load_ili(), load_regions()
    sources = [RAW / "ili_season.csv", RAW / "monthly_2025.csv", RAW / "monthly_2026.csv"]
    sources += [find(f) for files in REGION_FILES.values() for f in files.values()]
    data = {
        "meta": {"updated": PORTAL_UPDATED, "partialMonth": PARTIAL_MONTH,
                 "sources": [{"file": p.name, "sha": hashlib.sha256(p.read_bytes()).hexdigest()[:12]}
                             for p in sources]},
        "monthly": monthly, "ili": ili, "regions": {"labels": REGIONS, "series": regions},
    }
    html = TEMPLATE.read_text(encoding="utf-8")
    marker = "/*__DATA__*/null"
    if marker not in html:
        sys.exit(f"템플릿에 {marker} 자리가 없습니다")
    payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html.replace(marker, payload), encoding="utf-8")

    nonzero = sum(1 for d in monthly if d["2025"]["total"] or d["2026"]["total"])
    print(f"감염병 {len(monthly)}종 (신고 있음 {nonzero}종) · ILI 절기 {len(ili['seasons'])}개 · 지역 {len(regions)}종")
    for disease, s in regions.items():
        if "2025_rate" in s:   # 인구 역산으로 열 순서 확인용
            pops = [round(n / r * 1e5 / 1e4) if r else None
                    for n, r in zip(s["2025_n"]["values"], s["2025_rate"]["values"])]
            print(f"  {disease} 역산 인구(만 명): " + ", ".join(f"{g}{p}" for g, p in zip(REGIONS, pops)))
    print(f"저장: {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
