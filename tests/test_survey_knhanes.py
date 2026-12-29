"""Day21 테스트 — 조사 도구(hc.survey)와 대체본·데이터 사전이 약속대로인가 (수업용)."""
import hashlib
import subprocess
import sys
from pathlib import Path

import pandas as pd
import pytest

from hc.survey import compare, weighted_mean

ROOT = Path(__file__).resolve().parents[1]
GEN = ROOT / "days" / "day21" / "tools" / "make_synthetic_knhanes.py"
DATA = ROOT / "data" / "synthetic" / "knhanes"


def test_새솔군_가중_평균은_참값():
    # 동 60명 중 12명 · 읍면 40명 중 16명, 가중치 150 · 25 → 단순 28.0 · 가중 22.0
    flag = [1] * 12 + [0] * 48 + [1] * 16 + [0] * 24
    wt = [150] * 60 + [25] * 40
    assert compare(flag, wt) == (28.0, 22.0, 100)


def test_빈칸은_분모에서_뺀다():
    assert weighted_mean([1, None, 0], [1, 100, 1]) == 0.5


@pytest.mark.parametrize("bad", [888, 999])
def test_특수코드를_남기면_평균이_망가진다(bad):
    assert weighted_mean([10, bad], [1, 1]) > 100


def test_같은_시드면_같은_대체본(tmp_path):
    subprocess.run([sys.executable, str(GEN)], cwd=tmp_path, check=True, capture_output=True)
    new = hashlib.sha256((tmp_path / "data/synthetic/knhanes/hn25_synth.csv").read_bytes()).hexdigest()
    old = hashlib.sha256((DATA / "hn25_synth.csv").read_bytes()).hexdigest()
    assert new == old


def test_설계_변수와_가중치_합():
    df = pd.read_csv(DATA / "hn25_synth.csv")
    assert df["strata"].nunique() == 12 and df["cluster"].nunique() == 192
    assert abs(df["wt"].sum() - 50_000_000) < 1
    assert df["id"].is_unique


def test_사전은_고른_변수를_빠짐없이():
    sel = pd.read_csv(ROOT / "docs/knhanes/vars_selected.csv")
    md = (ROOT / "docs/data_dictionary/knhanes_vars.md").read_text(encoding="utf-8")
    assert all(f"`{v}`" in md for v in sel["var"])
    assert len(sel) == 30
