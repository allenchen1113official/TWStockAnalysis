"""評分引擎：整合資料源，計算個股四面向評分與排行榜。"""
from __future__ import annotations

import asyncio
from typing import Optional

from .. import cache
from ..datasources import tpex, twse
from ..indicators import pct_return
from . import chips, fundamental, rating, sentiment, technical

_SEM = asyncio.Semaphore(5)


async def resolve_market(code: str) -> Optional[str]:
    t, o = await asyncio.gather(twse.fetch_daily_all(), tpex.fetch_daily_all())
    if code in t:
        return "twse"
    if code in o:
        return "tpex"
    return None


async def score_stock(code: str) -> Optional[dict]:
    """單一個股完整四面向評分。找不到個股回傳 None。"""
    market = await resolve_market(code)
    if market is None:
        return None
    ds = twse if market == "twse" else tpex

    daily_all, vals, insti_all, margin_all, rev_all, bars, idx = await asyncio.gather(
        ds.fetch_daily_all(),
        ds.fetch_valuations(),
        ds.fetch_insti_recent(5),
        ds.fetch_margin_recent(),
        ds.fetch_monthly_revenue(),
        ds.fetch_stock_history(code, 4),
        twse.fetch_index_history(),
    )

    quote = daily_all.get(code, {})
    val = vals.get(code, {})
    insti = insti_all.get(code)
    margin = (margin_all.get(code) or {}).get("margin_chg")
    rev_yoy = (rev_all.get(code) or {}).get("revenue_yoy")

    closes = [b["close"] for b in bars if b.get("close") is not None]
    vols = [b.get("volume") or 0 for b in bars]
    vol5 = sum(vols[-5:]) if len(vols) >= 5 else None
    price_chg5 = pct_return(closes, 5) if closes else None

    dims = {
        "fundamental": fundamental.score(val.get("pe"), val.get("pb"),
                                         val.get("yield"), rev_yoy),
        "technical": technical.score(bars),
        "chips": chips.score(insti, vol5, margin, price_chg5),
        "sentiment": sentiment.score(bars, idx),
    }
    total = round(sum(d["score"] for d in dims.values()), 1)
    return {
        "code": code,
        "name": quote.get("name", ""),
        "market": market,
        "close": quote.get("close"),
        "change": quote.get("change"),
        "total": total,
        "rating": rating(total),
        "dimensions": dims,
    }


# 市值排行固定額度：上市前 100 大、上櫃前 50 大
MCAP_TOP = {"twse": 100, "tpex": 50}


async def _mcap_universe(market: str) -> list[dict]:
    """依市值（已發行普通股數 × 收盤價）取上市前 100／上櫃前 50 檔。"""
    universe: list[dict] = []
    for mk, ds in (("twse", twse), ("tpex", tpex)):
        if market not in ("all", mk):
            continue
        daily, shares = await asyncio.gather(ds.fetch_daily_all(),
                                             ds.fetch_shares_outstanding())
        rows = []
        for s in daily.values():
            sh = (shares.get(s["code"]) or {}).get("shares")
            if sh and s.get("close") and len(s["code"]) == 4:
                rows.append({**s, "mcap": sh * s["close"]})
        rows.sort(key=lambda s: s["mcap"], reverse=True)
        universe += rows[:MCAP_TOP[mk]]
    return universe


