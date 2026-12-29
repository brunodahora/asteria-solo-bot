import json, os
OUT=os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "assets", "nano_banana_cards.json")
EDGE={"EXTRAIR":"blue","EXPANDIR":"green","EXPLORAR":"purple","EXTERMINAR":"red"}
PLANET_TAKE="Se você tiver 2 ou mais cartas de Planeta na mão, o Automa toma 1 delas (a de menor Força; empate: você escolhe) para a Reserva de Planetas dele."
NO_INI="NÃO VALE NO INICIANTE"
ai=[
 ("01","EXPANSÃO AGRESSIVA","EXPANDIR","Se o Automa já tiver 3 Expandir na área (Lyra-9: 4), gira as novas cartas deste turno para Exterminar.","Se você estiver a 1 espaço de um Conflito, perde 1 recurso.",None,"four arrows bursting outward from a central point"),
 ("02","COLETA SISTEMÁTICA","EXTRAIR","O Automa ganha +1 Energia e +1 Minério (1 vez por turno).","Se você tiver 2 ou mais cartas de Planeta na mão, descarte 1 delas (a de menor Força; empate: você escolhe).",None,"mining drill over an energy crystal"),
 ("03","SONDAGEM ORBITAL","EXPLORAR","Abre 1 Planeta além das cartas reveladas (ou manda 1 do Baralho de Planetas para a Reserva do Automa, se já houver 3 abertos).",PLANET_TAKE,NO_INI,"satellite orbiting a small planet with radar waves"),
 ("04","CERCO DE COMBATE","EXTERMINAR","+1 de Força para o Automa no Planeta Prioritário até o próximo Conflito ali.","Você descarta 1 carta de Ação OU perde 2 recursos.",None,"targeting crosshair locked on a planet"),
 ("05","MANOBRA DE ENGENHARIA","EXPANDIR","Sem efeito adicional.","O Automa ganha +1 de Força em todos os Conflitos neste turno.",None,"gear with a wrench crossed over it"),
 ("06","INVASÃO EM MASSA","EXTERMINAR","Se for o 1º marcador no planeta alvo (o Planeta Prioritário), o Automa avança 2 espaços no lugar do avanço normal.","Você perde 1 Minério se tiver 3+ na trilha.",None,"three stacked chevrons pointing forward like a fleet"),
 ("07","EXPLORAÇÃO PROFUNDA","EXPLORAR","Sem efeito adicional.",PLANET_TAKE,NO_INI+" • VALERIUS VEX IGNORA","ringed planet seen through a telescope reticle"),
 ("08","MOBILIZAÇÃO TOTAL","EXTRAIR","O Automa ganha +2 no recurso mais baixo e +1 no mais alto (1 vez por turno).",PLANET_TAKE,NO_INI,"two resource bars with an upward arrow"),
]
COLOR_WORD={"blue":"blue","green":"green","purple":"purple","red":"red","cyan":"cyan","orange":"red-orange","neutral":"neutral dark steel"}
GLOBAL=("Use the saved Nano Banana style @painel_tatico_scifi for all visual styling; do not change it. "
 "Portrait 3:4 card. Render all Portuguese text exactly as given, accents included (ã, ç, é, ê, í, ó, ô, ú), "
 "with the same capitalization, numbers and punctuation. Add no extra text, letters, numbers, logos or watermarks. "
 "Text must be crisp and legible; wrap long lines inside their panel, never cut or abbreviate text.")
def q(s): return "\u201c"+s+"\u201d"
def panel_desc(i,p):
    s=f"Panel {i} ({COLOR_WORD[p['color']]} glow): label {q(p['label'])}"
    if p.get("tag"): s+=f", with a small warning badge at its top right reading {q(p['tag'])}"
    if p.get("items"):
        kind="a numbered list" if all(x[:1].isdigit() for x in p["items"]) else "a list (one line per item, no numbers or bullets added)"
        s+=f", then {kind}: "+" ".join(f"{q(x)}" for x in p["items"])
    else:
        s+=f", body text {q(p['text'])}"
    return s+"."
def prompt(c):
    parts=[f"Use style @painel_tatico_scifi. Portrait 3:4 board game card, layout only as follows, top to bottom."]
    parts.append(f"Top center: a small emblem icon, {c['icon']}.")
    t=f"Title block: title {q(c['title'])} in large bold uppercase"
    if c.get("title_icon"): t+=f", with an icon to the left of the title: {c['title_icon']}"
    t+=f"; subtitle {q(c['subtitle'])} below it in smaller text."
    parts.append(t)
    parts.append(f"Below, {len(c['panels'])} stacked full-width text panels with equal margins:")
    for i,p in enumerate(c["panels"],1): parts.append(panel_desc(i,p))
    if c.get("footer"): parts.append(f"Footer line at the bottom center in small text: {q(c['footer'])}.")
    parts.append("Render every quoted text exactly as written in Portuguese, accents included, and add no other text.")
    return " ".join(parts)
cards=[]
for n,title,d,eff,pr,tag,icon in ai:
    pp={"label":"PRESSÃO","color":"orange","text":pr}
    if tag: pp["tag"]=tag
    cards.append({"id":f"ia_{n}","file_name":f"ia_{n}.png","type":"ai_card","title":title,
      "subtitle":f"PROTOCOLO ASTERIA • CARTA DE IA {n}/08","icon":icon+f", glowing {EDGE[d]}",
      "panels":[{"label":"DIRETRIZ","color":EDGE[d],"text":d},
                {"label":"EFEITO ADICIONAL","color":"cyan","text":eff},pp]})
