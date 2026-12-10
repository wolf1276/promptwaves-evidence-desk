"use strict";

const api = window.StrataApi;
const model = window.StrataModel;
const el = id => document.getElementById(id);
const symbols = ["INFY.NS", "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS"];
const params = new URLSearchParams(location.search);
const view = ["judge", "portfolio"].includes(params.get("view")) ? params.get("view") : "research";
const ticker = value => {
  const upper = value.trim().toUpperCase();
  return symbols.includes(upper + ".NS") ? upper + ".NS" : upper;
};
let symbol = ticker(params.get("symbol") || symbols[0]);
let snapshot, snapshotError, market, replay, stressResult, chartRange = 60;
let sources = {}, sourceError, sourceTrigger;
const decisions = {};
let surpriseResult;

const pct = value => Number.isFinite(value) ? model.formatPercent(value === 0 ? 0 : value) : "Unavailable";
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
function deskURL(tab, selected = symbol) {
  const query = new URLSearchParams();
  if (tab !== "research") query.set("view", tab);
  if (selected !== (snapshot?.symbol || symbols[0])) query.set("symbol", selected);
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
  const title = node("h2", record.title || id);
  title.id = "evidence-title";
  const label = record.passage ? "Original passage" : "Source data row";
  const content = el("evidence-content");
  content.replaceChildren(title, node("p", label, "meta"), node("blockquote", record.passage || record.row),
    node("p", [record.symbol, record.publisher, record.published, record.locator].filter(Boolean).join(" · ")));
  for (const [url, title] of [[record.url, "Open original source ↗"], [record.benchmark_url, "Open benchmark source ↗"]]) {
    if (!url || !(url.startsWith("https://") || url.startsWith("/api/"))) continue;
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
    slot.replaceChildren(node("p", market ? "Chart data unavailable" : "Loading market history…", "meta"));
    const current = active();
    if (!market || !current) return;
    const ev = current.evaluation;
    const figures = ev.symbols[symbol];
    for (const sessions of [10, 60]) {
      const value = figures?.[`relative_${sessions}_session_return`];
      const record = current.evidence["PRICE-" + sessions];
      if (!record || !Number.isFinite(value)) continue;
      const line = node("p", `${sessions}-session stock minus index return · ${pct(value)} · ${record.published} close`);
      line.append(sourceButton(`Frozen ${sessions}-session relative return`, {
        symbol, publisher: ev.provider, published: record.published, locator: "Frozen snapshot evaluation",
        row: `${record.published} | ${symbol} | ${sessions} sessions | Return difference ${value}`,
        url: "/api/export", benchmark_url: record.benchmark_url,
      }, `Open ${sessions}-session source`));
      slot.append(line);
    }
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
    series.forEach((values, i) => {
      ctx.strokeStyle = i ? "#717572" : "#274952";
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
  const point = node("button", "Open selected close data", "source-button");
  point.onclick = () => {
    const [date, stock, index] = rows[selected];
    openSource(point, "NSE daily closes", {
      symbol, published: date, publisher: market.history_source,
      locator: "Common completed session · stock close and index level",
      row: `${date} | ${symbol} ₹${stock} | Nifty 50 ${index}`,
      url: market.history_url, benchmark_url: market.benchmark_url,
    });
  };
  slot.replaceChildren(canvas, tooltip, legend, point);
  draw();
}
function renderMarket() {
  const quote = market?.symbol_quote;
  const history = market?.history?.at(-1);
  const usableQuote = market?.enabled && quote?.symbol === symbol && Number.isFinite(quote.last_price) &&
    quote.last_price > 0 && Number.isFinite(Date.parse(quote.quote_timestamp_ist));
  const status = usableQuote ? market.cached ? `Cached · ${market.delay_status}` : market.delay_status :
    history ? "Historical daily close" : "Quote unavailable";
  const observation = usableQuote ? stamp(quote.quote_timestamp_ist) : history ? history[0] + " · NSE close (IST)" : "Unavailable";
  const provider = usableQuote ? market.source : market?.history_source;
  text("status", market ? status : "Loading");
  text("observation", "Last market observation · " + observation);
  text("provider", "Source · " + (provider || "Unavailable"));
  if (el("quote")) {
    text("quote", usableQuote ? `₹${quote.last_price.toFixed(2)}` : history ? `₹${history[1].toFixed(2)}` : "—");
    const benchmark = market?.benchmark_quote;
    let benchmarkLine = el("benchmark-quote");
    if (!benchmarkLine) { benchmarkLine = node("p", null, "meta"); benchmarkLine.id = "benchmark-quote"; el("quote").after(benchmarkLine); }
    benchmarkLine.textContent = benchmark ? `Nifty 50 · ₹${benchmark.last_price.toFixed(2)} · ${stamp(benchmark.quote_timestamp_ist)}` : history ? `Nifty 50 · ₹${history[2].toFixed(2)} · ${history[0]} completed close` : "Nifty 50 quote unavailable";
    text("quote-reason", market ? !usableQuote && market.reason || "" : "Loading market data…");
    el("quote-reason").hidden = Boolean(usableQuote);
    const source = el("quote-source");
    source.hidden = !usableQuote && !history;
    source.onclick = () => openSource(source, usableQuote ? "NSE minute bar" : "NSE daily close", {
      symbol, publisher: provider, published: observation, locator: "Close",
      row: `${symbol} | ${usableQuote ? quote.quote_timestamp_ist : history[0]} | ₹${usableQuote ? quote.last_price : history[1]}`,
      url: usableQuote ? market.quote_url : market.history_url,
      benchmark_url: market.benchmark_url,
      ...(benchmark ? {row: `${symbol} | ${quote.quote_timestamp_ist} | ₹${quote.last_price}\n^NSEI | ${benchmark.quote_timestamp_ist} | ₹${benchmark.last_price}`} : {}),
    });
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

function heading(title, description) {
  const header = node("header", null, "page-header");
  const copy = node("div");
  copy.append(node("h1", title), node("p", description));
  header.append(copy);
  el("main").replaceChildren(header);
  return header;
}
function panel(title, className = "") {
  const section = node("section", null, "panel " + className);
  section.append(node("h2", title));
  return section;
}
function openMethodology() {
  const method = el("methodology");
  if (method) {
    method.open = true;
    method.scrollIntoView({ block: "start" });
    method.querySelector("summary").focus({ preventScroll: true });
  }
}
function scores(title, metrics, coverage) {
  const block = node("div", null, "score-block");
  block.append(node("h3", title));
  const table = node("table");
  table.innerHTML = '<thead><tr><th scope="col">Model</th><th scope="col">Brier ↓</th><th scope="col">Labels</th><th scope="col">Coverage</th></tr></thead><tbody></tbody></table>';
  for (const [name, row] of Object.entries(metrics)) {
    const tr = table.querySelector("tbody").insertRow();
    for (const item of [name, Number(row.brier).toFixed(6), row.rows, pct(coverage?.[name] ?? row.coverage)]) {
      tr.insertCell().textContent = item;
    }
  }
  block.append(table);
  return block;
}
function research() {
  const current = active();
  const forecast = baseline();
  const header = heading("Research", symbol + " · NSE equities");
  const refresh = node("button", "Refresh market data");
  refresh.onclick = async () => {
    refresh.disabled = true;
    refresh.textContent = "Refreshing…";
    await loadMarket();
    refresh.textContent = "Refresh market data";
    refresh.disabled = false;
  };
  header.append(refresh);
  const grid = node("div", null, "grid dashboard-mid");
  grid.innerHTML = `<section class="panel chart-panel"><header class="card-head"><div><h2>Stock vs Nifty 50</h2>
    <p class="market-price" id="quote">—</p><p id="quote-reason" class="meta">Loading quote…</p>
    <button id="quote-source" class="source-button" hidden>Open quote source</button></div>
    <select id="chart-range" aria-label="Date range"><option value="20">20 sessions</option><option value="60" selected>60 sessions</option><option value="120">120 sessions</option></select></header>
    <p id="chart-legend" class="plot-legend"><span>Stock</span><span>Nifty 50</span><span>Start = 100</span></p><div id="chart"></div></section>`;
  const verdict = panel("Desk verdict", "verdict");
  const snapshotSource = forecast ? {
    symbol, publisher: "Strata research", published: forecast.as_of_date, url: "/api/export",
    locator: "forecast, portfolio and evaluation",
    row: `${forecast.as_of_date} | ${symbol} | Probability ${forecast.probability} | Horizon ${current.evaluation.horizon_sessions} sessions | Model ${forecast.model}`,
  } : null;
  if (forecast) {
    const ev = current.evaluation;
    verdict.append(
      node("div", pct(forecast.probability), "big"),
      node("p", `${symbol} · ${ev.horizon_sessions} trading sessions · as of ${forecast.as_of_date}`),
      node("p", "Probability of outperforming Nifty 50", "meta"),
      node("h3", "What we know"),
      node("p", forecast.decision_state === "ABSTAIN_CASH"
        ? "The forecast is neutral. The desk is holding paper cash."
        : "The desk sized a paper position under its risk limits."),
      node("h3", "What we ruled out"),
      node("p", "The tested candidate failed the promotion gates. Issuer disclosures are context for the verdict."),
      node("h3", "What would change the call"),
      node("p", "A forecasting signal that clears a dated, held-out evaluation."),
      sourceButton("Frozen forecast", snapshotSource, "Open forecast source"));
  } else verdict.append(node("p", snapshotError || "No validated forecast for this ticker."));
  const sourceList = node("div", null, "actions");
  for (const [id, record] of Object.entries(sources)) sourceList.append(sourceButton(id, record));
  verdict.append(node("h3", "Approved issuer sources"),
    sourceList.childElementCount ? sourceList : node("p", sourceError || "No evidence available for this ticker."));
  const action = node("a", "Review a claim in Judge Mode");
  action.href = deskURL("judge");
  verdict.append(action);
  grid.append(verdict);
  el("main").append(grid);

  const method = node("details", null, "panel method");
  method.id = "methodology";
  method.append(node("summary", "Methodology and evaluation"));
  if (snapshot) {
    const ev = snapshot.evaluation;
    method.append(node("p", `Frozen ${snapshot.symbol} snapshot holdout · ${ev.test_from} to ${ev.test_through_label_date} (last label date). ${ev.price_field}.`),
      scores("Snapshot evaluation", ev.test), sourceButton("Snapshot score", {
        symbol: snapshot.symbol, published: ev.test_through_label_date, publisher: "Strata research", locator: "evaluation.test",
        url: "/api/export",
        row: JSON.stringify(ev.test[ev.selected_model]),
      }, "Open frozen evaluation row"));
  } else method.append(node("p", snapshotError || "Frozen snapshot unavailable."));
  const diagnostic = node("div");
  const report = node("a", "Published evaluation and protocol");
  report.href = "https://github.com/wolf1276/promptwaves-evidence-desk/blob/main/PIT_EVALUATION.md";
  method.append(diagnostic, report);
  let evaluationRequested = false;
  method.addEventListener("toggle", async () => {
    if (!method.open || evaluationRequested) return;
    evaluationRequested = true;
    diagnostic.replaceChildren(node("p", "Loading point-in-time evaluation…"));
    try {
      const outer = await api.fetchEvaluation();
      const metrics = {
        "Neutral baseline": outer.overall_metrics.current_strata_coin_flip,
        "Logistic candidate": outer.overall_metrics.selected_candidate,
      };
      diagnostic.replaceChildren(node("p", `Point-in-time outer window · ${outer.outer_date_range.join(" to ")} · ${outer.unique_forecast_dates} forecast dates. The candidate failed all four promotion gates. The training-window selection overlaps this evaluation.`),
        scores("Point-in-time evaluation", metrics, {
          "Neutral baseline": 0, "Logistic candidate": outer.selective_abstention_separate.find(row => row.tau === .02)?.coverage,
        }));
    } catch (error) {
      diagnostic.replaceChildren(node("p", "Evaluation unavailable · Close and reopen Methodology to retry."));
      evaluationRequested = false;
    }
  });
  el("main").append(method);
  el("chart-range").value = chartRange;
  el("chart-range").onchange = event => { chartRange = Number(event.target.value); chart(); };
  chart();
}
function loadScenarios(target, data) {
  const scenario = data?.macro_replay;
  if (!scenario) { target.append(node("p", "Cited stress replay unavailable.")); return; }
  target.append(node("p", scenario.source.text), sourceButton(scenario.source_id, scenario.source, "Open policy source"),
    node("p", "Illustrative stress only. Each stock move is an assumption independent of the policy rate change.", "meta"));
  for (const stress of scenario.scenarios) {
    target.append(node("p", `Assumed stock move ${pct(stress.assumed_stock_return)} · Paper impact ${pct(stress.current_paper_return)} at frozen exposure · ${pct(stress.example_10pct_exposure_return)} at hypothetical 10% exposure.`));
  }
}
function drawReview(data) {
  const result = el("result");
  result.replaceChildren(node("p", data.decision, "tag"), node("p", data.reason));
  if (data.source) result.append(sourceButton(data.source.id, data.source, "Open matched source"));
  if (!data.admitted) result.append(node("p", "Excluded before analysis."));
  if (data.forecast) {
    const same = data.before_sha256 === active()?.snapshot_sha256 && data.before_sha256 === data.after_sha256;
    result.append(node("h3", "Before / after"),
      node("p", `Forecast · ${pct(baseline().probability)} → ${pct(data.forecast.probability)}`),
      node("p", `Paper exposure · ${pct(data.before_exposure)} → ${pct(data.after_exposure)}`),
      node("p", `Paper cash · ${pct(active().portfolio.cash_weight)} → ${pct(data.portfolio.cash_weight)}`),
      node("p", same ? "Frozen baseline unchanged" : "Baseline fingerprint mismatch", "meta"));
  } else result.append(node("p", "No validated forecast or paper allocation for this ticker."));
  if (data.macro_replay) loadScenarios(result, data);
  if (data.analysis) {
    const analysis = data.analysis;
    result.append(node("h3", analysis.mode), node("p", analysis.added_source ? "New source admitted to this review." : "Source already in the frozen research record."), node("h3", "Judge"), node("p", analysis.judgment));
    const perspectives = node("details");
    perspectives.append(node("summary", "Bull, Bear and Risk interpretations"));
    for (const role of analysis.roles) {
      const block = node("section");
      block.append(node("h3", role.role));
      if (role.interpretation) block.append(node("p", role.interpretation));
      for (const item of role.arguments) {
        block.append(node("p", item.interpretation), sourceButton(item.evidence_id, analysis.sources[item.evidence_id]));
      }
      perspectives.append(block);
    }
    if (analysis.risk_checks) {
      const checks = analysis.risk_checks;
      perspectives.append(node("p", `Rechecked paper exposure ${pct(analysis.checked_paper_weight)}. Position cap ${checks.position_cap ? "passed" : "failed"}, sector cap ${checks.sector_cap ? "passed" : "failed"}. Trailing drawdown rule ${checks.drawdown_halving_triggered ? "triggered" : "inactive"}.`));
    }
    result.append(perspectives);
  }
}
function surprisePanel() {
  const section = panel("Surprise Market Shock");
  section.innerHTML += `<p class="meta">Hypothetical input, separate from provider observations and verified evidence. No causal numbers are inferred.</p>
    <div class="grid"><form id="shock-form"><label for="shock-description">New hypothetical scenario</label>
    <textarea id="shock-description" required minlength="3" maxlength="1000" placeholder="Describe any novel shock…"></textarea>
    <label for="shock-target">Affected ticker or benchmark</label><select id="shock-target">${[...symbols, "^NSEI"].map(value => `<option>${value}</option>`).join("")}</select>
    <label for="shock-direction">Direction</label><select id="shock-direction"><option value="">Choose explicitly…</option><option value="down">Down</option><option value="up">Up</option></select>
    <label for="shock-magnitude">Cumulative magnitude (%)</label><input id="shock-magnitude" type="number" min="0.01" max="100" step="any" required>
    <label for="shock-horizon">Horizon (trading sessions)</label><input id="shock-horizon" type="number" min="1" max="252" step="1" required>
    <button class="primary" id="shock-run">Run hypothetical shock</button></form>
    <div id="shock-result" role="status" aria-live="polite"></div></div>`;
  el("main").append(section);
  el("shock-run").disabled = !active();
  if (!active()) el("shock-result").textContent = "Select the frozen forecast ticker INFY.NS to stress its paper portfolio.";
  drawSurprise();
  el("shock-form").onsubmit = async event => {
    event.preventDefault();
    const button = el("shock-run");
    button.disabled = true;
    text("shock-result", "Running hypothetical assumptions…");
    try {
      surpriseResult = await api.submitShock({description: el("shock-description").value,
        target: el("shock-target").value, direction: el("shock-direction").value,
        magnitude_pct: Number(el("shock-magnitude").value), horizon_sessions: Number(el("shock-horizon").value)});
      try { sessionStorage.setItem("strata-shock-" + active().snapshot_sha256, JSON.stringify(surpriseResult)); } catch (_) {}
      drawSurprise();
    } catch (error) { text("shock-result", "Scenario rejected · " + error.message); }
    finally { button.disabled = false; }
  };
}
function drawSurprise() {
  const result = el("shock-result");
  if (!result || !surpriseResult) return;
  const data = surpriseResult;
  result.replaceChildren(node("h3", "Hypothetical · " + data.description),
    node("p", `${data.target} · ${data.direction} ${data.magnitude_pct}% over ${data.horizon_sessions} sessions`));
  const table = node("table");
  table.innerHTML = "<thead><tr><th>Assumed return</th><th>Baseline</th><th>Scenario</th></tr></thead>";
  const body = node("tbody");
  for (const [key, label] of [["company_return", "Company"], ["benchmark_return", "Nifty 50"], ["paper_return", "Paper portfolio"]]) {
    const row = node("tr");
    row.append(node("th", label), node("td", pct(data.baseline[key])), node("td", pct(data.scenario[key])));
    body.append(row);
  }
  table.append(body);
  result.append(table, node("p", `Stock minus benchmark: ${pct(data.scenario.relative_return)}. Changed only because of your explicit price assumption.`),
    node("h3", "Paper decision · " + data.decision), node("p", data.reason),
    node("p", "Unchanged: " + data.unchanged.join(", ") + "."));
  for (const assumption of data.assumptions) result.append(node("p", assumption, "meta"));
}
function judge() {
  heading("Judge Mode", symbol + " · Check a headline or excerpt against dated issuer sources.");
  const grid = node("div", null, "grid");
  grid.innerHTML = `<section class="panel"><h2>Challenge a claim</h2><div id="presets" class="actions"></div>
    <form id="review"><label for="claim">Headline or passage</label><textarea id="claim" maxlength="4000" required placeholder="Paste a headline or passage…"></textarea>
    <label for="reference">Source ID or approved URL (optional)</label><input id="reference" maxlength="500" placeholder="e.g. INFY-Q2-REVENUE">
    <button class="primary" id="submit">Review &amp; rerun</button></form>
    <p class="meta">Use complete wording from an approved source. A missing match leaves the claim unverified.</p></section>
    <section class="panel"><h2>Verdict</h2><div id="result" role="status" aria-live="polite"></div></section>`;
  el("main").append(grid);
  text("result", snapshotError || "Submit a claim to see the evidence decision.");
  el("submit").disabled = Boolean(snapshotError);
  const filing = Object.values(sources).find(record => Object.hasOwn(active()?.evidence || {}, record.id)) ||
    Object.values(sources)[0];
  for (const [label, item] of [
    ["Try a cited filing", filing && { text: filing.excerpt, source_id: filing.id }],
    ["Replay cited rate decision", replay],
  ]) {
    if (!item) continue;
    const button = node("button", label);
    button.onclick = () => {
      el("claim").value = item.text;
      el("reference").value = item.source_id;
      el("review").requestSubmit();
    };
    el("presets").append(button);
  }
  surprisePanel();
  el("review").onsubmit = async event => {
    event.preventDefault();
    const claim = el("claim").value;
    if (!claim.trim()) { text("result", "Enter a non-empty headline or passage."); return; }
    const button = el("submit");
    if (button.disabled) return;
    button.disabled = true;
    text("result", "Checking approved records…");
    try {
      const data = await api.submitClaimReview({ symbol, text: claim, source_id: el("reference").value });
      if (data.symbol !== symbol) throw new Error("Review ticker mismatch.");
      const { decision, reason, admitted, source, analysis, analysis_sha256, before_sha256, after_sha256,
        before_exposure, after_exposure } = data;
      if (!data.macro_replay) {
        decisions[admitted ? "accepted" : "excluded"] = { reviewed_at: new Date().toISOString(),
          decision, reason, admitted, source, analysis, analysis_sha256, before_sha256, after_sha256,
          before_exposure, after_exposure };
        try { sessionStorage.setItem(reviewKey(), JSON.stringify(decisions)); } catch (_) {}
      }
      drawReview(data);
      if (matchMedia("(max-width: 760px)").matches) el("result").scrollIntoView({ block: "start" });
    } catch (error) {
      text("result", "Review unavailable · " + error.message);
    } finally { button.disabled = false; }
  };
}
async function portfolio() {
  const header = heading("Paper portfolio", symbol + " · Frozen research allocation");
  const current = active();
  if (!current) { el("main").append(node("p", snapshotError || "No validated forecast or portfolio for this ticker.")); return; }
  const p = current.portfolio;
  const forecast = current.forecast;
  const exportButton = node("button", "Download forecast + portfolio JSON", "primary");
  exportButton.onclick = exportJSON;
  header.append(exportButton);
  const grid = node("div", null, "grid");
  const allocation = panel("Cash and positions");
  allocation.append(node("p", pct(p.cash_weight) + " paper cash", "big"),
    node("p", pct(p.company_weight) + " equity exposure"));
  if (p.company_weight) {
    const row = node("p", `${symbol} · ${pct(p.company_weight)} paper weight`);
    allocation.append(row);
  } else allocation.append(node("p", "No open paper positions."));
  allocation.append(node("h3", "Frozen forecast"),
    node("p", `${pct(forecast.probability)} probability of outperforming Nifty 50 over ${current.evaluation.horizon_sessions} trading sessions.`),
    node("p", `${forecast.as_of_date} · ${forecast.model} · ${current.evaluation.provider}`, "meta"),
    node("p", forecast.uncertainty_note));
  const risk = panel("Risk limits");
  risk.append(node("p", `Position cap · ${pct(p.position_cap)}`), node("p", `Sector cap · ${pct(p.sector_cap)}`),
    node("p", `Underlying 60-session drawdown · ${pct(p.underlying_60_session_drawdown)}`), node("p", p.risk_rule),
    node("p", "Strategy Sharpe and strategy drawdown have not been measured.", "meta"),
    sourceButton("Frozen paper portfolio", {
      symbol, published: forecast.as_of_date, publisher: "Strata research", locator: "portfolio",
      url: "/api/export",
      row: `${symbol} | Weight ${p.company_weight} | Cash ${p.cash_weight} | Position cap ${p.position_cap} | Sector cap ${p.sector_cap} | Underlying drawdown ${p.underlying_60_session_drawdown}`,
    }, "Open allocation and risk source"));
  grid.append(allocation, risk);
  const stress = panel("RBI policy replay · hypothetical stress");
  const reviews = panel("Evidence reviews in this tab");
  for (const [kind, label] of [["accepted", "Latest admitted review"], ["excluded", "Latest excluded review"]]) {
    const review = decisions[kind];
    if (!review) continue;
    reviews.append(node("h3", label), node("p", review.decision, "tag"), node("p", review.reason));
    if (review.source) reviews.append(sourceButton(review.source.id, review.source));
  }
  if (!reviews.querySelector("h3")) reviews.append(node("p", "Review a claim in Judge Mode to see its decision here."));
  grid.append(reviews, stress);
  el("main").append(grid);
  if (replay) {
    exportButton.disabled = true;
    const progress = node("p", "Loading stress replay…");
    stress.append(progress);
    try { stressResult = await api.submitClaimReview({ symbol, source_id: replay.source_id, text: replay.text }); }
    catch (_) {} finally { progress.remove(); exportButton.disabled = false; }
  }
  loadScenarios(stress, stressResult);
}
function exportJSON() {
  if (!active()) return;
  const observation = market && { ...market };
  if (observation) {
    observation.latest_aligned_close = observation.history?.at(-1) || null;
    delete observation.history;
  }
  const artifact = { symbol, exported_at: new Date().toISOString(), baseline: active(),
    source_records: sources, market_observation: observation || null, evidence_reviews: decisions,
    scenario: stressResult?.macro_replay || null, surprise_market_shock: surpriseResult || null };
  const url = URL.createObjectURL(new Blob([JSON.stringify(artifact, null, 2)], { type: "application/json" }));
  const link = node("a");
  link.href = url;
  link.download = "strata-" + symbol + ".json";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
const reviewKey = () => `strata-reviews-${symbol}-${active()?.snapshot_sha256 || "research-only"}`;
async function loadMarket() {
  try { market = await api.fetchLiveQuote(symbol); }
  catch (error) { market = { reason: error.message, history: [] }; }
  renderMarket();
}
el("symbol").value = symbol;
window.addEventListener("pageshow", () => setTimeout(() => { el("symbol").value = symbol; }, 0));
el("symbol").addEventListener("change", event => {
  location.assign(deskURL(view, ticker(event.target.value)));
});
for (const link of document.querySelectorAll("[data-view]")) {
  link.href = deskURL(link.dataset.view);
  if (link.dataset.view === view) link.setAttribute("aria-current", "page");
}
for (const link of document.querySelectorAll("[data-icon]")) link.prepend(icon(link.dataset.icon));
el("method-link").href = deskURL("research") + "#methodology";
el("method-link").onclick = event => {
  if (view === "research" && el("methodology")) {
    event.preventDefault();
    if (location.hash !== "#methodology") history.pushState(null, "", "#methodology");
    openMethodology();
  }
};
async function init() {
  try {
    const data = await api.fetchSnapshot();
    if (data.data_mode !== "provider_daily_close") throw new Error("Historical research snapshot unavailable.");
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
  el("method-link").href = deskURL("research") + "#methodology";
  if (!symbols.includes(symbol) && !active()) {
    heading("Unsupported ticker", "Choose a supported symbol from the company selector.");
    text("status", "Unavailable");
    return;
  }
  try { Object.assign(decisions, JSON.parse(sessionStorage.getItem(reviewKey()))); } catch (_) {}
  try { surpriseResult = JSON.parse(sessionStorage.getItem("strata-shock-" + active()?.snapshot_sha256)); } catch (_) {}
  const marketRequest = loadMarket();
  const evidenceRequest = api.fetchEvidence(symbol).then(data => {
    if (data.symbol === symbol) sources = data.sources;
  }).catch(error => { sourceError = "Sources unavailable · " + error.message; });
  const replayRequest = active() && view !== "research" ? api.fetchRbiReplay().then(data => { replay = data; }).catch(() => {}) : null;
  await Promise.all([evidenceRequest, replayRequest]);
  await ({ research, judge, portfolio })[view]();
  if (location.hash === "#methodology") openMethodology();
  await marketRequest;
  renderMarket();
}
init();
