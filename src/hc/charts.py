"""exports/day12/ 의 표로 차트 3장(PNG)을 그린다.  사용 예) uv run python -m hc.charts"""
import platform
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")                                   # 창을 띄우지 않고 파일로만 저장
import matplotlib.pyplot as plt
import pandas as pd

EXP = Path("exports/day12")
OUT = Path("reports/day12")


def korean_font() -> str:
    """운영체제에 맞는 한글 글꼴을 고른다(없으면 네모 □□로 깨짐)."""
    name = {"Windows": "Malgun Gothic", "Darwin": "AppleGothic"}.get(platform.system(), "NanumGothic")
    plt.rcParams["font.family"] = name
    plt.rcParams["axes.unicode_minus"] = False          # 마이너스 기호 깨짐 방지
    return name


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    print("글꼴:", korean_font())
    OUT.mkdir(parents=True, exist_ok=True)
    gu = pd.read_csv(EXP / "gu_summary.csv")
    year = pd.read_csv(EXP / "open_by_year.csv")

    # ① 구별 소아청소년과 진료 기관 수 — 적은 구가 위로
    g = gu.sort_values("소아청소년과")
    fig, ax = plt.subplots(figsize=(7, 8))
    ax.barh(g["구"], g["소아청소년과"], color="#4C78A8")
    ax.set_title("서울 구별 소아청소년과 진료 기관 수 (HIRA 2026-09-30 기준)")
    ax.set_xlabel("기관 수")
    for y, v in enumerate(g["소아청소년과"]):
        ax.text(v + 2, y, str(v), va="center", fontsize=8)
    fig.tight_layout(); fig.savefig(OUT / "chart1_peds_by_gu.png", dpi=150); plt.close(fig)

    # ② 일요일 진료 vs 야간 응급실 — 구별 묶음 막대
    g = gu.sort_values("일요일진료", ascending=False)
    fig, ax = plt.subplots(figsize=(11, 5))
    x = range(len(g))
    ax.bar([i - 0.2 for i in x], g["일요일진료"], width=0.4, label="일요일 진료", color="#4C78A8")
    ax.bar([i + 0.2 for i in x], g["야간응급실"], width=0.4, label="야간 응급실", color="#F58518")
    ax.set_xticks(list(x), g["구"], rotation=60)
    ax.set_title("서울 구별 일요일 진료 기관 · 야간 응급실 운영 기관"); ax.legend()
    fig.tight_layout(); fig.savefig(OUT / "chart2_sunday_er.png", dpi=150); plt.close(fig)

    # ③ 연도별 개설 수(전국) — 의원·치과의원·한의원
    fig, ax = plt.subplots(figsize=(9, 4.5))
    for kind in ["의원", "치과의원", "한의원"]:
        k = year[year["종별"] == kind]
        ax.plot(k["개설연도"], k["개설수"], marker="o", markersize=3, label=kind)
    ax.set_title("지금 문 연 기관의 개설 연도 (전국 · 2026년은 9월까지)")
    ax.set_xlabel("개설 연도"); ax.set_ylabel("기관 수"); ax.legend()
    fig.tight_layout(); fig.savefig(OUT / "chart3_open_by_year.png", dpi=150); plt.close(fig)

    for p in sorted(OUT.glob("chart*.png")):
        print(f"🖼  {p} ({p.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())