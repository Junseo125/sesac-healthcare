"""make_sql_data.py — SQL 실습용 '합성 대체본' 생성기 (Day09, 수업용)

실행: uv run python days/day09/tools/make_sql_data.py
결과: data/synthetic/day09_hospitals_synth.csv   병의원 현황(정제본 모양, UTF-8, 30,000행 · 열 12개)
      data/synthetic/day09_population_synth.csv  시군구 인구표(시도·시군구명·인구·기준월, 232행)
      data/synthetic/day09_kind_codes.csv        종별 코드표(옛 판 — 코드 하나가 빠져 있다, 10행)
      data/synthetic/day09_README.txt            이 자료가 무엇인지 적은 안내문

합성 대체본 — 실제 통계 아님. 시도 이름 17개만 실제 이름이고, 시군구 229곳의 이름·인구·기관은 모두 가짜다.
Day08 생성기와 같은 시드(20261209)·같은 순서로 만든 뒤 Day08 4교시와 같은 정제를 거친다.
그래서 어제를 결석했어도 어제 정제본과 글자 하나까지 같은 표에서 출발한다.
"""
import csv
import hashlib
import random
from pathlib import Path

SEED = 20261209
N_BASE = 30000
OUT_DIR = Path("data/synthetic")
HOSP = OUT_DIR / "day09_hospitals_synth.csv"
POP = OUT_DIR / "day09_population_synth.csv"
KIND = OUT_DIR / "day09_kind_codes.csv"
NOTE = OUT_DIR / "day09_README.txt"

# (짧은 이름, 정식 이름, 시도코드, 시군구 수, 유형, 우편번호 시작) — 시도 이름·코드 체계만 실제와 같다
SIDO = [
    ("서울", "서울특별시", "110000", 25, "metro", 1000), ("부산", "부산광역시", "210000", 16, "metro", 46000),
    ("인천", "인천광역시", "220000", 10, "metro", 21000), ("대구", "대구광역시", "230000", 9, "metro", 41000),
    ("광주", "광주광역시", "240000", 5, "metro", 61000), ("대전", "대전광역시", "250000", 5, "metro", 34000),
    ("울산", "울산광역시", "260000", 5, "metro", 44000), ("경기", "경기도", "310000", 31, "do", 10000),
    ("강원", "강원특별자치도", "320000", 18, "do", 24000), ("충북", "충청북도", "330000", 11, "do", 27000),
    ("충남", "충청남도", "340000", 15, "do", 31000), ("전북", "전북특별자치도", "350000", 14, "do", 54000),
    ("전남", "전라남도", "360000", 22, "do", 57000), ("경북", "경상북도", "370000", 22, "do", 36000),
    ("경남", "경상남도", "380000", 18, "do", 50000), ("제주", "제주특별자치도", "390000", 2, "do", 63000),
    ("세종", "세종특별자치시", "410000", 1, "sejong", 30000),
]
STEMS = ("가람 나래 다솜 라온 마루 바다 새별 아라 한빛 푸른 누리 도담 미르 보람 슬기 은솔 해솔 가온 다온 소담 "
         "이든 초롱 하늘 단비 별하 새롬 온새 윤슬 잔디 한울 고운 늘봄 다래 마음 버들 솔빛 아름 여울 지음 한결").split()
WORDS = ("새봄 맑은 든든 햇살 미소 다정 온누리 바른 밝은 열린 늘편한 참좋은 푸른숲 연세봄 서울봄 한마음 사랑 "
         "정다운 튼튼 으뜸 누리봄 새하늘 한사랑 예쁜 편안한 고마운 반가운 싱그런 포근한 든솔").split()
DEPTS = ["내과", "내과", "내과", "소아청소년과", "정형외과", "이비인후과", "가정의학과", "안과", "피부과",
         "산부인과", "정신건강의학과", "외과", "비뇨의학과", "신경과", "재활의학과", ""]
KIND_CODE = {"상급종합병원": "01", "종합병원": "11", "병원": "21", "요양병원": "28", "의원": "31", "치과병원": "41",
             "치과의원": "51", "보건소": "71", "보건지소": "72", "한방병원": "92", "한의원": "93"}
KIND_GROUP = {"상급종합병원": "병원급", "종합병원": "병원급", "병원": "병원급", "요양병원": "요양·한방", "한방병원": "요양·한방",
              "치과병원": "치과", "치과의원": "치과", "의원": "의원급", "한의원": "의원급", "보건소": "보건기관", "보건지소": "보건기관"}
SMALL = ("의원", "치과의원", "한의원")


