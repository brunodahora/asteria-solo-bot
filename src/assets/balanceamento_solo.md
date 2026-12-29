# Protocolo Asteria — Notas de Balanceamento

Material de apoio para quem mantém o modo solo. Não faz parte do manual do jogador.

## Metas

Taxa de vitória do Automa desejada por nível:

| Nível | Meta de vitória do Automa |
| :--- | :---: |
| Iniciante | 35% |
| Padrão | 50% |
| Veterano | 65% |
| Impossível | 80% |

## Resultado com as regras atuais

Simulações Monte Carlo com o baralho real (38 cartas de Ação e 14 de Planeta, em `src/assets/asteria_cards.json`), 3.000 partidas por combinação. O jogador simulado tem dois perfis: hábil (guloso, olha 1 jogada à frente) e casual. Cada célula é a média dos dois.

| Comandante | Iniciante | Padrão | Veterano | Impossível |
| :--- | :---: | :---: | :---: | :---: |
| Modo Genérico | 35% | 49% | 66% | 83% |
| Valerius Vex (Bélico) | 38% | 49% | 66% | 83% |
| Kairos Solis (Cartógrafo) | 35% | 50% | 66% | 82% |
| Lyra-9 (Engenheira) | 39% | 50% | 67% | 82% |
| Magnus Vantage (Magnata) | 36% | 49% | 67% | 82% |

Os 5 modos ficam a até 4 pontos percentuais uns dos outros em cada nível.

Vitória do Automa por perfil de jogador:

| Nível | Contra o jogador hábil | Contra o jogador casual |
| :--- | :---: | :---: |
| Iniciante | 26–31% | 43–47% |
| Padrão | 40–44% | 56–59% |
| Veterano | 58–60% | 72–75% |
| Impossível | 77–78% | 86–90% |

## Como chegamos aqui

1. **Primeiro modelo (baralho aleatório):** com as Cartas de IA originais, o jogador hábil vencia 89–100% no Iniciante e no Padrão, 70–91% no Veterano e 25–50% no Impossível. O jogador corria para Econômica + Exploração (ou Exploração + Tecnológica), e o Automa não tinha como impedir.
2. **Novo fluxo do Automa:** o Automa passou a responder nos planetas onde você joga cartas de Ação.
3. **Baralho real:** com as cartas reais transcritas, o Automa ainda era fraco demais. O jogador hábil vencia 72–82% no Padrão e 45–49% no Impossível.
4. **Ajustes aprovados** (texto final em `sim/FINAL_CHANGES_PT.md`):
   - Novas Pressões nas Cartas de IA 02, 03, 07 e 08, que tiram cartas de Planeta da sua mão e travam a corrida de Exploração. A 02 vale em todos os níveis; 03, 07 e 08 não valem no Iniciante; Valerius Vex ignora a 07.
   - Kairos Solis: Vitória de Exploração com 2 planetas na Reserva.
   - Lyra-9: só converte Extrair em Expandir sem nenhuma Expandir na área.
   - Magnus Vantage: +3 de Força com 6+ recursos.
   - Modo Genérico: +3 de Força em todos os níveis.
   - Padrão: sem bônus extra. Impossível: o Automa sempre joga primeiro.

## Decisões de regra que afetam o balanceamento

- Conflito só acontece com os marcadores no mesmo espaço.
- Bônus de Força de bordas Expandir só valem com a carta no planeta.
- Força do Automa em Conflito: os bônus vêm das Cartas de IA 04 e 05; não há bônus fixo pela Diretriz.
- Cartas de IA 01 e 04: você escolhe o recurso perdido. Na 04, você escolhe entre descartar 1 carta de Ação ou perder 2 recursos.
- Planeta aberto pelo Automa: a ponta da trilha com mais ícones de recurso nos 3 primeiros espaços fica voltada para o Automa (empate: você escolhe). A simulação não modela a orientação dos planetas, então o efeito desta regra no balanceamento não foi medido; deve ser pequeno.

## Limites da simulação

- Os perfis de jogador são heurísticas. O hábil é o teto aproximado de um jogador forte; o casual, o piso. Jogadores reais ficam entre os dois.
- Os textos das cartas de Ação foram implementados a partir da transcrição das fotos. Erros de transcrição mudam o resultado.

## Como reproduzir

Veja `sim/README.md`. Comando do resultado final, a partir de `sim/`:

```
python3 objective_merged.py "$(cat final_tune.json)" 3000 mix
```

A saída mostra a taxa de vitória do **jogador** (Automa = 1 − valor).
