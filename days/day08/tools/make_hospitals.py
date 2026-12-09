"""make_hospitals.py — 전국 병의원 현황·구별 인구 합성(가짜) 자료 생성기 (Day08 1교시 D08-02B, 수업용)

실행: uv run python days/day08/tools/make_hospitals.py
결과: data/synthetic/day08_hospitals_synth_cp949.csv  (CP949 글자표 — 공공기관 CSV 흉내)
      data/synthetic/day08_population_synth.csv       (UTF-8)
같은 시드(20261209)라 누가 언제 실행해도 글자 하나까지 같은 파일이 나온다.
시도 이름만 실제이고, 시군구·기관 이름과 모든 숫자는 가상이다. 실제 통계가 아니다.

공공 원자료처럼 일부러 '지저분하게' 만든다(노트북 D08-06~24에서 찾아 고칠 문제들):
  - 코드 열(종별코드 "01", 우편번호 "0xxxx")은 앞자리 0 → 그냥 읽으면 숫자로 바뀌어 0이 사라진다
  - 총의사수: 빈칸 180칸 + "2명"처럼 단위가 붙은 4칸 → 열 전체가 글자(str)로 읽힌다
  - 총의사수 입력 실수: 의원인데 의사 2100 · 1800 · 1650명(3곳)
  - 종별코드명 앞뒤 공백 55칸("의원 ", " 치과의원") → 종별 11종이 13종으로 보인다
  - 완전히 같은 행 12개 → 30,012행(정제 후 30,000행)
  - 같은 구 이름이 다른 시도에도 있다(서울 한빛구 / 부산 한빛구)
인구표도 공공 통계처럼(노트북 D08-32~35):
  - 전국·시도 합계 행 18개가 섞여 250행 · 시도는 정식 이름("서울특별시") · 숫자에 쉼표("254,840")
  - 시군구명 앞뒤 공백 6칸 · 지난달(2026-10) 행 3개가 남아 키(시도+시군구)가 겹친다
"""
import csv
import hashlib
import random
from pathlib import Path

SEED = 20261209                                   # 수업 날짜를 시드로 → 반 전체 같은 난수
OUT_HOSP = Path("data/synthetic/day08_hospitals_synth_cp949.csv")
OUT_POP = Path("data/synthetic/day08_population_synth.csv")
N_UNIQUE = 30_000                                  # 중복을 빼면 정확히 3만 기관
N_FULL_DUP = 12                                    # 완전히 같은 행 수
N_BLANK_DOCS = 180                                 # 총의사수 빈칸
UNIT_DOCS = [2, 2, 1, 1]                           # '명'이 붙는 칸의 값(행 순서대로)
OUTLIER_DOCS = [2100, 1800, 1650]                  # 의원급 입력 실수
WS_TYPO = {"의원": ("의원 ", 40), "치과의원": (" 치과의원", 15)}   # 앞뒤 공백 표기(바뀐 이름, 칸 수) — 합계 55

# 시도별 가상 시군구 수(합계 229). 서울·부산에는 "한빛구"가 반드시 들어간다(이름 겹침 실습).
SIDO = {"서울": 25, "부산": 16, "대구": 9, "인천": 10, "광주": 5, "대전": 5, "울산": 5, "세종": 1,
        "경기": 31, "강원": 18, "충북": 11, "충남": 15, "전북": 14, "전남": 22, "경북": 22, "경남": 18, "제주": 2}
HANBIT_SIDO = ("서울", "부산")
METRO = ("서울", "부산", "대구", "인천", "광주", "대전", "울산")
FIRST = ["한빛", "누리", "가온", "새솔", "푸른", "해든", "다온", "온새", "미르", "별빛", "보람", "아름",
         "솔빛", "늘봄", "든솔", "참빛", "하늬", "윤슬", "물결", "꽃내", "라온", "도담", "여울", "마루",
         "비솔", "새봄", "은결", "한결", "초롱", "마음", "단비", "이슬", "가람", "나래", "고운", "새길",
         "시온", "아라", "온빛", "하람"]
