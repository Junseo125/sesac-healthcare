"""make_knhanes_files.py — 국민건강영양조사(KNHANES) 원시자료 '파일 꾸러미'를 본뜬 합성 대체본 (Day22 1교시, 서울헬스데이터랩 수업용)

⚠️ 실제 원시자료가 아니다. 실제 통계도 아니다. 실제 사람 정보는 하나도 없다(번호 SYN-NNNN 은 가짜).
본뜬 것(공개 문서에서 확인한 것만):
  · 원시자료는 SAS·SPSS 파일로 제공된다(질병관리청 보도참고자료 2025-12-31) · 해마다 1세 이상 약 1만 명(이 대체본은 연 약 1,500명 축소판)
  · 복합표본 설계 = 층 · 집락 · 가중치(Day21 대체본과 같은 이름 strata · cluster · wt)
  · 응답 코드 관행 — 8 = 비해당(질문 대상 아님) · 9 = 모름/무응답, 숫자형은 88·99·888·999  ※ 이 대체본의 코드표
변수 이름(strata·cluster·wt·dm_·bh_·ex_·dx_ 등)은 '이 대체본의 이름'이다(Day21 과 같은 규칙). 실제 이름은 이용지침서로 확인한다.
일부러 심어 둔 것(강사용 정답표 참고): 확장자와 실제 형식이 다른 파일 1개 · 2023 중복 행 6개 · 2024 변수 이름 대문자 · 2023부터 새 문항 1개
실행: uv run python days/day22/tools/make_knhanes_files.py
결과: data/synthetic/knhanes/hn22_syn.sas7bdat · hn23_syn.sav · hn24_syn.sas7bdat (연 약 1,500명 축소판)
시드 20261230 → 누가 언제 실행해도 내용이 같다(파일 머리에 '만든 시각'이 들어가므로 파일 지문 대신 '내용 지문'을 본다).
"""
import hashlib
import random
from pathlib import Path

import pandas as pd
import pyreadstat

SEED = 20261230                    # 수업 날짜(2026-12-30)
POP = 50_000_000                   # 가상 총인구(1세 이상, 수업용 둥근 값 — 실제 인구 아님)
OUT = Path("data/synthetic/knhanes")
YEARS = [2022, 2023, 2024]
STRATA, PSU_PER = 12, 8            # 층 12개 × 층마다 집락 8개 = 집락 96개(실제 조사보다 작은 축소판)

