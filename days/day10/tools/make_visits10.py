"""make_visits10.py — 보건소 진료 기록 6,000건 합성(가짜) 생성기 (Day10, 수업용)

실행: uv run python days/day10/tools/make_visits10.py
결과: data/synthetic/day10_visits.csv (머리글 + 6,000행, 2025-01-01 ~ 2026-11-30)
같은 시드(20261211)라 누가 언제 실행해도 글자 하나까지 같은 파일이 나온다.
실제 환자·기관 정보는 없다. 진단 코드는 공개된 KCD 코드 예 몇 개만 쓰고,
I50.10·I50.11 과 수가 코드(V로 시작)는 수업용 가상 코드다. 코드 표기 실수를 일부러 심어 두었다.
"""
import csv
import hashlib
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20261211                                   # 수업 날짜를 시드로 → 반 전체 같은 난수
N = 6000
OUT = Path("data/synthetic/day10_visits.csv")
START, DAYS = date(2025, 1, 1), 699               # 2025-01-01 부터 699일 = 2026-11-30 까지

DEPTS = [("01", 42), ("23", 22), ("00", 10), ("05", 8), ("13", 6), ("11", 5), ("03", 3), ("21", 4)]
GENERAL = [("I10.9", 30), ("E11.9", 16), ("E14.9", 2), ("E78.5", 10), ("E78.0", 5), ("E78.2", 3),
           ("K21.9", 6), ("K21.0", 3), ("K29.7", 5), ("K29.5", 3), ("K30", 3), ("J00", 5),
           ("J20.9", 4), ("I50.0", 2), ("I50.1", 4), ("I50.9", 2)]
DX_BY_DEPT = {
    "01": GENERAL, "23": GENERAL, "00": GENERAL,
    "05": [("M54.5", 50), ("M54.2", 25), ("M54.4", 25)],
    "21": [("M54.5", 50), ("M54.2", 25), ("M54.4", 25)],
    "13": [("J30.4", 40), ("J30.3", 20), ("J00", 25), ("J45.09", 15)],
    "11": [("J00", 50), ("J20.9", 30), ("J30.4", 20)],
    "03": [("F41.0", 100)],
}
FEE_BY_DX = {"I10": "VB110", "E11": "VC210", "E14": "VC210", "E78": "VC220", "M54": "VE410"}


def pick(rng, pairs):
    """(값, 가중치) 목록에서 가중치 비율대로 하나를 고른다."""
    return rng.choices([p[0] for p in pairs], weights=[p[1] for p in pairs])[0]


def make_rows(rng):
    """자연스러운 6,000건을 날짜순으로 만든다."""
    days = sorted(rng.randrange(DAYS) for _ in range(N))
    rows = []
    for i, d in enumerate(days, start=1):
        day = START + timedelta(days=d)
        dept = pick(rng, DEPTS)
        dx = pick(rng, DX_BY_DEPT[dept])
        if dx == "I50.1" and day.year == 2026:                  # 2026년부터 I50.1 이 둘로 나뉜 상황(수업용 가상 변경)
            dx = "I50.10" if rng.random() < 0.55 else "I50.11"
        age = rng.randint(1, 15) if dept == "11" else int(rng.triangular(19, 93, 66))
        r = rng.random()
        if r < 0.03:
            fee = "VD310"
        elif r < 0.55 and dx[:3] in FEE_BY_DX:
            fee = FEE_BY_DX[dx[:3]]
        else:
            fee = "VA101" if rng.random() < 0.3 else "VA201"
        rows.append({"visit_id": f"VST-{i:06d}", "visit_date": day.isoformat(),
                     "patient_id": f"SYN-{rng.randint(1, 1800):04d}", "sex": "F" if rng.random() < 0.55 else "M",
                     "age": age, "dept_code": dept, "dx_code": dx, "fee_code": fee})
    return rows


def plant_problems(rows, rng):
    """코드 표기 실수를 심는다. 무엇이 어디 있는지는 2~5교시에 명령과 코드로 찾는다."""
    def some(cond, k):
        return rng.sample([i for i, r in enumerate(rows) if cond(r) and i not in used], k)
    used = set()
    plan = [
        (lambda r: "." in r["dx_code"], 40, lambda r: r.update(dx_code=r["dx_code"].lower())),            # 소문자
        (lambda r: "." in r["dx_code"], 60, lambda r: r.update(dx_code=r["dx_code"].replace(".", ""))),   # 점 없음
        (lambda r: True, 15, lambda r: r.update(dx_code=" " + r["dx_code"])),                            # 앞 공백
        (lambda r: True, 10, lambda r: r.update(dx_code=r["dx_code"] + " ")),                            # 뒤 공백
        (lambda r: r["dx_code"] == "I10.9", 6, lambda r: r.update(dx_code="I1O.9")),                      # 숫자 0 → 영어 O
        (lambda r: r["dx_code"] == "E11.9", 4, lambda r: r.update(dx_code="E1l.9")),                      # 숫자 1 → 영어 소문자 l
        (lambda r: r["dx_code"] == "J00", 9, lambda r: r.update(dx_code="U07.1")),                        # 진짜 코드지만 수업용 코드표에 없음
        (lambda r: True, 12, lambda r: r.update(dx_code="")),                                            # 빈칸
        (lambda r: r["dx_code"] == "I10.9", 5, lambda r: r.update(dx_code="고혈압")),                      # 코드 자리에 병 이름
        (lambda r: r["dx_code"] in ("I50.10", "I50.11"), 7, lambda r: r.update(dx_code="I50.1")),         # 2026년에도 옛 코드로 입력
        (lambda r: True, 3, lambda r: r.update(dept_code="99")),                                         # 없는 진료과목 코드
        (lambda r: r["fee_code"] == "VA201", 10, lambda r: r.update(fee_code="va201")),                   # 수가 코드 소문자
        (lambda r: r["fee_code"] == "VA101", 8, lambda r: r.update(fee_code="VA301")),                    # 없는 수가 코드
    ]
    for cond, k, change in plan:
        for i in some(cond, k):
            change(rows[i])
            used.add(i)
    for r in rows:                                   # 2026년 3월분은 엑셀로 저장하다 진료과목 코드의 앞자리 0이 사라진 상황
        if r["visit_date"].startswith("2026-03") and r["dept_code"].startswith("0"):
            r["dept_code"] = r["dept_code"][1:]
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
    print(f"만든 진료 기록: {OUT} · {len(rows):,}건 · 지문 {digest}")


if __name__ == "__main__":
    main()
