"""Protocolo Asteria Modelo 3 (Ação Espelho) Automa, per src/assets/manual_solo.pdf (Modelo 3).

Reuses the audited base-game engine and human AI from asteria_sim.py; replaces the Automa.

Ambiguities (Config.tune keys):
  m3_prio      "card"  : AI cards keep their old Planet Priority (PDF no longer prints one)
               "left"  : priority planet = leftmost open planet
  m3_second    "full"  : with 2 AI cards, each card mirrors every planet the human used
               "prio"  : the 2nd card only acts on its priority planet
  m3_vet_bonus 1       : Veterano "bônus de combate do nível" = +1 Força for everyone
  m3_c4_persist 1      : card 04 +1 Força stays on the planet until its conflict (0 = this turn only)
Tuning knobs (defaults = PDF): see DEFAULT_CARDS / commander knobs below.
"""
import random
import sys
from dataclasses import replace
from multiprocessing import Pool

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import asteria_sim as A  # noqa: E402
from asteria_sim import EXTRACT, EXPAND, EXPLORE, EXTERM, Config, Placed  # noqa: E402

DIRECTIVE = {1: EXPAND, 2: EXTRACT, 3: EXPLORE, 4: EXTERM, 5: EXPAND, 6: EXTERM, 7: EXPLORE, 8: EXTRACT}
VEX_ORDER = [EXTERM, EXPAND, EXPLORE, EXTRACT]


