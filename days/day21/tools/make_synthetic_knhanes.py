"""make_synthetic_knhanes.py — 국민건강영양조사(KNHANES) 구조를 본뜬 합성 대체본 생성기 (Day21 3교시, 서울헬스데이터랩 수업용)

⚠️ 실제 원시자료가 아니다. 실제 통계도 아니다. 실제 사람 정보는 하나도 없다(번호 SYN-NNNN 은 가짜).
본뜬 설계(질병관리청 공개 문서에서 확인한 것만):
  · 해마다 192개 조사구 × 25가구 = 4,800가구, 1세 이상 가구원, 2단계 층화집락추출
  · 조사 부문 = 건강설문 · 검진 · 영양(이 대체본은 영양 제외)
  · 가중치 = 추출 확률 + 무응답 + 성·연령별 인구 보정
변수 이름·코드는 '이 대체본의 규칙'이다. 실제 이용지침서의 이름·코드와 다를 수 있다
→ 원시자료를 받으면 이용지침서와 대조한다(데이터 사전의 '실제 이름' 칸).
실행: uv run python days/day21/tools/make_synthetic_knhanes.py
결과: data/synthetic/knhanes/hn25_synth.csv     응답자 1명 = 1행(대체본 원시자료)
      data/synthetic/knhanes/hn25_codebook.csv  변수 목록(이용지침서의 변수 표를 본뜸)
      data/synthetic/knhanes/hn25_truth.csv     가상 모집단의 참값(수업용 정답표 — 실제 조사에는 없다)
시드 20261229 → 누가 언제 실행해도 글자 하나까지 같은 파일. 난수는 random.Random 만, 정규분포 대신 균등 난수 합을 쓴다
(운영체제마다 수학 함수 끝자리가 달라지는 일을 피하려고).
"""
import csv
import random
from pathlib import Path

SEED = 20261229                      # 수업 날짜(2026-12-29)
POP = 50_000_000                     # 가상 총인구(수업용 둥근 값 — 실제 인구 아님)
YEAR = 2025
OUT = Path("data/synthetic/knhanes")

# ── 층(strata) = 가상 권역 6 × 지역 유형 2(1 동 · 2 읍면) = 12층 ─────────────────
REGION_SHARE = [0.50, 0.11, 0.10, 0.10, 0.15, 0.04]     # 가상 권역 1~6 인구 비율
DONG_SHARE = [0.92, 0.75, 0.70, 0.78, 0.85, 0.70]       # 권역 안 '동' 인구 비율
CLUSTERS = {1: [50, 12, 10, 12, 22, 4],                 # 동 조사구 수(권역 1~6)
            2: [12, 14, 15, 13, 14, 14]}                # 읍면 조사구 수 → 합 192, 읍면을 일부러 더 뽑음
HH_PER_CLUSTER = 25
HH_SIZE = {1: [0.22, 0.28, 0.25, 0.25], 2: [0.30, 0.38, 0.17, 0.15]}   # 가구원 1~4명 확률

# ── 연령군 7개와 지역 유형별 인구 구성 ─────────────────────────────────────
AGE_GROUPS = [(1, 9), (10, 18), (19, 29), (30, 39), (40, 49), (50, 64), (65, 80)]
AGE_SHARE = {1: [0.08, 0.09, 0.15, 0.14, 0.16, 0.23, 0.15],
             2: [0.06, 0.07, 0.09, 0.09, 0.12, 0.27, 0.30]}
RESPONSE = [0.80, 0.78, 0.62, 0.68, 0.75, 0.84, 0.90]    # 참여 확률 — 20·30대가 덜 참여한다
EXAM = [0.85, 0.88, 0.80, 0.82, 0.85, 0.88, 0.86]        # 참여자 중 검진까지 받을 확률

