"""技術指標單元測試。"""
from app.indicators import (annualized_volatility, ema, kd, macd, pct_return,
                            rsi, sma)


def test_sma_basic():
    vals = [1, 2, 3, 4, 5]
    out = sma(vals, 3)
    assert out[0] is None and out[1] is None
    assert out[2] == 2.0 and out[3] == 3.0 and out[4] == 4.0


def test_ema_converges_to_constant():
    out = ema([10.0] * 50, 12)
    assert abs(out[-1] - 10.0) < 1e-9


def test_rsi_all_up_is_100():
    closes = [float(i) for i in range(1, 40)]
    r = rsi(closes, 14)
    assert r[-1] == 100.0


def test_rsi_all_down_near_0():
    closes = [float(i) for i in range(40, 1, -1)]
    r = rsi(closes, 14)
    assert r[-1] is not None and r[-1] < 1.0


def test_rsi_bounds():
    import random
    rng = random.Random(1)
    closes = [100.0]
    for _ in range(100):
        closes.append(max(1, closes[-1] * (1 + rng.uniform(-0.03, 0.03))))
    for v in rsi(closes, 14):
        if v is not None:
            assert 0 <= v <= 100


def test_kd_bounds_and_uptrend_high_k():
    closes = [100 + i for i in range(40)]
    highs = [c + 1 for c in closes]
    lows = [c - 1 for c in closes]
    ks, ds = kd(highs, lows, closes)
    assert ks[-1] is not None and 0 <= ks[-1] <= 100
    assert ks[-1] > 70  # 持續上漲 K 值應在高檔
    assert ds[-1] is not None and 0 <= ds[-1] <= 100


def test_macd_positive_in_uptrend():
    closes = [100 * (1.01 ** i) for i in range(80)]
    dif, sig, hist = macd(closes)
    assert dif[-1] is not None and dif[-1] > 0
    assert hist[-1] is not None


def test_macd_negative_in_downtrend():
    closes = [100 * (0.99 ** i) for i in range(80)]
    dif, _, _ = macd(closes)
    assert dif[-1] < 0


def test_volatility_zero_for_constant():
    v = annualized_volatility([50.0] * 40, 20)
    assert v is not None and v < 1e-9


def test_pct_return():
    closes = [100.0] * 20 + [110.0]
    assert abs(pct_return(closes, 5) - 10.0) < 1e-9
    assert pct_return([1.0, 2.0], 5) is None
