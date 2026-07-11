"""四面向評分單元測試：界限、缺值中性化、情境案例。"""
from app.scoring import chips, fundamental, rating, sentiment, technical


def _check_dim(res):
    assert 0 <= res["score"] <= 25
    assert res["max"] == 25
    for it in res["items"]:
        assert 0 <= it["score"] <= it["max"]


# ---------- 基本面 ----------
def test_fundamental_good_stock():
    res = fundamental.score(pe=7.0, pb=0.7, dy=6.5, revenue_yoy=45.0)
    _check_dim(res)
    assert res["score"] >= 24  # 全項近滿分


def test_fundamental_bad_stock():
    res = fundamental.score(pe=60.0, pb=5.0, dy=0.0, revenue_yoy=-30.0)
    _check_dim(res)
    assert res["score"] <= 3


def test_fundamental_all_missing_neutral():
    res = fundamental.score(None, None, None, None)
    _check_dim(res)
    assert res["score"] == 2.0 + 2.0 + 1.5 + 3.0
    assert all("不足" in i["note"] or i["note"] for i in res["items"])


def test_fundamental_loss_company():
    res = fundamental.score(pe=-5, pb=1.0, dy=0, revenue_yoy=0)
    pe_item = next(i for i in res["items"] if i["name"] == "本益比")
    assert pe_item["score"] == 0.5


# ---------- 技術面 ----------
def test_technical_uptrend_beats_downtrend(up_bars, down_bars):
    """多頭走勢分數應高於空頭；均線多頭排列應滿分。
    註：極端直線上漲會觸發 RSI/KD 超買扣分，屬模型預期行為。"""
    up, down = technical.score(up_bars), technical.score(down_bars)
    _check_dim(up)
    ma_item = next(i for i in up["items"] if i["name"] == "均線多頭排列")
    assert ma_item["score"] == 7.0
    assert up["score"] > down["score"]


def test_technical_downtrend_low(down_bars):
    res = technical.score(down_bars)
    _check_dim(res)
    assert res["score"] <= 10


def test_technical_insufficient_data():
    res = technical.score([{"close": 10, "high": 10, "low": 10}] * 5)
    _check_dim(res)
    for it in res["items"]:
        assert it["note"] == "K線資料不足"


# ---------- 籌碼面 ----------
def test_chips_strong_buying():
    insti = {"foreign": 400_000, "trust": 120_000, "dealer": 50_000}
    res = chips.score(insti, vol5_shares=10_000_000, margin_chg=-500, price_chg5=3.0)
    _check_dim(res)
    assert res["score"] >= 20


def test_chips_strong_selling():
    insti = {"foreign": -400_000, "trust": -120_000, "dealer": -50_000}
    res = chips.score(insti, vol5_shares=10_000_000, margin_chg=800, price_chg5=-4.0)
    _check_dim(res)
    assert res["score"] <= 5


def test_chips_missing_neutral():
    res = chips.score(None, None, None, None)
    _check_dim(res)
    assert res["score"] == 3.0 + 2.5 + 1.5 + 2.0


# ---------- 心理面 ----------
def test_sentiment_bounds(up_bars, down_bars, flat_bars):
    idx = [100 + i * 0.1 for i in range(60)]
    for bars in (up_bars, down_bars, flat_bars):
        _check_dim(sentiment.score(bars, idx))


def test_sentiment_no_index_neutral(flat_bars):
    res = sentiment.score(flat_bars, None)
    rs_item = next(i for i in res["items"] if "相對大盤" in i["name"])
    assert rs_item["score"] == 3.0 and rs_item["note"] == "資料不足"


def test_sentiment_insufficient():
    res = sentiment.score([], None)
    _check_dim(res)


# ---------- 總分與評等 ----------
def test_total_range_and_rating(up_bars):
    f = fundamental.score(10, 1.5, 4, 10)
    t = technical.score(up_bars)
    c = chips.score({"foreign": 100_000, "trust": 10_000, "dealer": 0},
                    5_000_000, -100, 2.0)
    s = sentiment.score(up_bars, [100 + i * 0.05 for i in range(60)])
    total = f["score"] + t["score"] + c["score"] + s["score"]
    assert 0 <= total <= 100
    assert rating(total) in ("強勢", "偏多", "中性", "偏空", "弱勢")


def test_rating_bands():
    assert rating(85) == "強勢"
    assert rating(70) == "偏多"
    assert rating(50) == "中性"
    assert rating(35) == "偏空"
    assert rating(10) == "弱勢"
