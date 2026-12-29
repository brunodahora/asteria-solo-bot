"""Real-card mode for the Asteria simulator.

Replaces the random card pool of asteria_sim.py with the 38 Action cards and 14 Planet cards
transcribed in cards_real.json, and implements every edge text (see FX tables below).
Existing files are not modified: this module subclasses asteria_sim.Game (duel) and
m3v2.GameM3v2 (solo Automa, "Ação Espelho") through RealMixin.

Rule readings that the manual leaves open are knobs in Config.tune (prefix "r_"):
  r_meet        "same"     markers meet when they would share a space (pos0 + pos1 >= T + 1)
                "adjacent" markers meet when they are side by side (pos0 + pos1 >= T)
  r_preshuffle  1          reshuffle the Planet discard when the Planet deck runs out
  r_rot_default "own"      un-qualified [ADVRET]/[GIRE:X] rotates your own free card ("any" = either side)
  r_buyadv_once 1          card 31 Expandir ("Pague 2 M ... avançar 1") usable once per turn
  r_cards       "../src/assets/asteria_cards.json"  card data file in sim/ (e.g. "cards_real_v2.json")
AI knobs (heuristic weights, chosen by duel ablation): r_ai_fw 0.25, r_ai_tech 0.3, r_ai_expfx 1.0,
  r_ai_cost "marginal"; suffix _p1 overrides for player 1 (head-to-head tests).
Everything else is documented next to the code that implements it.
"""
from __future__ import annotations

import json
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import asteria_sim as A  # noqa: E402
import m3v2  # noqa: E402
from asteria_sim import EXTRACT, EXPAND, EXPLORE, EXTERM, TYPES, Placed, PlayerState  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
KEY = {EXTRACT: "extrair", EXPAND: "expandir", EXPLORE: "explorar", EXTERM: "exterminar"}

# ---------------------------------------------------------------------------------------------
# Edge text -> effect code. Every printed text must be listed (parse fails loudly otherwise).
# ---------------------------------------------------------------------------------------------
FX_EXPAND = {
    "[EXPANDIR] custa [E] a menos": ("disc", EXPAND, "E"),
    "[EXPANDIR] custa [M] a menos": ("disc", EXPAND, "M"),
    "[EXPLORAR] custa [M] a menos": ("disc", EXPLORE, "M"),
    "[EXPLORAR] custa [E] a menos": ("disc", EXPLORE, "E"),
    "[EXTERMINAR] custa [M] a menos": ("disc", EXTERM, "M"),
    "No começo do seu turno: [M]": ("income", (0, 1)),
    "+2 [SHIP]": ("cf_plus", 2),
    "Se possuir menos [SHIP]: +2 [SHIP]": ("cf_less", 2),
    "Sempre que [EXPLORAR]: 2 [ACTIONCARD] e devolva uma": ("on_explore_draw",),
    "Uma vez por turno: [M] [TROCAR] [E]": ("trade",),
    "Uma vez por turno: [ADVRET] pagando novamente seu custo": ("paid_rotate",),
    "Descarte esta carta: Jogue até uma carta a mais em cada planeta": ("disc_extra_all",),
    "Uma vez por turno, destrua uma carta sua para jogar uma carta a mais naquele planeta": ("destroy_extra",),
    "Sempre que vencer um conflito: Ganhe 2 recursos do oponente": ("win_steal2",),
    "Sempre que [REVEALPLANET]: -[M][E] e [PLANETCARD][ADV]": ("on_reveal_buy",),
    "1x por turno pague [M][E] para seu oponente: [PLANETCARD][ADV]": ("buy_planet",),
    "Pague 2 [M] ao seu oponente para avançar 1 espaço em qualquer planeta": ("buy_advance",),
    "Descarte essa carta: [ADVRET]": ("disc_rotate",),
    "Para realizar [PLANETCARD][ADV], seu oponente deve pagar a você [E]": ("tax", "E"),
    "Para realizar [PLANETCARD][ADV], seu oponente deve pagar a você [M]": ("tax", "M"),
    "No começo do seu turno: descarte uma carta para ganhar [M][E]": ("start_discard_gain",),
    "Sempre que [ADVRET]: [M][E]": ("on_rot", (1, 1)),
    "Sempre que [ADVRET]: 2 [E]": ("on_rot", (2, 0)),
    "Sempre que [ADVRET]: [E]": ("on_rot", (1, 0)),
}
FX_EXPLORE = {
    "[PLANETCARD][ADV]": ("planet", 1),
    "[REVEALPLANET]": ("reveal",),
    "2 [ACTIONCARD]": ("draw", 2),
    "[GIRE:EXPLORAR]": ("gire", EXPLORE, True, "default"),
    "[GIRE:EXPANDIR]": ("gire", EXPAND, True, "default"),
    "Jogue até uma carta a mais neste planeta": ("extra_here", 1),
    "Troque esta carta por 1 carta do oponente": ("swap",),
    "Para cada carta de [EXPANDIR] neste planeta, ganhe [M][E]": ("per_expand_res",),
    "Para cada [EXPANDIR] neste planeta, ganhe [M][E]": ("per_expand_res",),
    "Pague +2 [M] ao seu adversário: [ADVRET]": ("pay_rotate", (0, 2)),
    "Pague 2 [E] ao seu adversário: [ADVRET]": ("pay_rotate", (2, 0)),
    "Descarte um planeta para jogar outra carta de ação": ("planet_extra",),
    "Para cada [EXPANDIR] nesse planeta, ganhe [PLANETCARD][ADV]": ("per_expand_planet",),
    "3 [PLANETCARD][ADV] e devolva 2": ("planet3keep1",),
    "[M][E]": ("res", (1, 1)),
    "Ganhe [PLANETCARD][ADV] para cada [EXTERMINAR] que possuir": ("planet_per_exterm",),
}
FX_EXTERM = {
    "": None,
    "[GIRE:EXTRAIR] sua ou de seu oponente": ("gire", EXTRACT, True, "both"),
    "Se vencer: Destrua 1 [EXPANDIR] qualquer": ("win_destroy_expand",),
    "+1 [SHIP] por carta neste planeta": ("cf_per_card",),
    "Se perder: 2 [PLANETCARD][ADV]": ("lose_planet", 2),
    "Você e seu oponente podem [ADVRET]: não resolva seus efeitos": ("both_rotate",),
    "Destrua uma carta sua e avance 1 espaço em qualquer planeta": ("destroy_advance",),
    "Se perder: +[M][E] e oponente -[M][E]": ("lose_swing",),
    "Se vencer: [PLANETCARD][ADV]": ("win_planet", 1),
    "Pegue uma carta de ação aleatória da mão do oponente. Então ele [ACTIONCARD]": ("steal_card",),
    "Pegue uma carta de ação aleatória do oponente. Então ele [ACTIONCARD]": ("steal_card",),  # v2 wording
    "Se possuir menos [SHIP]: Oponente destrói uma carta": ("less_opp_destroy",),
    "Se possuir mais [SHIP]: avance 1 em qualquer planeta": ("more_advance",),
    "Se vencer: [REVEALPLANET]": ("win_reveal",),
    "Se vencer: avance 1 espaço em qualquer planeta": ("win_advance",),
    "O oponente deve recuar 1 espaço em qualquer planeta": ("opp_retreat",),
    "Ganhe +1 [SHIP] por espaço avançado": ("cf_per_space",),
    "Cada carta [EXTERMINAR]: -1 [SHIP]": ("cf_opp_exterm_minus",),
    "Destrua uma carta sua e [ADVRET] de seu adversário. Não resolva seus efeitos": ("destroy_rotate_opp",),
    "Cada [EXTRAIR] gera apenas 1 recurso": ("cap_extract",),
    "Oponente [ADVRET]. Não resolva seus efeitos": ("rotate_opp",),
    "Seu oponente deve destruir 1 [EXPANDIR]": ("opp_destroy_expand",),
    "Descarte uma carta da sua mão para ganhar [M][E]": ("discard_gain",),
    "Ganhe 1+ [SHIP] para cada carta de seu oponente": ("cf_per_opp_card",),
    "Se perder: [M][E]": ("lose_res", (1, 1)),
    "Durante este turno, jogue até 2 cartas a mais neste planeta": ("extra_here", 2),
    "+2 [SHIP] para cada [EXPLORAR]": ("cf_per_own_explore", 2),
    "Cada carta [EXTERMINAR]: +1 [SHIP]": ("cf_opp_exterm_plus",),
    "[GIRE:EXTERMINAR]: não resolva seus efeitos": ("gire", EXTERM, False, "default"),
    "[GIRE:EXPLORAR]": ("gire", EXPLORE, True, "default"),
    "+2 [SHIP] para cada [EXTRAIR] que possuir": ("cf_per_own_extract", 2),
}
FX_TABLE = {EXPAND: FX_EXPAND, EXPLORE: FX_EXPLORE, EXTERM: FX_EXTERM}
CF_CODES = {"cf_plus", "cf_less", "cf_per_card", "cf_per_space", "cf_opp_exterm_minus", "cf_per_opp_card",
            "cf_per_own_explore", "cf_opp_exterm_plus", "cf_per_own_extract"}
