"""共用工具：數值解析、民國/西元日期轉換、HTTP 客戶端。"""
from __future__ import annotations

import datetime as dt
import re
from typing import Optional

import httpx

HEADERS = {
    "User-Agent": "Mozilla/5.0 (TWStockAnalysis/1.0; personal research)",
    "Accept": "application/json",
}


def to_num(v) -> Optional[float]:
    """防禦式數值解析：容忍逗號、空字串、--、X 等。"""
    if v is None:
        return None
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip().replace(",", "").replace("+", "")
    if s in ("", "--", "---", "-", "N/A", "X", "除權息", "＊"):
        return None
    try:
        return float(s)
    except ValueError:
        m = re.search(r"-?\d+(\.\d+)?", s)
        return float(m.group()) if m else None


def roc_to_date(s: str) -> Optional[dt.date]:
    """民國日期（115/07/11 或 1150711）轉西元 date。"""
    s = str(s).strip()
    m = re.match(r"^(\d{2,3})[/\-](\d{1,2})[/\-](\d{1,2})$", s)
    if not m:
        m = re.match(r"^(\d{3})(\d{2})(\d{2})$", s)
    if not m:
        return None
    y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
    try:
        return dt.date(y + 1911, mo, d)
    except ValueError:
        return None


def date_to_roc_slash(d: dt.date) -> str:
    return f"{d.year - 1911}/{d.month:02d}/{d.day:02d}"


def date_to_ad_compact(d: dt.date) -> str:
    return d.strftime("%Y%m%d")


def recent_weekdays(n: int, end: Optional[dt.date] = None) -> list[dt.date]:
    """由 end（預設今日）往回取 n 個平日（不含週六日）。"""
    end = end or dt.date.today()
    out: list[dt.date] = []
    d = end
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d -= dt.timedelta(days=1)
    return out


def make_client() -> httpx.AsyncClient:
    return httpx.AsyncClient(headers=HEADERS, timeout=20.0, follow_redirects=True)


def find_field_index(fields: list[str], *keywords: str) -> Optional[int]:
    """在欄位名稱清單中，找出包含所有 keywords 的欄位索引（防禦式解析）。"""
    for i, f in enumerate(fields):
        name = str(f)
        if all(k in name for k in keywords):
            return i
    return None


def find_key(d: dict, *keywords: str) -> Optional[str]:
    """在 dict 的 key 中模糊比對包含所有 keywords 者。"""
    for k in d.keys():
        if all(w in str(k) for w in keywords):
            return k
    return None
