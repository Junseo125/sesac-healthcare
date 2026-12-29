"""hc.survey — 가중치가 있는 조사 자료를 위한 작은 도구 (Day21, 서울헬스데이터랩 수업용)

단순 평균 = 응답자 한 명이 한 표.  가중 평균 = 응답자 한 명이 '그 사람이 대표하는 인구(가중치)'만큼의 표.
표본을 고르게 뽑지 않았으면(어떤 지역·연령을 더 뽑았거나 덜 참여했으면) 단순 평균은 모집단과 어긋난다.
여기서는 점추정(비율·평균)만 한다. 층·집락을 반영한 표준오차는 Day24 에서 통계 패키지로 계산한다.
"""
import pandas as pd


def _num(x):
    """숫자로 바꾼다(못 바꾸면 빈칸). 리스트·Series 모두 받는다."""
    return pd.to_numeric(pd.Series(x), errors="coerce").astype("float64")


def weighted_mean(values, weights):
    """가중 평균 = Σ(가중치 × 값) ÷ Σ가중치. 값이 빈 행은 분자·분모 모두에서 뺀다."""
    v, w = _num(values).reset_index(drop=True), _num(weights).reset_index(drop=True)
    ok = v.notna() & w.notna()
    return float((v[ok] * w[ok]).sum() / w[ok].sum())


def simple_rate(flag):
    """단순 비율(%) — flag 는 1(해당) · 0(해당 안 함) · 빈칸(판정 못 함, 분모에서 뺌)."""
    return float(100 * _num(flag).dropna().mean())


def weighted_rate(flag, weights):
    """가중 비율(%) — 판정 못 한 행(빈칸)은 분모에서도 뺀다."""
    return 100 * weighted_mean(flag, weights)


def compare(flag, weights, digits=1):
    """(단순 %, 가중 %, 판정한 사람 수)를 한 번에 돌려준다."""
    return (round(simple_rate(flag), digits), round(weighted_rate(flag, weights), digits),
            int(_num(flag).notna().sum()))


def design_summary(df, strata="strata", cluster="cluster", weight="wt"):
    """설계 변수 요약: 응답자 수 · 층 수 · 집락 수 · 가중치 합."""
    return {"응답자": len(df), "층": int(df[strata].nunique()), "집락": int(df[cluster].nunique()),
            "가중치 합": int(round(float(df[weight].sum())))}
