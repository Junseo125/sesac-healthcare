"""Day18 근거 표(사실 대장) 만들기 — 감염병포털 원본 두 파일에서 브리핑 숫자를 코드로 계산한다.

쓰는 법(과정 폴더에서):
    uv run python -m hc.brief_evidence                      # 오늘 원본 → reports/briefings/day18_evidence.csv
    uv run python -m hc.brief_evidence --ili 다른파일.csv --label 7-12세 --no-ari --out 다른.csv
"""
import argparse                      # 명령줄 옵션(--ili 등)을 읽는 표준 라이브러리
import re                            # 절기 이름에서 연도 4자리 뽑기
from datetime import date, timedelta # 질병관리청 주차 → 날짜 계산
from pathlib import Path             # 경로를 / 로 이어 붙이는 도구

import pandas as pd                  # 표 계산

RAW = Path("data/raw/kdca/20261223")                     # 오늘 원본 폴더(1교시 D18-06에서 만듦)
ILI_FILE = RAW / "ili_2seasons.csv"                       # 표본감시 인플루엔자 2개 절기(전체)
ARI_FILE = RAW / "ari_virus_2025_2026.csv"                # 급성호흡기감염증 바이러스 입원환자(주별)
OUT_FILE = Path("reports/briefings/day18_evidence.csv")   # 근거 표 저장 위치
THRESHOLD = 12.9   # 2026-2027절기 인플루엔자 유행기준(외래 1,000명당) — 질병관리청 2026-09-11 발령 보도자료
ARI_COLS = ["연도", "주", "계", "아데노", "보카", "파라인플루엔자", "RSV", "리노", "메타뉴모", "코로나바이러스", "끝"]


def week_start(year: int, week: int) -> date:
    """질병관리청 주차의 시작일(일요일). 1주 = 1월 1일이 든 주."""
    jan1 = date(year, 1, 1)                                   # 그해 1월 1일
    first_sunday = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)  # 그 주의 일요일(weekday: 월=0 … 일=6)
    return first_sunday + timedelta(weeks=week - 1)           # N주 시작 = 1주 시작 + (N-1)×7일


def pct(now: float, before: float) -> float:
    """증감률(%) — 소수 첫째 자리. 근거 표의 숫자는 오직 이 함수가 만든다."""
    return round((now - before) / before * 100, 1)


def read_ili(path) -> pd.DataFrame:
    """포털 인플루엔자 CSV(머리글 없음·CP949·한 줄 = 한 절기) → 긴 표(절기·주·분율)."""
    wide = pd.read_csv(path, encoding="cp949", header=None)   # 머리글이 없으므로 header=None
    n_weeks = wide.shape[1] - 2                               # 이름 1칸 + 줄 끝 빈칸 1칸을 뺀 주 칸 수(52 또는 53)
    weeks = list(range(36, 36 + n_weeks - 35)) + list(range(1, 36))  # 36주…52(53)주, 1주…35주
    wide = wide.iloc[:, : n_weeks + 1]                        # 줄 끝 빈칸 버리기
    wide.columns = ["절기"] + weeks
    long = wide.melt(id_vars="절기", var_name="주", value_name="분율")
    long["분율"] = pd.to_numeric(long["분율"], errors="coerce")  # '집계 중'·빈칸 → NaN
    return long.dropna(subset=["분율"])


def read_ari(path) -> pd.DataFrame:
    """포털 급성호흡기감염증 CSV(머리글 없음·한 줄 = 한 주) → 숫자 표."""
    ari = pd.read_csv(path, encoding="cp949", header=None, names=ARI_COLS)
    for c in ARI_COLS[2:-1]:                                  # 계 ~ 코로나바이러스
        ari[c] = pd.to_numeric(ari[c], errors="coerce")       # '집계 중'·'-' → NaN
    return ari.dropna(subset=["계"]).drop(columns="끝")


