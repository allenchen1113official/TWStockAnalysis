/* 台股四面向評分分析 — 前端邏輯 */
const $ = (s) => document.querySelector(s);
const DIM_NAMES = { fundamental: "基本面", technical: "技術面", chips: "籌碼面", sentiment: "心理面" };
const RATING_CLASS = { "強勢": "strong", "偏多": "bull", "中性": "neutral", "偏空": "bear", "弱勢": "weak" };

/* ---------- 分頁切換 ---------- */
document.querySelectorAll(".tab").forEach((b) => {
  b.onclick = () => {
    document.querySelectorAll(".tab").forEach((x) => x.classList.remove("active"));
    document.querySelectorAll(".page").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    $("#" + b.dataset.tab).classList.add("active");
    if (b.dataset.tab === "method") loadMethod();
    if (b.dataset.tab === "daily") initDaily();
  };
});

async function api(path, opts) {
  const r = await fetch(path, opts);
  if (!r.ok) {
    let msg = "HTTP " + r.status;
    try { msg = (await r.json()).detail || msg; } catch (e) {}
    throw new Error(msg);
  }
  return r.json();
}

/* ---------- 儀表板 ---------- */
let radarChart, dimChart;

$("#btn-analyze").onclick = () => analyze($("#q").value.trim());
$("#q").addEventListener("keydown", (e) => { if (e.key === "Enter") analyze($("#q").value.trim()); });
$("#q").addEventListener("input", debounce(async () => {
  const q = $("#q").value.trim();
  const box = $("#suggest");
  if (q.length < 1) { box.classList.add("hidden"); return; }
  try {
    const list = await api("/api/search?q=" + encodeURIComponent(q));
    box.innerHTML = list.map((s) =>
      `<div data-code="${s.code}">${s.code} ${s.name}（${s.market === "twse" ? "上市" : "上櫃"}）</div>`).join("");
    box.classList.toggle("hidden", list.length === 0);
    box.querySelectorAll("div").forEach((d) => d.onclick = () => {
      $("#q").value = d.dataset.code; box.classList.add("hidden"); analyze(d.dataset.code);
    });
  } catch (e) { box.classList.add("hidden"); }
}, 300));

async function analyze(codeOrName) {
  if (!codeOrName) return;
  let code = codeOrName;
  if (!/^\d{4,6}$/.test(code)) {
    try {
      const list = await api("/api/search?q=" + encodeURIComponent(codeOrName));
      if (list.length) code = list[0].code; else throw new Error("查無此股票");
    } catch (e) { showErr("#dash-error", e); return; }
  }
  $("#dash-loading").classList.remove("hidden");
  $("#dash-error").classList.add("hidden");
  $("#dash-body").classList.add("hidden");
  try {
    const d = await api("/api/score/" + code);
    renderDashboard(d);
  } catch (e) { showErr("#dash-error", e); }
  finally { $("#dash-loading").classList.add("hidden"); }
}

function renderDashboard(d) {
  $("#dash-body").classList.remove("hidden");
  $("#stock-title").textContent = `${d.code} ${d.name}（${d.market === "twse" ? "上市" : "上櫃"}）`;
  const chg = d.change ?? 0;
  $("#stock-price").innerHTML = d.close != null
    ? `收盤 ${d.close}　<span class="${chg >= 0 ? "chg-up" : "chg-down"}">${chg >= 0 ? "▲" : "▼"} ${Math.abs(chg)}</span>` : "";
  $("#total-score").textContent = d.total;
  $("#total-rating").innerHTML = `總分 100｜評等 <span class="pill ${RATING_CLASS[d.rating] || "neutral"}">${d.rating}</span>`;

  const dims = ["fundamental", "technical", "chips", "sentiment"];
  const scores = dims.map((k) => d.dimensions[k].score);

  radarChart = radarChart || echarts.init($("#radar"));
  radarChart.setOption({
    backgroundColor: "transparent",
    title: { text: "四面向雷達圖", textStyle: { color: "#e6edf7", fontSize: 14 } },
    radar: {
      indicator: dims.map((k) => ({ name: DIM_NAMES[k], max: 25 })),
      splitArea: { areaStyle: { color: ["rgba(79,142,247,0.03)", "rgba(79,142,247,0.08)"] } },
      axisName: { color: "#8b9bb8" },
      splitLine: { lineStyle: { color: "#2a3752" } },
      axisLine: { lineStyle: { color: "#2a3752" } },
    },
    series: [{ type: "radar", data: [{ value: scores, name: d.name, areaStyle: { color: "rgba(79,142,247,0.35)" }, lineStyle: { color: "#4f8ef7" }, itemStyle: { color: "#4f8ef7" } }] }],
  });

  dimChart = dimChart || echarts.init($("#dimbar"));
  dimChart.setOption({
    backgroundColor: "transparent",
    title: { text: "面向得分（滿分25）", textStyle: { color: "#e6edf7", fontSize: 14 } },
    grid: { left: 70, right: 30, top: 40, bottom: 20 },
    xAxis: { max: 25, axisLabel: { color: "#8b9bb8" }, splitLine: { lineStyle: { color: "#2a3752" } } },
    yAxis: { type: "category", data: dims.map((k) => DIM_NAMES[k]), axisLabel: { color: "#e6edf7" } },
    series: [{ type: "bar", data: scores.map((v) => ({ value: v, itemStyle: { color: v >= 17 ? "#f0524f" : v >= 11 ? "#f5b942" : "#3dc27f" } })), label: { show: true, position: "right", color: "#e6edf7" }, barWidth: 18 }],
  });

  $("#detail-cards").innerHTML = dims.map((k) => {
    const dim = d.dimensions[k];
    return `<div class="card dim-card">
      <h3>${DIM_NAMES[k]} <span class="pts">${dim.score} / 25</span></h3>
      ${dim.items.map((it) => `
        <div class="dim-item">
          <div class="row1"><span>${it.name}</span><span>${it.score} / ${it.max}</span></div>
          <div class="val">${it.value}${it.note ? "　·　" + it.note : ""}</div>
          <div class="bar"><i style="width:${(it.score / it.max) * 100}%"></i></div>
        </div>`).join("")}
    </div>`;
  }).join("");
}

