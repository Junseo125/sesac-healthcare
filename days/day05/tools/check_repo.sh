#!/usr/bin/env bash
# check_repo.sh — 저장소 인수인계 점검기 (Day05 1교시에 만듦, 수업용)
# 사용법 : bash check_repo.sh 점검할폴더
# 출력   : 마크다운 점검 결과(화면). 파일로 남기려면 > 파일.md 로 저장
r="${1:-.}"
if [ ! -d "$r" ]; then echo "폴더가 없습니다: $r"; exit 1; fi
cd "$r" || exit 1
ex="--exclude-dir=.git --exclude-dir=.venv --exclude-dir=node_modules"
mark() { if [ "$1" -eq 0 ]; then echo "✅ 0건"; else echo "⚠️ $1건"; fi; }

echo "# 저장소 인수인계 점검 결과"
echo ""
echo "- 점검 폴더: $(basename "$(pwd)")"
echo "- 파일 수: $(find . -type f -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/node_modules/*' | wc -l | tr -d ' ')개"
echo ""
echo "## 1. 다시 실행할 수 있나"
echo ""
echo "| 점검 | 결과 | 찾은 곳 |"
echo "|---|---|---|"
if [ -f README.md ]; then
  n=$(grep -ciE '^## *(실행|run|how to run)' README.md)
  if [ "$n" -gt 0 ] && grep -qE '(bash|python|uv run|python3) ' README.md; then echo "| README에 실행 명령 | ✅ 있음 | README.md |"; else echo "| README에 실행 명령 | ⚠️ 명령 없음 | README.md |"; fi
  if grep -qiE '^## *(데이터|data)' README.md; then echo "| README에 데이터 출처 칸 | ✅ 있음 | README.md |"; else echo "| README에 데이터 출처 칸 | ⚠️ 없음 | README.md |"; fi
else
  echo "| README.md | ⚠️ 파일 없음 | - |"
fi
a=$(grep -rnoE $ex '[A-Za-z]:[/\\]Users[^"'"'"' ]*' . | wc -l | tr -d ' ')
echo "| 내 PC에만 있는 경로(C드라이브 사용자 폴더) | $(mark "$a") | $(grep -rlE $ex '[A-Za-z]:[/\\]Users' . | tr '\n' ' ') |"
lk=$(find . -name uv.lock -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/node_modules/*' | tr '\n' ' ')
if [ -n "$lk" ]; then
  echo "| 패키지 버전 고정 | ✅ uv.lock 있음 | $lk|"
elif [ -f requirements.txt ]; then
  v=$(grep -vE '^[[:space:]]*(#|$)' requirements.txt | grep -vc '==')
  echo "| 버전 없는 패키지 | $(mark "$v") | requirements.txt |"
else
  echo "| 패키지 버전 기록 | ⚠️ 없음(uv.lock·requirements.txt) | - |"
fi
f=$(find . -type f -iname '*final*' -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/node_modules/*' | wc -l | tr -d ' ')
echo "| 이름에 final이 들어간 파일 | $f개 | $(find . -type f -iname '*final*' -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/node_modules/*' | tr '\n' ' ') |"
echo ""
echo "## 2. 숫자가 맞나"
echo ""
echo "| 문서에 적힌 퍼센트 | 파일 |"
echo "|---|---|"
grep -rnoE $ex '[0-9]+(\.[0-9]+)?%' --include='*.md' --include='*.txt' --include='*.ipynb' . | while IFS=: read -r file line val; do echo "| $val | $file:$line |"; done
echo ""
echo "## 3. 데이터 상태 (CSV마다)"
echo ""
echo "| 파일 | 행 수 | 같은 ID 중복 | 빈칸 있는 행 | 날짜에 / |"
echo "|---|---|---|---|---|"
find . -type f -name '*.csv' -not -path '*/.git/*' -not -path '*/.venv/*' -not -path '*/node_modules/*' | sort | while read -r c; do
  rows=$(( $(wc -l < "$c") - 1 ))
  if head -1 "$c" | cut -d, -f1 | grep -qiE '(id|_no)$'; then d=$(tail -n +2 "$c" | cut -d, -f1 | sort | uniq -d | tr '\n' ' '); else d="(첫 칸이 ID 아님)"; fi
  e=$(tail -n +2 "$c" | grep -cE ',,|,$')
  s=$(tail -n +2 "$c" | grep -cE '[0-9]{4}/[0-9]{2}/[0-9]{2}')
  echo "| $c | $rows | ${d:-없음} | $e | $s |"
done
echo ""
echo "## 4. 밖으로 나가면 안 되는 것"
echo ""
echo "| 점검 | 결과 | 찾은 곳 |"
echo "|---|---|---|"
kp='(api_?key|secret|token|passw(or)?d)[a-z_]*[[:space:]]*[=:][[:space:]]*[^[:space:]$]'
k=$(grep -rniE $ex "$kp" . | wc -l | tr -d ' ')
echo "| 키·비밀번호 | $(mark "$k") | $(grep -rliE $ex "$kp" . | tr '\n' ' ') |"
p=$(grep -rnoE $ex '01[016789]-[0-9]{3,4}-[0-9]{4}' . | wc -l | tr -d ' ')
echo "| 전화번호 모양 | $(mark "$p") | $(grep -rlE $ex '01[016789]-[0-9]{3,4}-[0-9]{4}' . | tr '\n' ' ') |"
if [ -f .gitignore ] && grep -qx '.env' .gitignore; then echo "| .gitignore에 .env | ✅ 있음 | .gitignore |"; else echo "| .gitignore에 .env | ⚠️ 없음 | - |"; fi
