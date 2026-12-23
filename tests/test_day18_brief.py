"""Day18 공격 테스트 — 일부러 틀린 브리핑 줄로 검증기(hc.brief_check)를 공격한다.

근거 표는 오늘 실제 자료가 아니라 아래 '시험용 근거 표'를 쓴다 → 자료가 바뀌어도 테스트 결과는 같다.
"""
import pytest

from hc.brief_check import check, check_line

EV = {                                   # 시험용 근거 표 {ID: (값, 단위)}
    "E01": ("48.6", "명(외래 1천 명당)"),
    "E02": ("54.1", "명(외래 1천 명당)"),
    "E03": ("-10.2", "%"),
    "E08": ("1288", "명"),
    "E10": ("4.3", "%"),
    "E13": ("459", "명"),
}
SRC = "출처: 질병관리청 감염병포털(표본감시)"
GOOD = "- 의사환자 분율은 외래환자 1,000명당 48.6명으로 전주(54.1명) 대비 10.2% 감소했습니다 [E01·E02·E03]"

ATTACKS = [                              # (이름, 공격 줄, 검증기가 내야 할 규칙 번호)
    ("표에 없는 숫자", "- 분율은 48.9명입니다 [E01]", "R1"),
    ("근거 ID 없음", "- 분율은 48.6명입니다", "R2"),
    ("없는 근거 ID", "- 분율은 48.6명입니다 [E99]", "R3"),
    ("꼬리표 위조", "- 입원환자는 1,288명입니다 [E08·E13]", "R3"),
    ("방향 뒤집기", "- 전주 대비 10.2% 증가했습니다 [E03]", "R4"),
    ("방향 말 빠짐", "- 전주 대비 10.2% 달라졌습니다 [E03]", "R4"),
    ("금지 표현", "- 입원환자는 1,288명으로 역대 최고입니다 [E08]", "R5"),
]


def test_good_line_passes():
    assert check_line(GOOD, EV) == []                        # 정상 줄은 통과해야 한다(헛경보 금지)


def test_comma_number_passes():
    assert check_line("- 입원환자는 1,288명으로 4.3% 증가했습니다 [E08·E10]", EV) == []   # 1,288 = 1288


@pytest.mark.parametrize("name, line, rule", ATTACKS, ids=[a[0] for a in ATTACKS])
def test_attack_is_blocked(name, line, rule):
    probs = check_line(line, EV)
    assert any(p.startswith(rule) for p in probs), f"{name}: {probs}"   # 기대한 규칙으로 막혀야 한다


def test_missing_source_line_blocked():
    res = check(GOOD + "\n", EV)                              # 출처 줄이 없는 문서
    assert any("R6" in p for _, _, ps in res for p in ps)


@pytest.mark.xfail(reason="알려진 빈틈 ① 글자로 쓴 숫자('두 배')는 숫자로 읽지 못함", strict=True)
def test_gap_korean_number():
    assert check_line("- 유행기준의 두 배를 넘었습니다", EV) != []


@pytest.mark.xfail(reason="알려진 빈틈 ② 숫자·ID는 맞는데 주어를 바꿔치기(입원환자 수를 RSV라고 씀)", strict=True)
def test_gap_subject_swap():
    assert check_line("- RSV 입원환자는 1,288명입니다 [E08]", EV) != []