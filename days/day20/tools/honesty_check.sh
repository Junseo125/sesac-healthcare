#!/usr/bin/env bash
# days/day20/tools/honesty_check.sh — 설계 메모 규칙 R1~R6을 파일에서 확인하는 '속이지 않기' 점검기
# 실행: bash days/day20/tools/honesty_check.sh        (통과 8/8 이면 종료 코드 0, 아니면 1)
LONG=data/processed/day20_seoul_long.csv     # 대시보드가 읽는 긴 표
APP=apps/dashboard/app.py                    # 대시보드 화면 파일
SAMPLE=reports/day20_download_sample.csv     # 내려받기 견본(6교시 📓가 만듦)
pass=0                                       # 통과한 점검 수

check() {                                    # check "이름" 명령… → 명령이 성공하면 ✅, 아니면 ❌
  local name="$1"; shift
  if "$@" > /dev/null 2>&1; then echo "✅ $name"; pass=$((pass + 1)); else echo "❌ $name"; fi
}

check "긴 표가 있고 391줄(머리글 1 + 390)" test "$(wc -l < "$LONG" 2>/dev/null | tr -d ' ')" = 391
check "R1 연도가 (지표·구)마다 오름차순" awk -F, 'NR > 1 { k = $1 FS $2; if (k == pk && $3 <= py) bad = 1; pk = k; py = $3 } END { exit bad }' "$LONG"
check "R2 신뢰구간 열(lo·hi)이 있다" grep -q ',lo,hi$' <(head -1 "$LONG")
check "R4 화면은 표준화율만(조율 crude 0번)" bash -c "grep -q '표준화율' $APP && ! grep -q 'crude' $APP"
check "R5 화면에 출처(cd.SOURCE)" grep -q 'cd.SOURCE' "$APP"
check "R5 내려받기 첫 줄이 # 출처" grep -q '^# 출처:' <(head -1 "$SAMPLE" 2>/dev/null)
check "R5 내려받기에 기준연도·정의" bash -c "grep -q '^# 기준연도:' $SAMPLE && grep -q '^# 정의:' $SAMPLE" 2>/dev/null
check "R6 빈 해를 잇지 않음(connectgaps=False)" grep -q 'connectgaps=False' "$APP"

echo "통과 $pass/8"
[ "$pass" -eq 8 ]                            # 마지막 명령의 성공/실패 = 이 스크립트의 종료 코드