def build(ili_path=ILI_FILE, ari_path=ARI_FILE, label="전체", use_ari=True) -> pd.DataFrame:
    ili = read_ili(ili_path)
    seasons = sorted(ili["절기"].unique())                    # ['전체(2025-2026절기)', '전체(2026-2027절기)']
    cur = ili[ili["절기"] == seasons[-1]]                     # 이번 절기(주 순서대로)
    last = ili[ili["절기"] == seasons[-2]]                    # 지난 절기
    w = int(cur["주"].iloc[-1])                               # 가장 최근 확정 주
    now, prev = cur["분율"].iloc[-1], cur["분율"].iloc[-2]
    ly = last.loc[last["주"] == w, "분율"].iloc[0]            # 지난 절기의 같은 주 번호
    y1, y2 = map(int, re.findall(r"\d{4}", seasons[-1]))   # '2026-2027절기' → 2026, 2027
    year = y1 if w >= 36 else y2                              # 36주 이후는 앞 연도, 1~35주는 뒤 연도
    start = week_start(year, w)
    base = f"{year}년 {w}주({start.month}.{start.day}.~{(start + timedelta(days=6)).month}.{(start + timedelta(days=6)).day}.)"
    src_i, src_a = Path(ili_path).name, Path(ari_path).name
    rows = [
        ("E01", f"인플루엔자 의사환자 분율 이번 주({label})", now, "명(외래 1천 명당)", src_i),
        ("E02", f"인플루엔자 의사환자 분율 지난주({label})", prev, "명(외래 1천 명당)", src_i),
        ("E03", "인플루엔자 전주 대비 증감률", pct(now, prev), "%", "E01·E02 계산"),
        ("E04", f"인플루엔자 의사환자 분율 전년 같은 주({label})", ly, "명(외래 1천 명당)", src_i),
        ("E05", "인플루엔자 전년 같은 주 대비 증감률", pct(now, ly), "%", "E01·E04 계산"),
        ("E06", "2026-2027절기 유행기준", THRESHOLD, "명(외래 1천 명당)", "질병관리청 2026-09-11 보도자료"),
        ("E07", "유행기준 대비 배수", round(now / THRESHOLD, 1), "배", "E01·E06 계산"),
    ]
    if use_ari:
        ari = read_ari(ari_path)
        a_now, a_prev = ari.iloc[-1], ari.iloc[-2]            # 마지막 두 확정 주
        assert int(a_now["주"]) == w, f"두 파일의 최근 주가 다름: ILI {w}주 · ARI {int(a_now['주'])}주"
        a_ly = ari[(ari["연도"] == a_now["연도"] - 1) & (ari["주"] == w)].iloc[0]
        top = a_now[ARI_COLS[3:-1]].astype(float).idxmax()    # 이번 주 가장 많은 바이러스
        rows += [
            ("E08", "급성호흡기감염증 바이러스 입원환자 이번 주", int(a_now["계"]), "명", src_a),
            ("E09", "급성호흡기감염증 바이러스 입원환자 지난주", int(a_prev["계"]), "명", src_a),
            ("E10", "입원환자 전주 대비 증감률", pct(a_now["계"], a_prev["계"]), "%", "E08·E09 계산"),
            ("E11", "급성호흡기감염증 바이러스 입원환자 전년 같은 주", int(a_ly["계"]), "명", src_a),
            ("E12", "입원환자 전년 같은 주 대비 증감률", pct(a_now["계"], a_ly["계"]), "%", "E08·E11 계산"),
            ("E13", f"가장 많은 바이러스 이번 주({top})", int(a_now[top]), "명", src_a),
            ("E14", f"{top} 지난주", int(a_prev[top]), "명", src_a),
            ("E15", f"{top} 전주 대비 증감률", pct(a_now[top], a_prev[top]), "%", "E13·E14 계산"),
        ]
    table = pd.DataFrame(rows, columns=["id", "항목", "값", "단위", "출처"])
    table["값"] = [f"{int(v)}" if u == "명" else f"{v:.1f}" for v, u in zip(table["값"], table["단위"])]  # 사람 수는 정수, 나머지는 소수 한 자리 글자로
    table.insert(4, "기준", base)                             # 모든 줄에 같은 기준 주
    return table


def main() -> None:
    p = argparse.ArgumentParser(description="Day18 근거 표 만들기")
    p.add_argument("--ili", default=str(ILI_FILE), help="인플루엔자 CSV 경로")
    p.add_argument("--ari", default=str(ARI_FILE), help="급성호흡기감염증 CSV 경로")
    p.add_argument("--label", default="전체", help="연령 표시(예: 7-12세)")
    p.add_argument("--no-ari", action="store_true", help="입원환자 줄(E08~E15)을 빼기")
    p.add_argument("--out", default=str(OUT_FILE), help="저장할 CSV")
    a = p.parse_args()
    table = build(a.ili, a.ari, a.label, not a.no_ari)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out, index=False, encoding="utf-8")
    print(f"저장: {a.out} · {len(table)}줄 · 기준 {table['기준'].iloc[0]}")


