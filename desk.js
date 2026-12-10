"use strict";

const api = window.StrataApi;
const model = window.StrataModel;
const el = id => document.getElementById(id);
const symbols = ["INFY.NS", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"];
const params = new URLSearchParams(location.search);
const view = ["judge", "portfolio"].includes(params.get("view")) ? params.get("view") : "research";
let symbol = (params.get("symbol") || symbols[0]).toUpperCase();
let snapshot, snapshotError, market, reviewResult, replay, excluded, chartRange = 60;
let sourceTrigger;
const verifiedPassages = {
  "INFY-Q2-REVENUE": {
    page: "33",
    passage: "delivered $5,145 million in Q2 revenues, year on year growth of 1.5%",
  },
  "INFY-Q2-MARGIN": { page: "33", passage: "Operating margin was stable at 21.0%." },
};

const pct = value => Number.isFinite(value) ? model.formatPercent(value) : "Unavailable";
const text = (id, value) => { if (el(id)) el(id).textContent = value; };
const node = (tag, value, className) => {
  const item = document.createElement(tag);
  if (value != null) item.textContent = value;
  if (className) item.className = className;
  return item;
};
const active = () => snapshot?.symbol === symbol ? snapshot : null;
const baseline = () => active()?.forecast;
const stamp = value => new Intl.DateTimeFormat("en-IN", {
  dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata",
}).format(new Date(value)) + " IST";
function deskURL(tab) {
  const query = new URLSearchParams();
  if (tab !== "research") query.set("view", tab);
  if (symbol !== (snapshot?.symbol || symbols[0])) query.set("symbol", symbol);
  return "/desk" + (query.size ? "?" + query : "");
}
function sourceButton(id, record, label = id) {
  const button = node("button", label, "source-button");
  button.type = "button";
  button.onclick = () => openSource(button, id, record);
  return button;
}
function openSource(button, id, record) {
  sourceTrigger = button;
  const company = record.symbol || active()?.symbol;
  const issuer = { "INFY.NS": "Infosys", "TCS.NS": "Tata Consultancy Services", "RELIANCE.NS": "Reliance Industries" }[company];
  const publisher = record.publisher || (record.kind === "issuer_filing" ? issuer :
    id.startsWith("RBI-") ? "Reserve Bank of India" : id.startsWith("PRICE-") ? snapshot?.evaluation?.provider : "Strata research");
  const title = node("h2", record.title || (id.startsWith("RBI-") ? "Monetary Policy Statement 2026–27 · December MPC resolution" :
    record.kind === "issuer_filing" ? publisher + " Q2 FY27 results" : id));
  title.id = "evidence-title";
  const verified = record.url?.includes("/2026/outcome-board-meeting23oct2026.pdf") && verifiedPassages[id];
  const passage = record.passage || verified?.passage;
  const label = passage ? "Original passage" : record.kind === "issuer_filing" ? "Exact curated wording used by the verifier" : "Recorded evidence";
  const content = el("evidence-content");
  content.replaceChildren(node("p", id, "eyebrow"), title, node("p", label, "meta"),
    node("blockquote", passage || record.excerpt || record.text),
    node("p", [company, publisher, record.published, record.locator].filter(Boolean).join(" · ")));
  if (verified) {
    const original = node("a", "Verbatim excerpt · page " + verified.page);
    original.href = record.url.split("#")[0] + "#page=" + verified.page;
    content.append(original);
  }
  for (const [url, title] of [[record.url, "Open original source ↗"], [record.benchmark_url, "Open benchmark source ↗"]]) {
    if (!url || !/^https:\/\//i.test(url)) continue;
    const link = node("a", title);
    link.href = url;
    link.target = "_blank";
    link.rel = "noopener noreferrer";
    const row = node("p");
    row.append(link);
    content.append(row);
  }
  el("evidence").showModal();
}
el("close-evidence").onclick = () => el("evidence").close();
el("evidence").addEventListener("close", () => sourceTrigger?.focus());

function chart() {
  const slot = el("chart");
  if (!slot) return;
  const rows = (market?.history || []).slice(-chartRange);
  const hasHistory = rows.length >= 2;
  el("chart-range").hidden = !hasHistory;
  el("chart-legend").hidden = !hasHistory;
  if (!hasHistory) {
    if (!market) {
      slot.replaceChildren(node("div", "Loading market history…", "empty"));
      return;
    }
    const records = active()?.evidence || {};
    const periods = [["PRICE-10", "10-session source ↗"], ["PRICE-60", "60-session source ↗"]]
      .filter(([id]) => records[id]?.excerpt);
    const summary = node("div", null, "chart-summary");
    summary.append(node("p", "Daily chart history isn’t available on this deployment.", "meta"));
    if (periods.length) {
      summary.append(node("p", "Published historical comparisons"));
      for (const [id, label] of periods) {
        const record = records[id];
        const row = node("p", record.excerpt + (record.published ? " As of " + record.published + ". " : " "));
        row.append(sourceButton(id, record, label));
        summary.append(row);
      }
    } else {
      summary.append(node("p", "No verified historical comparison for " + symbol + "."));
    }
    slot.replaceChildren(summary);
    return;
  }
  const canvas = node("canvas");
  canvas.width = 1120;
  canvas.height = 460;
  canvas.tabIndex = 0;
  canvas.setAttribute("aria-label", "Normalized daily closes. Use left and right arrow keys to inspect trading dates.");
  const series = [1, 2].map(i => rows.map(row => 100 * row[i] / rows[0][i]));
  const last = rows.at(-1);
  const summary = `${rows[0][0]} to ${last[0]} · ${rows.length} common sessions · ${symbol} ended at ${series[0].at(-1).toFixed(2)}; Nifty 50 ended at ${series[1].at(-1).toFixed(2)}.`;
  const ctx = canvas.getContext("2d");
  const low = Math.floor(Math.min(...series.flat()) - 1);
  const high = Math.ceil(Math.max(...series.flat()) + 1);
  const left = 75, right = 1092, top = 28, bottom = 406;
  const x = index => left + (right - left) * index / (rows.length - 1);
  const y = value => bottom - (value - low) / (high - low) * (bottom - top);
  const legend = node("p", summary, "meta chart-summary");
  const tooltip = node("output", null, "chart-tooltip");
  tooltip.setAttribute("aria-live", "polite");
  tooltip.hidden = true;
  function draw(index) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.font = (canvas.clientWidth < 420 ? "30" : "22") + "px system-ui";
    ctx.fillStyle = "#686967";
    for (let i = 0; i <= 4; i++) {
      const value = low + (high - low) * i / 4;
      ctx.fillText(value.toFixed(0), 7, y(value) + 7);
      ctx.strokeStyle = "#e9e9e7";
      ctx.lineWidth = 2;
      ctx.setLineDash([]);
      ctx.beginPath(); ctx.moveTo(left, y(value)); ctx.lineTo(right, y(value)); ctx.stroke();
    }
    for (let i = 0; i < 4; i++) {
      const dateIndex = Math.round((rows.length - 1) * i / 3);
      const label = new Intl.DateTimeFormat("en-IN", { day: "numeric", month: "short", timeZone: "UTC" }).format(new Date(rows[dateIndex][0]));
      ctx.fillText(label, Math.min(canvas.clientWidth < 420 ? 965 : 1010, x(dateIndex) - 15), 448);
    }
    ctx.save();
    ctx.beginPath();
    series[0].forEach((value, i) => ctx.lineTo(x(i), y(value)));
    ctx.lineTo(right, bottom);
    ctx.lineTo(left, bottom);
    ctx.closePath();
    ctx.clip();
    const hatch = ctx.createLinearGradient(0, top, 0, bottom);
    hatch.addColorStop(0, "rgba(80,80,80,.32)");
    hatch.addColorStop(1, "rgba(80,80,80,0)");
    ctx.strokeStyle = hatch;
    ctx.lineWidth = 1.5;
    for (let start = left - (bottom - top); start < right; start += 13) {
      ctx.beginPath(); ctx.moveTo(start, bottom); ctx.lineTo(start + bottom - top, top); ctx.stroke();
    }
    ctx.restore();
    series.forEach((values, i) => {
      ctx.strokeStyle = i ? "#262728" : "#858581";
      ctx.lineWidth = 3.1;
      ctx.setLineDash(i ? [11, 8] : []);
      ctx.beginPath();
      values.forEach((value, j) => ctx.lineTo(x(j), y(value)));
      ctx.stroke();
    });
    tooltip.hidden = index == null;
    if (index == null) return;
    ctx.strokeStyle = "#93938f";
    ctx.setLineDash([4, 6]);
    ctx.lineWidth = 2;
    ctx.beginPath(); ctx.moveTo(x(index), top); ctx.lineTo(x(index), bottom); ctx.stroke();
    tooltip.textContent = `${rows[index][0]} · ${symbol} ${series[0][index].toFixed(2)} · Nifty 50 ${series[1][index].toFixed(2)}`;
  }
  let selected = rows.length - 1;
  canvas.onfocus = () => draw(selected);
  canvas.onblur = () => draw();
  canvas.onpointerleave = () => { if (document.activeElement !== canvas) draw(); };
  canvas.onpointermove = event => {
    const rect = canvas.getBoundingClientRect();
    selected = Math.max(0, Math.min(rows.length - 1,
      Math.round(((event.clientX - rect.left) / rect.width * canvas.width - left) / (right - left) * (rows.length - 1))));
    draw(selected);
  };
  canvas.onkeydown = event => {
    if (!["ArrowLeft", "ArrowRight"].includes(event.key)) return;
    event.preventDefault();
    selected = Math.max(0, Math.min(rows.length - 1, selected + (event.key === "ArrowLeft" ? -1 : 1)));
    draw(selected);
  };
  slot.replaceChildren(canvas, tooltip, legend);
  draw();
}
function renderMarket() {
  const quote = market?.symbol_quote;
  const history = market?.history?.at(-1);
  const usableQuote = quote?.symbol === symbol && Number.isFinite(quote.last_price) &&
    Number.isFinite(Date.parse(quote.quote_timestamp_ist));
  text("status", market ? (usableQuote ? market.cached ? "Cached" : market.market_hours_open === false ? "Market closed" :
    market.is_delayed ? "Delayed" : "Provider quote" : history || active() ? "Historical" : "Unavailable") : "Loading");
  text("observation", "Last market observation · " + (usableQuote ? stamp(quote.quote_timestamp_ist) :
    history ? history[0] + " · NSE close (IST)" : active() ? baseline().as_of_date + " · NSE close (IST)" : "Unavailable"));
  text("header-update", "Last update · " + (usableQuote ? stamp(quote.quote_timestamp_ist) :
    history?.[0] || baseline()?.as_of_date || "Unavailable"));
  text("provider", "Source · " + ((usableQuote ? market?.source : market?.history_source) || active()?.evaluation?.provider || "Unavailable"));
  if (el("quote")) {
    text("quote", usableQuote ? `₹${quote.last_price.toFixed(2)}` : history ? `₹${history[1].toFixed(2)}` : "—");
    text("quote-reason", usableQuote ? (market.delay_status || "Provider observation") :
      history ? "Historical daily close" + (market?.reason === "Quote provider unavailable." ? " · Live quote unavailable" : "") :
        "Quote unavailable · " + (market?.reason || "No observation"));

  }
  chart();
}
const icons = {
  research: '<path d="M3 17V4m0 13h17M6 13l4-5 4 3 5-6"/>',
  judge: '<path d="M10 3v15m-5 1h10M3 7h14M6 7l-3 6h6L6 7zm8 0-3 6h6l-3-6z"/>',
  portfolio: '<rect x="3" y="6" width="14" height="12" rx="2"/><path d="M7 6V3h6v3M3 11h14"/>',
  file: '<path d="M5 2h7l4 4v12H5zM12 2v5h4M8 10h5m-5 3h5"/>',
};
function icon(name) {
  const item = node("span", null, "icon");
  item.setAttribute("aria-hidden", "true");
  item.innerHTML = `<svg viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round">${icons[name]}</svg>`;
  return item;
}

function heading(label, title, description) {
  const header = node("header", null, "page-header");
  const copy = node("div");
  copy.append(node("div", "Workspace / " + label, "breadcrumb"), node("h1", title), node("p", description));
  const actions = node("div", null, "header-actions");
  const updated = node("span", "Last update · " + (baseline()?.as_of_date || "Unavailable"), "meta");
  updated.id = "header-update";
  const exportButton = node("button", "Export ↗");
  exportButton.id = "export";
  exportButton.disabled = !active();
  exportButton.onclick = exportJSON;
  const run = node("button", "Run research", "primary");
  run.onclick = async () => {
    run.disabled = true;
    run.textContent = "Refreshing…";
    try {
      market = await api.fetchLiveQuote(symbol);
    } catch (error) { market = { history: [], reason: error.message }; }
    renderMarket();
    run.disabled = false;
    run.textContent = "Run research";
  };
  run.title = "Refresh market observations for the frozen research";
  actions.append(updated, exportButton, run);
  header.append(copy, actions);
  el("main").replaceChildren(header);
}
function panel(label, title, className = "") {
  const section = node("section", null, "panel " + className);
  section.append(node("div", label, "eyebrow"), node("h2", title));
  return section;
}
function kpiRow(items) {
  const grid = node("section", null, "kpis");
  grid.setAttribute("aria-label", "Key figures");
  for (const [label, value, detail, pictogram, id] of items) {
    const card = node("article", null, "kpi");
    const body = node("div");
    const metric = node("strong", value);
    const supporting = node("small", detail);
    if (id) { metric.id = id; supporting.id = id + "-reason"; }
    body.append(node("div", label), metric, supporting);
    card.append(body, icon(pictogram));
    grid.append(card);
  }
  return grid;
}
function openMethodology() {
  const method = el("methodology");
  if (method) {
    method.open = true;
    method.scrollIntoView({ block: "start" });
    method.querySelector("summary").focus({ preventScroll: true });
  }
}
function research() {
  const current = active();
  const forecast = baseline();
  const ev = current?.evaluation;
  const evidence = Object.entries(current?.evidence || {});
  const filings = evidence.filter(([, record]) => record.kind === "issuer_filing");
  heading("Research", "Research overview", symbol + " · NSE equities");
  el("main").append(kpiRow([
    ["Latest quote", "—", "Loading quote…", "research", "quote"],
    ["20-session forecast", forecast ? pct(forecast.probability) : "—", forecast ? forecast.target : "No validated forecast for this ticker.", "research"],
    ["Paper cash", current ? pct(current.portfolio.cash_weight) : "—", forecast?.decision_state === "ABSTAIN_CASH" ? "Abstention gate" : current ? "Frozen allocation" : "Allocation unavailable", "portfolio"],
    ["Evidence status", filings.length ? String(filings.length) + " verified" : "—", filings.length ? "Curated issuer records" : "No evidence available", "file"],
  ]));

  const grid = node("div", null, "grid dashboard-mid");
  grid.innerHTML = `<section class="panel chart-panel"><header class="card-head"><h2>Stock vs Nifty 50</h2>
    <select id="chart-range" aria-label="Date range"><option value="20">20 sessions</option><option value="60" selected>60 sessions</option><option value="120">120 sessions</option></select></header>
    <p id="chart-legend" class="plot-legend"><span>Stock</span><span>Nifty 50</span><span>Start = 100</span></p><div id="chart"></div></section>`;
  const sources = panel("", "Recent evidence", "evidence-panel");
  const allRows = [...filings, ...evidence.filter(([, record]) => record.kind !== "issuer_filing")];
  if (!allRows.length) sources.append(node("p", "No evidence available for this ticker."));
  else {
    const table = node("table", null, "evidence-table");
    table.innerHTML = '<thead><tr><th scope="col">Title</th><th scope="col">Source</th><th scope="col">Date</th><th scope="col">Verdict</th></tr></thead><tbody></tbody>';
    for (const [id, record] of allRows) {
      const row = table.querySelector("tbody").insertRow();
      const filing = record.kind === "issuer_filing";
      const title = filing ? (id.endsWith("MARGIN") ? "Q2 operating margin" : "Q2 revenue") :
        id.startsWith("PRICE-") ? id.slice(6) + "-session return" : "Holdout results";
      const button = sourceButton(id, record, title);
      button.setAttribute("aria-label", title + " · " + id);
      row.insertCell().append(button);
      row.insertCell().textContent = filing ? "Issuer filing" : id.startsWith("PRICE-") ? "Market data" : "Evaluation";
      const dateCell = row.insertCell();
      dateCell.textContent = record.published;
      row.insertCell().append(node("span", filing ? "Verified" : "Historical", "tag"));
      row.onclick = event => { if (event.target !== button) button.click(); };
    }
    sources.append(table);
  }
  grid.append(sources);
  el("main").append(grid);

  const cards = node("section", null, "research-cards");
  cards.setAttribute("aria-label", "Research cases");
  const args = current?.debate?.arguments || [];
  for (const [title, match, empty, picture] of [
    ["Bull case", /^Bull/i, "No bull case supplied.", "research"],
    ["Bear case", /^Bear/i, "No bearish finding supplied.", "file"],
    ["Risk check", /^(Skeptic|Risk)/i, "Risk evidence unavailable.", "judge"],
    ["Desk verdict", null, current?.debate?.judge || "Judge synthesis unavailable.", "portfolio"],
  ]) {
    const argument = match && args.find(item => match.test(item.role));
    const flatMargin = title === "Bear case" && !argument && args.find(item => /^Analyst/i.test(item.role));
    const card = node("article", null, "panel case-card");
    const illustration = node("div", null, "document-illustration");
    illustration.append(icon(picture));
    card.append(illustration, node("h2", title), node("p", argument?.claim || empty));
    if (flatMargin) card.append(node("p", flatMargin.claim, "meta"));
    const citation = argument || flatMargin;
    if (citation) card.append(sourceButton(citation.evidence_id, current.evidence[citation.evidence_id], "View evidence ↗"));
    else {
      const action = node("a", "Open Judge Mode ↗");
      action.href = deskURL("judge");
      card.append(action);
    }
    cards.append(card);
  }
  el("main").append(cards);

  const disclosure = panel("Frozen baseline", "Forecast and exclusions", "forecast-detail");
  if (forecast) {
    disclosure.append(node("p", `${symbol} · ${forecast.target} · ${forecast.as_of_date} · ${ev.horizon_sessions} trading sessions`),
      node("p", `${forecast.model} · ${forecast.version || current.version}`, "meta"), node("p", forecast.uncertainty_note),
      node("h3", "What would change the conclusion?"),
      node("p", "A candidate must clear the validation and held-out promotion checks."));
  } else disclosure.append(node("p", snapshotError || "No validated forecast for this ticker."));
  disclosure.append(node("h3", "Excluded items"), node("p", excluded?.reason || "No excluded claims in this session."));
  if (excluded) disclosure.append(node("blockquote", excluded.text));
  el("main").append(disclosure);

  const method = node("details", null, "panel method");
  method.id = "methodology";
  method.append(node("summary", "Forecast methodology and scores"));
  if (ev) {
    method.append(node("p", `Historical holdout · ${ev.test_from || "Start unavailable"} through ${ev.test_through_label_date || "End unavailable"} (last label date). ${ev.price_field || ""}`));
    const wrap = node("div", null, "table-wrap");
    wrap.innerHTML = '<table><thead><tr><th scope="col">Model</th><th scope="col">Brier ↓</th><th scope="col">Sample size</th><th scope="col">Coverage</th></tr></thead><tbody></tbody></table>';
    for (const [name, metric] of Object.entries(ev.test || {})) {
      const row = wrap.querySelector("tbody").insertRow();
      for (const value of [name, metric.brier, metric.rows, pct(metric.coverage)]) row.insertCell().textContent = value;
    }
    method.append(wrap);
  } else method.append(node("p", "Evaluation unavailable."));
  el("main").append(method);
  el("chart-range").value = chartRange;
  el("chart-range").onchange = event => { chartRange = Number(event.target.value); chart(); };
}
function loadScenarios(target, data) {
  if (!data?.macro_replay) {
    target.append(node("p", "Cited stress replay unavailable."));
    return;
  }
  const scenario = data.macro_replay;
  target.append(node("p", scenario.source.text), sourceButton(scenario.source_id, scenario.source, "Open policy source"),
    node("p", "Illustrative stress only · assumes isolated stock moves. No rate-to-equity forecast or measured portfolio performance."));
  const table = node("table");
  table.innerHTML = '<thead><tr><th scope="col">Assumed stock move</th><th scope="col">Current paper effect</th><th scope="col">At hypothetical 10% exposure</th></tr></thead><tbody></tbody>';
  for (const row of scenario.scenarios) {
    const tr = node("tr");
    for (const value of [row.assumed_stock_return, row.current_paper_return, row.example_10pct_exposure_return]) tr.append(node("td", pct(value)));
    table.querySelector("tbody").append(tr);
  }
  target.append(table);
}
function drawReview(data) {
  const result = el("result");
  const accepted = Boolean(data.source);
  const same = data.before_sha256 === active().snapshot_sha256 && data.before_sha256 === data.after_sha256;
  result.replaceChildren(node("p", accepted ? "Verified" : "Unverified · Excluded", "tag"), node("h3", data.decision), node("p", data.reason));
  if (data.source) result.append(sourceButton(data.source.id, data.source, "Open matched source"));
  result.append(node("h3", "Before / after"),
    node("p", `Forecast · ${pct(baseline().probability)} → ${pct(data.forecast.probability)}`),
    node("p", `Paper exposure · ${pct(active().portfolio.company_weight)} → ${pct(data.portfolio.company_weight)}`),
    node("p", same ? "Δ 0 · Frozen baseline unchanged" : "Baseline signature changed", "meta"),
    node("div", `Submitted → Checked → ${accepted ? "Accepted" : "Excluded"} → Result`, "timeline"));
  if (data.macro_replay) loadScenarios(result, data);
}
function judge() {
  heading("Curated record review", "Judge Mode", "Compare a new item against the current research. The verifier checks the source ID and exact recorded wording.");
  const grid = node("div", null, "grid");
  grid.innerHTML = `<section class="panel"><div class="eyebrow">Review input</div><h2>Challenge a claim</h2><div id="presets" class="actions"></div>
    <form id="review"><label for="claim">Headline or passage</label><textarea id="claim" maxlength="4000" required placeholder="Paste a headline or passage…"></textarea>
    <label for="reference">Source ID / reference (optional)</label><input id="reference" maxlength="80" placeholder="e.g. INFY-Q2-REVENUE">
    <button class="primary" id="submit">Review &amp; rerun</button></form>
    <p class="meta">Use a known source ID for a match. The button reruns the curated review. Unsafe document inspection and external URL fetching are unavailable.</p></section>
    <section class="panel"><div class="eyebrow">Review output</div><h2>Verdict</h2><div id="result" role="status" aria-live="polite"></div></section>`;
  el("main").append(grid);
  text("result", active() ? "Submit a claim to see its outcome and the before / after comparison." :
    snapshotError || "No validated forecast for this ticker. Review unavailable.");
  el("submit").disabled = !active();
  const filing = active() && model.pickPrimaryFiling(active());
  for (const [label, item] of [
    ["Try a cited filing", filing],
    ["Try an altered claim", filing && { ...filing, text: model.buildTamperedClaim(filing.text) }],
    ["Replay cited rate decision", active() && replay],
  ]) {
    const button = node("button", label);
    button.disabled = !item;
    button.onclick = () => {
      el("claim").value = item.text;
      el("reference").value = item.source_id;
      el("review").requestSubmit();
    };
    el("presets").append(button);
  }
  el("review").onsubmit = async event => {
    event.preventDefault();
    const claim = el("claim").value;
    if (!claim.trim()) { text("result", "Enter a non-empty headline or passage."); return; }
    const button = el("submit");
    button.disabled = true;
    text("result", "Submitted → checking curated records…");
    try {
      reviewResult = await api.submitClaimReview({ text: claim, source_id: el("reference").value });
      if (!reviewResult.source) {
        excluded = { decision: reviewResult.decision, reason: reviewResult.reason, text: claim };
        try {
          sessionStorage.setItem("strata-excluded-" + active().snapshot_sha256, JSON.stringify(excluded));
        } catch (_) {}
      }
      drawReview(reviewResult);
      if (matchMedia("(max-width: 760px)").matches) el("result").scrollIntoView({ block: "start" });
    } catch (error) {
      text("result", "Review unavailable · " + error.message);
    } finally { button.disabled = false; }
  };
}
function portfolio() {
  heading("Paper simulation", "Paper portfolio", "Inspect the frozen allocation, its risk checks, and a separate stress scenario.");
  const current = active();
  if (!current) { el("main").append(node("p", snapshotError || "Portfolio unavailable for this ticker.", "reason")); return; }
  const p = current.portfolio;
  el("main").append(kpiRow([
    ["Paper cash", pct(p.cash_weight), "Frozen allocation", "portfolio"],
    ["Equity exposure", pct(p.company_weight), symbol, "research"],
    ["Risk gate", p.company_weight === 0 ? "Abstain" : "Allocated", "Paper portfolio", "judge"],
    ["Position cap", pct(p.position_cap), "Configured maximum", "file"],
  ]));
  const grid = node("div", null, "grid");
  const allocation = panel("Frozen allocation", "Allocation breakdown");
  allocation.append(node("div", pct(p.cash_weight) + " cash", "big"), node("p", pct(p.company_weight) + " equity exposure · " + symbol),
    node("strong", p.company_weight === 0 ? "No positions met the promotion gate" : "Paper equity position"),
    node("p", baseline().uncertainty_note));
  const meter = node("meter");
  meter.value = p.cash_weight;
  meter.setAttribute("aria-label", "Cash allocation");
  const positions = node("table");
  positions.innerHTML = '<thead><tr><th scope="col">Position</th><th scope="col">Paper weight</th></tr></thead><tbody></tbody>';
  const row = positions.querySelector("tbody").insertRow();
  row.insertCell().textContent = p.company_weight === 0 ? "No open paper positions" : symbol;
  row.insertCell().textContent = pct(p.company_weight);
  allocation.append(meter, node("h3", "Positions"), positions);
  const risk = panel("Configured controls", "Risk limits and checks");
  risk.append(node("p", `Position cap · ${pct(p.position_cap)}`), node("p", `Sector cap · ${pct(p.sector_cap)}`),
    node("p", `Underlying 60-session drawdown · ${pct(p.underlying_60_session_drawdown)}`), node("p", p.risk_rule),
    node("p", "Measured strategy Sharpe, drawdown and performance curve unavailable.", "meta"));
  const stress = panel("Scenario · separate from baseline", "Cited rate decision stress replay");
  stress.id = "stress";
  const audit = panel("Run provenance", "Method and export");
  const fingerprint = node("p", current.snapshot_sha256, "meta fingerprint");
  const exportButton = node("button", "Download forecast + portfolio JSON", "primary");
  exportButton.onclick = exportJSON;
  audit.append(node("p", `${current.version} · ${baseline().model} · ${baseline().as_of_date}`), node("p", current.evaluation.provider),
    node("p", "Run ID · SHA-256", "meta"), fingerprint, exportButton);
  grid.append(allocation, risk, stress, audit);
  el("main").append(grid);
  const original = node("p", replay ? "Loading stress replay…" : "Cited stress replay unavailable.");
  stress.append(original);
  if (replay) api.submitClaimReview({ source_id: replay.source_id, text: replay.text }).then(data => {
    reviewResult = data;
    original.remove();
    loadScenarios(stress, data);
  }).catch(() => { original.textContent = "Cited stress replay unavailable."; });
}
function exportJSON() {
  if (!active()) return;
  const artifact = { symbol, baseline: active(), market_observation: market || null,
    scenario: reviewResult?.macro_replay || null };
  const url = URL.createObjectURL(new Blob([JSON.stringify(artifact, null, 2)], { type: "application/json" }));
  const link = node("a");
  link.href = url;
  link.download = "strata-" + symbol + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
el("symbol").value = symbol;
window.addEventListener("pageshow", () => setTimeout(() => { el("symbol").value = symbol; }, 0));
el("symbol").addEventListener("change", event => {
  symbol = event.target.value.trim().toUpperCase();
  location.assign(deskURL(view));
});
for (const link of document.querySelectorAll("[data-view]")) {
  link.href = deskURL(link.dataset.view);
  if (link.dataset.view === view) link.setAttribute("aria-current", "page");
}
for (const link of document.querySelectorAll("[data-icon]")) link.prepend(icon(link.dataset.icon));
el("method-link").onclick = event => {
  if (view === "research" && el("methodology")) {
    event.preventDefault();
    if (location.hash !== "#methodology") history.pushState(null, "", "#methodology");
    openMethodology();
  }
};
async function init() {
  const marketRequest = api.fetchLiveQuote(symbol).catch(error => ({ reason: error.message, history: [] }));
  try {
    const data = await api.fetchSnapshot();
    if (data.data_mode !== "provider_daily_close") throw new Error("Historical research snapshot unavailable. Offline fixtures are excluded from this desk.");
    snapshot = data;
    if (!params.has("symbol") && snapshot.symbol !== symbol) {
      symbol = snapshot.symbol;
      el("symbol").value = symbol;
      for (const link of document.querySelectorAll("[data-view]")) link.href = deskURL(link.dataset.view);
    }
  } catch (error) { snapshotError = error.message; }
  for (const ticker of new Set([...symbols, snapshot?.symbol].filter(Boolean))) {
    const option = node("option");
    option.value = ticker;
    el("symbols").append(option);
  }
  if (!symbols.includes(symbol) && !active()) {
    heading("NSE equity research", "Unsupported ticker", "Choose a supported symbol from the company selector.");
    text("status", "Unavailable");
    return;
  }
  if (active()) {
    try { excluded = JSON.parse(sessionStorage.getItem("strata-excluded-" + active().snapshot_sha256)); } catch (_) {}
    try { replay = await api.fetchRbiReplay(); } catch (_) {}
  }
  ({ research, judge, portfolio })[view]();
  market = await marketRequest;
  if (market.symbol && market.symbol !== symbol) {
    market = await api.fetchLiveQuote(symbol).catch(error => ({ reason: error.message, history: [] }));
  }
  renderMarket();
  el("method-link").href = deskURL("research") + "#methodology";
  if (location.hash === "#methodology") openMethodology();
}
init();
