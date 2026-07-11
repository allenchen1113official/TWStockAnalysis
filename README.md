# 台股四面向評分分析網站

上市（TWSE）與上櫃（TPEx）個股量化評分系統：基本面、技術面、籌碼面、心理面各 25 分，總分 100。串接證交所與櫃買中心公開 API，含個股儀表板（雷達圖）、排行榜、K線技術圖與評分方法說明。

## 快速開始

```bash
cd twstock-analysis
pip install -r requirements.txt
python run.py
```

開啟瀏覽器 → http://localhost:8000

## 功能

- **個股儀表板**：輸入代號或名稱（如 `2330` 或 `台積電`），顯示四面向雷達圖、各子指標評分明細與總分評等。
- **排行榜**：兩種選股方式──「依成交值」取前 N 檔活躍股；「依市值」取上市市值前 100 大＋上櫃市值前 50 大（市值 = 已發行普通股數 × 收盤價）。完整評分排序，可篩選上市/上櫃、點擊列跳轉儀表板。首次計算需 1–3 分鐘（市值模式檔數較多需數分鐘，之後有快取）。
- **K線技術圖**：日K + MA5/20/60 + 成交量 + KD + MACD 四層聯動圖，支援縮放。
- **評分方法**：完整揭露各面向子指標計分公式與權重。

## 專案結構

```
twstock-analysis/
├── run.py                  # 啟動入口
├── requirements.txt
├── docs/SYSTEM_DESIGN.md   # 系統設計文件（架構、資料源、評分模型、API 規格）
├── app/
│   ├── main.py             # FastAPI 路由
│   ├── util.py             # 日期/數值/HTTP 工具
│   ├── cache.py            # 檔案式 TTL 快取（.cache/）
│   ├── indicators.py       # MA/RSI/KD/MACD/波動率
│   ├── datasources/        # twse.py、tpex.py 資料擷取層
│   └── scoring/            # 四面向評分 + engine 整合
├── static/                 # 前端（HTML/CSS/JS + ECharts）
└── tests/                  # 34 項單元/整合測試
```

## 測試

```bash
python -m pytest tests/ -v
```

測試涵蓋：技術指標數學正確性、四面向計分界限（0–25）、缺值中性化、API 整合（mock 資料源離線可跑）、權重總和 = 100 驗證。

## 注意事項

- 需網路連線至 `openapi.twse.com.tw`、`www.twse.com.tw`、`www.tpex.org.tw`。
- 公開 API 有速率限制，系統內建快取與請求間隔；請勿移除 `asyncio.sleep`。
- 任一資料源異常時，對應子指標自動退化為中性分並標註「資料不足」，服務不中斷。
- 本評分為量化啟發式模型，僅供研究參考，不構成投資建議。