# ── 성인(19세 이상) 지표의 참 확률: [남, 여] × 성인 연령군 5개, 읍면 배수 ─────────────
P = {"smk": ([0.27, 0.31, 0.33, 0.27, 0.15], [0.07, 0.08, 0.06, 0.04, 0.02], 1.10),
     "former": ([0.08, 0.15, 0.22, 0.30, 0.40], [0.02, 0.03, 0.03, 0.02, 0.02], 1.00),
     "aer": ([0.62, 0.58, 0.52, 0.48, 0.42], [0.55, 0.46, 0.45, 0.47, 0.40], 0.90),
     "obe": ([0.45, 0.55, 0.50, 0.45, 0.38], [0.20, 0.25, 0.28, 0.32, 0.38], 1.05),
     "htn": ([0.06, 0.12, 0.22, 0.38, 0.62], [0.03, 0.05, 0.12, 0.30, 0.60], 1.05),
     "dm": ([0.02, 0.05, 0.10, 0.18, 0.30], [0.01, 0.03, 0.06, 0.13, 0.26], 1.05),
     "hdrink": ([0.20, 0.22, 0.20, 0.15, 0.06], [0.08, 0.06, 0.04, 0.02, 0.01], 1.00)}
TRUTH_LABEL = {"smk": "현재흡연율", "aer": "유산소 신체활동 실천율", "obe": "비만 유병률",
               "htn": "고혈압 유병률", "dm": "당뇨병 유병률", "hdrink": "고위험음주율"}

COLS = ["id", "hh_id", "year", "strata", "cluster", "wt",
        "dm_sex", "dm_age", "dm_region", "dm_town", "dm_edu", "dm_incq", "part_hs", "part_ex",
        "bh_smk_life", "bh_smk_now", "bh_cig_day", "bh_ecig", "bh_alc_freq", "bh_alc_amt",
        "bh_pa_mod", "bh_pa_vig", "bh_walk", "bh_sleep", "bh_stress",
        "ex_ht", "ex_wt", "ex_bmi", "ex_waist", "ex_sbp", "ex_dbp", "ex_glu", "ex_hba1c",
        "ex_tchol", "ex_tg", "ex_hdl",
        "dx_htn", "dx_htn_med", "dx_dm", "dx_dm_med", "dx_dm_ins", "dx_dl", "dx_dep"]

