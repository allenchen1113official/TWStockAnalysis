"""FastAPI 主程式：REST API + 前端靜態頁面。"""
from __future__ import annotations

import asyncio
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .datasources import tpex, twse
from .indicators import kd, macd, rsi, sma
from .scoring import engine

app = FastAPI(title="台股四面向評分分析", version="1.0.0")

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/search")
async def search(q: str = Query(..., min_length=1)):
    t, o = await asyncio.gather(twse.fetch_daily_all(), tpex.fetch_daily_all())
    ql = q.strip().lower()
    out = []
    for pool in (t, o):
        for s in pool.values():
            if ql in s["code"].lower() or ql in str(s.get("name", "")).lower():
                out.append({"code": s["code"], "name": s["name"],
                            "market": s["market"], "close": s.get("close")})
            if len(out) >= 20:
                break
    return out[:20]


@app.get("/api/score/{code}")
async def score(code: str):
    result = await engine.score_stock(code.strip())
    if result is None:
        raise HTTPException(404, f"查無個股 {code}（僅支援上市/上櫃普通股）")
    return result


@app.get("/api/rankings")
async def rankings(market: str = Query("all", pattern="^(all|twse|tpex)$"),
                   top: int = Query(30, ge=5, le=100),
                   by: str = Query("value", pattern="^(value|mcap)$")):
    """by=value 依成交值取前 top 檔；by=mcap 依市值取上市前100／上櫃前50（忽略 top）。"""
    return await engine.rankings(market, top, by)


@app.get("/api/kline/{code}")
async def kline(code: str, months: int = Query(4, ge=1, le=12)):
    code = code.strip()
    market = await engine.resolve_market(code)
    if market is None:
        raise HTTPException(404, f"查無個股 {code}")
    ds = twse if market == "twse" else tpex
    bars = await ds.fetch_stock_history(code, months)
    if not bars:
        raise HTTPException(404, "無歷史K線資料")
    closes = [b["close"] for b in bars]
    highs = [b.get("high") or b["close"] for b in bars]
    lows = [b.get("low") or b["close"] for b in bars]
    ks, ds_ = kd(highs, lows, closes)
    dif, sig, hist = macd(closes)
    return {
        "code": code, "market": market, "bars": bars,
        "ma5": sma(closes, 5), "ma20": sma(closes, 20), "ma60": sma(closes, 60),
        "rsi": rsi(closes, 14), "k": ks, "d": ds_,
        "dif": dif, "macd_signal": sig, "macd_hist": hist,
    }


@app.get("/api/methodology")
async def methodology():
    return engine.METHODOLOGY


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
