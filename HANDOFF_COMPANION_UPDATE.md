# Handoff: update the companion app to solo manual v2

## Follow-up (after commit ab9414c)

Commit `ab9414c` updated the app from an earlier draft of the manual. The manual has since been rewritten for first-time players, and the open points are settled. Bring the app in line with the current `src/assets/manual_solo_v2.md`:

1. **Naming.** Remove "Ação Espelho" and "v2" from everything the player sees (`src/App.tsx` ~1026, ~1436, ~1503, ~1516). Rename "Regras do Bot" to "Regras do Automa" (~589, ~1437) and "Blefe do Bot" to "Blefe do Automa" (~1645, ~1648). Code comments may keep pointing at `manual_solo_v2.md`, but cite section names, not "Manual Solo v2".
2. **Section and term wording.** The manual now says "Diretriz e resposta" / "Resposta nos planetas" instead of "Espelhamento", and has a "Termos do modo solo" glossary and an example turn. Copy rule text from the manual again where the app quotes it.
3. **Rules page sections.**
   - Replace "Esclarecimentos" (~1812) with the manual's "Dúvidas Frequentes" (section 11, question and answer pairs). It now includes the three new rulings below.
   - Remove "Pontos em Aberto" (~1876). There are no open points left.
   - Remove the balance tables (~1352, ~1361) from the player-facing rules page, or move them behind a small "Notas de balanceamento" link. Their source is now `src/assets/balanceamento_solo.md`.
4. **New rulings to show in the turn view:**
   - AI cards 01 and 04: "Você escolhe qual recurso perde." On 04: "Você escolhe entre descartar 1 carta de Ação ou perder 2 recursos; se não puder cumprir uma, cumpra a outra."
   - When the Automa opens a planet (03 effect or Explorar): "A ponta da trilha com mais ícones de recurso nos 3 primeiros espaços fica voltada para o Automa (empate: você escolhe)."
5. **Setup order.** The manual's setup is now: mesa → você → nível → Comandante → Automa → Baralho de IA → ajustes → primeiro jogador. Match the setup modal's order and wording.
6. **PDF.** `src/assets/manual_solo_v2.pdf` has been regenerated from the new manual. Delete the old `src/assets/manual_solo.pdf` if it's still there.

Then run the checks below again.

Update `src/App.tsx` so the app matches `src/assets/manual_solo_v2.md`. The rules changed after a rebalance against the real card deck. The app still shows the old rules.

## Source of truth

Read these before editing. Where they disagree with this handoff, they win.

1. `src/assets/manual_solo_v2.md`: the solo manual. The AI card table is section 10; commanders are section 9; levels are section 8; player FAQ is section 11.
2. `sim/FINAL_CHANGES_PT.md`: the approved card, commander and level text, plus the owner rulings.
3. `src/assets/cartas_solo.md`: the text printed on every solo card.
4. `src/assets/balanceamento_solo.md`: balance figures (maintainer notes, not player-facing).
5. `src/assets/asteria_cards.json`: the real deck data. The app does not need it today.

Copy rule text from the manual word for word. Don't paraphrase it.

## What changed in the rules

| Item | Old (in the app) | New |
| :--- | :--- | :--- |
| AI card 02 Pressão | Automa with < 2 resources gains +1/+1 | You have 2+ Planet cards in hand: discard the lowest-Força one (tie: you choose). Applies on every level. |
| AI card 03 Pressão | Planet deck < 5: reveal the top | You have 2+ Planet cards in hand: the Automa takes the lowest-Força one into its Planet Reserve. Not on Iniciante. |
| AI card 07 Pressão | Reserve 0 and 3 open: gains 1 planet | Same as 03. Not on Iniciante. Valerius Vex ignores it. |
| AI card 08 Pressão | Hand > 4: discard 1 | Same as 03. Not on Iniciante. |
| Valerius Vex | — | Ignores the Pressão of AI card 07. The Additional Effect and Pressão of the other AI cards still apply. |
| Kairos Solis | Exploração needs 3 in the Reserve | Exploração needs 2 in the Reserve. |
| Lyra-9 conversion | Extrair → Expandir with < 2 Expandir in her area | Only with 0 Expandir in her area. |
| Magnus Vantage | 6+ resources: +1 Força | 6+ resources: +3 Força. |
| Generic mode | +1 Força only on Padrão | +3 Força on every level. Stacks with the +1 of Veterano and Impossível. |
| Padrão | Generic +1 note | 1 AI card per turn, no base bonus, nothing else. |
| Iniciante | — | Skip the Pressões marked "não vale no Iniciante" (03, 07, 08). Commander passives and the Generic +3 still apply. |
| Impossível | — | Text now says the Automa always plays first. The app already has `automaFirst`. |
| Turn order | — | Pressão happens after the mirror step: Coleta → Diretriz + Efeito → Espelhamento → Pressão → Fase 3. |

The app's old Pressão and Effect texts for 01, 04, 05 and 06 also need a check against section 10. Most match, but copy the manual text anyway.

## Edits in `src/App.tsx`

Line numbers are approximate.

