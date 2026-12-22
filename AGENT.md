# AGENT.md

Entry for make.fun `predicted-crypto-race-01` (live crypto race on
predicted.gg, MPPM gamma=10).

- `main.py` — offline sandbox entrypoint; copies `PREDICTED.json` to
  `/output/PREDICTED.json`. No network, no secrets.
- `python/bot.py` — live bot, Python stdlib only. Needs `CT_API_KEY` and
  `RACE_COMMIT8` in the environment; `--once` for a single cron pass.
  Tags every race order `mf1.<commit8>.<n>` with a persisted counter.
- `python/bind.py` — recomputes the bind nonce and places the resting
  limit order that produces `PREDICTED.json`.
- `tests/test_bot.py` — offline checks (nonce, momentum, sizing bounds).

Never commit API keys, claim codes, or bot state files.
