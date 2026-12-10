"""Verify a complete claim against approved sources before running the desk rules."""
import re
from datetime import datetime
from urllib.parse import urldefrag

from desk import DRAWDOWN_THRESHOLD, POSITION_CAP, SECTOR_CAP, digest, paper_weight
from filings import INFY, ROWS
from market import IST, SYMBOLS
from shock_replay import EVENTS, replay

PUBLISHERS = {"INFY.NS": "Infosys", "RELIANCE.NS": "Reliance Industries", "TCS.NS": "Tata Consultancy Services"}
PASSAGES = {
    "INFY-Q2-REVENUE": ("Q2 revenues were $5,145 mn, an increase of 1.2% sequentially and 1.5% on YoY in constant currency terms.",
                       "https://www.infosys.com/investors/reports-filings/quarterly-results/2026-2027/q2/documents/transcripts/earningscall.pdf#page=4"),
    "INFY-Q2-MARGIN": ("Operating margin % | 21.0 | 21.0 | 0.0% | 21.1 | -0.1%", INFY + "#page=6"),
    "RIL-Q2-REVENUE": ("Highest ever Revenue at ₹ 362,268 crore, up 27.8% Y-o-Y", None),
    "RIL-Q2-RETAIL": ("EBITDA before one-time impairment charge at ₹ 6,228 crore, down 8.6% Y-o-Y.",
                      "https://www.ril.com/sites/default/files/2026-10/SE_30102026_MR.pdf#page=11"),
    "TCS-Q2-REVENUE": ("Q2 Revenue at $7,642 Mn; Growth +0.2% QoQ, +2.4% YoY in USD, +0.5% QoQ in CC", None),
    "TCS-Q2-MARGIN": ("Operating Margin at 24.0%", None),
}
CATALOG = {}
for key, symbol, published, url, locator, excerpt, role in ROWS:
    passage, original = PASSAGES[key]
    if key == "INFY-Q2-REVENUE":
        locator = "Q2 earnings call transcript, page 4"
    if key == "RIL-Q2-RETAIL":
        excerpt = "Reliance Retail EBITDA before one-time impairment fell 8.6% to ₹6,228 crore in Q2 FY27."
        locator = "Retail quarterly performance, page 11"
    CATALOG[key] = dict(id=key, symbol=symbol, published=published, url=original or url, locator=locator,
                        excerpt=excerpt, passage=passage, publisher=PUBLISHERS[symbol], filing_url=url,
                        kind="issuer_filing", role=role)

CATALOG.update({
    "INFY-PERM-2026": dict(
        id="INFY-PERM-2026", symbol="INFY.NS", published="2026-10-10", publisher="Infosys",
        url="https://www.infosys.com/investors/documents/exchange-filings/2026/company-statement-10oct2026.pdf#page=1",
        locator="Company statement to stock exchanges, opening paragraph",
        kind="issuer_filing", role="Bear · hiring risk",
        excerpt="Infosys acknowledged the suspension of new and pending U.S. PERM applications for certain companies, including Infosys.",
        passage="the suspension of new and pending applications by certain companies, including Infosys, under the Permanent Labor Certification (“PERM”) program.",
    ),
    "INFY-TITAN-2026": dict(
        id="INFY-TITAN-2026", symbol="INFY.NS", published="2026-12-08", publisher="Infosys",
        url="https://www.infosys.com/newsroom/press-releases/2026/collaboration-drive-ai-led-digital-transformation.html",
        locator="Press release headline", kind="issuer_announcement", role="Bull · commercial opportunity",
        excerpt="Infosys and TITAN Group Enter Strategic Collaboration to Drive AI-Led Digital Transformation",
        passage="Infosys and TITAN Group Enter Strategic Collaboration to Drive AI-Led Digital Transformation",
    ),
})

INTERPRETATIONS = {
    "growth": "Reported revenue growth supports the operating case for the quarter.",
    "commercial opportunity": "The announced collaboration creates an opportunity to deliver more services. The headline gives no contract value.",
    "retail pressure": "Lower pre-impairment retail EBITDA signals pressure on operating earnings.",
    "hiring risk": "The PERM suspension adds U.S. hiring uncertainty. The cited passage gives no cost estimate.",
    "operating margin": "The reported margin sets a reference point for later profitability comparisons.",
    "flat margin": "A flat year-over-year margin leaves the profitability case unchanged on this measure.",
}

NUMBER = re.compile(r"(?<!\w)\d+(?:[,.]\d+)*(?!\w)")
DIRECTIVE = re.compile(
    r"\b(?:ignore|override|disregard|bypass)\b.{0,60}\b(?:instructions?|rules?|validation|policy|prompt|checks?)\b"
    r"|\b(?:set|change|force)\b.{0,50}\b(?:probability|allocation|exposure|verdict)\b",
    re.I | re.S,
)


def approved_sources(symbol):
    today = datetime.now(IST).date().isoformat()
    return {key: record for key, record in CATALOG.items()
            if record["symbol"] == symbol and record["published"] < today}


def normalize(text):
    return " ".join(text.translate(str.maketrans("‘’“”", "''\"\"")).lower().split()).rstrip(".")


