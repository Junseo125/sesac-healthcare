# ============================================================
# 목적: data/raw/chs/2025 폴더의 엑셀 파일을 모두 찾아
#       파일 → 시트 → 열 구조·결측·숫자 범위를 한 번에 파악한다.
#       (내용을 모르는 상태에서 첫 탐색용. 값을 바꾸거나 저장하지 않음)
# ============================================================
from pathlib import Path
import pandas as pd

DIR = Path(r"C:\develop\sesac-healthcare\data\raw\chs\2025")
files = sorted([*DIR.rglob("*.xlsx"), *DIR.rglob("*.xls")])
print(f"엑셀 파일 {len(files)}개")
for f in files:
    print(f"  {f.relative_to(DIR)}  ({f.stat().st_size/1024:.0f} KB)")

for f in files:
    print("\n" + "=" * 70 + f"\n파일: {f.name}")
    sheets = pd.read_excel(f, sheet_name=None, header=None)      # 머리글 위치를 모르므로 header=None
    for name, raw in sheets.items():
        print(f"\n[시트] {name}  크기 {raw.shape}")
        print(raw.head(8).to_string(max_colwidth=18))            # 머리글이 몇 번째 줄인지 눈으로 확인

        # 숫자 비율이 처음 절반을 넘는 줄 바로 위를 머리글로 추정
        num_ratio = raw.apply(lambda r: pd.to_numeric(r, errors="coerce").notna().mean(), axis=1)
        data_start = next((i for i, v in num_ratio.items() if v > 0.5), None)
        if data_start is None or data_start == 0:
            print("  → 숫자 행을 찾지 못함: 위 미리보기로 구조 확인 필요")
            continue
        hdr = data_start - 1
        df = pd.read_excel(f, sheet_name=name, header=hdr)
        print(f"  → 머리글 추정: {hdr}번째 줄, 데이터 {len(df)}행 × {df.shape[1]}열")

        summary = pd.DataFrame({
            "자료형": df.dtypes.astype(str),
            "결측": df.isna().sum(),
            "고유값": df.nunique(),
            "예시": df.apply(lambda c: c.dropna().iloc[0] if c.notna().any() else None),
        })
        print(summary.to_string(max_colwidth=20))
        num = df.select_dtypes("number")
        if not num.empty:
            print("\n  숫자 열 요약:")
            print(num.describe().T[["count", "mean", "min", "max"]].round(2).to_string())

        