YN = {1: "예", 2: "아니오", 8: "비해당", 9: "모름/무응답"}
CNT = {888: "비해당", 999: "모름/무응답"}
# (이름, 라벨, 값 라벨) — 값 라벨은 SPSS 파일에만 들어간다(SAS 파일은 변수 라벨만)
VARS = [
    ("id", "개인 번호(가짜)", None),
    ("year", "조사 연도", None),
    ("strata", "층(분산추정용)", None),
    ("cluster", "집락(조사구)", None),
    ("wt", "가중치(응답자 1명이 대표하는 인구)", None),
    ("dm_sex", "성별", {1: "남", 2: "여"}),
    ("dm_age", "만 나이", None),
    ("dm_edu", "교육 수준", {1: "초졸 이하", 2: "중졸", 3: "고졸", 4: "대졸 이상", 8: "비해당", 9: "모름/무응답"}),
    ("dm_incq", "가구소득 5분위", {1: "하", 2: "중하", 3: "중", 4: "중상", 5: "상", 9: "모름/무응답"}),
    ("part_ex", "검진조사 참여", {1: "참여", 2: "미참여"}),
    ("bh_smk_life", "평생 담배 5갑(100개비) 이상 흡연", YN),
    ("bh_smk_now", "현재 흡연", {1: "매일 피움", 2: "가끔 피움", 3: "과거에 피웠으나 끊음", 8: "비해당", 9: "모름/무응답"}),
    ("bh_cig_day", "하루 평균 흡연량(개비)", CNT),
    ("bh_ecig", "액상형 전자담배 현재 사용", YN),
    ("bh_alc_freq", "1년간 음주 빈도", {1: "월 1회 미만", 2: "월 1회 정도", 3: "월 2~4회", 4: "주 2~3회", 5: "주 4회 이상", 8: "비해당", 9: "모름/무응답"}),
    ("bh_walk_days", "1주일 걷기 일수", {88: "비해당", 99: "모름/무응답"}),
    ("bh_sleep_wd", "주중 하루 평균 수면 시간", {88: "비해당", 99: "모름/무응답"}),
    ("bh_stress", "스트레스 인지 정도", {1: "대단히 많이", 2: "많이", 3: "조금", 4: "거의 안 느낌", 8: "비해당", 9: "모름/무응답"}),
    ("hs_self", "주관적 건강 인지", {1: "매우 좋음", 2: "좋음", 3: "보통", 4: "나쁨", 5: "매우 나쁨", 9: "모름/무응답"}),
    ("hs_unmet", "1년간 필요한 의료서비스 미충족", YN),
    ("hs_flu", "1년간 인플루엔자 예방접종", YN),
    ("ex_ht", "신장(cm)", None),
    ("ex_wt", "체중(kg)", None),
    ("ex_waist", "허리둘레(cm)", None),
    ("ex_sbp1", "수축기 혈압 1차(mmHg)", None),
    ("ex_dbp1", "이완기 혈압 1차(mmHg)", None),
    ("ex_sbp2", "수축기 혈압 2차(mmHg)", None),
    ("ex_dbp2", "이완기 혈압 2차(mmHg)", None),
    ("ex_sbp", "최종 수축기 혈압(2·3차 평균 · mmHg)", None),
    ("ex_dbp", "최종 이완기 혈압(2·3차 평균 · mmHg)", None),
    ("ex_pulse", "맥박(회/분)", None),
    ("ex_glu", "공복혈당(mg/dL)", None),
    ("ex_hba1c", "당화혈색소(%)", None),
    ("ex_tchol", "총콜레스테롤(mg/dL)", None),
    ("dx_htn", "고혈압 의사진단", YN),
    ("dx_htn_med", "고혈압 약 복용", {1: "매일 복용", 2: "복용 안 함·가끔", 8: "비해당", 9: "모름/무응답"}),
    ("dx_dm", "당뇨병 의사진단", YN),
    ("dx_dl", "이상지질혈증 의사진단", YN),
    ("dx_str", "뇌졸중 의사진단", YN),
    ("dx_mi", "심근경색증 의사진단", YN),
    ("nt_bkfst", "1주일 아침식사 빈도", {1: "주 5~7회", 2: "주 3~4회", 3: "주 1~2회", 4: "거의 안 함", 8: "비해당", 9: "모름/무응답"}),
    ("nt_eatout", "하루 1회 이상 외식", YN),
]
NEW_IN_2023 = {"bh_ecig"}          # 2023 조사부터 생긴 문항(대체본 설정)
NUMERIC_FMT = {"wt": 2, "ex_ht": 1, "ex_wt": 1, "ex_waist": 1, "ex_hba1c": 1}


def bell(rng, center, spread):
    """정규분포 대신 균등 난수 4개 합(운영체제마다 끝자리가 달라지지 않게)."""
    return center + spread * (sum(rng.random() for _ in range(4)) - 2.0)


def pick(rng, items):
    """[(값, 확률), ...] 에서 하나."""
    r, acc = rng.random(), 0.0
    for v, p in items:
        acc += p
        if r < acc:
            return v
    return items[-1][0]


