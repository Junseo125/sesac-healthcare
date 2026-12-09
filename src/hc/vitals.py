"""hc.vitals — 활력징후(혈압·BMI·공복혈당) 계산·분류 함수 (Day07, 서울헬스데이터랩 수업용)

기준(2026-12-04 확인)
  혈압    : 2022 고혈압 진료지침 분류(질병관리청 국가건강정보포털 게시 표), 두 값 중 높은 단계
  BMI     : 대한비만학회 기준(18.5 · 23 · 25 · 30 · 35), 소수 첫째 자리로 반올림한 값으로 분류
  공복혈당 : 대한당뇨병학회 기준(100–125 공복혈당장애, 126 이상 당뇨병 범위)
허용 범위는 docs/vitals_dictionary.csv 와 같은 '입력 실수 검사용 수업 설정'이며 의학 기준이 아니다.
교육용 분류다. 1회 측정값으로 진단하지 않으며 의료진 판단을 대신하지 않는다.
"""

RANGES = {"height_cm": (120, 210), "weight_kg": (25, 250), "sbp": (60, 260), "dbp": (30, 160), "fpg": (40, 600)}
BP_STAGES = ["정상혈압", "주의혈압", "고혈압 전단계", "고혈압 1기", "고혈압 2기"]


def _check(col, value):
    """value 가 숫자이고 허용 범위 안인지 확인한다. 아니면 ValueError 로 멈춘다(조용히 틀린 답을 내지 않기)."""
    lo, hi = RANGES[col]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{col} 은(는) 숫자여야 합니다: {value!r}")
    if not lo <= value <= hi:
        raise ValueError(f"{col} {value} 이(가) 허용 범위 {lo}~{hi} 밖입니다")


def classify_bp(sbp, dbp):
    """수축기·이완기(mmHg) → 혈압 단계."""
    _check("sbp", sbp)
    _check("dbp", dbp)
    if sbp <= dbp:
        raise ValueError(f"수축기({sbp})는 이완기({dbp})보다 커야 합니다")
    if sbp >= 160 or dbp >= 100:
        return "고혈압 2기"
    if sbp >= 140 or dbp >= 90:
        return "고혈압 1기"
    if sbp >= 130 or dbp >= 80:
        return "고혈압 전단계"
    if sbp >= 120:
        return "주의혈압"
    return "정상혈압"


def calc_bmi(weight_kg, height_cm):
    """체중(kg)·키(cm) → BMI(소수 첫째 자리)."""
    _check("weight_kg", weight_kg)
    _check("height_cm", height_cm)
    return round(weight_kg / (height_cm / 100) ** 2, 1)


def classify_bmi(bmi):
    """BMI → 대한비만학회 분류('미만'으로 끊는다: 23.0 은 비만 전단계)."""
    if bmi < 18.5:
        return "저체중"
    if bmi < 23:
        return "정상"
    if bmi < 25:
        return "비만 전단계"
    if bmi < 30:
        return "1단계 비만"
    if bmi < 35:
        return "2단계 비만"
    return "3단계 비만"


def classify_fpg(fpg):
    """공복혈당(mg/dL) → 정상 / 공복혈당장애 / 당뇨병 범위."""
    _check("fpg", fpg)
    if fpg < 100:
        return "정상"
    if fpg < 126:
        return "공복혈당장애"
    return "당뇨병 범위"
