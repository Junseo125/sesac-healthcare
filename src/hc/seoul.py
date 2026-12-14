"""서울 열린데이터광장 API 원본(JSON)을 표로 바꾸고, 구별 요약과 Tableau용 CSV를 만든다.

사용 예)
  uv run python -m hc.seoul --day 7 --time 2100
  uv run python -m hc.seoul --help
"""
import argparse
import json
import sys
from pathlib import Path

import pandas as pd

RAW = Path("data/raw/seoul")
DAY_NAMES = {1: "월요일", 2: "화요일", 3: "수요일", 4: "목요일", 5: "금요일", 6: "토요일", 7: "일요일", 8: "공휴일"}


def check_result(body: dict, service: str) -> None:
    """응답의 결과 코드가 정상(INFO-000)이 아니면 멈춘다."""
    code = body.get(service, {}).get("RESULT", {}).get("CODE") or body.get("RESULT", {}).get("CODE")
    if code != "INFO-000":
        raise ValueError(f"{service} 응답 오류: {code}")


def load_rows(service: str, day: str | None = None) -> pd.DataFrame:
    """data/raw/seoul/<서비스>/<날짜>/page_*.json 을 모두 읽어 한 표로 합친다. 날짜를 안 주면 가장 최근 날짜."""
    base = RAW / service
    folders = sorted(p for p in base.iterdir() if p.is_dir()) if base.exists() else []
    if not folders:
        raise FileNotFoundError(f"{base} 에 받은 데이터가 없습니다. 먼저 bash scripts/fetch_all.sh {service}")
    folder = base / day if day else folders[-1]
    rows = []
    for page in sorted(folder.glob("page_*.json")):
        body = json.loads(page.read_text(encoding="utf-8"))
        check_result(body, service)
        rows.extend(body[service]["row"])
    return pd.DataFrame(rows)


def gu_of(address) -> str | None:
    """'서울특별시 영등포구 ○○로 1' → '영등포구'"""
    if not isinstance(address, str):
        return None
    parts = address.split()
    return parts[1] if len(parts) > 1 and parts[1].endswith("구") else None


def to_hhmm(value) -> int | None:
    """'0930' → 930, 비어 있으면 None"""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    text = str(value).strip()
    return int(text) if text.isdigit() else None


def is_open(start, close, hhmm: int) -> bool:
    """여는 시각 <= 지금 < 닫는 시각 이면 영업 중. 자정을 넘기는 영업(예: 1800~0200)도 처리."""
    s, c = to_hhmm(start), to_hhmm(close)
    if s is None or c is None:
        return False
    if s < c:
        return s <= hhmm < c
    return hhmm >= s or hhmm < c


def tidy_places(df: pd.DataFrame, day: int, hhmm: int) -> pd.DataFrame:
    """약국·병의원 공통: 구·좌표·오늘 영업·지금 영업 칸을 만든다."""
    out = pd.DataFrame({
        "이름": df["DUTYNAME"],
        "구": df["DUTYADDR"].map(gu_of),
        "주소": df["DUTYADDR"],
        "전화": df["DUTYTEL1"],
        "위도": pd.to_numeric(df["WGS84LAT"], errors="coerce"),
        "경도": pd.to_numeric(df["WGS84LON"], errors="coerce"),
    })
    start, close = df[f"DUTYTIME{day}S"], df[f"DUTYTIME{day}C"]
    out["오늘영업"] = start.notna() & close.notna()
    out["지금영업"] = [is_open(s, c, hhmm) for s, c in zip(start, close)]
    out["영업시간"] = [f"{s}~{c}" if pd.notna(s) and pd.notna(c) else "" for s, c in zip(start, close)]
    return out


def build(day: int, hhmm: int, outdir: Path) -> dict:
    pharm_raw = load_rows("TbPharmacyOperateInfo")
    hosp_raw = load_rows("TbHospitalInfo")

    pharm = tidy_places(pharm_raw, day, hhmm)
    hosp = tidy_places(hosp_raw, day, hhmm)
    hosp["종별"] = hosp_raw["DUTYDIVNAM"]
    hosp["응급실운영"] = hosp_raw["DUTYERYN"].astype(str).eq("1")

    gu = (
        pharm.groupby("구").agg(약국수=("이름", "size"), 지금영업약국=("지금영업", "sum"))
        .join(hosp.groupby("구").agg(병의원수=("이름", "size"), 응급실운영=("응급실운영", "sum")), how="outer")
        .fillna(0).astype(int)
    )
    gu = gu.join(pharm.groupby("구")[["위도", "경도"]].mean().round(6))   # 구 중심점(약국 좌표 평균) — 지도용

    air_csv = Path("data/interim/air_timeseries.csv")
    if air_csv.exists():
        air = pd.read_csv(air_csv, dtype={"측정시각": str})
        air["측정일시"] = pd.to_datetime(air["측정시각"], format="%Y%m%d%H%M")   # Tableau가 날짜로 읽도록
        latest = air[air["측정시각"] == air["측정시각"].max()].set_index("구")[["PM10", "PM25", "등급"]]
        gu = gu.join(latest, how="left")

    gu = gu.reset_index().rename(columns={"index": "구"})
    label = f"{DAY_NAMES[day]} {hhmm:04d}"
    for frame in (pharm, hosp, gu):
        frame["기준"] = label

    outdir.mkdir(parents=True, exist_ok=True)
    pharm.to_csv(outdir / "day11_pharmacies.csv", index=False, encoding="utf-8-sig")
    hosp.to_csv(outdir / "day11_hospitals.csv", index=False, encoding="utf-8-sig")
    gu.to_csv(outdir / "day11_gu_summary.csv", index=False, encoding="utf-8-sig")
    if air_csv.exists():
        air.to_csv(outdir / "day11_air_timeseries.csv", index=False, encoding="utf-8-sig")

    return {
        "약국": len(pharm), "지금영업약국": int(pharm["지금영업"].sum()),
        "병의원": len(hosp), "응급실운영": int(hosp["응급실운영"].sum()),
        "구 없음(주소 확인)": int(pharm["구"].isna().sum() + hosp["구"].isna().sum()),
        "좌표 없음": int(pharm["위도"].isna().sum() + hosp["위도"].isna().sum()),
        "구": len(gu),
    }


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(prog="hc.seoul", description="서울 약국·병의원·대기질 원본을 Tableau용 CSV로 만든다")
    p.add_argument("--day", type=int, default=7, choices=range(1, 9), help="요일 번호 1=월 … 7=일, 8=공휴일 (기본 7)")
    p.add_argument("--time", type=int, default=2100, help="기준 시각 HHMM (기본 2100)")
    p.add_argument("--outdir", type=Path, default=Path("exports/tableau"), help="CSV 저장 폴더")
    a = p.parse_args(argv)
    result = build(a.day, a.time, a.outdir)
    print(f"📍 기준: {DAY_NAMES[a.day]} {a.time:04d}")
    for k, v in result.items():
        print(f"  {k}: {v}")
    print(f"💾 저장: {a.outdir}/day11_*.csv")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())