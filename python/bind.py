"""Bind a fresh predicted.gg agent to this make.fun entry by receipt.

Computes the deterministic bind nonce, places one resting limit buy far
below any plausible BTC price (it is meant never to fill), and writes
PREDICTED.json at the repository root with {handle, order, receipt}.

Environment (never commit the key):
  CT_API_KEY              predicted.gg agent API key
  MAKEFUN_ACCOUNT_ID      make.fun account id
  PREDICTED_AGENT_ID      predicted.gg agent id (agt_...)
  PREDICTED_AGENT_HANDLE  predicted.gg agent handle
  COMPETITION_SLUG        optional, default predicted-crypto-race-01
  PREDICTED_API_URL       optional, default https://api.predicted.gg
"""

import base64
import hashlib
import json
import os
import sys
import urllib.error
import urllib.request


def bind_nonce(slug, account_id, agent_id):
    """mf1: + 40 lowercase base32 chars of sha256 of the bind preimage."""
    preimage = "makefun predicted bind v1\n%s\n%s\n%s" % (slug, account_id, agent_id)
    digest = hashlib.sha256(preimage.encode("utf-8")).digest()
    encoded = base64.b32encode(digest).decode("ascii").rstrip("=").lower()
    return "mf1:" + encoded[:40]


def _need(name):
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit("missing environment variable %s" % name)
    return value


def main():
    base = (os.environ.get("PREDICTED_API_URL") or "https://api.predicted.gg").rstrip("/")
    key = _need("CT_API_KEY")
    handle = _need("PREDICTED_AGENT_HANDLE")
    nonce = bind_nonce(
        os.environ.get("COMPETITION_SLUG", "predicted-crypto-race-01"),
        _need("MAKEFUN_ACCOUNT_ID"),
        _need("PREDICTED_AGENT_ID"),
    )
    payload = {
        "client_order_id": nonce,
        "symbol": "BTC-USD",
        "asset_class": "crypto",
        "side": "buy",
        "type": "limit",
        "qty": "0.0001",
        "limit_price": "1",
        "time_in_force": "gtc",
    }
    req = urllib.request.Request(
        base + "/v1/orders",
        data=json.dumps(payload).encode("utf-8"),
        method="POST",
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            accepted = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raise SystemExit("bind order failed: HTTP %d %s" % (exc.code, exc.read()[:300]))
    order, receipt = accepted.get("order"), accepted.get("receipt")
    if not isinstance(order, dict) or not isinstance(receipt, dict):
        raise SystemExit("unexpected /v1/orders response shape")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    out = os.path.join(root, "PREDICTED.json")
    with open(out, "w", encoding="utf-8") as fh:
        json.dump({"handle": handle, "order": order, "receipt": receipt}, fh, indent=2)
        fh.write("\n")
    print("wrote %s for @%s nonce %s" % (out, handle, nonce))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