1. **`AI_CARDS`** (~line 40). Replace `pressure` for 02, 03, 07 and 08. Copy the other fields from section 10. Add a way to mark the exceptions, for example:
   ```ts
   /** Pressão ignorada nestes níveis. */
   pressureSkipLevels?: Difficulty['id'][]
   /** Pressão ignorada por estes Comandantes. */
   pressureSkipCommanders?: string[]
   ```
   Cards 03, 07 and 08 get `pressureSkipLevels: ['iniciante']`. Card 07 gets `pressureSkipCommanders: ['belico']`. `Difficulty` is declared after `AI_CARDS`; use `string[]` if the order causes trouble.
2. **Turn view.** When the revealed card's Pressão doesn't apply, show it struck through or greyed, with the reason ("Não vale no Iniciante" / "Valerius Vex ignora esta Pressão"). Apply this in `CardView`, or wherever the current turn renders `pressure`. Both cards count on 2-card turns.
3. **`COMMANDERS`** (~line 124). Update `passiveRule` and `conversion` to section 9:
   - `belico`: add the card 07 sentence.
   - `cartografo`: add "Conquista a Vitória de Exploração com 2 planetas na Reserva (em vez de 3)."
   - `engenheira`: the conversion rule and its `text` become "não tiver nenhuma carta Expandir na área".
   - `magnata`: +3 de Força.
   - `generico`: +3 de Força em Conflitos em todos os níveis.
4. **`DIFFICULTIES`** (~line 221).
   - `padrao`: drop the Genérico sentence from `description` and remove `conflictNote`.
   - `iniciante`: add the Pressão skip to `description`.
   - `impossivel`: keep `automaFirst` and `firstTurnNote`; align `description` with section 8.
   - The Generic +3 is a commander passive, not a level bonus. Show it through `COMMANDERS`, not `conflictNote`. Check that `TurnPhases` still says, for example, "+3 +1 = +4" for Generic on Veterano, or shows both lines.
5. **`TurnPhases`** (~line 893). Phase 2 text already lists Diretriz → Espelho → Pressão. Check it against manual section 3 and keep that order.
6. **`VICTORIES`** (~line 1269). Exploração: "3 planetas na Reserva (Kairos Solis: 2)". Tecnológica already says 3 (Lyra-9: 4).
7. **`BALANCE`** (~line 1293). Replace with the 4-level table from `src/assets/balanceamento_solo.md` (Iniciante, Padrão, Veterano, Impossível). The table that renders it needs a 4th column and new headers. Consider adding the hábil/casual range table too.
8. **`RulesPage`.** It maps over `DIFFICULTIES`, `COMMANDERS` and `AI_CARDS`, so most text follows from steps 1–4. Check any hard-coded rules text against manual sections 3, 6, 7 and 11 (FAQ). Section 6 now says "bônus das Cartas de IA 04 e 05" instead of "bônus da Diretriz".
9. **Manual PDF.** Point the import in `src/App.tsx:11` at `src/assets/manual_solo_v2.pdf` and delete the old `src/assets/manual_solo.pdf`.
10. **Saved games.** Bump `APP_VERSION` to `3.0.0` and `STORAGE_KEY` to `asteria-solo-bot:v3`. Old saves hold old card objects; `loadState` should drop them. Check `loadState` to make sure an old key isn't migrated by accident.

## Out of scope

- Card art. The app shows text only. `src/assets/nano_banana_cards.json` is for generating print art in Nano Banana and isn't loaded by the app.
- `sim/`. The Python simulation isn't part of the app build.

## Checks

```bash
pnpm install
pnpm build   # tsc -b && vite build
pnpm lint    # oxlint
pnpm dev
```

Manual test in the browser:

- [ ] Iniciante + any commander: when card 03, 07 or 08 comes up, its Pressão shows as not applying. Card 02's Pressão applies.
- [ ] Padrão + Valerius Vex: card 07's Pressão shows as ignored. Card 03's applies.
- [ ] Generic on Padrão: no level bonus line; the +3 shows as the Generic passive.
- [ ] Generic on Veterano: the +3 passive and the +1 level bonus both show.
- [ ] Impossível: the Automa plays first; turn 1 shows the leftmost-planet / 2nd-planet note.
- [ ] Kairos: the rules page and victory list say 2 in the Reserve.
- [ ] Rules page: the AI card table matches manual section 10 text exactly.
- [ ] Balance table shows 4 levels.
- [ ] A save from the old version doesn't load or crash; the app starts a new game.

Don't deploy (`pnpm deploy`), commit or push without the owner's explicit OK.

## Rules settled after the first draft of this handoff

The owner ruled on the former open points. The manual (sections 6, 10 and 11) has the text:

1. AI cards 01 and 04: you choose which resource you lose. On 04 you also choose between discarding 1 Action card and losing 2 resources; if you can't do one, do the other.
2. A planet the Automa opens: the end of the track with more resource icons in its first 3 spaces faces the Automa (tie: you choose).
3. The Automa's Conflict bonuses from AI cards are only those of 04 and 05. The Diretriz gives no bonus.
