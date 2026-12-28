"""tests/test_brief_diff.py — hc.brief_diff 원본·샘플 비교 테스트 (실행: uv run pytest -q)"""
from hc.brief_check import check
from hc.brief_diff import BANNED, compare

EV = {  # 근거 표 일부(brief_check 형식: id → (값, 단위))
    "E01": ("48.6", "명(외래 1천 명당)"), "E02": ("54.1", "명(외래 1천 명당)"), "E03": ("-10.2", "%"),
    "E04": ("48.4", "명(외래 1천 명당)"), "E05": ("0.4", "%"),
    "E11": ("793", "명"), "E12": ("62.4", "%"),
    "E13": ("459", "명"), "E14": ("372", "명"), "E15": ("23.4", "%"),
}
SRC = "출처: 질병관리청 감염병포털(표본감시)"
ORIG = f"""# 주간 브리핑(2026년 50주)

- 이번 주 인플루엔자 의사환자 분율은 48.6명으로, 지난주 54.1명보다 10.2% 감소했다. [E01·E02·E03]
- 인플루엔자 의사환자 분율은 전년 같은 주 48.4명과 비교하면 0.4% 증가했다. [E04·E05]
- 입원환자는 전년 같은 주 793명과 비교하면 62.4% 증가했다. [E11·E12]
- 이번 주 가장 많은 바이러스는 RSV로 입원환자가 459명이며, 지난주 372명보다 23.4% 증가했다. [E13·E14·E15]

{SRC}
"""


def run(sample):
    return compare(ORIG, sample)


def test_same_text_has_no_change():
    fixed, changes, _ = run(ORIG)
    assert changes == [] and fixed == ORIG


def test_rewording_only_is_kept():
    s = ORIG.replace("10.2% 감소했다.", "10.2% 감소했습니다")
    fixed, changes, notes = run(s)
    assert changes == [] and "10.2% 감소했습니다" in fixed and notes


def test_wrong_direction_is_replaced_by_original():
    s = ORIG.replace("0.4% 증가했다.", "0.4% 감소했다.")
    fixed, changes, _ = run(s)
    assert len(changes) == 1 and "방향" in changes[0].detail
    assert "0.4% 증가했다." in fixed and "<!-- 변경 1" in fixed


def test_wrong_number_and_missing_tag():
    s = ORIG.replace("지난주 372명보다 23.4% 증가했다. [E13·E14·E15]", "전주보다 25.0% 증가했다. [E13·E14]")
    fixed, changes, _ = run(s)
    assert "숫자" in changes[0].detail and "근거 ID" in changes[0].detail
    assert "25.0" not in fixed.split("<!--")[0] and "372명" in fixed


def test_banned_phrase_rewritten_keeping_sample_wording():
    s = ORIG.replace("62.4% 증가했다.", "62.4% 증가해 사상 최대 수준입니다")
    fixed, changes, _ = run(s)
    assert changes[0].kind == "수정"
    assert "62.4% 증가했습니다 [E11·E12]" in fixed
    body = "\n".join(l for l in fixed.splitlines() if not l.startswith("<!--"))
    assert not any(w in body for w in BANNED)


def test_banned_word_that_rules_cannot_fix_falls_back_to_original():
    s = ORIG.replace("62.4% 증가했다.", "62.4% 증가했는데 독감 유행 때문이다.")
    fixed, changes, _ = run(s)
    assert changes[0].kind == "교체" and "62.4% 증가했다. [E11·E12]" in fixed


def test_missing_and_extra_lines_and_header():
    lines = ORIG.splitlines()
    lines[0] = "# 견본"
    lines[3] = "- 반드시 유행이 이어질 것이다."               # 꼬리표 없는 엉뚱한 줄 → 짝 없음
    fixed, changes, _ = run("\n".join(lines) + "\n")
    kinds = sorted(c.kind for c in changes)
    assert kinds == ["교체", "삭제", "추가"]
    assert fixed.startswith("# 주간 브리핑(2026년 50주)") and "반드시" not in fixed.replace("<!--", "\x00").split("\x00")[0]


def test_fixed_sample_passes_brief_check():
    s = (ORIG.replace("0.4% 증가했다.", "0.4% 감소했습니다")
             .replace("62.4% 증가했다.", "62.4% 증가해 사상 최대 수준입니다")
             .replace("지난주 372명보다 23.4%", "전주보다 25.0%"))
    fixed, changes, _ = run(s)
    assert len(changes) == 3
    assert check(fixed.replace(SRC, "출처: 질병관리청 감염병포털"), EV) == []