HOSP_PREFIX = ["새하늘", "미소", "한사랑", "누리봄", "온누리", "맑은", "연세봄", "든솔", "참사랑", "바른",
               "튼튼", "우리", "늘푸른", "밝은", "새봄", "하나", "다솜", "참좋은"]
KINDS = ["의원", "치과의원", "한의원", "병원", "요양병원", "치과병원", "한방병원", "보건지소", "종합병원", "상급종합병원"]
KIND_W = [0.48, 0.25, 0.19, 0.02, 0.018, 0.003, 0.008, 0.04, 0.005, 0.0012]      # 종별 비율(의원이 가장 많게)
CAPITAL = ("서울", "인천", "경기")                  # 수도권: 기관이 더 많고(×1.4) 큰 병원 비율도 높게(의사가 더 몰리도록)
CAPITAL_BOOST = 1.4
GUN_HOSP = 0.08                                    # 군 지역의 병원급 비율 배수(병원급 0곳 시군구가 생기게)
KIND_CODE = {"상급종합병원": "01", "종합병원": "11", "병원": "21", "요양병원": "28",
             "의원": "31", "치과병원": "41", "치과의원": "51", "보건소": "71", "보건지소": "72",
             "한방병원": "92", "한의원": "93"}                       # 심평원식 종별코드(글자) — "01"의 앞자리 0 주의


def kind_weights(sido, sgg):
    """보건지소는 시·군(도 지역)에만 · 군은 병원급이 드물게 · 수도권은 종합·상급종합 비율을 높게."""
    w = list(KIND_W)
    if sgg.endswith("군"):
        for k in ("병원", "종합병원", "상급종합병원"):
            w[KINDS.index(k)] *= GUN_HOSP
    if sido in METRO:
        w[KINDS.index("보건지소")] = 0
    if sido in CAPITAL:
        w[-2], w[-1] = w[-2] * 1.3, w[-1] * 1.5
    return w


CLINIC_DEPT = ["", "내과", "소아청소년과", "정형외과", "이비인후과", "피부과", "가정의학과", "신경과", "외과"]
DOCS = {"의원": (1, 2), "치과의원": (1, 2), "한의원": (1, 2), "병원": (3, 12), "요양병원": (2, 8),
        "치과병원": (2, 8), "한방병원": (2, 6), "보건지소": (1, 1), "종합병원": (30, 120),
        "상급종합병원": (300, 910), "보건소": (1, 5)}
ZIP_PREFIX = {"서울": (1, 8), "경기": (10, 18), "인천": (21, 23), "강원": (24, 26), "충북": (27, 29),
              "세종": (30, 30), "충남": (31, 33), "대전": (34, 35), "경북": (36, 40), "대구": (41, 43),
              "울산": (44, 45), "부산": (46, 49), "경남": (50, 53), "전북": (54, 56), "전남": (57, 60),
              "광주": (61, 62), "제주": (63, 63)}                    # 우편번호 앞 두 자리 — 서울은 0으로 시작
SIDO_CODE = {"서울": "110000", "부산": "210000", "인천": "220000", "대구": "230000", "광주": "240000",
             "대전": "250000", "울산": "260000", "경기": "310000", "강원": "320000", "충북": "330000",
             "충남": "340000", "전북": "350000", "전남": "360000", "경북": "370000", "경남": "380000",
             "제주": "390000", "세종": "410000"}                     # 심평원식 시도코드(6자리 글자)


