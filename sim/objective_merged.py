"""Balance objective on the REAL deck (src/assets/asteria_cards.json, real_cards_r2 engine).

Usage: python3 sim/objective_real.py '<tune json>' [n_per_cell] [skilled|casual|mix]
Targets (human win rate): iniciante 0.65, padrao 0.50, veterano 0.35, impossivel 0.20
(= Automa win 35/50/65/80%). The real human sits between the skilled heuristic (upper bound)
and the casual one (lower bound), so "mix" (default) scores the mean of both.
Loss = sum over 20 cells of squared error x100 + per-level commander spread (std x100)
     + length penalty (avg rounds outside 4.5..7) + focus penalty (commander wins via its focus < 40% at padrao).
"""
import json
import sys
from dataclasses import replace
from multiprocessing import Pool

sys.path.insert(0, __file__.rsplit("/", 1)[0])
import merged as R2  # noqa: E402
from asteria_sim import Config  # noqa: E402

TARGET = {"iniciante": 0.65, "padrao": 0.50, "veterano": 0.35, "impossivel": 0.20}
CMDS = ["generico", "belico", "cartografo", "engenheira", "magnata"]
FOCUS = {"belico": "military", "cartografo": "explore", "engenheira": "tech", "magnata": "econ"}


def cell(tune, d, c, skill, n, pool):
    cfg = replace(Config(tune=tune), difficulty=d, commander=c, human_skill=skill)
    return R2.simulate(cfg, n, "solo", pool=pool)


def evaluate(tune, n=1500, mode="mix", pool=None, verbose=True):
    skills = ["skilled", "casual"] if mode == "mix" else [mode]
    loss_wr = loss_spread = loss_len = loss_focus = 0.0
    table = {}
    for d, tgt in TARGET.items():
        rates = []
        for c in CMDS:
            ss = [cell(tune, d, c, sk, n, pool) for sk in skills]
            hw = sum(s["human_win"] for s in ss) / len(ss)
            rounds = sum(s["avg_rounds"] for s in ss) / len(ss)
            rates.append(hw)
            loss_wr += (hw - tgt) ** 2 * 100
            loss_len += max(0, 4.5 - rounds) ** 2 + max(0, rounds - 7) ** 2
            if d == "padrao" and c in FOCUS:
                bw = sum(s["bot_win"] for s in ss)
                if bw > 0.02:
                    share = sum(v for s in ss for k, v in s["paths_b"].items() if FOCUS[c] in k) / bw
                    loss_focus += max(0, 0.4 - share) * 2
            table[(d, c)] = (hw, rounds, [s["human_win"] for s in ss])
        m = sum(rates) / len(rates)
        loss_spread += (sum((r - m) ** 2 for r in rates) / len(rates)) ** 0.5 * 100
    loss = loss_wr + loss_spread + loss_len + loss_focus
    if verbose:
        print(f"mode {mode}  (cells: human win{' = mean of skilled/casual' if mode == 'mix' else ''})")
        print("level       " + " ".join(f"{c[:6]:>16s}" for c in CMDS))
        for d in TARGET:
            row = []
            for c in CMDS:
                hw, r, parts = table[(d, c)]
                row.append(f"{hw:.2f}[{'/'.join(f'{p:.2f}' for p in parts)}]" if len(parts) > 1 else f"{hw:.2f}({r:.1f})")
            print(f"{d:11s} " + " ".join(f"{x:>16s}" for x in row))
        print(f"LOSS {loss:.2f} (wr {loss_wr:.2f} spread {loss_spread:.2f} len {loss_len:.2f} focus {loss_focus:.2f})")
    return loss, table


if __name__ == "__main__":
    tune = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 1500
    mode = sys.argv[3] if len(sys.argv) > 3 else "mix"
    with Pool() as pool:
        evaluate(tune, n, mode, pool)


def diag(tune, n, pool, levels=("padrao",)):
    for d in levels:
        for c in CMDS:
            out = []
            for sk in ("skilled", "casual"):
                s = cell(tune, d, c, sk, n, pool)
                hb = sorted(s["paths_b"].items(), key=lambda kv: -kv[1])[:3]
                hh = sorted(s["paths_h"].items(), key=lambda kv: -kv[1])[:2]
                out.append(f"{sk[:3]} hw{s['human_win']:.2f} r{s['avg_rounds']:.1f} cf{s['avg_conflicts']:.1f} err{s['errors']} "
                           f"B[{' '.join(f'{k}:{v:.2f}' for k, v in hb)}] H[{' '.join(f'{k}:{v:.2f}' for k, v in hh)}]")
            print(f"{d[:4]} {c[:6]:6s} | " + " | ".join(out))