if __name__ == "__main__":
    main()

    """Day18 근거 표(사실 대장) 만들기 — 감염병포털 원본 두 파일에서 브리핑 숫자를 코드로 계산한다.

쓰는 법(과정 폴더에서):
    uv run python -m hc.brief_evidence                      # 오늘 원본 → reports/briefings/day18_evidence.csv
    uv run python -m hc.brief_evidence --ili 다른파일.csv --label 7-12세 --no-ari --out 다른.csv
"""
import argparse                      # 명령줄 옵션(--ili 등)을 읽는 표준 라이브러리
import re                            # 절기 이름에서 연도 4자리 뽑기
from datetime import date, timedelta # 질병관리청 주차 → 날짜 계산
from pathlib import Path             # 경로를 / 로 이어 붙이는 도구

import pandas as pd                  # 표 계산

RAW = Path("data/raw/kdca/20261223")                     # 오늘 원본 폴더(1교시 D18-06에서 만듦)
ILI_FILE = RAW / "ili_2seasons.csv"                       # 표본감시 인플루엔자 2개 절기(전체)
ARI_FILE = RAW / "ari_virus_2025_2026.csv"                # 급성호흡기감염증 바이러스 입원환자(주별)
OUT_FILE = Path("reports/briefings/day18_evidence.csv")   # 근거 표 저장 위치
THRESHOLD = 12.9   # 2026-2027절기 인플루엔자 유행기준(외래 1,000명당) — 질병관리청 2026-09-11 발령 보도자료
ARI_COLS = ["연도", "주", "계", "아데노", "보카", "파라인플루엔자", "RSV", "리노", "메타뉴모", "코로나바이러스", "끝"]


def week_start(year: int, week: int) -> date:
    """질병관리청 주차의 시작일(일요일). 1주 = 1월 1일이 든 주."""
    jan1 = date(year, 1, 1)                                   # 그해 1월 1일
    first_sunday = jan1 - timedelta(days=(jan1.weekday() + 1) % 7)  # 그 주의 일요일(weekday: 월=0 … 일=6)
    return first_sunday + timedelta(weeks=week - 1)           # N주 시작 = 1주 시작 + (N-1)×7일


def pct(now: float, before: float) -> float:
    """증감률(%) — 소수 첫째 자리. 근거 표의 숫자는 오직 이 함수가 만든다."""
    return round((now - before) / before * 100, 1)


def read_ili(path) -> pd.DataFrame:
    """포털 인플루엔자 CSV(머리글 없음·CP949·한 줄 = 한 절기) → 긴 표(절기·주·분율)."""
    wide = pd.read_csv(path, encoding="cp949", header=None)   # 머리글이 없으므로 header=None
    n_weeks = wide.shape[1] - 2                               # 이름 1칸 + 줄 끝 빈칸 1칸을 뺀 주 칸 수(52 또는 53)
    weeks = list(range(36, 36 + n_weeks - 35)) + list(range(1, 36))  # 36주…52(53)주, 1주…35주
    wide = wide.iloc[:, : n_weeks + 1]                        # 줄 끝 빈칸 버리기
    wide.columns = ["절기"] + weeks
    long = wide.melt(id_vars="절기", var_name="주", value_name="분율")
    long["분율"] = pd.to_numeric(long["분율"], errors="coerce")  # '집계 중'·빈칸 → NaN
    return long.dropna(subset=["분율"])


def read_ari(path) -> pd.DataFrame:
    """포털 급성호흡기감염증 CSV(머리글 없음·한 줄 = 한 주) → 숫자 표."""
    ari = pd.read_csv(path, encoding="cp949", header=None, names=ARI_COLS)
    for c in ARI_COLS[2:-1]:                                  # 계 ~ 코로나바이러스
        ari[c] = pd.to_numeric(ari[c], errors="coerce")       # '집계 중'·'-' → NaN
    return ari.dropna(subset=["계"]).drop(columns="끝")


