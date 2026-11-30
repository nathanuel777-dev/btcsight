"use strict";
/* Live BTC chart in the style of TradingView, built on TradingView Lightweight Charts (Apache 2.0).
 *
 * Candles and volume come straight from Binance's public market-data API (BTC/USDT) in the
 * visitor's browser, and a websocket keeps the last candle and the price ticking. The risk,
 * on-chain and scenario panels still use the daily close in data.json; this file only drives
 * the price chart and the live price readouts.
 *
 * Fallbacks: websocket down -> poll the REST API every 10 s; Binance unreachable -> daily closes
 * from data.json, and CoinGecko for the latest price.
 */
const LIVE = {
  rest: "https://data-api.binance.vision/api/v3/klines",
  ws: "wss://data-stream.binance.vision/stream",
  symbol: "BTCUSDT",
  tf: "1d",
  chart: null, candle: null, volume: null, ma50: null, ma200: null, realized: null, cvdd: null,
  bars: [], oldestReached: false, loadingOlder: false,
  socket: null, retries: 0, pollTimer: null, mode: "connecting",
  show: { ma: true, realized: true, cvdd: false, log: true },
  price: null, open24: null, onPrice: [],
};
const TF_LABEL = { "1m": "1m", "5m": "5m", "15m": "15m", "1h": "1H", "4h": "4H", "1d": "1D", "1w": "1W" };
const INTRADAY = new Set(["1m", "5m", "15m", "1h", "4h"]);

function css(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }
const fmtPx = (v) => (v == null ? "" : v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }));
const fmtVol = (v) => (v >= 1e3 ? (v / 1e3).toFixed(1) + "K" : v.toFixed(0));

async function fetchKlines(tf, endTime, limit = 1000) {
  const p = new URLSearchParams({ symbol: LIVE.symbol, interval: tf, limit: String(limit) });
  if (endTime) p.set("endTime", String(endTime));
  const res = await fetch(`${LIVE.rest}?${p}`, { cache: "no-store" });
  if (!res.ok) throw new Error(`Binance returned ${res.status}`);
  const rows = await res.json();
  return rows.map((r) => ({ time: Math.floor(r[0] / 1000), open: +r[1], high: +r[2], low: +r[3], close: +r[4], volume: +r[5] }));
}

function sma(bars, n) {
  const out = [];
  let sum = 0;
  for (let i = 0; i < bars.length; i++) {
    sum += bars[i].close;
    if (i >= n) sum -= bars[i - n].close;
    if (i >= n - 1) out.push({ time: bars[i].time, value: sum / n });
  }
  return out;
}
const volBar = (b) => ({ time: b.time, value: b.volume, color: b.close >= b.open ? "rgba(51,209,122,.35)" : "rgba(255,90,82,.35)" });

function localTime(t, withDate) {
  const d = new Date(t * 1000);
  const time = d.toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });
  return withDate ? `${d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" })} ${time}` : time;
}

