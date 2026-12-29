"""Scenario checks for the real-card engine (real_cards.py + real_cards_r2.py). Run: python3 sim/test_real_rules.py"""
import random
import sys

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import real_cards as R  # noqa: E402
import real_cards_r2 as R2  # noqa: E402
from asteria_sim import Config, Placed, EXTRACT, EXPAND, EXPLORE, EXTERM  # noqa: E402

D = {c.cid: c for c in R.real_action_deck(random.Random(0))}


def duel(seed=1, **tune):
    return R2.RealDuel2(Config(max_turns=200, tune=tune), random.Random(seed), "duel")


def solo(cmd="generico", diff="padrao", seed=1):
    return R2.RealSolo2(Config(max_turns=200, commander=cmd, difficulty=diff), random.Random(seed), "solo")


def P(cid, k):
    return Placed(D[cid], D[cid].sides[k])


def test_track_and_meeting():
    for T, need in ((5, 6), (7, 8), (9, 10)):
        g = duel()
        card = next(c for c in R.real_planet_deck(random.Random(0)) if c.T == T)
        pl = R.RPlanet(card, False)
        g.table = [pl]
        n = 0
        while not pl.met():
            g.advance(pl, n % 2, 1)
            n += 1
        assert n == need and pl.pos[0] + pl.pos[1] == T + 1, (T, n, pl.pos)
        # each side reads the track from its own end
        assert [pl.res_for(1, k) for k in range(1, T + 1)] == list(reversed(pl.res0))
        # marker cap at the last space when the other side is empty
        pl.pos = [0, 0]
        g.advance(pl, 0, T + 3)
        assert pl.pos[0] == T
    g = duel(r_meet="adjacent")
    assert R.RPlanet.meet_adjacent
    R.RPlanet.meet_adjacent = False


def test_costs_discounts():
    g = duel()
    pl = g.table[0]
    assert g.discounted_cost(0, pl, D[14], EXTRACT) == (0, 0)
    assert g.discounted_cost(0, pl, D[14], EXPAND) == (4, 3)
    g.ps[0].area = [D[1].sides[EXPAND], D[14].sides[EXPAND]]  # E-1 and M-1 on Expandir, from the area
    assert g.discounted_cost(0, pl, D[24], EXPAND) == (3, 3)
    assert g.discounted_cost(0, pl, D[24], EXPLORE) == (4, 4)
    g.ps[0].area = []
    other = g.table[1]
    other.cards[0] = [P(7, EXPAND)]  # Explorar M-1 only on that planet
    assert g.discounted_cost(0, other, D[24], EXPLORE) == (4, 3)
    assert g.discounted_cost(0, pl, D[24], EXPLORE) == (4, 4)


def test_collection_and_cap():
    g = duel()
    pl = g.table[0]
    pl.cards = [[P(14, EXTRACT), P(10, EXPAND)], [P(24, EXTERM)]]  # 14 Extrair = M E E ; 10 Expandir income M
    g.ps[0].E = g.ps[0].M = 0
    g.collect(0)
    assert g.ps[0].E + g.ps[0].M == 2, (g.ps[0].E, g.ps[0].M)  # capped Extrair 1 + income 1
    pl.cards[1] = []
    g.ps[0].E = g.ps[0].M = 0
    g.collect(0)
    assert (g.ps[0].E, g.ps[0].M) == (2, 2)


def test_forces():
    g = duel()
    pl = g.table[0]
    pl.cards = [[P(3, EXTERM), P(6, EXPAND)], [P(33, EXTERM)]]
    assert g.forces(pl) == [5, 8]  # 0 + 3 cards, 0 + "menos" 2 ; 8
    pl.cards = [[P(19, EXTERM)], [P(33, EXTERM), P(25, EXTERM)]]
    assert g.forces(pl) == [2, 12]  # opponent's two Exterminar -1 each
    pl.cards = [[P(38, EXTERM), P(2, EXTRACT)], []]
    g.table[1].cards[0] = [P(7, EXTRACT)]
    assert g.forces(pl) == [1 + 0 + 4, 0]  # +2 per own Extrair on every planet


def test_solo_bot_ignores_text_and_cost():
    g = solo()
    pl = g.table[0]
    pl.cards = [[], [P(24, EXTERM), P(6, EXPAND)]]
    f = g.forces(pl)
    assert f[1] == 5 + 0 + 1  # printed Força + Padrão Genérico +1, no "Se possuir menos" for the bot


def test_lyra_live_priority():
    g = solo("engenheira")
    a, b = g.table[0], g.table[1]
    a.bot_expanded = True  # stale flag, the card was rotated away
    a.cards[1] = [P(5, EXTRACT)]
    assert g.priority_planet() is a
    b.cards[1] = [P(5, EXPAND)]
    assert g.priority_planet() is a


def test_econ_assist():
    g = duel()
    g.used_once = set()
    ps = g.ps[0]
    ps.hand = [D[1], D[2], D[3]]
    ps.planets = [g.pdeck.pop(), g.pdeck.pop()]
    ps.E, ps.M = 9, 7
    g.table[0].cards[0] = [P(9, EXPAND)]  # trade once per turn
    g.check_achievements(0, True)
    assert "econ" in ps.achieved and (ps.E, ps.M) == (0, 0)


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
