"""make_visits.py — 보건소 방문검진 대상자 2,000명 합성(가짜) 명단 생성기 (Day07 6교시, 수업용)

실행: uv run python days/day07/tools/make_visits.py
결과: data/synthetic/day07_visits_2000.csv (머리글 + 2,000행)
같은 시드(20261208)라 누가 언제 실행해도 글자 하나까지 같은 파일이 나온다.
실제 사람·기관 정보는 없다. 동 이름도 가상이다. 입력 실수 몇 가지를 일부러 심어 두었다.
"""
import csv
import hashlib
import random
from pathlib import Path

SEED = 20261208                                   # 수업 날짜를 시드로 → 반 전체 같은 난수
N = 2000
DONGS = ["가람동", "나래동", "다솜동", "라온동", "마루동"]   # 가상 동 이름
OUT = Path("data/synthetic/day07_visits_2000.csv")


def clip(v, lo, hi):
    """v 를 lo~hi 사이로 자른다(자연스러운 값이 허용 범위를 넘지 않게)."""
    return max(lo, min(hi, v))


def make_rows(rng):
    """자연스러운 2,000명을 만든다. 한국 성인 방문검진 대상(40~89세 중심)에 가까운 분포."""
    rows = []
    for i in range(1, N + 1):
        sex = "F" if rng.random() < 0.52 else "M"
        age = int(rng.triangular(40, 90, 72))                          # 40~89세, 70대가 가장 많게
        mean_h = (172.0 if sex == "M" else 159.0) - 0.12 * (age - 40)  # 나이가 많을수록 평균 키가 작다
        h = round(clip(rng.gauss(mean_h, 5.5), 140, 195), 1)
        bmi = clip(rng.gauss(24.0, 3.2), 16.5, 39.0)
        w = round(bmi * (h / 100) ** 2, 1)
        sbp = int(clip(rng.gauss(108 + 0.45 * age + 0.6 * (bmi - 24), 13), 88, 220))
        dbp = int(clip(rng.gauss(0.45 * sbp + 18, 7), 50, sbp - 20))
        fpg = rng.gauss(96 + 0.15 * (age - 40) + 1.2 * (bmi - 24), 11)
        if rng.random() < 0.09:                                         # 약 9%는 혈당이 높은 쪽 꼬리
            fpg += abs(rng.gauss(45, 20))
        fpg = int(clip(fpg, 70, 400))
        rows.append({"id": f"VIS-{i:04d}", "dong": rng.choice(DONGS), "sex": sex, "age": age,
                     "height_cm": h, "weight_kg": w, "sbp": sbp, "dbp": dbp, "fpg": fpg})
    return rows


def plant_problems(rows, rng):
    """입력 실수를 22행에 심는다(행마다 한 가지). 무엇이 어디 있는지는 6교시에 코드로 찾는다."""
    idx = rng.sample(range(10, N), 22)            # 서로 다른 행 22개
    for k, i in enumerate(idx):
        r = rows[i]
        if k < 7:
            r["sbp"] = ""                          # 빈칸
        elif k < 11:
            r["height_cm"] = round(r["height_cm"] / 100, 2)   # 키를 m로 적음(1.62)
        elif k < 12:
            r["height_cm"] = 6.2                   # 6피트 2인치를 6.2로 적은 실수
        elif k < 15:
            r["sbp"], r["dbp"] = r["dbp"], r["sbp"]   # 수축기·이완기를 바꿔 적음
        elif k < 17:
            r["sbp"] = f'{str(r["sbp"])[:-1]}O'    # 숫자 0 자리에 영어 O
        elif k < 18:
            r["sbp"] = f'{r["sbp"]}mmHg'           # 단위를 칸에 같이 적음
        elif k < 20:
            r["weight_kg"] = round(r["weight_kg"] * 10, 1)   # 소수점을 빠뜨려 10배
        else:
            src = rows[i - 5]
            rows[i] = dict(src)                    # 앞사람 행을 통째로 한 번 더 적음(번호 중복)
    return rows


def main():
    rng = random.Random(SEED)
    rows = plant_problems(make_rows(rng), rng)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")   # 줄바꿈을 \n 하나로 고정(OS가 달라도 같은 파일)
        w.writeheader()
        w.writerows(rows)
    digest = hashlib.sha256(OUT.read_bytes()).hexdigest()[:12]
    print(f"만든 명단: {OUT} · {len(rows):,}명 · 지문 {digest}")


if __name__ == "__main__":
    main()