cmd=[
 ("1","valerius_vex","VALERIUS VEX","BÉLICO","red","angular red faction crest","crossed missiles over a crosshair",
  "FOCO: VITÓRIA MILITAR","(Domine 3 Planetas)",
  "Sem bônus fixo por Exterminar. Ao virar carta de Ação, usa a borda de maior Força no lugar da Diretriz (desempate: Exterminar → Expandir → Explorar → Extrair).",
  ["1. Prioriza o planeta aberto mais próximo de Conflito (empate: mais à esquerda).",
   "2. O efeito adicional e a Pressão da Carta de IA continuam valendo. Exceção: ignora a Pressão da Carta de IA 07."]),
 ("2","kairos_solis","KAIROS SOLIS","CARTÓGRAFO","purple","purple compass-star crest","star map with a compass rose",
  "FOCO: VITÓRIA DE EXPLORAÇÃO","(3 planetas abertos + 2 na Reserva, em vez de 3)",
  "Começa com 1 Planeta na Reserva. Com 3 abertos e Diretriz Explorar, ganha 1 na Reserva. Se tiver 2+ na Reserva: +1 de Força em Conflitos.",
  ["1. Prioriza planeta sem marcador ou com menos cartas.",
   "2. Se a Diretriz for Exterminar e o Planeta Prioritário estiver vazio (sem marcador de nenhum dos dois): converte em Explorar."]),
 ("3","lyra_9","LYRA-9","ENGENHEIRA","green","green circuit-hexagon crest","gear inside a hexagonal circuit",
  "FOCO: VITÓRIA TECNOLÓGICA","(4 Expandir na área + 1 carta de Ação ativa em cada planeta aberto)",
  "Mantém até 4 cartas Expandir na área (precisa de 4 para a Tecnológica). Se tiver 2+ Expandir na área: +1 de Força no total em Conflitos.",
  ["1. Prioriza planeta sem carta Expandir do Automa.",
   "2. Se a Diretriz for Extrair e Lyra-9 não tiver nenhuma carta Expandir na área: converte em Expandir."]),
 ("4","magnus_vantage","MAGNUS VANTAGE","MAGNATA","blue","blue diamond-crystal crest","stacked energy crystal and ore ingot",
  "FOCO: VITÓRIA ECONÔMICA","(9 Energia e 9 Minério)",
  "Começa em 4/4. Ao Extrair (Diretriz ou Coleta), ganha +1 extra do recurso mais baixo. Se tiver 6+ recursos somados: +3 de Força em Conflitos.",
  ["1. Prioriza planeta com maior valor de recursos.",
   "2. Se não puder cumprir uma ação: converte em Extrair (+2 no menor, +1 no maior)."]),
]
for n,slug,name,tipo,acc,icon,ticon,foco,foco_sub,passiva,dec in cmd:
    cards.append({"id":f"comandante_{slug}","file_name":f"comandante_{slug}.png","type":"commander",
      "title":name,"subtitle":f"PROTOCOLO ASTERIA • COMANDANTE {tipo}","accent_color":acc,
      "icon":icon,"title_icon":ticon+f", glowing {acc}",
      "panels":[{"label":foco,"color":"cyan","text":foco_sub},
                {"label":"REGRA PASSIVA","color":"neutral","text":passiva},
                {"label":"DECISÕES DE PRIORIDADE","color":"neutral","items":dec}],
      "footer":f"PROTOCOLO ASTERIA - COMANDANTE {n}/4"})
cards.append({"id":"modo_generico","file_name":"modo_generico.png","type":"reference",
  "title":"MODO GENÉRICO","subtitle":"PROTOCOLO ASTERIA • SEM COMANDANTE","accent_color":"cyan",
  "icon":"neutral hexagonal crest with a blank shield","title_icon":"plain hexagon shield, glowing cyan",
  "panels":[{"label":"REGRA PASSIVA","color":"neutral","text":"+3 de Força em Conflitos em todos os níveis (soma-se ao +1 do Veterano e do Impossível)."},
            {"label":"DECISÕES DE PRIORIDADE","color":"neutral","items":["1. Prioriza o planeta aberto onde você está mais avançado (empate: mais à esquerda)."]},
            {"label":"NÍVEIS DE DIFICULDADE","color":"cyan","items":[
              "Iniciante: 1 carta de IA por turno. Sem bônus base (o +3 continua valendo). Ignore as Pressões das Cartas de IA 03, 07 e 08.",
              "Padrão: 1 carta de IA por turno.",
              "Veterano: 2 cartas de IA em turnos pares (a 2ª age no Planeta Prioritário) e +1 de Força.",
              "Impossível: 2 cartas de IA por turno, marcador no 1º espaço do planeta mais à esquerda, +1 de Força. O Automa joga primeiro."]}],
  "footer":"PROTOCOLO ASTERIA - CARTA DE REFERÊNCIA"})
for c in cards: c["prompt"]=prompt(c)
# length check
for c in cards:
    for p in c["panels"]:
        for t in ([p["text"]] if "text" in p else p["items"]):
            if len(t)>160: print("LONG",c["id"],len(t),t)
doc={"style":"@painel_tatico_scifi","aspect_ratio":"3:4","global_instructions":GLOBAL,
 "source":"sim/FINAL_CHANGES_PT.md (aprovado em 2026-12-28)","cards":cards}
open(OUT,"w",encoding="utf-8").write(json.dumps(doc,ensure_ascii=False,indent=2)+"\n")
print(len(cards))
