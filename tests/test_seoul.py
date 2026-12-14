import pytest

from hc.seoul import check_result, gu_of, is_open


def test_구_이름_뽑기():
    assert gu_of("서울특별시 영등포구 선유로 1 (문래동)") == "영등포구"
    assert gu_of(None) is None


def test_영업시간_안이면_열림():
    assert is_open("0900", "2200", 2100) is True


def test_닫는_시각_정각은_닫힘():
    assert is_open("0900", "2100", 2100) is False


def test_시간이_비어_있으면_닫힘():
    assert is_open(None, None, 2100) is False


def test_자정을_넘기는_영업():
    assert is_open("1800", "0200", 100) is True
    assert is_open("1800", "0200", 1200) is False


def test_오류_응답이면_멈춤():
    with pytest.raises(ValueError):
        check_result({"RESULT": {"CODE": "INFO-100", "MESSAGE": "인증키가 유효하지 않습니다."}}, "TbPharmacyOperateInfo")


