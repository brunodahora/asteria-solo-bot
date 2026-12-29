# Balance simulation

Monte Carlo simulation of the Protocolo Asteria solo mode. It produced the balance figures in `src/assets/balanceamento_solo.md`. It is not part of the app build.

Requires Python 3.12, standard library only. Run from this folder.

## Background

The first model (Modelo 1) used a random card pool, not the real deck. With the original AI cards the skilled human won 89–100% of games on Iniciante and Padrão, 70–91% on Veterano and 25–50% on Impossível. The human raced Econômica + Exploração (or Exploração + Tecnológica), the Automa had no way to stop it, and it rarely scored anything but Militar. That led to Modelo 3 (Ação Espelho), then to transcribing the real cards, then to the levers in `merged.py`. The new Pressões on AI cards 02, 03, 07 and 08 target the same race: they strip Planet cards from your hand.

## Reproduce the final balance

```bash
python3 objective_merged.py "$(cat final_tune.json)" 3000 mix
```

It prints the human win rate per level and commander (mean of the two player profiles, with skilled/casual in brackets) and a LOSS score against the targets: human wins 65% on Iniciante, 50% on Padrão, 35% on Veterano, 20% on Impossível. `final_tune.json` is the approved tune; the result was LOSS ≈ 3.7. Use `skilled` or `casual` instead of `mix` for one profile.

## Files

| File | What it is |
| :--- | :--- |
| `asteria_sim.py` | Core engine: state, conflicts, victories, human heuristics. |
| `m3.py`, `m3v2.py` | Automa "Ação Espelho" (Modelo 3) and the final-manual Automa built on it. |
| `real_cards.py` | Real-deck engine. Reads `../src/assets/asteria_cards.json` (38 Action, 14 Planet cards). |
| `real_cards_r2.py` | Owner rulings on top of the real-deck engine. |
| `mixed.py`, `merged.py` | Balance levers (new Pressões, commander and level knobs) used by the final tune. |
| `objective_real.py`, `objective_merged.py` | Objective functions: real deck baseline and the final merged levers. |
| `run_real.py`, `run_real2.py` | Batch runners for the real deck. |
| `diag_merged.py` | Diagnostics for a tune: game length, victory types. |
| `test_real_rules.py` | Sanity checks for the real-deck rules. |
| `final_tune.json` | The approved tune. |
| `FINAL_CHANGES_PT.md` | Approved Portuguese text for the changed cards, commanders and levels, plus owner rulings. |
| `build_cards_md.py` | Writes `../src/assets/cartas_solo.md` (printed card text) and `../src/assets/nano_banana_prompts.txt` (prompts to paste into Gemini) from `../src/assets/nano_banana_cards.json`, which is edited by hand. |
| `build_manual_html.py` | Renders the manual to HTML for printing to `../src/assets/manual_solo_v2.pdf` with headless Chrome (see its docstring). |

## Limits

The human players are heuristics. "skilled" is a greedy one-ply player and stands in for a strong human; "casual" is the weak end. Real players fall somewhere between, which is why the targets use the mean.
