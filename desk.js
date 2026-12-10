"use strict";
/* DOM rendering and accessible event wiring for Strata research desk. */
(function () {
  const api = window.StrataApi;
  const model = window.StrataModel;
  const el = (id) => document.getElementById(id);
  const set = (id, value) => {
    const node = el(id);
    if (node) node.textContent = value;
  };
  const para = (text) => {
    const p = document.createElement("p");
    p.textContent = text;
    return p;
  };

  let currentViewModel = null;

  function renderDebate(snapshot) {
    const container = el("debate");
    container.replaceChildren();
    for (const arg of snapshot.debate.arguments) {
      const detail = document.createElement("details");
      const summary = document.createElement("summary");
      summary.textContent = `${arg.role} — ${arg.claim}`;
      const source = snapshot.evidence[arg.evidence_id];
      detail.append(
        summary,
        para(`${arg.evidence_id} · ${source.published} · ${source.excerpt}`)
      );

      for (const [label, url] of [
        [source.locator || "Stock closes", source.url],
        ["Benchmark closes", source.benchmark_url],
      ]) {
        if (url) {
          const link = document.createElement("a");
          link.href = url;
          link.textContent = label;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          const line = document.createElement("p");
          line.append(link);
          detail.append(line);
        }
      }

      if (source.kind === "issuer_filing") {
        const button = document.createElement("button");
        button.type = "button";
        button.textContent = "Review cited claim";
        button.addEventListener("click", () => {
          el("src").value = arg.evidence_id;
          el("text").value = source.excerpt;
          runReview().catch(showError);
          el("result").scrollIntoView({ block: "nearest" });
        });
        detail.append(button);
      }
      container.append(detail);
    }
  }

  function renderBenchmark(vm) {
    const tbody = el("benchmark-body");
    const section = el("benchmark-details");
    if (!tbody || !section) return;
    if (!vm.benchmarkRows.length) {
      section.hidden = true;
      return;
    }
    section.hidden = false;
    tbody.replaceChildren();
    for (const row of vm.benchmarkRows) {
      const tr = document.createElement("tr");
      for (const cell of [
        row.model,
        row.accuracy,
        row.balancedAccuracy,
        row.brier,
        row.coverage,
        String(row.rows),
      ]) {
        const td = document.createElement("td");
        td.textContent = cell;
        tr.append(td);
      }
      tbody.append(tr);
    }
    set("benchmark-note", vm.benchmarkNote);
  }

  function renderReviewResult(data) {
    const result = el("result");
    const strong = document.createElement("strong");
    strong.textContent = data.decision;
    result.replaceChildren(
      strong,
      para(data.reason),
      para(
        `Forecast ${model.formatPercent(data.forecast.probability)} · ` +
          `paper weight ${model.formatPercent(data.portfolio.company_weight)} · ` +
          `baseline SHA-256 unchanged (${(data.after_sha256 || "").slice(0, 12)}…)`
      )
    );

    if (data.source) {
      const line = para(`${data.source.published} · ${data.source.locator} `);
      if (data.source.url) {
        const link = document.createElement("a");
        link.href = data.source.url;
        link.textContent = "Open source";
        link.rel = "noopener noreferrer";
        link.target = "_blank";
        line.append(link);
      }
      result.append(line);
    }

    if (data.macro_replay) {
      const replay = data.macro_replay;
      result.append(
        para(replay.source.text),
        para("Illustrative stress only, not a predicted effect of the rate decision.")
      );
      for (const s of replay.scenarios) {
        result.append(
          para(
            `If the stock moves ${model.formatPercent(s.assumed_stock_return)}: ` +
              `paper portfolio ${model.formatPercent(s.current_paper_return)} · ` +
              `with hypothetical 10% exposure ${model.formatPercent(s.example_10pct_exposure_return)}`
          )
        );
      }
    }

    if (data.scenario) {
      result.append(
        para(data.scenario.excerpt),
        para(
          `${data.scenario.assumption} Estimated portfolio effect under that assumption: ` +
            `${model.formatPercent(data.scenario.paper_portfolio_return)}.`
        )
      );
    }
  }

  function showError(err) {
    set("result", err.message || "Request failed");
  }

  async function runReview() {
    const data = await api.submitClaimReview({
      text: el("text").value,
      source_id: el("src").value,
    });
    renderReviewResult(data);
  }

  async function init() {
    const snapshot = await api.fetchSnapshot();
    const vm = model.buildResearchViewModel(snapshot);
    currentViewModel = vm;

    set("data-mode", vm.dataModeLabel);
    set("research-question", vm.question);
    set("prob", vm.probabilityText);
    set("target", vm.targetText);
    set("model", vm.modelSummary);
    set("uncertainty-badge", vm.uncertaintyBadge);
    set("uncertainty-note", `${vm.uncertaintyNote} Snapshot SHA-256: ${vm.snapshotHashShort}…`);

    set("weight", vm.weightText);
    set("cash", vm.cashText);
    set("risk", vm.riskRule);
    set("mode", snapshot.debate.mode);
    set("judge", `Judge: ${snapshot.debate.judge}`);
    set("disclaimer", snapshot.disclaimer);

    el("fixture").hidden = vm.isHistorical;
    el("rbi").hidden = !vm.canReplayRbi;
    el("demo-valid").hidden = !vm.primaryFiling;
    if (vm.isHistorical) {
      set(
        "shock-prompt",
        "Verify a dated primary-source filing, test an altered claim refusal, or replay the cited RBI decision. Unverified text cannot change the frozen forecast."
      );
    }

    renderDebate(snapshot);
    renderBenchmark(vm);
  }

  el("shock").addEventListener("submit", (event) => {
    event.preventDefault();
    runReview().catch(showError);
  });

  el("demo-valid").addEventListener("click", () => {
    if (!currentViewModel || !currentViewModel.primaryFiling) return;
    el("src").value = currentViewModel.primaryFiling.source_id;
    el("text").value = currentViewModel.primaryFiling.text;
    runReview().catch(showError);
  });

  el("demo-tampered").addEventListener("click", () => {
    if (!currentViewModel) return;
    el("src").value = currentViewModel.tamperedDemo.source_id;
    el("text").value = currentViewModel.tamperedDemo.text;
    runReview().catch(showError);
  });

  el("fixture").addEventListener("click", async () => {
    try {
      const f = await api.fetchFixture();
      el("text").value = f.text;
      el("src").value = f.source_id;
      await runReview();
    } catch (e) {
      showError(e);
    }
  });

  el("rbi").addEventListener("click", async () => {
    try {
      const f = await api.fetchRbiReplay();
      el("text").value = f.text;
      el("src").value = f.source_id;
      await runReview();
    } catch (e) {
      showError(e);
    }
  });

  init().catch((e) => {
    set("data-mode", "SNAPSHOT UNAVAILABLE");
    el("load-error").hidden = false;
    set("load-error", e.message);
    document
      .querySelectorAll("main > section, main > article, main > footer, .desk-nav a[download]")
      .forEach((node) => {
        node.hidden = true;
      });
  });
})();
