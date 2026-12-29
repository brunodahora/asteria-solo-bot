"""Review fixes on top of real_cards.py (real-card mode). real_cards.py itself is unchanged.

Fixes (each has a tune knob, default on):
  r2_lyra_live   1  Lyra-9 priority "planeta sem carta Expandir dele" is read from the cards that are on
                    the planet now. m3v2 uses a sticky flag (bot_expanded) set when the Automa once placed
                    an Expandir there, so a planet where the human rotated or destroyed that card stayed
                    "has Expandir" forever. With the random pool cards could never be rotated/destroyed, so
                    the flag was exact there; with real cards it is not.
  r2_econ_assist 1  Vitória Econômica: before checking it, the human may use the free actions the rules give
                    to close a small gap: once-per-turn trades ([M] [TROCAR] [E], cards 9/21/22) and one
                    Planet card discarded for half its resources (free action, Etapa 2), as long as 5 cards
                    stay in hand and an unfinished Exploração keeps its 2 Planet cards. The old AI used
                    these only to pay card costs, so it sometimes sat at 9/7 with a trade available.
  r2_destroy_conflict 1  "Se vencer: Destrua 1 [EXPANDIR] qualquer" (2, 12) may also pick the loser's Expandir
                    on the conflict planet (it is still in play when the outcome resolves; without the fix it
                    always moved to the loser's area first).
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_cards as R  # noqa: E402
from asteria_sim import EXPAND  # noqa: E402


class FixMixin:
    # ---------------------------------------------------------------- Automa: Lyra priority
    def prio_key(self, rule):
        if rule == "lyra" and self.cfg.t("r2_lyra_live", 1):
            return lambda pl: 0 if not any(pc.side.kind == EXPAND for pc in pl.cards[1]) else 1
        return super().prio_key(rule)

    # ---------------------------------------------------------------- human: close the Econômica gap
    def check_achievements(self, p, active):
        if active and not self.is_bot(p) and self.cfg.t("r2_econ_assist", 1) and self.winner is None:
            self.econ_assist(p)
        super().check_achievements(p, active)

    def econ_assist(self, p):
        ps = self.ps[p]
        if "econ" in ps.achieved or ps.E + ps.M < 14:
            return
        cards = len(ps.hand) + len(ps.planets)
        if cards < 5:
            return
        trades = list(self.trades_left(p))

        def fix(E, M, ntr):
            # returns list of trade directions to reach 8/8, or None
            if E >= 8 and M >= 8:
                return []
            if E < 8 and M < 8:
                return None
            if E < 8:
                k = 8 - E
                return ["M2E"] * k if k <= ntr and M - k >= 8 else None
            k = 8 - M
            return ["E2M"] * k if k <= ntr and E - k >= 8 else None

        plan = fix(ps.E, ps.M, len(trades))
        disc = None
        if plan is None and cards - 1 >= 5:
            keep_explore = "explore" not in ps.achieved and len(ps.planets) <= 2
            if not keep_explore:
                for pc in sorted(ps.planets, key=lambda c: c.force):
                    for half in pc.half_yield():
                        t = fix(min(12, ps.E + half[0]), min(12, ps.M + half[1]), len(trades))
                        if t is not None:
                            plan, disc = t, (pc, half)
                            break
                    if plan is not None:
                        break
        if plan is None or (not plan and disc is None):
            return
        if disc is not None:
            ps.planets.remove(disc[0])
            self.pdisc.append(disc[0])
            ps.gain(*disc[1])
        for d, s in zip(plan, trades):
            self.used_once.add(("trade", id(s)))
            if d == "M2E":
                ps.M -= 1
                ps.E += 1
            else:
                ps.E -= 1
                ps.M += 1
        self.stats["econ_assist"] = self.stats.get("econ_assist", 0) + 1

    # ---------------------------------------------------------------- conflict planet Expandir
    def resolve_conflict(self, pl):
        self._conflict_pl = pl
        try:
            return super().resolve_conflict(pl)
        finally:
            self._conflict_pl = None

    def destroy_any_expand(self, p):
        pl = getattr(self, "_conflict_pl", None)
        o = 1 - p
        if pl is not None and self.cfg.t("r2_destroy_conflict", 1):
            oa = self.ps[o].area
            here = [q for q in pl.cards[o] if q.side.kind == EXPAND]
            lim = 4 if (self.mode == "solo" and o == 1 and self.cfg.commander == "engenheira") else 3
            # the loser's Expandir on this planet is about to enter its area; removing it denies Tecnológica
            # progress when the area is not full, otherwise fall back to the original choice
            if here and len(oa) < lim and "tech" not in self.ps[o].achieved:
                q = max(here, key=lambda z: z.side.force)
                pl.cards[o].remove(q)
                self.adisc.append(q.card)
                return
        return super().destroy_any_expand(p)


class RealDuel2(FixMixin, R.RealDuel):
    pass


class RealSolo2(FixMixin, R.RealSolo):
    pass


def run_one(args):
    cfg, seed, mode = args
    cls = RealSolo2 if mode == "solo" else RealDuel2
    try:
        g = cls(cfg, random.Random(seed), mode).play()
    except Exception as e:  # report, never hide
        return ("ERR", repr(e)[:200], 0, 0, 0, 0, None, None)
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points, g.first, dict(g.stats))


def simulate(cfg, n=2000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=50) if pool else list(map(run_one, jobs))
    s = R.summarize(res)
    good = [r for r in res if r[0] != "ERR"]
    s["econ_assist_per_game"] = sum(r[7].get("econ_assist", 0) for r in good) / max(1, len(good))
    return s
