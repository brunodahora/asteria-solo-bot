"""Real-card simulations.

Usage:
  python3 sim/run_real.py duel  [n] ['<tune json>']          # skilled vs skilled duel sanity check
  python3 sim/run_real.py solo  [n] ['<tune json>'] [skill]  # level x commander matrix (skill: skilled|casual|both)
  python3 sim/run_real.py all   [n] ['<tune json>']
Tune keys are the m3v2 knobs plus the r_* rule readings of real_cards.py.
"""
import json
import sys
from dataclasses import replace
from multiprocessing import Pool

sys.path.insert(0, __file__.rsplit("/", 1)[0])
from asteria_sim import Config  # noqa: E402
import real_cards as R  # noqa: E402

CMDS = ["generico", "belico", "cartografo", "engenheira", "magnata"]
DIFFS = ["iniciante", "padrao", "veterano", "impossivel"]
TARGET = {"iniciante": 0.65, "padrao": 0.50, "veterano": 0.35, "impossivel": 0.20}
BASE_RANDOM = {  # skilled-human win rate with the random card pool (m3v2, no tune)
    "iniciante": [.67, .47, .67, .51, .58], "padrao": [.63, .47, .67, .51, .58],
    "veterano": [.45, .29, .52, .31, .37], "impossivel": [.10, .07, .19, .09, .10]}


def fmt_paths(d):
    return ",".join(f"{k}:{v:.2f}" for k, v in sorted(d.items(), key=lambda kv: -kv[1]))


def duel(n, tune, pool):
    for skill in ("skilled", "casual"):
        cfg = Config(tune=tune, max_turns=200, human_skill=skill)
        s = R.simulate(cfg, n, "duel", pool=pool)
        print(f"DUEL {skill} vs {skill} n={s['n']} errors={s['errors']} {s['err_samples']}")
        print(f"  first-player win {s['first_player_win']:.3f}  draws {s['draw']:.3f}  rounds {s['avg_rounds']:.2f}  "
              f"max half-turns {s['max_half_turns']}  conflicts {s['avg_conflicts']:.2f}  loser pts {s['loser_pts']:.2f}")
        print(f"  rotations/game {s['rot_per_game']:.2f}  text effects/game {s['fx_per_game']:.2f}")
        allp = {}
        for d in (s["paths_h"], s["paths_b"]):
            for k, v in d.items():
                allp[k] = allp.get(k, 0) + v
        print(f"  winning combos: {fmt_paths(allp)}")
        cnt = {}
        for k, v in allp.items():
            for a in k.split("+"):
                cnt[a] = cnt.get(a, 0) + v
        print("  achievement share among winners: " + ", ".join(f"{k} {v:.2f}" for k, v in sorted(cnt.items())))


def solo(n, tune, pool, skills):
    out = {}
    for skill in skills:
        print(f"\n=== SOLO real deck, human={skill}, n={n} ===")
        print("level       " + " ".join(f"{c[:9]:>14s}" for c in CMDS))
        loss = 0
        for d in DIFFS:
            row = []
            for i, c in enumerate(CMDS):
                cfg = Config(tune=tune, max_turns=200, human_skill=skill, difficulty=d, commander=c)
                s = R.simulate(cfg, n, "solo", pool=pool)
                out[(skill, d, c)] = s
                row.append(f"{s['human_win']:.2f}({s['avg_rounds']:.1f}){'!' if s['errors'] else ' '}")
                if skill == "skilled":
                    loss += (s["human_win"] - TARGET[d]) ** 2 * 100
            print(f"{d:11s} " + " ".join(f"{x:>14s}" for x in row))
        if skill == "skilled":
            print(f"win-rate loss vs targets {loss:.2f}")
        print("delta vs random pool (skilled baseline):" if skill == "skilled" else "")
        if skill == "skilled":
            for d in DIFFS:
                print(f"{d:11s} " + " ".join(
                    f"{out[(skill, d, c)]['human_win'] - BASE_RANDOM[d][i]:+14.2f}" for i, c in enumerate(CMDS)))
        print("details (bot win paths / human win paths / draws / conflicts / errors):")
        for d in DIFFS:
            for c in CMDS:
                s = out[(skill, d, c)]
                print(f"  {d:10s} {c:10s} H {s['human_win']:.2f} B {s['bot_win']:.2f} D {s['draw']:.2f} "
                      f"conf {s['avg_conflicts']:.1f} err {s['errors']} | B[{fmt_paths(s['paths_b'])}] "
                      f"H[{fmt_paths(s['paths_h'])}]")
    return out


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 2000
    tune = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
    skill = sys.argv[4] if len(sys.argv) > 4 else "both"
    skills = ["skilled", "casual"] if skill == "both" else [skill]
    with Pool() as pool:
        if what in ("duel", "all"):
            duel(n if what == "duel" else 5000, tune, pool)
        if what in ("solo", "all"):
            solo(n, tune, pool, skills)
