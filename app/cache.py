"""簡易檔案式 JSON 快取（TTL 秒）。"""
from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path
from typing import Any, Optional

CACHE_DIR = Path(__file__).resolve().parent.parent / ".cache"
CACHE_DIR.mkdir(exist_ok=True)


def _path(key: str) -> Path:
    return CACHE_DIR / (hashlib.md5(key.encode()).hexdigest() + ".json")


def get(key: str, ttl: float) -> Optional[Any]:
    p = _path(key)
    if not p.exists():
        return None
    try:
        blob = json.loads(p.read_text(encoding="utf-8"))
        if time.time() - blob["ts"] <= ttl:
            return blob["data"]
    except Exception:
        pass
    return None


def put(key: str, data: Any) -> None:
    try:
        _path(key).write_text(
            json.dumps({"ts": time.time(), "data": data}, ensure_ascii=False),
            encoding="utf-8",
        )
    except Exception:
        pass
