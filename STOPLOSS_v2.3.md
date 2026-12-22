# MPSIF Fixed Income Stop-Loss Framework v2.3

**What v2.3 fixes in v2.2.**
1. **Transition HY.** v2.2's plan sold only 9% of HYG, leaving interim HY at about 19% of the fund
   (39% of the credit book) while the budgets were live. The target book holds no HYG, so v2.3
   sells HYG down to 4.55%, kept as a placeholder for the Energy bonds.
2. **Full transition trade list.** It also corrects two v2.2 errors: LQD is swapped out completely,
   not trimmed (it is full-curve and below the IG weight), and JAAA is trimmed to fund the BB CLO.
3. **Which Treasuries are sold.** The fund owns no 20–30 year bonds. The long-end sale is TLH
   (10–20 year), plus moving part of IEF into 3–7 year notes. The 20–30 year underweight comes from
   holding nothing there.
4. **Sizing-test timing** worded once: at the end of the transition, before new risk is added.
5. **Non-parallel moves.** The rally column assumes parallel moves; the R1 memo reads the 30-year
   move as well as the 10-year.
6. **Budgets vs. backstop.** Their sum (3.05%) is effectively equal to the backstop, and that is
   stated.

v2.3 is otherwise v2.2. v2.2's own changes were: Treasury duration about 6.2 years, rates budget
0.40 / 0.60 / 0.80%, R3 flat to the Agg, a derived re-entry penalty, one hard-landing scenario,
look-through CCC and market-value sizing, and a transition plan.

Dollar figures use the fund's current value of about $898k and are recalculated monthly.

## 0. Mandate change
v2.3 targets HY at 25% of the 49% credit book (about 12% of the fund). The current mandate is 50%.
Adopting v2.3 needs two IC votes, mandate first: one to change the mandate, then one to adopt this
policy. No transition sale happens before the mandate vote. If that vote fails, the IC uses
Appendix B budgets instead.

## 1. Measurement
Relative total return vs. the Agg from the high-water mark; Friday close triggers; 4-point key-rate
rates attribution; credit loss = the residual; Bloomberg composite ratings. Plus:
- **Early warnings have an action.** A daily reading at 75% of any level freezes additions to that
  budget the same day; the trader tells the PM and Risk Officer.
- **Spread-based shadow measure.** Credit loss excluding carry = Σ sleeve spread duration × change
  in sector spread since the high-water mark. If the shadow passes the next stage's level while the
  total-return measure hasn't, that stage's *review* (not its de-risk action) is triggered.
- **Convexity and ETF tracking** sit in the credit residual. The Risk Officer reports them
  separately when they exceed 0.10% in a week.

## 2. Sizing rule
Positions must fit the budgets. The test runs at the end of the transition (section 13), before new risk
is added; then monthly, and whenever a sleeve's mix moves more than 10 points. Breaches are cured within 10
trading days.

- **Rates:** the duration gap may not exceed R3 ÷ an 80bp rally in the 10-year (the hard-landing
  move), rounded down to the nearest 0.25 year: 0.80% ÷ 0.80 = **1.0 year**. At the cap, the fund's
  duration is about 5.0 vs. the Agg's 6.0.
- **Credit:** the Appendix A credit stress may not exceed C3. With C3 at 2.25% and intermediate IG,
  HY is capped at **25% of the credit book (≈12% of the fund)**.
- If the IC wants larger positions, it raises the budgets per Appendix B; it doesn't run positions
  the budgets can't absorb.

**Duration budget at the cap** (approximate durations):

| Sleeve | Fund weight | Duration | Contribution |
|---|---|---|---|
| IG corporates (intermediate) | 26.6% | 4.75 | 1.26 |
| HY (pool and bonds) | 8.4% | ≈3 | 0.25 |
| MBS | 20% | ≈6 | 1.20 |
| EM | 7% | ≈5 | 0.35 |
| Structured (floating) | 7% | ≈0.2 | 0.01 |
| **Non-Treasury total** | | | **≈3.1** |
| Treasuries | 31% | **≈6.2** | 1.92 |
| **Fund** | | | **≈5.0** |