def make_regions(rng):
    """(시도, 시군구, 인구) 목록. 대도시는 '구', 도는 '시'와 '군'. 시도 안에서는 이름이 겹치지 않는다."""
    regions = []
    for sido, n in SIDO.items():
        others = [x for x in FIRST if x != "한빛"]
        names = ["한빛"] + rng.sample(others, n - 1) if sido in HANBIT_SIDO else rng.sample(others, n)
        for name in names:
            if sido == "세종":
                regions.append((sido, "세종시", int(rng.lognormvariate(12.8, 0.2))))
            elif sido in METRO:
                regions.append((sido, f"{name}구", max(int(rng.lognormvariate(12.4, 0.45)), 20000)))
            elif rng.random() < 0.5:
                regions.append((sido, f"{name}시", max(int(rng.lognormvariate(12.3, 0.7)), 20000)))
            else:
                regions.append((sido, f"{name}군", max(int(rng.lognormvariate(10.5, 0.5)), 8000)))
    return regions


def allocate(rng, regions, total):
    """시군구마다 기관 수를 정한다(인구 × 지역 편차). 합계가 정확히 total 이 되게 큰 나머지 순으로 1씩 더한다."""
    w = [pop * rng.uniform(8, 20) * (CAPITAL_BOOST if sido in CAPITAL else 1) for sido, _, pop in regions]
    raw = [x / sum(w) * total for x in w]
    n = [int(x) for x in raw]
    for i in sorted(range(len(raw)), key=lambda i: raw[i] - n[i], reverse=True)[: total - sum(n)]:
        n[i] += 1
    return n


def make_hospitals(rng, regions):
    """시군구마다 보건소 1곳 + 나머지 기관. 중복을 빼면 정확히 N_UNIQUE 행."""
    counts = allocate(rng, regions, N_UNIQUE - len(regions))
    ids = rng.sample(range(10000, 100000), N_UNIQUE)               # 요양기호 SYNH-xxxxx(겹치지 않게)
    rows, sgg_no = [], {}
    for (sido, sgg, _), n in zip(regions, counts):
        sgg_no[sido] = sgg_no.get(sido, 0) + 1
        sgg_code = f"{SIDO_CODE[sido][:2]}{sgg_no[sido]:04d}"         # 예: 서울 첫 구 → 110001
        for kind in ["보건소"] + rng.choices(KINDS, weights=kind_weights(sido, sgg), k=n):
            pre = rng.choice(HOSP_PREFIX)
            if kind == "보건소":
                name = f"{sgg}보건소"
            elif kind == "의원":
                name = f"{pre}{rng.choice(CLINIC_DEPT)}의원"
            elif kind == "상급종합병원":
                name = f"{pre}대학교병원"
            else:
                name = f"{pre}{kind}"
            rows.append({"요양기호": f"SYNH-{ids[len(rows)]}", "요양기관명": f"{name}(합성)",
                         "종별코드": KIND_CODE[kind], "종별코드명": kind,
                         "시도코드": SIDO_CODE[sido], "시도코드명": sido,
                         "시군구코드": sgg_code, "시군구코드명": sgg,
                         "우편번호": f"{rng.randint(*ZIP_PREFIX[sido]):02d}{rng.randint(0, 999):03d}",
                         "개설일자": f"{rng.randint(1985, 2026)}{rng.randint(1, 12):02d}{rng.randint(1, 28):02d}",
                         "총의사수": str(rng.randint(*DOCS[kind]))})
    return rows


def make_dirty(rng, rows):
    """공공 원자료에 흔한 문제를 정확한 개수로 심는다. 문제마다 서로 다른 행을 고른다."""
    used = set()

    def pick(cond, k):
        pool = [i for i, r in enumerate(rows) if i not in used and cond(r)]
        got = sorted(rng.sample(pool, k))
        used.update(got)
        return got

    for i in pick(lambda r: True, N_BLANK_DOCS):
        rows[i]["총의사수"] = ""                                      # 빈칸
    for i, v in zip(pick(lambda r: r["종별코드명"] == "의원", len(UNIT_DOCS)), UNIT_DOCS):
        rows[i]["총의사수"] = f"{v}명"                                # 숫자 칸에 단위까지 적음
    for i, v in zip(pick(lambda r: r["종별코드명"] == "의원", len(OUTLIER_DOCS)), OUTLIER_DOCS):
        rows[i]["총의사수"] = str(v)                                  # 의원인데 의사 수천 명 = 입력 실수
    for kind, (typo, k) in WS_TYPO.items():
        for i in pick(lambda r: r["종별코드명"] == kind, k):
            rows[i]["종별코드명"] = typo                              # 앞뒤 공백
    for src in pick(lambda r: True, N_FULL_DUP):                    # 문제없는 행만 복제 → 개수가 흔들리지 않게
        rows.insert(rng.randrange(len(rows)), dict(rows[src]))
    return rows


