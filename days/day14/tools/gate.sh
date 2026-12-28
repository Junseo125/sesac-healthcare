#!/bin/bash
# gate.sh — 검사 결과 접수 파일 품질 게이트 (Day14 6교시)
# 사용: bash days/day14/tools/gate.sh data/synthetic/day14/inbox/lab_results_2026-12-10.csv
# 통과(종료코드 0): data/processed/day14/accepted/ 로 복사 + reports/quality/day14_daily_positives.tsv 에 양성 수 기록
# 실패(종료코드 1): 아무것도 복사·기록하지 않고 멈춘다 → 뒤에 && 로 이어진 단계도 실행되지 않는다
f=$1
if [ ! -f "$f" ]; then echo "파일 없음: $f"; exit 2; fi

# ① 품질 검사 — 실패하면(종료코드 1) || 뒤가 실행되고 exit 1 로 스크립트가 끝난다
uv run python -m hc.quality "$f" || { echo "⛔ 게이트 닫힘 — 집계에 넣지 않음: $(basename "$f")"; exit 1; }

# ② 통과한 파일만 집계 폴더로
mkdir -p data/processed/day14/accepted reports/quality
cp "$f" data/processed/day14/accepted/

# ③ 날짜별 양성 수 기록(같은 날짜가 이미 있으면 덧붙이지 않음)
day=$(basename "$f" .csv | cut -c13-22)
pos=$(awk -F, '$9 == "양성"' "$f" | wc -l | tr -d ' ')
led=reports/quality/day14_daily_positives.tsv
[ -f "$led" ] || printf 'report_date\tpositives\n' > "$led"
awk -F'\t' -v d="$day" '$1 == d {found = 1} END {exit !found}' "$led" || printf '%s\t%s\n' "$day" "$pos" >> "$led"
echo "🟢 게이트 열림 — 집계 반영: $day 양성 $pos"
