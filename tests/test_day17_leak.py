"""누수 테스트 — cutoff 뒤의 '미래' 값을 바꿔도 예측이 한 글자도 바뀌지 않아야 한다."""
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]                 # tests/ 의 한 칸 위 = 과정 폴더
sys.path.insert(0, str(ROOT / "scripts"))                   # scripts/ 의 파일을 import 할 수 있게
import day17_forecast as f                                  # noqa: E402  (경로를 넣은 뒤 import)

RAW = ROOT / "data" / "raw" / "kdca" / "20261222" / "ili_10seasons.csv"


def test_future_does_not_change_forecast():
    s = f.load_series(RAW)
    cutoff = pd.Timestamp("2025-11-02")                    # 과거 한 시점(2025년 45주)
    before = f.forecast(s, cutoff)
    future = s.copy()
    future[future.index > cutoff] = future[future.index > cutoff] * 10   # 미래를 10배로 망가뜨림
    after = f.forecast(future, cutoff)
    pd.testing.assert_frame_equal(before, after)           # 한 칸이라도 다르면 실패