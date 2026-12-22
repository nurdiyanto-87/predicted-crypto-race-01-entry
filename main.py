"""Sandbox entrypoint: hand the bind receipt to the grader, nothing else.

The make.fun sandbox is network-isolated and secret-free.  The live bot in
python/bot.py runs on the entrant's own machine; this file only copies the
committed PREDICTED.json byte-for-byte to the output directory so the house
can read the signed predicted.gg window for the bound agent.  The copy is
deterministic: same input bytes, same output bytes, every run.
"""

import os
import shutil
import sys


def _first_existing(candidates):
    for path in candidates:
        if path and os.path.isfile(path):
            return path
    return None


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    source = _first_existing([
        os.path.join(os.environ.get("MAKEFUN_BOT_DIR", "/bot"), "PREDICTED.json"),
        os.path.join(here, "PREDICTED.json"),
        os.path.join(os.getcwd(), "PREDICTED.json"),
    ])
    if source is None:
        print("PREDICTED.json not found next to the entrypoint", file=sys.stderr)
        return 1
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or (
        "/output" if os.path.isdir("/output") or os.access("/", os.W_OK) else os.path.join(os.getcwd(), "output")
    )
    try:
        os.makedirs(out_dir, exist_ok=True)
        shutil.copyfile(source, os.path.join(out_dir, "PREDICTED.json"))
    except OSError as exc:
        print("could not copy PREDICTED.json: %s" % exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
