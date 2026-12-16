"""진료과목 '표시'와 전문의 '보유'를 구분해 보여 주는 표를 만든다(app/specialist_finder.py가 사용).

'과목별 전문의수'는 그 과목의 전문의로 등록된 사람 수다. 전문의가 없어도 그 과목을 진료할 수 있으므로
0명은 '진료를 안 한다'가 아니라 '그 과목 전문의로 등록된 사람이 없다'는 뜻이다.
"""
import pandas as pd

FIELDS = ["의과", "치과", "한방"]


def field_of(code: str) -> str:
    """진료과목코드 → 의과(01~48) · 치과(49~79) · 한방(80~)."""
    number = int(code)
    if number >= 80:
        return "한방"
    return "치과" if number >= 49 else "의과"


def tidy_subjects(raw: pd.DataFrame) -> pd.DataFrame:
    """진료과목 원본(모두 글자) → id · 분야 · 과목 · 전문의수(정수)."""
    return pd.DataFrame({
        "id": raw["암호화요양기호"],
        "분야": raw["진료과목코드"].map({c: field_of(c) for c in raw["진료과목코드"].unique()}),
        "과목": raw["진료과목코드명"],
        "전문의수": pd.to_numeric(raw["과목별 전문의수"], errors="raise").astype(int),
    })


def clinics_for(places: pd.DataFrame, subjects: pd.DataFrame, dept: str) -> pd.DataFrame:
    """dept를 진료하는 기관 + 그 과목 전문의수 + 다른 과목 전문의. 전문의가 많은 순."""
    mine = subjects.loc[subjects["과목"] == dept, ["id", "전문의수"]]
    view = places.merge(mine, on="id", how="inner")
    others = subjects[(subjects["과목"] != dept) & (subjects["전문의수"] > 0) & subjects["id"].isin(view["id"])]
    label = others["과목"] + " " + others["전문의수"].astype(str)
    view["다른 과목 전문의"] = view["id"].map(label.groupby(others["id"]).agg(", ".join)).fillna("")
    return view.sort_values(["전문의수", "이름"], ascending=[False, True]).reset_index(drop=True)


def holding_rate(table: pd.DataFrame, by: str) -> pd.DataFrame:
    """by(구·과목)별 진료기관 수, 전문의 보유기관 수, 보유율(%)."""
    out = table.groupby(by)["전문의수"].agg(진료기관="size", 보유기관=lambda s: int((s > 0).sum())).reset_index()
    out["보유율"] = (out["보유기관"] / out["진료기관"] * 100).round(1)
    return out.sort_values("보유율", ascending=False).reset_index(drop=True)
