"use strict";

/* ---------- helpers ---------- */
const $ = (s, r = document) => r.querySelector(s);
const NS = "http://www.w3.org/2000/svg";
const token = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
const MINUS = "−";

function svgEl(tag, attrs = {}, parent) {
  const n = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v !== undefined && v !== null) n.setAttribute(k, v);
  if (parent) parent.appendChild(n);
  return n;
}
function h(tag, attrs = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") n.className = v;
    else if (v !== undefined && v !== null && v !== false) n.setAttribute(k, v);
  }
  for (const c of kids.flat()) if (c !== null && c !== undefined && c !== false) n.append(c.nodeType ? c : String(c));
  return n;
}

const usd = (v) => (v == null ? "n/a" : Math.round(v).toLocaleString("en-US"));
const usd$ = (v) => (v == null ? "n/a" : "$" + usd(v));
const usdShort = (v) => {
  if (v >= 1e6) return (v / 1e6).toFixed(v >= 1e7 ? 0 : 1) + "M";
  if (v >= 1e3) return (v / 1e3).toFixed(v >= 1e4 ? 0 : 1) + "k";
  if (v >= 10) return String(Math.round(v));
  return v.toFixed(2);
};
const pct = (v, d = 0) => (v == null ? "n/a" : (v * 100).toFixed(d) + "%");
const signed = (v, d = 1) => {
  if (v == null) return "n/a";
  const s = Math.abs(v * 100).toFixed(d);
  return (v > 0 ? "+" : v < 0 ? MINUS : "") + s + "%";
};
const neg = (s) => s.replace(/^-/, MINUS);
const ordinal = (n) => {
  const t = n % 100;
  return n + (t >= 11 && t <= 13 ? "th" : { 1: "st", 2: "nd", 3: "rd" }[n % 10] || "th");
};
const pctLabel = (p) => (p == null || Number.isNaN(p) ? "n/a" : ordinal(Math.round(p * 100)));
const dirClass = (v) => (v > 0 ? "up" : v < 0 ? "down" : "");
const parseDay = (s) => Date.parse(s + "T00:00:00Z");
const longDate = (ms) => new Date(ms).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric", timeZone: "UTC" });
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
function ago(iso) {
  const mins = Math.max(0, (Date.now() - Date.parse(iso)) / 60000);
  if (mins < 60) return `${Math.round(mins)}m ago`;
  if (mins < 48 * 60) return `${Math.round(mins / 60)}h ago`;
  return `${Math.round(mins / 1440)}d ago`;
}
/* Clock times follow the WIB / UTC switch. Daily-close dates stay UTC days. */
const TZ_LABEL = { "Asia/Jakarta": "WIB", UTC: "UTC" };
let TZ = (() => { try { return localStorage.getItem("tz") === "UTC" ? "UTC" : "Asia/Jakarta"; } catch (e) { return "Asia/Jakarta"; } })();
const hhmm = (iso) => new Date(iso).toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: TZ });
const dayShort = (iso) => new Date(iso).toLocaleDateString("en-GB", { day: "numeric", month: "short", timeZone: TZ });

/* ---------- chart engine ---------- */
function niceStep(range, target) {
  const raw = range / target;
  const mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const r = raw / mag;
  return (r >= 5 ? 10 : r >= 2 ? 5 : r >= 1 ? 2 : 1) * mag;
}
function linearTicks(lo, hi, target = 5) {
  const step = niceStep(hi - lo || 1, target);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + step * 1e-9; v += step) out.push(+v.toFixed(12));
  return out;
}
function logTicks(lo, hi) {
  const collect = (mult) => {
    const out = [];
    for (let e = Math.floor(Math.log10(lo)) - 1; e <= Math.ceil(Math.log10(hi)); e++)
      for (const m of mult) { const v = m * Math.pow(10, e); if (v >= lo && v <= hi) out.push(v); }
    return out;
  };
  for (const mult of [[1, 2, 5], [1, 3], [1]]) {
    const t = collect(mult);
    if (t.length >= 3 && t.length <= 7) return t;
    if (t.length < 3) return collect([1, 1.5, 2, 3, 5, 7]);
  }
  return collect([1]);
}
function timeTicks(lo, hi) {
  const years = (hi - lo) / (365.25 * 864e5);
  const out = [];
  const d0 = new Date(lo);
  if (years > 2.5) {
    const every = years > 8 ? 2 : 1;
    for (let y = d0.getUTCFullYear() + 1; ; y++) {
      const t = Date.UTC(y, 0, 1);
      if (t > hi) break;
      if (y % every === 0) out.push({ t, label: String(y) });
    }
  } else {
    const every = years > 1.2 ? 3 : 2;
    let y = d0.getUTCFullYear(), m = d0.getUTCMonth() + 1;
    for (;;) {
      if (m > 11) { m = 0; y++; }
      const t = Date.UTC(y, m, 1);
      if (t > hi) break;
      if (m % every === 0) out.push({ t, label: m === 0 ? String(y) : MONTHS[m] });
      m++;
    }
  }
  return out;
}
function bisect(xs, x) {
  let lo = 0, hi = xs.length - 1;
  while (hi - lo > 1) { const mid = (lo + hi) >> 1; if (xs[mid] < x) lo = mid; else hi = mid; }
  return Math.abs(xs[lo] - x) <= Math.abs(xs[hi] - x) ? lo : hi;
}
function showTip(evt, html) {
  const t = $("#tip");
  t.innerHTML = html;
  t.hidden = false;
  const pad = 14, w = t.offsetWidth, hgt = t.offsetHeight;
  let x = evt.clientX + pad, y = evt.clientY + pad;
  if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
  if (y + hgt > window.innerHeight - 8) y = evt.clientY - hgt - pad;
  t.style.left = x + "px"; t.style.top = y + "px";
}
const hideTip = () => { $("#tip").hidden = true; };

