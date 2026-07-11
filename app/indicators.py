"""技術指標計算：MA / RSI / KD / MACD / 波動率。純 Python，無第三方相依。"""
from __future__ import annotations

import math
from typing import Optional


def sma(values: list[float], period: int) -> list[Optional[float]]:
    out: list[Optional[float]] = [None] * len(values)
    s = 0.0
    for i, v in enumerate(values):
        s += v
        if i >= period:
            s -= values[i - period]
        if i >= period - 1:
            out[i] = s / period
    return out


def ema(values: list[float], period: int) -> list[Optional[float]]:
    out: list[Optional[float]] = [None] * len(values)
    if len(values) < period:
        return out
    k = 2 / (period + 1)
    prev = sum(values[:period]) / period
    out[period - 1] = prev
    for i in range(period, len(values)):
        prev = values[i] * k + prev * (1 - k)
        out[i] = prev
    return out


def rsi(closes: list[float], period: int = 14) -> list[Optional[float]]:
    """Wilder's RSI。"""
    n = len(closes)
    out: list[Optional[float]] = [None] * n
    if n <= period:
        return out
    gains, losses = 0.0, 0.0
    for i in range(1, period + 1):
        chg = closes[i] - closes[i - 1]
        gains += max(chg, 0)
        losses += max(-chg, 0)
    avg_g, avg_l = gains / period, losses / period
    out[period] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    for i in range(period + 1, n):
        chg = closes[i] - closes[i - 1]
        avg_g = (avg_g * (period - 1) + max(chg, 0)) / period
        avg_l = (avg_l * (period - 1) + max(-chg, 0)) / period
        out[i] = 100.0 if avg_l == 0 else 100 - 100 / (1 + avg_g / avg_l)
    return out


def kd(highs: list[float], lows: list[float], closes: list[float],
       period: int = 9) -> tuple[list[Optional[float]], list[Optional[float]]]:
    """KD(9,3,3)：RSV → K(3日平滑) → D(3日平滑)，初始值 50。"""
    n = len(closes)
    ks: list[Optional[float]] = [None] * n
    ds: list[Optional[float]] = [None] * n
    k_prev, d_prev = 50.0, 50.0
    for i in range(n):
        if i < period - 1:
            continue
        hh = max(highs[i - period + 1: i + 1])
        ll = min(lows[i - period + 1: i + 1])
        rsv = 50.0 if hh == ll else (closes[i] - ll) / (hh - ll) * 100
        k_prev = k_prev * 2 / 3 + rsv / 3
        d_prev = d_prev * 2 / 3 + k_prev / 3
        ks[i], ds[i] = k_prev, d_prev
    return ks, ds


def macd(closes: list[float], fast: int = 12, slow: int = 26, signal: int = 9
         ) -> tuple[list[Optional[float]], list[Optional[float]], list[Optional[float]]]:
    """回傳 (DIF, MACD訊號線, 柱狀體)。"""
    n = len(closes)
    e_fast, e_slow = ema(closes, fast), ema(closes, slow)
    dif: list[Optional[float]] = [None] * n
    for i in range(n):
        if e_fast[i] is not None and e_slow[i] is not None:
            dif[i] = e_fast[i] - e_slow[i]
    valid = [(i, v) for i, v in enumerate(dif) if v is not None]
    sig: list[Optional[float]] = [None] * n
    hist: list[Optional[float]] = [None] * n
    if len(valid) >= signal:
        vs = [v for _, v in valid]
        sig_vals = ema(vs, signal)
        for j, (i, _) in enumerate(valid):
            if sig_vals[j] is not None:
                sig[i] = sig_vals[j]
                hist[i] = dif[i] - sig_vals[j]
    return dif, sig, hist


def annualized_volatility(closes: list[float], window: int = 20) -> Optional[float]:
    """近 window 日日報酬標準差年化（%）。"""
    if len(closes) < window + 1:
        return None
    rets = []
    for i in range(len(closes) - window, len(closes)):
        if closes[i - 1]:
            rets.append(closes[i] / closes[i - 1] - 1)
    if len(rets) < 2:
        return None
    mean = sum(rets) / len(rets)
    var = sum((r - mean) ** 2 for r in rets) / (len(rets) - 1)
    return math.sqrt(var) * math.sqrt(252) * 100


def pct_return(closes: list[float], days: int) -> Optional[float]:
    """近 days 日報酬率（%）。"""
    if len(closes) < days + 1 or not closes[-days - 1]:
        return None
    return (closes[-1] / closes[-days - 1] - 1) * 100