YN = "1=예;2=아니오"
SP1 = "8=비해당;9=모름/무응답"
CODEBOOK = [  # 변수, 설명, 영역, 형, 단위, 코드, 특수코드, 조사 대상
    ("id", "개인 번호(가짜)", "설계", "글자", "", "SYN-NNNN", "", "전체"),
    ("hh_id", "가구 번호", "설계", "정수", "", "조사구×100+가구", "", "전체"),
    ("year", "조사 연도", "설계", "정수", "", "2025", "", "전체"),
    ("strata", "층(가상 권역×지역 유형)", "설계", "정수", "", "11~62", "", "전체"),
    ("cluster", "집락(조사구) 번호", "설계", "정수", "", "1~192", "", "전체"),
    ("wt", "가중치(응답자 1명이 대표하는 인구)", "설계", "실수", "명", "", "", "전체"),
    ("dm_sex", "성별", "인구사회", "범주", "", "1=남;2=여", "", "전체"),
    ("dm_age", "만 나이", "인구사회", "정수", "세", "1~80(80=80세 이상)", "", "전체"),
    ("dm_region", "가상 권역", "인구사회", "범주", "", "1~6", "", "전체"),
    ("dm_town", "지역 유형", "인구사회", "범주", "", "1=동;2=읍면", "", "전체"),
    ("dm_edu", "교육 수준", "인구사회", "범주", "", "1=초졸 이하;2=중졸;3=고졸;4=대졸 이상", SP1, "19세 이상"),
    ("dm_incq", "가구소득 5분위", "인구사회", "범주", "", "1=하~5=상", "9=모름/무응답", "전체"),
    ("part_hs", "건강설문 참여", "참여", "범주", "", YN, "", "전체"),
    ("part_ex", "검진 참여", "참여", "범주", "", YN, "", "전체"),
    ("bh_smk_life", "평생 담배 5갑(100개비) 이상", "건강행태", "범주", "", YN, SP1, "19세 이상"),
    ("bh_smk_now", "현재 흡연", "건강행태", "범주", "", "1=매일;2=가끔;3=과거 피움", SP1, "19세 이상 중 평생 100개비 이상"),
    ("bh_cig_day", "하루 평균 흡연량", "건강행태", "정수", "개비", "1~40", "888=비해당;999=모름/무응답", "현재 흡연자"),
    ("bh_ecig", "액상형 전자담배 현재 사용", "건강행태", "범주", "", YN, SP1, "19세 이상"),
    ("bh_alc_freq", "최근 1년 음주 빈도", "건강행태", "범주", "",
     "1=안 마심;2=월1회 미만;3=월1회;4=월2~4회;5=주2~3회;6=주4회 이상", SP1, "19세 이상"),
    ("bh_alc_amt", "1회 평균 음주량", "건강행태", "범주", "잔",
     "1=1~2잔;2=3~4잔;3=5~6잔;4=7~9잔;5=10잔 이상", SP1, "19세 이상 음주자"),
    ("bh_pa_mod", "일주일 중강도 신체활동", "건강행태", "정수", "분", "0~1200", "8888=비해당;9999=모름/무응답", "19세 이상"),
    ("bh_pa_vig", "일주일 고강도 신체활동", "건강행태", "정수", "분", "0~1200", "8888=비해당;9999=모름/무응답", "19세 이상"),
    ("bh_walk", "일주일 걷기 일수", "건강행태", "정수", "일", "0~7", SP1, "19세 이상"),
    ("bh_sleep", "하루 평균 수면", "건강행태", "정수", "시간", "4~11", "88=비해당;99=모름/무응답", "19세 이상"),
    ("bh_stress", "스트레스 인지", "건강행태", "범주", "", "1=대단히 많이;2=많이;3=조금;4=거의 없음", SP1, "19세 이상"),
    ("ex_ht", "키", "검진", "실수", "cm", "", "빈칸=측정 안 함", "검진 참여자"),
    ("ex_wt", "몸무게", "검진", "실수", "kg", "", "빈칸=측정 안 함", "검진 참여자"),
    ("ex_bmi", "체질량지수", "검진", "실수", "kg/m2", "", "빈칸=측정 안 함", "검진 참여자"),
    ("ex_waist", "허리둘레", "검진", "실수", "cm", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_sbp", "수축기 혈압", "검진", "정수", "mmHg", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_dbp", "이완기 혈압", "검진", "정수", "mmHg", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_glu", "공복혈당", "검진", "정수", "mg/dL", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_hba1c", "당화혈색소", "검진", "실수", "%", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_tchol", "총콜레스테롤", "검진", "정수", "mg/dL", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_tg", "중성지방", "검진", "정수", "mg/dL", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("ex_hdl", "HDL 콜레스테롤", "검진", "정수", "mg/dL", "", "빈칸=측정 안 함", "검진 참여자 10세 이상"),
    ("dx_htn", "고혈압 의사진단", "질환", "범주", "", YN, SP1, "19세 이상"),
    ("dx_htn_med", "고혈압 약 복용", "질환", "범주", "", "1=매일;2=가끔;3=안 먹음", SP1, "고혈압 진단자"),
    ("dx_dm", "당뇨병 의사진단", "질환", "범주", "", YN, SP1, "19세 이상"),
    ("dx_dm_med", "혈당강하제 복용", "질환", "범주", "", YN, SP1, "당뇨병 진단자"),
    ("dx_dm_ins", "인슐린 주사", "질환", "범주", "", YN, SP1, "당뇨병 진단자"),
    ("dx_dl", "이상지질혈증 의사진단", "질환", "범주", "", YN, SP1, "19세 이상"),
    ("dx_dep", "우울증 의사진단", "질환", "범주", "", YN, SP1, "19세 이상"),
]


def norm(r, mu, sd):
    """정규분포 흉내: 균등 난수 12개의 합 − 6 (덧셈·곱셈만 → 어느 PC에서나 같은 값)."""
    return mu + sd * (sum(r.random() for _ in range(12)) - 6.0)


def clamp(x, lo, hi):
    return max(lo, min(hi, x))


def pick(r, probs):
    """확률 목록에서 번호(0부터) 하나 고르기."""
    u, acc = r.random(), 0.0
    for i, p in enumerate(probs):
        acc += p
        if u < acc:
            return i
    return len(probs) - 1


def p_of(key, sex, ag, town):
    men, women, mult = P[key]
    base = (men if sex == 1 else women)[ag - 2]
    return min(0.95, base * (mult if town == 2 else 1.0))


def make_person(r, town, region, ag, sex, age):
    """한 사람의 응답·검진 값을 만든다(성인 문항은 19세 미만이면 비해당)."""
    v = {"dm_sex": sex, "dm_age": age, "dm_region": region, "dm_town": town}
    adult = age >= 19
    v["part_hs"] = 1 if r.random() < 0.97 else 2
    v["part_ex"] = 1 if r.random() < EXAM[ag] else 2
    v["dm_incq"] = 9 if r.random() < 0.02 else 1 + pick(r, [0.2] * 5)
    hs = v["part_hs"] == 1
    lat = {}
    for k in ["smk", "former", "aer", "obe", "htn", "dm", "hdrink"]:
        lat[k] = adult and r.random() < p_of(k, sex, ag, town)
    lat["former"] = lat["former"] and not lat["smk"]

    def ans(x, miss=0.01, na=8, dk=9):
        """설문 답 하나 — 설문 안 함=빈칸, 대상 아님=비해당 코드, 가끔 모름/무응답 코드."""
        if not hs:
            return ""
        if x is None:
            return na
        return dk if r.random() < miss else x

    if adult:
        v["dm_edu"] = ans(1 + pick(r, [0.08, 0.07, 0.35, 0.50] if age < 50 else [0.30, 0.20, 0.32, 0.18]))
        life = ans(1 if (lat["smk"] or lat["former"]) else 2)
        v["bh_smk_life"] = life
        if life == 1:
            now = ans(3 if lat["former"] else (1 if r.random() < 0.85 else 2))
        elif life == 2:
            now = 8
        else:
            now = 9 if hs else ""
        v["bh_smk_now"] = now
        if now in (1, 2):
            n = int(round(clamp(norm(r, 13, 6), 1, 40))) if now == 1 else 1 + int(r.random() * 5)
            v["bh_cig_day"] = ans(n, 0.02, 888, 999)
        else:
            v["bh_cig_day"] = "" if not hs else 888
        pe = (0.10 if age < 30 else 0.08 if age < 40 else 0.03) * (1 if sex == 1 else 0.4)
        v["bh_ecig"] = ans(1 if r.random() < pe else 2)
        if lat["hdrink"]:
            freq, amt = 5 + int(r.random() * 2), (4 + int(r.random() * 2)) if sex == 1 else (3 + int(r.random() * 3))
        else:
            freq = 1 + pick(r, [0.30, 0.20, 0.15, 0.20, 0.15])
            amt = 1 + pick(r, [0.55, 0.45]) if freq >= 5 else 1 + pick(r, [0.35, 0.30, 0.20, 0.10, 0.05])
        v["bh_alc_freq"] = ans(freq)
        v["bh_alc_amt"] = ans(None) if freq == 1 else ans(amt)
        if lat["aer"]:
            mod, vig = 150 + int(r.random() * 450), int(r.random() * 3) * 30
        else:
            mod = int(r.random() * 14) * 10
            vig = int(r.random() * ((149 - mod) // 2 // 10 + 1)) * 10 if r.random() < 0.3 else 0
        v["bh_pa_mod"] = ans(mod, 0.01, 8888, 9999)
        v["bh_pa_vig"] = ans(vig, 0.01, 8888, 9999)
        v["bh_walk"] = ans(int(r.random() * 8))
        v["bh_sleep"] = ans(int(round(clamp(norm(r, 7, 1.1), 4, 11))), 0.01, 88, 99)
        v["bh_stress"] = ans(1 + pick(r, [0.05, 0.22, 0.55, 0.18]))
        htn_dx = lat["htn"] and r.random() < 0.70
        v["dx_htn"] = ans(1 if htn_dx else 2)
        v["dx_htn_med"] = ans(1 if r.random() < 0.90 else 3) if v["dx_htn"] == 1 else ans(None)
        dm_dx = lat["dm"] and r.random() < 0.70
        v["dx_dm"] = ans(1 if dm_dx else 2)
        if v["dx_dm"] == 1:
            v["dx_dm_med"] = ans(1 if r.random() < 0.85 else 2)
            v["dx_dm_ins"] = ans(1 if r.random() < 0.10 else 2)
        else:
            v["dx_dm_med"], v["dx_dm_ins"] = ans(None), ans(None)
        v["dx_dl"] = ans(1 if r.random() < 0.05 + 0.004 * (age - 19) else 2)
        v["dx_dep"] = ans(1 if r.random() < 0.04 else 2)
    else:
        for c in ["dm_edu", "bh_smk_life", "bh_smk_now", "bh_ecig", "bh_alc_freq", "bh_alc_amt", "bh_walk",
                  "bh_stress", "dx_htn", "dx_htn_med", "dx_dm", "dx_dm_med", "dx_dm_ins", "dx_dl", "dx_dep"]:
            v[c] = 8 if hs else ""
        v["bh_cig_day"] = 888 if hs else ""
        v["bh_pa_mod"] = v["bh_pa_vig"] = 8888 if hs else ""
        v["bh_sleep"] = 88 if hs else ""
    # 검진 — 참여자만. 혈압·혈액은 10세 이상
    ex = {c: "" for c in COLS if c.startswith("ex_")}
    if v["part_ex"] == 1:
        if adult:
            ht = norm(r, 172 if sex == 1 else 159, 6) - 0.06 * max(0, age - 40)
            bmi = 25 + r.random() * 10 if lat["obe"] else 17.5 + r.random() * 7.4
        else:
            ht = 75 + 6.8 * age + norm(r, 0, 4) if age < 16 else norm(r, 170 if sex == 1 else 159, 6)
            bmi = 15 + 0.4 * age + norm(r, 0, 1.5)
        ht = round(ht, 1)
        bmi = round(bmi, 1)
        ex["ex_ht"], ex["ex_wt"], ex["ex_bmi"] = ht, round(bmi * (ht / 100) ** 2, 1), bmi
        if age >= 10:
            ex["ex_waist"] = round(bmi * 3.4 + norm(r, 0, 3), 1)
            treated = adult and v.get("dx_htn_med") == 1
            if lat["htn"] and not treated:
                sbp = 140 + int(r.random() * 45)
            elif lat["htn"]:
                sbp = int(clamp(norm(r, 128, 10), 100, 175))
            else:
                sbp = int(clamp(norm(r, 114 + 0.3 * max(0, age - 20), 9), 90, 139))
            dbp = int(clamp(0.55 * sbp + 8 + norm(r, 0, 5), 50, 120))
            if not lat["htn"]:
                dbp = min(dbp, 89)
            ex["ex_sbp"], ex["ex_dbp"] = sbp, dbp
            if r.random() < 0.95:                                     # 5%는 채혈 안 함
                dm_treat = adult and v.get("dx_dm_med") == 1
                if lat["dm"] and not dm_treat:
                    glu, a1c = 126 + int(r.random() * 120), 6.5 + r.random() * 3
                elif lat["dm"]:
                    glu, a1c = int(clamp(norm(r, 125, 15), 95, 180)), 5.8 + r.random() * 1.5
                else:
                    glu, a1c = int(clamp(norm(r, 92 + 0.2 * max(0, age - 20), 7), 70, 125)), 4.8 + r.random() * 1.6
                ex["ex_glu"], ex["ex_hba1c"] = glu, round(a1c, 1)
                ex["ex_tchol"] = int(clamp(norm(r, 175 + 0.6 * max(0, age - 20), 30), 110, 330))
                ex["ex_tg"] = int(clamp(norm(r, 110 + (30 if sex == 1 else 0), 50), 35, 600))
                ex["ex_hdl"] = int(clamp(norm(r, 48 if sex == 1 else 56, 10), 25, 100))
    v.update(ex)
    return v


def main():
    r = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    rows, cluster_no = [], 0
    selected = {}                                   # 층별 뽑힌 가구원 수(응답 여부와 상관없이)
    for town in (1, 2):
        for region in range(1, 7):
            h = region * 10 + town
            for _ in range(CLUSTERS[town][region - 1]):
                cluster_no += 1
                for j in range(1, HH_PER_CLUSTER + 1):
                    for _m in range(1 + pick(r, HH_SIZE[town])):
                        ag = pick(r, AGE_SHARE[town])
                        lo, hi = AGE_GROUPS[ag]
                        age = lo + int(r.random() * (hi - lo + 1))
                        sex = 2 if r.random() < (0.56 if ag == 6 else 0.49) else 1
                        selected[(h, town, ag)] = selected.get((h, town, ag), 0) + 1
                        if r.random() >= RESPONSE[ag]:
                            continue                       # 참여하지 않음 → 파일에 없음
                        p = make_person(r, town, region, ag, sex, age)
                        p.update({"hh_id": cluster_no * 100 + j, "year": YEAR, "strata": h,
                                  "cluster": cluster_no, "_ag": ag, "_h": h})
                        rows.append(p)
    # ── 가중치 ① 추출: 층 인구 ÷ 층에서 뽑힌 사람 수 ────────────────────────────
    pop_h = {}
    for region in range(1, 7):
        for town in (1, 2):
            share = DONG_SHARE[region - 1] if town == 1 else 1 - DONG_SHARE[region - 1]
            pop_h[region * 10 + town] = POP * REGION_SHARE[region - 1] * share
    sel_h = {}
    for (h, _t, _a), n in selected.items():
        sel_h[h] = sel_h.get(h, 0) + n
    for p in rows:
        p["_w"] = pop_h[p["_h"]] / sel_h[p["_h"]]
    # ② 무응답 보정: (층 × 연령군) 안에서 '뽑힌 사람 몫'을 응답자에게 나눠 준다
    resp = {}
    for p in rows:
        k = (p["_h"], p["_ag"])
        resp[k] = resp.get(k, 0) + 1
    for p in rows:
        k = (p["_h"], p["_ag"])
        p["_w"] *= selected[(p["_h"], p["dm_town"], p["_ag"])] / resp[k]
    # ③ 인구 보정: 성 × 연령군 합계를 가상 인구표에 맞춘다
    pop_town = {t: sum(pop_h[h] for h in pop_h if h % 10 == t) for t in (1, 2)}
    target = {}
    for t in (1, 2):
        for ag in range(7):
            f = 0.56 if ag == 6 else 0.49
            for sex, s in ((1, 1 - f), (2, f)):
                target[(sex, ag)] = target.get((sex, ag), 0) + pop_town[t] * AGE_SHARE[t][ag] * s
    got = {}
    for p in rows:
        k = (p["dm_sex"], p["_ag"])
        got[k] = got.get(k, 0) + p["_w"]
    for i, p in enumerate(rows, start=1):
        p["wt"] = f"{p['_w'] * target[(p['dm_sex'], p['_ag'])] / got[(p['dm_sex'], p['_ag'])]:.4f}"
        p["id"] = f"SYN-{i:04d}"
    # ── 파일 쓰기(줄바꿈 \n 고정 → Windows·Mac 같은 지문) ─────────────────────
    with open(OUT / "hn25_synth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(COLS)
        for p in rows:
            w.writerow([p[c] for c in COLS])
    with open(OUT / "hn25_codebook.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["var", "label", "domain", "type", "unit", "codes", "special", "target"])
        w.writerows(CODEBOOK)
    # ── 참값: 가상 모집단(성 × 연령군 × 지역 유형)의 확률을 인구로 가중 평균 ───────────
    with open(OUT / "hn25_truth.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["indicator", "key", "truth_pct", "note"])
        for key, label in TRUTH_LABEL.items():
            num = den = 0.0
            for t in (1, 2):
                for ag in range(2, 7):
                    fem = 0.56 if ag == 6 else 0.49
                    for sex, s in ((1, 1 - fem), (2, fem)):
                        n = pop_town[t] * AGE_SHARE[t][ag] * s
                        num += n * p_of(key, sex, ag, t)
                        den += n
            w.writerow([label, key, f"{100 * num / den:.1f}", "19세 이상 · 가상 모집단 참값(수업용)"])
    n_ex = sum(1 for p in rows if p["part_ex"] == 1)
    print(f"대체본 원시자료: {len(rows)}명 · 변수 {len(COLS)}개 · 층 {len(pop_h)} · 조사구 {cluster_no} · 검진 참여 {n_ex}명")
    print(f"가중치 합: {sum(float(p['wt']) for p in rows):,.0f} (가상 총인구 {POP:,})")


if __name__ == "__main__":
    main()