/** Draw a line/band chart. See the spec fields used below. */
function drawChart(box, spec) {
  box.replaceChildren();
  const W = box.clientWidth, H = box.clientHeight;
  if (!W || !H) return;
  const m = spec.compact ? { t: 3, r: 3, b: 3, l: 3 } : { t: 12, r: 58, b: spec.noX ? 6 : 22, l: 8 };
  const svg = svgEl("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": spec.label || "" }, box);
  const xs = spec.x;
  const x0 = xs[0], x1 = xs[xs.length - 1];
  const vals = [];
  for (const s of spec.series || []) for (const v of s.values) if (v != null && isFinite(v)) vals.push(v);
  for (const b of spec.bands || []) for (const arr of [b.lo, b.hi]) for (const v of arr) if (v != null && isFinite(v)) vals.push(v);
  for (const r of spec.refY || []) vals.push(r.y);
  let y0 = spec.yDomain ? spec.yDomain[0] : Math.min(...vals);
  let y1 = spec.yDomain ? spec.yDomain[1] : Math.max(...vals);
  if (spec.yLog) { y0 = Math.max(y0, 1e-9); if (!spec.yDomain) { y0 /= 1.06; y1 *= 1.06; } }
  else if (!spec.yDomain) { const pad = (y1 - y0) * 0.06 || 1; y0 -= pad; y1 += pad; }
  const sx = (v) => m.l + ((v - x0) / (x1 - x0 || 1)) * (W - m.l - m.r);
  const sy = spec.yLog
    ? (v) => m.t + (1 - (Math.log(v) - Math.log(y0)) / (Math.log(y1) - Math.log(y0))) * (H - m.t - m.b)
    : (v) => m.t + (1 - (v - y0) / (y1 - y0 || 1)) * (H - m.t - m.b);
  const yFmt = spec.yFmt || String;
  const xFmt = spec.xType === "num" ? (spec.xFmt || String) : longDate;

  if (!spec.compact) {
    const ax = svgEl("g", { class: "axis" }, svg);
    const yt = spec.yLog ? logTicks(y0, y1) : linearTicks(y0, y1, spec.yTickTarget || 5);
    for (const v of yt) {
      const y = sy(v);
      svgEl("line", { class: "grid", x1: m.l, x2: W - m.r, y1: y, y2: y }, ax);
      svgEl("text", { x: W - m.r + 6, y: y + 3.5 }, ax).textContent = yFmt(v);
    }
    svgEl("line", { class: "base", x1: m.l, x2: W - m.r, y1: H - m.b, y2: H - m.b }, ax);
    if (!spec.noX) {
      const xt = spec.xType === "num" ? linearTicks(x0, x1, 6).map((t) => ({ t, label: xFmt(t) })) : timeTicks(x0, x1);
      for (const { t, label } of xt) {
        if (t < x0 || t > x1) continue;
        const x = sx(t);
        svgEl("line", { class: "grid", x1: x, x2: x, y1: m.t, y2: H - m.b }, ax);
        svgEl("text", { x, y: H - m.b + 14, "text-anchor": "middle" }, ax).textContent = label;
      }
    }
  }
  for (const r of spec.refY || []) {
    const y = sy(r.y);
    svgEl("line", { x1: m.l, x2: W - m.r, y1: y, y2: y, stroke: token("--dim"), "stroke-dasharray": "3 3" }, svg);
    if (r.label && !spec.compact) svgEl("text", { x: m.l + 4, y: y - 4, fill: token("--muted"), "font-size": 10, "font-family": token("--mono") }, svg).textContent = r.label;
  }
  for (const v of spec.vlines || []) {
    if (v.x < x0 || v.x > x1) continue;
    const g = svgEl("g", { class: "vline" }, svg);
    const x = sx(v.x);
    svgEl("line", { x1: x, x2: x, y1: m.t, y2: H - m.b }, g);
    if (v.label) svgEl("text", { x: x + 4, y: m.t + 9 }, g).textContent = v.label;
  }
  for (const b of spec.bands || []) {
    let d = "", seg = [];
    const flush = () => {
      if (seg.length >= 2) {
        d += "M" + seg.map((i) => `${sx(xs[i])},${sy(b.hi[i])}`).join("L");
        d += "L" + seg.slice().reverse().map((i) => `${sx(xs[i])},${sy(b.lo[i])}`).join("L") + "Z";
      }
      seg = [];
    };
    for (let i = 0; i < xs.length; i++) { if (b.lo[i] == null || b.hi[i] == null) flush(); else seg.push(i); }
    flush();
    svgEl("path", { d, fill: b.color, stroke: "none" }, svg);
  }
  for (const s of spec.series || []) {
    let d = "", pen = false;
    for (let i = 0; i < xs.length; i++) {
      const v = s.values[i];
      if (v == null || !isFinite(v) || (spec.yLog && v <= 0)) { pen = false; continue; }
      d += (pen ? "L" : "M") + sx(xs[i]).toFixed(1) + "," + sy(v).toFixed(1);
      pen = true;
    }
    svgEl("path", { d, fill: "none", stroke: s.color, "stroke-width": s.width || 1.4, "stroke-dasharray": s.dash, "stroke-linejoin": "round" }, svg);
  }
  if (spec.endLabel != null && !spec.compact) {
    const s = spec.series[spec.endLabel];
    let i = s.values.length - 1;
    while (i > 0 && s.values[i] == null) i--;
    const y = sy(s.values[i]);
    const label = (spec.endFmt || yFmt)(s.values[i]);
    svgEl("rect", { x: W - m.r + 2, y: y - 8, width: label.length * 6.6 + 8, height: 16, fill: s.color }, svg);
    svgEl("text", { x: W - m.r + 6, y: y + 4, fill: "#000", "font-size": 11, "font-weight": 600, "font-family": token("--mono") }, svg).textContent = label;
  }
  if (spec.compact) {
    const s = spec.series[0];
    let i = s.values.length - 1;
    while (i > 0 && s.values[i] == null) i--;
    if (s.values[i] != null) svgEl("circle", { cx: sx(xs[i]), cy: sy(s.values[i]), r: 2, fill: s.color }, svg);
  }
  if (spec.hover === false) return;
  const hair = svgEl("line", { class: "crosshair", y1: m.t, y2: H - m.b, visibility: "hidden" }, svg);
  const dots = (spec.series || []).filter((s) => s.tip !== false).map((s) =>
    ({ s, c: svgEl("circle", { r: 3, fill: s.color, stroke: "#000", "stroke-width": 1, visibility: "hidden" }, svg) }));
  const overlay = svgEl("rect", { x: m.l, y: m.t, width: Math.max(0, W - m.l - m.r), height: Math.max(0, H - m.t - m.b), fill: "transparent" }, svg);
  overlay.addEventListener("pointermove", (evt) => {
    const rect = svg.getBoundingClientRect();
    const px = ((evt.clientX - rect.left) / rect.width) * W;
    const i = bisect(xs, x0 + ((px - m.l) / (W - m.l - m.r)) * (x1 - x0));
    const x = sx(xs[i]);
    hair.setAttribute("x1", x); hair.setAttribute("x2", x); hair.setAttribute("visibility", "visible");
    let rows = "";
    for (const { s, c } of dots) {
      const v = s.values[i];
      if (v == null) { c.setAttribute("visibility", "hidden"); continue; }
      c.setAttribute("cx", x); c.setAttribute("cy", sy(v)); c.setAttribute("visibility", "visible");
      rows += `<div class="r"><span><i style="background:${s.color}"></i>${s.name}</span><span>${(s.fmt || yFmt)(v)}</span></div>`;
    }
    for (const b of spec.bands || []) {
      if (b.tip === false || b.lo[i] == null) continue;
      rows += `<div class="r"><span><i style="background:${b.swatch || b.color}"></i>${b.name}</span><span>${yFmt(b.lo[i])} to ${yFmt(b.hi[i])}</span></div>`;
    }
    showTip(evt, `<div class="d">${xFmt(xs[i])}</div>${rows}`);
  });
  overlay.addEventListener("pointerleave", () => {
    hair.setAttribute("visibility", "hidden");
    dots.forEach(({ c }) => c.setAttribute("visibility", "hidden"));
    hideTip();
  });
}

const charts = new Map();
const observer = new ResizeObserver((entries) => {
  for (const e of entries) { const fn = charts.get(e.target); if (fn) requestAnimationFrame(fn); }
});
function chart(box, specFn) {
  const render = () => drawChart(box, specFn());
  charts.set(box, render);
  observer.observe(box);
  render();
}
function legend(box, items) {
  box.replaceChildren(...items.map((it) => {
    const i = h("i", { class: it.area ? "area" : it.dash ? "dash" : "" });
    if (it.area) i.style.background = it.color; else i.style.color = it.color;
    return h("span", {}, i, it.name);
  }));
}
function chipFor(verdict) {
  const map = {
    FAIL: ["fail", "FAILED"], PARTIAL: ["weak", "PARTIAL"], PASS: ["pass", "PASSED"], "PASS (unadjusted)": ["weak", "PASS, UNADJUSTED"],
    NONE: ["none", "NO EDGE"], WEAK: ["weak", "WEAK"], INFORMATIVE: ["pass", "INFORMATIVE"],
  };
  const [cls, text] = map[verdict] || ["none", verdict];
  return h("span", { class: "chip " + cls }, text);
}
function table(el, head, rows) {
  el.replaceChildren(
    h("thead", {}, h("tr", {}, head.map((c) => h("th", { scope: "col" }, c)))),
    h("tbody", {}, rows.map((r) => h("tr", { class: r.sel ? "sel" : null }, r.cells.map((c, i) =>
      h(i === 0 ? "th" : "td", { scope: i === 0 ? "row" : null, "data-label": i === 0 ? null : head[i] }, c))))),
  );
}

/* ---------- state ---------- */
let D = null;
let rangeYears = 4;
let scenario = "fundamentals";
let newsKind = "all";
const CASES = { bear: "Bear", base: "Base", bull: "Bull", fundamentals: "Fundamentals" };

