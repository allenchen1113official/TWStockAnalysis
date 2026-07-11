"""API 整合測試：以 monkeypatch mock 資料源，離線可執行。"""
import pytest
from fastapi.testclient import TestClient

from app import main, scheduler
from app.datasources import tpex, twse
from tests.conftest import make_bars

BARS = make_bars(n=80, trend=0.004, vol=0.008)

TWSE_DAILY = {
    "2330": {"code": "2330", "name": "台積電", "market": "twse", "open": 1000,
             "high": 1020, "low": 995, "close": 1015, "change": 15,
             "volume": 30_000_000, "value": 3_0e10},
    "2317": {"code": "2317", "name": "鴻海", "market": "twse", "open": 180,
             "high": 183, "low": 179, "close": 182, "change": 2,
             "volume": 50_000_000, "value": 9e9},
}
TPEX_DAILY = {
    "5483": {"code": "5483", "name": "中美晶", "market": "tpex", "open": 200,
             "high": 205, "low": 198, "close": 204, "change": 4,
             "volume": 8_000_000, "value": 1.6e9},
}


@pytest.fixture(autouse=True)
def mock_sources(monkeypatch, tmp_path):
    monkeypatch.setattr(scheduler, "SNAP_DIR", tmp_path / "snapshots")
    async def twse_daily():
        return TWSE_DAILY

    async def tpex_daily():
        return TPEX_DAILY

    async def vals():
        return {"2330": {"pe": 25.0, "pb": 6.0, "yield": 1.5},
                "2317": {"pe": 12.0, "pb": 1.6, "yield": 3.2},
                "5483": {"pe": 15.0, "pb": 2.0, "yield": 2.8}}

    async def insti(days=5):
        return {"2330": {"foreign": 5_000_000, "trust": 300_000, "dealer": 100_000, "days": 5},
                "5483": {"foreign": 500_000, "trust": 50_000, "dealer": 0, "days": 5}}

    async def margin():
        return {"2330": {"margin_chg": -120}}

    async def revenue():
        return {"2330": {"revenue_yoy": 30.5}, "5483": {"revenue_yoy": 12.0}}

    async def hist(code, months=4):
        return BARS

    async def index_hist():
        return [20000 + i * 10 for i in range(60)]

    async def shares():
        return {"2330": {"shares": 25_930_000_000},
                "2317": {"shares": 13_860_000_000},
                "5483": {"shares": 586_000_000}}

    for mod in (twse, tpex):
        monkeypatch.setattr(mod, "fetch_valuations", vals)
        monkeypatch.setattr(mod, "fetch_insti_recent", insti)
        monkeypatch.setattr(mod, "fetch_margin_recent", margin)
        monkeypatch.setattr(mod, "fetch_monthly_revenue", revenue)
        monkeypatch.setattr(mod, "fetch_stock_history", hist)
        monkeypatch.setattr(mod, "fetch_shares_outstanding", shares)
    monkeypatch.setattr(twse, "fetch_daily_all", twse_daily)
    monkeypatch.setattr(tpex, "fetch_daily_all", tpex_daily)
    monkeypatch.setattr(twse, "fetch_index_history", index_hist)

    # 隔離快取，避免讀到殘留排行榜快取
    from app import cache
    store = {}
    monkeypatch.setattr(cache, "get", lambda k, ttl: store.get(k))
    monkeypatch.setattr(cache, "put", lambda k, d: store.__setitem__(k, d))


