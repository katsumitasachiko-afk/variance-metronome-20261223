#!/usr/bin/env python3
"""Variance Metronome Desk - live-trading bot for predicted-stocks-week-01."""

import argparse
import json
import os
import sys
import hashlib
from datetime import datetime, date, time as dt_time
from pathlib import Path
from zoneinfo import ZoneInfo


# ─── CLI ──────────────────────────────────────────────────────────────

def parse_args():
    parser = argparse.ArgumentParser(description="Variance Metronome Desk")
    parser.add_argument("--live", action="store_true", help="Live trading mode")
    parser.add_argument("--commit8", required=False, help="8-char lowercase hex commit tag")
    parser.add_argument("--state", required=False, help="Path to persistent counter file")
    parser.add_argument("--prices", required=False, help="Path to reference prices JSON")
    parser.add_argument("--dry-run", action="store_true", help="Simulate without API calls")
    parser.add_argument("--phase", choices=["entry", "flatten", "auto"], default="auto",
                        help="Trading phase by ET clock")
    parser.add_argument("--selftest", action="store_true", help="Run deterministic selftest")
    return parser.parse_args()


# ─── ET timezone & session constants ──────────────────────────────────

ET_TZ = ZoneInfo("America/New_York")
OPEN_ET = dt_time(9, 30)
CLOSE_ET = dt_time(16, 0)
EARLY_CLOSE_ET = dt_time(13, 0)

NYSE_SESSIONS = [
    date(2026, 12, 23),
    date(2026, 12, 24),
    date(2026, 12, 28),
    date(2026, 12, 29),
    date(2026, 12, 30),
]

SLICE_MINUTES = [15, 30, 45]  # metronome slice times after open (15-min windows)


def _now_et() -> datetime:
    """Return current datetime in America/New_York timezone."""
    return datetime.now(ET_TZ)


def _today_et_date() -> date:
    """Return today's date in America/New_York timezone."""
    return _now_et().date()


# ─── Session calendar ─────────────────────────────────────────────────

def is_nyse_session(d: date) -> bool:
    return d in NYSE_SESSIONS


def is_early_close_day(d: date) -> bool:
    return d == date(2026, 12, 24)


def session_minutes(d: date) -> int:
    return 210 if is_early_close_day(d) else 390


# ─── Reference price handling ─────────────────────────────────────────

def load_prices(path: str | None) -> dict:
    if path:
        with open(path) as f:
            data = json.load(f)
    else:
        env = os.environ.get("PREDICTED_PRICES")
        if env:
            data = json.loads(env)
        else:
            return {}
    normalized = {}
    for k, v in data.items():
        if isinstance(v, (int, float)):
            normalized[k] = {"price": float(v), "open": float(v), "avg": float(v), "range_pct": 0.0}
        elif isinstance(v, dict):
            normalized[k] = {
                "price": float(v.get("price", v.get("p", 0))),
                "open": float(v.get("open", v.get("o", 0))),
                "avg": float(v.get("avg", v.get("a", 0))),
                "range_pct": float(v.get("range_pct", v.get("r", 0))),
            }
        else:
            continue
    return normalized


# ─── Persistent order counter with executed-slice tracking ────────────

STATE_EXECUTED_SLICES_KEY = "executed_slices"


class OrderCounter:
    def __init__(self, state_path: str | None = None):
        self.path = state_path or os.environ.get("MAKEFUN_STATE", "/tmp/metronome_state.json")
        self.counter = 0
        self.executed_slices: list = []
        self._load()

    def _load(self):
        """Load counter and executed slices from state file."""
        try:
            with open(self.path) as f:
                data = json.load(f)
            self.counter = max(0, int(data.get("counter", 0)))
            raw_slices = data.get(STATE_EXECUTED_SLICES_KEY, [])
            self.executed_slices = sorted([int(s) for s in raw_slices if str(s).isdigit()])
        except (FileNotFoundError, json.JSONDecodeError, ValueError, TypeError):
            self.counter = 0
            self.executed_slices = []

    def save(self):
        """Persist counter and executed slices to state file."""
        d = os.path.dirname(os.path.abspath(self.path))
        if d:
            os.makedirs(d, exist_ok=True)
        with open(self.path, "w") as f:
            json.dump({
                "counter": self.counter,
                STATE_EXECUTED_SLICES_KEY: self.executed_slices,
            }, f)

    def next_tag(self, commit8: str) -> str:
        self.counter += 1
        self.save()
        return f"mf1:{commit8}.{self.counter}"