/* ---------- top bar and tape ---------- */
function renderTop() {
  const n = D.now, rk = n.risk, P = D.participants;
  const r = n.returns;
  const q = (k, v, cls = "") => h("div", { class: "q" }, h("span", { class: "k" }, k), h("span", { class: "v " + cls }, v));
  const live = typeof LIVE !== "undefined" && LIVE.price;
  const top = q("BTC-USD", usd(live ? LIVE.price : n.price), "big");
  top.lastChild.id = "tb-price";
  const day = q("24H", live && LIVE.open24 ? signed(LIVE.price / LIVE.open24 - 1, 2) : "…");
  day.lastChild.id = "tb-24h";
  const items = [
    top, day,
    q("7D", signed(r["7d"]), dirClass(r["7d"])),
    q("30D", signed(r["30d"]), dirClass(r["30d"])),
    q("1Y", signed(r["365d"]), dirClass(r["365d"])),
    q("Off high", neg(pct(n.drawdown)), "down"),
    q("Vol 30D", pct(rk.vol_30d)),
    q("Risk", `${Math.round(rk.risk_score)}/100`, rk.risk_score >= 60 ? "down" : rk.risk_score < 40 ? "up" : ""),
  ];
  if (P && P.groups) items.push(q("MVRV", P.groups.holders.mvrv.toFixed(2)), q("Realized", usd(P.groups.holders.realized_price)));
  items.push(q("Trend", rk.trend === "up" ? "Above 200D" : "Below 200D", rk.trend === "up" ? "up" : "down"));
  $("#quotes").replaceChildren(...items);
  $("#asof").textContent = `Daily close, ${longDate(parseDay(D.meta.asof))}`;
  renderAge();
}

function noteFor(id) {
  const a = D.analysis;
  return a && a.news_notes ? a.news_notes.find((x) => x.id === id) : null;
}
function renderTape() {
  if (!$("#tape-track")) return;  // the running ticker was removed in the tabbed layout
  const items = (D.news && D.news.items) || [];
  const track = $("#tape-track");
  if (!items.length) { track.replaceChildren(h("span", { class: "tape-item" }, emptyMsg("No headlines loaded. Use Update data to fetch them."))); return; }
  const make = () => items.slice(0, 30).map((it) => {
    const note = D.analysis && D.analysis.source === "claude" ? noteFor(it.id) : null;
    return h("a", { class: "tape-item", href: it.link, target: "_blank", rel: "noopener noreferrer" },
      h("span", { class: "dot " + (note ? note.effect : "") }), h("span", { class: "t" }, hhmm(it.published)),
      h("span", { class: "s" }, it.site && it.site !== it.source.toLowerCase() ? `${it.source} · ${it.site}` : it.source), it.title);
  });
  track.replaceChildren(...make(), ...make());
  track.style.setProperty("--tape-dur", Math.max(60, items.slice(0, 30).length * 6) + "s");
}

/* Live price readouts: top bar, quote panel, browser tab. Flash green or red on each change. */
let lastShown = null;
function showLivePrice(price, open24) {
  const txt = usd(price);
  const chg = open24 ? price / open24 - 1 : null;
  const dir = lastShown == null || price === lastShown ? "" : price > lastShown ? "price-flash-up" : "price-flash-down";
  lastShown = price;
  for (const id of ["#q-price", "#tb-price"]) {
    const el = $(id);
    if (!el) continue;
    el.textContent = txt;
    if (dir) { el.classList.remove("price-flash-up", "price-flash-down"); void el.offsetWidth; el.classList.add(dir);
      setTimeout(() => el.classList.remove(dir), 600); }
  }
  if (chg != null) {
    const d = $("#tb-24h");
    if (d) { d.textContent = signed(chg, 2); d.className = "v " + dirClass(chg); }
    $("#q-chg").replaceChildren(h("span", { class: dirClass(chg) }, signed(chg, 2)), h("small", {}, "24 hours, live"));
  }
  document.title = `${txt} · BTCSIGHT`;
}

/* ---------- panels ---------- */
function renderPrice() {
  if (typeof initLive === "function" && initLive()) { $("#svg-fallback").hidden = true; return; }
  // chart library unavailable: fall back to the built-in daily chart
  $("#tv-wrap").hidden = true;
  $("#svg-fallback").hidden = false;
  $("#live-pill").className = "live fallback";
  $("#live-pill").textContent = "DAILY";
  const mk = D.market;
  const xsAll = mk.dates.map(parseDay);
  legend($("#price-legend"), [
    { name: "Price", color: token("--price") },
    { name: "200-day average", color: token("--muted"), dash: true },
    { name: "Realized price (average holder cost)", color: token("--model") },
    ...(mk.cvdd && mk.cvdd.some((v) => v != null) ? [{ name: "CVDD", color: token("--cyan") }] : []),
  ]);
  $("#price-meta").textContent = "Daily close, log scale";
  const halvings = D.halvings.map((s) => ({ x: parseDay(s), label: "HALVING" }));
  const slice = () => {
    const end = xsAll[xsAll.length - 1];
    const i0 = rangeYears ? Math.max(0, bisect(xsAll, end - rangeYears * 365.25 * 864e5)) : 0;
    return { i0, xs: xsAll.slice(i0) };
  };
  chart($("#price-chart"), () => {
    const { i0, xs } = slice();
    return {
      x: xs, yLog: true, yFmt: usdShort, endFmt: usd, endLabel: 0, vlines: halvings, label: "Bitcoin price, log scale",
      series: [
        { name: "Price", values: mk.price.slice(i0), color: token("--price"), width: 1.6, fmt: usd$ },
        { name: "200-day avg", values: mk.ma200.slice(i0), color: token("--muted"), width: 1.1, dash: "4 3", fmt: usd$ },
        { name: "Realized", values: mk.realized.slice(i0), color: token("--model"), width: 1.4, fmt: usd$ },
        ...(mk.cvdd && mk.cvdd.some((v) => v != null)
          ? [{ name: "CVDD", values: mk.cvdd.slice(i0), color: token("--cyan"), width: 1.1, fmt: usd$ }] : []),
      ],
    };
  });
  chart($("#dd-chart"), () => {
    const { i0, xs } = slice();
    const dd = mk.drawdown.slice(i0);
    return {
      x: xs, noX: true, yFmt: (v) => neg(pct(v)), yDomain: [Math.min(...dd.filter((v) => v != null)) * 1.05, 0], yTickTarget: 2,
      label: "Fall from previous high", series: [{ name: "Off high", values: dd, color: token("--down"), width: 1 }],
      bands: [{ name: "", lo: dd, hi: dd.map(() => 0), color: "rgba(255,90,82,.18)", tip: false }],
      refY: [{ y: 0, label: "FALL FROM HIGH" }],
    };
  });
}

function renderQuote() {
  const n = D.now, rk = n.risk, r = n.returns, cy = n.cycle;
  const P = D.participants && D.participants.groups ? D.participants.groups : null;
  $("#q-price").textContent = usd(n.price);
  $("#q-chg").replaceChildren(h("span", { class: dirClass(r["7d"]) }, signed(r["7d"])), h("small", {}, "7 days, daily close"));
  if (typeof LIVE !== "undefined") {
    if (!LIVE.onPrice.includes(showLivePrice)) LIVE.onPrice.push(showLivePrice);
    if (LIVE.price) showLivePrice(LIVE.price, LIVE.open24);
  }
  const row = (k, v, sub, cls) => h("tr", {}, h("th", { scope: "row" }, k), h("td", { class: cls || "" }, v, sub ? h("small", {}, sub) : null));
  const rows = [
    row("30 days", signed(r["30d"]), null, dirClass(r["30d"])),
    row("90 days", signed(r["90d"]), null, dirClass(r["90d"])),
    row("1 year", signed(r["365d"]), null, dirClass(r["365d"])),
    row("Highest daily close", usd(n.ath), `${neg(pct(n.drawdown))} from it`),
    row("200-day average", usd(rk.ma200), n.price > rk.ma200 ? "price above" : "price below", n.price > rk.ma200 ? "up" : "down"),
  ];
  if (P) rows.push(row("Realized price", usd(P.holders.realized_price), `holders ${signed(P.holders.price_vs_realized, 0)} on average`));
  rows.push(
    row("30-day volatility", pct(rk.vol_30d), `${ordinal(Math.round(rk.vol_pct_2y * 100))} percentile, 2 years`),
    row("Halving cycle", `Day ${cy.day}`, `${cy.multiple.toFixed(2)}× the halving price`),
  );
  $("#q-table").replaceChildren(h("tbody", {}, rows));
  const mk = D.market, k = mk.price.length - 90;
  const p90 = mk.price.slice(k);
  $("#q-range").textContent = `${usd(Math.min(...p90))} – ${usd(Math.max(...p90))}`;
  chart($("#q-spark"), () => ({
    x: mk.dates.slice(k).map(parseDay), compact: true, label: "Price over the last 90 days",
    series: [{ name: "Price", values: p90, color: token("--price"), width: 1.3, fmt: usd$ },
      { name: "200-day avg", values: mk.ma200.slice(k), color: token("--muted"), width: 1, dash: "3 3", fmt: usd$ }],
  }));
  $("#quote-meta").textContent = `Price: live · figures below: daily close, ${longDate(parseDay(D.meta.asof))}`;
  const pc = n.price_check;
  $("#q-src").textContent = `Daily close: ${D.meta.price_source || "n/a"}.` + (pc
    ? ` Cross-check, ${pc.source} on ${longDate(parseDay(pc.date))}: ${usd$(pc.price)} (${signed(pc.gap, 2)}).`
    : " Cross-check: n/a.");
  $("#q-risk").textContent = `${Math.round(rk.risk_score)} / 100`;
  $("#q-gauge").style.left = Math.max(0, Math.min(100, rk.risk_score)) + "%";
  const P3 = rk.parts;
  $("#q-parts").replaceChildren(...(P3 ? [
    ["Volatility vs 2 years", P3.vol_pct], ["Fall from highest close", P3.dd], ["Trend (below 200-day)", P3.trend],
  ].map(([k, v]) => h("span", {}, k, h("b", {}, v == null ? "n/a" : String(Math.round(v * 100))))) : []));
}

