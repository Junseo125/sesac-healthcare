"""make_batches.py — 보건소로 매일 들어오는 '검사 결과 접수 파일' 7일치 합성(가짜) 자료 생성기 (Day14, 수업용)

실행: uv run python days/day14/tools/make_batches.py
결과: data/synthetic/day14/inbox/lab_results_2026-12-10.csv ~ 2026-12-16.csv (7개)
      data/synthetic/day14/inbox/manifest.csv  (접수 대장: 보낸 쪽이 적어 보낸 행 수)
      data/synthetic/day14/truth_daily.csv     (보낸 쪽 원장 기준 정답: 날짜별 행 수·양성 수)
같은 시드(20261217)라 누가 언제 실행해도 글자 하나까지 같은 파일이 나온다.
실제 사람·기관 정보는 없다. 검사기관 코드(L01~L08)·동 이름은 가상이다. 문제를 일부러 심어 두었다.
"""
import csv
import hashlib
import random
from datetime import date, timedelta
from pathlib import Path

SEED = 20261217                                   # 수업 날짜를 시드로 → 반 전체 같은 난수
OUT = Path("data/synthetic/day14")
INBOX = OUT / "inbox"
DAYS = [date(2026, 12, 10) + timedelta(days=i) for i in range(7)]      # 목~수 7일
VOLUME = [2480, 2390, 1310, 1180, 2720, 2613, 2560]                    # 보낸 쪽이 보낸 행 수(주말은 적다)
POS_RATE = [0.060, 0.066, 0.072, 0.078, 0.086, 0.094, 0.102]           # 양성률이 조금씩 오르는 한 주
LABS = ["L01", "L02", "L03", "L04", "L05", "L06", "L07", "L08"]        # 가상 검사기관 8곳
LAB_W = [22, 18, 15, 12, 11, 9, 8, 5]                                  # 기관별 물량 비중
DONGS = ["가람동", "나래동", "다솜동", "라온동", "마루동"]              # 가상 동 이름
COLS = ["result_id", "report_date", "lab_code", "specimen_date", "sex", "age", "dong", "test_type", "result", "ct_value"]
EXPORT_LIMIT = 2000                               # 옛 내보내기 도구의 한 파일 행 수 한도(이야기 속 설정)


def make_day(rng, day, n, pos_rate):
    """하루치 깨끗한 접수 행 n개를 만든다."""
    rows = []
    for i in range(1, n + 1):
        test_type = "PCR" if rng.random() < 0.7 else "신속항원"
        u = rng.random()
        result = "양성" if u < pos_rate else ("미결정" if u < pos_rate + 0.01 else "음성")
        ct = ""
        if test_type == "PCR" and result == "양성":                    # Ct 값은 PCR 양성에만 적는다
            ct = f"{max(12.0, min(38.0, rng.gauss(24, 5))):.1f}"
        rows.append({
            "result_id": f"R-{day:%y%m%d}-{i:05d}",
            "report_date": day.isoformat(),
            "lab_code": rng.choices(LABS, weights=LAB_W)[0],
            "specimen_date": (day - timedelta(days=rng.choice([0, 0, 1, 1, 1, 2]))).isoformat(),
            "sex": "F" if rng.random() < 0.52 else "M",
            "age": int(rng.triangular(0, 100, 38)),
            "dong": rng.choice(DONGS),
            "test_type": test_type,
            "result": result,
            "ct_value": ct,
        })
    return rows


