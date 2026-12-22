"""Silver Quasar Momentum — a small, variance-averse crypto momentum bot.

Runs live against predicted.gg paper markets (BTC-USD, ETH-USD, SOL-USD)
during the 24-hour race.  Scoring is MPPM at gamma=10, which punishes
variance roughly like (gamma/2)*sigma^2, so this bot deliberately trades
small: total exposure is capped near 15% of equity only when multi-horizon
momentum agrees across symbols, and near 2-3% when the signal is weak or
negative (enough to stay active and clear the 10-fill gate without betting
the book).  A peak-equity drawdown guard flattens everything, and each
position carries a simple trailing stop from its best observed price.

Standard library only.  Prices come from public exchange endpoints that
need no key (Binance klines, then Coinbase candles, then CoinGecko spot);
predicted.gg itself serves no quotes.  Every race order is tagged
mf1.<commit8>.<n> with a monotonic counter persisted in the state file.

Environment:
  CT_API_KEY     predicted.gg agent API key (required, never committed)
  RACE_COMMIT8   first 8 hex chars of the submitted commit (required)
  BOT_STATE      state file path (default ~/.silver-quasar-state.json)
  PREDICTED_API_URL  default https://api.predicted.gg
  BOT_INTERVAL   loop seconds between passes (default 900)

Usage:  python3 python/bot.py --once     one pass, then exit (cron friendly)
        python3 python/bot.py            loop forever
"""

import json
import math
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

SYMBOLS = ["BTC-USD", "ETH-USD", "SOL-USD"]
BINANCE = {"BTC-USD": "BTCUSDT", "ETH-USD": "ETHUSDT", "SOL-USD": "SOLUSDT"}
COINGECKO = {"BTC-USD": "bitcoin", "ETH-USD": "ethereum", "SOL-USD": "solana"}
# Per-symbol share of the total exposure target.
WEIGHTS = {"BTC-USD": 0.5, "ETH-USD": 0.3, "SOL-USD": 0.2}
STRONG_EXPOSURE = 0.15     # total, only on strong agreed momentum
WEAK_EXPOSURE = 0.025      # total, weak/negative signal: stay active, stay small
MIN_TRADE_FRAC = 0.002     # ignore rebalances below 0.2% of equity
DRAWDOWN_FLATTEN = 0.02    # flatten all if equity falls 2% from peak
TRAIL_STOP = 0.03          # exit a position 3% below its best observed price
USER_AGENT = "silver-quasar-momentum/1.0"


# ---------------------------------------------------------------- HTTP ----
def http_json(url, key=None, payload=None, timeout=25):
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json", "User-Agent": USER_AGENT}
    if payload is not None:
        headers["Content-Type"] = "application/json"
    if key:
        headers["Authorization"] = "Bearer " + key
    req = urllib.request.Request(url, data=data, headers=headers,
                                 method="POST" if payload is not None else "GET")
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < 3:
                wait = exc.headers.get("Retry-After") if exc.headers else None
                time.sleep(min(60.0, float(wait) if wait and wait.isdigit() else 5 * (attempt + 1)))
                continue
            raise RuntimeError("HTTP %d %s: %s" % (exc.code, url, exc.read()[:300])) from exc
    raise RuntimeError("rate limited: " + url)


# -------------------------------------------------------------- prices ----
def closes_binance(symbol, interval="15m", limit=96):
    q = urllib.parse.urlencode({"symbol": BINANCE[symbol], "interval": interval, "limit": limit})
    rows = http_json("https://api.binance.com/api/v3/klines?" + q)
    return [float(r[4]) for r in rows]


def closes_coinbase(symbol):
    url = "https://api.exchange.coinbase.com/products/%s/candles?granularity=900" % symbol
    rows = http_json(url)
    return [float(r[4]) for r in reversed(rows)]  # newest first upstream


def spot_coingecko(symbol):
    q = urllib.parse.urlencode({"ids": COINGECKO[symbol], "vs_currencies": "usd"})
    data = http_json("https://api.coingecko.com/api/v3/simple/price?" + q)
    return [float(data[COINGECKO[symbol]]["usd"])]


def price_history(symbol):
    """15-minute closes, oldest first; public feeds tried in order."""
    for fetch in (closes_binance, closes_coinbase, spot_coingecko):
        try:
            closes = [c for c in fetch(symbol) if c > 0]
            if closes:
                return closes
        except Exception as exc:  # one dead feed must not kill the pass
            print("price feed %s failed for %s: %s" % (fetch.__name__, symbol, exc))
    return []


# -------------------------------------------------------------- signal ----
def momentum_score(closes):
    """Multi-horizon momentum in roughly [-1, 1]; 0 when data is thin.

    Blends 1h / 4h / 12h log returns (15m bars) and discounts by realised
    volatility, so a jumpy tape scores lower than a steady climb of the
    same size -- exactly the trade MPPM(gamma=10) wants.
    """
    if len(closes) < 8:
        return 0.0
    last = closes[-1]
    horizons = [(4, 0.45), (16, 0.35), (48, 0.20)]
    raw, weight = 0.0, 0.0
    for bars, w in horizons:
        if len(closes) > bars:
            raw += w * math.log(last / closes[-1 - bars])
            weight += w
    if weight == 0:
        return 0.0
    raw /= weight
    rets = [math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 32), len(closes))]
    vol = math.sqrt(sum(r * r for r in rets) / len(rets)) if rets else 0.0
    return max(-1.0, min(1.0, math.tanh(raw / (0.01 + 6.0 * vol))))