function renderAI() {
  const a = D.analysis, body = $("#ai-body");
  if (!a) { body.replaceChildren(h("p", { class: "ai-note" }, emptyMsg("No analysis yet. Use Update data."))); return; }
  const isAI = a.source === "claude";
  $("#ai-meta").textContent = isAI ? `Claude · ${ago(a.generated)}` : `Rule-based · ${ago(a.generated)}`;
  const kids = [
    h("div", { class: "ai-head" },
      h("span", { class: "stance " + a.stance }, a.stance),
      h("span", { class: "conf" }, `Confidence: ${a.confidence}`),
      h("span", { class: "source-tag " + (isAI ? "claude" : "") }, isAI ? `AI · ${a.model || "Claude"}` : "Rules, not AI")),
    D.now.conditions ? h("p", { class: "ai-cond" }, h("b", {}, "Conditions: "), D.now.conditions) : null,
    h("div", { class: "ai-headline" }, a.headline),
    ...a.sections.map((s) => h("div", { class: "ai-sec" }, h("h3", {}, s.title), h("p", {}, s.body))),
  ];
  if (a.watch && a.watch.length) kids.push(h("div", { class: "ai-watch" }, h("h3", {}, "What would change this view"), h("ul", {}, a.watch.map((w) => h("li", {}, w)))));
  const note = h("p", { class: "ai-note" }, a.note || "");
  if (MODE === "server" && !isAI && a.fallback_reason) {
    const how = /not installed/.test(a.fallback_reason)
      ? "Install it with pip install -r requirements.txt, set ANTHROPIC_API_KEY, restart the server, then press Update data. "
      : /credentials/i.test(a.fallback_reason)
        ? "Set ANTHROPIC_API_KEY in the terminal that starts the server, restart it, then press Update data. "
        : "Press Update data to try again. ";
    const why = /credentials/i.test(a.fallback_reason) ? "no Claude API key found." : a.fallback_reason;
    note.prepend(h("b", {}, `AI is off: ${why} `), how);
  }
  kids.push(note);
  body.replaceChildren(...kids);
}

let newIds = new Set();
let newsEvery = 0;

function newsMeta() {
  const N = D.news || {};
  if (!N.fetched) { $("#news-meta").textContent = "not fetched"; return; }
  const failed = Object.entries(N.status || {}).filter(([, s]) => !String(s).startsWith("ok")).length;
  $("#news-meta").textContent = `${N.items.length} stories · updated ${ago(N.fetched)}` +
    (newsEvery ? ` · auto every ${newsEvery} min` : "") + (failed ? ` · ${failed} feed(s) down` : "");
}

function renderSources() {
  const N = D.news || {};
  const feeds = N.feeds || Object.keys(N.status || {}).map((name) => ({ name, status: N.status[name] }));
  $("#news-sources").replaceChildren(h("span", { class: "lbl" }, "SOURCES"), ...feeds.map((f) => {
    const ok = String(f.status).startsWith("ok");
    const n = (String(f.status).match(/\((\d+)\)/) || [])[1];
    const label = h("span", {}, h("i", { class: ok ? "" : "bad" }), f.name, n ? h("small", {}, n) : null);
    return f.url ? h("a", { href: f.url, target: "_blank", rel: "noopener noreferrer",
      title: ok ? `${f.site}: last fetch worked` : `${f.site}: ${f.status}` }, label) : label;
  }));
}

function renderNews() {
  const N = D.news || { items: [] };
  const items = N.items.filter((it) => newsKind === "all" || it.kind === newsKind);
  newsMeta();
  renderSources();
  const list = $("#news-list");
  if (!items.length) { list.replaceChildren(h("li", { class: "empty" }, emptyMsg("No headlines here yet. Press Update data to fetch the latest."))); return; }
  const isAI = D.analysis && D.analysis.source === "claude";
  list.replaceChildren(...items.map((it) => {
    const note = isAI ? noteFor(it.id) : null;
    const fresh = newIds.has(it.id);
    const via = it.feed && it.feed !== it.source ? h("span", { class: "via" }, `via ${it.feed}`) : null;
    return h("li", { class: fresh ? "fresh" : null },
      h("span", { class: "bar " + (note ? note.effect : "") }),
      h("span", { class: "time" }, hhmm(it.published), h("small", {}, dayShort(it.published))),
      h("div", {},
        h("a", { class: "title", href: it.link, target: "_blank", rel: "noopener noreferrer" }, it.title),
        h("div", { class: "src" },
          fresh ? h("span", { class: "new" }, "NEW") : null,
          h("span", { class: "outlet" }, it.source),
          it.site ? h("a", { class: "site", href: it.site_url || ("https://" + it.site), target: "_blank", rel: "noopener noreferrer" }, it.site) : null,
          via,
          it.kind === "macro" ? h("span", { class: "tagchip" }, "MACRO") : null,
          ...(it.topics || []).slice(0, 2).map((t) => h("span", { class: "tagchip" }, t))),
        note ? h("div", { class: "why ai" }, note.note) : it.why ? h("div", { class: "why" }, it.why) : null));
  }));
}

async function pollNews() {
  try {
    const res = await fetch("news.json", { cache: "no-store" });
    if (!res.ok) return;
    const nw = await res.json();
    if (!D || !nw.fetched || (D.news && nw.fetched === D.news.fetched)) { if (D) newsMeta(); return; }
    const before = new Set(((D.news && D.news.items) || []).map((it) => it.id));
    newIds = new Set(nw.items.filter((it) => !before.has(it.id)).map((it) => it.id));
    D.news = nw;
    renderNews();
    renderTape();
    renderRail();
  } catch (err) { /* server not running: keep what is on screen */ }
}

let siteVersion = null;
let MODE = "unknown";   // "static" on GitHub Pages, "server" with scripts/serve_dashboard.py
let CONFIG = {};

const buildAgeMin = (generated, now = Date.now()) =>
  Math.floor((now - Date.parse(generated.replace(" UTC", "Z").replace(" ", "T"))) / 60000);
const isStale = (minutes) => minutes > 120;
const ageText = (m) => (m < 60 ? `${Math.max(0, m)}m` : m < 48 * 60 ? `${Math.floor(m / 60)}h` : `${Math.floor(m / 1440)}d`);
/* Empty states: maintainers on the local server get a hint, visitors get a plain message. */
const emptyMsg = (serverHint) => (MODE === "server" ? serverHint : "No data yet. Check back later.");

function renderAge() {
  const el = $("#age");
  if (!el || !D || !D.meta || !D.meta.generated) return;
  const m = buildAgeMin(D.meta.generated);
  el.textContent = `Built ${ageText(m)} ago`;
  el.classList.toggle("stale", isStale(m));
  el.title = isStale(m) ? "This page has not been rebuilt for over two hours; figures may be out of date." : `Built ${D.meta.generated}`;
}

/** Decide the mode before the first render: config.json first, api/config only when not static. */
async function detectMode() {
  const cfg = await getJSON("config.json");
  if (cfg && cfg.mode === "static") { MODE = "static"; CONFIG = cfg; return; }
  const server = await getJSON("api/config");
  if (server) { MODE = "server"; CONFIG = server; }
}