/* ---------- 排行榜 ---------- */
let rkData = [];
$("#btn-rank").onclick = loadRanking;
$("#rk-by").onchange = () => {
  const mcap = $("#rk-by").value === "mcap";
  $("#rk-top").disabled = mcap;
  $("#rk-hint").textContent = mcap
    ? "依市值取上市前 100 大＋上櫃前 50 大完整評分（市值 = 已發行股數 × 收盤價），首次計算需數分鐘（之後有快取）"
    : "依當日成交值取前 N 檔活躍股完整評分，首次計算需 1–3 分鐘（之後有快取）";
};
async function loadRanking() {
  $("#rk-loading").classList.remove("hidden");
  $("#rk-error").classList.add("hidden");
  $("#rk-table").classList.add("hidden");
  try {
    rkData = await api(`/api/rankings?market=${$("#rk-market").value}&top=${$("#rk-top").value}&by=${$("#rk-by").value}`);
    renderRanking();
  } catch (e) { showErr("#rk-error", e); }
  finally { $("#rk-loading").classList.add("hidden"); }
}
function renderRanking() {
  const tb = $("#rk-table tbody");
  tb.innerHTML = rkData.map((r, i) => {
    const chg = r.change ?? 0;
    return `<tr data-code="${r.code}">
      <td>${i + 1}</td><td>${r.code}</td><td>${r.name}</td>
      <td>${r.market === "twse" ? "上市" : "上櫃"}</td>
      <td>${r.close ?? "—"}</td>
      <td class="${chg >= 0 ? "chg-up" : "chg-down"}">${chg >= 0 ? "+" : ""}${chg}</td>
      <td>${r.mcap != null ? Math.round(r.mcap / 1e8).toLocaleString() : "—"}</td>
      <td><b>${r.total}</b></td>
      <td>${r.fundamental}</td><td>${r.technical}</td><td>${r.chips}</td><td>${r.sentiment}</td>
      <td><span class="pill ${RATING_CLASS[r.rating] || "neutral"}">${r.rating}</span></td>
    </tr>`;
  }).join("");
  $("#rk-table").classList.remove("hidden");
  tb.querySelectorAll("tr").forEach((tr) => tr.onclick = () => {
    document.querySelector('[data-tab="dashboard"]').click();
    $("#q").value = tr.dataset.code;
    analyze(tr.dataset.code);
  });
}
document.querySelectorAll("#rk-table th.sortable").forEach((th) => {
  th.onclick = () => { rkData.sort((a, b) => (b[th.dataset.k] ?? -1) - (a[th.dataset.k] ?? -1)); renderRanking(); };
});

