#!/usr/bin/env bash
# Day18 발행 관문 — 검증기를 통과하고 사람이 승인한 초안만 발행한다.
# 쓰는 법:  bash scripts/day18_publish.sh 초안.md "승인자 이름"
# 종료 코드: 0 발행 · 1 반려(검증기 실패) · 2 승인 대기(승인자 없음)
set -u                                         # 정의 안 된 변수를 쓰면 바로 멈춤(오타 방지)
export PYTHONUTF8=1                            # 🪟 검증기의 이모지 출력이 cp949에서 깨지지 않게

draft="$1"                                     # 첫 번째 인자 = 초안 파일
approver="${2:-}"                              # 두 번째 인자 = 승인자(없으면 빈 글자 — set -u 에서도 안전)
ev="reports/briefings/day18_evidence.csv"      # 근거 표
log="docs/day18_approval_log.tsv"              # 승인 장부(반려·대기·승인 모두 한 줄씩)
out="reports/briefings/briefing_APPROVED.md"   # 발행본
now="$(date '+%F %H:%M')"                      # 기록 시각

if command -v sha256sum >/dev/null 2>&1; then  # 🪟·리눅스는 sha256sum, 🍎 Mac은 shasum
  fp="$(sha256sum "$ev" | cut -c1-12)"
else
  fp="$(shasum -a 256 "$ev" | cut -c1-12)"
fi

if ! uv run python -m hc.brief_check "$draft" "$ev"; then   # ① 검증기 — 실패하면 반려
  printf '%s\t%s\t%s\t%s\t%s\n' "$now" "$draft" "반려" "-" "$fp" >> "$log"
  echo "⛔ 반려 — 발행하지 않음"
  exit 1
fi

if [ -z "$approver" ]; then                    # ② 사람 승인 — 이름이 없으면 대기
  printf '%s\t%s\t%s\t%s\t%s\n' "$now" "$draft" "대기" "-" "$fp" >> "$log"
  echo "⏸ 승인 대기 — 승인자 이름을 넣어 다시 실행"
  exit 2
fi

{ cat "$draft"; echo; echo "승인: $approver · $now · 근거 표 지문 $fp"; } > "$out"   # ③ 발행본 = 초안 + 승인 줄
printf '%s\t%s\t%s\t%s\t%s\n' "$now" "$draft" "승인" "$approver" "$fp" >> "$log"
echo "✅ 발행: $out"