async function pollVersion() {
  try {
    const res = await fetch("version.json", { cache: "no-store" });
    if (!res.ok) return;
    const v = await res.json();
    if (siteVersion && v.generated !== siteVersion) {
      const before = new Set(((D.news && D.news.items) || []).map((it) => it.id));
      await load();
      newIds = new Set(((D.news && D.news.items) || []).filter((it) => !before.has(it.id)).map((it) => it.id));
      renderNews();
    }
    siteVersion = v.generated;
  } catch (err) { /* offline: keep what is on screen */ }
}

async function getJSON(url) {
  try { const r = await fetch(url, { cache: "no-store" }); return r.ok ? await r.json() : null; } catch (err) { return null; }
}

/** Local server: poll news.json. Static hosting (GitHub Pages): poll version.json, hide the update button. */
async function startAutoUpdate() {
  renderAge();
  setInterval(renderAge, 60 * 1000);
  if (MODE === "server") {
    newsEvery = CONFIG.news_every_min || 0;
    if (newsEvery) { await pollNews(); setInterval(pollNews, 60 * 1000); }
    else newsMeta();
    return;
  }
  if (MODE === "static") {
    newsEvery = CONFIG.auto_every_min || 30;
    newsMeta();
    await pollVersion();
    setInterval(pollVersion, 2 * 60 * 1000);
  }
}

const GROUPS = [
  { key: "holders", who: "Holders", signal: "H1", series: "mvrv", ref: 1,
    state: (g) => ({ "underwater: average coin below its cost basis": "Average coin is under water", "moderate profit": "Sitting on a moderate profit",
      "large profit": "Sitting on a large profit", "extreme profit": "Sitting on an extreme profit" })[g.label] || g.label,
    val: (g) => [g.mvrv.toFixed(2), "MVRV"], pct: (g) => g.mvrv_pct, pctText: "profit vs history" },
  { key: "exchanges", who: "Exchanges", signal: "E1", series: "exchange_share",
    state: (g) => (g.chg30_share_of_supply < 0 ? "Coins leaving exchanges (accumulation)" : "Coins moving onto exchanges (distribution)"),
    val: (g) => [(g.exchange_supply_btc / 1e6).toFixed(2) + "M", `${pct(g.exchange_share, 1)} of supply`], pct: (g) => g.pct, pctText: "30-day inflow vs history" },
  { key: "miners", who: "Miners", signal: "M1", series: "puell", ref: 1,
    state: (g) => (g.puell > 1.5 ? "Earning well above normal" : g.puell < 0.7 ? "Under revenue pressure" : "Earning about normal") + (g.hash_ribbon < 0 ? ", hash rate falling" : ""),
    val: (g) => [g.puell.toFixed(2), "Puell"], pct: (g) => g.puell_pct, pctText: "revenue vs history" },
  { key: "network", who: "Network", signal: "N1", series: "active_addr_growth", ref: 0,
    state: (g) => (g.active_addr_growth >= 0 ? "Use above its yearly average" : "Use below its yearly average"),
    val: (g) => [signed(g.active_addr_growth, 1), "active addr."], pct: (g) => 1 - g.pct_N1, pctText: "activity vs history" },
];
function renderParticipants() {
  const P = D.participants, box = $("#groups");
  if (!P || P.error) { box.replaceChildren(h("p", { class: "supply-line" }, emptyMsg(`On-chain data could not be loaded: ${P ? P.error : "missing"}.`))); return; }
  $("#part-meta").textContent = `On-chain, ${longDate(parseDay(P.asof))}`;
  const sx = P.series.dates.map(parseDay);
  box.replaceChildren();
  for (const cfg of GROUPS) {
    const g = P.groups[cfg.key];
    const [v, vl] = cfg.val(g);
    const p = Math.max(0, Math.min(1, cfg.pct(g)));
    const spark = h("div", { class: "chart spark" });
    const ver = P.verdicts[cfg.signal];
    const bar = h("div", { class: "pct", role: "img", "aria-label": `${pct(p)} percentile, ${cfg.pctText}` }, h("b"));
    bar.firstChild.style.left = (p * 100).toFixed(1) + "%";
    box.append(h("div", { class: "grp" },
      h("div", { class: "who" }, cfg.who),
      h("div", { class: "val" }, v, h("small", {}, vl)),
      h("div", { class: "state" }, cfg.state(g)),
      h("div", { class: "row2" }, h("div", {}, bar, h("div", { class: "pct-label" }, `${ordinal(Math.round(p * 100))} percentile, ${cfg.pctText}`)), spark),
      h("div", { class: "foot-line" }, ver ? chipFor(ver.verdict) : null,
        h("span", {}, ver ? (ver.verdict === "WEAK" ? "weak link to the next 1-3 months, likely a long-term trend" : ver.verdict === "INFORMATIVE" ? "linked to the next 1-3 months" : "no tested link to the next 1-3 months") : "not tested"))));
    chart(spark, () => ({
      x: sx, compact: true, hover: false, label: `${cfg.who}, four years`,
      series: [{ name: cfg.who, values: P.series[cfg.series], color: token("--cyan"), width: 1 }],
      refY: cfg.ref != null ? [{ y: cfg.ref }] : [],
    }));
  }
  const s = P.groups.supply;
  box.append(h("p", { class: "supply-line" }, `Supply: ${Math.round(s.supply_btc).toLocaleString("en-US")} BTC mined, ${Math.round(s.remaining_to_cap_btc).toLocaleString("en-US")} left. New coins add ${pct(s.inflation_ann, 2)} a year. ` +
    (D.etf ? `Spot ETFs: ${D.etf.net_30d_usd_m >= 0 ? "+" : MINUS}$${Math.abs(D.etf.net_30d_usd_m).toFixed(0)}m over 30 days.` : "ETF flows, futures positioning and holder age groups are not covered (no free source).")));
}

/* ---------- overview ---------- */
const lastIdx = (arr) => { for (let i = arr.length - 1; i >= 0; i--) if (arr[i] != null) return i; return -1; };
const rankPct = (arr, v) => { const xs = arr.filter((x) => x != null); return v == null || !xs.length ? null : xs.filter((x) => x <= v).length / xs.length; };
const pts = (d) => (d == null ? "n/a" : `${d > 0 ? "+" : d < 0 ? MINUS : ""}${Math.abs(d * 100).toFixed(1)} pts`);
function renderOverview() {
  const mk = D.market, n = D.now, rk = n.risk;
  const i = lastIdx(mk.price), w = i - 7, y = i - 1;
  const px = mk.price[i], pw = mk.price[w], py = mk.price[y];
  const pvr = (j) => (mk.realized[j] != null && mk.price[j] != null ? mk.price[j] / mk.realized[j] - 1 : null);
  $("#ov-meta").textContent = `Daily close, ${longDate(parseDay(mk.dates[i]))}`;
  const ma = mk.ma200[i], maY = mk.ma200[y];
  const lines = [
    [`Closed at `, h("b", {}, usd$(px)), ` on ${longDate(parseDay(mk.dates[i]))}: ${signed(px / py - 1)} on the day, ${signed(px / pw - 1)} on the week.`],
    ma == null ? null : [`${px < ma ? "Still " : "Now "}`, h("b", {}, `${pct(Math.abs(px / ma - 1))} ${px < ma ? "below" : "above"}`),
      ` the 200-day average (${usd$(ma)}), which ${ma < maY ? "fell" : "rose"} ${usd$(Math.abs(ma - maY))} since the day before.`],
    pvr(i) == null ? null : [`Holders sit `, h("b", {}, `${pct(Math.abs(pvr(i)))} ${pvr(i) >= 0 ? "above" : "below"}`),
      ` their average cost (${usd$(mk.realized[i])}), ${pvr(i) < pvr(w) ? "down" : "up"} from ${pct(pvr(w))} a week earlier.`],
  ].filter(Boolean);
  $("#ov-changes").replaceChildren(...lines.map((parts) => h("li", {}, ...parts)));

  const holders = D.participants && D.participants.groups ? D.participants.groups.holders : null;
  const cards = [
    { k: "BTC daily close", v: usd$(px), chg: signed(px / pw - 1), dir: dirClass(px - pw), p: rankPct(mk.price, px), pt: "of closes since 2014" },
    { k: "From highest close", v: neg(pct(mk.drawdown[i])), chg: pts(mk.drawdown[i] - mk.drawdown[w]), dir: dirClass(mk.drawdown[i] - mk.drawdown[w]),
      p: rankPct(mk.drawdown, mk.drawdown[i]), pt: "of days since 2014 (low = deeper fall)", sub: `Highest close ${usd$(n.ath)}` },
    { k: "30-day volatility", v: pct(mk.vol30[i]), chg: pts(mk.vol30[i] - mk.vol30[w]), dir: "", p: rk.vol_pct_2y, pt: "of the past two years", sub: "Annualised over 365 days" },
    { k: "Price vs realized", v: pvr(i) == null ? "n/a" : signed(pvr(i), 0), chg: pvr(i) == null || pvr(w) == null ? "n/a" : pts(pvr(i) - pvr(w)),
      dir: pvr(i) == null || pvr(w) == null ? "" : dirClass(pvr(i) - pvr(w)), p: holders ? holders.mvrv_pct : null, pt: "of days since 2010 (MVRV)",
      sub: mk.realized[i] == null ? "On-chain data unavailable" : `Realized price ${usd$(mk.realized[i])}` },
  ];
  $("#ov-cards").replaceChildren(...cards.map((c) => {
    const bar = h("div", { class: "pct", role: "img", "aria-label": `${pctLabel(c.p)} percentile ${c.pt}` }, h("b"));
    if (c.p == null) bar.firstChild.hidden = true; else bar.firstChild.style.left = (Math.max(0, Math.min(1, c.p)) * 100).toFixed(1) + "%";
    return h("div", { class: "ov-card" },
      h("div", { class: "k" }, c.k),
      h("div", { class: "v" }, c.v),
      h("div", { class: "c " + c.dir }, `7d ${c.chg}`),
      bar,
      h("div", { class: "p" }, c.p == null ? "Percentile n/a" : `${pctLabel(c.p)} percentile ${c.pt}`),
      c.sub ? h("div", { class: "s" }, c.sub) : null);
  }));
}

