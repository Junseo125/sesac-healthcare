#!/usr/bin/env bash
# 공공데이터포털 '파일데이터' 하나를 내려받아 날짜 폴더에 보관하고 송장(manifest)을 남긴다.
# 사용법: bash scripts/fetch_hira_file.sh [데이터번호]      (기본 15051059 = HIRA 전국 병의원 및 약국 현황)
set -euo pipefail

DS="${1:-15051059}"
PORTAL="${PORTAL:-https://www.data.go.kr}"
DAY=$(date +%Y%m%d)
OUT="data/raw/hira_file/$DAY"
MANIFEST="docs/data_sources/hira_manifest.tsv"
mkdir -p "$OUT" docs/data_sources

# 필요한 도구가 없으면 엉뚱한 오류가 나기 전에 먼저 알린다 (zip 검사는 unzip 대신 파이썬으로: Git Bash에는 unzip이 없을 수 있다)
for tool in curl jq shasum python; do
  if ! command -v "$tool" > /dev/null; then
    echo "❌ '$tool' 명령이 없습니다. 설치하거나 가상환경(.venv)을 켠 뒤 다시 실행하세요." >&2
    exit 1
  fi
done

# ① 데이터 페이지에서 '상세 번호(uddi:…)'를 찾는다
DPK=$(curl -sS --fail -m 30 "$PORTAL/data/$DS/fileData.do" | grep -o "uddi:[0-9a-f-]*" | head -1 || true)
if [ -z "$DPK" ]; then
  echo "❌ $DS 데이터 페이지에서 상세 번호를 찾지 못했습니다(번호 확인)." >&2
  exit 1
fi

# ② 파일 정보(파일 ID·이름)를 묻는다
curl -sS --fail -m 30 -o "$OUT/file_info.json" \
  "$PORTAL/tcs/dss/selectFileDataDownload.do?publicDataPk=$DS&publicDataDetailPk=$DPK"
if ! jq -e '.status == true and .atchFileId != null' "$OUT/file_info.json" > /dev/null; then
  echo "❌ 파일 정보 요청 실패: $(head -c 200 "$OUT/file_info.json")" >&2
  exit 1
fi
FID=$(jq -r '.atchFileId' "$OUT/file_info.json")
SN=$(jq -r '.fileDetailSn' "$OUT/file_info.json")
NAME=$(jq -r '.dataSetFileDetailInfo.dataNm' "$OUT/file_info.json")

# ③ 받기: 임시 이름으로 받은 뒤, 압축 파일이 멀쥩할 때만 진짜 이름으로 바꾼다
ZIP="$OUT/${DS}.zip"
curl -sS --fail -m 600 -o "$ZIP.part" "$PORTAL/cmm/cmm/fileDownload.do?atchFileId=$FID&fileDetailSn=$SN"
if ! python -c 'import sys, zipfile; sys.exit(zipfile.ZipFile(sys.argv[1]).testzip() is not None)' "$ZIP.part" 2> /dev/null; then
  echo "❌ 받은 파일이 온전한 zip이 아닙니다: $(head -c 200 "$ZIP.part" | tr -d '\0')" >&2
  rm -f "$ZIP.part"
  exit 1
fi
mv "$ZIP.part" "$ZIP"

# ④ 송장: 지문(SHA-256)이 지난번과 같으면 '변화 없음'
SHA=$(shasum -a 256 "$ZIP" | cut -d' ' -f1)
BYTES=$(wc -c < "$ZIP" | tr -d ' ')
FILES=$(python -c 'import sys, zipfile; print(len(zipfile.ZipFile(sys.argv[1]).namelist()))' "$ZIP" | tr -d '\r')
LAST=$(tail -n 1 "$MANIFEST" 2>/dev/null | cut -f5 || true)
[ -f "$MANIFEST" ] || printf '받은시각\t데이터\t이름\t바이트\tSHA256\t파일수\t경로\n' > "$MANIFEST"
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\n' "$(date '+%F %T')" "$DS" "$NAME" "$BYTES" "$SHA" "$FILES" "$ZIP" >> "$MANIFEST"
if [ "$SHA" = "$LAST" ]; then
  echo "⏭  지난번과 같은 파일입니다(지문 ${SHA:0:12}). 기관이 아직 새 분기 자료를 올리지 않았습니다."
else
  echo "✅ $NAME · ${BYTES}바이트 · CSV ${FILES}개 · 지문 ${SHA:0:12} → $ZIP"
fi