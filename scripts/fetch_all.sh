#!/usr/bin/env bash
# 서울 열린데이터광장 API 하나를 처음부터 끝까지 모두 받는다.
# 사용법: bash scripts/fetch_all.sh 서비스이름
#   예)   bash scripts/fetch_all.sh TbPharmacyOperateInfo
set -euo pipefail

SVC="${1:?서비스 이름을 주세요. 예: bash scripts/fetch_all.sh TbPharmacyOperateInfo}"
SIZE=1000                                              # 서울 API 한 번에 최대 1000건
API_HOST="${API_HOST:-http://openapi.seoul.go.kr:8088}"
SEOUL_KEY=$(grep '^SEOUL_KEY=' .env | cut -d= -f2- | tr -d '\r')
DAY=$(date +%Y%m%d)
OUT="data/raw/seoul/$SVC/$DAY"
mkdir -p "$OUT" docs/data_sources

# ① 한 쪽 받기: 받은 파일의 결과 코드가 INFO-000이 아니면 멈춘다
get_page() {   # $1=시작번호 $2=끝번호 $3=저장할 파일
  curl -sS --fail -m 30 -o "$3" "$API_HOST/$SEOUL_KEY/json/$SVC/$1/$2/"
  local code
  code=$(jq -r --arg s "$SVC" '.[$s].RESULT.CODE // .RESULT.CODE // empty' "$3" 2>/dev/null || true)
  if [ "$code" != "INFO-000" ]; then
    echo "❌ $1~$2번 실패: $(head -c 200 "$3")" >&2
    exit 1
  fi
}

# ② 1건만 먼저 받아 전체 건수를 알아낸다
get_page 1 1 "$OUT/probe.json"
TOTAL=$(jq -r --arg s "$SVC" '.[$s].list_total_count' "$OUT/probe.json")
rm "$OUT/probe.json"
PAGES=$(( (TOTAL + SIZE - 1) / SIZE ))
echo "📦 $SVC 전체 ${TOTAL}건 → ${SIZE}건씩 ${PAGES}쪽"

# ③ 모든 쪽 받기
for (( p=1; p<=PAGES; p++ )); do
  START=$(( (p - 1) * SIZE + 1 ))
  END=$(( p * SIZE ))
  get_page "$START" "$END" "$OUT/page_$(printf '%03d' "$p").json"
  echo "  ✔ ${p}/${PAGES}쪽 (${START}~${END})"
  sleep 0.5
done

# ④ 받은 수 = 전체 건수 검증 + 수집 기록
GOT=$(jq -s --arg s "$SVC" '[.[][$s].row[]] | length' "$OUT"/page_*.json)
printf '%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "$SVC" "$TOTAL" "$GOT" "$OUT" >> docs/data_sources/collect_log.tsv
if [ "$GOT" -ne "$TOTAL" ]; then
  echo "❌ 받은 수 $GOT ≠ 전체 $TOTAL" >&2
  exit 1
fi
echo "✅ 받은 수 $GOT = 전체 $TOTAL · 저장: $OUT"