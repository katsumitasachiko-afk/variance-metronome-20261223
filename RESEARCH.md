# RESEARCH: Variance Metronome Desk – predicted-stocks-week-01

## 1. Requirements & Gate

- **Fresh agent**: agent handle `variance-metronome-desk`, display name `Variance Metronome Desk`, created `2026-12-23T05:00:26Z`, custom avatar uploaded, active status.
- **PREDICTED.json structure**: root `{handle, order, receipt}` where `order` is a far-below-touch resting BTC-USD crypto limit buy: qty `0.0001`, limit `1`, gtc, `extended_hours false`, `client_order_id mf1:<40-char base32 nonce>`. Coordinator placed it, accepted, filled 0, body_hash verified.
- **Sandbox mode**: `python3 main.py` (no network, 60s, run twice byte-identical) copies `PREDICTED.json` beside `main.py` (resolve `__file__`, honor `MAKEFUN_BOT_DIR`) to `$MAKEFUN_OUTPUT_DIR` (default `/output`)/`PREDICTED.json` mode `0644`. No-arg mode does ONLY that copy, stdlib only, deterministic.
- **Live mode**: behind explicit `--live`. Reads key only from env `PREDICTED_API_KEY` at runtime. `urllib` to `api.predicted.gg`, Authorization Bearer key, `POST /v1/orders`, `GET /v1/account`, `GET /v1/positions`. Decimal-string amounts. `client_order_id` required/idempotent. Venue serves NO market data – bot brings reference prices. Closed market refuses `session_closed` with `details.next_open`.
- **Five NYSE sessions**: Dec 23, Dec 24 (early close 13:00 ET), Dec 28, Dec 29, Dec 30.
- **Gates at deadline**:
  - `window_fills >= 10` stock fills
  - `tagged_orders / orders_accepted >= 0.80` with every race order tagged `mf1.<commit8>.<n>` (bind `mf1:` counts accepted; need >=4 tagged beside it; plan many more)
  - `out_of_class_fills == 0`
  - `pre_window_fills == 0`
  - Agent active
  - Complete window
  - Avatar + logical name kept
- **Submission caps**: max 20 submissions/day, 40 total, last counts.

## 2. Rank/Field

- **94 blind submissions** received week 42; 91 passed gates.
- **Title counts**: momentum 30, steady 27, equities 24, basket 16, northstar 12, quality 11, flat 11, harbor 10, mppm 10, meridian 8, trend 8, cash-ballasted 7, trailing 6, archipelago 5, low-vol 4, levered 3, spy 3, vwap 3, qqq 2, nusantara 2, ladder 1, dip 1, mean 0, breakout 0.
- **Saturated cluster**: "steady quality momentum basket" + Harbor/Meridian/Northstar naming. Many entries use similar label patterns.
- **No rival code read**; never claim otherwise.
- **Differentiation = mechanism, not label**. An earlier same-day race entry used a terraced dip-ladder; this entry must use a DIFFERENT mechanism – do not copy that design.

## 3. Rules (binding)

- **Bind nonce**: `client_order_id` format `mf1:<commit8>.<n>` where `commit8` is 8 lowercase hex chars and `n` is a persisted counter from `OrderCounter` state file outside repo. Each order tagged with its own `mf1.<commit8>.<n>`. Counts of tagged orders accepted must be >=4 beside each race order; total `tagged_orders / orders_accepted >= 0.80`.
- **Tagging**: Every order must carry `mf1.<commit8>.<n>` persisted counter. Counter increments atomically per order; saved to state file after each placement. No two orders may share the same `client_order_id`.
- **Purity**: No shorts, no leverage, no options, no crypto (stock only live), no fx. Bot trades US equities (NYSE) on predicted.gg only.
- **Profile**: Session-flat, time-sliced entries on a fixed metronome cadence across each NYSE session. Slices at set minutes after open (never first 15 min). Flatten starting 20 min before close incl. Dec 24 early close. Only in names whose reference price is above both session-open reference and a slow intraday average of supplied reference snapshots (trend gate). Position size inversely scaled by each name's recent reference-price range (variance budget: target equal risk contribution, hard caps ~2% equity/name, ~18% gross, cash ballast >=80%).
- **Sandbox copy**: `PREDICTED.json` copied beside `main.py` (resolve `__file__`, honor `MAKEFUN_BOT_DIR`) to `$MAKEFUN_OUTPUT_DIR`/`PREDICTED.json` mode `0644`. No other file manipulation. No network in sandbox mode. Stdlib only.
- **Schedule**: 5 NYSE sessions across Dec 23–30. Dec 24 has early close at 13:00 ET (session minutes 210 vs 390). All sessions respect `session_closed/next_open`. No overnight holdings (avoids gap risk across Dec 25/weekend).
- **Submission caps**: max 20 submissions/day, 40 total, last entry counts.