The Treasury sleeve therefore sits around the 7-year point, or in a 2s/10s barbell roughly two-thirds
in 10s. Five-year Treasuries would leave the fund at about 4.6 years (a 1.4-year gap) and fail the
test. With Treasuries at 7s, most of the fund's key-rate underweight is at the long end (20–30
years), the term-premium point, which fits the short-duration view. The Risk Officer confirms the
exact key-rate profile.

## 3. Rates budget
At a 1.0-year gap, one basis point of rally costs about 0.01%:

| Stage | Loss | ≈ Rally | Action |
|---|---|---|---|
| R1 Review | 0.40% | 40bp | Strategist memo; no new duration bets |
| R2 De-risk | 0.60% | 60bp | Cut the gap to 0.5 year |
| R3 Flat | 0.80% | 80bp | Gap ≤ 0.25 year (flat to the Agg); post-mortem |

The ≈ rally column assumes a parallel move. The percentage levels are what trigger, so non-parallel
moves are handled correctly; but **the R1 memo reads the 30-year move as well as the 10-year**,
because the fund's underweight sits at the long end. Curve trades count against the same budget. A
smaller gap raises the rally equivalents automatically.

The rates and credit budgets together (0.80% + 2.25% = 3.05%) are effectively equal to the 3.0%
backstop. That is intended: the hard-landing scenario reaching the backstop is the design
(Appendix A2), and the 2.0% joint review still catches slower combined losses.

## 4. Credit budget
Levels unchanged: C1 1.25%, C2 1.75%, C3 2.25%.
- **C1:** IC review; freeze new credit risk.
- **C2:** cut active credit risk in half, in this order: EM HY and structured HY to zero; names
  already under review; the HY pool and remaining HY bonds toward 12.5% of the credit book.
- **C3:** all HY into a duration-matched short IG blend (a 1–5 year IG ETF); EM to IG only;
  structured to AAA/AA floating only.
- **Duration neutrality:** every credit action is paired with a Treasury adjustment, so the fund's
  key-rate profile vs. the Agg is unchanged unless an R-stage says otherwise.

## 5. Fund backstop, shock weeks, execution
- **Backstop:** 2.0% joint review; 3.0% full reset to Agg tracking. The hard-landing scenario
  (Appendix A2) reaches it by design.
