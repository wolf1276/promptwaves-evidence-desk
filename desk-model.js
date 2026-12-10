"use strict";
/* Pure interpretation & view-model layer for Strata research desk. */
(function (root) {
  function formatPercent(value) {
    return new Intl.NumberFormat("en", {
      style: "percent",
      maximumFractionDigits: 2,
    }).format(value);
  }

  function buildTamperedClaim(excerpt) {
    if (!excerpt) {
      return "Unverified rumor: company earnings doubled overnight.";
    }
    if (/\d+\.\d+%/.test(excerpt)) {
      return excerpt.replace(/\d+\.\d+%/, "9.5%");
    }
    if (/\d+\s+basis points/.test(excerpt)) {
      return excerpt.replace(/\d+\s+basis points/, "75 basis points");
    }
    return excerpt + " (altered figure)";
  }

  function pickPrimaryFiling(snapshot) {
    const evidence = snapshot.evidence || {};
    for (const [id, record] of Object.entries(evidence)) {
      if (record && record.kind === "issuer_filing") {
        return { source_id: id, text: record.excerpt, record };
      }
    }
    return null;
  }

  function summarizeBenchmarkRows(snapshot) {
    const ev = snapshot.evaluation;
    if (!ev) return [];
    const source =
      (ev.model_benchmark && ev.model_benchmark.expanded12_holdout) || ev.test || {};
    return Object.entries(source).map(([model, m]) => ({
      model,
      rows: m.rows,
      accuracy: formatPercent(m.accuracy),
      balancedAccuracy:
        typeof m.balanced_accuracy === "number"
          ? formatPercent(m.balanced_accuracy)
          : "—",
      brier: Number(m.brier).toFixed(4),
      coverage: typeof m.coverage === "number" ? formatPercent(m.coverage) : "—",
    }));
  }

  function buildResearchViewModel(snapshot) {
    const isHistorical = snapshot.data_mode === "provider_daily_close";
    const ev = snapshot.evaluation || null;
    const selectedMetric = ev && ev.test ? ev.test[ev.selected_model] : null;
    const abstaining =
      snapshot.forecast.decision_state === "ABSTAIN_CASH" ||
      snapshot.portfolio.company_weight === 0;

    const question =
      snapshot.research_question ||
      (isHistorical
        ? `As of ${snapshot.forecast.as_of_date} NSE close: Will ${snapshot.symbol} ${snapshot.forecast.target}?`
        : `Offline fixture session ${snapshot.forecast.as_of_day}: Will ${snapshot.symbol} ${snapshot.forecast.target}?`);

    const modelSummary = isHistorical && ev && selectedMetric
      ? `${ev.provider} · ${ev.as_of_date} · Held out: ${formatPercent(selectedMetric.accuracy)} acc / ${Number(selectedMetric.brier).toFixed(4)} Brier (n=${selectedMetric.rows})`
      : `${snapshot.forecast.model} · cutoff session ${snapshot.forecast.as_of_day}`;

    const uncertaintyBadge = abstaining
      ? "ABSTAIN — 100% PAPER CASH (INSUFFICIENT VALIDATED EDGE)"
      : "ACTIVE PAPER POSITION (WITHIN RISK CAPS)";

    const primaryFiling = pickPrimaryFiling(snapshot);

    return {
      isHistorical,
      dataModeLabel: isHistorical ? "HISTORICAL SNAPSHOT (NOT LIVE)" : "OFFLINE TEST FIXTURE",
      question,
      probabilityText: formatPercent(snapshot.forecast.probability),
      targetText: `${snapshot.symbol} · ${snapshot.forecast.target}`,
      modelSummary,
      uncertaintyBadge,
      uncertaintyNote:
        snapshot.forecast.uncertainty_note ||
        (abstaining
          ? "No candidate beat the predeclared validation Brier gate; desk abstains to 100% paper cash."
          : "Paper allocation sized under 15% position cap and 15% drawdown halving rule."),
      snapshotHashShort: (snapshot.snapshot_sha256 || "").slice(0, 16),
      weightText: formatPercent(snapshot.portfolio.company_weight),
      cashText: `${formatPercent(snapshot.portfolio.cash_weight)} in paper cash`,
      riskRule: snapshot.portfolio.risk_rule,
      canReplayRbi: isHistorical && ev && ev.as_of_date > "2026-12-04",
      primaryFiling,
      tamperedDemo: primaryFiling
        ? {
            source_id: primaryFiling.source_id,
            text: buildTamperedClaim(primaryFiling.text),
          }
        : {
            source_id: "SIM-MACRO-01",
            text: "Fixture: policy rate rises by 75 basis points.",
          },
      benchmarkRows: summarizeBenchmarkRows(snapshot),
      benchmarkNote:
        ev && ev.model_benchmark
          ? ev.model_benchmark.promotion_verdict
          : "",
    };
  }

  const StrataModel = {
    formatPercent,
    buildTamperedClaim,
    pickPrimaryFiling,
    summarizeBenchmarkRows,
    buildResearchViewModel,
  };

  root.StrataModel = StrataModel;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = StrataModel;
  }
})(typeof globalThis !== "undefined" ? globalThis : window);