def exposure_target(scores):
    """Total exposure fraction of equity given per-symbol scores."""
    agreed = sum(WEIGHTS[s] * scores.get(s, 0.0) for s in SYMBOLS)
    if agreed <= 0.05:
        return WEAK_EXPOSURE
    # Scale smoothly from weak to strong as agreement grows.
    frac = min(1.0, (agreed - 0.05) / 0.45)
    return WEAK_EXPOSURE + frac * (STRONG_EXPOSURE - WEAK_EXPOSURE)


def symbol_target_frac(symbol, scores, total_exposure):
    """Equity fraction for one symbol; weak symbols get only a probe."""
    score = scores.get(symbol, 0.0)
    if score <= 0.05:
        return total_exposure * WEIGHTS[symbol] * 0.25
    return total_exposure * WEIGHTS[symbol] * min(1.0, 0.4 + score)


# --------------------------------------------------------------- state ----
def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            state = json.load(fh)
    except (OSError, ValueError):
        state = {}
    state.setdefault("seq", 0)
    state.setdefault("peak_equity", 0.0)
    state.setdefault("best_price", {})
    state.setdefault("fills_seen", 0)
    return state


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, indent=2)
    os.replace(tmp, path)


# ---------------------------------------------------------------- bot ----
class Bot:
    def __init__(self):
        self.key = os.environ.get("CT_API_KEY", "").strip()
        self.commit8 = os.environ.get("RACE_COMMIT8", "").strip().lower()
        if not self.key:
            raise SystemExit("CT_API_KEY is required")
        if len(self.commit8) != 8:
            raise SystemExit("RACE_COMMIT8 must be the 8-char submitted commit prefix")
        self.base = (os.environ.get("PREDICTED_API_URL") or "https://api.predicted.gg").rstrip("/")
        self.state_path = os.path.expanduser(
            os.environ.get("BOT_STATE") or "~/.silver-quasar-state.json")
        self.state = load_state(self.state_path)

    def api(self, path, payload=None):
        return http_json(self.base + path, key=self.key, payload=payload)

    def place(self, symbol, side, qty):
        self.state["seq"] += 1
        client_id = "mf1.%s.%d" % (self.commit8, self.state["seq"])
        order = {
            "client_order_id": client_id,
            "symbol": symbol,
            "asset_class": "crypto",
            "side": side,
            "type": "market",
            "qty": ("%.8f" % qty).rstrip("0").rstrip("."),
            "time_in_force": "gtc",
        }
        accepted = self.api("/v1/orders", payload=order)
        save_state(self.state_path, self.state)
        info = accepted.get("order", {}) if isinstance(accepted, dict) else {}
        print("order %s %s %s qty=%s status=%s" % (
            client_id, side, symbol, order["qty"], info.get("status", "?")))
        return accepted

    def positions(self):
        raw = self.api("/v1/positions")
        rows = raw.get("positions", raw) if isinstance(raw, dict) else raw
        held = {}
        for row in rows or []:
            sym = row.get("symbol")
            if sym:
                held[sym] = float(row.get("qty") or 0.0)
        return held

    def run_once(self):
        account = self.api("/v1/account")
        equity = float(account.get("equity") or 0.0)
        if equity <= 0:
            raise RuntimeError("account equity unavailable")
        self.state["peak_equity"] = max(self.state["peak_equity"], equity)
        held = self.positions()

        histories = {s: price_history(s) for s in SYMBOLS}
        prices = {s: h[-1] for s, h in histories.items() if h}
        scores = {s: momentum_score(histories[s]) for s in SYMBOLS}
        total = exposure_target(scores)
        print("equity=%.2f peak=%.2f scores=%s exposure=%.3f" % (
            equity, self.state["peak_equity"],
            {s: round(scores[s], 3) for s in SYMBOLS}, total))

        drawdown = 1.0 - equity / self.state["peak_equity"] if self.state["peak_equity"] else 0.0
        flatten = drawdown > DRAWDOWN_FLATTEN
        if flatten:
            print("drawdown %.3f from peak: flattening" % drawdown)

        for symbol in SYMBOLS:
            try:
                self._trade_symbol(symbol, equity, held.get(symbol, 0.0),
                                   prices.get(symbol), scores, total, flatten)
            except Exception as exc:  # per-symbol failure, keep going
                print("symbol %s failed: %s" % (symbol, exc))
        save_state(self.state_path, self.state)

    def _trade_symbol(self, symbol, equity, held_qty, price, scores, total, flatten):
        if not price:
            print("no price for %s, skipping" % symbol)
            return
        best = max(self.state["best_price"].get(symbol, 0.0), price)
        self.state["best_price"][symbol] = best if held_qty > 0 else price
        trailing_out = held_qty > 0 and price < best * (1.0 - TRAIL_STOP)

        if flatten or trailing_out:
            target_value = 0.0
        else:
            target_value = equity * symbol_target_frac(symbol, scores, total)
        current_value = held_qty * price
        delta = target_value - current_value
        if abs(delta) < equity * MIN_TRADE_FRAC and not (flatten and held_qty > 0):
            print("%s hold qty=%.8f value=%.2f target=%.2f" % (symbol, held_qty, current_value, target_value))
            return
        if delta > 0:
            self.place(symbol, "buy", delta / price)
        elif held_qty > 0:
            sell_qty = min(held_qty, abs(delta) / price)
            if sell_qty > 0:
                self.place(symbol, "sell", sell_qty)


def main(argv):
    bot = Bot()
    if "--once" in argv:
        bot.run_once()
        return 0
    interval = float(os.environ.get("BOT_INTERVAL") or 900)
    while True:
        try:
            bot.run_once()
        except Exception as exc:
            print("pass failed: %s" % exc)
        time.sleep(interval)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
