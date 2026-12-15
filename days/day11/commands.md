# Day11 오늘 친 명령 (history에서 curl·jq·sort·uniq·comm·for 줄 마지막 40개)

```bash
code scripts/air_snapshot.sh
# 사용법: bash scripts/air_snapshot.sh      (매 교시 시작마다 한 번)
curl -sS --fail -m 30 -o "$RAW" "$API_HOST/$SEOUL_KEY/json/RealtimeCityAir/1/25/"
if ! jq -e '.RealtimeCityAir.RESULT.CODE == "INFO-000"' "$RAW" > /dev/null 2>&1; then   echo "❌ 실패: $(head -c 200 "$RAW")" >&2;   exit 1; fi
STAMP=$(jq -r '.RealtimeCityAir.row[0].MSRMT_DT' "$RAW")
# 사용법: bash scripts/fetch_all.sh 서비스이름
#   예)   bash scripts/fetch_all.sh TbPharmacyOperateInfo
SVC="${1:?서비스 이름을 주세요. 예: bash scripts/fetch_all.sh TbPharmacyOperateInfo}"
bash scripts/air_snapshot.sh ; echo "종료 코드: $?"
bash scripts/air_snapshot.sh ; echo "종료 코드: $?"
curl -s "$API/TbPharmacyOperateInfo/1/1/" | jq '.TbPharmacyOperateInfo.list_total_count'
curl -s "$API/TbPharmacyOperateInfo/1/1/" | jq '.TbPharmacyOperateInfo.row[0]'
curl -s "$API/TbPharmacyOperateInfo/1/1001/" | head -c 300; echo
curl -sS "$API/TbPharmacyOperateInfo/1/1/" | jq '.TbPharmacyOperateInfo.list_total_count'
curl -sS "$API/TbPharmacyOperateInfo/1/1/" | jq '.TbPharmacyOperateInfo.row[0]'
TOTAL=$(curl -s "$API/TbPharmacyOperateInfo/1/1/" | jq '.TbPharmacyOperateInfo.list_total_count')
for START in $(seq 1 1000 $TOTAL); do   END=$((START + 999));   FILE=$P/page_$(printf '%03d' $(( (START - 1) / 1000 + 1 ))).json;   curl -s -o $FILE "$API/TbPharmacyOperateInfo/$START/$END/";   echo "$START~$END → $FILE $(jq -r '.TbPharmacyOperateInfo.RESULT.CODE' $FILE)";   sleep 0.5; done
jq -s '[.[].TbPharmacyOperateInfo.row[]] | length' $P/page_*.json     # ③ 받은 건수 합계
jq -r '.TbPharmacyOperateInfo.row[].HPID' $P/page_*.json | sort | uniq -d | wc -l   # ④ 중복 번호 수
GOT=$(jq -s '[.[].TbPharmacyOperateInfo.row[]] | length' $P/page_*.json)
GOT=$(jq -s '[.[].TbPharmacyOperateInfo.row[]] | length' $P/page_*.json)
jq -s '[.[].TbPharmacyOperateInfo.row[]]' $P/page_*.json > data/interim/pharmacy_all.json
jq 'length' $PH
jq -r '.[].DUTYADDR' $PH | cut -d' ' -f2 | sort | uniq -c | sort -rn | head -5
jq -r '.[].DUTYADDR' $PH | cut -d' ' -f2 | grep -c '^영등포구$'
jq -r '.[].DUTYADDR' $PH | cut -d' ' -f2 | grep -v '구$' | sort | uniq -c
jq '[.[] | select(.DUTYTIME7S != null)] | length' $PH
jq '[.[] | select(.DUTYTIME7S != null and .DUTYTIME7S <= "2100" and .DUTYTIME7C > "2100")] | length' $PH
jq '[.[] | select(.DUTYTIME7S != null and .DUTYTIME7C < .DUTYTIME7S)] | length' $PH
jq -r '.[] | select(.DUTYTIME7S != null and .DUTYTIME7C < .DUTYTIME7S) | "\(.DUTYNAME) \(.DUTYTIME7S)~\(.DUTYTIME7C)"' $PH | head
jq -r '.[] | select(.DUTYADDR | contains("영등포구")) | select(.DUTYTIME7S != null and .DUTYTIME7S <= "2100" and .DUTYTIME7C > "2100") | [.DUTYNAME, .DUTYADDR, .DUTYTEL1, "\(.DUTYTIME7S)~\(.DUTYTIME7C)"] | @tsv' $PH > days/day11/ydp_sun21.tsv
sort -t$'\t' -k4 days/day11/ydp_sun21.tsv | tail -3          # 가장 늦게 닫는 3곳
bash scripts/fetch_all.sh TbPharmacyOperateInfo
# 사용법: bash scripts/fetch_all.sh 서비스이름
#   예)   bash scripts/fetch_all.sh TbPharmacyOperateInfo
SVC="${1:?서비스 이름을 주세요. 예: bash scripts/fetch_all.sh TbPharmacyOperateInfo}"
[200~bash scripts/air_snapshot.sh ; echo "종료 코드: $?"
# 사용법: bash scripts/fetch_all.sh 서비스이름
#   예)   bash scripts/fetch_all.sh TbPharmacyOperateInfo
SVC="${1:?서비스 이름을 주세요. 예: bash scripts/fetch_all.sh TbPharmacyOperateInfo}"
```