client = TestClient(main.app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_search_by_code_and_name():
    r = client.get("/api/search", params={"q": "2330"}).json()
    assert any(s["code"] == "2330" for s in r)
    r = client.get("/api/search", params={"q": "中美晶"}).json()
    assert any(s["code"] == "5483" and s["market"] == "tpex" for s in r)


def test_score_structure_and_weights():
    r = client.get("/api/score/2330")
    assert r.status_code == 200
    d = r.json()
    assert d["code"] == "2330" and d["market"] == "twse"
    dims = d["dimensions"]
    assert set(dims) == {"fundamental", "technical", "chips", "sentiment"}
    for k in dims:
        assert dims[k]["max"] == 25
        assert 0 <= dims[k]["score"] <= 25
    total_calc = round(sum(dims[k]["score"] for k in dims), 1)
    assert abs(total_calc - d["total"]) < 0.11
    assert 0 <= d["total"] <= 100
    assert d["rating"] in ("強勢", "偏多", "中性", "偏空", "弱勢")


def test_score_tpex_stock():
    d = client.get("/api/score/5483").json()
    assert d["market"] == "tpex" and d["name"] == "中美晶"


def test_score_not_found():
    assert client.get("/api/score/9999").status_code == 404


def test_rankings_sorted_and_slim():
    r = client.get("/api/rankings", params={"market": "all", "top": 10})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 3
    totals = [x["total"] for x in rows]
    assert totals == sorted(totals, reverse=True)
    for x in rows:
        assert {"code", "name", "total", "rating", "fundamental",
                "technical", "chips", "sentiment"} <= set(x)


def test_rankings_market_filter():
    rows = client.get("/api/rankings", params={"market": "tpex", "top": 10}).json()
    assert all(x["market"] == "tpex" for x in rows)


def test_rankings_value_mode_has_no_mcap():
    rows = client.get("/api/rankings", params={"market": "twse", "top": 10}).json()
    assert all(x["mcap"] is None for x in rows)


def test_rankings_mcap_mode_includes_mcap_and_sorted():
    r = client.get("/api/rankings", params={"market": "all", "by": "mcap"})
    assert r.status_code == 200
    rows = r.json()
    assert len(rows) == 3
    assert all(x["mcap"] is not None for x in rows)
    totals = [x["total"] for x in rows]
    assert totals == sorted(totals, reverse=True)


def test_rankings_mcap_market_filter_and_value():
    rows = client.get("/api/rankings", params={"market": "tpex", "by": "mcap"}).json()
    assert [x["code"] for x in rows] == ["5483"]
    assert rows[0]["mcap"] == pytest.approx(586_000_000 * 204)


def test_rankings_mcap_quota_twse_top100(monkeypatch):
    """上市依市值僅取前 100 大：120 檔中市值最小的 20 檔應被排除。"""
    daily = {str(c): {"code": str(c), "name": f"股{c}", "market": "twse",
                      "open": 10, "high": 10.2, "low": 9.8, "close": 10.0,
                      "change": 0.1, "volume": 1_000_000, "value": 1e7}
             for c in range(1000, 1120)}
    shares = {str(c): {"shares": (c - 999) * 1e6} for c in range(1000, 1120)}

    async def d():
        return daily

    async def s():
        return shares

    monkeypatch.setattr(twse, "fetch_daily_all", d)
    monkeypatch.setattr(twse, "fetch_shares_outstanding", s)
    rows = client.get("/api/rankings", params={"market": "twse", "by": "mcap"}).json()
    assert len(rows) == 100
    codes = {x["code"] for x in rows}
    assert "1119" in codes and "1020" in codes  # 市值前 100 名保留
    assert codes.isdisjoint({str(c) for c in range(1000, 1020)})  # 最小 20 檔排除


def test_rankings_invalid_by_rejected():
    assert client.get("/api/rankings", params={"by": "foo"}).status_code == 422


def test_snapshots_generate_and_query():
    assert client.get("/api/snapshots").json()["dates"] == []
    assert client.get("/api/snapshots/latest").status_code == 404

    g = client.post("/api/snapshots/generate")
    assert g.status_code == 200
    assert g.json()["count"] == 3  # mock 資料源共 3 檔

    dates = client.get("/api/snapshots").json()["dates"]
    assert len(dates) == 1
    latest = client.get("/api/snapshots/latest").json()
    assert latest["date"] == dates[0] and len(latest["rows"]) == 3
    assert all(r["mcap"] is not None for r in latest["rows"])
    by_date = client.get(f"/api/snapshots/{dates[0]}").json()
    assert by_date == latest


def test_snapshot_date_validation():
    assert client.get("/api/snapshots/notadate").status_code == 422
    assert client.get("/api/snapshots/2026-01-01").status_code == 404


def test_kline_payload():
    d = client.get("/api/kline/2330").json()
    n = len(d["bars"])
    assert n == len(BARS)
    for key in ("ma5", "ma20", "ma60", "rsi", "k", "d", "dif", "macd_hist"):
        assert len(d[key]) == n


def test_methodology_weights_sum_100():
    m = client.get("/api/methodology").json()
    assert sum(d["weight"] for d in m["dimensions"]) == 100
    for d in m["dimensions"]:
        assert sum(i["max"] for i in d["items"]) == 25