function renderRail() {
  const a = D.analysis, n = D.now;
  $("#rail-ai").replaceChildren(...(a ? [
    h("div", { class: "ai-head" }, h("span", { class: "stance " + a.stance }, a.stance),
      h("span", { class: "source-tag " + (a.source === "claude" ? "claude" : "") }, a.source === "claude" ? `AI · ${a.model || "Claude"}` : "Rules, not AI")),
    n.conditions ? h("p", { class: "ai-cond" }, h("b", {}, "Conditions: "), n.conditions) : null,
    h("p", {}, a.headline),
  ] : [h("p", {}, "No analysis yet.")]));

  const V = D.valuation;
  if (!V || V.error) $("#rail-val").replaceChildren(h("p", {}, "Valuation data unavailable."));
  else {
    const trio = VAL_CARDS.map((c) => {
      const card = V.cards[c.key] || {};
      return h("div", {}, c.name, h("b", {}, card.value == null ? "n/a" : c.fmt(card.value)), `${pctLabel(card.pct)} pct`);
    });
    const allNone = V.verdicts && Object.values(V.verdicts).every((x) => x === "NONE");
    $("#rail-val").replaceChildren(h("div", { class: "trio" }, trio),
      h("p", {}, V.verdicts ? chipFor(allNone ? "NONE" : "WEAK") : h("span", { class: "chip none" }, "NOT TESTED"),
        " One view, not three: these readings move together" + (allNone ? " and showed no tested link to the next 1-3 months." : ".")));
  }

  const items = ((D.news && D.news.items) || []).slice(0, 3);
  $("#rail-news").replaceChildren(...(items.length ? items.map((it) => h("li", {},
    h("span", { class: "t" }, hhmm(it.published)),
    h("span", {}, h("a", { href: it.link, target: "_blank", rel: "noopener noreferrer" }, it.title), h("small", {}, it.source)))) : [h("li", {}, "No headlines loaded.")]));

  const ev = D.evidence;
  if (!ev || !ev.strategies) $("#rail-ev").replaceChildren(h("p", {}, "Test results not found."));
  else {
    const passed = ev.strategies.filter((s) => s.verdict.startsWith("PASS")).length;
    const sig = ev.signals || [];
    const inf = sig.filter((s) => s.verdict === "INFORMATIVE").length;
    $("#rail-ev").replaceChildren(h("p", {}, h("b", {}, `${passed} of ${ev.strategies.length}`), " trading rules passed. ",
      h("b", {}, `${inf} of ${sig.length}`), ` signal tests cleared the pre-registered bar (${sig.filter((s) => s.verdict === "WEAK").length} weak). Tested 2015 to 2025 with costs and a one-day delay.`));
  }
}

/* ---------- cycle valuation ---------- */
const VAL_CARDS = [
  { key: "mvrv", name: "MVRV", fmt: (v) => v.toFixed(2) },
  { key: "mvrv_z", name: "MVRV Z-score", fmt: (v) => v.toFixed(2) },
  { key: "price_cvdd", name: "Price / CVDD", fmt: (v) => v.toFixed(2) + "×" },
];
const BITVIEW_CREDIT = () => [
  "Data: ", h("a", { href: "https://bitview.space", target: "_blank", rel: "noopener" }, "Bitview (bitview.space)"), ", ",
  h("a", { href: "https://creativecommons.org/licenses/by/4.0/", target: "_blank", rel: "noopener" }, "CC BY 4.0"),
  ". Percentiles computed by us.",
];
const valChip = (v) => (v ? chipFor(v) : h("span", { class: "chip none" }, "NOT TESTED"));
const valNote = (v) => (!v ? "" : v === "INFORMATIVE" ? "linked to the next 1-3 months" : v === "WEAK" ? "weak link to the next 1-3 months" : "no tested link to the next 1-3 months");
function renderValuation() {
  const V = D.valuation, box = $("#val-body");
  if (!V || V.error) {
    $("#val-meta").textContent = "";
    box.replaceChildren(h("p", { class: "val-empty" }, "Valuation data unavailable."));
    return;
  }
  $("#val-meta").textContent = V.stale ? `Cached, data to ${longDate(parseDay(V.asof))}` : `Daily, ${longDate(parseDay(V.asof))}`;
  const cards = VAL_CARDS.map((c) => {
    const card = V.cards[c.key] || {};
    const p = card.pct;
    const bar = h("div", { class: "pct", role: "img", "aria-label": `${pctLabel(p)} percentile since 2010` }, h("b"));
    if (p == null) bar.firstChild.hidden = true; else bar.firstChild.style.left = (Math.max(0, Math.min(1, p)) * 100).toFixed(1) + "%";
    const chg = card.chg7d;
    return h("div", { class: "val-card" },
      h("div", { class: "who" }, c.name),
      h("div", { class: "v" }, card.value == null ? "n/a" : c.fmt(card.value),
        h("small", { class: dirClass(chg) }, chg == null ? "7d n/a" : `7d ${chg > 0 ? "+" : chg < 0 ? MINUS : ""}${Math.abs(chg).toFixed(2)}`)),
      bar,
      h("div", { class: "pct-label" }, p == null ? "Percentile n/a" : `${pctLabel(p)} percentile since 2010`),
      h("div", { class: "foot-line" }, valChip(V.verdicts && V.verdicts[c.key]),
        h("span", {}, valNote(V.verdicts && V.verdicts[c.key]))));
  });
  const zc = h("div", { class: "chart", id: "val-chart" });
  box.replaceChildren(
    h("p", { class: "val-note" }, "These three readings move together (rank correlation 0.91 to 0.995, 2015 to 2025). Read them as one view."),
    h("div", { class: "val-cards" }, cards),
    h("div", { class: "val-chart-wrap" }, h("div", { class: "mini-head" }, `MVRV Z-score since ${V.series.dates[0].slice(0, 4)} (2010 left out: too few days for a stable spread)`), zc),
    h("p", { class: "val-credit" }, BITVIEW_CREDIT()),
  );
  const xs = V.series.dates.map(parseDay);
  chart(zc, () => ({
    x: xs, yFmt: (v) => v.toFixed(1), label: "MVRV Z-score",
    series: [{ name: "MVRV Z", values: V.series.mvrv_z, color: token("--cyan"), width: 1.2, fmt: (v) => (v == null ? "n/a" : v.toFixed(2)) }],
    refY: [{ y: 0, label: "0" }],
  }));
}

