"""每日排程：每個交易日（週一至週五）18:00（台北時間）
自動產生「上市市值前100大＋上櫃前50大」排行快照，存於 data/snapshots/。
啟動時若當日快照已到期未產生（平日且已過 18:00），立即補跑一次。
"""
from __future__ import annotations

import asyncio
import datetime as dt
import json
from pathlib import Path
from typing import Optional

from .scoring import engine

try:
    from zoneinfo import ZoneInfo
    TZ = ZoneInfo("Asia/Taipei")
except Exception:  # 無 tzdata 時退化為固定 +8（台灣無日光節約時間，等價）
    TZ = dt.timezone(dt.timedelta(hours=8))

RUN_AT = dt.time(18, 0)
SNAP_DIR = Path(__file__).resolve().parent.parent / "data" / "snapshots"


def _path(date_str: str) -> Path:
    return SNAP_DIR / f"{date_str}.json"


def list_snapshot_dates() -> list[str]:
    """已存在的快照日期（新到舊）。"""
    if not SNAP_DIR.exists():
        return []
    return sorted((p.stem for p in SNAP_DIR.glob("????-??-??.json")), reverse=True)


def load_snapshot(date_str: str) -> Optional[dict]:
    """讀取指定日期快照；date_str='latest' 取最新一份。"""
    if date_str == "latest":
        dates = list_snapshot_dates()
        if not dates:
            return None
        date_str = dates[0]
    p = _path(date_str)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


async def generate_snapshot(date: Optional[dt.date] = None) -> Optional[dict]:
    """產生市值排行快照（上市100＋上櫃50 完整評分）並落地。無資料回 None。"""
    date = date or dt.datetime.now(TZ).date()
    rows = await engine.rankings("all", by="mcap")
    if not rows:
        return None
    snap = {
        "date": date.isoformat(),
        "generated_at": dt.datetime.now(TZ).isoformat(timespec="seconds"),
        "count": len(rows),
        "rows": rows,
    }
    SNAP_DIR.mkdir(parents=True, exist_ok=True)
    _path(snap["date"]).write_text(
        json.dumps(snap, ensure_ascii=False), encoding="utf-8")
    return snap


def is_due(now: dt.datetime) -> bool:
    """平日、已過 18:00、且當日快照不存在 → 到期需補跑。"""
    return (now.weekday() < 5 and now.time() >= RUN_AT
            and not _path(now.date().isoformat()).exists())


def next_run(now: dt.datetime) -> dt.datetime:
    """下一次排定執行時間：最近的平日 18:00。"""
    d = now.date()
    if now.weekday() >= 5 or now.time() >= RUN_AT:
        d += dt.timedelta(days=1)
        while d.weekday() >= 5:
            d += dt.timedelta(days=1)
    return dt.datetime.combine(d, RUN_AT, tzinfo=now.tzinfo)


async def scheduler_loop() -> None:
    """常駐排程迴圈：到期即產生快照，其餘時間睡到下一個平日 18:00。"""
    while True:
        now = dt.datetime.now(TZ)
        if is_due(now):
            try:
                await generate_snapshot(now.date())
            except Exception:
                pass
            if is_due(dt.datetime.now(TZ)):  # 產生失敗（快照仍缺）→ 一小時後重試
                await asyncio.sleep(3600)
                continue
        wait = (next_run(dt.datetime.now(TZ)) - dt.datetime.now(TZ)).total_seconds()
        await asyncio.sleep(max(60.0, min(wait + 5, 24 * 3600)))
