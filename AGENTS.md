# PromptWaves Strata

Graphify is required for repository exploration. Start with `graphify-out/GRAPH_REPORT.md` and use `graphify def`, `graphify callers`, or `graphify query` to locate the relevant code before doing a broad source scan. If the graph is missing, generate it locally with `graphify update .`. Verify any behavior you plan to change in the referenced source and run the relevant tests. Refresh the graph with `graphify update . --force` after code changes. Keep graph outputs, raw market data, and credentials out of Git.