function createLiveChart(el) {
  const LC = window.LightweightCharts;
  const chart = LC.createChart(el, {
    autoSize: true,
    layout: { background: { type: "solid", color: css("--panel") }, textColor: css("--muted"), fontFamily: css("--mono"), fontSize: 11 },
    grid: { vertLines: { color: "#121a25" }, horzLines: { color: "#121a25" } },
    crosshair: {
      mode: LC.CrosshairMode.Normal,
      vertLine: { color: css("--amber"), width: 1, style: LC.LineStyle.Dashed, labelBackgroundColor: "#1d2a3c" },
      horzLine: { color: css("--amber"), width: 1, style: LC.LineStyle.Dashed, labelBackgroundColor: "#1d2a3c" },
    },
    rightPriceScale: { borderColor: css("--line-2"), mode: LC.PriceScaleMode.Logarithmic, scaleMargins: { top: 0.08, bottom: 0.22 } },
    timeScale: {
      borderColor: css("--line-2"), timeVisible: true, secondsVisible: false, rightOffset: 6, barSpacing: 7,
      tickMarkFormatter: (t, type) => {
        const d = new Date(t * 1000);
        if (type === 0) return String(d.getFullYear());
        if (type === 1) return d.toLocaleDateString(undefined, { month: "short" });
        if (type === 2) return d.toLocaleDateString(undefined, { day: "numeric", month: "short" });
        return localTime(t, false);
      },
    },
    localization: { timeFormatter: (t) => localTime(t, true), priceFormatter: fmtPx },
  });
  LIVE.candle = chart.addCandlestickSeries({
    upColor: css("--up"), downColor: css("--down"), borderUpColor: css("--up"), borderDownColor: css("--down"),
    wickUpColor: css("--up"), wickDownColor: css("--down"), priceLineColor: css("--amber"),
  });
  LIVE.volume = chart.addHistogramSeries({ priceFormat: { type: "volume" }, priceScaleId: "vol", lastValueVisible: false, priceLineVisible: false });
  chart.priceScale("vol").applyOptions({ scaleMargins: { top: 0.82, bottom: 0 } });
  const line = (color, style) => chart.addLineSeries({ color, lineWidth: 1, lineStyle: style || 0, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
  LIVE.ma50 = line("#f2c14e");
  LIVE.ma200 = line(css("--text-2"), LC.LineStyle.Dashed);
  LIVE.realized = line(css("--model"));
  LIVE.cvdd = line(css("--cyan"));
  chart.subscribeCrosshairMove(updateLegend);
  chart.timeScale().subscribeVisibleLogicalRangeChange((r) => { if (r && r.from < 15) loadOlder(); });
  LIVE.chart = chart;
}

function updateLegend(param) {
  const el = document.getElementById("tv-legend");
  if (!el || !LIVE.bars.length) return;
  let bar = param && param.time ? param.seriesData.get(LIVE.candle) : null;
  if (!bar || bar.open === undefined) bar = LIVE.bars[LIVE.bars.length - 1];
  const full = LIVE.bars.find((b) => b.time === bar.time) || bar;
  const chg = bar.close / bar.open - 1;
  const cls = chg >= 0 ? "up" : "down";
  el.innerHTML =
    `<span class="sym">BTC/USDT · ${TF_LABEL[LIVE.tf]} · Binance</span>` +
    `<span>O <b class="${cls}">${fmtPx(bar.open)}</b></span><span>H <b class="${cls}">${fmtPx(bar.high)}</b></span>` +
    `<span>L <b class="${cls}">${fmtPx(bar.low)}</b></span><span>C <b class="${cls}">${fmtPx(bar.close)}</b></span>` +
    `<span class="${cls}">${chg >= 0 ? "+" : "−"}${Math.abs(chg * 100).toFixed(2)}%</span>` +
    (full.volume != null ? `<span>Vol <b>${fmtVol(full.volume)}</b></span>` : "");
}

function setOverlays() {
  const b = LIVE.bars;
  LIVE.ma50.setData(LIVE.show.ma ? sma(b, 50) : []);
  LIVE.ma200.setData(LIVE.show.ma ? sma(b, 200) : []);
  const daily = !INTRADAY.has(LIVE.tf);
  LIVE.realized.setData(LIVE.show.realized && daily ? overlayFor(b, "realized") : []);
  LIVE.cvdd.setData(LIVE.show.cvdd && daily ? overlayFor(b, "cvdd") : []);
  LIVE.candle.setMarkers(daily ? halvingMarkers(b) : []);
}

/* A daily series from data.json (realized price, CVDD), sampled at each bar's time. */
function overlayFor(bars, key) {
  if (typeof D === "undefined" || !D || !D.market || !D.market[key]) return [];
  const days = D.market.dates.map((d) => Date.parse(d + "T00:00:00Z") / 1000);
  const vals = D.market[key];
  const out = [];
  let last = null, j = 0;
  for (const b of bars) {
    while (j < days.length && days[j] <= b.time) { if (vals[j] != null) last = vals[j]; j++; }
    if (last != null) out.push({ time: b.time, value: last });
  }
  return out;
}

function halvingMarkers(bars) {
  if (typeof D === "undefined" || !D || !D.halvings || !bars.length) return [];
  return D.halvings.map((s) => Date.parse(s + "T00:00:00Z") / 1000)
    .filter((t) => t >= bars[0].time)
    .map((t) => {
      let bar = bars[0];
      for (const b of bars) { if (b.time <= t) bar = b; else break; }
      return { time: bar.time, position: "aboveBar", color: css("--amber"), shape: "arrowDown", text: "Halving" };
    });
}

function setLiveStatus(mode, text) {
  LIVE.mode = mode;
  const pill = document.getElementById("live-pill");
  if (!pill) return;
  pill.className = "live " + mode;
  pill.textContent = text;
}

async function loadTimeframe(tf) {
  LIVE.tf = tf;
  LIVE.oldestReached = false;
  closeSocket();
  stopPolling();
  try {
    const bars = await fetchKlines(tf);
    if (LIVE.tf !== tf) return;  // the user switched again while this loaded
    LIVE.bars = bars;
    LIVE.candle.setData(bars);
    LIVE.volume.setData(bars.map(volBar));
    setOverlays();
    const n = bars.length;
    LIVE.chart.timeScale().setVisibleLogicalRange({ from: Math.max(0, n - (INTRADAY.has(tf) ? 150 : 260)), to: n + 6 });
    updateLegend(null);
    openSocket(tf);
  } catch (err) {
    useDailyFallback(String(err.message || err));
  }
}

async function loadOlder() {
  if (LIVE.loadingOlder || LIVE.oldestReached || !LIVE.bars.length || LIVE.mode === "fallback") return;
  LIVE.loadingOlder = true;
  const tf = LIVE.tf;
  try {
    const older = await fetchKlines(tf, LIVE.bars[0].time * 1000 - 1);
    if (LIVE.tf !== tf) return;
    if (!older.length) { LIVE.oldestReached = true; return; }
    const range = LIVE.chart.timeScale().getVisibleLogicalRange();
    LIVE.bars = older.concat(LIVE.bars);
    LIVE.candle.setData(LIVE.bars);
    LIVE.volume.setData(LIVE.bars.map(volBar));
    setOverlays();
    if (range) LIVE.chart.timeScale().setVisibleLogicalRange({ from: range.from + older.length, to: range.to + older.length });
  } catch (err) { /* keep what is loaded */ } finally { LIVE.loadingOlder = false; }
}

function applyTick(bar) {
  const last = LIVE.bars[LIVE.bars.length - 1];
  if (last && bar.time < last.time) return;
  if (last && bar.time === last.time) LIVE.bars[LIVE.bars.length - 1] = bar; else LIVE.bars.push(bar);
  LIVE.candle.update(bar);
  LIVE.volume.update(volBar(bar));
  if (LIVE.show.ma) {
    const m50 = sma(LIVE.bars.slice(-50), 50), m200 = sma(LIVE.bars.slice(-200), 200);
    if (m50.length) LIVE.ma50.update(m50[m50.length - 1]);
    if (m200.length) LIVE.ma200.update(m200[m200.length - 1]);
  }
  updateLegend(null);
}

function setPrice(price, open24) {
  LIVE.price = price;
  if (open24) LIVE.open24 = open24;
  LIVE.onPrice.forEach((fn) => fn(price, LIVE.open24));
}

function openSocket(tf) {
  if (!("WebSocket" in window)) { startPolling(); return; }
  const ws = new WebSocket(`${LIVE.ws}?streams=btcusdt@kline_${tf}/btcusdt@miniTicker`);
  LIVE.socket = ws;
  ws.onopen = () => { LIVE.retries = 0; stopPolling(); setLiveStatus("live", "LIVE"); };
  ws.onmessage = (ev) => {
    const d = (JSON.parse(ev.data) || {}).data || {};
    if (d.e === "kline" && d.k && d.k.i === LIVE.tf) {
      const k = d.k;
      applyTick({ time: Math.floor(k.t / 1000), open: +k.o, high: +k.h, low: +k.l, close: +k.c, volume: +k.v });
    } else if (d.e === "24hrMiniTicker") {
      setPrice(+d.c, +d.o);
    }
  };
  ws.onclose = () => {
    if (LIVE.socket !== ws) return;  // replaced on purpose
    LIVE.retries++;
    if (LIVE.retries > 3) { startPolling(); return; }
    setLiveStatus("connecting", "RECONNECTING");
    setTimeout(() => { if (LIVE.socket === ws) openSocket(LIVE.tf); }, 1000 * 2 ** LIVE.retries);
  };
}
function closeSocket() {
  const ws = LIVE.socket;
  LIVE.socket = null;
  if (ws) { ws.onclose = null; ws.close(); }
}
function startPolling() {
  setLiveStatus("delayed", "DELAYED 10s");
  stopPolling();
  const tick = async () => {
    try {
      const rows = await fetchKlines(LIVE.tf, null, 2);
      rows.forEach(applyTick);
      const day = await fetchKlines("1d", null, 1);
      if (day.length) setPrice(rows[rows.length - 1].close, day[0].open);
    } catch (err) { setLiveStatus("fallback", "OFFLINE"); }
  };
  tick();
  LIVE.pollTimer = setInterval(tick, 10000);
}
function stopPolling() { if (LIVE.pollTimer) { clearInterval(LIVE.pollTimer); LIVE.pollTimer = null; } }

/* Binance unreachable: daily closes from data.json as flat candles, CoinGecko for the latest price. */
async function useDailyFallback(reason) {
  setLiveStatus("fallback", "DAILY");
  if (typeof D === "undefined" || !D) return;
  const bars = D.market.dates.map((d, i) => ({ time: Date.parse(d + "T00:00:00Z") / 1000, close: D.market.price[i] }))
    .filter((b) => b.close != null).map((b) => ({ ...b, open: b.close, high: b.close, low: b.close, volume: null }));
  LIVE.bars = bars;
  LIVE.tf = "1d";
  LIVE.candle.setData(bars);
  LIVE.volume.setData([]);
  setOverlays();
  LIVE.chart.timeScale().setVisibleLogicalRange({ from: bars.length - 4 * 365, to: bars.length + 6 });
  const meta = document.getElementById("price-meta");
  if (meta) meta.textContent = `Live feed unavailable (${reason}); showing daily closes`;
  try {
    const r = await fetch("https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd&include_24hr_change=true");
    const j = await r.json();
    const p = j.bitcoin.usd, c = j.bitcoin.usd_24h_change / 100;
    setPrice(p, p / (1 + c));
  } catch (err) { /* keep the daily close */ }
}

/** Build the chart once. Returns false if the chart library did not load (the page then keeps its own SVG chart). */
function initLive() {
  const el = document.getElementById("tv-chart");
  if (!el || !window.LightweightCharts) return false;
  if (LIVE.chart) { setOverlays(); return true; }
  createLiveChart(el);
  for (const b of document.querySelectorAll("#tf button")) {
    b.addEventListener("click", () => {
      document.querySelectorAll("#tf button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      loadTimeframe(b.dataset.tf);
    });
  }
  for (const b of document.querySelectorAll("#ind button")) {
    b.addEventListener("click", () => {
      const k = b.dataset.ind;
      LIVE.show[k] = !LIVE.show[k];
      b.setAttribute("aria-pressed", String(LIVE.show[k]));
      if (k === "log") LIVE.chart.priceScale("right").applyOptions({ mode: LIVE.show.log ? 1 : 0 });
      else setOverlays();
    });
  }
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible" && (LIVE.mode === "connecting" || LIVE.mode === "delayed")) loadTimeframe(LIVE.tf);
  });
  loadTimeframe(LIVE.tf);
  return true;
}