/* ---------- 每日市值榜（排程快照） ---------- */
let dlRows = [], dlSortKey = "mcap";
$("#dl-date").onchange = () => loadDaily($("#dl-date").value);
$("#dl-market").onchange = renderDaily;
$("#btn-dl-gen").onclick = generateDaily;
async function initDaily() {
  try {
    const d = await api("/api/snapshots");
    const sel = $("#dl-date");
    sel.innerHTML = d.dates.map((x) => `<option>${x}</option>`).join("");
    if (d.dates.length) {
      $("#dl-empty").classList.add("hidden");
      loadDaily(d.dates[0]);
    } else {
      $("#dl-empty").classList.remove("hidden");
      $("#dl-table").classList.add("hidden");
      $("#dl-meta").textContent = "";
    }
  } catch (e) { showErr("#dl-error", e); }
}
async function loadDaily(date) {
  if (!date) return;
  $("#dl-loading").classList.remove("hidden");
  $("#dl-error").classList.add("hidden");
  try {
    const s = await api("/api/snapshots/" + date);
    dlRows = s.rows;
    $("#dl-meta").textContent = `快照日期 ${s.date}｜產生時間 ${s.generated_at}｜共 ${s.count} 檔（上市市值前100＋上櫃前50）`;
    renderDaily();
  } catch (e) { showErr("#dl-error", e); }
  finally { $("#dl-loading").classList.add("hidden"); }
}
async function generateDaily() {
  $("#dl-loading").classList.remove("hidden");
  $("#dl-loading").textContent = "分析計算中（150 檔完整評分，首次需數分鐘）…";
  $("#dl-error").classList.add("hidden");
  $("#btn-dl-gen").disabled = true;
  try {
    await api("/api/snapshots/generate", { method: "POST" });
    await initDaily();
  } catch (e) { showErr("#dl-error", e); }
  finally {
    $("#dl-loading").classList.add("hidden");
    $("#dl-loading").textContent = "快照載入中…";
    $("#btn-dl-gen").disabled = false;
  }
}
function renderDaily() {
  const mk = $("#dl-market").value;
  const rows = dlRows
    .filter((r) => mk === "all" || r.market === mk)
    .slice()
    .sort((a, b) => (b[dlSortKey] ?? -1) - (a[dlSortKey] ?? -1));
  const tb = $("#dl-table tbody");
  tb.innerHTML = rows.map((r, i) => {
    const chg = r.change ?? 0;
    return `<tr data-code="${r.code}">
      <td>${i + 1}</td><td>${r.code}</td><td>${r.name}</td>
      <td>${r.market === "twse" ? "上市" : "上櫃"}</td>
      <td>${r.close ?? "—"}</td>
      <td class="${chg >= 0 ? "chg-up" : "chg-down"}">${chg >= 0 ? "+" : ""}${chg}</td>
      <td>${r.mcap != null ? Math.round(r.mcap / 1e8).toLocaleString() : "—"}</td>
      <td><b>${r.total}</b></td>
      <td>${r.fundamental}</td><td>${r.technical}</td><td>${r.chips}</td><td>${r.sentiment}</td>
      <td><span class="pill ${RATING_CLASS[r.rating] || "neutral"}">${r.rating}</span></td>
    </tr>`;
  }).join("");
  $("#dl-table").classList.remove("hidden");
  tb.querySelectorAll("tr").forEach((tr) => tr.onclick = () => {
    document.querySelector('[data-tab="dashboard"]').click();
    $("#q").value = tr.dataset.code;
    analyze(tr.dataset.code);
  });
}
document.querySelectorAll("#dl-table th.sortable").forEach((th) => {
  th.onclick = () => { dlSortKey = th.dataset.k; renderDaily(); };
});