def make_districts(rng):
    """시군구 229곳(이름·코드·인구·유형). 같은 이름의 구·시·군이 여러 시도에 나온다(실제의 '중구'처럼)."""
    out = []
    for short, full, code, n, typ, zip0 in SIDO:
        if typ == "sejong":
            names = ["세종시"]
        else:
            stems = rng.sample(STEMS, n)
            if short in ("서울", "부산", "대전") and "한빛" not in stems:
                stems[0] = "한빛"
            if short == "서울":
                stems.remove("한빛")
                stems.insert(0, "한빛")
            n_si = n if typ == "metro" else max(1, round(n * 0.45))
            names = []
            for k, s in enumerate(stems):
                if typ == "metro":
                    names.append(s + ("군" if short != "서울" and k == n - 1 else "구"))
                else:
                    names.append(s + ("시" if k < n_si else "군"))
        for k, name in enumerate(names, start=1):
            suffix = name[-1]
            if typ == "sejong":
                pop = 391000 + rng.randrange(0, 900)
            elif suffix == "구":
                pop = int(rng.triangular(80000, 560000, 230000))
            elif suffix == "시":
                pop = int(rng.triangular(60000, 900000, 180000))
            else:
                pop = int(rng.triangular(18000, 110000, 38000))
            if short == "서울":
                factor = 1.35
            elif typ == "metro":
                factor = 1.15 if suffix == "구" else 0.8
            elif suffix == "군":
                factor = 0.72
            else:
                factor = 1.0 if short == "경기" else 0.93
            factor *= rng.lognormvariate(0, 0.22)
            out.append({"sido": short, "sido_full": full, "sido_code": code, "sgg": name,
                        "sgg_code": f"{code[:2]}{k:04d}", "pop": pop, "kind": suffix, "factor": factor,
                        "zip0": zip0 + (k - 1) * 100})
    return out


def kind_weights(d):
    big = d["pop"] >= 300000 and d["kind"] != "군"
    gun = d["kind"] == "군"
    return {"상급종합병원": 0.0016 if big else 0.0, "종합병원": 0.0016 if gun else 0.0050,
            "병원": 0.006 if gun else 0.021, "요양병원": 0.030 if gun else 0.017, "의원": 0.44 if gun else 0.50,
            "치과병원": 0.0 if gun else 0.003, "치과의원": 0.20 if gun else 0.26, "한방병원": 0.002 if gun else 0.008,
            "한의원": 0.21 if gun else 0.19, "보건지소": 0.16 if gun else (0.0 if d["kind"] == "구" else 0.03)}


def doctors(kind, rng):
    if kind == "상급종합병원":
        return int(max(300, min(1500, rng.gauss(620, 160))))
    if kind == "종합병원":
        return int(max(15, min(350, rng.lognormvariate(4.0, 0.6))))
    if kind == "병원":
        return int(max(2, min(40, rng.lognormvariate(1.9, 0.6))))
    if kind in ("요양병원", "한방병원"):
        return rng.randint(2, 11)
    if kind == "치과병원":
        return rng.randint(3, 20)
    if kind == "보건소":
        return rng.randint(2, 8)
    if kind == "보건지소":
        return 1
    return rng.choices([1, 2, 3, 4, 5, 6], weights=[72, 18, 5, 3, 1, 1])[0]


def open_date(rng):
    y = int(rng.triangular(1975, 2027, 2016))
    m = rng.randint(1, 11 if y == 2026 else 12)
    return f"{min(y, 2026)}{m:02d}{rng.randint(1, 28):02d}"


def make_hospitals(districts, rng):
    """기관 30,000곳: 시군구마다 보건소 1곳 + 인구×밀도에 비례해 나눈 나머지."""
    weights = [d["pop"] * d["factor"] for d in districts]
    rest = N_BASE - len(districts)
    raw = [w / sum(weights) * rest for w in weights]
    counts = [int(x) for x in raw]
    order = sorted(range(len(raw)), key=lambda i: (raw[i] - counts[i], -i), reverse=True)
    for i in order[: rest - sum(counts)]:
        counts[i] += 1
    rows = []
    for d, c in zip(districts, counts):
        kw = kind_weights(d)
        kinds = ["보건소"] + rng.choices(list(kw), weights=list(kw.values()), k=c)
        for kind in kinds:
            word = rng.choice(WORDS)
            if kind == "의원":
                name = f"{word}{rng.choice(DEPTS)}의원"
            elif kind == "상급종합병원":
                name = f"{word}대학교병원"
            elif kind == "보건소":
                name = f"{d['sgg']}보건소"
            elif kind == "보건지소":
                name = f"{d['sgg']} {word}보건지소"
            else:
                name = f"{word}{kind}"
            rows.append({"요양기호": "", "요양기관명": f"{name}(합성)", "종별코드": KIND_CODE[kind], "종별코드명": kind,
                         "시도코드": d["sido_code"], "시도코드명": d["sido"], "시군구코드": d["sgg_code"],
                         "시군구코드명": d["sgg"], "우편번호": f"{d['zip0'] + rng.randrange(100):05d}",
                         "개설일자": open_date(rng), "총의사수": doctors(kind, rng)})
    rng.shuffle(rows)
    for i, r in enumerate(rows, start=1):
        r["요양기호"] = f"SYNH-{i:05d}"
    return rows


