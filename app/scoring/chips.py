"""籌碼面評分（25 分）：外資 9、投信 8、自營商 4、融資×價格 4。"""
from __future__ import annotations

from typing import Optional

from . import clamp, dim_result, item


def _flow_score(net: Optional[float], vol5: Optional[float],
                base: float, span: float, threshold: float) -> tuple[Optional[float], str]:
    """r = 淨買賣超 / 5日總成交量；score = base + r/threshold*span，界限 0..(base+span)*? """
    if net is None or not vol5:
        return None, "—"
    r = net / vol5
    s = clamp(base + (r / threshold) * span, 0, base + span)
    return s, f"{net / 1000:+,.0f} 張（{r * 100:+.2f}%）"


def score(insti: Optional[dict], vol5_shares: Optional[float],
          margin_chg: Optional[float], price_chg5: Optional[float]) -> dict:
    """
    insti: {foreign, trust, dealer} 近5日買賣超股數合計；vol5_shares: 近5日總成交股數。
    margin_chg: 融資餘額增減（張/仟股，正=增）；price_chg5: 近5日漲跌幅%。
    """
    insti = insti or {}
    items = []

    # C1 外資（9）
    s, v = _flow_score(insti.get("foreign"), vol5_shares, 4.5, 4.5, 0.03)
    items.append(item("外資買賣超(5日)", 3.0 if s is None else s, 9, v,
                      "資料不足" if s is None else ""))

    # C2 投信（8）
    s, v = _flow_score(insti.get("trust"), vol5_shares, 4.0, 4.0, 0.01)
    items.append(item("投信買賣超(5日)", 2.5 if s is None else s, 8, v,
                      "資料不足" if s is None else ""))

    # C3 自營商（4）
    s, v = _flow_score(insti.get("dealer"), vol5_shares, 2.0, 2.0, 0.01)
    items.append(item("自營商買賣超(5日)", 1.5 if s is None else s, 4, v,
                      "資料不足" if s is None else ""))

    # C4 融資增減 × 價格方向（4）
    if margin_chg is None or price_chg5 is None:
        items.append(item("融資變化", 2.0, 4, "—", "資料不足"))
    else:
        up = price_chg5 >= 0
        if margin_chg <= 0 and up:
            s, note = 4.0, "資減價漲（籌碼安定）"
        elif margin_chg <= 0 and not up:
            s, note = 2.5, "資減價跌"
        elif margin_chg > 0 and up:
            s, note = 2.0, "資增價漲"
        else:
            s, note = 1.0, "資增價跌（浮額增加）"
        items.append(item("融資變化", s, 4, f"{margin_chg:+,.0f}", note))

    return dim_result(items)
