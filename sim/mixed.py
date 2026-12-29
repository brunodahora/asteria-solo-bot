"""Strategy "mixed": candidate Automa changes on top of real_cards_r2 (real deck).

Every knob defaults to the current behavior (manual final + r2 fixes). New knobs (prefix x_):
  x_nopress_<d>        1 = no Pressão at difficulty d (e.g. iniciante)
  x_nopress_cards_<d>  list of AI cards whose Pressão is skipped at difficulty d
  x_nopress_cmd_<c>    list of AI cards whose Pressão is skipped for commander c
  x_mirror_max_<d>     max planets mirrored by the 1st AI card at difficulty d (0 = no limit)
  x_px_<card>          list of extra Pressão effects for AI card <card>, applied after the printed one:
                         "pldisc"  if the human holds x_pl_k+ Planet cards, they discard 1 (lowest Força)
                         "plsteal" if the human holds x_pl_k+ Planet cards, the Automa takes 1 into its Reserve
                         "drain"   if the human has x_drain_th+ E and x_drain_th+ M, they lose x_drain_n of each
                         "resv"    if 3 planets are open, the Automa takes 1 Planet from the deck into its Reserve
  x_px_<card>_replace  1 = the extra effects replace the printed Pressão
  x_pl_k (2) [x_pl_k_<card> per card], x_drain_th (6), x_drain_n (1)
  x_econ_<c>, x_res_<c>   per-commander Automa Econômica / Exploração targets (default: m3 values 9 / 3)
  x_tech_need, x_tech_need_engenheira   Expandir in area needed for Tecnológica (default 3 / 4)
  x_adv2_<card>        1 = AI card <card> advances 2 on every planet it acts on
  x_force_<d>_<c>      extra Automa Força in conflicts for commander c at difficulty d (default 0)
  x_start_res_<c>      Automa starting Energia = Minério for commander c (default: 2, Magnus 4)
  x_start_resv_<c>     extra Planets in the Automa Reserve at setup for commander c (default 0)
  x_adv2_behind        1 = the Automa advances 1 extra where the human marker is ahead of its marker
"""
from __future__ import annotations

import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import real_cards as R  # noqa: E402
import real_cards_r2 as R2  # noqa: E402


class MixMixin:
    def __init__(self, cfg, rng, mode):
        super().__init__(cfg, rng, mode)
        if mode == "solo":
            t, c, bot = cfg.t, cfg.commander, self.ps[1]
            r = t(f"x_start_res_{c}", None)
            if r is not None:
                bot.E = bot.M = r
            for _ in range(t(f"x_start_resv_{c}", 0)):
                self.ensure_pdeck()
                if self.pdeck:
                    bot.planets.append(self.pdeck.pop())

    # ------------------------------------------------------------------ goals
    def bot_reserve_target(self):
        return self.cfg.t(f"x_res_{self.cfg.commander}", super().bot_reserve_target())

    def bot_econ_target(self):
        return self.cfg.t(f"x_econ_{self.cfg.commander}", super().bot_econ_target())

    def check_achievements(self, p, active):
        if self.mode == "solo" and p == 1 and getattr(self, "_bot_end", False):
            # Automa end-of-Phase-3 check (same as asteria_sim.Game, with a tunable Tecnológica need)
            c, ps = self.cfg.commander, self.ps[1]
            if ps.dominated >= 3:
                self.score(1, "military", 3)
            if len(self.table) == 3 and len(ps.planets) >= self.bot_reserve_target():
                self.score(1, "explore", 2)
            need = self.cfg.t(f"x_tech_need_{c}", None)
            if need is None:
                need = 4 if c == "engenheira" else self.cfg.t("x_tech_need", 3)
            if len(ps.area) >= need and self.table and all(pl.cards[1] for pl in self.table):
                self.score(1, "tech", 2)
            tgt = self.bot_econ_target()
            if ps.E >= tgt and ps.M >= tgt and ("econ" not in ps.achieved or self.cfg.econ_repeat):
                self.score(1, "econ", 1)
                ps.E = ps.M = 0
            return
        super().check_achievements(p, active)

    def bot_conflict_bonus(self, pl):
        b = super().bot_conflict_bonus(pl)
        return b + self.cfg.t(f"x_force_{self.cfg.difficulty}_{self.cfg.commander}", 0)

    # ------------------------------------------------------------------ AI card
    def resolve_ai_card(self, card, mirror=True, forced=None):
        t = self.cfg.t
        k = t(f"x_mirror_max_{self.cfg.difficulty}", 0)
        saved = self.last_played
        if k and mirror and forced is None:
            seen = []
            for pl in self.last_played:
                if pl in self.table and not pl.met(self.T) and pl not in seen:
                    seen.append(pl)
            if len(seen) > k:
                prio = self.priority_planet()
                # keep the priority planet if it was played, then leftmost
                seen.sort(key=lambda pl: (pl is not prio, self.table.index(pl)))
                self.last_played = seen[:k]
        self._cur_card = card
        try:
            return super().resolve_ai_card(card, mirror=mirror, forced=forced)
        finally:
            self._cur_card = None
            self.last_played = saved

    def advance(self, pl, p, steps, collect=True):
        card = getattr(self, "_cur_card", None)
        if self.mode == "solo" and p == 1 and card is not None:
            t = self.cfg.t
            if t(f"x_adv2_{card}", 0) and steps < 2:
                steps = 2
            if t("x_adv2_behind", 0) and pl.pos[0] > pl.pos[1]:
                steps += 1
        return super().advance(pl, p, steps, collect)

    # ------------------------------------------------------------------ Pressão
    def pressure(self, card):
        t = self.cfg.t
        if t(f"x_nopress_{self.cfg.difficulty}", 0):
            return
        if card in t(f"x_nopress_cards_{self.cfg.difficulty}", ()):
            return
        if card in t(f"x_nopress_cmd_{self.cfg.commander}", ()):
            return
        if not t(f"x_px_{card}_replace", 0):
            super().pressure(card)
        hum, bot = self.ps[0], self.ps[1]
        for fx in t(f"x_px_{card}", ()):
            if fx in ("pldisc", "plsteal"):
                if hum.planets and len(hum.planets) >= t(f"x_pl_k_{card}", t("x_pl_k", 2)):
                    c = min(hum.planets, key=lambda c: c.force)
                    hum.planets.remove(c)
                    if fx == "pldisc":
                        self.pdisc.append(c)
                    else:
                        bot.planets.append(c)
            elif fx == "drain":
                th = t("x_drain_th", 6)
                if hum.E >= th and hum.M >= th:
                    n = t("x_drain_n", 1)
                    hum.E -= n
                    hum.M -= n
            elif fx == "resv":
                self.ensure_pdeck()
                if len(self.table) == 3 and self.pdeck:
                    bot.planets.append(self.pdeck.pop())


class RealSolo3(MixMixin, R2.RealSolo2):
    pass


def run_one(args):
    cfg, seed, mode = args
    cls = RealSolo3 if mode == "solo" else R2.RealDuel2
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