WIN_CODES = {"win_destroy_expand", "win_planet", "win_reveal", "win_advance"}
LOSE_CODES = {"lose_planet", "lose_swing", "lose_res"}


def _res(text):
    return (text.count("[E]"), text.count("[M]"))


class RSide:
    """One edge of a real Action card. Attribute names stay compatible with asteria_sim.Side."""
    __slots__ = ("kind", "force", "cost", "gain", "fx", "text", "card", "income", "exp_force")

    def __init__(self, kind, force, cost, text):
        self.kind, self.force, self.text = kind, force, text
        self.cost = (0, 0) if kind == EXTRACT else cost
        self.gain = _res(text) if kind == EXTRACT else (0, 0)
        self.fx = None if kind == EXTRACT else FX_TABLE[kind][text]
        self.income = self.fx[1] if self.fx and self.fx[0] == "income" else (0, 0)
        self.exp_force = 0
        self.card = None

    def code(self):
        return self.fx[0] if self.fx else None


class RCard:
    __slots__ = ("cid", "sides", "cost")

    def __init__(self, d):
        self.cid = d["number"]
        self.cost = (d["cost_energy"], d["cost_mineral"])
        self.sides = {}
        for k in TYPES:
            e = d[KEY[k]]
            s = RSide(k, e["force"], self.cost, e["text"])
            s.card = self
            self.sides[k] = s


class RPlanetCard(A.PlanetCard):
    def __init__(self, pid, force, res):
        super().__init__(pid, force, res)
        self.T = len(res)

    def half_yield(self, track=None):
        return A.PlanetCard.half_yield(self, self.T)


class RPlanet(A.Planet):
    """Planet with its own track length; the `track` arguments of the base API are ignored."""
    meet_adjacent = False

    def __init__(self, card, flip):
        super().__init__(card, flip)
        self.T = card.T

    def res_for(self, p, k, track=None):
        T = self.T
        if k < 1 or k > T:
            return (0, 0)
        return self.res0[k - 1] if p == 0 else self.res0[T - k]

    def gap(self, track=None):
        return self.T + (0 if self.meet_adjacent else 1) - self.pos[0] - self.pos[1]

    def met(self, track=None):
        return self.pos[0] > 0 and self.pos[1] > 0 and self.gap() <= 0


_DATA = {}


def load_data(name="../src/assets/asteria_cards.json"):
    """Card data file in sim/ (Config.tune "r_cards", default ../src/assets/asteria_cards.json)."""
    if name not in _DATA:
        with open(os.path.join(HERE, name)) as f:
            _DATA[name] = json.load(f)
    return _DATA[name]


def real_action_deck(rng, name="../src/assets/asteria_cards.json"):
    deck = [RCard(d) for d in load_data(name)["action_cards"]]
    rng.shuffle(deck)
    return deck


def real_planet_deck(rng, name="../src/assets/asteria_cards.json"):
    deck = []
    for i, d in enumerate(load_data(name)["planet_cards"]):
        res = [(0, 0) if s == "empty" else _res(s) for s in d["segments_left_to_right"]]
        deck.append(RPlanetCard(i + 1, d["force"], res))
    rng.shuffle(deck)
    return deck


PLANET_FORCE_MEAN = 2.0  # 4x1 + 6x2 + 4x3 over 14 planets