def plant_values(rng, batches):
    """값·모양 문제를 심는다(12-11·12-13·12-14). 어디에 무엇이 있는지는 오늘 검사 규칙으로 찾는다."""
    d11, d13, d14 = batches[1], batches[3], batches[4]

    # 12-11 값 문제: 말이 안 되는 나이·Ct, 약속에 없는 결과 표기, 기관 코드 빈칸
    idx = rng.sample(range(len(d11)), 23)
    for k, i in enumerate(idx):
        r = d11[i]
        if k < 2:
            r["age"] = 250
        elif k < 3:
            r["age"] = -1
        elif k < 6:
            r["test_type"], r["result"], r["ct_value"] = "PCR", "양성", "99.0"
        elif k < 8:
            r["test_type"], r["result"], r["ct_value"] = "PCR", "양성", "0.0"
        elif k < 12:
            r["result"], r["ct_value"] = "POS", ""
        elif k < 18:
            r["result"], r["ct_value"] = "양성 ", ""            # 뒤에 공백 한 칸
        else:
            r["lab_code"] = ""

    # 12-13 열 사이 모순: 검체 채취일이 보고일보다 늦음, 음성인데 Ct 값이 적힘
    idx = rng.sample(range(len(d13)), 12)
    for k, i in enumerate(idx):
        r = d13[i]
        if k < 8:
            r["specimen_date"] = (date.fromisoformat(r["report_date"]) + timedelta(days=rng.choice([1, 2, 30]))).isoformat()
        else:
            r["test_type"], r["result"], r["ct_value"] = "PCR", "음성", f"{rng.uniform(20, 35):.1f}"

    # 12-14 모양 문제: 한 기관(L05)이 나이를 '45세'처럼 적어 보냄(25칸) + 약속에 없는 열(memo)이 붙음
    l05 = [i for i, r in enumerate(d14) if r["lab_code"] == "L05"]
    for i in rng.sample(l05, 25):
        d14[i]["age"] = f'{d14[i]["age"]}세'
    for r in d14:
        r["memo"] = ""
    for i in rng.sample(range(len(d14)), 6):
        d14[i]["memo"] = "재검"


def plant_volume(rng, batches):
    """행 수 문제를 심는다(12-15 잘림·12-16 중복). 정정으로 양성이 된 건수를 돌려준다."""
    d15, d16 = batches[5], batches[6]

    # 12-15 잘림: 옛 내보내기 도구의 한도(2,000행)에서 조용히 끊김 — 대장에는 2,613행으로 적혀 있다
    del d15[EXPORT_LIMIT:]

    # 12-16 중복: 한 묶음(40행)이 다시 전송돼 끝에 붙음 + 같은 번호인데 결과가 바뀐 정정 행 3개
    resend = [dict(r) for r in d16[500:540]]
    neg = [i for i, r in enumerate(d16) if r["result"] == "음성" and r["test_type"] == "PCR"]
    fixes = []
    for i in rng.sample(neg, 3):
        r = dict(d16[i])
        r["result"], r["ct_value"] = "양성", f"{rng.uniform(28, 36):.1f}"
        fixes.append(r)
    d16.extend(resend + fixes)
    return len(fixes)


def write_csv(path, rows, cols):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")   # 줄바꿈을 \n 하나로 고정(OS가 달라도 같은 파일)
        w.writeheader()
        w.writerows(rows)


def main():
    rng = random.Random(SEED)
    batches = [make_day(rng, d, n, p) for d, n, p in zip(DAYS, VOLUME, POS_RATE)]
    plant_values(rng, batches)
    # 정답(보낸 쪽 원장 기준): 표기가 달라도('POS'·'양성 ') 양성은 양성, 잘리거나 두 번 온 행은 한 번씩만 센다
    truth = [{"report_date": d.isoformat(), "rows": len(b), "positives": sum(r["result"].strip() in ("양성", "POS") for r in b)}
             for d, b in zip(DAYS, batches)]
    truth[6]["positives"] += plant_volume(rng, batches)               # 12-16 정정 3건은 최종 결과가 양성
    INBOX.mkdir(parents=True, exist_ok=True)
    manifest = []
    for d, b, n in zip(DAYS, batches, VOLUME):
        name = f"lab_results_{d.isoformat()}.csv"
        write_csv(INBOX / name, b, COLS + (["memo"] if "memo" in b[0] else []))
        manifest.append({"report_date": d.isoformat(), "file": name, "declared_rows": n})
    write_csv(INBOX / "manifest.csv", manifest, ["report_date", "file", "declared_rows"])
    write_csv(OUT / "truth_daily.csv", truth, ["report_date", "rows", "positives"])
    h = hashlib.sha256()
    for p in sorted(INBOX.glob("*.csv")):                             # 이름순으로 8개 파일을 이어 붙여 지문 하나
        h.update(p.read_bytes())
    total = sum(len(b) for b in batches)
    print(f"만든 접수 파일: {INBOX}/ · 7일치 {total:,}행 + 접수 대장 · 묶음 지문 {h.hexdigest()[:12]}")


if __name__ == "__main__":
    main()
