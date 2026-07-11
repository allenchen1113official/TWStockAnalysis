"""TWSE（上市）資料擷取層。所有函式失敗時回傳 None/空 dict，由上層退化處理。"""
from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any, Optional

from .. import cache
from ..util import (date_to_ad_compact, find_field_index, find_key, make_client,
                    recent_weekdays, roc_to_date, to_num)

OPENAPI = "https://openapi.twse.com.tw/v1"
RWD = "https://www.twse.com.tw/rwd/zh"


async def _get_json(url: str, params: dict | None = None) -> Any:
    async with make_client() as c:
        r = await c.get(url, params=params)
        r.raise_for_status()
        return r.json()


async def fetch_daily_all() -> dict[str, dict]:
    """全部上市個股當日行情。回傳 {code: {...}}"""
    key = "twse:daily_all"
    hit = cache.get(key, 1800)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/exchangeReport/STOCK_DAY_ALL")
        for r in rows:
            code = str(r.get("Code", "")).strip()
            if not code:
                continue
            out[code] = {
                "code": code,
                "name": r.get("Name", ""),
                "market": "twse",
                "open": to_num(r.get("OpeningPrice")),
                "high": to_num(r.get("HighestPrice")),
                "low": to_num(r.get("LowestPrice")),
                "close": to_num(r.get("ClosingPrice")),
                "change": to_num(r.get("Change")),
                "volume": to_num(r.get("TradeVolume")),
                "value": to_num(r.get("TradeValue")),
            }
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_valuations() -> dict[str, dict]:
    """本益比/殖利率/股價淨值比。{code: {pe, pb, yield}}"""
    key = "twse:valuations"
    hit = cache.get(key, 6 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/exchangeReport/BWIBBU_ALL")
        for r in rows:
            code = str(r.get("Code", "")).strip()
            if not code:
                continue
            out[code] = {
                "pe": to_num(r.get("PEratio")),
                "pb": to_num(r.get("PBratio")),
                "yield": to_num(r.get("DividendYield")),
            }
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_shares_outstanding() -> dict[str, dict]:
    """上市公司已發行普通股數（用於計算市值）。{code: {shares}}"""
    key = "twse:shares"
    hit = cache.get(key, 24 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/opendata/t187ap03_L")
        for r in rows:
            k_code = find_key(r, "公司代號") or "Code"
            k_sh = find_key(r, "已發行普通股")
            code = str(r.get(k_code, "")).strip()
            sh = to_num(r.get(k_sh)) if k_sh else None
            if code and sh:
                out[code] = {"shares": sh}
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def _fetch_t86_one(day: dt.date) -> Optional[dict[str, dict]]:
    """單日三大法人買賣超（股數）。"""
    try:
        data = await _get_json(
            f"{RWD}/fund/T86",
            {"date": date_to_ad_compact(day), "selectType": "ALLBUT0999", "response": "json"},
        )
        fields = data.get("fields") or []
        rows = data.get("data") or []
        if not rows:
            return None
        i_code = find_field_index(fields, "證券代號")
        i_f = find_field_index(fields, "外陸資買賣超股數")
        if i_f is None:
            i_f = find_field_index(fields, "外資買賣超股數")
        i_t = find_field_index(fields, "投信買賣超股數")
        i_d = find_field_index(fields, "自營商買賣超股數")  # 合計欄
        if i_code is None:
            return None
        out: dict[str, dict] = {}
        for row in rows:
            code = str(row[i_code]).strip()
            out[code] = {
                "foreign": to_num(row[i_f]) if i_f is not None else None,
                "trust": to_num(row[i_t]) if i_t is not None else None,
                "dealer": to_num(row[i_d]) if i_d is not None else None,
            }
        return out
    except Exception:
        return None


async def fetch_insti_recent(days: int = 5) -> dict[str, dict]:
    """近 N 個交易日三大法人買賣超合計。{code: {foreign, trust, dealer, days}}"""
    key = f"twse:insti:{days}"
    hit = cache.get(key, 3 * 3600)
    if hit is not None:
        return hit
    agg: dict[str, dict] = {}
    got = 0
    for day in recent_weekdays(12):
        if got >= days:
            break
        one = await _fetch_t86_one(day)
        await asyncio.sleep(0.4)
        if not one:
            continue
        got += 1
        for code, v in one.items():
            a = agg.setdefault(code, {"foreign": 0.0, "trust": 0.0, "dealer": 0.0, "days": 0})
            for k in ("foreign", "trust", "dealer"):
                if v.get(k) is not None:
                    a[k] += v[k]
            a["days"] += 1
    if agg:
        cache.put(key, agg)
        return agg
    return cache.get(key, 10**9) or {}


async def fetch_margin_recent() -> dict[str, dict]:
    """融資餘額變化（最近一有效交易日 vs 前一日）。{code: {margin_chg}}"""
    key = "twse:margin"
    hit = cache.get(key, 3 * 3600)
    if hit is not None:
        return hit
    for day in recent_weekdays(8):
        try:
            data = await _get_json(
                f"{RWD}/marginTrading/MI_MARGN",
                {"apiName": "MI_MARGN", "date": date_to_ad_compact(day),
                 "selectType": "ALL", "response": "json"},
            )
            tables = data.get("tables") or [data]
            for t in tables:
                fields = t.get("fields") or []
                rows = t.get("data") or []
                i_code = find_field_index(fields, "股票代號") or find_field_index(fields, "證券代號")
                i_today = find_field_index(fields, "融資", "今日餘額")
                i_prev = find_field_index(fields, "融資", "前日餘額")
                if i_code is None or i_today is None or i_prev is None or not rows:
                    continue
                out: dict[str, dict] = {}
                for row in rows:
                    code = str(row[i_code]).strip()
                    t_, p_ = to_num(row[i_today]), to_num(row[i_prev])
                    if t_ is not None and p_ is not None:
                        out[code] = {"margin_chg": t_ - p_}
                if out:
                    cache.put(key, out)
                    return out
        except Exception:
            pass
        await asyncio.sleep(0.4)
    return cache.get(key, 10**9) or {}


async def fetch_monthly_revenue() -> dict[str, dict]:
    """上市月營收：{code: {revenue_yoy}}（去年同月增減%）"""
    key = "twse:revenue"
    hit = cache.get(key, 12 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/opendata/t187ap05_L")
        for r in rows:
            k_code = find_key(r, "公司代號") or "Code"
            k_yoy = find_key(r, "去年同月增減")
            code = str(r.get(k_code, "")).strip()
            if code:
                out[code] = {"revenue_yoy": to_num(r.get(k_yoy)) if k_yoy else None}
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_stock_history(code: str, months: int = 4) -> list[dict]:
    """個股日K（近 months 個月）。回傳依日期升冪的 bar list。"""
    key = f"twse:hist:{code}:{months}"
    hit = cache.get(key, 2 * 3600)
    if hit is not None:
        return hit
    bars: list[dict] = []
    today = dt.date.today()
    try:
        async with make_client() as c:
            for m in range(months - 1, -1, -1):
                y, mo = today.year, today.month - m
                while mo <= 0:
                    mo += 12
                    y -= 1
                r = await c.get(
                    f"{RWD}/afterTrading/STOCK_DAY",
                    params={"date": f"{y}{mo:02d}01", "stockNo": code, "response": "json"},
                )
                data = r.json()
                for row in data.get("data") or []:
                    d = roc_to_date(row[0])
                    o, h, lo, cl = (to_num(row[3]), to_num(row[4]), to_num(row[5]), to_num(row[6]))
                    v = to_num(row[1])
                    if d and cl is not None:
                        bars.append({"date": d.isoformat(), "open": o, "high": h,
                                     "low": lo, "close": cl, "volume": v})
                await asyncio.sleep(0.3)
    except Exception:
        pass
    bars.sort(key=lambda b: b["date"])
    if bars:
        cache.put(key, bars)
        return bars
    return cache.get(key, 10**9) or []


async def fetch_index_history() -> list[float]:
    """加權指數近兩個月日收盤（升冪）。"""
    key = "twse:index"
    hit = cache.get(key, 2 * 3600)
    if hit is not None:
        return hit
    closes: list[tuple[str, float]] = []
    today = dt.date.today()
    try:
        async with make_client() as c:
            for m in (1, 0):
                y, mo = today.year, today.month - m
                while mo <= 0:
                    mo += 12
                    y -= 1
                r = await c.get(f"{RWD}/afterTrading/FMTQIK",
                                params={"date": f"{y}{mo:02d}01", "response": "json"})
                data = r.json()
                fields = data.get("fields") or []
                i_d = find_field_index(fields, "日期")
                i_idx = find_field_index(fields, "發行量加權股價指數")
                for row in data.get("data") or []:
                    d = roc_to_date(row[i_d if i_d is not None else 0])
                    v = to_num(row[i_idx if i_idx is not None else 4])
                    if d and v is not None:
                        closes.append((d.isoformat(), v))
                await asyncio.sleep(0.3)
    except Exception:
        pass
    closes.sort()
    out = [v for _, v in closes]
    if out:
        cache.put(key, out)
        return out
    return cache.get(key, 10**9) or []