class GameM3(A.Game):
    def __init__(self, cfg, rng, mode):
        super().__init__(cfg, rng, mode)
        self.cur_played = []
        self.last_played = []

    # ---------- bookkeeping of the human's last turn ----------
    def human_turn(self, p):
        self.cur_played = []
        super().human_turn(p)
        if p == 0:
            self.last_played = list(self.cur_played)

    def do_play(self, p, pl, c, s):
        super().do_play(p, pl, c, s)
        if p == 0:
            self.cur_played.append(pl)

    # ---------- victory thresholds (PDF: same for all commanders) ----------
    def bot_reserve_target(self):
        return self.cfg.t("m3_reserve_target", 3)

    def bot_econ_target(self):
        return self.cfg.t("m3_econ_target", 9)

    # ---------- conflict strength ----------
    def bot_conflict_bonus(self, pl):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        b = pl.bot_temp + pl.bot_persist + self.temp_force_all
        d, c = cfg.difficulty, cfg.commander
        if d == "padrao":
            b += t("m3_normal_generic", 1) if c == "generico" else t("m3_normal_cmd", 0)
        elif d == "veterano":
            b += t("m3_vet_bonus", 1)
        elif d == "impossivel":
            b += t("expert_flat", 1)
        if c == "cartografo" and len(bot.planets) >= t("kairos_res_need", 2):
            b += t("kairos_force", 1)
        if c == "engenheira" and len(bot.area) >= t("lyra_area_need", 2):
            b += t("lyra_force", 1)
        if c == "magnata" and bot.E + bot.M >= t("magnus_res_need", 6):
            b += t("magnus_force", 1)
        if c == "belico":
            b += t("vex_per_exterm", 0) * sum(1 for pc in pl.cards[1] if pc.side.kind == EXTERM)
        return b

    # ---------- Automa turn ----------
    def _bot_turn(self):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        self.turn_index[1] += 1
        n_inc = sum(1 for pl in self.table for pc in pl.cards[1] if pc.side.kind == EXTRACT) + len(bot.area)
        for _ in range(n_inc):
            bot.gain(1, 0) if bot.E <= bot.M else bot.gain(0, 1)
        self.check_achievements(1, True)
        if self.winner is not None:
            return
        n = 1
        if cfg.difficulty == "veterano" and self.turn_index[1] % 2 == 0:
            n = 2
        if cfg.difficulty == "impossivel":
            n = 2
        ev = t(f"extra_every_{cfg.difficulty}", 0)
        if ev and self.turn_index[1] % ev == 0:
            n = max(n, 2)
        for i in range(n):
            if not self.table:
                self.reveal_planet(1)
            card = self.ai_draw()
            self.resolve_ai_card(card, mirror=(i == 0 or t("m3_second", "full") == "full"))
            self.check_achievements(1, True)
            self.check_achievements(0, False)
            if self.winner is not None:
                return
        for pl in [x for x in self.table if x.met(self.T)]:
            self.resolve_conflict(pl)
            self.check_achievements(1, True)
            self.check_achievements(0, False)
            if self.winner is not None:
                return
        if not self.table:
            self.reveal_planet(1)
        self.check_achievements(1, True)

    def priority_planet(self, card):
        cands = [pl for pl in self.table if not pl.met(self.T)]
        if not cands:
            return None
        if self.cfg.t("m3_prio", "card") == "left":
            ck = lambda pl: 0
        else:
            ck = self.prio_key(self.cfg.t(f"m3_prio_{card}", self.CARD_PRIO[card]))
        cmd = {"cartografo": "kairos", "engenheira": "lyra", "magnata": "most_res"}.get(self.cfg.commander)
        cmd = self.cfg.t(f"m3_cmdprio_{self.cfg.commander}", cmd)
        if cmd:
            kk = self.prio_key(cmd)
            return sorted(cands, key=lambda pl: (kk(pl), ck(pl)))[0]
        return sorted(cands, key=ck)[0]

    def side_for(self, card, ac, pl):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        kind = DIRECTIVE[card]
        lim = 4 if cfg.commander == "engenheira" else 3
        if t("m3_dir_" + str(card), None):
            kind = t("m3_dir_" + str(card), None)
        if card == 1 and len(bot.area) >= lim:
            kind = EXTERM
        c = cfg.commander
        if c == "belico":
            order = {k: i for i, k in enumerate(VEX_ORDER)}
            return max(ac.sides.values(), key=lambda s: (s.force, -order[s.kind])).kind
        if c == "cartografo" and kind == EXTERM and pl.pos[0] == 0 and pl.pos[1] == 0 \
                and not pl.cards[0] and not pl.cards[1]:
            kind = EXPLORE
        if c == "engenheira" and kind == EXTRACT and len(bot.area) < t("lyra_conv_below", 2):
            kind = EXPAND
        return kind

    def resolve_ai_card(self, card, mirror=True):
        cfg, t, bot, hum = self.cfg, self.cfg.t, self.ps[1], self.ps[0]
        self.pressure(card)
        prio = self.priority_planet(card)
        targets = [pl for pl in self.last_played if pl in self.table and not pl.met(self.T)] if mirror else []
        seen = []
        for pl in targets:
            if pl not in seen:
                seen.append(pl)
        targets = seen
        if prio is not None and prio not in targets:
            targets.append(prio)
        did_any = False
        for pl in targets:
            ac = self.pop_action()
            if ac is None:
                break
            kind = self.side_for(card, ac, pl)
            first = pl.pos[1] == 0
            pl.cards[1].append(Placed(ac, ac.sides[kind]))
            if kind == EXPAND:
                pl.bot_expanded = True
            steps = 1 + t("m3_adv_extra", 0)
            if card == 6 and first:
                steps = t("c6_first_adv", 2)
            self.advance(pl, 1, steps, collect=False)
            did_any = True
        # once-per-card directive effects
        if card == 2:
            bot.gain(*t("c2_gain", (1, 1)))
        elif card == 8:
            lo, hi = t("c8_low", 2), t("c8_high", 1)
            bot.gain(lo, hi) if bot.E <= bot.M else bot.gain(hi, lo)
        elif card == 3:
            if self.pdeck:
                if len(self.table) < 3:
                    self.reveal_planet(1)
                else:
                    for _ in range(t("c3_res_n", 1)):
                        if self.pdeck:
                            bot.planets.append(self.pdeck.pop())
            elif cfg.commander == "magnata":
                bot.gain(2, 2)
        elif card == 4 and prio is not None and prio in self.table:
            f = t("c4_force", 1)
            if t("m3_c4_persist", 1):
                prio.bot_persist += f
            else:
                prio.bot_temp += f
        elif card == 7:
            for _ in range(t("c7_res_n", 0)):
                if self.pdeck and len(self.table) == 3:
                    bot.planets.append(self.pdeck.pop())
        if not did_any and cfg.commander == "magnata":
            bot.gain(2, 2)

    def pressure(self, card):
        t, bot, hum = self.cfg.t, self.ps[1], self.ps[0]
        if card == 5:
            self.temp_force_all += t("p5_force", 1)
            return
        if card == 7:
            if len(bot.planets) < t("p7_below", 1) and len(self.table) == 3 and self.pdeck:
                bot.planets.append(self.pdeck.pop())
            return
        if card == 8:
            if len(hum.hand) + len(hum.planets) > t("p8_over", 4):
                super().pressure(8)
            return
        super().pressure(card)


def run_one(args):
    cfg, seed, mode = args
    cls = GameM3 if mode == "solo" else A.Game
    g = cls(cfg, random.Random(seed), mode).play()
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points)


def simulate(cfg, n=2000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=100) if pool else list(map(run_one, jobs))
    return A.summarize(res)