function renderMC() {
  const S = D.scenarios;
  if (!S.fans[scenario]) scenario = "base";
  $("#scenario").replaceChildren(...Object.keys(S.fans).map((k) => {
    const b = h("button", { type: "button", "aria-pressed": String(k === scenario) }, CASES[k] || k);
    b.addEventListener("click", () => { scenario = k; renderMC(); renderScenarios(); });
    return b;
  }));
  const caseVol = S.summary[scenario] && S.summary[scenario].target_vol != null ? S.summary[scenario].target_vol : S.vol_anchor;
  $("#mc-meta").textContent = `${S.fans[scenario].p50.length - 1} days · vol ${pct(caseVol)}`;
  legend($("#fan-legend"), [
    { name: "Past year", color: token("--price") }, { name: "Median path", color: token("--model") },
    { name: "Middle 50%", color: token("--model-a"), area: true }, { name: "90% of paths", color: token("--model-b"), area: true },
  ]);
  const mk = D.market, histN = 365;
  const hx = mk.dates.slice(-histN).map(parseDay), hp = mk.price.slice(-histN);
  const fx = S.dates.map(parseDay);
  const xs = hx.concat(fx.slice(1));
  const pad = (arr) => new Array(hx.length - 1).fill(null).concat(arr);
  chart($("#fan-chart"), () => {
    const f = S.fans[scenario];
    return {
      x: xs, yLog: true, yFmt: usdShort, label: `${CASES[scenario]} case, simulated 12-month price range`,
      vlines: [{ x: fx[0], label: "TODAY" }],
      series: [
        { name: "Price", values: hp.concat(new Array(fx.length - 1).fill(null)), color: token("--price"), width: 1.4, fmt: usd$ },
        { name: "Median", values: pad(f.p50), color: token("--model"), width: 1.6, fmt: usd$ },
      ],
      bands: [
        { name: "90% range", lo: pad(f.p5), hi: pad(f.p95), color: token("--model-b") },
        { name: "Middle 50%", lo: pad(f.p25), hi: pad(f.p75), color: token("--model-a") },
      ],
    };
  });
}

function renderScenarios() {
  const S = D.scenarios;
  table($("#scenario-table"), ["Case", "Median", "90% range", "Falls 30%", "Ends lower"],
    Object.entries(S.summary).map(([k, s]) => ({
      sel: k === scenario,
      cells: [h("span", {}, CASES[k] || k, h("span", { class: "sub" }, `trend ${signed(Math.exp(S.assumptions[k].drift) - 1, 0)}/yr`)),
        usd(s.p50_price), `${usdShort(s.p5_price)}–${usdShort(s.p95_price)}`, pct(s.prob_dd_30), pct(s.prob_below_start)],
    })));
  const F = S.assumptions.fundamentals, box = $("#drivers");
  if (!F || !F.components) { box.replaceChildren(h("p", { class: "supply-line" }, "Fundamentals case unavailable without on-chain data.")); return; }
  const maxAbs = Math.max(0.12, ...F.components.map((c) => Math.abs(c.tilt)));
  box.replaceChildren(h("h3", {}, "Fundamental drivers"),
    ...F.components.flatMap((c) => {
      const b = h("b", { class: c.tilt >= 0 ? "pos" : "neg" });
      const w = (Math.abs(c.tilt) / maxAbs) * 50;
      b.style.width = w + "%";
      b.style.left = c.tilt >= 0 ? "50%" : (50 - w) + "%";
      return [h("div", { class: "drv" }, h("span", {}, c.name), h("div", { class: "track" }, b), h("span", { class: "t " + dirClass(c.tilt) }, (c.tilt >= 0 ? "+" : MINUS) + Math.abs(c.tilt * 100).toFixed(1))),
        h("div", { class: "drv-why" }, c.why)];
    }),
    h("div", { class: "drv-total" }, h("span", {}, `Base trend ${(F.base_drift * 100).toFixed(0)} + tilt ${(F.tilt * 100).toFixed(1)} = `), h("span", { class: dirClass(F.tilt) }, `${(F.drift * 100).toFixed(1)} log pts/yr`)),
    h("p", { class: "drv-why" }, "Tilts are judgment-based weights, capped at ±25 points. On-chain readings showed no tested timing edge on their own."));
}

function renderRisk() {
  const rk = D.now.risk;
  const row = (k, v, sub) => h("tr", {}, h("th", { scope: "row" }, k), h("td", {}, v, sub ? h("small", {}, sub) : null));
  $("#risk-table").replaceChildren(h("tbody", {},
    row("Bad day, 1 in 20", neg(pct(-rk.var95_1d_hist_365, 1)), "past year, price fall"),
    row("Average of those days", neg(pct(-rk.cvar95_1d_hist_365, 1))),
    row("Bad day, 1 in 100 (past year)", neg(pct(-rk.var99_1d_hist_365, 1)), "historical"),
    row("Same, tail formula", neg(pct(-rk.var99_1d_cf_365, 1)),
      `${rk.var99_breaches_365} day${rk.var99_breaches_365 === 1 ? "" : "s"} worse`),
    row("Fast volatility (EWMA)", pct(rk.vol_ewma)),
    row("Risk score", `${Math.round(rk.risk_score)} / 100`, "describes, does not predict")));
  const mk = D.market, i0 = Math.max(0, mk.dates.length - 4 * 365);
  const vol = mk.vol30.slice(i0);
  const sorted = vol.filter((v) => v != null).sort((a, b) => a - b);
  const med = sorted[Math.floor(sorted.length / 2)];
  chart($("#vol-chart"), () => ({
    x: mk.dates.slice(i0).map(parseDay), yFmt: (v) => pct(v), label: "30-day volatility, four years",
    series: [{ name: "Volatility", values: vol, color: token("--cyan"), width: 1.1 }],
    refY: [{ y: med, label: `MEDIAN ${pct(med)}` }],
  }));
}

function renderCycles() {
  const C = D.cycles, cy = D.now.cycle;
  $("#cycle-meta").textContent = `Day ${cy.day}: ${cy.multiple.toFixed(2)}× · ` + Object.entries(cy.prior).map(([k, v]) => `${k} was ${v.toFixed(2)}×`).join(" · ");
  const colors = { 2016: token("--dim"), 2020: token("--model"), 2024: token("--price") };
  const keys = Object.keys(C.paths);
  legend($("#cycle-legend"), keys.map((k) => ({ name: `${k} halving`, color: colors[k] || token("--text-2") })));
  chart($("#cycle-chart"), () => ({
    x: C.days, xType: "num", xFmt: (d) => `Day ${Math.round(d)}`, yLog: true,
    yFmt: (v) => (Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v >= 1 ? v.toFixed(1) : v.toFixed(2)) + "×",
    label: "Price relative to halving day", vlines: [{ x: cy.day, label: "TODAY" }], refY: [{ y: 1 }],
    series: keys.map((k) => ({ name: k, values: C.paths[k], color: colors[k] || token("--text-2"), width: k === "2024" ? 1.7 : 1.2 })),
  }));
  table($("#cycle-table"), ["Halving", "Peak", "Days", "Worst fall"],
    C.stats.map((s) => ({ cells: [s.halving.slice(0, 4), `${s.peak_multiple.toFixed(1)}×`, s.days_to_peak.toLocaleString("en-US"),
      h("span", { class: "down" }, neg(pct(s.max_drawdown)) + (s.complete ? "" : "*"))] })));
  const cur = C.stats[C.stats.length - 1];
  $("#cycle-note").textContent = `Peak is the highest price within each cycle as a multiple of the halving-day price. ` +
    `* The current cycle is not finished: its peak so far came ${cur.days_to_peak} days in, and price now sits ` +
    `${neg(pct(D.now.cycle.multiple / cur.peak_multiple - 1))} below it. Earlier cycles peaked higher, but three cycles are too few to call a pattern.`;
}

const RULES = { S1: "Hold only above 200-day avg", S2: "Hold only if risk score < 60", S3: "Scale to 40% volatility" };
const SIGNALS = { M1: "Miner revenue (Puell)", M2: "Hash rate slowing", E1: "Coins onto exchanges", H1: "Holder profit (MVRV)",
  N1: "Address activity falling", N2: "Funded-address growth slowing", P0: "Combined score",
  V1: "MVRV Z-score", V2: "Price / CVDD" };
