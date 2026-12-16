"""make_dirty_visits.py — 다섯 동의 방문검진 접수 파일을 합친 '더러운' 합성 기록 생성기 (Day13 1교시, 수업용)

실행: uv run python days/day13/tools/make_dirty_visits.py
결과: data/synthetic/day13_visits_raw.csv   합쳐서 받은 기록(문제를 심어 둠)
      data/synthetic/day13_sent_counts.csv  각 동이 '보냈다'고 적어 준 건수
같은 시드(20261216)라 누가 언제 실행해도 글자 하나까지 같은 파일이 나온다.
실제 사람·기관 정보는 없다. 동 이름도 가상이다. 문제 다섯 종류(중복·숨은 결측·이상값·표기·형식)를 일부러 심었다.
어느 줄에 몇 건인지는 적지 않는다 — 오늘 명령으로 찾는다.
"""
import csv
import datetime as dt
import hashlib
import random
from pathlib import Path

SEED = 20261216                                   # 수업 날짜를 시드로 → 반 전체 같은 난수
N = 3200                                          # 다섯 동이 보낸 건수의 합
DONGS = ["가람동", "나래동", "다솜동", "라온동", "마루동"]   # 가상 동 이름(Day07과 같음)
COLS = ["id", "dong", "visit_date", "sex", "age", "height_cm", "weight_kg", "sbp", "dbp", "fpg"]
RAW = Path("data/synthetic/day13_visits_raw.csv")
SENT = Path("data/synthetic/day13_sent_counts.csv")


def clip(v, lo, hi):
    """v 를 lo~hi 사이로 자른다(자연스러운 값이 허용 범위를 넘지 않게)."""
    return max(lo, min(hi, v))


def workdays():
    """접수 기간(2026-09-01 ~ 2026-11-30)의 평일 목록."""
    d, out = dt.date(2026, 9, 1), []
    while d <= dt.date(2026, 11, 30):
        if d.weekday() < 5:
            out.append(d)
        d += dt.timedelta(days=1)
    return out


def make_rows(rng):
    """문제가 없는 3,200명을 만든다. 한국 성인 방문검진 대상(40~89세 중심)에 가까운 분포."""
    days, rows = workdays(), []
    for _ in range(N):
        sex = "F" if rng.random() < 0.52 else "M"
        age = int(rng.triangular(40, 90, 72))
        mean_h = (172.0 if sex == "M" else 159.0) - 0.12 * (age - 40)
        h = round(clip(rng.gauss(mean_h, 5.5), 140, 195), 1)
        bmi = clip(rng.gauss(24.0, 3.2), 16.5, 39.0)
        w = round(bmi * (h / 100) ** 2, 1)
        sbp = int(clip(rng.gauss(108 + 0.45 * age + 0.6 * (bmi - 24), 13), 88, 220))
        dbp = int(clip(rng.gauss(0.45 * sbp + 18, 7), 50, sbp - 20))
        fpg = rng.gauss(96 + 0.15 * (age - 40) + 1.2 * (bmi - 24), 11)
        if rng.random() < 0.09:
            fpg += abs(rng.gauss(45, 20))
        fpg = int(clip(fpg, 70, 400))
        dong = rng.choices(DONGS, weights=[24, 21, 20, 19, 16])[0]
        rows.append({"dong": dong, "visit_date": rng.choice(days).isoformat(), "sex": sex, "age": age,
                     "height_cm": h, "weight_kg": w, "sbp": sbp, "dbp": dbp, "fpg": fpg})
    rows.sort(key=lambda r: DONGS.index(r["dong"]))            # 동별 파일을 차례로 이어 붙인 모양
    for i, r in enumerate(rows, start=1):
        r["id"] = f"V13-{i:05d}"                               # 접수 번호는 합친 순서대로
    return rows