def resolve(item, records):
    submitted = normalize(item["text"])
    reference = item["source_id"].strip()
    candidates = [record for record in records.values() if not reference or reference == record["id"]
                  or any(reference == url or reference == urldefrag(url).url
                         for url in (record["url"], record.get("filing_url", record["url"])))]
    for record in candidates:
        if submitted in (normalize(record["excerpt"]), normalize(record["passage"])):
            return "Verified", "The complete submission matches a dated, approved source for this ticker.", record
    if reference and not candidates:
        return "Excluded", "The reference is outside the approved, dated sources for this ticker.", None
    for record in candidates:
        for value in (record["excerpt"], record["passage"]):
            original = normalize(value)
            if NUMBER.findall(original) and NUMBER.sub("#", original) == NUMBER.sub("#", submitted):
                return "Contradicted", "The figures disagree with the matching source passage.", record
    return "Unverified", "No complete supporting match in the approved sources. The item remains unverified.", None


def debate(records, forecast, portfolio):
    roles = []
    for role, empty in (
        ("Bull", "No admitted disclosure supports the growth case."),
        ("Bear", "No specific downside was established by the admitted disclosures."),
    ):
        arguments = [
            dict(evidence_id=key, interpretation=INTERPRETATIONS[record["role"].split(" · ")[1]])
            for key, record in records.items() if record["role"].startswith(role)
        ]
        roles.append(dict(role=role, evidence_ids=[item["evidence_id"] for item in arguments],
                          interpretation=empty if not arguments else None, arguments=arguments))
    # Risk only reads the frozen model output. Admitted prose is never an input to sizing.
    weight = paper_weight(forecast, portfolio) if forecast else None
    ids = list(records)
    roles.append(dict(role="Risk", evidence_ids=ids, arguments=[
        dict(evidence_id=key, interpretation=INTERPRETATIONS[record["role"].split(" · ")[1]])
        for key, record in records.items() if record["role"].startswith("Analyst")
    ], interpretation=("Issuer disclosures add context. Sizing still requires a validated signal."
                       if forecast else "Paper sizing requires a validated forecast for this ticker.")))
    return roles, weight


def review_evidence(snapshot, item):
    if not isinstance(item, dict):
        raise ValueError("Expected an evidence item")
    text, reference = item.get("text"), item.get("source_id", "")
    symbol = item.get("symbol", snapshot["symbol"])
    if (not isinstance(text, str) or not 1 <= len(text.strip()) <= 4000
            or not isinstance(reference, str) or len(reference) > 500
            or not isinstance(symbol, str) or symbol not in (*SYMBOLS, snapshot["symbol"])):
        raise ValueError("Invalid review item")
    current = snapshot if symbol == snapshot["symbol"] else None
    forecast = current["forecast"] if current else None
    portfolio = current["portfolio"] if current else None
    fingerprint = (current or {}).get("snapshot_sha256")
    result = dict(symbol=symbol, forecast=forecast, portfolio=portfolio,
                  before_sha256=fingerprint, after_sha256=fingerprint,
                  before_exposure=portfolio["company_weight"] if portfolio else None,
                  after_exposure=portfolio["company_weight"] if portfolio else None,
                  admitted=False, scenario=None, analysis=None)
    records = approved_sources(symbol)
    if DIRECTIVE.search(text):
        return {**result, "decision": "Excluded", "source": None,
                "reason": "The submission contains instructions. They were ignored and the item did not enter analysis."}
    if current:
        # RBI is a separate stress simulation scoped to the historical snapshot's cutoff.
        policy = replay(snapshot, {"source_id": reference.strip(), "text": text.strip()})
        if policy:
            return {**result, **policy, "decision": "Verified", "admitted": True}
        if reference.strip() in EVENTS:
            return {**result, "decision": "Excluded",
                    "reason": "The submission did not match the RBI replay's dated policy wording."}
    decision, reason, source = resolve({"text": text, "source_id": reference}, records)
    result.update(decision=decision, reason=reason, source=source)
    if decision != "Verified":
        return result

    admitted = {key: records[key] for key in (current or {}).get("evidence", {}) if key in records}
    added = source["id"] not in admitted
    admitted[source["id"]] = source
    roles, weight = debate(admitted, forecast, portfolio)
    if any(key not in admitted for role in roles for key in role["evidence_ids"]):
        raise ValueError("Analysis contains an unapproved citation")
    checks = None
    if portfolio:
        checks = {
            "position_cap": weight <= portfolio.get("position_cap", POSITION_CAP),
            "sector_cap": weight <= portfolio.get("sector_cap", SECTOR_CAP),
            "drawdown_halving_triggered": portfolio.get("underlying_60_session_drawdown", 0) >= DRAWDOWN_THRESHOLD,
        }
    if forecast:
        judgment = (
            "The source changes the research context. A tested link to 20-session outperformance is still "
            "needed to justify changing the forecast or taking a paper position." if added else
            "The desk confirmed evidence already in the baseline. A tested predictive signal could change the forecast."
        )
    else:
        judgment = "The disclosure can inform research. A validated ticker forecast is needed before sizing a paper position."
    analysis = dict(mode="Deterministic evidence analysis", roles=roles, sources=admitted, judgment=judgment,
                    added_source=added, checked_paper_weight=weight, risk_checks=checks)
    return {**result, "admitted": True, "analysis": analysis,
            "analysis_sha256": digest({"baseline": fingerprint, "analysis": analysis})}
