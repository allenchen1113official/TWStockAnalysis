"""基本面評分（25 分）：殖利率 6、本益比 6、股價淨值比 5、月營收 YoY 8。"""
from __future__ import annotations

from typing import Optional

from . import clamp, dim_result, item


def score(pe: Optional[float], pb: Optional[float], dy: Optional[float],
          revenue_yoy: Optional[float]) -> dict:
    items = []

    # F1 現金殖利率（6）：每 1% 得 1 分
    if dy is None:
        items.append(item("現金殖利率", 2.0, 6, "—", "資料不足"))
    else:
        items.append(item("現金殖利率", clamp(dy, 0, 6), 6, f"{dy:.2f}%"))

    # F2 本益比（6）：PE<=8 滿分，8→30 線性遞減
    if pe is None:
        items.append(item("本益比", 2.0, 6, "—", "無本益比（可能虧損）"))
    elif pe <= 0:
        items.append(item("本益比", 0.5, 6, f"{pe:.2f}", "虧損"))
    elif pe <= 8:
        items.append(item("本益比", 6.0, 6, f"{pe:.2f}"))
    else:
        s = clamp(6 - (pe - 8) * (5.5 / 22), 0.5, 6)
        items.append(item("本益比", s, 6, f"{pe:.2f}"))

    # F3 股價淨值比（5）：PB<=0.8 滿分，0.8→4 線性遞減
    if pb is None:
        items.append(item("股價淨值比", 1.5, 5, "—", "資料不足"))
    elif pb <= 0.8:
        items.append(item("股價淨值比", 5.0, 5, f"{pb:.2f}"))
    else:
        s = clamp(5 - (pb - 0.8) * (4.5 / 3.2), 0.5, 5)
        items.append(item("股價淨值比", s, 5, f"{pb:.2f}"))

    # F4 月營收年增率（8）：-20% → 0 分，+40% → 8 分
    if revenue_yoy is None:
        items.append(item("月營收年增率", 3.0, 8, "—", "資料不足"))
    else:
        s = clamp((revenue_yoy + 20) / 60 * 8, 0, 8)
        items.append(item("月營收年增率", s, 8, f"{revenue_yoy:+.2f}%"))

    return dim_result(items)
