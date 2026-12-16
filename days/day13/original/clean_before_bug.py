"""hc.clean — 방문검진 기록 정제 규칙 R01~R10 (Day13, 서울헬스데이터랩 수업용)

Day07 의 check_row(빈칸·숫자·범위·수축기>이완기·중복)를 pandas 로 키운 것이다. 한 행씩이 아니라 열 전체를 한 번에 처리한다.

원칙 세 가지
  1) 지어내지 않는다 — 확실히 알 수 있는 것만 고치고(단위·표기·형식), 모르는 값은 결측(NA)으로 두고 확인 목록에 적는다.
  2) 원본을 바꾸지 않는다 — 함수는 새 Series·DataFrame 을 돌려준다.
  3) 한 일을 모두 적는다 — clean_visits 는 정제본과 함께 '정제 기록(log)'을 돌려준다.
규칙표(조건 → 조치 → 근거)는 docs/cleaning_rules.md, 테스트는 tests/test_clean.py.
허용 범위(RANGES)는 입력 실수 검사용 수업 설정이며 의학 기준이 아니다.
"""
import pandas as pd

DONGS = ["가람동", "나래동", "다솜동", "라온동", "마루동"]
MISSING_TOKENS = ["", "-", ".", "모름", "N/A", "999"]          # R02: 값처럼 보이는 빈칸
SEX_MAP = {"m": "M", "f": "F", "남": "M", "여": "F", "male": "M", "female": "F",
           "남자": "M", "여자": "F", "남성": "M", "여성": "F"}   # R05: 소문자로 바꾼 뒤 찾는다
RANGES = {"age": (19, 110), "height_cm": (120, 210), "weight_kg": (25, 250),
          "sbp": (60, 260), "dbp": (30, 160), "fpg": (40, 600)}  # R09
PERIOD = ("2026-09-01", "2026-11-30")                             # R04: 접수 기간
NUM_COLS = ["age", "height_cm", "weight_kg", "sbp", "dbp", "fpg"]
INT_COLS = ["age", "sbp", "dbp", "fpg"]
LOG_COLS = ["id", "rule", "column", "before", "action"]


def strip_text(s):
    """R01 앞뒤 공백을 뗀다."""
    return s.str.strip()


def to_missing(s, tokens=MISSING_TOKENS):
    """R02 숨은 결측(빈칸·'-'·'모름'·'N/A'·'999')을 결측(NA)으로 바꾼다."""
    t = s.str.strip()
    return t.mask(t.isin(tokens))


def to_number(s):
    """R03 글자를 숫자로. 끝의 단위(mmHg·cm·kg)를 떼고 소수 쉼표를 점으로 바꾼다. 그래도 숫자가 아니면 NA."""
    t = s.str.strip().str.replace(r"\s*(mmHg|cm|kg)$", "", regex=True)
    t = t.str.replace(r"^(\d+),(\d+)$", r"\1.\2", regex=True)
    return pd.to_numeric(t, errors="coerce")


def parse_date(s, period=PERIOD):
    """R04 날짜를 한 형식으로. 2026.11.03 · 2026/11/3 · 20261103 → 날짜. 달력에 없거나 접수 기간 밖이면 NaT."""
    t = s.str.strip().str.replace(r"[./]", "-", regex=True)
    t = t.str.replace(r"^(\d{4})(\d{2})(\d{2})$", r"\1-\2-\3", regex=True)
    d = pd.to_datetime(t, format="%Y-%m-%d", errors="coerce")
    return d.where(d.between(period[0], period[1]))


def standardize_sex(s):
    """R05 성별 표기를 M/F 로. 사전에 없는 표기는 NA."""
    return s.str.strip().str.lower().map(SEX_MAP)


def standardize_dong(s, dongs=DONGS):
    """R06 동 이름을 목록의 표기로. 공백을 없애고 '동'이 빠졌으면 붙인다. 목록에 없으면 NA."""
    t = s.str.replace(r"\s+", "", regex=True)
    t = t.where(t.str.endswith("동"), t + "동")
    return t.where(t.isin(dongs))


