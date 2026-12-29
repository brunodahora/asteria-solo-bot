# Handoff: Protocolo Asteria solo rules

Start here for any rules, card or balance work on the solo mode. Last updated 2026-12-29.

## Current state

The solo mode is done and balanced. The manual, the card files and the app all match, and the app is deployed to GitHub Pages.

- **Opponent:** the **Armada** of the **Antigo Império**, controlled by the **Cartas de Ordem** (8 cards, the **Baralho de Ordens**). Older files call these "Automa" and "Cartas de IA"; they mean the same thing.
- **Commanders:** the Empire's 4 generals (Valerius Vex, Kairos Solis, Lyra-9, Magnus Vantage), plus the Modo Genérico (no general).
- **Levels:** Iniciante, Padrão, Veterano, Impossível.
- **Lore:** one paragraph at the top of the manual and of the app's rules page. The Empire took over the rival faction, which is why the Armada uses that faction's markers. Lore never changes a rule.
- **Balance:** Armada win rate is about 35–39% (Iniciante), 49–50% (Padrão), 66–67% (Veterano) and 82–83% (Impossível), within 4 points across commanders. Targets are 35/50/65/80.

## Files and which one wins

| File | What it is | Edit it? |
| :--- | :--- | :--- |
| `src/assets/manual_solo_v2.md` | The player manual. **Source of truth for rules.** | Yes, by hand. |
| `src/assets/manual_solo_v2.pdf` | PDF of the manual; the app links it. | No. Rebuild it. |
| `src/assets/nano_banana_cards.json` | Printed text and Nano Banana image prompts for the 13 cards (style `@painel_tatico_scifi`, saved in Nano Banana). | Yes, by hand. Card text must match manual section 10 word for word, in both the `panels` and the `prompt`. |
| `src/assets/cartas_solo.md` | Printed card text as a readable reference. | No. Generated from the JSON. |
| `src/assets/nano_banana_prompts.txt` | The 13 image prompts, ready to paste into Gemini one per message. | No. Generated from the JSON. |
| `src/assets/balanceamento_solo.md` | Maintainer notes: targets, results, history, simulation limits. Not for players. | Yes, after a new simulation run. |
| `src/assets/asteria_cards.json` | The base game's 38 Action and 14 Planet cards, transcribed from photos. | Only to fix a transcription error. |
| `src/App.tsx` | Companion app. Rule text is copied from the manual into `AI_CARDS`, `COMMANDERS`, `DIFFICULTIES`, `VICTORIES`, `BALANCE` and the rules page. | Yes, after the manual. |
| `sim/` | Balance simulation. See `sim/README.md`. | When rules that affect balance change. |
| `sim/FINAL_CHANGES_PT.md` | The approved changes from the real-deck rebalance and the owner's rulings, in the old naming. | History; add new rulings to the list below instead. |
| `src/assets/handoff_tecnico_protocolo_asteria.md` | The original design handoff. | No. Superseded by this file. |
| `src/assets/asteria_manual_asteria_atualizado_321977.pdf` | The base game manual (publisher material, not redistributed; ignored by git). | No. |

Where files disagree: manual > card JSON > app > everything else.

## How to change a rule

1. Edit `src/assets/manual_solo_v2.md`. Keep it player-facing: no version labels, no design notes, no simulation numbers.
2. If the rule is on a card, edit the same text in `src/assets/nano_banana_cards.json` (`panels` and `prompt`), then regenerate the card reference and the prompts file:
   ```bash
   python3 sim/build_cards_md.py
   ```
