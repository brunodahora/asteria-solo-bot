"""Monte Carlo simulator for Asteria (duel) and the Protocolo Asteria solo Automa.

Base-game Action/Planet card values are not published in the manual, so every game
draws a fresh, plausible card pool (see gen_action_deck / gen_planet_deck). Results are
averaged over that uncertainty.

Ambiguous rules are exposed as fields on Config so they can be swept.
"""
from __future__ import annotations

import random
from dataclasses import dataclass, field, replace
from typing import Optional

EXTRACT, EXPAND, EXPLORE, EXTERM = "extract", "expand", "explore", "exterm"
TYPES = (EXTRACT, EXPAND, EXPLORE, EXTERM)


# --------------------------------------------------------------------------
# Configuration
# --------------------------------------------------------------------------
@dataclass
class Config:
    track: int = 5                 # spaces on a planet; markers meet when h + b >= track + 1
    advance_mode: str = "always"   # "always": every bot action advances 1; "explicit": only when card text says so
    cmd_priority: str = "override" # "override": commander priority replaces card priority; "tiebreak"
    difficulty: str = "padrao"     # iniciante | padrao | veterano | impossivel
    commander: str = "generico"    # generico | belico | cartografo | engenheira | magnata
    econ_target: Optional[int] = None      # default: 8 for Magnus (printed card), 9 otherwise (PDF)
    explore_reserve: Optional[int] = None  # default: 2 for Kairos (printed card), 3 otherwise (PDF)
    force_table: str = "wide"      # "wide": every side can fight (manual examples); "narrow": only Exterminar fights
    econ_repeat: bool = False      # bot economic point repeatable?
    kairos_extra: bool = True      # Kairos gains +1 extra reserve on Explore with 3 open
    human_skill: str = "skilled"   # skilled | casual
    max_turns: int = 80            # half-turns before declaring a draw
    # --- tuning knobs (AI card values). Defaults = current printed cards. ---
    tune: dict = field(default_factory=dict)

    def t(self, key, default):
        return self.tune.get(key, default)


# --------------------------------------------------------------------------
# Card data (generated)
# --------------------------------------------------------------------------
@dataclass
class Side:
    kind: str
    force: int
    cost: tuple = (0, 0)
    gain: tuple = (0, 0)       # extract: immediate + every collection
    income: tuple = (0, 0)     # expand: every collection while active
    exp_force: int = 0         # expand: +force in conflicts on its planet
    explore: str = "draw"      # explore: draw | reveal
    ext_drain: int = 0         # exterminate immediate: opponent loses N resources


@dataclass
class ActionCard:
    cid: int
    sides: dict


@dataclass
class PlanetCard:
    pid: int
    force: int
    res: list                  # per space (from side A): (E, M)

    def half_yield(self, track):
        h = track // 2
        a = self.res[:h]
        b = self.res[track - h:]
        sa = (sum(x[0] for x in a), sum(x[1] for x in a))
        sb = (sum(x[0] for x in b), sum(x[1] for x in b))
        return sa, sb


def _split(rng, total):
    e = rng.randint(0, total)
    return (e, total - e)


def gen_action_deck(rng, force_table="wide", n=38):
    deck = []
    for i in range(n):
        g = rng.choice([1, 2, 2, 2, 3])
        gain = rng.choice([(g, 0), (0, g), _split(rng, g)])
        cost = _split(rng, rng.randint(3, 7))      # one printed cost per card (manual examples: 4/3)
        if force_table == "wide":
            fx, fe, fp, fk = [-2, -1, 0, 1, 2], [-1, 0, 1, 2, 3, 4, 5], [-1, 0, 1, 2, 3], [1, 2, 3, 3, 4, 5]
        else:
            fx, fe, fp, fk = [-1, 0, 0, 1, 1, 2], [0, 0, 1, 1, 2], [0, 0, 1, 1, 2], [2, 3, 3, 4, 4, 5]
        s_ext = Side(EXTRACT, rng.choice(fx), gain=gain)
        inc = rng.choice([(1, 0), (0, 1), (0, 0)])
        s_exp = Side(EXPAND, rng.choice(fe), cost=cost,
                     income=inc, exp_force=1 if inc == (0, 0) else rng.choice([0, 0, 1]))
        s_xpl = Side(EXPLORE, rng.choice(fp), cost=cost,
                     explore=rng.choice(["draw", "draw", "reveal"]))
        s_ext2 = Side(EXTERM, rng.choice(fk), cost=cost,
                      ext_drain=rng.choice([0, 0, 1, 2]))
        deck.append(ActionCard(i, {EXTRACT: s_ext, EXPAND: s_exp, EXPLORE: s_xpl, EXTERM: s_ext2}))
    rng.shuffle(deck)
    return deck


def gen_planet_deck(rng, track, n=14):
    deck = []
    for i in range(n):
        res = []
        for s in range(track):
            u = rng.choice([0, 1, 1, 1, 2])
            res.append(_split(rng, u))
        deck.append(PlanetCard(i, rng.choice([1, 2, 2, 3, 3, 4, 5]), res))
    rng.shuffle(deck)
    return deck


