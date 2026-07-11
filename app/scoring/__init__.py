"""評分共用工具。"""
from __future__ import annotations


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def item(name: str, score: float, max_score: float, value: str, note: str = "") -> dict:
    return {"name": name, "score": round(score, 2), "max": max_score,
            "value": value, "note": note}


def dim_result(items: list[dict]) -> dict:
    total = round(sum(i["score"] for i in items), 2)
    return {"score": min(total, 25.0), "max": 25, "items": items}


def rating(total: float) -> str:
    if total >= 80:
        return "強勢"
    if total >= 65:
        return "偏多"
    if total >= 45:
        return "中性"
    if total >= 30:
        return "偏空"
    return "弱勢"