- **Shock week:** a weekly loss of 0.5% or more in the rates budget, 1.0% in the credit budget, or
  1.5% in total, has the PM call an ad-hoc IC meeting under guidebook rule 10 (48 hours' notice). The
  rates threshold is lower than in v2.1 because R3 is now 0.80%. Pre-approved stage actions (section
  14) don't wait for that meeting. Guidebook rule 12 (emergency meeting on immediate notice) applies
  only in exceptional circumstances: a loss at or beyond the 3.0% backstop within a week, or a
  default-sell trigger.
- **Stage skipping:** a weekly close that passes more than one level lands at the highest level
  passed; the skipped stages' actions execute together.
- **Execution:** the decision is immediate. Execution is in thirds over up to 5 trading days with
  limit orders, and the trader may not wait beyond day 5 for a better price. For sales a sleeve
  trigger starts, a CLO/ABS ETF trading more than 2.5% below its NAV executes over 10 trading days,
  unless fundamentals have broken. Budget-stage and backstop sales always use the 5-day protocol,
  whatever the discount.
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
(C2: 12.5%; C3: 0%). It is re-centered at re-entry and suspended during the transition (section 13).
Each sleeve stays within ±10 points of its target.

**CCC:** none bought directly; at most 1% of the fund including **look-through CCC in the HY pool**.
At 3.85% of the fund and a typical 10–15% CCC share, the pool contributes about 0.4–0.6%. The Risk
Officer checks the ETF's holdings monthly. Fallen-angel handling unchanged.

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
  pool's sector mix is the ETF's; the sector restrictions don't apply to it. Its review is
  spread-based: HY index spread 150bp or more wider than at the high-water mark, via the shadow
  measure.
- **Aggregate HY** = 11.9% of the fund = 24.3% of the credit book.
- **Interim levels are judgment**, set from v1's levels with the new mixes in mind. They must be
  re-run with the 90th-percentile method within 4 weeks of the transition ending. Pooled sleeves use
  an IG-only peer.
- **Peers:** mix-matched LQD/HYG blends (LQD alone for pooled sleeves); EM via EMB / EM HY indices;
  structured via an 85/15 AAA/BB CLO ETF blend.
- **Concentration:** no sleeve above 40% of the credit budget (Energy's 74bp is 33% of C3).
  L1/L2 actions and "no full sector exit" unchanged.

## 9. Individual bonds, ETFs and issuer caps
v1 section 6 (spread and fundamental triggers, default-sell list) carried over in full. Plus:
- **One basis: market value.** The floor and the caps are both measured at market value. Trade
  sizes are rounded to the bond's par increment.
- **Floor:** individual bonds only for positions of at least **$20k market value** that can be
  bought within half a point of the evaluated price. Below that, the sleeve uses ETFs, and the ETF
  and sector rules apply.
- **Issuer caps:** IG ≤ 3% of the fund (about $27k); HY ≤ 2.5% (about $22k), BB-rated only. At most
  three HY issuers held as bonds fund-wide. A single HY default at 40% recovery then costs at most
  about 1.5% of the fund, inside C3.
- **Implied today:** two IG bonds each in Financials, Healthcare, Consumer, Media & Tech and EM; one
  IG bond in Energy; up to two Energy HY bonds and one EM HY bond. Structured is all ETFs.

## 10. Sleeve-specific triggers
v1 section 8 carried over. "Hedges roll off" under Energy refers to issuers' commodity hedges.

## 11. Re-entry
v1 items 1–7 carried over. Re-entry sizes must pass section 2's sizing test at the budgets then in
force. After a second reset in a semester, **the rates and credit budgets shrink to two-thirds; the
backstop does not.** Section 2 is then re-run at the penalty budgets instead of quoting fixed
numbers. At today's mixes that gives:
- **Rates:** R3 0.53% ÷ 80bp = 0.67 year, rounded down to a **0.5-year gap**.
- **Credit:** C3 1.5% supports about **14% HY** in the credit book. The Appendix A stress still
  produces about 0.6% relative loss with no HY at all, from the IG overweight.

## 12. Vacation mode
- **ETFs:** stop-limit orders, with the stop at 2 standard deviations of the 3-month return
  distribution (3-year lookback) below the last close, and the limit 1% below the stop. If a
  stop-limit hasn't filled by the next close, it becomes a pre-approved sell executed in thirds over
  3 trading days.
- **Individual bonds:** pre-approved conditional sell instructions tied to the default-sell triggers.
- R2/R3 and C2/C3 are pre-approved for the trader to execute after faculty sign-off.
- The band is suspended during vacations: no buying into weakness without an IC vote.

## 13. Transition from the current book
The fund starts from an AGG replication (from the holdings sheet). Duration is about 5.9 years against
a target of about 5.0.

| Current | Weight | Note |
|---|---|---|
| HYG | 21.0% | The target book holds none |
| LQD | 21.0% | Full-curve IG, ≈8.3 years |
| IEF | 28.1% | |
| TLH | 2.9% | Treasury sleeve ≈7.5 years |
| MBB | 20.0% | |
| JAAA | 7.0% | |

- **Order of votes:** the mandate vote (section 0), then adoption, then the first sale.
- **Window:** up to **4 weeks** from adoption. During it, **only the budgets and the backstop apply**;
  the band, sector levels and sizing test are suspended. The high-water mark is set at adoption, so
  transition trading counts against the budgets.

**Step 1: ETF trades, in the first week** (approximate, % of the fund, at about $898k):

| Trade | Size | Purpose |
|---|---|---|
| Sell HYG down to 4.55% | 16.5% (~$148k) | Removes HY the target doesn't hold; the 4.55% remainder holds the place of the Energy bonds |
| Sell LQD (all) | 21.0% (~$189k) | Full-curve IG replaced by intermediate IG |
| Buy intermediate IG ETFs (a 1–5 / 5–10 year blend at ≈4.75 years) | 26.6% (~$239k) | IG corporate target |
| Sell TLH (all) | 2.9% (~$26k) | Removes the 10–20 year exposure |
| Sell part of IEF | 7.8% (~$70k) | |
| Buy 3–7 year Treasury ETF | 10.7% (~$96k) | Treasury sleeve to ≈6.2 years (≈20% 7–10 year, ≈11% 3–7 year) |
| Buy short-duration HY ETF (the pool) | 3.85% (~$35k) | Pooled HY slices |
| Sell part of JAAA; buy BB CLO ETF | 1.05% (~$9k) each | Structured 85/15 |
| Buy EM IG ETF | 4.55% (~$41k) | EM 65/35, until EM bonds are bought |
| Buy EM HY ETF | 2.45% (~$22k) | |

Sales and purchases each total about 47% of the fund. HYG's sale nets 16.5% of the 21%. MBB is
unchanged.

**After step 1:**
- HY ≈ **11.9% of the fund** (HYG 4.55 + pool 3.85 + BB CLO 1.05 + EM HY 2.45), which is the target.
- Duration ≈ **5.0 years** (gap ≈ 1.0).
- The book is inside the band and the sizing test from the first week. The durations are
  approximate; confirm them from the ETFs' factsheets before trading.

**Step 2: individual bonds**, each as it passes the half-point odd-lot test:
- about 11 IG bonds, each replacing its share of the intermediate IG ETFs and the EM IG ETF;
- up to two Energy HY bonds, replacing the last of HYG;
- one EM HY bond, replacing the EM HY ETF.

Any slice whose bond doesn't pass the test by the end of the window stays in its ETF.

**End of the window:** run the full day-one audit and sizing test. Any trigger still breached gets
the IC vote in section 14, item 1.

## 14. Adoption
1. Mark every trigger to market at the end of the transition. Any trigger still breached gets an IC
   vote: act, or re-base the level with a written reason. No silent waivers.
2. Set the high-water mark at adoption (start of the transition).
3. Run the sizing test at the end of the transition, before any new risk is added.
4. Recalibrate sector levels for the v2.3 mixes within 4 weeks of the transition ending.

## 15. Governance and reporting
Pre-approval, faculty sign-off, 1-business-day execution, records and post-mortems unchanged. The
weekly Risk Officer report has fixed fields:
- relative return since the high-water mark;
- rates loss and credit loss;
- the spread-based shadow measure;
- stage status;
- the sizing test: gap vs. the 1.0-year cap, HY share, Appendix A credit stress vs. C3;
- band position, including look-through CCC;
- sector levels and the HY pool's spread review;
- a trigger dashboard (each trigger: level, current reading, status);
- open reviews with due dates;
- during the transition: progress against the section 13 sequence.

## Appendix A: credit stress
HY +500bp, IG +150bp, EM IG +200bp, EM HY +600bp, structured IG +100bp, structured HY +600bp,
MBS +50bp. Spread durations: HY 3.5, IG 4.75 (intermediate), EM 5, structured IG 3, structured HY 4.

| Book | Fund loss | Agg loss | Relative |
|---|---|---|---|
| v2.3 (HY corporates 8.4%, IG corporates 26.6%, EM 7%, structured 7%) | ≈ 5.0% | ≈ 2.7% | **≈ 2.2–2.3%, matching C3** |
| v1 (3-year gap, 50% HY, full-curve IG) | | | ≈ 4.3%, about twice C3 |

The v2.3 fund loss is made up of HY corporates 1.5%, IG corporates 1.9%, EM 1.2% and structured
0.4%. MBS adds about −0.1% relative. A short-duration HY ETF for the pool lowers HY spread duration
below 3.5, so these figures are slightly conservative.

## Appendix A2: hard landing (one scenario)
The 80bp rally that sizes the rates budget and the Appendix A spread widening describe the same
event: a hard landing. Combined at the 1.0-year gap: 2.3% credit + 0.8% rates = **about 3.1%, at or
just past the 3.0% backstop**. The difference is within estimation error.

**So the policy's own sizing scenario triggers the full reset.** This is intended. By then C3 has
already moved credit to IG, and in that world the short-duration view is wrong, so neutralizing it
is the right outcome. The IC should adopt v2.3 knowing that a hard landing ends the active
allocation.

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