def build(ili_path=ILI_FILE, ari_path=ARI_FILE, label="전체", use_ari=True) -> pd.DataFrame:
    ili = read_ili(ili_path)
    seasons = sorted(ili["절기"].unique())                    # ['전체(2025-2026절기)', '전체(2026-2027절기)']
    cur = ili[ili["절기"] == seasons[-1]]                     # 이번 절기(주 순서대로)
    last = ili[ili["절기"] == seasons[-2]]                    # 지난 절기
    w = int(cur["주"].iloc[-1])                               # 가장 최근 확정 주
    now, prev = cur["분율"].iloc[-1], cur["분율"].iloc[-2]
    ly = last.loc[last["주"] == w, "분율"].iloc[0]            # 지난 절기의 같은 주 번호
    y1, y2 = map(int, re.findall(r"\d{4}", seasons[-1]))   # '2026-2027절기' → 2026, 2027
    year = y1 if w >= 36 else y2                              # 36주 이후는 앞 연도, 1~35주는 뒤 연도
    start = week_start(year, w)
    base = f"{year}년 {w}주({start.month}.{start.day}.~{(start + timedelta(days=6)).month}.{(start + timedelta(days=6)).day}.)"
    src_i, src_a = Path(ili_path).name, Path(ari_path).name
    rows = [
        ("E01", f"인플루엔자 의사환자 분율 이번 주({label})", now, "명(외래 1천 명당)", src_i),
        ("E02", f"인플루엔자 의사환자 분율 지난주({label})", prev, "명(외래 1천 명당)", src_i),
        ("E03", "인플루엔자 전주 대비 증감률", pct(now, prev), "%", "E01·E02 계산"),
        ("E04", f"인플루엔자 의사환자 분율 전년 같은 주({label})", ly, "명(외래 1천 명당)", src_i),
        ("E05", "인플루엔자 전년 같은 주 대비 증감률", pct(now, ly), "%", "E01·E04 계산"),
        ("E06", "2026-2027절기 유행기준", THRESHOLD, "명(외래 1천 명당)", "질병관리청 2026-09-11 보도자료"),
        ("E07", "유행기준 대비 배수", round(now / THRESHOLD, 1), "배", "E01·E06 계산"),
    ]
    if use_ari:
        ari = read_ari(ari_path)
        a_now, a_prev = ari.iloc[-1], ari.iloc[-2]            # 마지막 두 확정 주
        assert int(a_now["주"]) == w, f"두 파일의 최근 주가 다름: ILI {w}주 · ARI {int(a_now['주'])}주"
        a_ly = ari[(ari["연도"] == a_now["연도"] - 1) & (ari["주"] == w)].iloc[0]
        top = a_now[ARI_COLS[3:-1]].astype(float).idxmax()    # 이번 주 가장 많은 바이러스
        rows += [
            ("E08", "급성호흡기감염증 바이러스 입원환자 이번 주", int(a_now["계"]), "명", src_a),
            ("E09", "급성호흡기감염증 바이러스 입원환자 지난주", int(a_prev["계"]), "명", src_a),
            ("E10", "입원환자 전주 대비 증감률", pct(a_now["계"], a_prev["계"]), "%", "E08·E09 계산"),
            ("E11", "급성호흡기감염증 바이러스 입원환자 전년 같은 주", int(a_ly["계"]), "명", src_a),
            ("E12", "입원환자 전년 같은 주 대비 증감률", pct(a_now["계"], a_ly["계"]), "%", "E08·E11 계산"),
            ("E13", f"가장 많은 바이러스 이번 주({top})", int(a_now[top]), "명", src_a),
            ("E14", f"{top} 지난주", int(a_prev[top]), "명", src_a),
            ("E15", f"{top} 전주 대비 증감률", pct(a_now[top], a_prev[top]), "%", "E13·E14 계산"),
        ]
    table = pd.DataFrame(rows, columns=["id", "항목", "값", "단위", "출처"])
    table["값"] = [f"{int(v)}" if u == "명" else f"{v:.1f}" for v, u in zip(table["값"], table["단위"])]  # 사람 수는 정수, 나머지는 소수 한 자리 글자로
    table.insert(4, "기준", base)                             # 모든 줄에 같은 기준 주
    return table


def main() -> None:
    p = argparse.ArgumentParser(description="Day18 근거 표 만들기")
    p.add_argument("--ili", default=str(ILI_FILE), help="인플루엔자 CSV 경로")
    p.add_argument("--ari", default=str(ARI_FILE), help="급성호흡기감염증 CSV 경로")
    p.add_argument("--label", default="전체", help="연령 표시(예: 7-12세)")
    p.add_argument("--no-ari", action="store_true", help="입원환자 줄(E08~E15)을 빼기")
    p.add_argument("--out", default=str(OUT_FILE), help="저장할 CSV")
    a = p.parse_args()
    table = build(a.ili, a.ari, a.label, not a.no_ari)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(a.out, index=False, encoding="utf-8")
    print(f"저장: {a.out} · {len(table)}줄 · 기준 {table['기준'].iloc[0]}")


if __name__ == "__main__":
    main()