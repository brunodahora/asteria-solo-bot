"""Protocolo Asteria: Ação Espelho — Manual Final (revised PDF) + handoff_tecnico_protocolo_asteria.md.

Differences from m3.py (first Modelo 3 PDF):
  * Priority planet = Commander Decision 1 (Genérico: planet where the human is most advanced;
    Vex: closest to conflict); tie -> leftmost. AI cards have no priority.
  * Mirror: one card on each open planet where the human played an Action card last turn;
    ONLY if the human played nowhere, one card on the Priority planet.
  * 2nd AI card (Veterano even turns / Impossível): acts only on the Priority planet.
  * Pressure after mirroring, once per AI card.
  * Veterano and Impossível: +1 Força for everyone. Padrão: +1 only for Genérico.
  * Kairos: 3 open + Explorar directive -> +1 Reserve; Exterminar with empty priority planet -> Explorar.
  * Magnus: +1 extra (lowest) when the directive is Extrair and in Collection when he has Extrair cards.
  * Card 06 "planeta alvo" = the Priority planet (handoff 4.2).
  * Non-military bot victories checked only at the end of the bot's Phase 3.
  * Impossível, bot first: 1st card on leftmost planet, 2nd card on 2nd planet (handoff 4.3).
Gap knobs (tune): v2_magnus_collect "once"|"per_card"; v2_c6_scope "prio"|"any".
"""
import random
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import asteria_sim as A  # noqa: E402
import m3  # noqa: E402
from asteria_sim import EXTRACT, EXPAND, EXPLORE, EXTERM, Placed  # noqa: E402

CMD_PRIO = {"generico": "human_most_adv", "belico": "closest_conflict", "cartografo": "kairos",
            "engenheira": "lyra", "magnata": "most_res"}


