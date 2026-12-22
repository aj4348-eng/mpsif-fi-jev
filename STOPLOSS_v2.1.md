# MPSIF Fixed Income Stop-Loss Framework v2.1

**What v2.1 fixes in v2.** (1) Position floor and issuer caps no longer conflict: the floor is
$20k par, with caps of 3% (IG) and 2.5% (HY, BB only). (2) HY that a sleeve is too small to buy
as bonds goes into one short-duration HY ETF pool. Sector HY restrictions apply only where a sleeve
can hold bonds. (3) A combined stress (credit stress plus a flight-to-quality rally) is now part
of sizing, which caps the duration gap at 1.0 year, not 1.5. (4) Interim sector levels are labelled
as judgment. (5) The move from 50% to 25% HY is a mandate change and needs its own IC vote.
(6) Shock-week meetings follow guidebook rule 10 (ad-hoc, 48 hours' notice), with rule 12 kept for
exceptional cases. (7) Stop-limit orders have a fallback. (8) Budget actions take precedence over
the CLO discount rule. (9) R3's rally size is stated once.

Dollar figures use the fund's current value of about $898k and are recalculated monthly.

## 0. Mandate change (new)
v2.1 targets HY at 25% of the 49% credit book (about 12% of the fund). The current mandate is 50%.
Adopting v2.1 therefore needs two IC votes: one to change the mandate, and one to adopt this policy.
If the mandate vote fails, the IC uses Appendix B budgets instead.

## 1. Measurement
Unchanged from v1: relative total return vs. the Agg from the high-water mark; Friday close
triggers; 4-point key-rate rates attribution; credit loss = the residual; Bloomberg composite
ratings. Plus:
- **Early warnings have an action.** A daily reading at 75% of any level freezes additions to that
  budget the same day; the trader tells the PM and Risk Officer.
- **Spread-based shadow measure.** Credit loss excluding carry = Σ sleeve spread duration × change
  in sector spread since the high-water mark. If the shadow passes the next stage's level while the
  total-return measure hasn't, that stage's *review* (not its de-risk action) is triggered.
- **Convexity and ETF tracking** sit in the credit residual. The Risk Officer reports them
  separately when they exceed 0.10% in a week.

## 2. Sizing rule
Positions must fit the budgets. The test runs before the first trade, monthly, and whenever a
sleeve's mix moves more than 10 points. Breaches are cured within 10 trading days.

- **Rates:** the duration gap is the smaller of two caps, rounded down to the nearest 0.25 year:
  - R3 ÷ an 80bp rally in the 10-year (a growth scare) = 1.25% ÷ 0.80 = 1.56 years;
  - (backstop − Appendix A credit loss) ÷ a 60bp rally (a moderate flight to quality alongside the
    credit stress) = (3.0% − 2.3%) ÷ 0.60 = 1.17 years.

  **Gap cap: 1.0 year** (fund duration ≈ 5.0 vs. Agg ≈ 6.0). The combined stress is the one that
  binds. Treasuries run around 5-year duration or as a 2s/10s barbell; IG credit runs intermediate
  (duration 4–5).
- **Credit:** C3 must cover the Appendix A credit stress. With C3 at 2.25% and intermediate IG,
  HY is capped at **25% of the credit book (≈12% of the fund)**.
- If the IC wants larger positions, it raises the budgets per Appendix B; it doesn't run positions
  the budgets can't absorb.

## 3. Rates budget
Levels unchanged. At a 1.0-year gap, one basis point of rally costs about 0.01%:

| Stage | Loss | ≈ Rally | Action |
|---|---|---|---|
| R1 Review | 0.50% | 50bp | Strategist memo; no new duration bets |
| R2 De-risk | 0.90% | 90bp | Cut the gap to 0.5 year |
| R3 Neutral | 1.25% | 125bp | Within ±0.5 year of the Agg; post-mortem |

Curve trades count against the same budget. A smaller gap raises the rally equivalents automatically.

## 4. Credit budget
Levels unchanged: C1 1.25%, C2 1.75%, C3 2.25%.
- **C1:** IC review; freeze new credit risk.
- **C2:** cut active credit risk in half, in this order: EM HY and structured HY to zero; names
  already under review; the HY pool and remaining HY bonds toward 12.5% of the credit book.
  The convex, illiquid tail goes first.
- **C3:** all HY into a duration-matched short IG blend (a 1–5 year IG ETF); EM to IG only;
  structured to AAA/AA floating only.
- **Duration neutrality:** every credit action is paired with a Treasury adjustment, so the fund's
  key-rate profile vs. the Agg is unchanged unless an R-stage says otherwise.

## 5. Fund backstop, shock weeks, execution
- **Backstop** unchanged: 2.0% joint review; 3.0% full reset to Agg tracking. The budgets add up to
  more than the backstop on purpose. Appendix A2 shows the combined stress stays just inside 3.0%.
- **Shock week:** a weekly loss of 1.0% or more in either budget, or 1.5% in total, has the PM call
  an ad-hoc IC meeting under guidebook rule 10 (48 hours' notice). Pre-approved stage actions
  (section 13) don't wait for that meeting. Guidebook rule 12 (emergency meeting on immediate
  notice) applies only in exceptional circumstances: a loss at or beyond the 3.0% backstop within a
  week, or a default-sell trigger.
- **Stage skipping:** a weekly close that passes more than one level lands at the highest level
  passed; the skipped stages' actions execute together.
- **Execution:** the decision is immediate. Execution is in thirds over up to 5 trading days with
  limit orders, and the trader may not wait beyond day 5 for a better price. For sales a sleeve
  trigger starts, a CLO/ABS ETF trading more than 2.5% below its NAV executes over 10 trading days,
  unless fundamentals have broken. **Budget-stage and backstop sales always use the 5-day protocol,
  whatever the discount** (see section 6).
- Anti-stalling rule unchanged (6 weeks).

## 6. Precedence order
1 Fund backstop → 2 Budgets → 3 HY/IG band → 4 Sector levels → 5 Sleeve triggers → 6 Bond and ETF
triggers.

A higher-level action re-centers every lower-level target: band center, sleeve targets scaled pro
rata, sector levels recalibrated. While a higher-level stage is active, no lower-level rule may add
risk or slow a sale the higher level requires, including the CLO discount rule. The one upward
override: a default-sell bond trigger executes regardless of stage.

## 7. HY/IG tolerance band
Measured across the 49% outside Treasuries and MBS.

| | HY share of the credit book |
|---|---|
| Target | 25% |
| Inner band (where rebalancing lands) | 22.5–27.5% |
| Soft band (rebalance within 10 trading days) | 20–30% |
| Hard limit (rebalance immediately) | 15–35% |

The band is suspended while a credit stage is active, and the stage target becomes the band center
(C2: 12.5%; C3: 0%). It is re-centered at re-entry. Each sleeve stays within ±10 points of its
target. CCC and fallen-angel handling unchanged; issuer caps in section 9.

## 8. Sleeve targets and sector review levels

| Sleeve | IG/HY | HY slice | How the HY is held | L1 review | L2 de-risk | L1 in fund bp |
|---|---|---|---|---|---|---|
| Financials | 90/10 | $6k | HY pool | 3.0% | 4.5% | 21 |
| Energy | 35/65 | $41k | Up to two BB bonds (E&P, midstream, services) | 10.5% | 16.0% | 74 |
| Healthcare | 90/10 | $6k | HY pool | 3.0% | 4.5% | 21 |
| Consumer | 85/15 | $9k | HY pool | 2.0% | 3.0% | 14 |
| Media & Tech | 80/20 | $13k | HY pool | 3.0% | 4.5% | 21 |
| EM | 65/35 | $22k | One BB bond from a commodity exporter, or an EM HY ETF | 3.5% | 5.5% | 25 |
| Structured | 85/15 | $9k | BB CLO ETF, floating only; no mezzanine CMBS, no subprime ABS | 3.0% | 4.5% | 21 |

- **HY pool.** HY slices below the $20k floor (Financials, Healthcare, Consumer, Media & Tech:
  3.85% of the fund, about $35k) are held together in one U.S.-listed short-duration HY ETF. The
  pool's sector mix is the ETF's; the sector restrictions above don't apply to it. The macro tilt is
  expressed through Energy, EM and the IG side. The pool's review is spread-based: HY index spread
  150bp or more wider than at the high-water mark, via the shadow measure.
- **Aggregate HY** = 11.9% of the fund = 24.3% of the credit book.
- **Interim levels are judgment.** They were set from v1's levels with the new mixes in mind, not by
  formula. They must be re-run with the 90th-percentile method within 4 weeks of adoption. For
  sleeves whose HY sits in the pool, the re-run uses an IG-only peer.
- **Peers:** mix-matched LQD/HYG blends (LQD alone for pooled sleeves); EM via EMB / EM HY indices;
  structured via an 85/15 AAA/BB CLO ETF blend.
- **Concentration** unchanged: no sleeve above 40% of the credit budget (Energy's 74bp is 33% of C3).
  L1/L2 actions and "no full sector exit" unchanged.

## 9. Individual bonds, ETFs and issuer caps
v1 section 6 (spread and fundamental triggers, default-sell list) carried over in full. Plus:
- **Floor:** individual bonds only for positions of at least **$20k par** that can be bought within
  half a point of the evaluated price. Below that, the sleeve uses ETFs, and the ETF and sector
  rules apply.
- **Issuer caps:** IG ≤ 3% of the fund (about $27k); HY ≤ 2.5% (about $22k), BB-rated only. At most
  three HY issuers held as bonds fund-wide. A single HY default at 40% recovery then costs at most
  about 1.5% of the fund, inside C3.
- **Implied today:** two IG bonds each in Financials, Healthcare, Consumer, Media & Tech and EM
  ($40–57k slices); one IG bond in Energy ($22k); up to two Energy HY bonds and one EM HY bond.
  Structured is all ETFs.

## 10. Sleeve-specific triggers
v1 section 8 carried over. "Hedges roll off" under Energy refers to issuers' commodity hedges.
Triggers already breached at adoption are handled under section 13.

## 11. Re-entry
v1 items 1–7 carried over. Re-entry sizes must pass the sizing test at the budgets then in force. So
the two-thirds penalty after a second reset shrinks positions automatically: gap ≤ 0.75 year and HY
≤ about 17% of the credit book for the rest of the semester.

## 12. Vacation mode
- **ETFs:** stop-limit orders, with the stop at 2 standard deviations of the 3-month return
  distribution (3-year lookback) below the last close, and the limit 1% below the stop. **If a
  stop-limit hasn't filled by the next close, it becomes a pre-approved sell executed in thirds over
  3 trading days.**
- **Individual bonds:** pre-approved conditional sell instructions tied to the default-sell triggers.
- R2/R3 and C2/C3 are pre-approved for the trader to execute after faculty sign-off.
- The band is suspended during vacations: no buying into weakness without an IC vote.

## 13. Adoption
1. Mark every trigger to market on adoption day. Any trigger already breached gets an IC vote: act,
   or re-base the level with a written reason. No silent waivers.
   **Known breach today:** HY is 42.9% of the credit book (HYG at 21% of the fund), above the 35%
   hard limit. Duration is about 5.9 years vs. about 6.0 for the Agg, within the gap cap.
2. Set the high-water mark at adoption.
3. Run the sizing test on the initial portfolio before the first trade.
4. Recalibrate sector levels for the v2.1 mixes within 4 weeks.

## 14. Governance and reporting
Pre-approval, faculty sign-off, 1-business-day execution, records and post-mortems unchanged. The
weekly Risk Officer report has fixed fields:
- relative return since the high-water mark;
- rates loss and credit loss;
- the spread-based shadow measure;
- stage status;
- the sizing test: gap, HY share, Appendix A credit stress vs. C3, and Appendix A2 vs. the backstop;
- band position;
- sector levels and the HY pool's spread review;
- a trigger dashboard (each trigger: level, current reading, status);
- open reviews with due dates.

## Appendix A: credit stress
HY +500bp, IG +150bp, EM IG +200bp, EM HY +600bp, structured IG +100bp, structured HY +600bp,
MBS +50bp. Spread durations: HY 3.5, IG 4.75 (intermediate), EM 5, structured IG 3, structured HY 4.

| Book | Fund loss | Agg loss | Relative |
|---|---|---|---|
| v2.1 (HY corporates 8.4%, IG corporates 26.6%, EM 7%, structured 7%) | ≈ 5.0% | ≈ 2.7% | **≈ 2.3%, matching C3** |
| v1 (3-year gap, 50% HY, full-curve IG) | | | ≈ 4.3%, about twice C3 |

The v2.1 fund loss is made up of HY corporates 1.5%, IG corporates 1.9%, EM 1.2% and structured
0.4%. MBS adds about −0.1% relative. Using a short-duration HY ETF for the pool lowers HY spread
duration below 3.5, so these figures are slightly conservative.

## Appendix A2: combined stress (new)
Appendix A plus a 60bp rally in the 10-year. At the 1.0-year gap: 2.3% credit + 0.6% rates =
**2.9%, just inside the 3.0% backstop**. At v2's 1.5-year gap it would have been 3.2%, setting off a
full reset in the scenario the policy is sized for. A deeper flight to quality (80bp or more) would
still reach the backstop; that is accepted, because the backstop exists for joint losses.

## Appendix B: if the IC keeps the v1 positions (or the mandate vote fails)
The self-consistent budgets for a 3-year gap and 50% HY are approximately:

| Budget | Levels |
|---|---|
| Rates | 1.0 / 1.8 / 2.5% (R3 ≈ 83bp) |
| Credit | 2.5 / 3.5 / 4.5% (C3 ≈ Appendix A at v1 mixes) |
| Backstop | 4.0 / 6.0% |

The IC must record that it accepts a worst-case relative drawdown in the low-to-mid teens: roughly a
third of the equity sleeves' budget, inside a sleeve the MPSIF benchmark holds for downside
protection.
