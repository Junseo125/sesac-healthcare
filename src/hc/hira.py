"""HIRA 「전국 병의원 및 약국 현황」 CSV(UTF-8로 바꾼 것)를 읽어 정리하고, 시각화·서비스용 표를 만든다.

사용 예)
  uv run python -m hc.hira --sido 서울
  uv run python -m hc.hira --help
"""
import argparse
import sys
from pathlib import Path

import pandas as pd

INTERIM = Path("data/interim/hira")


def latest_dir() -> Path:
    """data/interim/hira/ 아래 가장 최근 분기 폴더(예: 2026Q3)."""
    folders = sorted(p for p in INTERIM.iterdir() if p.is_dir()) if INTERIM.exists() else []
    if not folders:
        raise FileNotFoundError(f"{INTERIM} 가 비어 있습니다. 먼저 bash scripts/hira_prepare.sh …")
    return folders[-1]


def read(name: str, folder: Path | None = None) -> pd.DataFrame:
    """CSV 하나를 모두 글자(str)로 읽는다 — 우편번호·코드의 앞자리 0을 지키기 위해."""
    return pd.read_csv((folder or latest_dir()) / f"{name}.csv", dtype=str, keep_default_na=False)


def to_hhmm(value) -> int | None:
    """'900' → 900, '1830' → 1830. '0'·빈칸·글자는 None(= 그날 진료 안 함)."""
    text = str(value).strip() if value is not None else ""
    if not text.isdigit():
        return None
    number = int(text)
    return number if 0 < number <= 2400 else None


def open_on(start, end) -> bool:
    """여는 시각과 닫는 시각이 둘 다 있고, 여는 시각 < 닫는 시각이면 그날 진료한다."""
    s, e = to_hhmm(start), to_hhmm(end)
    return s is not None and e is not None and s < e


def canonical_sido(df: pd.DataFrame) -> pd.Series:
    """같은 시도코드에 이름이 여러 개면(예: 360000 = '전남광주'·'전남') 가장 많이 쓴 이름으로 통일."""
    top = df.groupby("시도코드")["시도코드명"].agg(lambda s: s.value_counts().index[0])
    return df["시도코드"].map(top)


def build(sido: str, outdir: Path) -> dict:
    folder = latest_dir()
    hosp = read("hospitals", folder)
    detail = read("detail", folder)
    subj = read("subjects", folder)
    equip = read("equipment", folder)

    hosp["시도"] = canonical_sido(hosp)
    detail["일요일진료"] = [open_on(s, e) for s, e in zip(detail["진료시작시간_일요일"], detail["진료종료시간_일요일"])]
    detail["야간응급실"] = detail["응급실_야간_운영여부"].eq("Y")
    peds = set(subj.loc[subj["진료과목코드명"] == "소아청소년과", "암호화요양기호"])
    equip["장비대수"] = pd.to_numeric(equip["장비대수"], errors="coerce").fillna(0).astype(int)
    mri = equip[equip["장비코드명"] == "MRI"].groupby("암호화요양기호")["장비대수"].sum()

    places = pd.DataFrame({
        "이름": hosp["요양기관명"], "종별": hosp["종별코드명"], "시도": hosp["시도"], "구": hosp["시군구코드명"],
        "시도코드": hosp["시도코드"], "구코드": hosp["시군구코드"],
        "주소": hosp["주소"], "전화": hosp["전화번호"],
        "위도": pd.to_numeric(hosp["좌표(Y)"], errors="coerce"), "경도": pd.to_numeric(hosp["좌표(X)"], errors="coerce"),
        "개설연도": pd.to_numeric(hosp["개설일자"].str[:4], errors="coerce"),
        "id": hosp["암호화요양기호"],
    })
    places = places.merge(detail[["암호화요양기호", "일요일진료", "야간응급실"]], how="left",
                          left_on="id", right_on="암호화요양기호").drop(columns="암호화요양기호")
    places[["일요일진료", "야간응급실"]] = places[["일요일진료", "야간응급실"]].fillna(False).astype(bool)
    places["소아청소년과"] = places["id"].isin(peds)
    places["MRI대수"] = places["id"].map(mri).fillna(0).astype(int)

    mine = places[places["시도"] == sido]
    gu = mine.groupby("구").agg(
        기관수=("이름", "size"), 의원=("종별", lambda s: int((s == "의원").sum())),
        일요일진료=("일요일진료", "sum"), 야간응급실=("야간응급실", "sum"),
        소아청소년과=("소아청소년과", "sum"), MRI대수=("MRI대수", "sum"),
        위도=("위도", "mean"), 경도=("경도", "mean"),
    ).round({"위도": 6, "경도": 6}).reset_index()

    by_year = (places[places["개설연도"].between(2000, 2026)]
               .groupby(["개설연도", "종별"]).size().rename("개설수").reset_index())

    outdir.mkdir(parents=True, exist_ok=True)
    mine.to_csv(outdir / "places.csv", index=False, encoding="utf-8-sig")
    gu.to_csv(outdir / "gu_summary.csv", index=False, encoding="utf-8-sig")
    by_year.to_csv(outdir / "open_by_year.csv", index=False, encoding="utf-8-sig")

    return {
        "분기 폴더": folder.name,
        "전국 기관": len(places), "전국 일요일진료": int(detail["일요일진료"].sum()),
        "전국 MRI 대수": int(equip.loc[equip["장비코드명"] == "MRI", "장비대수"].sum()),
        f"{sido} 기관": len(mine), f"{sido} 구 수": len(gu),
        f"{sido} 일요일진료": int(mine["일요일진료"].sum()), f"{sido} 야간응급실": int(mine["야간응급실"].sum()),
        f"{sido} MRI 대수": int(mine["MRI대수"].sum()),
        "좌표 없음": int(mine["위도"].isna().sum()),
    }


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="hc.hira", description="HIRA 병의원 현황 CSV를 정리해 차트·서비스용 표를 만든다")
    p.add_argument("--sido", default="서울", help="시도 이름(예: 서울, 경기, 부산) — 기본 서울")
    p.add_argument("--outdir", type=Path, default=Path("exports/day12"), help="CSV 저장 폴더")
    a = p.parse_args(argv)
    for k, v in build(a.sido, a.outdir).items():
        print(f"  {k}: {v:,}" if isinstance(v, int) else f"  {k}: {v}")
    print(f"💾 저장: {a.outdir}/places.csv · gu_summary.csv · open_by_year.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())