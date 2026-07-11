"""排程模組測試：下次執行時間、到期判斷、快照產生/讀取（離線）。"""
import asyncio
import datetime as dt

from app import scheduler

TZ = scheduler.TZ


def d(y, m, day, h, mi=0):
    return dt.datetime(y, m, day, h, mi, tzinfo=TZ)


# 2026-07-08 週三、07-10 週五、07-11 週六、07-13 週一

def test_next_run_weekday_before_1800():
    assert scheduler.next_run(d(2026, 7, 8, 10)) == d(2026, 7, 8, 18)


def test_next_run_weekday_after_1800():
    assert scheduler.next_run(d(2026, 7, 8, 19)) == d(2026, 7, 9, 18)


def test_next_run_friday_evening_skips_to_monday():
    assert scheduler.next_run(d(2026, 7, 10, 18, 30)) == d(2026, 7, 13, 18)


def test_next_run_weekend_skips_to_monday():
    assert scheduler.next_run(d(2026, 7, 11, 9)) == d(2026, 7, 13, 18)


def test_is_due_rules(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler, "SNAP_DIR", tmp_path)
    assert not scheduler.is_due(d(2026, 7, 8, 17, 59))   # 未到 18:00
    assert scheduler.is_due(d(2026, 7, 8, 18, 0))        # 平日 18:00 到期
    assert not scheduler.is_due(d(2026, 7, 11, 18, 0))   # 週六不跑
    (tmp_path / "2026-07-08.json").write_text("{}", encoding="utf-8")
    assert not scheduler.is_due(d(2026, 7, 8, 18, 0))    # 已有快照不重跑


def test_snapshot_generate_and_load(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler, "SNAP_DIR", tmp_path)

    async def fake_rankings(market="all", top=30, by="value"):
        assert market == "all" and by == "mcap"
        return [{"code": "2330", "name": "台積電", "mcap": 2.6e13, "total": 70.0}]

    monkeypatch.setattr(scheduler.engine, "rankings", fake_rankings)
    snap = asyncio.run(scheduler.generate_snapshot(dt.date(2026, 7, 8)))
    assert snap["date"] == "2026-07-08" and snap["count"] == 1
    assert scheduler.list_snapshot_dates() == ["2026-07-08"]
    assert scheduler.load_snapshot("latest")["rows"][0]["code"] == "2330"
    assert scheduler.load_snapshot("2026-07-08")["date"] == "2026-07-08"
    assert scheduler.load_snapshot("2026-01-01") is None


def test_snapshot_empty_rankings_not_written(tmp_path, monkeypatch):
    monkeypatch.setattr(scheduler, "SNAP_DIR", tmp_path)

    async def empty_rankings(market="all", top=30, by="value"):
        return []

    monkeypatch.setattr(scheduler.engine, "rankings", empty_rankings)
    assert asyncio.run(scheduler.generate_snapshot(dt.date(2026, 7, 8))) is None
    assert scheduler.list_snapshot_dates() == []
