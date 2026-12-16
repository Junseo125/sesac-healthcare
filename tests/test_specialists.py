import pandas as pd
import pytest

from hc.specialists import clinics_for, field_of, holding_rate, tidy_subjects


@pytest.fixture
def subjects():
    return tidy_subjects(pd.DataFrame({
        "암호화요양기호": ["a", "a", "b", "b", "c", "d"],
        "진료과목코드": ["14", "01", "14", "23", "01", "14"],
        "진료과목코드명": ["피부과", "내과", "피부과", "가정의학과", "내과", "피부과"],
        "과목별 전문의수": ["2", "0", "0", "1", "3", "0"],
    }))


@pytest.fixture
def places():
    return pd.DataFrame({"id": ["a", "b", "c", "d"], "이름": ["가", "나", "다", "라"],
                         "구": ["강남구", "강남구", "강남구", "중구"]})


def test_과목코드로_분야_나누기():
    assert [field_of(c) for c in ["01", "26", "49", "61", "80", "88"]] == ["의과", "의과", "치과", "치과", "한방", "한방"]


def test_전문의수는_정수():
    raw = pd.DataFrame({"암호화요양기호": ["a"], "진료과목코드": ["14"],
                        "진료과목코드명": ["피부과"], "과목별 전문의수": ["모름"]})
    with pytest.raises(ValueError):
        tidy_subjects(raw)


def test_그_과목을_진료하는_기관만_전문의_많은_순(places, subjects):
    assert clinics_for(places, subjects, "피부과")[["이름", "전문의수"]].values.tolist() == [["가", 2], ["나", 0], ["라", 0]]


def test_다른_과목_전문의는_있는_것만(places, subjects):
    view = clinics_for(places, subjects, "피부과").set_index("이름")["다른 과목 전문의"]
    assert view.to_dict() == {"가": "", "나": "가정의학과 1", "라": ""}


def test_없는_과목은_빈_표(places, subjects):
    assert clinics_for(places, subjects, "없는과").empty


def test_구별_보유율(places, subjects):
    rate = holding_rate(clinics_for(places, subjects, "피부과"), "구")
    assert rate.values.tolist() == [["강남구", 2, 1, 50.0], ["중구", 1, 0, 0.0]]
