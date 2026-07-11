"""技術面評分（25 分）：均線多頭 7、RSI 6、KD 6、MACD 6。"""
from __future__ import annotations

from ..indicators import kd, macd, rsi, sma
from . import clamp, dim_result, item


def score(bars: list[dict]) -> dict:
    """bars：升冪日K [{open,high,low,close,volume}]。資料不足時各項給中性分。"""
    closes = [b["close"] for b in bars if b.get("close") is not None]
    highs = [b.get("high") or b["close"] for b in bars if b.get("close") is not None]
    lows = [b.get("low") or b["close"] for b in bars if b.get("close") is not None]
    items = []

    if len(closes) < 20:
        for name, mx in (("均線多頭排列", 7), ("RSI(14)", 6), ("KD(9,3,3)", 6), ("MACD", 6)):
            items.append(item(name, mx * 0.4, mx, "—", "K線資料不足"))
        return dim_result(items)

    # T1 均線多頭排列（7）
    ma5, ma20, ma60 = sma(closes, 5), sma(closes, 20), sma(closes, 60)
    c = closes[-1]
    pts, detail = 0.0, []
    if ma5[-1] is not None and c > ma5[-1]:
        pts += 1.75; detail.append("價>MA5")
    if ma20[-1] is not None and c > ma20[-1]:
        pts += 1.75; detail.append("價>MA20")
    if ma5[-1] is not None and ma20[-1] is not None and ma5[-1] > ma20[-1]:
        pts += 1.75; detail.append("MA5>MA20")
    if ma20[-1] is not None and ma60[-1] is not None and ma20[-1] > ma60[-1]:
        pts += 1.75; detail.append("MA20>MA60")
    items.append(item("均線多頭排列", pts, 7, "、".join(detail) or "空頭排列"))

    # T2 RSI(14)（6）
    r = rsi(closes, 14)[-1]
    if r is None:
        items.append(item("RSI(14)", 2.4, 6, "—", "資料不足"))
    else:
        if 50 <= r <= 70:
            s = 6.0
        elif 40 <= r < 50:
            s = 4.0
        elif 70 < r <= 80:
            s = 3.0
        elif 30 <= r < 40:
            s = 2.5
        elif r < 30:
            s = 2.0
        else:
            s = 1.0
        items.append(item("RSI(14)", s, 6, f"{r:.1f}"))

    # T3 KD(9,3,3)（6）
    ks, ds = kd(highs, lows, closes)
    k_now, d_now = ks[-1], ds[-1]
    if k_now is None or d_now is None:
        items.append(item("KD(9,3,3)", 2.4, 6, "—", "資料不足"))
    else:
        s = 4.0 if k_now > d_now else 1.5
        golden = any(
            ks[i] is not None and ds[i] is not None and ks[i - 1] is not None
            and ds[i - 1] is not None and ks[i - 1] <= ds[i - 1] and ks[i] > ds[i]
            for i in range(max(1, len(ks) - 3), len(ks))
        )
        note = []
        if golden:
            s += 2.0; note.append("黃金交叉")
        if k_now > 85:
            s -= 1.0; note.append("高檔")
        if k_now < 15:
            s += 0.5; note.append("低檔轉折潛力")
        s = clamp(s, 0, 6)
        items.append(item("KD(9,3,3)", s, 6, f"K={k_now:.1f} D={d_now:.1f}",
                          "、".join(note)))

    # T4 MACD（6）
    dif, sig, hist = macd(closes)
    h_now = hist[-1]
    if h_now is None:
        items.append(item("MACD", 2.4, 6, "—", "資料不足"))
    else:
        s = 3.0 if h_now > 0 else 0.5
        note = ["柱體翻紅" if h_now > 0 else "柱體翻綠"]
        if len(hist) >= 2 and hist[-2] is not None and h_now > hist[-2]:
            s += 2.0; note.append("動能增強")
        if dif[-1] is not None and dif[-1] > 0:
            s += 1.0; note.append("DIF>0")
        items.append(item("MACD", clamp(s, 0, 6), 6, f"柱={h_now:+.2f}", "、".join(note)))

    return dim_result(items)