# ---------------------------------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------------------------------
class RealMixin:
    def __init__(self, cfg, rng, mode):
        super().__init__(cfg, rng, mode)
        t = cfg.t
        RPlanet.meet_adjacent = t("r_meet", "same") == "adjacent"
        self.T = 9
        name = t("r_cards", "../src/assets/asteria_cards.json")
        self.adeck, self.adisc = real_action_deck(rng, name), []
        self.pdeck, self.pdisc = real_planet_deck(rng, name), []
        self.table = []
        self._real_ready = True
        self.ps = [PlayerState(), PlayerState()]
        self.side_owner = {}
        self.used_once = set()
        self.allow, self.used, self.extra_all = {}, {}, 0
        self.first = None
        self.stats = {"rot": 0, "fx": 0}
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

    # ------------------------------------------------------------------ basics
    def is_bot(self, p):
        return self.mode == "solo" and p == 1

    def ensure_pdeck(self):
        if not self.pdeck and self.pdisc and self.cfg.t("r_preshuffle", 1):
            self.pdeck, self.pdisc = self.pdisc, []
            self.rng.shuffle(self.pdeck)

    def reveal_planet(self, chooser):
        if not getattr(self, "_real_ready", False):  # base __init__ runs before the real decks exist
            return A.Game.reveal_planet(self, chooser)
        if len(self.table) >= 3:
            return None
        self.ensure_pdeck()
        if not self.pdeck:
            return None
        card = self.pdeck.pop()
        if chooser is None or self.is_bot(chooser):
            flip = self.rng.random() < 0.5
        else:
            a, b = RPlanet(card, False), RPlanet(card, True)
            va = sum(sum(a.res_for(chooser, k)) for k in (1, 2, 3))
            vb = sum(sum(b.res_for(chooser, k)) for k in (1, 2, 3))
            flip = vb > va
        pl = RPlanet(card, flip)
        self.table.append(pl)
        return pl

    def rv(self, p, cur, add):
        econ_done = "econ" in self.ps[p].achieved
        v = 0.0
        for k in range(max(0, add)):
            x = cur + k
            v += 0 if x >= 12 else (0.15 if (x >= 8 or econ_done) else 0.35)
        return v

    def pcv(self, p):
        """Value of one more Planet card in hand."""
        ps = self.ps[p]
        v = 0.9
        if len(ps.planets) < 2 and "explore" not in ps.achieved:
            v += 1.2
        return v

    def card_value(self, c):
        return 0.4 + 0.12 * max(s.force for s in c.sides.values())

    def contest_w(self, pl):
        if pl not in self.table:
            return 0.0
        if pl.met():
            return 1.3
        if pl.pos[0] > 0 and pl.pos[1] > 0:
            return 1.0 if pl.gap() <= 3 else 0.6
        return 0.3

    # active persistent effects for player p (Expandir edges on planets and in area; bots ignore text)
    def active(self, p, code, pl=None):
        if self.is_bot(p):
            return []
        out = []
        for x in self.table:
            for pc in x.cards[p]:
                s = pc.side
                if s.kind == EXPAND and s.fx and s.fx[0] == code and (pl is None or x is pl):
                    out.append(s)
        for s in self.ps[p].area:
            if getattr(s, "fx", None) and s.fx[0] == code:
                out.append(s)
        return out

    def gain_choice(self, p, n):
        """Gain n resources of the player's choice (one at a time, lowest first)."""
        ps = self.ps[p]
        for _ in range(n):
            ps.gain(1, 0) if ps.E <= ps.M else ps.gain(0, 1)

    def lose_res(self, p, e, m):
        ps = self.ps[p]
        ps.E = max(0, ps.E - e)
        ps.M = max(0, ps.M - m)

    def transfer(self, frm, to, e, m):
        ps = self.ps[frm]
        e, m = min(e, ps.E), min(m, ps.M)
        ps.E -= e
        ps.M -= m
        self.ps[to].gain(e, m)

    # ------------------------------------------------------------------ forces
    def forces(self, pl, add=None):
        cards = [list(pl.cards[0]), list(pl.cards[1])]
        if add is not None:
            cards[add[0]].append(add[1])
        f = [0, 0]
        less = [0, 0]
        for p in (0, 1):
            for pc in cards[p]:
                f[p] += pc.side.force + pc.persist_force
            if self.is_bot(p):
                f[p] += self.bot_conflict_bonus(pl)
        for p in (0, 1):
            if self.is_bot(p):
                continue
            o = 1 - p
            for pc in cards[p]:
                s = pc.side
                if not s.fx or s.fx[0] not in CF_CODES or s.kind not in (EXPAND, EXTERM):
                    continue
                c = s.fx[0]
                if c == "cf_plus":
                    f[p] += s.fx[1]
                elif c == "cf_less":
                    less[p] += s.fx[1]
                elif c == "cf_per_card":
                    f[p] += len(cards[0]) + len(cards[1])
                elif c == "cf_per_space":
                    f[p] += pl.pos[p]
                elif c == "cf_per_opp_card":
                    f[p] += len(cards[o])
                elif c == "cf_per_own_explore":
                    f[p] += s.fx[1] * sum(1 for q in cards[p] if q.side.kind == EXPLORE)
                elif c == "cf_opp_exterm_plus":
                    f[p] += sum(1 for q in cards[o] if q.side.kind == EXTERM)
                elif c == "cf_opp_exterm_minus":
                    f[o] -= sum(1 for q in cards[o] if q.side.kind == EXTERM)
                elif c == "cf_per_own_extract":
                    n = sum(1 for q in cards[p] if q.side.kind == EXTRACT)
                    n += sum(1 for x in self.table if x is not pl for q in x.cards[p] if q.side.kind == EXTRACT)
                    f[p] += s.fx[1] * n
        for p in (0, 1):
            if less[p] and f[p] < f[1 - p]:
                f[p] += less[p]
        return f

    def bluff_est(self, o):
        if self.is_bot(o):
            return PLANET_FORCE_MEAN
        return PLANET_FORCE_MEAN + 0.4 if self.ps[o].planets else 0.0

    def pwin(self, margin):
        return 1 / (1 + pow(2.7, -0.9 * (margin + 0.5)))

    # ------------------------------------------------------------------ payment
    def discounted_cost(self, p, pl, c, kind):
        if kind == EXTRACT:
            return 0, 0
        ce, cm = c.cost
        for s in self.active(p, "disc"):
            if s.fx[1] != kind:
                continue
            on_this = any(pc.side is s for pc in pl.cards[p]) or s in self.ps[p].area
            if not on_this:
                continue
            if s.fx[2] == "E":
                ce = max(0, ce - 1)
            else:
                cm = max(0, cm - 1)
        return ce, cm

    def trades_left(self, p):
        return [s for s in self.active(p, "trade") if ("trade", id(s)) not in self.used_once]

    def pay_plan(self, p, ce, cm, E, M):
        """Plan to pay (ce, cm) from (E, M): trades of 1:1 between E and M (once per trade card),
        then one Planet card discarded from hand (free action). Returns dict or None."""
        ps = self.ps[p]
        tr = self.trades_left(p)

        def fit(E, M):
            dE, dM = max(0, ce - E), max(0, cm - M)
            if dE == 0 and dM == 0:
                return []
            if dE and dM:
                return None
            if dE and M - cm >= dE and dE <= len(tr):
                return [("M2E", tr[i]) for i in range(dE)]
            if dM and E - ce >= dM and dM <= len(tr):
                return [("E2M", tr[i]) for i in range(dM)]
            return None

        t = fit(E, M)
        if t is not None:
            return {"trades": t, "discard": None, "half": None, "cost": (ce, cm)}
        for pc in sorted(ps.planets, key=lambda c: c.force):
            for half in pc.half_yield():
                t = fit(min(12, E + half[0]), min(12, M + half[1]))
                if t is not None:
                    return {"trades": t, "discard": pc, "half": half, "cost": (ce, cm)}
        return None

    def execute_payment(self, p, plan):
        ps = self.ps[p]
        if plan["discard"] is not None:
            ps.planets.remove(plan["discard"])
            self.pdisc.append(plan["discard"])
            ps.gain(*plan["half"])
        for kind, s in plan["trades"]:
            self.used_once.add(("trade", id(s)))
            if kind == "M2E":
                ps.M -= 1
                ps.E += 1
            else:
                ps.E -= 1
                ps.M += 1
        ce, cm = plan["cost"]
        ps.E -= ce
        ps.M -= cm
        assert ps.E >= 0 and ps.M >= 0, (ps.E, ps.M, plan)

    # ------------------------------------------------------------------ planet cards
    def take_planet(self, p, n=1):
        ps = self.ps[p]
        o = 1 - p
        got = 0
        for _ in range(n):
            self.ensure_pdeck()
            if not self.pdeck:
                break
            if not self.is_bot(p):
                tax = self.active(o, "tax")
                te = sum(1 for s in tax if s.fx[1] == "E")
                tm = sum(1 for s in tax if s.fx[1] == "M")
                if ps.E < te or ps.M < tm:
                    break
                self.transfer(p, o, te, tm)
            ps.planets.append(self.pdeck.pop())
            got += 1
        return got

    def do_reveal(self, p):
        pl = self.reveal_planet(p)
        if pl is not None:
            for s in self.active(p, "on_reveal_buy"):
                ps = self.ps[p]
                if ps.E >= 1 and ps.M >= 1:
                    ps.E -= 1
                    ps.M -= 1
                    self.take_planet(p, 1)
        return pl

    # ------------------------------------------------------------------ cards in play
    def all_own(self, p):
        for x in self.table:
            for pc in x.cards[p]:
                yield x, pc

    def placed_value(self, p, pl, pc):
        s = pc.side
        v = 0.8 * s.force * self.contest_w(pl)
        if s.kind == EXTRACT:
            v += 0.5 * sum(s.gain)
        if s.kind == EXPAND:
            v += self.expand_fx_value(p, s) + (0.8 if "tech" not in self.ps[p].achieved else 0)
        return v

    def area_value(self, p, s):
        ps = self.ps[p]
        v = self.expand_fx_value(p, s) if getattr(s, "fx", None) else 0
        if "tech" not in ps.achieved and len(ps.area) <= 3:
            v += 1.3
        return v

    def destroy_placed(self, owner, pl, pc):
        if pc in pl.cards[owner]:
            pl.cards[owner].remove(pc)
            self.adisc.append(pc.card)

    def destroy_area(self, owner, s):
        if s in self.ps[owner].area:
            self.ps[owner].area.remove(s)
            card = getattr(s, "card", None) or self.side_owner.get(id(s))
            if card is not None:
                self.adisc.append(card)

    def destroy_own_cheapest(self, p, exclude=None, allow_area=True):
        cand = [(self.placed_value(p, x, pc), "pl", x, pc) for x, pc in self.all_own(p) if pc is not exclude]
        if allow_area:
            cand += [(self.area_value(p, s), "area", None, s) for s in self.ps[p].area]
        if not cand:
            return None
        v, where, x, obj = min(cand, key=lambda z: z[0])
        if where == "pl":
            self.destroy_placed(p, x, obj)
        else:
            self.destroy_area(p, obj)
        return v

    def cheapest_own_value(self, p):
        vals = [self.placed_value(p, x, pc) for x, pc in self.all_own(p)]
        vals += [self.area_value(p, s) for s in self.ps[p].area]
        return min(vals) if vals else None

    # ------------------------------------------------------------------ rotation
    def rot_value(self, actor, owner, pl, pc, k, resolve):
        old, new = pc.side, pc.card.sides[k]
        w = self.contest_w(pl)
        df = new.force - old.force
        v = 0.8 * df * w if owner == actor else -0.8 * df * w
        ps = self.ps[owner]
        if owner == actor:
            if old.kind == EXPAND:
                v -= self.expand_fx_value(owner, old) + (0.8 if "tech" not in ps.achieved else 0)
            if new.kind == EXPAND:
                v += self.expand_fx_value(owner, new)
                if "tech" not in ps.achieved:
                    v += 0.5 + (0.5 if not any(q.side.kind == EXPAND for q in pl.cards[owner]) else 0)
            if old.kind == EXTRACT:
                v -= 0.4 * sum(old.gain)
            if new.kind == EXTRACT:
                v += 0.4 * sum(new.gain) + (self.rv(owner, ps.E, new.gain[0]) + self.rv(owner, ps.M, new.gain[1]) if resolve else 0)
            if resolve and new.kind == EXPLORE:
                v += 0.6 * self.quick_explore_value(owner, new)
        else:
            if old.kind == EXPAND:
                v += 0.6 if "tech" not in ps.achieved else 0.2
            if new.kind == EXTRACT:
                v -= 0.3 * (1 if self.is_bot(owner) else sum(new.gain))
            if resolve and not self.is_bot(owner):
                v -= 0.4
        return v

    def rotation_options(self, actor, owners, kind=None, resolve=True):
        opts = []
        for pl in self.table:
            for owner in owners:
                if not pl.cards[owner]:
                    continue
                pc = pl.cards[owner][-1]
                for k in ([kind] if kind else TYPES):
                    if k == pc.side.kind:
                        continue
                    opts.append((self.rot_value(actor, owner, pl, pc, k, resolve), owner, pl, pc, k))
        opts.sort(key=lambda o: -o[0])
        return opts

    def owners_for(self, p, scope):
        if scope == "both" or (scope == "default" and self.cfg.t("r_rot_default", "own") == "any"):
            return [p, 1 - p]
        return [p]

    def do_rotate(self, actor, opt, resolve, generic, depth):
        _, owner, pl, pc, k = opt
        pc.side = pc.card.sides[k]
        self.stats["rot"] += 1
        if generic:
            for s in self.active(actor, "on_rot"):
                self.ps[actor].gain(*s.fx[1])
        if resolve and not self.is_bot(owner) and depth < 2:
            self.resolve_immediate(owner, pl, pc, depth + 1)

    def best_rotation(self, actor, owners, kind=None, resolve=True):
        o = self.rotation_options(actor, owners, kind, resolve)
        return o[0] if o else None

    # ------------------------------------------------------------------ advancing
    def adv_value(self, p, pl):
        if pl.met():
            return -9
        o = 1 - p
        e, m = pl.res_for(p, pl.pos[p] + 1)
        ps = self.ps[p]
        v = self.rv(p, ps.E, e) + self.rv(p, ps.M, m)
        if pl.pos[o] > 0 and pl.gap() - 1 <= 0:
            f = self.forces(pl)
            margin = f[p] + max((x.force for x in ps.planets), default=0) - (f[o] + self.bluff_est(o))
            v += self.mil_value(p) * (2 * self.pwin(margin) - 1)
        elif pl.pos[o] > 0:
            v += 0.2
        return v

    def best_advance(self, p):
        best = None
        for pl in self.table:
            v = self.adv_value(p, pl)
            if v > -9 and (best is None or v > best[0]):
                best = (v, pl)
        return best

    def do_advance(self, p, pl):
        ge, gm = self.advance(pl, p, 1)
        self.ps[p].gain(ge, gm)

    def mil_value(self, p):
        return 3.0 + (2.0 if self.ps[p].dominated == 2 else 0) + (1.5 if self.ps[1 - p].dominated == 2 else 0)

    def retreat(self, o):
        """Opponent o retreats 1 space on a planet of its choice (furthest from conflict)."""
        cands = [pl for pl in self.table if pl.pos[o] > 0]
        if not cands:
            return
        pl = max(cands, key=lambda x: (x.gap(), -x.pos[o]))
        pl.pos[o] -= 1
        if not pl.met():
            pl.pending_initiator = None

    # ------------------------------------------------------------------ effect values (AI)
    def expand_fx_value(self, p, s):
        if not s.fx:
            return 0.0
        c = s.fx[0]
        duel = self.mode == "duel"
        # values tuned by duel ablation (sim/diag_real.py): higher values made the AI lose more often
        return self.cfg.t("r_ai_expfx", 1.0) * {
            "disc": 0.15, "income": 0.5, "on_explore_draw": 0.2, "trade": 0.15, "paid_rotate": 0.25,
            "disc_extra_all": 0.4, "destroy_extra": 0.15, "win_steal2": 0.3, "on_reveal_buy": 0.15,
            "buy_planet": 0.25, "buy_advance": 0.25, "disc_rotate": 0.3, "tax": 0.15 if duel else 0.0,
            "start_discard_gain": 0.2, "on_rot": 0.1,
        }.get(c, 0.0)

    def quick_explore_value(self, p, s):
        if not s.fx:
            return 0.0
        c = s.fx[0]
        if c in ("planet", "planet3keep1"):
            return self.pcv(p)
        if c == "reveal":
            return 0.6 if len(self.table) < 3 else 0
        if c == "draw":
            return 1.0
        if c == "res":
            return 0.6
        return 0.3

    def immediate_value(self, p, pl, c, side, f_after):
        """Value of the immediate (and conflict-outcome) text of `side` played by p on pl."""
        if not side.fx:
            return 0.0
        fx = side.fx
        code = fx[0]
        ps = self.ps[p]
        o = 1 - p
        opp_bot = self.is_bot(o)
        w = self.contest_w(pl)
        hand_after = len(ps.hand) - 1
        if code == "planet":
            return fx[1] * self.pcv(p)
        if code == "reveal":
            return self.reveal_value(p)
        if code == "draw":
            return 0.55 * fx[1]
        if code == "gire":
            b = self.best_rotation(p, self.owners_for(p, fx[3]), fx[1], fx[2])
            return b[0] if b else 0.0
        if code == "extra_here":
            return 0.6 * min(fx[1], hand_after)
        if code == "swap":
            if not pl.cards[o]:
                return 0.0
            best = max(q.side.force for q in pl.cards[o])
            return 0.8 * 2 * (best - side.force) * w * 0.5
        if code == "per_expand_res":
            n = sum(1 for q in pl.cards[0] + pl.cards[1] if q.side.kind == EXPAND)
            return n * (self.rv(p, ps.E, 1) + self.rv(p, ps.M, 1))
        if code == "pay_rotate":
            e, m = fx[1]
            if ps.E - side.cost[0] < e or ps.M - side.cost[1] < m:
                return 0.0
            b = self.best_rotation(p, self.owners_for(p, "default"), None, True)
            return max(0.0, (b[0] if b else 0) - 0.3 * (e + m))
        if code == "planet_extra":
            if not ps.planets or hand_after < 1:
                return 0.0
            return max(0.0, 0.8 - (0.4 if len(ps.planets) > 2 else 1.0))
        if code == "per_expand_planet":
            n = sum(1 for q in pl.cards[0] + pl.cards[1] if q.side.kind == EXPAND)
            return n * self.pcv(p)
        if code == "planet3keep1":
            return self.pcv(p) + 0.3
        if code == "res":
            return self.rv(p, ps.E, fx[1][0]) + self.rv(p, ps.M, fx[1][1])
        if code == "planet_per_exterm":
            n = sum(1 for _, q in self.all_own(p) if q.side.kind == EXTERM)
            return n * self.pcv(p)
        # Exterminar immediate
        if code == "both_rotate":
            b = self.best_rotation(p, [p], None, False)
            v = max(0.0, b[0]) if b else 0.0
            if not opp_bot:
                b2 = self.best_rotation(o, [o], None, False)
                v -= 0.6 * max(0.0, b2[0]) if b2 else 0
            return v
        if code == "destroy_advance":
            ba = self.best_advance(p)
            cv = min(self.cheapest_own_value(p) or 0, 0.8 * side.force * w)
            return (ba[0] if ba else 0) - cv
        if code == "steal_card":
            return 0.9 if (not opp_bot and self.ps[o].hand) else 0.0
        if code == "less_opp_destroy":
            if f_after[p] < f_after[o] and pl.cards[o]:
                return 0.2 + 0.8 * max(0.5, min(q.side.force for q in pl.cards[o])) * w
            return 0.0
        if code == "more_advance":
            if f_after[p] > f_after[o]:
                ba = self.best_advance(p)
                return max(0.0, ba[0]) if ba else 0.0
            return 0.0
        if code == "opp_retreat":
            return 0.6 if any(x.pos[o] > 0 for x in self.table) else 0.0
        if code in ("destroy_rotate_opp", "rotate_opp"):
            b = self.best_rotation(p, [o], None, False)
            v = max(0.0, b[0]) if b else 0.0
            if code == "destroy_rotate_opp":
                v -= min(self.cheapest_own_value(p) or 0, 0.8 * side.force * w)
            return v
        if code == "opp_destroy_expand":
            n = len(self.ps[o].area) + sum(1 for _, q in self.all_own(o) if q.side.kind == EXPAND)
            if not n:
                return 0.0
            near = "tech" not in self.ps[o].achieved and len(self.ps[o].area) >= 2
            return 0.7 + (1.0 if near else 0)
        if code == "discard_gain":
            return (self.rv(p, ps.E, 1) + self.rv(p, ps.M, 1) - 0.45) if hand_after > 0 else 0.0
        if code == "cap_extract":
            return 0.0 if opp_bot else 0.25 * sum(1 for q in pl.cards[o] if q.side.kind == EXTRACT)
        if code in WIN_CODES or code in LOSE_CODES:
            val = {"win_destroy_expand": 1.0, "win_planet": self.pcv(p), "win_reveal": 0.4, "win_advance": 0.7,
                   "lose_planet": 2 * self.pcv(p), "lose_swing": 1.2, "lose_res": 0.6}[code]
            return 0.4 * val * min(1.0, w)
        return 0.0

    def reveal_value(self, p):
        ps = self.ps[p]
        sc = 0.0
        if len(self.table) < 3 and (self.pdeck or self.pdisc):
            sc += 1.0
            if "explore" not in ps.achieved and len(ps.planets) >= 2 and len(self.table) == 2:
                sc += 4.0
            if self.mode == "solo" and p == 0 and self.cfg.human_skill == "skilled":
                bot = self.ps[1]
                need = 4 if self.cfg.commander == "engenheira" else 3
                if "tech" not in bot.achieved and len(bot.area) >= need - 1 and all(x.cards[1] for x in self.table):
                    sc += 2.5
                if "explore" not in bot.achieved and len(self.table) == 2 and \
                        len(bot.planets) >= self.bot_reserve_target() - 1:
                    sc -= 2.5
        else:
            sc -= 0.3
        return sc

    # ------------------------------------------------------------------ evaluation of a play
    def eval_play(self, p, pl, c, kind):
        ps = self.ps[p]
        o = 1 - p
        side = c.sides[kind]
        met = pl.met()
        ge, gm = (0, 0) if met else pl.res_for(p, pl.pos[p] + 1)
        E, M = min(12, ps.E + ge), min(12, ps.M + gm)
        ce, cm = self.discounted_cost(p, pl, c, kind)
        plan = self.pay_plan(p, ce, cm, E, M)
        if plan is None:
            return None, None
        sc = self.rv(p, ps.E, ge) + self.rv(p, ps.M, gm)
        opp_pos = pl.pos[o]
        new_pos = pl.pos[p] + (0 if met else 1)
        gap_now = pl.gap()
        turns_left = 4 if opp_pos == 0 else max(0, min(4, (gap_now - 1) // 2 + 1))
        if kind == EXTRACT:
            g_e, g_m = side.gain
            if any(q.side.code() == "cap_extract" and q.side.kind == EXTERM for q in pl.cards[o]) and not self.is_bot(o):
                g_e, g_m = (1, 0) if ps.E <= ps.M else (0, 1)
            sc += self.rv(p, E, g_e) + self.rv(p, M, g_m) + 0.6 * turns_left * (
                self.rv(p, E + g_e, g_e) + self.rv(p, M + g_m, g_m))
            if min(ps.E, ps.M) < 3:
                sc += 0.2 * (g_e + g_m)
        elif kind == EXPAND:
            sc += self.expand_fx_value(p, side)
            if "tech" not in ps.achieved:
                n_on = sum(1 for x in self.table for q in x.cards[p] if q.side.kind == EXPAND)
                tk = self.cfg.t("r_ai_tech_p1", self.cfg.t("r_ai_tech", 0.3)) if p == 1 else self.cfg.t("r_ai_tech", 0.3)
                sc += tk * (1.2 if len(ps.area) + n_on < 5 else 0.3)
                if not any(q.side.kind == EXPAND for q in pl.cards[p]):
                    sc += tk * 0.6
            if side.code() == "income":
                sc += 0.0  # included in expand_fx_value
        pc_new = Placed(c, side)
        f_after = self.forces(pl, add=(p, pc_new))
        if kind in (EXPLORE, EXTERM):
            if kind == EXPLORE and self.active(p, "on_explore_draw"):
                sc += 0.5 * len(self.active(p, "on_explore_draw"))
            sc += self.immediate_value(p, pl, c, side, f_after)
            if kind == EXTERM and self.mode == "solo" and p == 0:
                pass
        sc -= self.cost_value(p, plan["cost"], E, M) + (1.2 if plan["discard"] is not None else 0) \
            + 0.15 * len(plan["trades"])
        # conflict considerations
        hand_bonus = max((x.force for x in ps.planets if x is not plan["discard"]), default=0)
        my_f = f_after[p]
        opp_f = f_after[o] + self.bluff_est(o)
        mil = self.mil_value(p)
        if met:
            f0 = self.forces(pl)
            before = self.pwin(f0[p] + hand_bonus - (f0[o] + self.bluff_est(o)))
            after = self.pwin(my_f + hand_bonus - opp_f)
            sc += mil * 2 * (after - before)
        else:
            new_gap = gap_now - 1
            if opp_pos > 0 and new_gap <= 0:
                sc += mil * (2 * self.pwin(my_f + hand_bonus - opp_f) - 1)
            else:
                fw = self.cfg.t("r_ai_fw_p1", self.cfg.t("r_ai_fw", 0.25)) if p == 1 else self.cfg.t("r_ai_fw", 0.25)
                sc += fw * (my_f - self.forces(pl)[p])
                if opp_pos > 0 and new_gap == 1:
                    pw = 1 / (1 + pow(2.7, -0.9 * (my_f + hand_bonus - (opp_f + 2.0))))
                    sc += 0.8 * mil * (pw - 0.5)
        if kind == EXTERM and opp_pos == 0 and pl.pos[p] < 1:
            sc -= 0.5
        return sc, plan

    def cost_value(self, p, cost, E, M):
        """Value of the resources spent. "flat" = 0.28 per unit (asteria_sim); "marginal" values each
        unit like rv() (cheap near the 12 cap, so a rich player keeps playing instead of stalling)."""
        ce, cm = cost
        k = self.cfg.t("r_ai_cost_p1", self.cfg.t("r_ai_cost", "marginal")) if p == 1 else self.cfg.t("r_ai_cost", "marginal")
        if k == "flat":
            return 0.28 * (ce + cm)
        v = 0.0
        for cur, n in ((E, ce), (M, cm)):
            for i in range(n):
                x = cur - 1 - i
                v += 0.12 if x >= 8 or "econ" in self.ps[p].achieved else 0.28
        return v

    def advance(self, pl, p, steps, collect=True):
        """Base advance, but a marker never moves past the last space of its planet."""
        ge = gm = 0
        for _ in range(steps):
            if pl.met() or pl.pos[p] >= pl.T:
                break
            pl.pos[p] += 1
            if collect:
                e, m = pl.res_for(p, pl.pos[p])
                ge += e
                gm += m
            if pl.met() and pl.pending_initiator is None:
                pl.pending_initiator = p
        return ge, gm

    # ------------------------------------------------------------------ performing a play
    def do_play(self, p, pl, c, kind, plan):
        ps = self.ps[p]
        ps.hand.remove(c)
        if not pl.met():
            self.do_advance(p, pl)
        self.execute_payment(p, plan)
        side = c.sides[kind]
        pc = Placed(c, side)
        pl.cards[p].append(pc)
        self.used[id(pl)] = self.used.get(id(pl), 0) + 1
        if hasattr(self, "cur_played") and pl not in self.cur_played:
            self.cur_played.append(pl)
        self.resolve_immediate(p, pl, pc, 0)
        if kind == EXPLORE:
            for _ in self.active(p, "on_explore_draw"):
                self.draw_keep(p, 2, 1)

    def draw_keep(self, p, n, keep_extra):
        """Draw n Action cards and return n - keep_extra of them (weakest) to the deck."""
        ps = self.ps[p]
        drawn = []
        for _ in range(n):
            c = self.pop_action()
            if c is not None:
                drawn.append(c)
        drawn.sort(key=lambda c: -self.card_value(c))
        ps.hand.extend(drawn[:keep_extra])
        for c in drawn[keep_extra:]:
            self.adeck.insert(self.rng.randrange(len(self.adeck) + 1), c)

    def resolve_immediate(self, p, pl, pc, depth):
        """Immediate effect of the active edge of pc (owned by p) on pl."""
        side = pc.side
        ps = self.ps[p]
        o = 1 - p
        if self.is_bot(p):
            return
        if side.kind == EXTRACT:
            g = side.gain
            if not self.is_bot(o) and any(q.side.kind == EXTERM and q.side.code() == "cap_extract" for q in pl.cards[o]):
                self.gain_choice(p, min(1, sum(g)))
            else:
                ps.gain(*g)
            return
        if not side.fx or side.kind == EXPAND:
            return
        fx = side.fx
        code = fx[0]
        self.stats["fx"] += 1
        if code == "planet":
            self.take_planet(p, fx[1])
        elif code == "reveal":
            self.do_reveal(p)
        elif code == "draw":
            for _ in range(fx[1]):
                self.draw_action(ps)
        elif code == "gire":
            b = self.best_rotation(p, self.owners_for(p, fx[3]), fx[1], fx[2])
            if b is not None:  # mandatory when a free card exists
                self.do_rotate(p, b, fx[2], False, depth)
        elif code == "extra_here":
            self.allow[id(pl)] = self.allow.get(id(pl), 0) + fx[1]
        elif code == "swap":
            if pl.cards[o]:
                q = max(pl.cards[o], key=lambda q: q.side.force)
                i, j = pl.cards[o].index(q), pl.cards[p].index(pc)
                pl.cards[o][i], pl.cards[p][j] = pc, q
        elif code == "per_expand_res":
            n = sum(1 for q in pl.cards[0] + pl.cards[1] if q.side.kind == EXPAND)
            ps.gain(n, n)
        elif code == "pay_rotate":
            e, m = fx[1]
            if ps.E >= e and ps.M >= m:
                b = self.best_rotation(p, self.owners_for(p, "default"), None, True)
                if b is not None and b[0] - 0.3 * (e + m) > 0:
                    self.transfer(p, o, e, m)
                    self.do_rotate(p, b, True, True, depth)
        elif code == "planet_extra":
            if ps.planets and ps.hand:
                best = self.best_play_on(p, pl)
                lowest = min(ps.planets, key=lambda x: x.force)
                loss = 0.4 if len(ps.planets) > 2 else 1.0
                if best is not None and best > loss + 0.3:
                    ps.planets.remove(lowest)
                    self.pdisc.append(lowest)
                    self.allow[id(pl)] = self.allow.get(id(pl), 0) + 1
        elif code == "per_expand_planet":
            n = sum(1 for q in pl.cards[0] + pl.cards[1] if q.side.kind == EXPAND)
            self.take_planet(p, n)
        elif code == "planet3keep1":
            self.ensure_pdeck()
            got = []
            for _ in range(3):
                self.ensure_pdeck()
                if self.pdeck:
                    got.append(self.pdeck.pop())
            if got:
                got.sort(key=lambda x: -x.force)
                if not self.is_bot(o):
                    tax = self.active(o, "tax")
                    te = sum(1 for s in tax if s.fx[1] == "E")
                    tm = sum(1 for s in tax if s.fx[1] == "M")
                    if ps.E >= te and ps.M >= tm:
                        self.transfer(p, o, te, tm)
                        ps.planets.append(got.pop(0))
                else:
                    ps.planets.append(got.pop(0))
                for x in got:
                    self.pdeck.insert(self.rng.randrange(len(self.pdeck) + 1), x)
        elif code == "res":
            ps.gain(*fx[1])
        elif code == "planet_per_exterm":
            n = sum(1 for _, q in self.all_own(p) if q.side.kind == EXTERM)
            self.take_planet(p, n)
        elif code == "both_rotate":
            b = self.best_rotation(p, [p], None, False)
            if b is not None and b[0] > 0:
                self.do_rotate(p, b, False, True, depth)
            if not self.is_bot(o):
                b = self.best_rotation(o, [o], None, False)
                if b is not None and b[0] > 0:
                    self.do_rotate(o, b, False, True, depth)
        elif code == "destroy_advance":
            self.destroy_own_cheapest(p)
            ba = self.best_advance(p)
            if ba is not None:
                self.do_advance(p, ba[1])
        elif code == "steal_card":
            oh = self.ps[o].hand
            if oh and not self.is_bot(o):
                ps.hand.append(oh.pop(self.rng.randrange(len(oh))))
                self.draw_action(self.ps[o])
        elif code == "less_opp_destroy":
            f = self.forces(pl)
            if f[p] < f[o] and pl.cards[o]:
                q = min(pl.cards[o], key=lambda q: (q.side.force, q.side.kind == EXPAND))
                self.destroy_placed(o, pl, q)
        elif code == "more_advance":
            f = self.forces(pl)
            if f[p] > f[o]:
                ba = self.best_advance(p)
                if ba is not None:
                    self.do_advance(p, ba[1])
        elif code == "opp_retreat":
            self.retreat(o)
        elif code in ("destroy_rotate_opp", "rotate_opp"):
            b = self.best_rotation(p, [o], None, False)
            if code == "destroy_rotate_opp":
                self.destroy_own_cheapest(p, exclude=None)
            if b is not None and b[3] in b[2].cards[o] and b[2].cards[o][-1] is b[3]:
                self.do_rotate(p, b, False, True, depth)
        elif code == "opp_destroy_expand":
            self.opp_destroys_expand(o)
        elif code == "discard_gain":
            if ps.hand:
                c = min(ps.hand, key=self.card_value)
                if self.rv(p, ps.E, 1) + self.rv(p, ps.M, 1) > self.card_value(c) - 0.1:
                    ps.hand.remove(c)
                    self.adisc.append(c)
                    ps.gain(1, 1)

    def opp_destroys_expand(self, o):
        """Player o destroys one of its own Expandir cards (its choice; Automa: newest in area)."""
        if self.is_bot(o):
            bot = self.ps[o]
            if bot.area:
                self.destroy_area(o, bot.area[-1])
                return
            cands = [(x, q) for x, q in self.all_own(o) if q.side.kind == EXPAND]
            if cands:
                x, q = min(cands, key=lambda z: z[1].side.force)
                self.destroy_placed(o, x, q)
            return
        cands = [(self.area_value(o, s), "area", None, s) for s in self.ps[o].area]
        cands += [(self.placed_value(o, x, q), "pl", x, q) for x, q in self.all_own(o) if q.side.kind == EXPAND]
        if not cands:
            return
        v, where, x, obj = min(cands, key=lambda z: z[0])
        if where == "area":
            self.destroy_area(o, obj)
        else:
            self.destroy_placed(o, x, obj)

    def destroy_any_expand(self, p):
        """`Se vencer: Destrua 1 Expandir qualquer`: p destroys the opponent's most harmful Expandir."""
        o = 1 - p
        oa = self.ps[o].area
        if oa and "tech" not in self.ps[o].achieved and len(oa) >= 2:
            self.destroy_area(o, max(oa, key=lambda s: self.area_value(o, s) if not self.is_bot(o) else 0))
            return
        cands = [(x, q) for x, q in self.all_own(o) if q.side.kind == EXPAND]
        if cands:
            x, q = max(cands, key=lambda z: z[1].side.force * self.contest_w(z[0]))
            self.destroy_placed(o, x, q)
        elif oa:
            self.destroy_area(o, oa[-1])

    def best_play_on(self, p, pl):
        best = None
        for c in self.ps[p].hand:
            for k in TYPES:
                sc, _ = self.eval_play(p, pl, c, k)
                if sc is not None and (best is None or sc > best):
                    best = sc
        return best

    # ------------------------------------------------------------------ special (non-play) options
    def special_options(self, p):
        ps = self.ps[p]
        o = 1 - p
        opts = []
        gift = 0.1 if self.mode == "duel" else 0.12
        # paid rotation (12, 23, 26)
        for s in self.active(p, "paid_rotate"):
            if ("paid_rotate", id(s)) in self.used_once:
                continue
            for opt in self.rotation_options(p, self.owners_for(p, "default"), None, True)[:3]:
                card = opt[3].card
                cost = (0, 0) if opt[4] == EXTRACT else card.cost
                if ps.E >= cost[0] and ps.M >= cost[1]:
                    v = opt[0] - 0.28 * sum(cost)
                    opts.append((v, "paid_rotate", (s, opt, cost)))
                    break
        # discard-to-rotate (32)
        for loc, s in self.expand_locations(p, "disc_rotate"):
            b = self.best_rotation(p, self.owners_for(p, "default"), None, True)
            if b is not None and b[3].side is not s:
                opts.append((b[0] - self.expand_loss(p, loc, s), "disc_rotate", (loc, s, b)))
        # discard for one extra card on every planet (13, 18, 19, 28)
        if ps.hand:
            exhausted = [pl for pl in self.table if self.used.get(id(pl), 0) >= self.cap_for(pl)]
            if exhausted:
                for loc, s in self.expand_locations(p, "disc_extra_all")[:1]:
                    vals = sorted((v for v in (self.best_play_on(p, pl) for pl in exhausted) if v is not None and v > 0.3),
                                  reverse=True)[:len(ps.hand)]
                    if vals:
                        opts.append((sum(vals) - 0.3 - self.expand_loss(p, loc, s), "disc_extra_all", (loc, s)))
        # destroy own card for one extra card on that planet (16)
        for s in self.active(p, "destroy_extra"):
            if ("destroy_extra", id(s)) in self.used_once or not ps.hand:
                continue
            best = None
            for pl in self.table:
                if self.used.get(id(pl), 0) < self.cap_for(pl) or not pl.cards[p]:
                    continue
                victim = min(pl.cards[p], key=lambda q: self.placed_value(p, pl, q))
                if victim.side is s:
                    continue
                v = (self.best_play_on(p, pl) or -9) - self.placed_value(p, pl, victim) - 0.2
                if best is None or v > best[0]:
                    best = (v, pl, victim)
            if best is not None:
                opts.append((best[0], "destroy_extra", (s, best[1], best[2])))
        # pay M+E to the opponent for a Planet card (27)
        for s in self.active(p, "buy_planet"):
            if ("buy_planet", id(s)) in self.used_once or ps.E < 1 or ps.M < 1 or not (self.pdeck or self.pdisc):
                continue
            v = self.pcv(p) - self.rv(p, ps.E - 1, 1) - self.rv(p, ps.M - 1, 1) - 2 * gift - 0.2
            opts.append((v, "buy_planet", s))
        # pay 2 M to the opponent to advance 1 (31)
        for s in self.active(p, "buy_advance"):
            if (self.cfg.t("r_buyadv_once", 1) and ("buy_advance", id(s)) in self.used_once) or ps.M < 2:
                continue
            ba = self.best_advance(p)
            if ba is not None:
                v = ba[0] - self.rv(p, ps.M - 2, 2) - 2 * gift - 0.2
                opts.append((v, "buy_advance", (s, ba[1])))
        return opts

    def cap_for(self, pl):
        return 1 + self.allow.get(id(pl), 0) + self.extra_all

    def expand_locations(self, p, code):
        out = []
        if self.is_bot(p):
            return out
        for x in self.table:
            for pc in x.cards[p]:
                if pc.side.kind == EXPAND and pc.side.code() == code:
                    out.append(((x, pc), pc.side))
        for s in self.ps[p].area:
            if getattr(s, "fx", None) and s.fx[0] == code:
                out.append((("area", None), s))
        return out

    def expand_loss(self, p, loc, s):
        if loc[0] == "area":
            return self.area_value(p, s)
        x, pc = loc
        return self.placed_value(p, x, pc)

    def remove_expand(self, p, loc, s):
        if loc[0] == "area":
            self.destroy_area(p, s)
        else:
            self.destroy_placed(p, loc[0], loc[1])

    def do_special(self, p, kind, arg):
        ps = self.ps[p]
        o = 1 - p
        if kind == "paid_rotate":
            s, opt, cost = arg
            self.used_once.add(("paid_rotate", id(s)))
            ps.E -= cost[0]
            ps.M -= cost[1]
            self.do_rotate(p, opt, True, True, 0)
        elif kind == "disc_rotate":
            loc, s, b = arg
            self.remove_expand(p, loc, s)
            if b[3] in b[2].cards[b[1]] and b[2].cards[b[1]][-1] is b[3]:
                self.do_rotate(p, b, True, True, 0)
        elif kind == "disc_extra_all":
            loc, s = arg
            self.remove_expand(p, loc, s)
            self.extra_all += 1
        elif kind == "destroy_extra":
            s, pl, victim = arg
            self.used_once.add(("destroy_extra", id(s)))
            self.destroy_placed(p, pl, victim)
            self.allow[id(pl)] = self.allow.get(id(pl), 0) + 1
        elif kind == "buy_planet":
            self.used_once.add(("buy_planet", id(arg)))
            self.transfer(p, o, 1, 1)
            self.take_planet(p, 1)
        elif kind == "buy_advance":
            s, pl = arg
            self.used_once.add(("buy_advance", id(s)))
            self.transfer(p, o, 0, 2)
            if not pl.met():
                self.do_advance(p, pl)

    # ------------------------------------------------------------------ human turn
    def collect(self, p):
        ps = self.ps[p]
        o = 1 - p
        for pl in self.table:
            capped = not self.is_bot(o) and any(
                q.side.kind == EXTERM and q.side.code() == "cap_extract" for q in pl.cards[o])
            for pc in pl.cards[p]:
                if pc.side.kind == EXTRACT:
                    if capped:
                        self.gain_choice(p, min(1, sum(pc.side.gain)))
                    else:
                        ps.gain(*pc.side.gain)
        for s in self.active(p, "income"):
            ps.gain(*s.fx[1])
        for s in self.active(p, "start_discard_gain"):
            if ps.hand:
                c = min(ps.hand, key=self.card_value)
                if self.rv(p, ps.E, 1) + self.rv(p, ps.M, 1) > self.card_value(c) + 0.05:
                    ps.hand.remove(c)
                    self.adisc.append(c)
                    ps.gain(1, 1)

    def human_turn(self, p):
        self.cur_played = []
        try:
            self._real_human_turn(p)
        finally:
            if p == 0 and hasattr(self, "last_played"):
                self.last_played = list(self.cur_played)

    def _real_human_turn(self, p):
        ps = self.ps[p]
        self.used_once = set()
        self.allow, self.used, self.extra_all = {}, {}, 0
        self.ensure_pdeck()
        self.collect(p)
        self.check_achievements(p, True)
        if self.winner is not None:
            return
        first_limit = self.half_turns == 0
        casual = self.cfg.human_skill == "casual"
        plays = 0
        guard = 0
        while True:
            guard += 1
            if guard > 40:
                break
            if first_limit and plays >= 1:
                break
            opts = []
            for pl in list(self.table):
                if self.used.get(id(pl), 0) >= self.cap_for(pl):
                    continue
                for c in ps.hand:
                    for kind in TYPES:
                        sc, plan = self.eval_play(p, pl, c, kind)
                        if sc is not None:
                            opts.append((sc, "play", (pl, c, kind, plan)))
            if not first_limit:
                opts += self.special_options(p)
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
            sc, kind, arg = choice
            if kind == "play":
                pl, c, k, plan = arg
                self.do_play(p, pl, c, k, plan)
                plays += 1
            else:
                self.do_special(p, kind, arg)
            self.check_achievements(p, True)
            if self.winner is not None:
                return
        if len(ps.planets) > self.cfg.t("h_keep_planets", 2):  # human heuristic; robustness knob
            c = min(ps.planets, key=lambda c: c.force)
            ps.planets.remove(c)
            self.pdisc.append(c)
            ps.gain(*max(c.half_yield(), key=sum))
        # robustness knob (default off): a human who dodges Planet-card attacks keeps only 1 Planet card
        # until the 3rd planet is open
        if self.cfg.t("h_dodge", 0) and "explore" not in ps.achieved and len(self.table) < 3 and len(ps.planets) >= 2:
            c = min(ps.planets, key=lambda c: c.force)
            ps.planets.remove(c)
            self.pdisc.append(c)
            ps.gain(*max(c.half_yield(), key=sum))
        self.check_achievements(p, True)
        if self.winner is not None:
            return
        guard = 0
        while self.winner is None and guard < 6:
            guard += 1
            met = [x for x in self.table if x.met()]
            if not met:
                break
            self.resolve_conflict(met[0])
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

    # ------------------------------------------------------------------ conflict
    def human_conflict_card(self, p, mine, theirs, bot_hidden):
        ps = self.ps[p]
        if not ps.planets:
            return 0
        exp_bluff = PLANET_FORCE_MEAN if bot_hidden else 0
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

    def resolve_conflict(self, pl):
        self.conflicts += 1
        init = pl.pending_initiator if pl.pending_initiator is not None else 0
        f = self.forces(pl)
        if self.mode == "solo":
            f[0] += self.human_conflict_card(0, f[0], f[1], bot_hidden=True)
            bot = self.ps[1]
            if bot.planets:
                c = bot.planets.pop(self.rng.randrange(len(bot.planets)))
                f[1] += c.force
                self.pdisc.append(c)
            else:
                self.ensure_pdeck()
                if self.pdeck:
                    c = self.pdeck.pop()
                    f[1] += c.force
                    self.pdisc.append(c)
        else:
            a = self.human_conflict_card(0, f[0], f[1], bot_hidden=bool(self.ps[1].planets))
            b = self.human_conflict_card(1, f[1], f[0], bot_hidden=bool(self.ps[0].planets))
            f[0] += a
            f[1] += b
        w = init if f[0] == f[1] else (0 if f[0] > f[1] else 1)
        lo = 1 - w
        self.conflict_wins[w] += 1
        self.ps[w].dominated += 1  # the dominated planet stays in the winner's area (not discarded)
        self.table.remove(pl)
        # outcome texts (Exterminar "Se vencer/Se perder" and Expandir "Sempre que vencer um conflito")
        for p in (0, 1):
            if self.is_bot(p):
                continue
            for pc in pl.cards[p]:
                s = pc.side
                if s.kind != EXTERM or not s.fx:
                    continue
                code = s.fx[0]
                if p == w and code in WIN_CODES:
                    self.outcome(p, code, s)
                elif p == lo and code in LOSE_CODES:
                    self.outcome(p, code, s)
        if not self.is_bot(w):
            steal = [pc.side for pc in pl.cards[w] if pc.side.kind == EXPAND and pc.side.code() == "win_steal2"]
            steal += self.active(w, "win_steal2")
            for _ in steal:
                ops = self.ps[lo]
                for _ in range(2):
                    if ops.E == 0 and ops.M == 0:
                        break
                    if ops.E >= ops.M:
                        self.transfer(lo, w, 1, 0)
                    else:
                        self.transfer(lo, w, 0, 1)
        # cleanup: Expandir edges to the owner's area, the rest to the discard
        for p in (0, 1):
            for pc in pl.cards[p]:
                if pc.side.kind == EXPAND:
                    self.ps[p].area.append(pc.side)
                    self.side_owner[id(pc.side)] = pc.card
                else:
                    self.adisc.append(pc.card)
            lim = 4 if (self.mode == "solo" and p == 1 and self.cfg.commander == "engenheira") else 3
            area = self.ps[p].area
            if len(area) > lim:
                if not self.is_bot(p):
                    area.sort(key=lambda s: -self.expand_fx_value(p, s))
                for sd in area[lim:]:
                    self.adisc.append(sd.card)
                del area[lim:]
        pl.cards = [[], []]

    def outcome(self, p, code, s):
        ps = self.ps[p]
        o = 1 - p
        self.stats["fx"] += 1
        if code == "win_destroy_expand":
            self.destroy_any_expand(p)
        elif code == "win_planet":
            self.take_planet(p, s.fx[1])
        elif code == "win_reveal":
            self.do_reveal(p)
        elif code == "win_advance":
            ba = self.best_advance(p)
            if ba is not None:
                self.do_advance(p, ba[1])
        elif code == "lose_planet":
            self.take_planet(p, s.fx[1])
        elif code == "lose_swing":
            ps.gain(1, 1)
            self.lose_res(o, 1, 1)
        elif code == "lose_res":
            ps.gain(*s.fx[1])

    # ------------------------------------------------------------------ main loop
    def play(self):
        if self.mode == "solo":
            return super().play()
        cur = self.rng.randrange(2)
        self.first = cur
        while self.winner is None and self.half_turns < self.cfg.max_turns:
            self.ensure_pdeck()
            if not self.table:
                self.reveal_planet(None)
            self.human_turn(cur)
            self.half_turns += 1
            cur = 1 - cur
            if not self.table and not self.pdeck:
                break
        return self


class RealDuel(RealMixin, A.Game):
    pass


class RealSolo(RealMixin, m3v2.GameM3v2):
    def bot_turn(self):
        self.ensure_pdeck()
        super().bot_turn()

    def play(self):
        # mirrors m3v2.GameM3v2.play, records who started
        if self.cfg.difficulty == "impossivel" and self.cfg.t("v2_imp_first", 1):
            self.rng.randrange(2)
            cur = 1
        else:
            cur = self.rng.randrange(2)
        self.first = cur
        while self.winner is None and self.half_turns < self.cfg.max_turns:
            self.ensure_pdeck()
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


# ---------------------------------------------------------------------------------------------
# Simulation helpers
# ---------------------------------------------------------------------------------------------
def run_one(args):
    cfg, seed, mode = args
    cls = RealSolo if mode == "solo" else RealDuel
    try:
        g = cls(cfg, random.Random(seed), mode).play()
    except Exception as e:  # report, never hide
        return ("ERR", repr(e)[:200], 0, 0, 0, 0, None, None)
    combo = "+".join(sorted(g.ps[g.winner].achieved)) if g.winner is not None else None
    return (g.winner, combo, g.half_turns, g.conflicts, g.ps[0].points, g.ps[1].points, g.first, dict(g.stats))


def summarize(results):
    errs = [r for r in results if r[0] == "ERR"]
    ok = [r[:6] for r in results if r[0] != "ERR"]
    s = A.summarize(ok) if ok else {"n": 0}
    s["errors"] = len(errs)
    s["err_samples"] = list({r[1] for r in errs})[:3]
    good = [r for r in results if r[0] != "ERR"]
    fw = [r for r in good if r[0] is not None and r[6] is not None]
    s["first_player_win"] = sum(1 for r in fw if r[0] == r[6]) / max(1, len(fw))
    s["max_half_turns"] = max((r[2] for r in good), default=0)
    s["rot_per_game"] = sum(r[7]["rot"] for r in good) / max(1, len(good))
    s["fx_per_game"] = sum(r[7]["fx"] for r in good) / max(1, len(good))
    return s


def simulate(cfg, n=2000, mode="solo", seed0=0, pool=None):
    jobs = [(cfg, seed0 + i, mode) for i in range(n)]
    res = pool.map(run_one, jobs, chunksize=50) if pool else list(map(run_one, jobs))
    return summarize(res)
