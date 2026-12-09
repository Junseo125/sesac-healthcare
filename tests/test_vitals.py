"""tests/test_vitals.py — hc.vitals 경계값 테스트 (실행: uv run pytest -q)"""
import pytest
from hc.vitals import calc_bmi, classify_bmi, classify_bp, classify_fpg


@pytest.mark.parametrize("sbp, dbp, expected", [   # 한 줄 = 테스트 1개
    (119, 79, "정상혈압"),
    (120, 79, "주의혈압"),
    (129, 79, "주의혈압"),
    (130, 79, "고혈압 전단계"),
    (125, 80, "고혈압 전단계"),       # 이완기 80 하나로 전단계
    (139, 89, "고혈압 전단계"),
    (140, 79, "고혈압 1기"),          # ★ 139 → 140
    (139, 90, "고혈압 1기"),          # 이완기 90 하나로 1기
    (159, 99, "고혈압 1기"),
    (160, 85, "고혈압 2기"),
    (138, 100, "고혈압 2기"),         # 이완기 100 하나로 2기(SYN-009)
])
def test_bp_boundaries(sbp, dbp, expected):
    assert classify_bp(sbp, dbp) == expected


@pytest.mark.parametrize("bmi, expected", [
    (18.4, "저체중"), (18.5, "정상"), (22.9, "정상"), (23.0, "비만 전단계"), (24.9, "비만 전단계"),
    (25.0, "1단계 비만"), (29.9, "1단계 비만"), (30.0, "2단계 비만"), (34.9, "2단계 비만"), (35.0, "3단계 비만"),
])
def test_bmi_boundaries(bmi, expected):
    assert classify_bmi(bmi) == expected


@pytest.mark.parametrize("fpg, expected", [(99, "정상"), (100, "공복혈당장애"), (125, "공복혈당장애"), (126, "당뇨병 범위")])
def test_fpg_boundaries(fpg, expected):
    assert classify_fpg(fpg) == expected


def test_bmi_rounding_then_classify():
    """SYN-003(60.0kg, 155.0cm): 24.97… → 25.0 으로 반올림한 뒤 분류하면 1단계 비만."""
    bmi = calc_bmi(60.0, 155.0)
    assert bmi == 25.0 and classify_bmi(bmi) == "1단계 비만"


def test_bad_inputs_stop():
    """잘못된 입력은 조용히 틀린 답 대신 ValueError 로 멈춰야 한다(with 블록 하나 = 확인 하나)."""
    with pytest.raises(ValueError):
        classify_bp(90, 140)             # 수축기·이완기 뒤바뀜
    with pytest.raises(ValueError):
        classify_bp("13O", 80)           # 숫자 대신 글자
    with pytest.raises(ValueError):
        calc_bmi(72.5, 1.70)             # 키를 m로 입력
    with pytest.raises(ValueError):
        calc_bmi(80.0, 6.2)              # 6피트 2인치를 6.2로 입력