/* ---------- K線 ---------- */
let kChart;
$("#btn-kline").onclick = loadKline;
$("#kq").addEventListener("keydown", (e) => { if (e.key === "Enter") loadKline(); });
async function loadKline() {
  const code = $("#kq").value.trim();
  if (!code) return;
  $("#k-loading").classList.remove("hidden");
  $("#k-error").classList.add("hidden");
  try {
    const d = await api(`/api/kline/${code}?months=${$("#k-months").value}`);
    renderKline(d);
  } catch (e) { showErr("#k-error", e); }
  finally { $("#k-loading").classList.add("hidden"); }
}
function renderKline(d) {
  $("#kchart").classList.remove("hidden");
  kChart = kChart || echarts.init($("#kchart"));
  const dates = d.bars.map((b) => b.date);
  const ohlc = d.bars.map((b) => [b.open, b.close, b.low, b.high]);
  const vols = d.bars.map((b, i) => ({ value: b.volume, itemStyle: { color: b.close >= (b.open ?? b.close) ? "#f0524f" : "#3dc27f" } }));
  const axis = (show) => ({ type: "category", data: dates, axisLabel: { show, color: "#8b9bb8" }, axisLine: { lineStyle: { color: "#2a3752" } } });
  const yaxis = (fmt) => ({ scale: true, axisLabel: { color: "#8b9bb8", formatter: fmt }, splitLine: { lineStyle: { color: "#232f47" } } });
  kChart.setOption({
    backgroundColor: "transparent",
    tooltip: { trigger: "axis", axisPointer: { type: "cross" }, backgroundColor: "#1e2942", borderColor: "#2a3752", textStyle: { color: "#e6edf7" } },
    axisPointer: { link: [{ xAxisIndex: "all" }] },
    legend: { data: ["K線", "MA5", "MA20", "MA60", "K", "D", "DIF", "MACD"], textStyle: { color: "#8b9bb8" }, top: 0 },
    grid: [
      { left: 60, right: 20, top: 30, height: "38%" },
      { left: 60, right: 20, top: "46%", height: "12%" },
      { left: 60, right: 20, top: "62%", height: "14%" },
      { left: 60, right: 20, top: "80%", height: "14%" },
    ],
    xAxis: [axis(false), { ...axis(false), gridIndex: 1 }, { ...axis(false), gridIndex: 2 }, { ...axis(true), gridIndex: 3 }],
    yAxis: [yaxis(null), { ...yaxis((v) => (v / 1e6).toFixed(0) + "M"), gridIndex: 1 }, { ...yaxis(null), gridIndex: 2, max: 100, min: 0 }, { ...yaxis(null), gridIndex: 3 }],
    dataZoom: [{ type: "inside", xAxisIndex: [0, 1, 2, 3] }, { type: "slider", xAxisIndex: [0, 1, 2, 3], bottom: 0, height: 16 }],
    series: [
      { name: "K線", type: "candlestick", data: ohlc, itemStyle: { color: "#f0524f", color0: "#3dc27f", borderColor: "#f0524f", borderColor0: "#3dc27f" } },
      { name: "MA5", type: "line", data: d.ma5, showSymbol: false, lineStyle: { width: 1, color: "#f5b942" } },
      { name: "MA20", type: "line", data: d.ma20, showSymbol: false, lineStyle: { width: 1, color: "#4f8ef7" } },
      { name: "MA60", type: "line", data: d.ma60, showSymbol: false, lineStyle: { width: 1, color: "#b76ef0" } },
      { name: "成交量", type: "bar", data: vols, xAxisIndex: 1, yAxisIndex: 1 },
      { name: "K", type: "line", data: d.k, xAxisIndex: 2, yAxisIndex: 2, showSymbol: false, lineStyle: { width: 1, color: "#f5b942" } },
      { name: "D", type: "line", data: d.d, xAxisIndex: 2, yAxisIndex: 2, showSymbol: false, lineStyle: { width: 1, color: "#4f8ef7" } },
      { name: "DIF", type: "line", data: d.dif, xAxisIndex: 3, yAxisIndex: 3, showSymbol: false, lineStyle: { width: 1, color: "#f5b942" } },
      { name: "MACD", type: "line", data: d.macd_signal, xAxisIndex: 3, yAxisIndex: 3, showSymbol: false, lineStyle: { width: 1, color: "#4f8ef7" } },
      { name: "MACD柱", type: "bar", data: (d.macd_hist || []).map((v) => ({ value: v, itemStyle: { color: v >= 0 ? "#f0524f" : "#3dc27f" } })), xAxisIndex: 3, yAxisIndex: 3 },
    ],
  }, true);
}

/* ---------- 評分方法 ---------- */
let methodLoaded = false;
async function loadMethod() {
  if (methodLoaded) return;
  try {
    const m = await api("/api/methodology");
    $("#method-body").innerHTML =
      `<h2>總分結構：100 分 = 四面向 × 25 分</h2>` +
      m.dimensions.map((d) => `
        <h2>${d.name}（${d.weight} 分）</h2>
        <div class="card"><table>
          <thead><tr><th>子指標</th><th>配分</th><th>計分規則</th></tr></thead>
          <tbody>${d.items.map((i) => `<tr><td>${i.name}</td><td>${i.max}</td><td>${i.rule}</td></tr>`).join("")}</tbody>
        </table></div>`).join("") +
      `<h2>評等區間</h2><div class="card"><table><tbody>${
        m.ratings.map((r) => `<tr><td>≥ ${r.min} 分</td><td>${r.label}</td></tr>`).join("")
      }</tbody></table></div>
      <p class="disc">${m.disclaimer}</p>`;
    methodLoaded = true;
  } catch (e) { $("#method-body").textContent = "載入失敗：" + e.message; }
}

/* ---------- 工具 ---------- */
function showErr(sel, e) { const el = $(sel); el.textContent = "⚠ " + (e.message || e); el.classList.remove("hidden"); }
function debounce(fn, ms) { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; }
window.addEventListener("resize", () => [radarChart, dimChart, kChart].forEach((c) => c && c.resize()));