3. If the rule can move the balance (Força, resources, victory thresholds, Pressões, the Armada's turn), model it in `sim/` and rerun from `sim/`:
   ```bash
   python3 objective_merged.py "$(cat final_tune.json)" 3000 mix
   ```
   The output is the **player's** win rate; the Armada's is 1 − value. Update `src/assets/balanceamento_solo.md` with the new figures.
4. Rebuild the PDF from the repo root:
   ```bash
   python3 -I sim/build_manual_html.py src/assets/manual_solo_v2.md /tmp/manual.html
   "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --no-sandbox \
     --disable-gpu --user-data-dir=/tmp/chrome-pdf --no-pdf-header-footer \
     --print-to-pdf=src/assets/manual_solo_v2.pdf file:///tmp/manual.html
   ```
   `--no-sandbox` is only needed when Chrome runs inside another sandbox. Check the pages: the converter supports headings, paragraphs, bold, italic, pipe tables, numbered and `-` lists (nested `-` lists indented 3 spaces) and `---`. FAQ questions must be a bold line ending in `?**`.
5. Copy the new text into `src/App.tsx`. If saved games could break, bump `APP_VERSION` and `STORAGE_KEY` (now `3.0.0` and `asteria-solo-bot:v3`).
6. Run `pnpm build` and `pnpm lint`. Deploy with `pnpm deploy` only when the owner asks. Commit and push only with the owner's OK.

## Owner rulings

All rulings so far. The manual already states each one.

| Topic | Ruling |
| :--- | :--- |
| Conflict trigger | Only when both markers are on the same space. |
| Impossível | The Armada always plays first. Turn 1: the 1st Carta de Ordem acts on the leftmost planet, the 2nd on the 2nd open planet. |
| Action card 25 | You rotate the opponent's free card; the new side doesn't resolve. |
| Expandir Força bonuses | Only count while the card is on its planet, not in the play area. |
| Valerius Vex | His edge rule replaces only the Diretriz. Effects and Pressões still apply, except card 07's Pressão. |
| Kairos Solis | "Planeta vazio" = no marker from either side. Exploração victory with 2 in the Reserva. |
| Action card 17 | Whoever retreats chooses the planet. The Armada retreats on the planet farthest from Conflict. |
| Coleta | The Expandir cards that count are those in the Armada's play area. |
| Action card 38 | Confirmed as #38 (its printed number looks like "30"). |
| Cartas de Ordem 01 and 04 | You choose which resource you lose. On 04 you choose between discarding 1 Action card and losing 2 resources; if you can't do one, do the other. |
| Planet opened by the Armada | The end of the track with more resource icons in its first 3 spaces faces the Armada (tie: you choose). Not modeled in the simulation; effect on balance assumed small. |
| Armada's Conflict bonuses | Only from Cartas de Ordem 04 and 05. The Diretriz gives no bonus. |
| Expandir after a Conflict | Both sides keep their Expandir cards, winner or loser, as in the base game's full rules. |
| Armada resources | Only from the Coleta, Cartas de Ordem 02 and 08, and Magnus. It doesn't collect track icons or pay costs. This is deliberate. |

## Small ambiguities still open

A first-time-reader review flagged these. The manual uses the card wording and doesn't settle them. None blocks play, and none needs fixing unless players ask.

1. **Blefe da Armada:** which card leaves the Reserva de Planetas (top, random or highest Força).
2. **Veterano "turnos pares":** whether this counts the Armada's turns or the game rounds.
3. **Magnus Vantage, "se não puder cumprir uma ação":** which action (the Diretriz, the Effect, or placing a card).
4. **Coleta tie:** which resource gains when Energia and Minério are equal.
5. **New marker:** where the Armada's marker enters a planet where it has none yet.
6. **Expandir over the limit:** what happens to an Expandir card beyond 3 (Lyra-9: 4) in the play area.
7. **Carta de Ordem 06, "1º marcador":** whose marker counts.
8. **Lyra-9, "+1 de Força no total":** whether "no total" means a flat +1.
9. **Kairos Solis, "com menos cartas":** whose cards count on the planet.
10. **Valerius Vex, "sem bônus fixo por Exterminar":** the manual defines no such bonus, so this line explains nothing. It is printed on his card.

## Ideas discussed, not adopted

- The Armada collecting track icons like a human player. Rejected for now: more upkeep, and the Econômica victory would get much faster. The simulation can test it if wanted.
- Expandir kept only by the Conflict winner. Rejected: the base game lets both sides keep them.
- Renaming the commander cards to "General do Antigo Império". Possible flavor change in the card JSON; not done.