function renderEvidence() {
  const ev = D.evidence, box = $("#evidence");
  if (!ev || !ev.strategies) { box.replaceChildren(h("p", { class: "supply-line" }, emptyMsg("Backtest results not found. Run the phase scripts."))); return; }
  const passed = ev.strategies.filter((s) => s.verdict.startsWith("PASS")).length;
  const inf = (ev.signals || []).filter((s) => s.verdict === "INFORMATIVE").length;
  const kids = [h("p", { class: "ev-summary" }, h("b", {}, `${passed} of ${ev.strategies.length} trading rules passed. `),
    `${inf} of ${(ev.signals || []).length} on-chain and valuation signal tests were informative. Buy and hold fell as far as ${neg(pct(ev.b0_maxdd))}; no rule cut that by the required 30% while beating a no-timing twin.`)];
  const t1 = h("table", { class: "grid-table" });
  table(t1, ["Rule", "Result", "Extra return/yr", "Worst fall"], ev.strategies.map((s) => ({
    cells: [RULES[s.id] || s.id,
      s.failed != null && s.verdict === "FAIL" ? h("span", { class: "chip fail" }, `Failed ${s.failed} of 5`) : chipFor(s.verdict),
      h("span", { class: dirClass(s.excess) }, signed(s.excess), h("span", { class: "sub" }, `90%: ${signed(s.excess_ci[0])} to ${signed(s.excess_ci[1])}`)),
      neg(pct(s.maxdd))],
  })));
  kids.push(h("div", { class: "ev-block" }, h("h3", {}, "Trading rules"), t1));
  if (ev.signals) {
    const best = {};
    for (const s of ev.signals) if (!best[s.id] || (s.verdict !== "NONE" && best[s.id].verdict === "NONE")) best[s.id] = s;
    const t2 = h("table", { class: "grid-table" });
    table(t2, ["Signal", "Best horizon", "Top minus bottom fifth", "Result"], Object.values(best).map((s) => ({
      cells: [SIGNALS[s.id] || s.id, `${s.horizon}d`, h("span", {}, signed(s.diff), h("span", { class: "sub" }, `90%: ${signed(s.ci[0])} to ${signed(s.ci[1])}`)), chipFor(s.verdict)],
    })));
    kids.push(h("div", { class: "ev-block" }, h("h3", {}, "On-chain and valuation signals"), t2));
  }
  if (ev.holdout) {
    const t3 = h("table", { class: "grid-table" });
    const name = (s) => s.startsWith("B0") ? "Buy and hold" : s.startsWith("B1") ? `No-timing twin of ${s.match(/S\d/)[0]}` : RULES[s] || s;
    table(t3, ["Final year, run once", "Return", "Worst fall", "Avg invested"], ev.holdout.map((r) => ({
      cells: [name(r.series), h("span", { class: dirClass(r.cagr) }, signed(r.cagr)), neg(pct(r.maxdd)), pct(r.exposure)],
    })));
    kids.push(h("div", { class: "ev-block" }, t3));
  }
  box.replaceChildren(...kids);
}

function renderAll() {
  renderTop(); renderTape(); renderOverview(); renderRail(); renderPrice(); renderQuote(); renderAI(); renderNews(); renderParticipants();
  renderValuation(); renderMC(); renderScenarios(); renderRisk(); renderCycles(); renderEvidence();
  const foot = `Sources: ${D.meta.sources.join("; ")}; news from ${Object.keys((D.news && D.news.status) || {}).join(", ")}. Built ${D.meta.generated}. Commentary and ranges, not investment advice.`;
  $("#foot").replaceChildren(foot, ...(D.valuation && !D.valuation.error ? [" Valuation values derived from Bitview. ", ...BITVIEW_CREDIT()] : []));
}

/* ---------- data and controls ---------- */
async function load() {
  const res = await fetch("data.json", { cache: "no-store" });
  if (!res.ok) throw new Error(`data.json returned ${res.status}`);
  D = await res.json();
  renderAll();
}
function status(msg, isError = false) {
  const s = $("#status");
  s.textContent = msg; s.classList.toggle("error", isError); s.hidden = !msg;
}
async function refresh() {
  const btn = $("#refresh");
  btn.disabled = true; btn.textContent = "Updating";
  status("Downloading prices, on-chain data and news, then rebuilding the analysis. This can take a minute.");
  try {
    const res = await fetch("api/refresh", { method: "POST" });
    const body = await res.json().catch(() => ({}));
    if (!res.ok || !body.ok) throw new Error(body.error || `The server returned ${res.status}.`);
    await load();
    status(`Updated. Prices run to ${longDate(parseDay(body.asof))}.`);
    setTimeout(() => status(""), 6000);
  } catch (err) {
    const offline = err instanceof TypeError || location.protocol === "file:";
    status(offline ? "Updating needs the local server. Start it with: python scripts/serve_dashboard.py"
      : `Update failed. ${err.message} The screen still shows the previous data.`, true);
  } finally {
    btn.disabled = false; btn.textContent = "Update data";
  }
}
function tick() { $("#clock").textContent = new Date().toLocaleTimeString("en-GB", { timeZone: TZ }) + " " + TZ_LABEL[TZ]; }
function setTZ(tz) {
  TZ = tz;
  try { localStorage.setItem("tz", tz === "UTC" ? "UTC" : "WIB"); } catch (e) { /* private window: keep for this visit */ }
  document.querySelectorAll("#tz button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.tz === tz)));
  tick();
  if (D) { renderNews(); renderRail(); }
}

/* ---------- tabs ---------- */
const TABS = ["overview", "risk", "onchain", "scenarios", "evidence", "news"];
function setTab(name, focus = false) {
  if (!TABS.includes(name)) name = "overview";
  const grid = $("#grid");
  grid.dataset.active = name;
  for (const el of grid.children) if (el.dataset.tab) el.hidden = el.dataset.tab !== name;
  for (const a of document.querySelectorAll("#tabs a")) {
    if (a.dataset.tab === name) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  }
  // charts drawn while their tab was hidden have no size yet: draw them now
  for (const [box, render] of charts) {
    const host = box.isConnected ? box.closest("[data-tab]") : null;
    if (host && !host.hidden) render();
  }
  if (focus) window.scrollTo({ top: 0 });
}
function tabFromHash() { return (location.hash || "#overview").slice(1); }

function wire() {
  $("#refresh").addEventListener("click", refresh);
  for (const b of document.querySelectorAll("#tz button")) b.addEventListener("click", () => setTZ(b.dataset.tz));
  setTZ(TZ);
  window.addEventListener("hashchange", () => {
    const t = tabFromHash();
    if (TABS.includes(t)) setTab(t, true);
  });
  setTab(TABS.includes(tabFromHash()) ? tabFromHash() : "overview");
  for (const a of document.querySelectorAll("[data-jump]")) a.addEventListener("click", (e) => {
    e.preventDefault();
    const el = document.getElementById(a.dataset.jump);
    if (el) el.scrollIntoView({ behavior: "smooth", block: "start" });
  });
  for (const b of document.querySelectorAll("#range button")) b.addEventListener("click", () => {
    rangeYears = +b.dataset.years;
    document.querySelectorAll("#range button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    charts.get($("#price-chart"))(); charts.get($("#dd-chart"))();
  });
  for (const b of document.querySelectorAll("#news-filter button")) b.addEventListener("click", () => {
    newsKind = b.dataset.kind;
    document.querySelectorAll("#news-filter button").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
    renderNews();
  });
  for (const b of document.querySelectorAll(".help")) b.addEventListener("click", () => {
    const panel = $("#help-" + b.dataset.help);
    const open = b.getAttribute("aria-expanded") !== "true";
    b.setAttribute("aria-expanded", String(open)); panel.hidden = !open;
  });
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") document.querySelectorAll('.help[aria-expanded="true"]').forEach((b) => b.click());
  });
  tick(); setInterval(tick, 1000);
}

wire();
detectMode().then(() => {
  if (MODE !== "server") $("#refresh").hidden = true;
  return load();
}).then(startAutoUpdate).catch((err) => {
  status(MODE === "server" ? `The dashboard data could not be loaded: ${err.message}.`
    : "No data yet. Check back later.", true);
});
