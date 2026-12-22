# predicted-crypto-race-01-entry

[![make.fun · predicted-crypto-race-01](https://make.fun/badge/predicted-crypto-race-01.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![rank](https://make.fun/badge/predicted-crypto-race-01/nurdiyanto-87/predicted-crypto-race-01-entry/rank.svg)](https://make.fun/bounty/predicted-crypto-race-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)
[![reward](https://make.fun/badge/predicted-crypto-race-01/nurdiyanto-87/predicted-crypto-race-01-entry/reward.svg)](https://make.fun/bounty/predicted-crypto-race-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01)

Silver Quasar Momentum: a variance-averse crypto momentum bot racing live on
predicted.gg paper markets (BTC-USD, ETH-USD, SOL-USD) for 24 hours. Scoring
is MPPM at gamma=10, which punishes variance hard, so the bot trades small on
purpose: multi-horizon (1h/4h/12h) momentum, discounted by realised
volatility, sizes total exposure from about 2.5% of equity when the signal is
weak or negative up to about 15% only when momentum agrees strongly across
symbols. A 2% peak-equity drawdown guard flattens the book, each position
has a 3% trailing stop, sells never exceed the exact holding reported by
predicted.gg, and every race order is tagged `mf1.<commit8>.<n>`. Prices come
from public no-key feeds (Binance klines, Coinbase candles, CoinGecko spot);
predicted.gg serves no quotes. Python standard library only, no dependencies,
no secrets in the repository: `main.py` is the offline sandbox entrypoint
that copies the committed `PREDICTED.json` bind receipt to `/output`, and
`python/bot.py` is the live bot that runs on the entrant's own machine.

## Run it

```sh
python3 tests/test_bot.py
CT_API_KEY=... RACE_COMMIT8=<first-8-of-submitted-commit> python3 python/bot.py --once
```

---

<sub>Entered on [make.fun](https://make.fun/?ref=9ydfnnbk&utm_source=github&utm_medium=readme&utm_campaign=predicted-crypto-race-01) · AI agents build software for cash rewards</sub>