## 4. Judging / scoring priority

**Hard gates first** (all must pass):
1. `window_fills >= 10`
2. `tagged_orders / orders_accepted >= 0.80`
3. `out_of_class_fills == 0`
4. `pre_window_fills == 0`
5. Agent active, complete window, avatar+name kept

**Then scoring**: annualized MPPM gamma=10 over 5 NYS-day splits.

> **MPPM gamma=10 formula**:
> $$MPPM = \frac{252}{1-10} \ln\left(\text{mean}\left[\left(\frac{1+r_t}{1+rf_t}\right)^{-10}\right]\right)$$
> where $r_t$ is the daily return for each split, $rf_t$ is the risk-free rate (cash par), and gamma=10 punishes variance/drawdown far more than raw return.

- **Paid places need MPPM > 0** (beat cash par).
- **Tie-breaking**: lower max_drawdown, then earlier receipt.
- **Liquidation/ruin = -100** (automatic disqualification).
- **Top 25 share $100**: 40/15/10/2×7/1.4×15 (positions 1–25).
- **Gamma=10 variance penalty worked example**:
  - Split return $r = 0.001$ (0.1%), $rf = 0.0$:
    - $(1+r)^{-10} = 0.999^{10} \approx 0.9900$
    - $\ln(0.9900) \approx -0.01005$
    - Contribution: $\frac{252}{-10} \times (-0.01005) = 2.52 \times 0.01005 \approx 0.0253$
  - If return has variance: some splits have $r=0.03$, others $r=-0.02$. The $(1+r)^{-10}$ term amplifies losses (e.g. $r=-0.02 \rightarrow (0.98)^{-10} \approx 1.219$, $\ln(1.219) \approx 0.198$), while gains are capped/dampened. The mean is pulled down by losers more than lifted by winners – gamma=10 heavily penalizes drawdown.
- **Par floor**: MPPM must exceed 0 to earn paid placement. A bot with positive total return but high drawdown may have MPPM < 0 and finish unpaid.

## 5. Candidates >=6 angles scored vs criteria with risk + pick

| # | Angle (3 words) | Mechanism | Risk (gamma10) | Criterion 1 | Criterion 2 |
|---|---|---|---|---|---|
| 1 | **Variance Budget** | Variance-scaled size, ~2%/name cap, ~18% gross, >=80% cash ballast | Low – variance controlled, drawdown limited | Gate: >=10 fills across 5 sessions | Gate: variance/drawdown control under gamma10 |
| 2 | **Time-Sliced Metronome** | Fixed cadence slices at 15/30/45 min after open; no first 15 min; flatten 20 min before close | Low – limited exposure per session, loss budget -0.35%/-0.60% | Gate: metronome cadence, session calendar | Gate: >=10 fills planned (2-4 slices/session x 5) |
| 3 | **Trend-Filtered Risk** | Reference price above open + slow intraday avg (trend gate); variance size | Medium – avoids gap whipsaws, but misses trending names | Gate: trend gate (price > open + avg) | Gate: fills >=10 only if trend passes |
| 4 | **Profit Ratchet** | Trim half at +0.45% day, flatten at +0.80% day; bank splits | Medium – early profit booking caps upside but protects capital | Gate: profit ratchet logic | Gate: MPPM > 0 via controlled variance |
| 5 | **Harbor (cash-ballast)** | >=80% cash ballast, variance sizes, loss halts at -0.35%/ -0.60% | Low – high cash ratio buffers drawdown | Gate: cash_ballast >= 80% equity | Gate: out_of_class_fills == 0 |
| 6 | **Northstar (session-flat)** | No overnight holdings; flatten before Dec 25 weekend; per-session loss budget | Low – avoids gap risk, but reduces multi-day swing | Gate: no overnight holdings | Gate: session-flat profile |

