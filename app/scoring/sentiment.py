"""心理面評分（25 分）：量能 7、短線動能 6、波動穩定 6、相對大盤 6。"""
from __future__ import annotations

from typing import Optional

from ..indicators import annualized_volatility, pct_return, sma
from . import clamp, dim_result, item


def score(bars: list[dict], index_closes: Optional[list[float]]) -> dict:
    closes = [b["close"] for b in bars if b.get("close") is not None]
    vols = [b.get("volume") or 0 for b in bars if b.get("close") is not None]
    items = []

    # P1 量能結構（7）
    ma20v = sma(vols, 20)[-1] if len(vols) >= 20 else None
    if not ma20v or not vols or not vols[-1]:
        items.append(item("量能結構", 3.5, 7, "—", "資料不足"))
    else:
        vr = vols[-1] / ma20v
        if vr > 4:
            s, note = 2.0, "爆量（追價過熱）"
        elif vr < 0.4:
            s, note = 2.0, "量能窒息"
        else:
            s, note = clamp(7 - abs(vr - 1.4) * 2.5, 1, 7), ""
        items.append(item("量能結構", s, 7, f"量比 {vr:.2f}", note))

    # P2 短線動能（6）：近5日漲跌幅
    ret5 = pct_return(closes, 5)
    if ret5 is None:
        items.append(item("短線動能", 3.0, 6, "—", "資料不足"))
    elif ret5 > 12:
        items.append(item("短線動能", 3.5, 6, f"{ret5:+.2f}%", "短線過熱"))
    else:
        items.append(item("短線動能", clamp(3 + ret5 * 0.5, 0, 6), 6, f"{ret5:+.2f}%"))

    # P3 波動穩定度（6）：20日年化波動率
    vol = annualized_volatility(closes, 20)
    if vol is None:
        items.append(item("波動穩定度", 3.0, 6, "—", "資料不足"))
    else:
        s = clamp(6 - (vol - 20) * (5 / 60), 1, 6)
        items.append(item("波動穩定度", s, 6, f"年化 {vol:.1f}%"))

    # P4 相對大盤強弱（6）：20日報酬差
    ret20 = pct_return(closes, 20)
    idx20 = pct_return(index_closes, 20) if index_closes else None
    if ret20 is None or idx20 is None:
        items.append(item("相對大盤強弱", 3.0, 6, "—", "資料不足"))
    else:
        rs = ret20 - idx20
        items.append(item("相對大盤強弱", clamp(3 + rs * 0.3, 0, 6), 6, f"RS {rs:+.2f}%"))

    return dim_result(items)
