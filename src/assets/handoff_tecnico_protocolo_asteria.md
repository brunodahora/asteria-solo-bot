> **Superado.** Este é o handoff original de design e está desatualizado (regras, nomes e créditos). Use `HANDOFF_RULES.md` na raiz do repositório e o manual em `src/assets/manual_solo_v2.md`.

# Handoff Técnico & de Design — Protocolo Asteria (Modo Solo)

**Projeto:** Expansão solo não oficial (*Automa*) para o jogo de cartas *Asteria* (de Augusto Rocha, Glyp Games / MeepleBR).

**Idealizador:** Bruno Vercelino da Hora (`brunodahora`).

**Objetivo do Handoff:** Consolidar a pesquisa, a evolução das mecânicas, os resultados das simulações Monte Carlo e as regras finais **sem ambiguidades** para implementação no app companheiro e diagramação final.

## 1. Contexto & Problema de Design

* **O Jogo Base (*Asteria*):** Jogo rápido de 54 cartas (38 de Ação + Planetas + Objetivos/Recursos) focado em expansão, trilhas de recursos e controle de área em múltiplos planetas abertos simultaneamente.

* **O Desafio do Automa:** No jogo base, um jogador humano pode baixar **até 1 carta em cada planeta aberto** por turno (2 a 3 cartas/turno).

* **O Problema do Baseline Inicial:** A primeira versão do bot agia em apenas **1 planeta por turno**. Contra um humano competitivo que abre 3 planetas rápido, o bot era facilmente flanqueado e atropelado:

  * **Baseline Padrão:** **2,9%** de vitória do Automa (\~2,28 conflitos/partida).

  * **Baseline Veterano:** **13,4%** de vitória do Automa (\~2,72 conflitos/partida).

## 2. Evolução dos Modelos & Escolha Final

Foram prototipados e simulados três caminhos para fazer o bot simular presença multi-planeta sem gerenciar mão oculta nem pagar custos:

1. **Baseline (1 planeta/turno):** Descartado por ser lento demais contra humanos agressivos.

2. **Reação em Cadeia (Avanço automático nos planetas secundários):** Melhorou o ritmo (**17,0%** no Padrão e **35,5%** no Veterano, \~4,3 conflitos/partida), mas ainda usava força abstrata sem as cartas reais do baralho.

3. **Ação Espelho (Baralho Base — *SELECIONADO*):** A **Carta de IA** funciona como o *diretor tático* da rodada (define a borda ativada e a pressão), enquanto o Automa espelha a presença do jogador virando **1 carta do topo do Baralho de Ação do jogo base** em cada planeta onde o jogador baixou carta no último turno.

   * **Resultado:** Os conflitos saltaram para **\~4,4 por partida**, e o Automa passou a lutar com os valores reais de Força (naves) das mesmas 38 cartas do jogo base.

## 3. Histórico de Balanceamento (Simulações Monte Carlo)

Foram rodadas baterias de **2.500 a 5.000 simulações por perfil** (75.000+ partidas no total) contra um jogador humano competitivo (que joga em todos os planetas abertos por turno).

### 3.1. Comparativo Geral dos Modelos (2.500 partidas/combinação)

| Modelo | Nível | Vitória do Automa | Duração Média | Conflitos / Partida |
| :--- | :--- | :---: | :---: | :---: |
| **Baseline** (1 planeta/turno) | Padrão | 2,9% | 5,48 turnos | 2,28 |
| **Baseline** (1 planeta/turno) | Veterano | 13,4% | 5,26 turnos | 2,72 |
| **Reação em Cadeia** (Modelo 1) | Padrão | 17,0% | 5,58 turnos | 4,26 |
| **Reação em Cadeia** (Modelo 1) | Veterano | 35,5% | 4,74 turnos | 4,57 |
| **Ação Espelho** (Modelo 3) | Padrão | 38,9% | 5,66 turnos | 4,37 |
| **Ação Espelho** (Modelo 3) | Veterano | 63,1% | 4,47 turnos | 4,55 |

### 3.2. Desempenho Inicial por Comandante (Nível Padrão, antes do rebalanceamento)

| Comandante | Baseline | Reação em Cadeia (M1) | Ação Espelho (M3) |
| :--- | :---: | :---: | :---: |
| **Genérico** | 0,8% | 8,2% | 25,8% |
| **Valerius Vex** (Bélico) | 9,6% | 40,2% | 69,2% |
| **Kairos Solis** (Cartógrafo) | 0,8% | 7,6% | 26,2% |
| **Lyra-9** (Engenheira) | 2,4% | 21,8% | 47,4% |
| **Magnus Vantage** (Magnata) | 0,8% | 7,1% | 26,1% |

### 3.3. Calibração de Valerius Vex & Lyra-9

* **Problema inicial:** Com bônus fixo por *Exterminar*, **Valerius Vex** disparou para **69,2%** de vitória no Padrão. Já **Lyra-9** (com `+1 por carta Expandir`) chegou a **51,4%** no Padrão e **73,4%** no Veterano.