# --------------------------------------------------------------------------
# Table state
# --------------------------------------------------------------------------
@dataclass
class Placed:
    card: ActionCard
    side: Side
    persist_force: int = 0      # e.g. AI card 04 (+2 in this planet's conflict)


class Planet:
    def __init__(self, card: PlanetCard, flip: bool):
        self.card = card
        # res_for[p][k] = resources for player p entering their k-th space (1-indexed)
        res = card.res if not flip else list(reversed(card.res))
        self.res0 = res
        self.pos = [0, 0]
        self.cards = [[], []]
        self.pending_initiator = None
        self.bot_temp = 0          # temporary bot force this bot turn
        self.bot_expanded = False  # bot performed Expandir targeting this planet
        self.bot_persist = 0       # printed "+N Força no Conflito deste planeta" (token on planet)

    def res_for(self, p, k, track):
        if k < 1 or k > track:
            return (0, 0)
        return self.res0[k - 1] if p == 0 else self.res0[track - k]

    def gap(self, track):
        return track + 1 - self.pos[0] - self.pos[1]

    def met(self, track):
        return self.pos[0] > 0 and self.pos[1] > 0 and self.pos[0] + self.pos[1] >= track + 1

    def total_res(self):
        return sum(a + b for a, b in self.res0)


@dataclass
class PlayerState:
    E: int = 2
    M: int = 2
    hand: list = field(default_factory=list)       # ActionCards
    planets: list = field(default_factory=list)    # PlanetCards in hand (human) / reserve (bot)
    area: list = field(default_factory=list)       # Expand Sides in area
    dominated: int = 0
    achieved: set = field(default_factory=set)
    points: int = 0
    econ_marks: int = 0

    def gain(self, e, m):
        self.E = min(12, max(0, self.E + e))
        self.M = min(12, max(0, self.M + m))

    def lose(self, n):
        for _ in range(n):
            if self.E == 0 and self.M == 0:
                return
            if self.E >= self.M:
                self.E -= 1
            else:
                self.M -= 1


