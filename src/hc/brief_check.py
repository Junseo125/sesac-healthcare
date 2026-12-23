"""Day18 브리핑 검증기 — 초안의 줄마다 숫자·근거 ID·증감 방향·금지어·출처 줄을 근거 표와 대조한다.

쓰는 법:  uv run python -m hc.brief_check 초안.md [근거표.csv]
종료 코드: 0 = 통과(반려 0줄) · 1 = 반려 있음
"""
import csv                                   # 근거 표 CSV 읽기
import re                                    # 숫자·근거 ID 찾기(정규식)
import sys                                   # 명령줄 인자 · 종료 코드
from pathlib import Path

EVIDENCE = Path("reports/briefings/day18_evidence.csv")
CONSTANTS = {"1,000", "1000"}                # 근거가 아닌 단위 숫자('외래 1,000명당')
BANNED = ["사상 최대", "역대", "처음으로", "확실", "반드시", "때문", "전망", "예상"]  # 근거 표에 없는 해석·단정
NUM = re.compile(r"(\d[\d,]*(?:\.\d+)?)\s*(명|%|배)")   # 단위가 붙은 숫자만 — '2026년'·'50주'는 대상 아님
TAG = re.compile(r"E\d{2}")                  # 근거 ID(E01 ~ E15)


def load(path=EVIDENCE) -> dict:
    """근거 표 → {'E01': ('48.6', '명(외래 1천 명당)'), …}"""
    with open(path, encoding="utf-8") as f:
        return {r["id"]: (r["값"], r["단위"]) for r in csv.DictReader(f)}


def norm(x: str) -> str:
    """'1,288' → '1288', '-10.2' → '10.2' (쉼표·부호를 떼고 비교)"""
    return x.replace(",", "").lstrip("+-")


def check_line(line: str, ev: dict) -> list:
    """한 줄을 검사해 문제 목록을 돌려준다(빈 목록 = 통과)."""
    probs = []
    nums = [norm(n) for n, _ in NUM.findall(line) if n not in CONSTANTS]  # 줄 속 숫자(단위 붙은 것)
    tags = TAG.findall(line)                                  # 줄 끝 [E01·E02] 의 ID들
    allowed = {norm(v) for v, _ in ev.values()}               # 근거 표의 모든 값
    for n in nums:                                            # R1 표에 없는 숫자
        if n not in allowed:
            probs.append(f"R1 근거 표에 없는 숫자 {n}")
    if nums and not tags:                                     # R2 숫자 줄인데 근거 ID 없음
        probs.append("R2 근거 ID 없음")
    for t in tags:
        if t not in ev:                                       # R3 표에 없는 ID
            probs.append(f"R3 없는 근거 ID {t}")
            continue
        v, unit = ev[t]
        if norm(v) not in nums:                               # R3 붙인 ID의 값이 그 줄에 없음(꼬리표 위조)
            probs.append(f"R3 {t}({v})가 줄에 없음")
        if unit == "%":                                       # R4 증감 방향 — 증감률 ID만
            want = "감소" if v.startswith("-") else "증가"
            other = "증가" if want == "감소" else "감소"
            if other in line or want not in line:
                probs.append(f"R4 방향 — {t}({v})는 '{want}'")
    for w in BANNED:                                          # R5 금지 표현
        if w in line:
            probs.append(f"R5 금지 표현 '{w}'")
    return probs


def check(text: str, ev: dict) -> list:
    """문서 전체 → [(줄 번호, 줄, 문제 목록)] (문제가 있는 줄만)"""
    out = []
    lines = text.splitlines()
    for i, line in enumerate(lines, start=1):
        if line.startswith("- "):                             # 브리핑 문장 줄만 검사
            p = check_line(line, ev)
            if p:
                out.append((i, line, p))
    if not any(l.startswith("출처: 질병관리청 감염병포털") for l in lines):  # R6 출처 줄
        out.append((0, "(문서 전체)", ["R6 출처 줄 없음"]))
    return out


def main() -> int:
    if len(sys.argv) < 2:
        print("쓰는 법: uv run python -m hc.brief_check 초안.md [근거표.csv]")
        return 2
    ev = load(sys.argv[2] if len(sys.argv) > 2 else EVIDENCE)
    res = check(Path(sys.argv[1]).read_text(encoding="utf-8"), ev)
    for i, line, probs in res:
        print(f"❌ {i}줄: {' / '.join(probs)}")
    print(f"반려 {len(res)}줄" if res else "✅ 통과 — 반려 0줄")
    return 1 if res else 0


if __name__ == "__main__":
    sys.exit(main())