* **Solução:**

  * **Valerius Vex:** Removido o bônus fixo de combate; trocado pela regra de foco (*sempre escolhe a borda de maior valor de Força na carta revelada*, substituindo a Diretriz). Caiu para **44,3%–46,3%** no Padrão.

  * **Lyra-9:** Limitado o bônus passivo a **+1 de Força no total** (se tiver 2+ *Expandir* na área). Caiu para **41,5%** no Padrão e **64,2%** no Veterano.

### 3.4. Equiparação de Kairos Solis & Magnus Vantage

* **Problema inicial:** Sem bônus condicional de combate, Kairos e Magnus ficavam muito atrás de Vex e Lyra-9 (\~18% no Iniciante e \~51% no Veterano).

* **Solução:** Adicionados bônus temáticos condicionais ligados às suas próprias metas:

  * **Kairos Solis (Cartógrafo):** Se tiver **2+ Planetas na Reserva**, ganha **+1 de Força** em Conflitos.

  * **Magnus Vantage (Magnata):** Se tiver **6+ recursos somados** (Energia + Minério), ganha **+1 de Força** em Conflitos.

* **Regra do Modo Genérico:** Para não repetir em todas as cartas de Comandante a exceção *"ignora +1 base"*, o **`+1 de Força base` no nível Padrão** tornou-se uma regra exclusiva do **modo Genérico** (sem Comandante).

### 3.5. Curva Final de Vitória do Automa (%) — 5.000 partidas/perfil

| Comandante | Iniciante (Fácil) | Padrão (Normal)\* | Veterano (Difícil) | 
| ----- | ----- | ----- | ----- | 
| **Genérico** | 18,5% | 46,9% | 51,1% | 
| **Valerius Vex** (Bélico) | 31,9% | 44,3% | 66,9% | 
| **Kairos Solis** (Cartógrafo) | 28,2% | \~46–48% | 65,2% | 
| **Lyra-9** (Engenheira) | 26,4% | 41,5% | 64,2% | 
| **Magnus Vantage** (Magnata) | 31,3% | \~48–50% | 66,8% | 

*\*No Padrão, apenas o modo Genérico recebe +1 de Força base em Conflitos. Duração média: \~5,7 turnos (Iniciante/Padrão) e \~4,6 turnos (Veterano).*

## 4. Regras Finais Consolidadas (Checklist para Implementação no App)

### 4.1. Fluxo do Turno (Ordem Estrita)

1. **Fase 1 — Coleta:** +1 recurso (priorizando o menor valor na trilha) para cada carta com borda **Extrair (Azul)** do Automa em jogo e para cada carta **Expandir (Verde)** na área de jogo do jogador.

2. **Fase 2 — Diretriz e Espelhamento:**

   * **Passo 1 (Diretriz e Efeito):** Revela 1 Carta de IA, define a Diretriz (`Extrair`, `Expandir`, `Explorar` ou `Exterminar`) e aplica seu efeito adicional.

   * **Passo 2 (Espelhamento):** Para cada planeta aberto onde o jogador baixou **carta de Ação** no seu último turno (cartas de Planeta da mão não contam), revela 1 carta do topo do Baralho de Ação para o Automa na borda da Diretriz (ou da regra do Comandante) e avança **1 espaço**. Se o jogador não jogou em nenhum planeta, revela 1 carta no **Planeta Prioritário**.

   * **Passo 3 (Pressão):** Aplica o efeito de **Pressão** da Carta de IA **1 vez por carta**.

   * *Ignorar custos e textos das bordas:* O app deve considerar **apenas a cor/tipo da borda** e seu **valor numérico de Força (naves)**.

3. **Fase 3 — Conflito e Manutenção:**

   * Resolve conflitos onde os marcadores se encontrarem.

   * Pós-conflito: cartas *Expandir* (Verde) do Automa vão para a **área de jogo dele** (limite 3, ou 4 para Lyra-9); demais vão para o **descarte comum**.

   * Se o Baralho de Ação ou de IA acabar, embaralhar o descarte imediatamente.

   * Verificar vitórias não-militares ao final da Fase 3.

### 4.2. Prioridade de Planeta e Desempate

* A Prioridade vem da **Decisão 1 do Comandante**.

* No **modo Genérico**: planeta aberto onde o jogador está mais avançado.

* **Desempate universal:** planeta aberto mais à esquerda.

* `"Planeta prioritário"` (Carta 04) e `"planeta alvo"` (Carta 06) referem-se sempre a esse único planeta.

### 4.3. Turnos com 2 Cartas de IA (Veterano par / Impossível todos)

* Resolver em sequência (**1ª carta**, depois **2ª carta**).

* **1ª carta:** executa o espelhamento completo.

* **2ª carta:** atua **apenas no Planeta Prioritário** (não dobra o espelhamento).

* Cada carta de IA aplica seu próprio efeito adicional e sua própria Pressão 1 vez.

* **Impossível (Automa joga primeiro no Turno 1):** 1ª carta atua no planeta mais à esquerda; 2ª carta atua no 2º planeta aberto.

### 4.4. Níveis de Dificuldade

* **Iniciante:** 1 carta/turno; sem bônus base (passivas de Comandantes valem normalmente).

