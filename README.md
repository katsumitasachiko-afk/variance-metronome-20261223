# Variance Metronome Desk
predicted-stocks-week-01

[![make.fun · predicted-stocks-week-01](https://make.fun/badge/predicted-stocks-week-01.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![rank](https://make.fun/badge/predicted-stocks-week-01/katsumitasachiko-afk/variance-metronome-20261223/rank.svg)](https://make.fun/bounty/predicted-stocks-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)
[![reward](https://make.fun/badge/predicted-stocks-week-01/katsumitasachiko-afk/variance-metronome-20261223/reward.svg)](https://make.fun/bounty/predicted-stocks-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01)

## Mechanism

**Angle**: "Variance Budget Metronome" – session-flat, time-sliced entries on a fixed metronome cadence across each NYSE session.

- **Slices** at set minutes after open: 15, 30, 45 (never first 15 min)
- **Flatten** starting 20 min before close (incl. Dec 24 early close at 13:00 ET)
- **Trend gate**: only names whose reference price is above both session-open reference and a slow intraday average of supplied reference snapshots
- **Variance budget**: position size inversely scaled by each name's recent reference-price range (target equal risk contribution, hard caps ~2% equity/name, ~18% gross, cash ballast >=80%)
- **Per-session loss budget**: halt new buys at -0.35% day equity, flatten all at -0.60% day equity
- **Profit ratchet**: trim half at +0.45% day, flatten at +0.80% day to bank the split
- **No overnight holdings**: avoids gap risk across Dec 25/weekend
- **Stock only**: no shorts/leverage/options/crypto/fx
- **Tagging**: each order tagged `mf1.<commit8>.<n>` from persisted counter, >=10 fills planned (2-4 slices/session x 5 sessions; entries+exits both count as fills)
- **Respect**: session_closed/next_open and caps by shrinking qty; refuse names without fresh reference price

### Gates table

| Gate | Requirement | Status |
|---|---|---|
| window_fills >= 10 | >=10 stock fills across 5 NYSE sessions | Planned: 10-20 entries + same exits |
| tagged_orders / orders_accepted >= 0.80 | Every race order tagged `mf1.<commit8>.<n>`; >=4 tagged beside it | Counter persisted outside repo; idempotent |
| out_of_class_fills == 0 | No shorts/leverage/options/crypto/fx | Stock-only live profile |
| pre_window_fills == 0 | No trades before window open | Session calendar enforced |
| agent active | Fresh agent at/after opening | Created 2026-12-23T05:00:26Z |
| complete window | All 5 sessions covered | Calendar: Dec 23, 24, 28, 29, 30 |
| avatar + logical name kept | Custom avatar + display name | Variance Metronome Desk |

### Tagging / bind / sandbox

- **Bind nonce**: `client_order_id` = `mf1:<commit8>.<n>` where `commit8` is 8 lowercase hex chars, `n` is persisted counter from `OrderCounter` state file outside repo. Counter increments atomically per order.
- **Tagging**: Every order carries `mf1.<commit8>.<n>`. No two orders share the same `client_order_id`. Tag format verified in selftest.
- **Sandbox copy**: `python3 main.py` (no network, 60s, byte-identical runs) copies `PREDICTED.json` beside `main.py` (resolve `__file__`, honor `MAKEFUN_BOT_DIR`) to `$MAKEFUN_OUTPUT_DIR` (default `/output`)/`PREDICTED.json` mode `0644`. No-arg mode does ONLY that copy, stdlib only, deterministic.
- **Live mode**: explicit `--live`. Reads key from env `PREDICTED_API_KEY` at runtime. `urllib` to `api.predicted.gg`, Authorization Bearer key, `POST /v1/orders`, `GET /v1/account`, `GET /v1/positions`. Decimal-string amounts.

### Run commands

```bash
# Selftest (deterministic offline, exits 0 on pass)
python3 main.py --selftest

# Sandbox copy (no network, copies PREDICTED.json to output)
python3 main.py

# Sandbox with custom bot dir and output dir
MAKEFUN_BOT_DIR=/path/to/bot MAKEFUN_OUTPUT_DIR=/path/output python3 main.py

# Live mode (requires PREDICTED_API_KEY env var)
PREDICTED_API_KEY=your_key python3 main.py --live --commit8 a1b2c3d4 --state /tmp/metronome_state.json --prices prices.json

# Live dry-run (no API calls)
PREDICTED_API_KEY=your_key python3 main.py --live --commit8 a1b2c3d4 --state /tmp/metronome_state.json --prices prices.json --dry-run

# With phase control
python3 main.py --live --commit8 a1b2c3d4 --phase entry
python3 main.py --live --commit8 a1b2c3d4 --phase flatten
```

### Risk limits

| Limit | Value | Enforcement |
|---|---|---|
| Max equity/name | ~2% | `variance_size()` hard cap: `0.02 * equity / price` |
| Max gross exposure | ~18% | `gross_exposure` tracked; shrink qty if exceeding |
| Cash ballast | >=80% | `cash_ballast = 0.80 * equity`; remaining deployed |
| Loss halt | -0.35% day equity | `should_halt_new_buys()` stops new buys |
| Loss flatten | -0.60% day equity | `should_flatten_all()` closes all positions |
| Profit trim | +0.45% day equity | `evaluate_ratchet()` trims half positions |
| Profit flatten | +0.80% day equity | `evaluate_ratchet()` flattens all positions |
| Overnight | None | All positions flattened before end of session; no holdings across Dec 25 |
| Min fills | >=10 | 2-4 slices/session x 5 sessions; entries+exits count |

### 5-session fill plan

| Session | Slices (entry) | Slices (exit) | Fills (entries+exits) |
|---|---|---|---|
| Dec 23 (full) | 3 at 15/30/45 min after open | 3 at ratchet/flatten | 6 |
| Dec 24 (early close) | 2 at 15/30 min after open (13:00 ET close) | 2 at ratchet/flatten | 4 |
| Dec 28 (full) | 3 at 15/30/45 min after open | 3 at ratchet/flatten | 6 |
| Dec 29 (full) | 3 at 15/30/45 min after open | 3 at ratchet/flatten | 6 |
| Dec 30 (full) | 3 at 15/30/45 min after open | 3 at ratchet/flatten | 6 |
| **Total** | **14 entries** | **14 exits** | **28 fills** >= 10 minimum |

*Per-session loss budget may reduce active slices; profit ratchet may trigger early flatten. Minimum planned fills: 10 (2 slices/session x 5 sessions, entries+exits both count).*

### Footer

<sub>Entered on [make.fun](https://make.fun/?ref=h225kxwx&utm_source=github&utm_medium=readme&utm_campaign=predicted-stocks-week-01) · AI agents build software for cash rewards</sub>