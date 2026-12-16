import pandas as pd

from hc.hira import canonical_sido, open_on, to_hhmm


def test_시각_숫자로():
    assert to_hhmm("900") == 900
    assert to_hhmm("1830") == 1830


def test_0과_빈칸은_진료_안_함():
    assert to_hhmm("0") is None
    assert to_hhmm("") is None


def test_진료하는_날():
    assert open_on("900", "1300") is True


def test_0_0은_휴진():
    assert open_on("0", "0") is False


def test_닫는_시각이_여는_시각보다_빠르면_잘못된_값():
    assert open_on("1800", "900") is False


def test_같은_코드는_한_이름으로():
    df = pd.DataFrame({"시도코드": ["360000"] * 4, "시도코드명": ["전남광주", "전남광주", "전남광주", "전남"]})
    assert canonical_sido(df).tolist() == ["전남광주"] * 4