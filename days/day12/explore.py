"""5교시 탐색: 같은 질문을 pandas로 — 명령·SQL과 숫자가 같은가?"""
import sys

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
D = "data/interim/hira/2026Q3"
h = pd.read_csv(f"{D}/hospitals.csv", dtype=str, keep_default_na=False)
print("① 크기:", h.shape)
print("② 종별 상위 3:", h["종별코드명"].value_counts().head(3).to_dict())
print("③ 서울:", int((h["시도코드명"] == "서울").sum()))
print("④ 이름에 쉼표:", int(h["요양기관명"].str.contains(",").sum()))
print("⑤ 시도코드 360000의 이름:", h.loc[h["시도코드"] == "360000", "시도코드명"].value_counts().to_dict())
print("⑦ 개설일자 예:", h["개설일자"].head(3).tolist(), "· 우편번호 예:", h["우편번호"].head(3).tolist())