class Game:
    def __init__(self, cfg: Config, rng: random.Random, mode: str):
        self.cfg = cfg
        self.rng = rng
        self.mode = mode  # "solo" (p0 human vs p1 Automa) or "duel" (p0 vs p1 both human AI)
        self.T = cfg.track
        self.adeck = gen_action_deck(rng, cfg.force_table)
        self.adisc = []
        self.pdeck = gen_planet_deck(rng, self.T)
        self.pdisc = []
        self.table: list[Planet] = []
        self.ps = [PlayerState(), PlayerState()]
        self.winner: Optional[int] = None
        self.win_path = None
        self.half_turns = 0
        self.conflicts = 0
        self.conflict_wins = [0, 0]
        self.turn_index = [0, 0]
        self.temp_force_all = 0
        self.side_owner = {}
        self.turn_drawn = []
        # setup
        for _ in range(2):
            self.reveal_planet(None)
        for p in (0, 1) if mode == "duel" else (0,):
            for _ in range(3):
                self.draw_action(self.ps[p])
            self.ps[p].planets.append(self.pdeck.pop())
        if mode == "solo":
            self.ai_deck = list(range(1, 9))
            rng.shuffle(self.ai_deck)
            self.ai_disc = []
            bot = self.ps[1]
            if cfg.commander == "magnata":
                bot.E = bot.M = 4
            if cfg.commander == "cartografo" and self.pdeck:
                bot.planets.append(self.pdeck.pop())
            if cfg.difficulty == "impossivel" and self.table:
                self.table[0].pos[1] = cfg.t("expert_start_adv", 1)

    # ---------------- utilities ----------------
    def draw_action(self, ps):
        if not self.adeck:
            self.adeck, self.adisc = self.adisc, []
            self.rng.shuffle(self.adeck)
        if self.adeck:
            ps.hand.append(self.adeck.pop())

    def pop_action(self):
        if not self.adeck:
            self.adeck, self.adisc = self.adisc, []
            self.rng.shuffle(self.adeck)
        return self.adeck.pop() if self.adeck else None

    def reveal_planet(self, chooser):
        if len(self.table) >= 3 or not self.pdeck:
            return None
        card = self.pdeck.pop()
        if chooser is None or (self.mode == "solo" and chooser == 1):
            flip = self.rng.random() < 0.5
        else:
            # chooser picks orientation that favours their first spaces
            a = Planet(card, False)
            b = Planet(card, True)
            va = sum(sum(a.res_for(chooser, k, self.T)) for k in (1, 2, 3))
            vb = sum(sum(b.res_for(chooser, k, self.T)) for k in (1, 2, 3))
            flip = vb > va
        pl = Planet(card, flip)
        self.table.append(pl)
        return pl

    def score(self, p, name, pts):
        ps = self.ps[p]
        if name in ps.achieved and not (name == "econ" and self.mode == "solo" and p == 1 and self.cfg.econ_repeat):
            return
        ps.achieved.add(name)
        ps.points += pts
        if ps.points >= 3 and self.winner is None:
            self.winner = p
            self.win_path = name

    def check_achievements(self, p, active):
        ps = self.ps[p]
        is_bot = self.mode == "solo" and p == 1
        if ps.dominated >= 3:
            self.score(p, "military", 3)
        if is_bot:
            if len(self.table) == 3 and len(ps.planets) >= self.bot_reserve_target():
                self.score(p, "explore", 2)
            need = 4 if self.cfg.commander == "engenheira" else 3
            if len(ps.area) >= need and self.table and all(pl.cards[1] for pl in self.table):
                self.score(p, "tech", 2)
            tgt = self.bot_econ_target()
            if ps.E >= tgt and ps.M >= tgt and ("econ" not in ps.achieved or self.cfg.econ_repeat):
                self.score(p, "econ", 1)
                ps.E = ps.M = 0
        else:
            if len(self.table) == 3 and len(ps.planets) >= 2:
                self.score(p, "explore", 2)
            if len(ps.area) >= 3 and self.table and all(
                    any(pc.side.kind == EXPAND for pc in pl.cards[p]) for pl in self.table):
                self.score(p, "tech", 2)
            if active and "econ" not in ps.achieved and len(ps.hand) + len(ps.planets) >= 5 \
                    and ps.E >= 8 and ps.M >= 8:
                ps.E -= 8
                ps.M -= 8
                self.score(p, "econ", 1)

    def bot_reserve_target(self):
        if self.cfg.explore_reserve is not None:
            return self.cfg.explore_reserve
        return 2 if self.cfg.commander == "cartografo" else 3

    def bot_econ_target(self):
        if self.cfg.econ_target is not None:
            return self.cfg.econ_target
        return 8 if self.cfg.commander == "magnata" else 9

    def placed_force(self, pl, p):
        f = 0
        for pc in pl.cards[p]:
            f += pc.side.force + pc.persist_force
            if pc.side.kind == EXPAND:
                f += pc.side.exp_force
        return f

    def advance(self, pl, p, steps, collect=True):
        """Move marker; returns resources gained. Caps at meeting point."""
        ge = gm = 0
        for _ in range(steps):
            if pl.met(self.T):
                break
            pl.pos[p] += 1
            if collect:
                e, m = pl.res_for(p, pl.pos[p], self.T)
                ge += e
                gm += m
            if pl.met(self.T) and pl.pending_initiator is None:
                pl.pending_initiator = p
        return ge, gm

    # ---------------- conflict ----------------
    def bot_conflict_bonus(self, pl):
        cfg = self.cfg
        bot = self.ps[1]
        bonus = pl.bot_temp + self.temp_force_all + pl.bot_persist
        if cfg.difficulty == "padrao" and len(bot.area) >= 1:
            bonus += cfg.t("normal_flat", 1)
        if cfg.difficulty == "veterano":
            bonus += cfg.t("veteran_flat", 0)
        if cfg.difficulty == "impossivel":
            bonus += cfg.t("expert_flat", 1)
        if cfg.commander == "belico":
            bonus += cfg.t("vex_per_exterm", 1) * sum(1 for pc in pl.cards[1] if pc.side.kind == EXTERM)
        if cfg.commander == "engenheira":
            bonus += cfg.t("lyra_per_expand", 1) * len(bot.area)
        return bonus

    def resolve_conflict(self, pl):
        self.conflicts += 1
        init = pl.pending_initiator if pl.pending_initiator is not None else 0
        f = [self.placed_force(pl, 0), self.placed_force(pl, 1)]
        # area expand force bonus (human / duel players): expands with exp_force in area add +1? no – planet only
        if self.mode == "solo":
            f[1] += self.bot_conflict_bonus(pl)
            # human decides planet card from hand (simultaneous; sees bot visible force)
            f[0] += self.human_conflict_card(0, f[0], f[1], bot_hidden=True)
            bot = self.ps[1]
            if bot.planets:
                # bot discards strongest? manual: "descarta 1 delas" -> take first (random)
                c = bot.planets.pop(self.rng.randrange(len(bot.planets)))
                f[1] += c.force
                self.pdisc.append(c)
            elif self.pdeck:
                c = self.pdeck.pop()
                f[1] += c.force
                self.pdisc.append(c)
        else:
            a = self.human_conflict_card(0, f[0], f[1], bot_hidden=bool(self.ps[1].planets))
            b = self.human_conflict_card(1, f[1], f[0], bot_hidden=bool(self.ps[0].planets))
            f[0] += a
            f[1] += b
        if f[0] == f[1]:
            w = init
        else:
            w = 0 if f[0] > f[1] else 1
        self.conflict_wins[w] += 1
        ps_w = self.ps[w]
        ps_w.dominated += 1
        self.pdisc.append(pl.card)
        for p in (0, 1):
            for pc in pl.cards[p]:
                if pc.side.kind == EXPAND:
                    self.ps[p].area.append(pc.side)
                    self.side_owner[id(pc.side)] = pc.card
                else:
                    self.adisc.append(pc.card)
            lim = 4 if (self.mode == "solo" and p == 1 and self.cfg.commander == "engenheira") else 3
            if len(self.ps[p].area) > lim:
                self.ps[p].area.sort(key=lambda s: -(sum(s.income) + s.exp_force))
                for sd in self.ps[p].area[lim:]:
                    if id(sd) in self.side_owner:
                        self.adisc.append(self.side_owner[id(sd)])
                self.ps[p].area = self.ps[p].area[:lim]
        self.table.remove(pl)

    def human_conflict_card(self, p, mine, theirs, bot_hidden):
        ps = self.ps[p]
        if not ps.planets:
            return 0
        exp_bluff = 2.9 if bot_hidden else 0
        margin = mine - (theirs + exp_bluff)
        if margin > 2.5:
            return 0
        decisive = any(x.dominated >= 2 for x in self.ps)
        econ_open = "econ" not in ps.achieved and ps.E >= 6 and ps.M >= 6
        explore_open = "explore" not in ps.achieved
        precious = len(ps.planets) <= 2 and (econ_open or explore_open) and not decisive
        if self.cfg.human_skill == "casual":
            precious = False
        cards = sorted(ps.planets, key=lambda c: c.force)
        reach = [c for c in cards if margin + c.force >= 0.5]
        if reach:
            pick = reach[0]
            if precious and margin < -3:
                return 0
        else:
            if not decisive:
                return 0
            pick = cards[-1]
        ps.planets.remove(pick)
        self.pdisc.append(pick)
        return pick.force

    # ---------------- human turn ----------------
    def human_turn(self, p):
        ps = self.ps[p]
        opp = 1 - p
        # Phase 1: collect
        for pl in self.table:
            for pc in pl.cards[p]:
                if pc.side.kind == EXTRACT:
                    ps.gain(*pc.side.gain)
                elif pc.side.kind == EXPAND:
                    ps.gain(*pc.side.income)
        for s in ps.area:
            ps.gain(*s.income)
        self.check_achievements(p, True)
        if self.winner is not None:
            return
        # Phase 2: play cards
        first_turn_limit = (self.half_turns == 0)
        played_on = set()
        plays = 0
        casual = self.cfg.human_skill == "casual"
        while ps.hand:
            if first_turn_limit and plays >= 1:
                break
            opts = []
            for pl in list(self.table):
                if id(pl) in played_on or pl.met(self.T):
                    continue
                for c in ps.hand:
                    for kind, s in c.sides.items():
                        sc, need_discard = self.eval_play(p, pl, c, s)
                        if sc is None:
                            continue
                        opts.append((sc, pl, c, s, need_discard))
            if not opts:
                break
            if casual:
                opts.sort(key=lambda o: -o[0])
                top = [o for o in opts[:6] if o[0] > -0.5]
                if not top:
                    break
                choice = self.rng.choice(top) if self.rng.random() < 0.5 else top[0]
            else:
                choice = max(opts, key=lambda o: o[0])
                if choice[0] <= 0.15:
                    break
            sc, pl, c, s, need_discard = choice
            if need_discard is not None:
                ps.planets.remove(need_discard)
                self.pdisc.append(need_discard)
                y = need_discard.half_yield(self.T)
                ps.gain(*max(y, key=sum))
            self.do_play(p, pl, c, s)
            played_on.add(id(pl))
            plays += 1
            self.check_achievements(p, True)
            if self.winner is not None:
                return
        # free action: discard planet card for resources when rich in planet cards and econ close
        if len(ps.planets) > 2:
            c = min(ps.planets, key=lambda c: c.force)
            ps.planets.remove(c)
            self.pdisc.append(c)
            ps.gain(*max(c.half_yield(self.T), key=sum))
        self.check_achievements(p, True)
        if self.winner is not None:
            return
        # Phase 3: conflicts
        for pl in [x for x in self.table if x.met(self.T)]:
            self.resolve_conflict(pl)
            self.check_achievements(p, True)
            self.check_achievements(1 - p, False)
            if self.winner is not None:
                return
        while len(ps.hand) < 3:
            before = len(ps.hand)
            self.draw_action(ps)
            if len(ps.hand) == before:
                break
        if not self.table:
            self.reveal_planet(None)
        self.check_achievements(p, True)

    def opp_force_estimate(self, p, pl):
        opp = 1 - p
        f = self.placed_force(pl, opp)
        if self.mode == "solo" and opp == 1:
            f += self.bot_conflict_bonus(pl) + 2.9
        else:
            f += 2.9 if self.ps[opp].planets else 0
        return f

    def eval_play(self, p, pl, c, s):
        ps = self.ps[p]
        T = self.T
        cfg = self.cfg
        # resources from marker movement (can be used to pay)
        nxt = pl.pos[p] + 1
        ge, gm = pl.res_for(p, nxt, T)
        E, M = ps.E + ge, ps.M + gm
        need_discard = None
        ce, cm = s.cost
        if s.kind != EXTRACT and (E < ce or M < cm):
            # try discarding a planet card
            for pc in ps.planets:
                y = max(pc.half_yield(T), key=sum)
                if E + y[0] >= ce and M + y[1] >= cm:
                    need_discard = pc
                    break
            if need_discard is None:
                return None, None
        econ_done = "econ" in ps.achieved

        def rv(cur, add):
            v = 0.0
            for k in range(add):
                x = cur + k
                v += 0 if x >= 12 else (0.15 if (x >= 8 or econ_done) else 0.35)
            return v

        sc = rv(ps.E, ge) + rv(ps.M, gm)
        opp_pos = pl.pos[1 - p]
        gap_now = T + 1 - pl.pos[p] - opp_pos
        turns_left = 4 if opp_pos == 0 else max(0, min(4, (gap_now - 1) // 2 + 1))
        if s.kind == EXTRACT:
            g_e, g_m = s.gain
            sc += rv(E, g_e) + rv(M, g_m) + 0.6 * turns_left * (rv(E + g_e, g_e) + rv(M + g_m, g_m))
            low = min(ps.E, ps.M)
            if low < 3:
                sc += 0.2 * sum(s.gain)
        elif s.kind == EXPAND:
            sc += 0.6 * turns_left * (rv(E, s.income[0]) + rv(M, s.income[1])) + 0.4 * s.exp_force
            if "tech" not in ps.achieved:
                n_on_planet = sum(1 for x in self.table for q in x.cards[p] if q.side.kind == EXPAND)
                sc += 1.2 if len(ps.area) + n_on_planet < 5 else 0.3
                if not any(q.side.kind == EXPAND for q in pl.cards[p]):
                    sc += 0.6
        elif s.kind == EXPLORE:
            solo_def = self.mode == "solo" and p == 0 and self.cfg.human_skill == "skilled"
            bot = self.ps[1 - p]
            if s.explore == "draw":
                if self.pdeck:
                    sc += 1.0
                    if len(ps.planets) < 2 and ("explore" not in ps.achieved or not econ_done):
                        sc += 1.5
                else:
                    sc -= 0.5
            else:
                if len(self.table) < 3 and self.pdeck:
                    sc += 1.0
                    if "explore" not in ps.achieved and len(ps.planets) >= 2 and len(self.table) == 2:
                        sc += 4.0
                    if solo_def:
                        need = 4 if self.cfg.commander == "engenheira" else 3
                        if "tech" not in bot.achieved and len(bot.area) >= need - 1 and \
                                all(x.cards[1] for x in self.table):
                            sc += 2.5
                        if "explore" not in bot.achieved and len(self.table) == 2 and \
                                len(bot.planets) >= self.bot_reserve_target() - 1:
                            sc -= 2.5
                else:
                    sc -= 0.5
        elif s.kind == EXTERM:
            w = 0.2
            if self.mode == "solo" and p == 0:
                bot = self.ps[1]
                tgt = self.bot_econ_target()
                if "econ" not in bot.achieved and bot.E >= tgt - 3 and bot.M >= tgt - 3:
                    w = 1.0
            sc += w * s.ext_drain
        if s.kind != EXTRACT:
            sc -= 0.28 * (ce + cm) if need_discard is None else 0.28 * (ce + cm) + 1.2
        # conflict considerations
        my_force = self.placed_force(pl, p) + s.force + (s.exp_force if s.kind == EXPAND else 0)
        hand_bonus = max((x.force for x in ps.planets), default=0)
        opp_f = self.opp_force_estimate(p, pl)
        new_gap = T + 1 - (pl.pos[p] + 1) - opp_pos
        mil_value = 3.0 + (2.0 if ps.dominated == 2 else 0) + (1.5 if self.ps[1 - p].dominated == 2 else 0)
        if opp_pos > 0 and new_gap <= 0:
            margin = my_force + hand_bonus - opp_f
            pwin = 1 / (1 + pow(2.7, -0.9 * (margin + 0.5)))
            sc += mil_value * (2 * pwin - 1)
        else:
            sc += 0.25 * s.force
            if opp_pos > 0 and new_gap == 1:
                margin = my_force + hand_bonus - (opp_f + 2.0)
                pwin = 1 / (1 + pow(2.7, -0.9 * margin))
                sc += 0.8 * mil_value * (pwin - 0.5)
        if s.kind == EXTERM and opp_pos == 0 and pl.pos[p] < 1:
            sc -= 0.5
        return sc, need_discard

    def do_play(self, p, pl, c, s):
        ps = self.ps[p]
        ps.hand.remove(c)
        ge, gm = self.advance(pl, p, 1)
        ps.gain(ge, gm)
        if s.kind != EXTRACT:
            ps.E -= s.cost[0]
            ps.M -= s.cost[1]
            assert ps.E >= 0 and ps.M >= 0
        pl.cards[p].append(Placed(c, s))
        if s.kind == EXTRACT:
            ps.gain(*s.gain)
        elif s.kind == EXPLORE:
            if s.explore == "draw" and self.pdeck:
                ps.planets.append(self.pdeck.pop())
            elif s.explore == "reveal":
                self.reveal_planet(p)
        elif s.kind == EXTERM and s.ext_drain:
            self.ps[1 - p].lose(s.ext_drain)

    # ---------------- Automa turn ----------------
    def ai_draw(self):
        if not self.ai_deck:
            self.ai_deck, self.ai_disc = self.ai_disc, []
            self.rng.shuffle(self.ai_deck)
        c = self.ai_deck.pop()
        self.turn_drawn.append(c)
        return c

    def bot_turn(self):
        self.temp_force_all = 0
        self.turn_drawn = []
        try:
            self._bot_turn()
        finally:
            self.temp_force_all = 0
            for pl in self.table:
                pl.bot_temp = 0
            self.ai_disc.extend(self.turn_drawn)
            self.turn_drawn = []

    def _bot_turn(self):
        cfg = self.cfg
        bot = self.ps[1]
        self.turn_index[1] += 1
        # Phase 1
        n_inc = sum(1 for pl in self.table for pc in pl.cards[1] if pc.side.kind == EXTRACT) + len(bot.area)
        for _ in range(n_inc):
            if bot.E <= bot.M:
                bot.gain(1, 0)
            else:
                bot.gain(0, 1)
        self.check_achievements(1, True)
        if self.winner is not None:
            return
        # Phase 2
        n = 1
        if cfg.difficulty == "veterano" and self.turn_index[1] % 2 == 0:
            n = 2
        if cfg.difficulty == "impossivel":
            n = 2
        ev = cfg.t(f"extra_every_{cfg.difficulty}", 0)
        if ev and self.turn_index[1] % ev == 0:
            n = max(n, 2)
        if cfg.difficulty == "iniciante" and cfg.t("easy_skip_every", 0) and \
                self.turn_index[1] % cfg.t("easy_skip_every", 0) == 0:
            n = 0
        used = set()
        for _ in range(n):
            if not self.table:
                self.reveal_planet(1)
            card = self.ai_draw()
            tgt = self.bot_card(card, used)
            if tgt is not None:
                used.add(id(tgt))
            self.check_achievements(1, True)
            self.check_achievements(0, False)
            if self.winner is not None:
                return
        # Phase 3
        for pl in [x for x in self.table if x.met(self.T)]:
            self.resolve_conflict(pl)
            self.check_achievements(1, True)
            self.check_achievements(0, False)
            if self.winner is not None:
                return
        if not self.table:
            self.reveal_planet(1)
        self.check_achievements(1, True)

    # priority helpers return a sort key (lower is better); ties -> leftmost (stable sort)
    def prio_key(self, rule):
        T = self.T
        if rule == "human_most_adv":
            return lambda pl: -pl.pos[0]
        if rule == "fewest_bot_cards":
            return lambda pl: len(pl.cards[1])
        if rule == "fewest_markers":
            return lambda pl: (pl.pos[0] > 0) + (pl.pos[1] > 0)
        if rule == "both_markers":
            return lambda pl: 0 if (pl.pos[0] > 0 and pl.pos[1] > 0) else 1
        if rule == "bot_expand":
            return lambda pl: 0 if pl.bot_expanded else 1
        if rule == "closest_conflict":
            return lambda pl: (pl.gap(T) if pl.pos[0] > 0 else T + 5 - pl.pos[1])
        if rule == "no_bot_marker":
            return lambda pl: 0 if pl.pos[1] == 0 else 1
        if rule == "most_res":
            return lambda pl: -pl.total_res()
        if rule == "kairos":
            return lambda pl: ((pl.pos[0] > 0) + (pl.pos[1] > 0), len(pl.cards[0]) + len(pl.cards[1]))
        if rule == "lyra":
            return lambda pl: 0 if not pl.bot_expanded else 1
        raise ValueError(rule)

    CARD_PRIO = {1: "human_most_adv", 2: "fewest_bot_cards", 3: "fewest_markers", 4: "both_markers",
                 5: "bot_expand", 6: "closest_conflict", 7: "no_bot_marker", 8: "most_res"}
    CMD_PRIO = {"belico": "closest_conflict", "cartografo": "kairos", "engenheira": "lyra", "magnata": "most_res"}

    def choose_target(self, card, used):
        cands = [pl for pl in self.table if not pl.met(self.T)] or list(self.table)
        if not cands:
            return None
        fresh = [pl for pl in cands if id(pl) not in used]
        if fresh:
            cands = fresh
        ck = self.prio_key(self.CARD_PRIO[card])
        cmd = self.CMD_PRIO.get(self.cfg.commander)
        if self.cfg.commander == "belico":
            cmd = self.cfg.t("vex_prio", cmd)
        if cmd and self.cfg.cmd_priority == "override":
            kk = self.prio_key(cmd)
            key = lambda pl: (kk(pl), ck(pl))
        elif cmd:
            kk = self.prio_key(cmd)
            key = lambda pl: (ck(pl), kk(pl))
        else:
            key = ck
        return sorted(cands, key=key)[0]

    def ritmo_force(self):
        d = self.cfg.difficulty
        return self.cfg.t(f"ccf_{d}", self.cfg.t("ccf", 0))

    def bot_card(self, card, used):
        """Resolve one AI card. Returns target planet."""
        cfg = self.cfg
        bot = self.ps[1]
        hum = self.ps[0]
        pl = self.choose_target(card, used)
        acts = self.card_actions(card)
        main, alt = acts
        action = self.convert(main, pl)
        behind = pl is not None and len(pl.cards[0]) >= len(pl.cards[1]) + cfg.t("cc_margin", 1)
        rb = cfg.t("rb_force", 0) if self.ps[0].points > self.ps[1].points else 0
        ok = self.try_action(action, pl, card)
        if ok and pl is not None and pl in self.table:
            pl.bot_persist += cfg.t(f"pf_c{card}", 0) + (self.ritmo_force() if behind else 0) + rb
        if not ok:
            if cfg.commander == "magnata":
                ok = self.try_action(("extract", (2, 2)), pl, card, magnus=True)
                if ok and pl is not None and pl in self.table:
                    pl.bot_persist += cfg.t(f"pfalt_c{card}", 0) + (self.ritmo_force() if behind else 0) + rb
            elif alt is not None:
                ok = self.try_action(self.convert(alt, pl), pl, card, is_alt=True)
                if ok and pl is not None and pl in self.table:
                    pl.bot_persist += cfg.t(f"pfalt_c{card}", 0) + (self.ritmo_force() if behind else 0) + rb
        # pressure
        self.pressure(card)
        return pl

    def card_actions(self, card):
        t = self.cfg.t
        if card == 1:
            return ("expand_area", {"full_force": t("c1_full_force", 2)}), ("exterm", {"force": t("c1_alt_force", 1)})
        if card == 2:
            return ("extract", t("c2_gain", (1, 1))), ("expand_area", {})
        if card == 3:
            return ("explore", {"res_n": t("c3_res_n", 1)}), ("extract", t("c3_alt_gain", (2, 0)))
        if card == 4:
            return ("exterm", {"persist": t("c4_force", 2)}), None
        if card == 5:
            return ("expand_area", {"full_adv": 1}), ("explore", {})
        if card == 6:
            return ("exterm", {"first_adv": t("c6_first_adv", 2)}), ("extract", t("c6_alt_gain", (1, 2)))
        if card == 7:
            return ("explore", {"adv": 1}), ("expand_area", {})
        if card == 8:
            return ("extract", "low2high1"), ("exterm", {"if_conflict": t("c8_alt_force", 2)})
        raise ValueError

    def convert(self, action, pl):
        cfg = self.cfg
        bot = self.ps[1]
        kind = action[0]
        if cfg.commander == "belico":
            if kind == "extract" and bot.E + bot.M >= cfg.t("vex_conv_threshold", 4):
                return ("exterm", {"vex": True})
            if kind == "exterm":
                d = dict(action[1])
                d["vex"] = True
                return ("exterm", d)
        if cfg.commander == "cartografo" and cfg.t("kairos_conv", 1) and kind == "exterm" and pl is not None and \
                pl.pos[0] == 0 and pl.pos[1] == 0 and not pl.cards[0] and not pl.cards[1]:
            return ("explore", {})
        if cfg.commander == "engenheira" and kind == "extract" and len(bot.area) < cfg.t("lyra_conv_below", 2):
            return ("expand_area", {})
        return action

    def place_bot_card(self, pl, kind, persist=0):
        c = self.pop_action()
        if c is None or pl is None:
            return
        pl.cards[1].append(Placed(c, c.sides[kind], persist_force=persist))

    def bot_advance(self, pl, steps):
        if pl is None:
            return
        self.advance(pl, 1, steps, collect=False)

    def try_action(self, action, pl, card, is_alt=False, magnus=False):
        cfg = self.cfg
        bot = self.ps[1]
        kind, arg = action
        always = cfg.advance_mode == "always"
        # extra advance printed on the AI card (main / alternative action)
        app_alt_bonus = cfg.t(f"advalt_c{card}" if (is_alt or magnus) else f"adv_c{card}", 0) if card else 0
        # catch-up printed on the AI card: "if the Player is ahead of the Automa on this planet, advance +N"
        if card and pl is not None and pl.pos[0] > pl.pos[1]:
            app_alt_bonus += cfg.t(f"cu_c{card}", 0)
        # "if the Player has more cards than the Automa on this planet, advance +N"
        if card and pl is not None and len(pl.cards[0]) >= len(pl.cards[1]) + cfg.t("cc_margin", 1):
            app_alt_bonus += cfg.t(f"cc_c{card}", 0)
        # "if the Player has more objective points than the Automa, advance +N"
        if card and pl is not None and self.ps[0].points > self.ps[1].points:
            app_alt_bonus += cfg.t("rb_adv", 0)
        # "if the Automa already has more cards than the Player on this planet, advance N less"
        if card and pl is not None and len(pl.cards[1]) >= len(pl.cards[0]) + cfg.t("ahead_margin", 99):
            app_alt_bonus -= cfg.t("ahead_slow", 0)
        if kind == "extract":
            if pl is None and not always:
                pass
            if arg == "low2high1":
                if bot.E <= bot.M:
                    bot.gain(2, 1)
                else:
                    bot.gain(1, 2)
            else:
                bot.gain(*arg)
            if cfg.commander == "magnata":
                extra = cfg.t("magnus_extra", 1)
                if bot.E <= bot.M:
                    bot.gain(extra, 0)
                else:
                    bot.gain(0, extra)
            explicit_adv = card in (2,) and not is_alt or (card == 3 and is_alt)
            if pl is not None:
                self.place_bot_card(pl, EXTRACT)
                if always or explicit_adv:
                    self.bot_advance(pl, 1 + app_alt_bonus)
            return True
        if kind == "expand_area":
            lim = 4 if cfg.commander == "engenheira" else 3
            if len(bot.area) >= lim:
                if arg.get("full_force"):
                    if pl is not None:
                        pl.bot_temp += arg["full_force"]
                elif arg.get("full_adv"):
                    self.bot_advance(pl, 1 + app_alt_bonus)
                    return True
                elif cfg.commander == "engenheira":
                    if pl is not None:
                        pl.bot_temp += cfg.t("lyra_full_force", 2)
                    else:
                        self.temp_force_all += cfg.t("lyra_full_force", 2)
                else:
                    return False
            else:
                c = self.pop_action()
                if c is not None:
                    bot.area.append(c.sides[EXPAND])
                    self.side_owner[id(c.sides[EXPAND])] = c
            if pl is not None:
                pl.bot_expanded = True
            if always and pl is not None:
                self.bot_advance(pl, 1 + app_alt_bonus)
            return True
        if kind == "explore":
            if not self.pdeck:
                return False
            was3 = len(self.table) >= 3
            if len(self.table) < 3:
                self.reveal_planet(1)
            else:
                for _ in range(arg.get("res_n", 1)):
                    if self.pdeck:
                        bot.planets.append(self.pdeck.pop())
            if cfg.commander == "cartografo" and cfg.kairos_extra and was3 and self.pdeck:
                bot.planets.append(self.pdeck.pop())
            if pl is not None and pl in self.table:
                self.place_bot_card(pl, EXPLORE)
                if cfg.commander == "cartografo":
                    app_alt_bonus += cfg.t("kairos_explore_adv", 0)
                if always or arg.get("adv"):
                    self.bot_advance(pl, 1 + app_alt_bonus)
            return True
        if kind == "exterm":
            if pl is None or pl.met(self.T):
                return False
            steps = 1
            if arg.get("first_adv") and pl.pos[1] == 0:
                steps = arg["first_adv"]
            if arg.get("vex"):
                steps += cfg.t("vex_adv", 1)
                pl.bot_temp += cfg.t("vex_temp", 1)
            if arg.get("force"):
                pl.bot_temp += arg["force"]
            persist = arg.get("persist", 0)
            self.place_bot_card(pl, EXTERM, persist)
            self.bot_advance(pl, steps + app_alt_bonus)
            if arg.get("if_conflict") and pl.met(self.T):
                pl.bot_temp += arg["if_conflict"]
            return True
        raise ValueError(kind)

    def pressure(self, card):
        cfg = self.cfg
        bot = self.ps[1]
        hum = self.ps[0]
        t = cfg.t
        if card == 1:
            if any(pl.pos[0] > 0 and pl.pos[1] > 0 and pl.gap(self.T) == 1 for pl in self.table):
                hum.lose(t("p1_loss", 1))
        elif card == 2:
            if bot.E + bot.M < 2:
                bot.gain(1, 1)
        elif card == 3:
            if len(self.pdeck) < 5 and len(self.table) < 3:
                self.reveal_planet(1)
        elif card == 4:
            n = t("p4_loss", 2)
            if hum.hand and hum.E + hum.M < 6:
                c = min(hum.hand, key=lambda c: max(s.force for s in c.sides.values()))
                hum.hand.remove(c)
                self.adisc.append(c)
            else:
                hum.lose(n)
        elif card == 5:
            self.temp_force_all += t("p5_force", 1)
        elif card == 6:
            if hum.M >= 3:
                hum.M -= t("p6_loss", 1)
        elif card == 7:
            if not bot.planets and len(self.table) == 3 and self.pdeck:
                bot.planets.append(self.pdeck.pop())
        elif card == 8:
            if len(hum.hand) + len(hum.planets) > 4:
                if hum.hand:
                    c = min(hum.hand, key=lambda c: max(s.force for s in c.sides.values()))
                    hum.hand.remove(c)
                    self.adisc.append(c)
                else:
                    c = min(hum.planets, key=lambda c: c.force)
                    hum.planets.remove(c)
                    self.pdisc.append(c)

    # ---------------- main loop ----------------
    def play(self):
        cur = self.rng.randrange(2)
        while self.winner is None and self.half_turns < self.cfg.max_turns:
            if not self.table:
                self.reveal_planet(None)
            if self.mode == "solo" and cur == 1:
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
    g = Game(cfg, random.Random(seed), mode).play()
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points)


def summarize(results):
    n = len(results)
    from collections import Counter
    w = Counter(r[0] for r in results)
    paths = Counter((r[0], r[1]) for r in results if r[0] is not None)
    turns = sum(r[2] for r in results) / n
    conf = sum(r[3] for r in results) / n
    loser_pts = [r[5] if r[0] == 0 else r[4] for r in results if r[0] is not None]
    return {
        "n": n,
        "human_win": w[0] / n,
        "bot_win": w[1] / n,
        "draw": w[None] / n,
        "avg_rounds": turns / 2,
        "avg_conflicts": conf,
        "loser_pts": sum(loser_pts) / max(1, len(loser_pts)),
        "paths_h": {k[1]: v / n for k, v in paths.items() if k[0] == 0},
        "paths_b": {k[1]: v / n for k, v in paths.items() if k[0] == 1},
    }


def simulate(cfg, n=4000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=200) if pool else list(map(run_one, jobs))
    return summarize(res)