def plant(rows, rng):
    """문제를 심는다. 한 행에 한 가지씩(서로 다른 행)."""
    def pick(n):
        return [todo.pop() for _ in range(n)]
    todo = list(range(len(rows)))
    rng.shuffle(todo)
    # ── 형식: 날짜 표기 섞임 · 단위가 칸에 들어감 · 소수 쉼표 · 숫자 자리에 영어 O
    for i in pick(60):
        rows[i]["visit_date"] = rows[i]["visit_date"].replace("-", ".")
    for i in pick(40):
        y, m, d = rows[i]["visit_date"].split("-")
        rows[i]["visit_date"] = f"{y}/{int(m)}/{int(d)}"
    for i in pick(30):
        rows[i]["visit_date"] = rows[i]["visit_date"].replace("-", "")
    for i in pick(3):
        rows[i]["visit_date"] = rng.choice(["2026-09-31", "2026-11-31"])        # 달력에 없는 날
    for i in pick(4):
        rows[i]["visit_date"] = rows[i]["visit_date"].replace("2026", "2025")   # 연도를 잘못 적음
    for i in pick(12):
        rows[i]["sbp"] = f'{rows[i]["sbp"]}mmHg'
    for i in pick(8):
        rows[i]["height_cm"] = f'{rows[i]["height_cm"]}cm'
    for i in pick(6):
        rows[i]["weight_kg"] = f'{rows[i]["weight_kg"]}kg'
    for i in pick(9):
        rows[i]["weight_kg"] = str(rows[i]["weight_kg"]).replace(".", ",")
    for i in pick(5):
        rows[i]["sbp"] = f'{str(rows[i]["sbp"])[:-1]}O'
    # ── 숨은 결측: 빈칸 말고도 '값처럼 보이는 빈칸'
    for col, token, n in [("fpg", "", 40), ("sbp", "", 12), ("fpg", "-", 14), ("fpg", "모름", 8),
                          ("weight_kg", "N/A", 7), ("fpg", 999, 15), ("sbp", 999, 6)]:
        for i in pick(n):
            rows[i][col] = token
    # ── 이상값: 단위 실수 · 자릿수 실수 · 뒤바뀜
    for i in pick(12):
        rows[i]["height_cm"] = round(rows[i]["height_cm"] / 100, 2)             # 키를 m로 적음
    for i in pick(7):
        rows[i]["weight_kg"] = round(rows[i]["weight_kg"] * 10, 1)              # 소수점을 빠뜨려 10배
    for i in pick(9):
        rows[i]["sbp"], rows[i]["dbp"] = rows[i]["dbp"], rows[i]["sbp"]         # 수축기·이완기를 바꿔 적음
    for i in pick(4):
        rows[i]["age"] = rows[i]["age"] * 10                                    # 72 → 720
    # ── 표기: 같은 뜻 다른 글자
    for n, m, f in [(120, "남", "여"), (20, "m", "f"), (14, "Male", "Female"), (10, "남자", "여성")]:
        for i in pick(n):
            rows[i]["sex"] = m if rows[i]["sex"] == "M" else f
    for i in pick(3):
        rows[i]["sex"] = "?"
    for i in pick(45):
        rows[i]["dong"] = rows[i]["dong"] + " "
    for i in pick(20):
        rows[i]["dong"] = " " + rows[i]["dong"]
    for i in pick(18):
        rows[i]["dong"] = rows[i]["dong"][:-1] + " 동"
    for i in pick(12):
        rows[i]["dong"] = rows[i]["dong"][:-1]
    return rows


def merge_accidents(rows, rng):
    """합치는 과정에서 생긴 사고 세 가지: 끝이 잘림 · 같은 묶음을 두 번 붙임 · 같은 번호로 다시 입력."""
    def base_dong(r):
        return r["dong"].replace(" ", "")[:2]
    idx = [i for i, r in enumerate(rows) if base_dong(r) == "라온"]
    del rows[idx[-60]:idx[-1] + 1]                             # 라온동 파일의 마지막 60행이 사라짐
    idx = [i for i, r in enumerate(rows) if base_dong(r) == "다솜"]
    start = idx[200]
    rows[idx[-1] + 1:idx[-1] + 1] = [dict(r) for r in rows[start:start + 36]]   # 다솜동 36행을 한 번 더 붙임
    for i in sorted(rng.sample(range(100, len(rows) - 100), 6), reverse=True):
        again = dict(rows[i])
        if isinstance(again["dbp"], int):
            again["dbp"] = again["dbp"] + rng.choice([-6, -4, 4, 6])           # 다시 재서 값이 조금 다름
        else:
            again["age"] = again["age"] + 1
        rows.insert(i + rng.randint(3, 40), again)
    return rows


def main():
    rng = random.Random(SEED)
    rows = make_rows(rng)
    sent = {d: sum(r["dong"] == d for r in rows) for d in DONGS}   # 각 동이 보낸 건수(문제를 심기 전)
    rows = merge_accidents(plant(rows, rng), rng)
    RAW.parent.mkdir(parents=True, exist_ok=True)
    with open(RAW, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS, lineterminator="\n")     # 줄바꿈을 \n 하나로 고정(OS가 달라도 같은 파일)
        w.writeheader()
        w.writerows(rows)
    with open(SENT, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["dong", "sent_rows"])
        w.writerows(sent.items())
    for p, n in [(RAW, len(rows)), (SENT, len(sent))]:
        print(f"만든 파일: {p} · {n:,}행 · 지문 {hashlib.sha256(p.read_bytes()).hexdigest()[:12]}")
    print("합성 자료 — 실제 검진 기록이 아님")


if __name__ == "__main__":
    main()