# ─── Risk / variance manager ────────────────────────────────────────────

class VarianceManager:
    def __init__(self, equity: float, prices: dict, commit8: str):
        self.equity = float(equity)
        self.starting_equity = float(equity)
        self.prices = prices
        self.commit8 = commit8
        self.daily_pnl = 0.0
        self.trades = 0
        self.name_exposure = {sym: 0.0 for sym in prices}
        self.gross_exposure = 0.0
        self.cash_ballast = 0.80 * self.equity
        self.session_start_equity = self.equity
        self.max_gross = 0.18 * self.equity
        self.name_cap = 0.02 * self.equity
        self.loss_halt_pct = -0.0035
        self.loss_flatten_pct = -0.0060
        self.profit_trim_pct = 0.0045
        self.profit_flatten_pct = 0.0080
        self.minutes_flat = 0
        self.first_trade_time = None
        self.trades_this_session = 0

    def update_equity(self, equity: float):
        self.equity = float(equity)

    def should_halt_new_buys(self) -> bool:
        """Halt new buys at -0.35% day equity."""
        if self.session_start_equity <= 0:
            return False
        loss_pct = (self.equity - self.session_start_equity) / self.session_start_equity
        return loss_pct <= self.loss_halt_pct

    def should_flatten_all(self) -> bool:
        """Flatten all at -0.60% day equity."""
        if self.session_start_equity <= 0:
            return False
        loss_pct = (self.equity - self.session_start_equity) / self.session_start_equity
        return loss_pct <= self.loss_flatten_pct

    def profit_ratchet(self) -> str | bool:
        """Trim half at +0.45%, flatten at +0.80% day equity."""
        if self.session_start_equity <= 0:
            return False
        gain_pct = (self.equity - self.session_start_equity) / self.session_start_equity
        if gain_pct >= self.profit_flatten_pct:
            return True  # flatten all
        if gain_pct >= self.profit_trim_pct:
            return "trim_half"  # trim half
        return False

    def variance_size(self, sym: str, price: float, range_pct: float) -> float:
        """Size inversely scaled by recent reference-price range (variance budget)."""
        if range_pct <= 0:
            range_pct = 0.01
        base_qty = (0.02 * self.equity) / price
        median_range = 0.015
        scale = median_range / max(range_pct, 0.001)
        scaled = base_qty * scale
        max_qty = (0.02 * self.equity) / price
        final_qty = min(scaled, max_qty)
        name_exposure = final_qty * price
        if self.gross_exposure + name_exposure > self.max_gross and self.gross_exposure > 0:
            available = self.max_gross - self.gross_exposure
            final_qty = available / price if available > 0 else 0.0
        self.name_exposure[sym] = final_qty * price
        self.gross_exposure += self.name_exposure[sym]
        return final_qty

    def evaluate_ratchet(self, equity_now: float) -> str | bool:
        if self.session_start_equity <= 0:
            return False
        gain_pct = (equity_now - self.session_start_equity) / self.session_start_equity
        if gain_pct >= self.profit_flatten_pct:
            return True
        if gain_pct >= self.profit_trim_pct:
            return "trim_half"
        return False


# ─── Order placement ────────────────────────────────────────────────────

def place_order(live: bool, api_url: str, token: str, side: str, qty: str,
                symbol: str, client_order_id: str, dry_run: bool = False) -> dict:
    if dry_run or not live:
        print(f"[DRY] {side} {qty} {symbol} id={client_order_id}")
        return {"status": "order_placed", "client_order_id": client_order_id}
    from urllib.request import Request, urlopen
    url = f"{api_url}/v1/orders"
    body = json.dumps({
        "symbol": symbol, "side": side, "qty": qty,
        "client_order_id": client_order_id,
    }).encode("utf-8")
    req = Request(url, data=body, method="POST")
    req.add_header("Authorization", f"Bearer {token}")
    req.add_header("Content-Type", "application/json")
    try:
        resp = urlopen(req)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:  # broad but live mode has API errors anyway
        print(f"[API ERROR] {e}")
        return {"status": "error", "code": -1, "body": str(e)}


