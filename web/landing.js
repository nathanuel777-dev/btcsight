"use strict";
/* Landing page: open the waitlist when a Buttondown address is configured, and keep the
   proof numbers in step with the published test results. The static text is the fallback. */

const $ = (s) => document.querySelector(s);
const MINUS = "−";

async function getJSON(url) {
  try {
    const res = await fetch(url, { cache: "no-store" });
    return res.ok ? await res.json() : null;
  } catch (e) { return null; }
}

function setupWaitlist(cfg) {
  const form = $("#waitlist"), email = $("#w-email"), btn = $("#w-btn"), note = $("#w-note");
  const url = cfg && typeof cfg.waitlist_url === "string" && /^https:\/\/buttondown\.com\/[A-Za-z0-9/_.\-]+$/.test(cfg.waitlist_url)
    ? cfg.waitlist_url : null;
  if (!url) {
    email.disabled = true; btn.disabled = true;
    note.textContent = "Waitlist opens soon. The dashboard is free to use now.";
    return;
  }
  form.action = url;
  email.disabled = false; btn.disabled = false;
  note.textContent = "Stored by Buttondown. Unsubscribe from any email.";
  // the form posts to Buttondown in a new tab; only that tab knows whether it worked
  form.addEventListener("submit", () => { note.textContent = "Finish signing up in the new tab."; });
}

function fillNumbers(d) {
  if (!d || !d.evidence) return;
  const ev = d.evidence;
  if (ev.strategies && ev.strategies.length) {
    const passed = ev.strategies.filter((s) => String(s.verdict).startsWith("PASS")).length;
    $("#p-rules").textContent = `${passed} of ${ev.strategies.length}`;
  }
  if (ev.signals && ev.signals.length) {
    const inf = ev.signals.filter((s) => s.verdict === "INFORMATIVE").length;
    const weak = ev.signals.filter((s) => s.verdict === "WEAK").length;
    $("#p-signals").textContent = `${inf} of ${ev.signals.length}`;
    $("#p-weak").textContent = `${weak} weak, ${ev.signals.length - inf - weak} with no link`;
  }
  const c2020 = d.cycles && d.cycles.stats ? d.cycles.stats.find((r) => String(r.halving).startsWith("2020")) : null;
  if (c2020 && c2020.max_drawdown != null) $("#p-2020").textContent = `${MINUS}${Math.round(Math.abs(c2020.max_drawdown) * 100)}%`;
  if (d.meta && d.meta.asof) $("#l-asof").textContent = `Figures from the daily close of ${d.meta.asof}.`;
}

getJSON("config.json").then(setupWaitlist);
getJSON("data.json").then(fillNumbers);