def person(rng, year, k, p, pid):
    sex = 1 if rng.random() < 0.49 else 2
    age = pick(rng, [((1, 9), 0.08), ((10, 18), 0.09), ((19, 29), 0.12), ((30, 39), 0.12),
                     ((40, 49), 0.15), ((50, 64), 0.24), ((65, 80), 0.20)])
    age = rng.randint(*age)
    adult = age >= 19
    r = {"id": f"SYN-{pid:04d}", "year": year, "strata": k, "cluster": p, "dm_sex": sex, "dm_age": age}
    r["dm_edu"] = (9 if rng.random() < 0.01 else pick(rng, [(1, 0.12), (2, 0.10), (3, 0.36), (4, 0.42)])) if adult else 8
    r["dm_incq"] = 9 if rng.random() < 0.02 else rng.randint(1, 5)
    r["part_ex"] = 1 if rng.random() < (0.80 if 19 <= age <= 39 else 0.86) else 2
    # 흡연 — 19세 미만은 비해당(8·888)
    if not adult:
        r["bh_smk_life"], r["bh_smk_now"], r["bh_cig_day"] = 8, 8, 888
    else:
        life_p = 0.62 if sex == 1 else 0.10
        r["bh_smk_life"] = 9 if rng.random() < 0.01 else (1 if rng.random() < life_p else 2)
        if r["bh_smk_life"] == 1:
            now_p = 0.50 if age < 50 else 0.35
            r["bh_smk_now"] = 9 if rng.random() < 0.015 else (pick(rng, [(1, 0.85), (2, 0.15)]) if rng.random() < now_p else 3)
        else:
            r["bh_smk_now"] = 8 if r["bh_smk_life"] == 2 else 9
        if r["bh_smk_now"] in (1, 2):
            r["bh_cig_day"] = 999 if rng.random() < 0.03 else max(1, min(40, round(bell(rng, 13, 12))))
        else:
            r["bh_cig_day"] = 888
    r["bh_ecig"] = (9 if rng.random() < 0.01 else (1 if rng.random() < (0.06 if sex == 1 else 0.02) else 2)) if adult else 8
    r["bh_alc_freq"] = (9 if rng.random() < 0.01 else rng.randint(1, 5)) if adult else 8
    r["bh_walk_days"] = (99 if rng.random() < 0.01 else rng.randint(0, 7)) if age >= 10 else 88
    r["bh_sleep_wd"] = (99 if rng.random() < 0.01 else max(3, min(11, round(bell(rng, 7, 2))))) if age >= 10 else 88
    r["bh_stress"] = (9 if rng.random() < 0.01 else pick(rng, [(1, 0.06), (2, 0.20), (3, 0.55), (4, 0.19)])) if adult else 8
    r["hs_self"] = 9 if rng.random() < 0.01 else pick(rng, [(1, 0.06), (2, 0.30), (3, 0.47), (4, 0.14), (5, 0.03)])
    r["hs_unmet"] = 9 if rng.random() < 0.01 else (1 if rng.random() < 0.06 else 2)
    r["hs_flu"] = 9 if rng.random() < 0.01 else (1 if rng.random() < (0.75 if age >= 65 or age < 13 else 0.30) else 2)
    # 의사진단 — 19세 미만은 비해당
    htn_p = 0.02 if age < 40 else (0.18 if age < 60 else 0.48)
    for v, base in (("dx_htn", htn_p), ("dx_dm", htn_p * 0.45), ("dx_dl", htn_p * 0.6), ("dx_str", htn_p * 0.06), ("dx_mi", htn_p * 0.05)):
        r[v] = (9 if rng.random() < 0.012 else (1 if rng.random() < base else 2)) if adult else 8
    if not adult or r["dx_htn"] == 2:
        r["dx_htn_med"] = 8
    elif r["dx_htn"] == 9:
        r["dx_htn_med"] = 9
    else:
        r["dx_htn_med"] = 9 if rng.random() < 0.02 else (1 if rng.random() < 0.86 else 2)
    r["nt_bkfst"] = 9 if rng.random() < 0.01 else pick(rng, [(1, 0.55), (2, 0.12), (3, 0.10), (4, 0.23)])
    r["nt_eatout"] = 9 if rng.random() < 0.01 else (1 if rng.random() < (0.45 if 19 <= age < 50 else 0.20) else 2)
    # 검진 — 미참여자는 빈칸(시스템 결측). 혈압은 10세 이상만, 참여자 중 2%는 측정 못 함
    ex = {k2: None for k2 in ("ex_ht", "ex_wt", "ex_waist", "ex_sbp1", "ex_dbp1", "ex_sbp2", "ex_dbp2",
                               "ex_sbp", "ex_dbp", "ex_pulse", "ex_glu", "ex_hba1c", "ex_tchol")}
    if r["part_ex"] == 1:
        ht = bell(rng, (172 if sex == 1 else 159) if adult else 85 + age * 4.5, 9)
        ex["ex_ht"] = round(ht, 1)
        bmi = bell(rng, 24.5 if sex == 1 else 23.0, 5) if adult else bell(rng, 18, 4)
        ex["ex_wt"] = round(bmi * (ht / 100) ** 2, 1)
        ex["ex_waist"] = round(bell(rng, 85 if sex == 1 else 78, 12), 1) if age >= 6 else None
        if age >= 10 and rng.random() >= 0.02:
            s = bell(rng, 104 + 0.45 * age + (5 if sex == 1 else 0) + (12 if r["dx_htn"] == 1 else 0), 18)
            d = bell(rng, 0.55 * s + 8, 8)
            ex["ex_sbp1"], ex["ex_dbp1"] = round(s + 3), round(d + 1)
            ex["ex_sbp2"], ex["ex_dbp2"] = round(s + 1), round(d)
            ex["ex_sbp"], ex["ex_dbp"] = round(s), round(d)
            ex["ex_pulse"] = round(bell(rng, 72, 14))
        if adult:
            ex["ex_glu"] = round(bell(rng, 98 + (30 if r["dx_dm"] == 1 else 0), 18))
            ex["ex_hba1c"] = round(bell(rng, 5.5 + (1.3 if r["dx_dm"] == 1 else 0), 0.6), 1)
            ex["ex_tchol"] = round(bell(rng, 192, 50))
    r.update(ex)
    return r