* **Padrão:** 1 carta/turno; **apenas no modo Genérico** recebe `+1 de Força base` em Conflitos.

* **Veterano:** 2 cartas em turnos pares + `+1 de Força fixa` em Conflitos para todos (Genérico e Comandantes).

* **Impossível:** 2 cartas em todos os turnos + marcador inicial no **1º espaço** do planeta mais à esquerda + `+1 de Força fixa` em Conflitos para todos.

### 4.5. Condições de Vitória do Automa

* **Vitória Militar (3 pts):** Domina 3 planetas (verificação **imediata** após conflito).

* **Vitória de Exploração (2 pts):** 3 planetas abertos + 3 na Reserva de Planetas do Automa.

* **Vitória Tecnológica (2 pts):** 3 cartas *Expandir* na área (4 para Lyra-9) + 1 carta de Ação ativa (qualquer cor) em cada planeta aberto.

* **Vitória Econômica (1 pt):** 9 Energia e 9 Minério (**pontua apenas 1 vez por partida**; ao marcar, zera ambos).

* **Empate de vitória no mesmo turno:** Vence o jogador da vez.

## 5. Especificação Final das 4 Cartas de Comandante

* **1/4 • Valerius Vex (Bélico):**

  * *Foco:* Vitória Militar.

  * *Passiva:* Sem bônus fixo por *Exterminar*. Ao virar carta do Baralho de Ação, escolhe a borda com **maior valor de Força** (substitui a Diretriz; desempate: `Exterminar → Expandir → Explorar → Extrair`).

  * *Prioridade:* Planeta aberto mais próximo de Conflito.

* **2/4 • Kairos Solis (Cartógrafo):**

  * *Foco:* Vitória de Exploração.

  * *Passiva:* Começa com 1 Planeta na Reserva. Com 3 abertos e Diretriz *Explorar*, ganha 1 na Reserva. Se tiver **2+ na Reserva**: `+1 de Força` em Conflitos.

  * *Prioridade:* Planeta sem marcador ou com menos cartas. *Conversão:* Se Diretriz for *Exterminar* em planeta vazio (sem marcador de ambos), converte em *Explorar*.

* **3/4 • Lyra-9 (Engenheira):**

  * *Foco:* Vitória Tecnológica (precisa de 4 *Expandir* na área).

  * *Passiva:* Mantém até 4 *Expandir* na área. Se tiver **2+ *Expandir* na área**: `+1 de Força no total` em Conflitos.

  * *Prioridade:* Planeta sem carta *Expandir* dele. *Conversão:* Se Diretriz for *Extrair* e tiver `< 2 Expandir` na área, converte em *Expandir*.

* **4/4 • Magnus Vantage (Magnata):**

  * *Foco:* Vitória Econômica.

  * *Passiva:* Começa com recursos em 4/4. Ao *Extrair* (Diretriz ou Coleta), ganha `+1 extra` do recurso mais baixo. Se tiver **6+ recursos somados**: `+1 de Força` em Conflitos.

  * *Prioridade:* Planeta com maior valor de recursos. *Conversão:* Se não puder cumprir uma ação, converte em *Extrair (+2 no menor, +1 no maior)*.

## 6. Especificação Final das 8 Cartas de IA

| Nº | Carta | Borda (Diretriz) | Efeito Adicional & Pressão | 
| ----- | ----- | ----- | ----- | 
| **01** | Expansão Agressiva | **Expandir** (Verde) | Se já tiver 3 *Expandir* na área (4 Lyra-9), gira as novas cartas deste turno para **Exterminar**. Pressão: se jogador a 1 espaço de Conflito, perde 1 recurso. | 
| **02** | Coleta Sistemática | **Extrair** (Azul) | +1 Energia e +1 Minério (**1 vez por turno**). Pressão: se Automa < 2 recursos, ganha +1/+1. | 
| **03** | Sondagem Orbital | **Explorar** (Roxo) | Abre 1 Planeta além das cartas reveladas (ou 1 na Reserva se 3 abertos). Pressão: se baralho de Planetas < 5 cartas, revele o topo. | 
| **04** | Cerco de Combate | **Exterminar** (Vermelho) | +1 de Força no **planeta prioritário** até o próximo Conflito ali. Pressão: jogador descarta 1 ação **OU** perde 2 recursos. | 
| **05** | Manobra de Engenharia | **Expandir** (Verde) | Pressão: +1 de Força em todos os Conflitos neste turno. | 
| **06** | Invasão em Massa | **Exterminar** (Vermelho) | Se 1º marcador no planeta alvo, avança 2 espaços (**no lugar** do avanço de 1). Pressão: jogador perde 1 Minério se tiver 3+. | 
| **07** | Exploração Profunda | **Explorar** (Roxo) | Pressão: se Reserva de Planetas do Automa = 0 e houver 3 planetas abertos, ganha 1 planeta na Reserva. | 
| **08** | Mobilização Total | **Extrair** (Azul) | +2 no recurso mais baixo e +1 no mais alto (**1 vez por turno**). Pressão: se mão do jogador > 4 cartas, descarta 1. | 
