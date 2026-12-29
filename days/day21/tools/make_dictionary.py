"""make_dictionary.py — 고른 변수 30개의 데이터 사전(Markdown) 생성기 (Day21 6교시, 수업용)

읽는 것: data/synthetic/knhanes/hn25_codebook.csv · hn25_synth.csv(대체본) · docs/knhanes/vars_selected.csv
쓰는 것: docs/data_dictionary/knhanes_vars.md
값 요약은 특수코드(8·9 계열)와 빈칸을 뺀 뒤 가중치(wt)로 계산한다. 시각을 적지 않으므로 같은 입력이면 같은 파일(지문)이 나온다.
'실제 이름' 칸은 비워 둔다 → 실제 원시자료를 받으면 이용지침서에서 찾아 채운다(대체본 이름과 다를 수 있음).
"""
import csv
import hashlib
from pathlib import Path

import pandas as pd

from hc.survey import weighted_mean

D = Path("data/synthetic/knhanes")
OUT = Path("docs/data_dictionary/knhanes_vars.md")


def special_codes(text):
    """'8=비해당;9=모름/무응답' → {8: '비해당', 9: '모름/무응답'} (숫자 코드만)."""
    out = {}
    for part in text.split(";"):
        k, _, v = part.partition("=")
        if k.isdigit():
            out[int(k)] = v
    return out


def summary(s, w, kind):
    """특수코드·빈칸을 뺀 값의 요약(가중)."""
    ok = s.notna()
    if not ok.any():
        return "-"
    if kind in ("정수", "실수"):
        return f"가중 평균 {weighted_mean(s[ok], w[ok]):.1f} · 범위 {round(s[ok].min(), 1):g}~{round(s[ok].max(), 1):g}"
    shares = []
    for code in sorted(s[ok].unique())[:6]:
        shares.append(f"{code:g}={100 * weighted_mean((s[ok] == code).astype(float), w[ok]):.1f}%")
    return "가중 " + " · ".join(shares)


def main():
    cb = pd.read_csv(D / "hn25_codebook.csv", keep_default_na=False).set_index("var")
    df = pd.read_csv(D / "hn25_synth.csv")
    sel = pd.read_csv("docs/knhanes/vars_selected.csv", keep_default_na=False)
    raw_fp = hashlib.sha256((D / "hn25_synth.csv").read_bytes()).hexdigest()[:12]
    lines = ["# 데이터 사전 — 국민건강영양조사 대체본 분석 변수 30개 (Day21)", "",
             f"> ⚠️ 대체본(합성) 기준 — 실제 원시자료·실제 통계 아님. 원자료 지문 `{raw_fp}` · {len(df)}명 · 변수 목록 {len(cb)}개 중 {len(sel)}개.",
             "> 값 요약은 특수코드·빈칸을 뺀 뒤 가중치(wt)로 계산. '실제 이름' 칸은 이용지침서를 보고 채운다.", "",
             "| # | 변수 | 뜻 | 영역 | 형·단위 | 조사 대상 | 코드 | 특수코드(칸 수) | 빈칸 | 값 요약 | 쓰임 | 실제 이름 | 주의 |",
             "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
    warn = 0
    for i, r in enumerate(sel.itertuples(index=False), start=1):
        c = cb.loc[r.var]
        s = df[r.var]
        sp = special_codes(c["special"])
        sp_txt = " · ".join(f"{k}={v}({int((s == k).sum())})" for k, v in sp.items()) or "-"
        clean = s.mask(s.isin(list(sp))) if sp else s
        if c["domain"] == "설계" and r.var != "wt":
            value = f"값 {s.nunique()}종류"            # 번호·층·집락은 평균이 뜻이 없다
        else:
            value = summary(clean, df["wt"], c["type"])
        unit = c["type"] + (f"·{c['unit']}" if c["unit"] else "")
        caution = r.caution or "-"
        if "확인" in caution:
            warn += 1
            caution = "⚠️ " + caution
        lines.append(f"| {i} | `{r.var}` | {c['label']} | {c['domain']} | {unit} | {c['target']} | {c['codes'] or '-'} "
                     f"| {sp_txt} | {int(s.isna().sum())} | {value} | {r.use} | (이용지침서) | {caution} |")
    lines += ["", f"변수 {len(sel)}개 · ⚠️ 확인할 일 {warn}개 · 만든 도구: days/day21/tools/make_dictionary.py"]
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"데이터 사전: {OUT} · 변수 {len(sel)}개 · ⚠️ {warn}개")


if __name__ == "__main__":
    main()
