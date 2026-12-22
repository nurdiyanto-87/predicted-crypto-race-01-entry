"""Offline unit checks: nonce shape, momentum, sizing bounds.  No network."""

import math
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "python"))
import bind  # noqa: E402
import bot  # noqa: E402


def test_nonce_shape_and_stability():
    nonce = bind.bind_nonce("predicted-crypto-race-01", "acct-1", "agt_x")
    assert re.fullmatch(r"mf1:[a-z2-7]{40}", nonce), nonce
    assert nonce == bind.bind_nonce("predicted-crypto-race-01", "acct-1", "agt_x")
    assert nonce != bind.bind_nonce("predicted-crypto-race-01", "acct-1", "agt_y")


def test_momentum_direction():
    rising = [100.0 * (1.001 ** i) for i in range(60)]
    falling = [100.0 * (0.999 ** i) for i in range(60)]
    flat = [100.0] * 60
    assert bot.momentum_score(rising) > 0.3
    assert bot.momentum_score(falling) < -0.3
    assert abs(bot.momentum_score(flat)) < 0.05
    assert bot.momentum_score([100.0, 101.0]) == 0.0


def test_exposure_bounds():
    weak = {s: -0.5 for s in bot.SYMBOLS}
    strong = {s: 1.0 for s in bot.SYMBOLS}
    assert bot.exposure_target(weak) == bot.WEAK_EXPOSURE
    assert math.isclose(bot.exposure_target(strong), bot.STRONG_EXPOSURE)
    for scores in (weak, strong, {s: 0.2 for s in bot.SYMBOLS}):
        total = bot.exposure_target(scores)
        parts = sum(bot.symbol_target_frac(s, scores, total) for s in bot.SYMBOLS)
        assert 0 < parts <= bot.STRONG_EXPOSURE + 1e-9, parts


if __name__ == "__main__":
    test_nonce_shape_and_stability()
    test_momentum_direction()
    test_exposure_bounds()
    print("all offline checks passed")
