"""TPEx（上櫃）資料擷取層。端點格式變動風險較高，全面採防禦式解析與退化。"""
from __future__ import annotations

import asyncio
import datetime as dt
from typing import Any, Optional

from .. import cache
from ..util import (date_to_roc_slash, find_field_index, find_key, make_client,
                    recent_weekdays, roc_to_date, to_num)

OPENAPI = "https://www.tpex.org.tw/openapi/v1"
WWW = "https://www.tpex.org.tw/www/zh-tw"


async def _get_json(url: str, params: dict | None = None) -> Any:
    async with make_client() as c:
        r = await c.get(url, params=params)
        r.raise_for_status()
        return r.json()


async def fetch_daily_all() -> dict[str, dict]:
    """全部上櫃個股當日行情。"""
    key = "tpex:daily_all"
    hit = cache.get(key, 1800)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/tpex_mainboard_daily_close_quotes")
        for r in rows:
            code = str(r.get("SecuritiesCompanyCode") or r.get("Code") or "").strip()
            if not code:
                continue
            shares = to_num(r.get("TradingShares"))
            out[code] = {
                "code": code,
                "name": r.get("CompanyName") or r.get("Name", ""),
                "market": "tpex",
                "open": to_num(r.get("Open")),
                "high": to_num(r.get("High")),
                "low": to_num(r.get("Low")),
                "close": to_num(r.get("Close")),
                "change": to_num(r.get("Change")),
                "volume": shares,
                "value": to_num(r.get("TransactionAmount") or r.get("TradingAmount")),
            }
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_valuations() -> dict[str, dict]:
    """上櫃本益比/殖利率/淨值比。"""
    key = "tpex:valuations"
    hit = cache.get(key, 6 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/tpex_mainboard_peratio_analysis")
        for r in rows:
            code = str(r.get("SecuritiesCompanyCode") or r.get("Code") or "").strip()
            if not code:
                continue
            out[code] = {
                "pe": to_num(r.get("PriceEarningRatio")),
                "pb": to_num(r.get("PriceBookRatio")),
                "yield": to_num(r.get("YieldRatio") or r.get("DividendYield")),
            }
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_shares_outstanding() -> dict[str, dict]:
    """上櫃公司已發行普通股數（用於計算市值）。{code: {shares}}"""
    key = "tpex:shares"
    hit = cache.get(key, 24 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/mopsfin_t187ap03_O")
        for r in rows:
            k_code = find_key(r, "公司代號") or find_key(r, "Code") or "SecuritiesCompanyCode"
            k_sh = find_key(r, "已發行普通股") or find_key(r, "IssuedShares")
            code = str(r.get(k_code, "")).strip()
            sh = to_num(r.get(k_sh)) if k_sh else None
            if code and sh:
                out[code] = {"shares": sh}
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


def _parse_tables(data: Any) -> list[dict]:
    """TPEx www 端點常見 {tables:[{fields,data}]} 或直接 {fields,data}。"""
    if isinstance(data, dict):
        if "tables" in data and isinstance(data["tables"], list):
            return [t for t in data["tables"] if isinstance(t, dict)]
        if "data" in data:
            return [data]
    return []


async def _fetch_insti_one(day: dt.date) -> Optional[dict[str, dict]]:
    try:
        data = await _get_json(f"{WWW}/insti/dailyTrade", {
            "type": "Daily", "sect": "EW", "date": date_to_roc_slash(day), "response": "json",
        })
        for t in _parse_tables(data):
            fields = [str(f) for f in (t.get("fields") or [])]
            rows = t.get("data") or []
            if not rows:
                continue
            i_code = find_field_index(fields, "代號")
            i_f = find_field_index(fields, "外資", "買賣超")
            i_t = find_field_index(fields, "投信", "買賣超")
            i_d = find_field_index(fields, "自營", "買賣超")
            if i_code is None or i_f is None:
                continue
            out: dict[str, dict] = {}
            for row in rows:
                code = str(row[i_code]).strip()
                out[code] = {
                    "foreign": to_num(row[i_f]),
                    "trust": to_num(row[i_t]) if i_t is not None else None,
                    "dealer": to_num(row[i_d]) if i_d is not None else None,
                }
            if out:
                return out
    except Exception:
        pass
    return None


async def fetch_insti_recent(days: int = 5) -> dict[str, dict]:
    key = f"tpex:insti:{days}"
    hit = cache.get(key, 3 * 3600)
    if hit is not None:
        return hit
    agg: dict[str, dict] = {}
    got = 0
    for day in recent_weekdays(12):
        if got >= days:
            break
        one = await _fetch_insti_one(day)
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
    """上櫃融資餘額變化。端點格式多變，失敗回空 dict → 子指標退化。"""
    key = "tpex:margin"
    hit = cache.get(key, 3 * 3600)
    if hit is not None:
        return hit
    for day in recent_weekdays(8):
        try:
            data = await _get_json(f"{WWW}/margin/balance",
                                   {"date": date_to_roc_slash(day), "response": "json"})
            for t in _parse_tables(data):
                fields = [str(f) for f in (t.get("fields") or [])]
                rows = t.get("data") or []
                i_code = find_field_index(fields, "代號")
                i_prev = find_field_index(fields, "前資餘額") or find_field_index(fields, "資", "前日餘額")
                i_today = find_field_index(fields, "資餘額") if i_prev is not None else None
                if i_code is None or i_prev is None or not rows:
                    continue
                out: dict[str, dict] = {}
                for row in rows:
                    code = str(row[i_code]).strip()
                    p_ = to_num(row[i_prev])
                    t_ = to_num(row[i_today]) if i_today is not None else None
                    if p_ is not None and t_ is not None:
                        out[code] = {"margin_chg": t_ - p_}
                if out:
                    cache.put(key, out)
                    return out
        except Exception:
            pass
        await asyncio.sleep(0.4)
    return cache.get(key, 10**9) or {}


async def fetch_monthly_revenue() -> dict[str, dict]:
    key = "tpex:revenue"
    hit = cache.get(key, 12 * 3600)
    if hit is not None:
        return hit
    out: dict[str, dict] = {}
    try:
        rows = await _get_json(f"{OPENAPI}/mopsfin_t187ap05_O")
        for r in rows:
            k_code = find_key(r, "公司代號") or find_key(r, "Code") or "SecuritiesCompanyCode"
            k_yoy = find_key(r, "去年同月增減")
            code = str(r.get(k_code, "")).strip()
            if code:
                out[code] = {"revenue_yoy": to_num(r.get(k_yoy)) if k_yoy else None}
        cache.put(key, out)
    except Exception:
        return cache.get(key, 10**9) or {}
    return out


async def fetch_stock_history(code: str, months: int = 4) -> list[dict]:
    """上櫃個股日K（tradingStock 端點按月回傳）。"""
    key = f"tpex:hist:{code}:{months}"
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
                r = await c.get(f"{WWW}/afterTrading/tradingStock", params={
                    "code": code, "date": f"{y - 1911}/{mo:02d}/01", "response": "json",
                })
                for t in _parse_tables(r.json()):
                    for row in t.get("data") or []:
                        if not row:
                            continue
                        d = roc_to_date(str(row[0]))
                        if not d or len(row) < 7:
                            continue
                        v = to_num(row[1])  # 成交仟股
                        o, h, lo, cl = (to_num(row[3]), to_num(row[4]),
                                        to_num(row[5]), to_num(row[6]))
                        if cl is not None:
                            bars.append({"date": d.isoformat(), "open": o, "high": h,
                                         "low": lo, "close": cl,
                                         "volume": (v * 1000) if v is not None else None})
                await asyncio.sleep(0.3)
    except Exception:
        pass
    bars.sort(key=lambda b: b["date"])
    if bars:
        cache.put(key, bars)
        return bars
    return cache.get(key, 10**9) or []
