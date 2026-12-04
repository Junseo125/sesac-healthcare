#!/usr/bin/env bash
# check_readme.sh — README 점검기 (Day05 2교시에 만듦, 수업용)
# 사용법 : bash check_readme.sh README파일 [실행명령을돌릴폴더]
# 하는 일: 7가지를 점검한다. ⑤는 '## 실행' 아래 첫 코드 블록을 실제로 돌려 성공하는지 본다
f="$1"
if [ ! -f "$f" ]; then echo "파일이 없습니다: $f"; exit 1; fi
d="${2:-$(dirname "$f")}"
ok=0
say() { if [ "$1" -eq 0 ]; then echo "| $2 | ✅ |"; ok=$((ok + 1)); else echo "| $2 | ⚠️ $3 |"; fi; }
has() {  # '## 제목' 아래에 빈 줄·'(여기에' 안내문이 아닌 내용이 한 줄 이상 있는가
  awk -v h="$1" '/^## /{on = ($0 ~ ("^## *" h)); next} on && NF && $0 !~ /여기에/ {n++} END {exit (n > 0 ? 0 : 1)}' "$f"
}
echo "| 점검 | 결과 |"
echo "|---|---|"
head -1 "$f" | grep -q '^# '; say $? "① 첫 줄이 '# 프로젝트 이름'" "첫 줄에 # 제목"
has "문제"; say $? "② ## 문제 — 누구의 어떤 문제인가" "내용 없음"
has "데이터"; say $? "③ ## 데이터 — 출처·이용 조건" "내용 없음"
cmd=$(mktemp)
awk '/^## *실행/{s=1; next} s && /^## /{exit} s && /^(```|~~~)/{if (c) exit; c=1; next} s && c {print}' "$f" > "$cmd"
[ -s "$cmd" ]; say $? "④ ## 실행 — 코드 블록 안에 명령" "코드 블록(~~~ 또는 \`\`\`) 없음"
if [ -s "$cmd" ]; then (cd "$d" && bash "$cmd" > /dev/null 2>&1); r=$?; else r=1; fi
say $r "⑤ 실행 명령이 실제로 성공" "실패(종료 코드 $r)"
rm -f "$cmd"
has "결과"; say $? "⑥ ## 결과 — 무엇이 나왔나" "내용 없음"
has "한계"; say $? "⑦ ## 한계 — 아직 못 하는 것" "내용 없음"
echo ""
echo "통과: $ok / 7"
