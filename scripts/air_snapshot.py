"""서울 25개 구 실시간 대기질을 지금 한 번 받아, 시간별 기록 CSV에 덧붙인다.

scripts/air_snapshot.sh 의 파이썬 판(표준 라이브러리만 사용, curl·jq 불필요).
사용법: python scripts/air_snapshot.py      (프로젝트 루트에서, 매 교시 시작마다 한 번)
"""

import csv
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

API_HOST = os.environ.get("API_HOST") or "http://openapi.seoul.go.kr:8088"  # ${API_HOST:-기본값}
HEADER = "측정시각,권역,구,PM10,PM25,통합지수,등급\n"
FIELDS = ["MSRMT_DT", "SAREA_NM", "MSRSTN_NM", "PM", "FPM", "CAI_IDX", "CAI_GRD"]


def read_key(env_path: Path = Path(".env")) -> str:
    """grep '^SEOUL_KEY=' .env | cut -d= -f2- | tr -d '\\r'"""
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if line.startswith("SEOUL_KEY="):
            return line.split("=", 1)[1].strip("\r")
    sys.exit("❌ .env 에 SEOUL_KEY= 줄이 없습니다")  # set -u 처럼: 없는 값이면 멈춤


def main() -> int:
    # Windows 콘솔(cp949)에서도 ✅·❌·⏭ 가 깨지거나 오류 나지 않게
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    key = read_key()
    raw_dir = Path("data/raw/seoul/air")
    raw_dir.mkdir(parents=True, exist_ok=True)
    Path("data/interim").mkdir(parents=True, exist_ok=True)
    raw = raw_dir / f"air_{datetime.now():%Y%m%d_%H%M}.json"
    out = Path("data/interim/air_timeseries.csv")

    # curl -sS --fail -m 30 -o "$RAW" URL  (HTTP 오류·30초 초과면 예외로 멈춤)
    url = f"{API_HOST}/{key}/json/RealtimeCityAir/1/25/"
    with urllib.request.urlopen(url, timeout=30) as resp:
        body = resp.read()
    raw.write_bytes(body)

    # jq -e '.RealtimeCityAir.RESULT.CODE == "INFO-000"'
    try:
        data = json.loads(body)
        ok = data["RealtimeCityAir"]["RESULT"]["CODE"] == "INFO-000"
    except (ValueError, KeyError, TypeError):
        ok = False
    if not ok:
        print(f"❌ 실패: {body[:200].decode('utf-8', 'replace')}", file=sys.stderr)
        return 1

    rows = data["RealtimeCityAir"]["row"]
    stamp = rows[0]["MSRMT_DT"]

    if not out.exists():  # [ -f "$CSV" ] || echo 머리줄 > "$CSV"
        out.write_text(HEADER, encoding="utf-8", newline="")

    # grep -q "^\"$STAMP\"," "$CSV"
    with out.open(encoding="utf-8") as f:
        if any(line.startswith(f'"{stamp}",') for line in f):
            print(f"⏭  {stamp} 측정분은 이미 기록돼 있습니다(대기질은 1시간마다 갱신).")
            return 0

    # jq @csv 와 같은 모양: 글자는 "따옴표", 숫자는 그대로(9.0)
    with out.open("a", encoding="utf-8", newline="") as f:
        w = csv.writer(f, quoting=csv.QUOTE_NONNUMERIC, lineterminator="\n")
        for r in rows:
            w.writerow([r[k] for k in FIELDS])

    with out.open(encoding="utf-8") as f:
        total = sum(1 for _ in f) - 1
    print(f"✅ {stamp} 측정분 {len(rows)}개 구 추가 → {out.as_posix()} (지금까지 {total}줄)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