def fix_height_unit(h):
    """R07 키가 1.2~2.1 이면 m 로 적은 것 → cm 로(×100)."""
    return h.where(~h.between(1.2, 2.1), (h * 100).round(1))


def swap_bp(sbp, dbp):
    """R08 수축기 < 이완기면 두 값을 맞바꾼다. (수축기, 이완기) 를 돌려준다."""
    wrong = sbp < dbp
    return sbp.where(~wrong, dbp), dbp.where(~wrong, sbp)


def out_of_range(s, lo, hi):
    """R09 허용 범위 밖이면 참(값이 없는 칸은 거짓)."""
    return s.notna() & ~s.between(lo, hi)


def _note(log, df, mask, rule, column, before, action):
    """mask 가 참인 행을 정제 기록에 적는다."""
    if mask.any():
        log.append(pd.DataFrame({"id": df.loc[mask, "id"], "rule": rule, "column": column,
                                 "before": before[mask].astype(str), "action": action}))


def clean_visits(raw):
    """받은 기록(모든 칸이 글자) → (정제본, 정제 기록). 규칙 R01~R10 을 차례로 적용한다."""
    df, log = raw.copy(), []
    for col in df.columns:                                        # R01
        new = strip_text(df[col])
        _note(log, df, new != df[col], "R01", col, df[col], "고침")
        df[col] = new
    for col in NUM_COLS:                                          # R02 → R03
        hidden = df[col].isin([t for t in MISSING_TOKENS if t != ""])
        _note(log, df, hidden, "R02", col, df[col], "결측 처리")
        text = to_missing(df[col])
        num = to_number(text)
        odd = text.notna() & (pd.to_numeric(text, errors="coerce").isna())
        _note(log, df, odd & num.notna(), "R03", col, text, "고침")
        _note(log, df, odd & num.isna(), "R03", col, text, "확인 필요")
        df[col] = num
    date = parse_date(df["visit_date"])                           # R04
    odd = ~df["visit_date"].str.fullmatch(r"\d{4}-\d{2}-\d{2}")
    _note(log, df, odd & date.notna(), "R04", "visit_date", df["visit_date"], "고침")
    _note(log, df, date.isna(), "R04", "visit_date", df["visit_date"], "확인 필요")
    df["visit_date"] = date
    sex = standardize_sex(df["sex"])                              # R05
    _note(log, df, sex.notna() & (sex != df["sex"]), "R05", "sex", df["sex"], "고침")
    _note(log, df, sex.isna(), "R05", "sex", df["sex"], "확인 필요")
    df["sex"] = sex
    dong = standardize_dong(df["dong"])                           # R06
    _note(log, df, dong.notna() & (dong != df["dong"]), "R06", "dong", df["dong"], "고침")
    _note(log, df, dong.isna(), "R06", "dong", df["dong"], "확인 필요")
    df["dong"] = dong
    _note(log, df, df["height_cm"].between(1.2, 2.1), "R07", "height_cm", df["height_cm"], "고침")
    df["height_cm"] = fix_height_unit(df["height_cm"])            # R07
    wrong = df["sbp"] < df["dbp"]                                 # R08
    _note(log, df, wrong, "R08", "sbp·dbp", df["sbp"].astype(str) + "/" + df["dbp"].astype(str), "고침")
    df["sbp"], df["dbp"] = swap_bp(df["sbp"], df["dbp"])
    for col, (lo, hi) in RANGES.items():                          # R09
        bad = out_of_range(df[col], lo, hi)
        _note(log, df, bad, "R09", col, df[col], "확인 필요")
        df[col] = df[col].mask(bad)
    same = df.duplicated(keep="first")                            # R10
    _note(log, df, same, "R10", "(행 전체)", df["id"], "삭제")
    df = df[~same]
    again = df.duplicated(subset="id", keep="first")
    _note(log, df, again, "R10", "id", df["dbp"], "확인 필요")   # 뒤 행은 정제본에서 빼고 확인 목록으로
    df = df[~again].reset_index(drop=True)
    for col in INT_COLS:
        df[col] = df[col].astype("Int64")
    log = pd.concat(log, ignore_index=True) if log else pd.DataFrame(columns=LOG_COLS)
    return df, log[LOG_COLS]
