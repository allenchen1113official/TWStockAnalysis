"""測試共用 fixture：合成K線資料產生器。"""
import math
import random

import pytest


def make_bars(n=80, start=100.0, trend=0.002, vol=0.01, seed=42):
    """產生合成日K資料（可控趨勢/波動）。"""
    rng = random.Random(seed)
    bars, price = [], start
    for i in range(n):
        drift = price * trend
        noise = price * vol * rng.uniform(-1, 1)
        close = max(1.0, price + drift + noise)
        high = max(price, close) * (1 + vol / 2)
        low = min(price, close) * (1 - vol / 2)
        bars.append({
            "date": f"2026-{(i // 22) + 3:02d}-{(i % 22) + 1:02d}",
            "open": round(price, 2), "high": round(high, 2),
            "low": round(low, 2), "close": round(close, 2),
            "volume": 1_000_000 + int(rng.uniform(-2e5, 2e5)),
        })
        price = close
    return bars


@pytest.fixture
def up_bars():
    return make_bars(trend=0.006, vol=0.008)


@pytest.fixture
def down_bars():
    return make_bars(trend=-0.006, vol=0.008)


@pytest.fixture
def flat_bars():
    return make_bars(trend=0.0, vol=0.005)