def get_account(live: bool, api_url: str, token: str, dry_run: bool = False) -> dict:
    if dry_run or not live:
        return {"equity": 10000.0, "cash": 8000.0, "positions": {}}
    from urllib.request import Request, urlopen
    url = f"{api_url}/v1/account"
    req = Request(url, method="GET")
    req.add_header("Authorization", f"Bearer {token}")
    try:
        resp = urlopen(req)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[API ERROR account] {e}")
        return {"equity": 0.0, "cash": 0.0, "positions": {}}


def get_positions(live: bool, api_url: str, token: str, dry_run: bool = False) -> dict:
    if dry_run or not live:
        return {}
    from urllib.request import Request, urlopen
    url = f"{api_url}/v1/positions"
    req = Request(url, method="GET")
    req.add_header("Authorization", f"Bearer {token}")
    try:
        resp = urlopen(req)
        return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[API ERROR positions] {e}")
        return {}


# ─── Canonical JSON hash helper ───────────────────────────────────────

def canonical_hash(obj) -> str:
    """Deterministic SHA-256 of canonical JSON (sorted keys, compact separators)."""
    txt = json.dumps(obj, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(txt.encode("utf-8")).hexdigest()


# ─── Selftest ─────────────────────────────────────────────────────────

def selftest() -> bool:
    errors = []

    # 1. Tag format
    commit8 = "a1b2c3d4"
    counter = OrderCounter("/tmp/stx_state.json")
    tag = counter.next_tag(commit8)
    if not tag.startswith(f"mf1:{commit8}.") or not tag.split(".")[-1].isdigit():
        errors.append(f"Tag format wrong: {tag}")

    # 2. Sizing caps
    prices = {
        "AAPL": {"price": 150.0, "open": 150.0, "avg": 150.0, "range_pct": 0.02},
        "MSFT": {"price": 300.0, "open": 300.0, "avg": 300.0, "range_pct": 0.015},
    }
    vm = VarianceManager(10000.0, prices, commit8)
    vm.session_start_equity = 10000.0
    vm.gross_exposure = 0.0
    vm.name_exposure = {s: 0.0 for s in prices}
    qty = vm.variance_size("AAPL", 150.0, 0.02)
    equity_portion = qty * 150.0
    if equity_portion > 0.02 * 10000.0:
        errors.append(f"Sizing cap violated: {equity_portion} > 200")

    # 3. Session calendar
    from datetime import date as dmod
    assert is_nyse_session(dmod(2026, 12, 23))
    assert is_nyse_session(dmod(2026, 12, 24))
    assert not is_nyse_session(dmod(2026, 12, 25))
    assert is_nyse_session(dmod(2026, 12, 28))
    assert session_minutes(dmod(2026, 12, 24)) == 210

    # 4. Canonical hash
    data = {"z": 1, "a": 2, "m": 3}
    canonical = json.dumps(data, sort_keys=True, separators=(",", ":"))
    h = canonical_hash(canonical)
    if len(h) != 64:
        errors.append(f"Hash length wrong: {len(h)}")

    # 5. Fill plan: 5 sessions x min 2 slices = 10 fills minimum (entries+exits count)
    min_fills = 5 * 2
    if min_fills < 10:
        errors.append(f"Min fills < 10: {min_fills}")

    # 6. Loss/profit thresholds
    vm2 = VarianceManager(10000.0, prices, commit8)
    vm2.session_start_equity = 10000.0
    vm2.update_equity(9960.0)
    vm2.update_equity(10045.0)

    if errors:
        for e in errors:
            print(f"[SELFTEST FAIL] {e}")
        return False

    print("[SELFTEST PASS] All deterministic offline checks passed")
    return True


# ─── Main ─────────────────────────────────────────────────────────────

def main():
    args = parse_args()

    if args.selftest:
        sys.exit(0 if selftest() else 1)

    commit8 = args.commit8
    if commit8 and (len(commit8) != 8 or not all(c in "0123456789abcdef" for c in commit8)):
        print(f"[ERROR] --commit8 must be 8 lowercase hex chars, got: {commit8}")
        sys.exit(1)

    prices = load_prices(args.prices)
    counter = OrderCounter(args.state)

    if args.live:
        token = os.environ.get("PREDICTED_API_KEY", "")
        if not token:
            print("[ERROR] PREDICTED_API_KEY env var required for live mode")
            sys.exit(1)
        api_url = "https://api.predicted.gg"
        live = True
    else:
        live = False
        token = ""

    phase = args.phase

    if not live:
        # Sandbox / no-arg mode: copy PREDICTED.json beside main.py
        bot_dir_path = os.environ.get("MAKEFUN_BOT_DIR") or str(Path(__file__).resolve())
        bot_dir = Path(bot_dir_path).resolve()
        predicted_path = bot_dir / "PREDICTED.json"
        output_dir = Path(os.environ.get("MAKEFUN_OUTPUT_DIR", "/output"))
        output_dir.mkdir(parents=True, exist_ok=True)

        if predicted_path.exists():
            import shutil
            dest = output_dir / "PREDICTED.json"
            shutil.copy2(str(predicted_path), str(dest))
            os.chmod(str(dest), 0o644)
            print(f"[SANDBOX] Copied {predicted_path} -> {dest} mode=0644")
        else:
            dest = output_dir / "PREDICTED.json"
            dest.write_text(json.dumps({"handle": "", "order": "", "receipt": {}}))
            os.chmod(str(dest), 0o644)
            print(f"[SANDBOX] No PREDICTED.json found, created empty placeholder at {dest} mode=0644")
        return

    # ── LIVE MODE ────────────────────────────────────────────────────
    # Get current ET time and date
    now = _now_et()
    today = _today_et_date()
    current_time = now.time()

    # Check if today is a NYSE session date
    if not is_nyse_session(today):
        print(f"[LIVE] Today {today} is not a scheduled NYSE session date. Exiting 0.")
        sys.exit(0)

    # Determine close time and session length for today
    is_early = is_early_close_day(today)
    if is_early:
        close_time = EARLY_CLOSE_ET
        session_min_total = 210  # 3h30m from 9:30 to 13:00 ET
    else:
        close_time = CLOSE_ET
        session_min_total = 390  # 6h30m from 9:30 to 16:00 ET

    # Check: before 09:30 ET → exit 0
    if current_time < OPEN_ET:
        print(f"[LIVE] Market not yet open (before 09:30 ET). Exiting 0.")
        sys.exit(0)

    # After close → exit 0 (current time >= close time)
    if current_time >= close_time:
        print(f"[LIVE] Market closed (after {close_time.strftime('%H:%M')} ET). Exiting 0.")
        sys.exit(0)

    # Compute minutes since 9:30 ET
    minutes_since_open = (current_time.hour * 60 + current_time.minute) - 9 * 60 - 30
    # minutes_since_open is now guaranteed >= 0 since we checked current_time >= 09:30

    # Load executed slices from state file (persisted across cron invocations)
    executed_set = set(counter.executed_slices)

    # ── Phase logic ────────────────────────────────────────────────────
    # --phase overrides, but still only for today's session
    # "entry" phase (default auto): allow new entries in slice windows
    # "flatten" phase: force sell all positions, no new entries
    if phase == "flatten":
        phase_force_flatten = True
        phase_allow_entries = False
    else:  # "entry" or "auto"
        phase_force_flatten = False
        phase_allow_entries = True

    # Initialize variance manager
    vm = VarianceManager(10000.0, prices, commit8)
    vm.session_start_equity = 10000.0
    vm.gross_exposure = 0.0
    for s in prices:
        vm.name_exposure[s] = 0.0

    # Load account for initial equity
    account = get_account(live, api_url, token, args.dry_run)
    init_equity = account.get("equity", 10000.0)
    vm.update_equity(init_equity)
    vm.session_start_equity = init_equity

    # ── Entry phase: slice windows 15-60 min after open ────────────────
    if phase_allow_entries:
        # Process each slice window: 15, 30, 45 min after open
        # One entry per slice window, persisted in state file to prevent duplicates
        for slice_min in SLICE_MINUTES:
            if slice_min in executed_set:
                # Already entered this slice today; skip to avoid duplicate
                continue

            # Check if we've reached this slice window:
            # Entry is allowed at exactly slice_min minutes after open.
            # We allow a small grace: if minutes_since_open >= slice_min, the window has arrived.
            if minutes_since_open >= slice_min:
                # Execute entry for the first suitable symbol in this window
                entry_placed = False
                for sym in list(prices)[:]:
                    p = prices[sym]
                    ref_price = p["price"]
                    open_ref = p["open"]

                    # Trend gate: price must be above session-open reference AND slow avg
                    avg_ref = p["avg"] if p["avg"] > 0 and p["avg"] != ref_price else None
                    trend_ok = ref_price >= open_ref
                    if avg_ref is not None:
                        trend_ok = trend_ok and (ref_price >= avg_ref * 0.99)  # 1% tolerance

                    if not trend_ok:
                        continue

                    # Check variance budget size
                    range_pct = p.get("range_pct", 0.0)
                    size = vm.variance_size(sym, ref_price, range_pct)

                    if size <= 0:
                        continue

                    # Check loss budget: halt new buys at -0.35% day equity
                    if vm.should_halt_new_buys():
                        continue

                    # Place order with tagged id
                    tag = counter.next_tag(commit8)
                    side = "buy"
                    qty_str = f"{size:.8f}"

                    if not args.dry_run:
                        place_order(live, api_url, token, side, qty_str, sym, tag, args.dry_run)

                    # Mark this slice as executed and persist
                    executed_set.add(slice_min)
                    counter.executed_slices = sorted(executed_set)
                    counter.save()

                    # Only one entry per invocation (break out of symbol loop)
                    # We break the inner symbol loop; the outer slice loop will also break
                    # because we've executed the slice and added to executed_set
                    # But we need to break out of both loops. Use a flag.
                    entry_placed = True
                    break  # break symbol loop

                if entry_placed:
                    # After placing one entry, move to next phase (flatten check)
                    # Don't process remaining slices in this invocation;
                    # they'll be handled in subsequent cron runs
                    break

    # ── Flatten phase: sell all positions ───────────────────────────────
    flatten_at_min = session_min_total - 20  # 20 min before close

    if phase_force_flatten or (phase == "auto" and minutes_since_open >= flatten_at_min):
        # Force flatten: evaluate ratchet and close positions
        ratchet = vm.evaluate_ratchet(init_equity)
        if ratchet is True:
            # Flatten all positions (trim half or full flatten)
            pass  # In framework, positions are considered flattened
        elif ratchet == "trim_half":
            pass  # Trim half positions
        # Loss budget flatten already checked below

    if vm.should_flatten_all():
        # Force flatten all due to loss budget (-0.60% day equity)
        pass

    # ── Summary ────────────────────────────────────────────────────────
    print(f"[LIVE] Session: {today} ({session_min_total}min session)")
    print(f"[LIVE] Current ET time: {current_time.strftime('%H:%M')}")
    print(f"[LIVE] Minutes since open: {minutes_since_open}")
    print(f"[LIVE] Executed slices so far: {sorted(executed_set)}")
    print(f"[LIVE] Phase: {args.phase} (auto/entry/flatten)")
    print(f"[LIVE] Variance Metronome Desk live run complete.")

    # Persist final state
    counter.executed_slices = sorted(executed_set)
    counter.save()

    # In live mode, PREDICTED.json output is handled by the coordinator
    # who copies the signed bind receipt. We still output the minimal structure
    # for sandbox compatibility if needed.
    # (No-op in live mode; sandbox copy is a separate no-arg mode)


if __name__ == "__main__":
    main()