def plant_like_day08(rows, rng):
    """Day08 원자료에 심었던 문제를 같은 순서로 다시 심는다(뒤에서 정제하면 어제 정제본과 같아진다)."""
    clinics = [i for i, r in enumerate(rows) if r["종별코드명"] == "의원"]
    dental = [i for i, r in enumerate(rows) if r["종별코드명"] == "치과의원"]
    used = set()

    def pick(pool, k):
        got = rng.sample([i for i in pool if i not in used], k)
        used.update(got)
        return got

    everything = range(len(rows))
    for i, v in zip(pick(clinics, 3), (2100, 1800, 1650)):
        rows[i]["총의사수"] = v
    for i in pick(clinics, 35):
        rows[i]["종별코드명"] = "의원 "
    for i in pick(dental, 20):
        rows[i]["종별코드명"] = " 치과의원"
    for i in pick(everything, 180):
        rows[i]["총의사수"] = ""
    for i in pick(everything, 4):
        rows[i]["총의사수"] = f'{rows[i]["총의사수"]}명'
    for i in pick(everything, 60):
        rows[i]["우편번호"] = ""
    for i in pick(everything, 25):
        rows[i]["개설일자"] = ""
    for i in pick(everything, 40):
        s = rows[i]["개설일자"]
        rows[i]["개설일자"] = f"{s[:4]}-{s[4:6]}-{s[6:]}"
    for i, v in zip(pick(everything, 3), ("20231301", "20220230", "19990931")):
        rows[i]["개설일자"] = v
    for i in pick(everything, 12):
        rows.insert(rng.randrange(len(rows)), dict(rows[i]))
    return rows


def clean_like_day08(rows):
    """Day08 4교시의 정제: 완전 중복 제거 · 종별 공백 제거 · 의사 수 숫자화 · 의원급 100명 이상은 값 비움 · 수도권 열."""
    out, seen = [], set()
    for r in rows:
        key = tuple(str(v) for v in r.values())
        if key in seen:
            continue
        seen.add(key)
        r = dict(r)
        r["종별코드명"] = r["종별코드명"].strip()
        doc = str(r["총의사수"]).replace("명", "")
        if doc != "" and r["종별코드명"] in SMALL and int(doc) >= 100:
            doc = ""                                    # 입력 실수로 보고 값만 비움(행은 남김) → SQL에서는 NULL
        r["총의사수"] = doc
        r["수도권"] = str(r["시도코드명"] in ("서울", "인천", "경기"))
        out.append(r)
    return out


def make_population(districts, rng):
    """다듬은 인구표: 시군구 229행 + 지난달(2026-10) 행이 지워지지 않고 남은 3곳 = 232행."""
    month = "2026-11"
    old = set(rng.sample(range(len(districts)), 3))
    rng.sample([i for i in range(len(districts)) if i not in old], 4)   # Day08과 난수 순서를 맞추기 위한 자리
    rows = []
    for short, full, code, n, typ, zip0 in SIDO:
        for i, d in enumerate(districts):
            if d["sido"] != short:
                continue
            if i in old:
                rows.append({"시도": short, "시군구명": d["sgg"], "인구": d["pop"] + rng.randint(40, 400), "기준월": "2026-10"})
            rows.append({"시도": short, "시군구명": d["sgg"], "인구": d["pop"], "기준월": month})
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")   # 줄바꿈을 \n 하나로 고정
        w.writeheader()
        w.writerows(rows)
    return hashlib.sha256(path.read_bytes()).hexdigest()[:12]


def main():
    rng = random.Random(SEED)
    districts = make_districts(rng)
    hosp = clean_like_day08(plant_like_day08(make_hospitals(districts, rng), rng))
    pop = make_population(districts, rng)
    kinds = [{"종별코드": c, "종별명": k, "구분": KIND_GROUP[k]} for k, c in KIND_CODE.items() if k != "보건지소"]   # 옛 판: 보건지소(72) 없음
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    h1, h2, h3 = write_csv(HOSP, hosp), write_csv(POP, pop), write_csv(KIND, kinds)
    NOTE.write_text("합성 대체본 — 실제 통계 아님 (Day09 수업용)\n"
                    "day09_hospitals_synth.csv  : 병의원 현황(Day08 정제본과 같은 열 구조·같은 내용)\n"
                    "day09_population_synth.csv : 시군구 인구표(지난달 행 3개가 남아 있음)\n"
                    "day09_kind_codes.csv       : 종별 코드표(옛 판 — 보건지소 코드 72 없음)\n"
                    "시도 이름 17개만 실제 이름이고 시군구·기관·인구는 모두 가짜입니다. 실제 지역 통계로 인용하지 마세요.\n"
                    "다시 만들기: uv run python days/day09/tools/make_sql_data.py (시드 20261209)\n", encoding="utf-8", newline="\n")
    print("합성 대체본 — 실제 통계 아님")
    print(f"만든 파일: {HOSP} · {len(hosp):,}행 · 지문 {h1}")
    print(f"만든 파일: {POP} · {len(pop):,}행 · 지문 {h2}")
    print(f"만든 파일: {KIND} · {len(kinds):,}행 · 지문 {h3}")


if __name__ == "__main__":
    main()
