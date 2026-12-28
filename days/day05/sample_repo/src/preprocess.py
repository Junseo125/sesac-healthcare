# 전처리 (2026-11-19)
import pandas as pd
df = pd.read_csv("C:/Users/kim/Desktop/vitals_2026-11.csv")
df = df.dropna()
df = df[df["age"] < 100]
df.to_csv("C:/Users/kim/Desktop/vitals_clean.csv", index=False)
# TODO: 중복 제거, 흡연 값 통일 나중에