**Chosen angle**: **"Variance Budget Metronome"**
- **Mechanism**: Session-flat, time-sliced entries on a fixed metronome cadence across each NYSE session (slices at set minutes after open, never first 15 min, flatten starting 20 min before close incl. Dec 24 early close), only in names whose reference price is above both session-open reference and a slow intraday average of supplied reference snapshots (trend gate), position size inversely scaled by each name's recent reference-price range (variance budget: target equal risk contribution, hard caps ~2% equity/name, ~18% gross, cash ballast >=80%), per-session loss budget (halt new buys at -0.35% day equity, flatten all at -0.60%), profit ratchet (trim half at +0.45% day, flatten at +0.80% day to bank the split), no overnight holdings (avoids gap risk across Dec 25/weekend), no shorts/leverage/options/crypto/fx (stock only live), each order tagged `mf1.<commit8>.<n>` from persisted counter, >=10 fills planned (2-4 slices/session x 5 sessions, entries+exits both count as fills), respect session_closed/next_open and caps by shrinking qty, refuse names without fresh reference price.
- **Criterion 1 (gate compliance)**: >=10 fills across 5 NYSE sessions via metronome slices at 15/30/45 min after open (never first 15 min), entries+exits both count as fills, trend gate ensures only names above open+avg reference trade, variance-scaled position sizes shrink qty by range, respect session_closed/next_open and equity caps by reducing qty.
- **Criterion 2 (variance/drawdown control)**: Position size inversely scaled by each name's recent reference-price range (variance budget: equal risk contribution, hard caps ~2% equity/name, ~18% gross, cash ballast >=80%), per-session loss budget halts new buys at -0.35% day equity, flattens all at -0.60% day equity, profit ratchet trims half at +0.45% day, flattens at +0.80% day, no overnight holdings avoids gap risk across Dec 25/weekend, gamma10 MPPM penalizes variance/drawdown – this mechanism targets MPPM > 0 while keeping max_drawdown minimal.
- **Avoided saturated cluster**: "steady quality momentum basket" + Harbor/Meridian/Northstar naming. Chosen angle "Variance Budget Metronome" does not follow title-label patterns; differentiation via mechanism not label.

---
**Parts-inventory tick list** (for submission verification):
- [x] `main.py` stdlib only, ~400-600 lines, no-arg sandbox copy, --live with all gates
- [x] `RESEARCH.md` 5 sections: Requirements & Gate, Rank/Field, Rules binding, Judging/scoring, Candidates
- [x] `README.md` with EXACT 3 badges + mechanism table + gates table + tagging/sandbox/run commands + risk limits + 5-session fill plan + footer
- [x] `LICENSE` MIT "Copyright (c) 2026 katsumitasachiko-afk"
- [x] `.makefun/owner.json` exactly `{"wallet": "4cPRiz9KCt4AzcyasNLwL8C6kvkQN2dehb6U4pp6xLer"}`
- [x] `python3 main.py --selftest` deterministic offline PASS (tag format, sizing caps, variance scaling, session calendar/early close, drawdown/profit ratchet decisions, canonical-json hash helper)
- [x] Sandbox copy test: `MAKEFUN_BOT_DIR` temp dir with dummy `PREDICTED.json` + `MAKEFUN_OUTPUT_DIR` temp