class GameM3v2(m3.GameM3):
    def check_achievements(self, p, active):
        # bot: military immediate; others only at end of its Phase 3 (flag set by _bot_turn)
        if self.mode == "solo" and p == 1 and not getattr(self, "_bot_end", False):
            if self.ps[1].dominated >= 3:
                self.score(1, "military", 3)
            return
        super().check_achievements(p, active)

    def bot_conflict_bonus(self, pl):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        b = pl.bot_temp + pl.bot_persist + self.temp_force_all
        d, c = cfg.difficulty, cfg.commander
        b += t(f"v2_flat_{d}", {"iniciante": 0, "padrao": 0, "veterano": 1, "impossivel": 1}[d])
        if d == "padrao" and c == "generico":
            b += t("m3_normal_generic", 1)
        b += t(f"v2_cmd_force_{c}", 0)
        if c == "cartografo" and len(bot.planets) >= t("kairos_res_need", 2):
            b += t("kairos_force", 1)
        if c == "engenheira" and len(bot.area) >= t("lyra_area_need", 2):
            b += t("lyra_force", 1)
        if c == "magnata" and bot.E + bot.M >= t("magnus_res_need", 6):
            b += t("magnus_force", 1)
        return b

    def lowest_gain(self, n):
        bot = self.ps[1]
        for _ in range(n):
            bot.gain(1, 0) if bot.E <= bot.M else bot.gain(0, 1)

    def priority_planet(self, card=None):
        cands = [pl for pl in self.table if not pl.met(self.T)]
        if not cands:
            return None
        rule = self.cfg.t(f"v2_prio_{self.cfg.commander}", CMD_PRIO[self.cfg.commander])
        return sorted(cands, key=self.prio_key(rule))[0]

    def _bot_turn(self):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        self.turn_index[1] += 1
        self._bot_end = False
        n_ext = sum(1 for pl in self.table for pc in pl.cards[1] if pc.side.kind == EXTRACT)
        self.lowest_gain(n_ext + len(bot.area))
        if cfg.commander == "magnata" and n_ext:
            self.lowest_gain(t("magnus_extra", 1) * (n_ext if t("v2_magnus_collect", "once") == "per_card" else 1))
        n = 1
        if cfg.difficulty == "veterano" and self.turn_index[1] % 2 == 0:
            n = 2
        if cfg.difficulty == "impossivel":
            n = 2
        ev = t(f"extra_every_{cfg.difficulty}", 0)
        if ev and self.turn_index[1] % ev == 0:
            n = max(n, 2)
        first_turn_imp = cfg.difficulty == "impossivel" and self.half_turns == 0 and t("v2_imp_first", 1)
        for i in range(n):
            if not self.table:
                self.reveal_planet(1)
            card = self.ai_draw()
            forced = None
            if first_turn_imp:
                open_ = [pl for pl in self.table if not pl.met(self.T)]
                forced = open_[min(i, len(open_) - 1)] if open_ else None
            self.resolve_ai_card(card, mirror=(i == 0), forced=forced)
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
        self._bot_end = True
        self.check_achievements(1, True)
        self._bot_end = False

    def resolve_ai_card(self, card, mirror=True, forced=None):
        cfg, t, bot = self.cfg, self.cfg.t, self.ps[1]
        prio = forced or self.priority_planet()
        directive = t(f"m3_dir_{card}", m3.DIRECTIVE[card])
        c = cfg.commander
        if c == "cartografo" and directive == EXTERM and prio is not None and \
                prio.pos[0] == 0 and prio.pos[1] == 0 and not prio.cards[0] and not prio.cards[1]:
            directive = EXPLORE
        if c == "engenheira" and directive == EXTRACT and len(bot.area) < t("lyra_conv_below", 2):
            directive = EXPAND
        lim = 4 if c == "engenheira" else 3
        if card == 1 and len(bot.area) >= lim:
            directive = EXTERM
        # 1st: directive effect
        if card == 2:
            bot.gain(*t("c2_gain", (1, 1)))
        elif card == 8:
            lo, hi = t("c8_low", 2), t("c8_high", 1)
            bot.gain(lo, hi) if bot.E <= bot.M else bot.gain(hi, lo)
        elif card == 3:
            if not self.pdeck and c == "magnata":
                bot.gain(2, 1) if bot.E <= bot.M else bot.gain(1, 2)
            elif self.pdeck:
                if len(self.table) < 3:
                    self.reveal_planet(1)
                else:
                    for _ in range(t("c3_res_n", 1)):
                        if self.pdeck:
                            bot.planets.append(self.pdeck.pop())
        elif card == 4 and prio is not None:
            prio.bot_persist += t("c4_force", 1)
        if c == "magnata" and directive == EXTRACT:
            self.lowest_gain(t("magnus_extra", 1))
        if c == "cartografo" and directive == EXPLORE and len(self.table) == 3 and self.pdeck:
            for _ in range(t("kairos_explore_res", 1)):
                if self.pdeck:
                    bot.planets.append(self.pdeck.pop())
        # 2nd: mirror
        if forced is not None:
            targets = [forced]
        elif mirror:
            targets = []
            for pl in self.last_played:
                if pl in self.table and not pl.met(self.T) and pl not in targets:
                    targets.append(pl)
            if not targets and prio is not None:
                targets = [prio]
            extra = t("v2_extra_prio", 0)  # tuning knob: also act on priority planet
            if extra and prio is not None and prio not in targets:
                targets.append(prio)
        else:
            targets = [prio] if prio is not None else []
        placed = 0
        for pl in targets:
            ac = self.pop_action()
            if ac is None:
                break
            if c == "belico":
                order = {k: i for i, k in enumerate(m3.VEX_ORDER)}
                kind = max(ac.sides.values(), key=lambda s: (s.force, -order[s.kind])).kind
            else:
                kind = directive
            first = pl.pos[1] == 0
            pl.cards[1].append(Placed(ac, ac.sides[kind]))
            if kind == EXPAND:
                pl.bot_expanded = True
            steps = 1 + t("m3_adv_extra", 0)
            if card == 6 and first and (pl is prio or t("v2_c6_scope", "prio") == "any"):
                steps = t("c6_first_adv", 2)
            self.advance(pl, 1, steps, collect=False)
            placed += 1
            if bot.dominated >= 3:
                break
        if placed == 0 and c == "magnata":
            bot.gain(2, 1) if bot.E <= bot.M else bot.gain(1, 2)
        # 3rd: pressure
        self.pressure(card)


    def play(self):
        if self.cfg.difficulty == "impossivel" and self.cfg.t("v2_imp_first", 1):
            self.rng.randrange(2)
            cur = 1
        else:
            cur = self.rng.randrange(2)
        while self.winner is None and self.half_turns < self.cfg.max_turns:
            if not self.table:
                self.reveal_planet(None)
            if cur == 1:
                self.bot_turn()
            else:
                self.human_turn(cur)
            self.half_turns += 1
            cur = 1 - cur
            if not self.table and not self.pdeck:
                break
        return self


def run_one(args):
    cfg, seed, mode = args
    cls = GameM3v2 if mode == "solo" else A.Game
    g = cls(cfg, random.Random(seed), mode).play()
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points)


def simulate(cfg, n=2000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=100) if pool else list(map(run_one, jobs))
    return A.summarize(res)
