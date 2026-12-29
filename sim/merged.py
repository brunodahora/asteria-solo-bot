"""Merged review candidate: mixed.py (x_* knobs) + a few extra knobs. Every knob defaults to current behaviour.
  x_pf_<card>        1 = the x_px_<card> effects only fire when the card is the 1st AI card of the turn
  x_drain_steal      1 = the "drain" effect gives the lost resources to the Automa
  x_px_lvl_<card>_<d> per-level override of x_px_<card> (list)
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_cards as R  # noqa: E402
import real_cards_r2 as R2  # noqa: E402
import mixed as MX  # noqa: E402


class MergeMixin:
    def resolve_ai_card(self, card, mirror=True, forced=None):
        self._first_ai = mirror
        return super().resolve_ai_card(card, mirror=mirror, forced=forced)

    def pressure(self, card):
        t, d, c = self.cfg.t, self.cfg.difficulty, self.cfg.commander
        if t(f"x_nopress_{d}", 0) or card in t(f"x_nopress_cards_{d}", ()) or card in t(f"x_nopress_cmd_{c}", ()):
            return
        if not t(f"x_px_{card}_replace", 0):
            R2.RealSolo2.pressure(self, card)
        if t(f"x_pf_{card}", 0) and not getattr(self, "_first_ai", True):
            return
        fxs = t(f"x_px_lvl_{card}_{d}", None)
        if fxs is None:
            fxs = t(f"x_px_{card}", ())
        hum, bot = self.ps[0], self.ps[1]
        for fx in fxs:
            if fx in ("pldisc", "plsteal"):
                if hum.planets and len(hum.planets) >= t(f"x_pl_k_{card}", t("x_pl_k", 2)):
                    pc = min(hum.planets, key=lambda q: q.force)
                    hum.planets.remove(pc)
                    if fx == "pldisc":
                        self.pdisc.append(pc)
                    else:
                        bot.planets.append(pc)
                    self.stats["pl_attack"] = self.stats.get("pl_attack", 0) + 1
            elif fx == "drain":
                th = t("x_drain_th", 6)
                if hum.E >= th and hum.M >= th:
                    n = t("x_drain_n", 1)
                    hum.E -= n
                    hum.M -= n
                    if t("x_drain_steal", 0):
                        bot.gain(n, n)
            elif fx == "resv":
                self.ensure_pdeck()
                if len(self.table) == 3 and self.pdeck:
                    bot.planets.append(self.pdeck.pop())


class RealSolo4(MergeMixin, MX.RealSolo3):
    pass


def run_one(args):
    cfg, seed, mode = args
    cls = RealSolo4 if mode == "solo" else R2.RealDuel2
    try:
        g = cls(cfg, random.Random(seed), mode).play()
    except Exception as e:  # report, never hide
        import traceback
        return ("ERR", repr(e)[:200] + traceback.format_exc()[-300:], 0, 0, 0, 0, None, None)
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points, g.first, dict(g.stats))


def simulate(cfg, n=2000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=50) if pool else list(map(run_one, jobs))
    s = R.summarize(res)
    good = [r for r in res if r[0] != "ERR"]
    s["econ_assist_per_game"] = sum(r[7].get("econ_assist", 0) for r in good) / max(1, len(good))
    return s