SIDO_FULL = {"서울": "서울특별시", "부산": "부산광역시", "인천": "인천광역시", "대구": "대구광역시", "광주": "광주광역시",
             "대전": "대전광역시", "울산": "울산광역시", "세종": "세종특별자치시", "경기": "경기도", "강원": "강원특별자치도",
             "충북": "충청북도", "충남": "충청남도", "전북": "전북특별자치도", "전남": "전라남도", "경북": "경상북도",
             "경남": "경상남도", "제주": "제주특별자치도"}            # 인구표는 정식 이름(병의원 현황은 짧은 이름) — 이 순서로 적는다
POP_TOTAL = 54_834_581                             # 전국 인구(합성) — 시군구 인구를 이 크기로 맞춘다
POP_MONTH, POP_OLD_MONTH = "2026-11", "2026-10"
N_OLD_MONTH = 3                                    # 지우지 않고 남은 지난달 행 수(키 중복 실습)
N_NAME_SPACE = 6                                   # 시군구명 앞뒤에 공백이 붙은 행 수


def make_population(rng, regions):
    """주민등록 인구 통계 흉내: 전국·시도 합계 행이 섞이고, 숫자에 쉼표, 지난달 행 3개가 남아 있는 인구표."""
    scale = POP_TOTAL / sum(p for _, _, p in regions)
    pops = [(s, g, round(p * scale)) for s, g, p in regions]
    fmt = lambda n: f"{n:,}"                                       # 254840 → "254,840"
    row = lambda sido, sgg, n, month: {"시도명": SIDO_FULL[sido] if sido else "전국", "시군구명": sgg,
                                       "총인구수": fmt(n), "세대수": fmt(round(n * rng.uniform(0.43, 0.48))), "기준월": month}
    space = set(rng.sample(range(len(pops)), N_NAME_SPACE))
    old = set(rng.sample([i for i, (s, g, _) in enumerate(pops) if s not in METRO and i not in space], N_OLD_MONTH))
    rows = [row(None, "", sum(n for _, _, n in pops), POP_MONTH)]
    for sido in SIDO_FULL:
        mine = [(i, g, n) for i, (s, g, n) in enumerate(pops) if s == sido]
        rows.append(row(sido, "", sum(n for _, _, n in mine), POP_MONTH))   # 시도 합계 행(시군구명 빈칸)
        for i, g, n in mine:
            name = f" {g}" if i in space and i % 2 else (f"{g} " if i in space else g)
            if i in old:
                rows.append(row(sido, name, round(n * rng.uniform(1.0005, 1.0015)), POP_OLD_MONTH))
            rows.append(row(sido, name, n, POP_MONTH))
    return rows


def write(path, rows, encoding):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding=encoding) as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")   # 줄바꿈 \n 고정
        w.writeheader()
        w.writerows(rows)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()[:12]
    print(f"만든 파일: {path} · {len(rows):,}행 · {encoding} · 지문 {digest}")


def main():
    rng = random.Random(SEED)
    regions = make_regions(rng)
    rows = make_dirty(random.Random(SEED + 2), make_hospitals(rng, regions))   # 지저분함은 따로 난수
    write(OUT_HOSP, rows, "cp949")
    write(OUT_POP, make_population(random.Random(SEED + 3), regions), "utf-8")


if __name__ == "__main__":
    main()
