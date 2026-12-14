#!/usr/bin/env bash
# 서울 25개 구 실시간 대기질을 지금 한 번 받아, 시간별 기록 CSV에 덧붙인다.
# 사용법: bash scripts/air_snapshot.sh      (매 교시 시작마다 한 번)
set -euo pipefail                                    # 중간에 하나라도 실패하면 즉시 멈춤

API_HOST="${API_HOST:-http://openapi.seoul.go.kr:8088}"
SEOUL_KEY=$(grep '^SEOUL_KEY=' .env | cut -d= -f2- | tr -d '\r')
mkdir -p data/raw/seoul/air data/interim
RAW="data/raw/seoul/air/air_$(date +%Y%m%d_%H%M).json"
CSV="data/interim/air_timeseries.csv"

curl -sS --fail -m 30 -o "$RAW" "$API_HOST/$SEOUL_KEY/json/RealtimeCityAir/1/25/"
if ! jq -e '.RealtimeCityAir.RESULT.CODE == "INFO-000"' "$RAW" > /dev/null 2>&1; then
  echo "❌ 실패: $(head -c 200 "$RAW")" >&2
  exit 1
fi

STAMP=$(jq -r '.RealtimeCityAir.row[0].MSRMT_DT' "$RAW")
[ -f "$CSV" ] || echo '측정시각,권역,구,PM10,PM25,통합지수,등급' > "$CSV"
if grep -q "^\"$STAMP\"," "$CSV"; then
  echo "⏭  $STAMP 측정분은 이미 기록돼 있습니다(대기질은 1시간마다 갱신)."
  exit 0
fi
jq -r '.RealtimeCityAir.row[] | [.MSRMT_DT, .SAREA_NM, .MSRSTN_NM, .PM, .FPM, .CAI_IDX, .CAI_GRD] | @csv' "$RAW" | tr -d '\r' >> "$CSV"
N=$(jq '.RealtimeCityAir.row | length' "$RAW")
echo "✅ $STAMP 측정분 ${N}개 구 추가 → $CSV (지금까지 $(( $(wc -l < "$CSV") - 1 ))줄)"
