"use strict";
/* Data-fetching layer for Strata research desk. */
(function (root) {
  async function requestJson(path, options) {
    const response = await fetch(path, { signal: AbortSignal.timeout(10000), ...options });
    const data = await response.json();
    if (!response.ok) {
      throw new Error(data.error || "Request failed");
    }
    return data;
  }

  const StrataApi = {
    fetchSnapshot: () => requestJson("/api/export"),
    fetchRbiReplay: () => requestJson("/api/rbi-replay"),
    fetchEvidence: (symbol) => requestJson("/api/evidence?" + new URLSearchParams({ symbol })),
    fetchEvaluation: () => requestJson("/api/evaluation"),
    fetchLiveQuote: (symbol) => requestJson("/api/live-quote?" + new URLSearchParams({ symbol })),
    submitShock: (payload) => requestJson("/api/shock", {
      method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
    }),
    submitClaimReview: (payload) =>
      requestJson("/api/review", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      }),
  };

  root.StrataApi = StrataApi;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = StrataApi;
  }
})(typeof globalThis !== "undefined" ? globalThis : window);
