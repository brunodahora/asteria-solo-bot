"""Real-card simulations with the review fixes of real_cards_r2.py (same output as run_real.py).

Usage:
  python3 sim/run_real2.py duel  [n] ['<tune json>']
  python3 sim/run_real2.py solo  [n] ['<tune json>'] [skilled|casual|both]
  python3 sim/run_real2.py final            # duel 5000, solo skilled n=3000, solo casual n=1500
"""
import json
import sys
from multiprocessing import Pool

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import real_cards_r2 as R2  # noqa: E402
import run_real as RR  # noqa: E402

RR.R = R2  # run_real's duel()/solo() call R.simulate; point them at the fixed classes

if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "final"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    tune = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    skill = sys.argv[4] if len(sys.argv) > 4 else "both"
    with Pool() as pool:
        if what == "final":
            RR.duel(5000, tune, pool)
            RR.solo(3000, tune, pool, ["skilled"])
            RR.solo(1500, tune, pool, ["casual"])
        else:
            if what == "duel":
                RR.duel(n, tune, pool)
            if what == "solo":
                RR.solo(n, tune, pool, ["skilled", "casual"] if skill == "both" else [skill])