async def rankings(market: str = "all", top: int = 30, by: str = "value") -> list[dict]:
    """排行榜：by=value 依成交值取前 top 檔活躍股；
    by=mcap 依市值取上市前 100／上櫃前 50 檔（忽略 top）。
    完整評分後依總分排序。"""
    key = f"rankings:{by}:{market}:{top}"
    hit = cache.get(key, 3600)
    if hit is not None:
        return hit

    if by == "mcap":
        universe = await _mcap_universe(market)
    else:
        pools = []
        if market in ("all", "twse"):
            pools.append(await twse.fetch_daily_all())
        if market in ("all", "tpex"):
            pools.append(await tpex.fetch_daily_all())
        stocks = [s for p in pools for s in p.values()
                  if s.get("value") and s.get("close") and len(s["code"]) == 4]
        stocks.sort(key=lambda s: s["value"], reverse=True)
        universe = stocks[:top]

    async def _one(s: dict) -> Optional[dict]:
        async with _SEM:
            try:
                return await score_stock(s["code"])
            except Exception:
                return None

    results = [r for r in await asyncio.gather(*(_one(s) for s in universe)) if r]
    mcap_by_code = {s["code"]: s.get("mcap") for s in universe}
    # 排行榜僅保留面向小計，減少傳輸量
    slim = [{
        "code": r["code"], "name": r["name"], "market": r["market"],
        "close": r["close"], "change": r["change"],
        "mcap": mcap_by_code.get(r["code"]),
        "total": r["total"], "rating": r["rating"],
        "fundamental": r["dimensions"]["fundamental"]["score"],
        "technical": r["dimensions"]["technical"]["score"],
        "chips": r["dimensions"]["chips"]["score"],
        "sentiment": r["dimensions"]["sentiment"]["score"],
    } for r in results]
    slim.sort(key=lambda x: x["total"], reverse=True)
    cache.put(key, slim)
    return slim


METHODOLOGY = {
    "total": 100,
    "dimensions": [
        {"key": "fundamental", "name": "基本面", "weight": 25, "items": [
            {"name": "現金殖利率", "max": 6, "rule": "每 1% 得 1 分，上限 6 分"},
            {"name": "本益比", "max": 6, "rule": "PE≤8 得 6 分；8→30 線性遞減至 0.5；虧損 0.5"},
            {"name": "股價淨值比", "max": 5, "rule": "PB≤0.8 得 5 分；0.8→4 線性遞減至 0.5"},
            {"name": "月營收年增率", "max": 8, "rule": "−20% 得 0 分 → +40% 得 8 分（線性）"},
        ]},
        {"key": "technical", "name": "技術面", "weight": 25, "items": [
            {"name": "均線多頭排列", "max": 7, "rule": "價>MA5、價>MA20、MA5>MA20、MA20>MA60 各 1.75 分"},
            {"name": "RSI(14)", "max": 6, "rule": "50–70 最佳 6 分；40–50 得 4；70–80 得 3；30–40 得 2.5；<30 得 2；>80 得 1"},
            {"name": "KD(9,3,3)", "max": 6, "rule": "K>D 基礎 4 分；近3日黃金交叉 +2；K>85 −1；K<15 +0.5"},
            {"name": "MACD(12,26,9)", "max": 6, "rule": "柱體>0 得 3；柱體走揚 +2；DIF>0 +1"},
        ]},
        {"key": "chips", "name": "籌碼面", "weight": 25, "items": [
            {"name": "外資買賣超(5日)", "max": 9, "rule": "r=買賣超/5日量；4.5+(r/3%)×4.5，界限 0–9"},
            {"name": "投信買賣超(5日)", "max": 8, "rule": "4+(r/1%)×4，界限 0–8"},
            {"name": "自營商買賣超(5日)", "max": 4, "rule": "2+(r/1%)×2，界限 0–4"},
            {"name": "融資變化", "max": 4, "rule": "資減價漲 4／資減價跌 2.5／資增價漲 2／資增價跌 1"},
        ]},
        {"key": "sentiment", "name": "心理面", "weight": 25, "items": [
            {"name": "量能結構", "max": 7, "rule": "量比(今日量/20日均量)接近 1.4 最佳；爆量>4 或窒息<0.4 降為 2"},
            {"name": "短線動能", "max": 6, "rule": "3+近5日漲跌幅×0.5（界限 0–6）；>12% 視為過熱 3.5"},
            {"name": "波動穩定度", "max": 6, "rule": "20日年化波動率 ≤20% 得 6 → ≥80% 得 1"},
            {"name": "相對大盤強弱", "max": 6, "rule": "3+(個股20日報酬−大盤20日報酬)×0.3（界限 0–6）"},
        ]},
    ],
    "ratings": [
        {"min": 80, "label": "強勢"}, {"min": 65, "label": "偏多"},
        {"min": 45, "label": "中性"}, {"min": 30, "label": "偏空"},
        {"min": 0, "label": "弱勢"},
    ],
    "disclaimer": "本評分為量化啟發式模型，僅供研究參考，不構成任何投資建議。",
}