def make_year(rng, year, pid0):
    rows, pid = [], pid0
    for k in range(1, STRATA + 1):
        for j in range(1, PSU_PER + 1):
            p = (k - 1) * PSU_PER + j
            for _ in range(rng.randint(11, 20)):
                pid += 1
                rows.append(person(rng, year, k, p, pid))
    # 가중치 — 층마다 추출률이 다르고(층 번호가 클수록 덜 뽑음), 20·30대는 무응답 보정으로 조금 크다 → 합이 가상 총인구
    raw = [(1.0 + 0.08 * r["strata"]) * (1.25 if 19 <= r["dm_age"] <= 39 else 1.0) for r in rows]
    scale = POP / sum(raw)
    for r, w in zip(rows, raw):
        r["wt"] = round(w * scale, 2)
    return rows, pid


def frame(rows, year):
    names = [v for v, _, _ in VARS if not (v in NEW_IN_2023 and year < 2023)]
    df = pd.DataFrame(rows)[names]
    for c in names:
        if c != "id":
            df[c] = pd.to_numeric(df[c], errors="coerce").astype("float64")
    return df


def content_fp(df):
    """내용 지문 — 값만 같은 형식의 글자(CSV)로 바꿔 SHA-256 앞 12자(파일 머리의 '만든 시각'은 빠진다)."""
    txt = df.to_csv(index=False, lineterminator="\n", float_format="%.2f")
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()[:12]


def read_back(path):
    """방금 쓴 파일을 실제 형식에 맞는 함수로 다시 읽는다(앞 4바이트 $FL2 = SPSS)."""
    with open(path, "rb") as f:
        head = f.read(4)
    reader = pyreadstat.read_sav if head == b"$FL2" else pyreadstat.read_sas7bdat
    return reader(path)[0]


def main():
    rng = random.Random(SEED)
    OUT.mkdir(parents=True, exist_ok=True)
    pid, made = 0, []
    for year in YEARS:
        rows, pid = make_year(rng, year, pid)
        df = frame(rows, year)
        labels = {v: lab for v, lab, _ in VARS if v in df.columns}
        vlabels = {v: vl for v, _, vl in VARS if vl and v in df.columns}
        if year == 2022:     # 2022 = 진짜 SAS 형식(값 라벨 없음)
            path = OUT / "hn22_syn.sas7bdat"
            pyreadstat.write_sas7bdat(df, path, column_labels=labels, file_label="KNHANES 2022 synthetic")
        elif year == 2023:   # 2023 = SPSS 형식 + 같은 사람이 두 번 들어간 행 6개
            dup = df.iloc[[40, 41, 300, 301, 900, 1200]]
            df = pd.concat([df, dup], ignore_index=True)
            path = OUT / "hn23_syn.sav"
            pyreadstat.write_sav(df, path, column_labels=labels, variable_value_labels=vlabels,
                                 file_label="KNHANES 2023 synthetic")
        else:                # 2024 = SPSS 형식인데 확장자는 .sas7bdat · 앞부분 이름이 대문자(DM_age 처럼)
            ren = {c: c.split("_", 1)[0].upper() + "_" + c.split("_", 1)[1] for c in df.columns if "_" in c and c != "wt"}
            df = df.rename(columns=ren)
            path = OUT / "hn24_syn.sas7bdat"
            pyreadstat.write_sav(df, path, column_labels={ren.get(k, k): v for k, v in labels.items()},
                                 variable_value_labels={ren.get(k, k): v for k, v in vlabels.items()},
                                 file_label="KNHANES 2024 synthetic")
        made.append((path, df))
    (OUT / "README_day22_synthetic.txt").write_text(
        "이 폴더의 hn22_syn·hn23_syn·hn24_syn 파일은 Day22 수업용 합성 대체본이다.\n"
        "실제 국민건강영양조사 원시자료가 아니며 실제 사람 정보가 없다. 숫자는 실제 통계가 아니다.\n"
        "실제 원시자료는 질병관리청 국민건강영양조사 누리집에서 이용 신청 후 받는다(data/raw/knhanes/ 에 두고 Git 에 올리지 않는다).\n",
        encoding="utf-8")
    total = 0
    same = 0
    for path, df in made:
        back = read_back(path)
        total += len(back)
        same += content_fp(back) == content_fp(df)
        print(f"{path.as_posix()} — {len(back):,}행 × {back.shape[1]}열 · 내용 지문 {content_fp(back)}")
    print(f"합계 {total:,}행 · 대체본(합성) — 실제 원시자료 아님")
    print("생성 검증:", "통과" if same == 3 else "실패", f"(다시 읽어 같은 내용 {same}/3)")


if __name__ == "__main__":
    main()
