"""Jev questions for the 8-K trigger monitor.

Every question reads the same state (issuer, holding context and filing text) and is
sent in one request. Thresholds and actions live in policy.py, not here.
"""

from typesafe_sdk import Choice, Noul, NoulCriteria, Score

EVENT_TYPE = Choice(
    instructions="What is the main event reported in `filing.text`?",
    criteria={
        "earnings_results": "Quarterly or annual financial results, or updated financial guidance",
        "debt_financing": "New bonds or loans, refinancing, tender offers, or changes to a credit facility",
        "rating_or_outlook": "A credit rating or outlook action",
        "m_and_a": "An acquisition, merger, spin-off or asset sale",
        "shareholder_return": "Share buybacks, dividends or other payouts to shareholders",
        "leadership_change": "Departure or appointment of executives or directors",
        "legal_regulatory": "Litigation, settlements, investigations or regulatory actions",
        "restructuring_distress": "Missed payments, forbearance, bankruptcy, distressed exchanges or going-concern doubts",
        "routine_admin": "Shareholder meeting votes, bylaw changes or other routine corporate housekeeping",
        "other": "None of the above",
    },
)

# One Noul per filing trigger worth an analyst's attention. Several may apply at once.
# Under stop-loss v3 these inform reviews; they never restrict trades.
TRIGGERS = {
    "covenant_issue": Noul(
        instructions="Does the filing report a breach, waiver or amendment of a debt covenant?",
        criteria=NoulCriteria(
            true="A covenant breach, waiver, forbearance or an amendment that loosens or resets covenants",
            false="No covenant breach, waiver or amendment is reported",
        ),
    ),
    "debt_funded_payout_or_lbo": Noul(
        instructions="Does the filing report a leveraged buyout, a recapitalisation, or share buybacks or dividends funded with new debt?",
    ),
    "debt_funded_acquisition": Noul(
        instructions="Does the filing report an acquisition that will be paid for mainly with new debt?",
    ),
    "new_debt": Noul(
        instructions="Does the filing report the issuer taking on new debt or increasing its borrowing capacity, other than refinancing existing debt at a similar amount?",
    ),
    "guidance_cut": Noul(
        instructions="Does the filing lower the issuer's financial guidance or outlook?",
        criteria=NoulCriteria(
            true="Guidance for revenue, earnings, cash flow or margins is reduced or withdrawn",
            false="Guidance is raised, kept unchanged, or not mentioned",
        ),
    ),
    "weaker_results": Noul(
        instructions="Do the reported results show materially weaker profitability or cash flow than the same period a year earlier?",
    ),
    "liquidity_stress": Noul(
        instructions="Does the filing indicate liquidity stress, such as doubts about going concern, difficulty refinancing upcoming maturities, or a drawdown of the revolver to preserve cash?",
    ),
    "default_or_distress": Noul(
        instructions="Does the filing report a missed interest or principal payment, an event of default, a distressed debt exchange, or a bankruptcy filing?",
    ),
    "auditor_or_reporting_issue": Noul(
        instructions="Does the filing report an auditor change, a restatement, non-reliance on prior financial statements, or a late filing?",
    ),
    "senior_exec_departure": Noul(
        instructions="Does the filing report that the CEO, CFO or treasurer is leaving or has been removed?",
        criteria=NoulCriteria(
            true="The CEO, CFO or treasurer departs, resigns, retires or is removed",
            false="No departure of these officers; director changes and other appointments do not count",
        ),
    ),
    "credit_positive_deleveraging": Noul(
        instructions="Does the filing report debt repayment, an asset sale used to repay debt, or another step that clearly lowers leverage?",
    ),
}

BONDHOLDER_IMPACT = Score(
    instructions="How does the event in `filing.text` affect holders of this issuer's bonds?",
    criteria=[
        "Clearly positive for bondholders, such as debt repayment or materially stronger results",
        "No meaningful credit impact; routine or administrative news",
        "Modestly negative; worth noting in the weekly summary but no action needed",
        "Significantly negative; the analyst pair should review the position this week",
        "Severe; could lead to default, a distressed exchange or a downgrade to CCC, needing immediate attention",
    ],
)


def kill_criterion_question(criterion: str) -> Noul:
    """One Noul per kill criterion written in the holding's pitch."""
    return Noul(
        instructions={
            "question": "Does `filing.text` report an event or result that meets this kill criterion for our bond position?",
            "kill_criterion": criterion,
        },
    )


def build_questions(kill_criteria: list[str]) -> dict:
    questions = {"event_type": EVENT_TYPE, "bondholder_impact": BONDHOLDER_IMPACT, **TRIGGERS}
    for i, criterion in enumerate(kill_criteria):
        questions[f"kill_{i}"] = kill_criterion_question(criterion)
    return questions
