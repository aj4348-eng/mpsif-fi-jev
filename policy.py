"""Turn Jev answers and 8-K item numbers into a monitor action.

Thresholds start from TypeSafe defaults (0.7 yes; no raised to 0.35). Recalibrate them on
past filings with known outcomes before relying on them.
"""

YES = 0.7
NO = 0.35  # raised from 0.3: answers near 0.3 flipped between CHECK and LOG across runs
IMPACT_REVIEW = 2.5      # between "modestly negative" and "significantly negative"
IMPACT_CONFIDENCE = 0.5  # below this the impact score is too split to trust
POSITIVE_IMPACT = 1.0    # at or below "no meaningful credit impact"

# Exact 8-K item lookups stay in code.
ITEM_FLAGS = {
    "1.03": "bankruptcy or receivership",
    "2.04": "triggering event accelerating an obligation",
    "4.01": "auditor change",
    "4.02": "non-reliance on prior financials",
    "5.02": "officer or director change",
}
ESCALATE_TRIGGERS = {"default_or_distress"}
INFO_TRIGGERS = {"credit_positive_deleveraging", "new_debt"}  # reported, never open a review alone


def decide(answers: dict, items: list[str]) -> dict:
    nouls = {k: a.noul for k, a in answers.items() if a.type == "noul"}
    impact = answers["bondholder_impact"]
    review_triggers = {k: v for k, v in nouls.items() if k not in INFO_TRIGGERS}

    hits = sorted(k for k, v in review_triggers.items() if v >= YES)
    unsure = sorted(k for k, v in review_triggers.items() if NO < v < YES)

    # A covenant amendment inside a clearly credit-positive deal (e.g. an extended,
    # upsized revolver) is a CHECK, not a REVIEW.
    if ("covenant_issue" in hits and impact.score <= POSITIVE_IMPACT
            and nouls.get("credit_positive_deleveraging", 0) >= YES):
        hits.remove("covenant_issue")
        unsure = sorted(unsure + ["covenant_issue (credit-positive deal)"])
    item_flags = [f"{i} {ITEM_FLAGS[i]}" for i in items if i in ITEM_FLAGS]

    if any(nouls.get(k, 0) >= YES for k in ESCALATE_TRIGGERS) or "1.03" in items:
        action = "ESCALATE"   # possible credit event: stop-loss v3 section 6 calls for an IC review within 1 business day
    elif hits or impact.score >= IMPACT_REVIEW:
        action = "REVIEW"     # analyst pair looks this week; information only, no trading restriction
    elif unsure or impact.confidence < IMPACT_CONFIDENCE or item_flags:
        action = "CHECK"      # a person looks before it is logged
    else:
        action = "LOG"

    return {"action": action, "hits": hits, "unsure": unsure, "item_flags": item_flags}
