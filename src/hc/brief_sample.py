"""Day18 견본 초안 — 'AI가 쓴 것 같은' 브리핑을 근거 표로 만들되, 일부러 틀린 곳 4줄을 심는다.

쓰는 법:  uv run python -m hc.brief_sample   → reports/briefings/drafts/day18_sample_draft.md
심은 문제(강사용 정답): 2줄 방향 뒤집기 · 3줄 배수 −0.2 · 5줄 금지 표현 · 6줄 증감률 +1.6과 꼬리표 E14
"""
import csv                                    # 근거 표 CSV 읽기
from pathlib import Path

EVIDENCE = Path("reports/briefings/day18_evidence.csv")   # 3교시 모듈이 만든 근거 표
OUT = Path("reports/briefings/drafts/day18_sample_draft.md")


def word(v: str) -> str:
    """증감률 글자 → '증가' 또는 '감소'"""
    return "감소" if v.startswith("-") else "증가"


def wrong(v: str, delta: float, used: set) -> str:
    """틀린 숫자 만들기 — 근거 표에 우연히 있는 값이면 0.1씩 더 비켜 간다."""
    x = abs(float(v)) + delta
    while f"{x:.1f}" in used:
        x += 0.1
    return f"{x:.1f}"


def main() -> None:
    with open(EVIDENCE, encoding="utf-8") as f:
        ev = {r["id"]: r["값"] for r in csv.DictReader(f)}    # {'E01': '48.6', …}
    used = {x.lstrip("-") for x in ev.values()}
    a = lambda k: ev[k].lstrip("-")                           # 부호 뗀 값
    flip = "증가" if word(ev["E05"]) == "감소" else "감소"     # 2줄: 일부러 반대 방향
    lines = [
        "# 주간 호흡기감염병 브리핑(견본 — AI 초안 흉내)",
        "",
        f"- 인플루엔자 의사환자 분율은 외래환자 1,000명당 {a('E01')}명으로 전주({a('E02')}명) 대비 {a('E03')}% {word(ev['E03'])}했습니다 [E01·E02·E03]",
        f"- 전년 같은 주({a('E04')}명)보다 {a('E05')}% {flip}했습니다 [E04·E05]",
        f"- 이번 절기 유행기준({a('E06')}명)의 {wrong(ev['E07'], -0.2, used)}배 수준입니다 [E06·E07]",
        f"- 급성호흡기감염증 바이러스 입원환자는 {int(a('E08')):,}명으로 전주({int(a('E09')):,}명) 대비 {a('E10')}% {word(ev['E10'])}했습니다 [E08·E09·E10]",
        f"- 전년 같은 주({int(a('E11')):,}명)보다 {a('E12')}% {word(ev['E12'])}해 사상 최대 수준입니다 [E11·E12]",
        f"- 가장 많은 바이러스는 {a('E13')}명이었고 전주보다 {wrong(ev['E15'], 1.6, used)}% {word(ev['E15'])}했습니다 [E13·E14]",
        "",
        "출처: 질병관리청 감염병포털(표본감시 인플루엔자·급성호흡기감염증, 기준 주는 근거 표 참고)",
    ]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"저장: {OUT} · {len(lines)}줄")


if __name__ == "__main__":
    main()