"""Write src/assets/cartas_solo.md (the text printed on every solo-mode card) and
src/assets/nano_banana_prompts.txt (ready-to-paste image prompts, one per card).

Reads src/assets/nano_banana_cards.json, so the reference always matches the card art prompts.
Usage: python3 sim/build_cards_md.py
"""
import json, os

ASSETS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "assets")
cards = json.load(open(os.path.join(ASSETS, "nano_banana_cards.json"), encoding="utf-8"))["cards"]


SMALL = {"de", "da", "do", "em", "e"}
COLOR = {"EXTRAIR": "Azul", "EXPANDIR": "Verde", "EXPLORAR": "Roxo", "EXTERMINAR": "Vermelho"}


def title(t):
    w = t.lower().split()
    return " ".join(x if (i and x in SMALL) else x[:1].upper() + x[1:] for i, x in enumerate(w))


def cell(t):
    return (t or "—").replace("|", "\\|")


ai = [c for c in cards if c["id"].startswith("ia_")]
cmd = [c for c in cards if not c["id"].startswith("ia_")]

out = [
    "# Protocolo Asteria — Cartas do Modo Solo",
    "",
    "Texto impresso nas 8 Cartas de Ordem, nas 4 Cartas de Comandante e na carta do Modo Genérico. "
    "As regras completas estão no manual do modo solo.",
    "",
    "## Cartas de Ordem",
    "",
    "| Nº | Carta | Diretriz | Efeito Adicional | Pressão | Exceções |",
    "| :---: | :--- | :--- | :--- | :--- | :--- |",
]
for c in ai:
    p = {x["label"]: x for x in c["panels"]}
    pres = p["PRESSÃO"]
    exc = []
    if "INICIANTE" in (pres.get("tag") or ""):
        exc.append("Não vale no Iniciante")
    if "VEX" in (pres.get("tag") or ""):
        exc.append("Valerius Vex ignora esta Pressão")
    if c["id"] == "ia_02":
        exc.append("Vale em todos os níveis")
    eff = p["EFEITO ADICIONAL"]["text"]
    out.append(
        f"| {c['id'][3:]} | {title(c['title'])} | {title(p['DIRETRIZ']['text'])} ({COLOR[p['DIRETRIZ']['text']]}) | {cell(eff)} | "
        f"{cell(pres['text'])} | {cell('. '.join(exc))} |"
    )

out += ["", "## Comandantes e Modo Genérico", ""]
for c in cmd:
    out += [f"### {title(c['title'])}", "", f"*{title(c['subtitle'].split('• ')[-1])}*", ""]
    for pnl in c["panels"]:
        label = pnl["label"]
        if pnl.get("items"):
            out.append(f"**{label.capitalize().replace('prioridade', 'Prioridade')}:**")
            out.append("")
            out += [("- " + i.split(". ", 1)[1]) if i[:2] in ("1.", "2.") else "- " + i for i in pnl["items"]]
            out.append("")
        else:
            out += [f"**Foco: {title(label.split(': ', 1)[1])}** {pnl['text']}" if label.startswith("FOCO") else f"**{label.capitalize().replace('passiva', 'Passiva')}:** {pnl['text']}", ""]

path = os.path.join(ASSETS, "cartas_solo.md")
open(path, "w", encoding="utf-8").write("\n".join(out).rstrip() + "\n")
print(path)

# Ready-to-paste Nano Banana prompts, one per card.
doc = json.load(open(os.path.join(ASSETS, "nano_banana_cards.json"), encoding="utf-8"))
lines = [
    "PROTOCOLO ASTERIA — Prompts para o Nano Banana (Gemini)",
    "",
    "Gerado por sim/build_cards_md.py a partir de src/assets/nano_banana_cards.json. Não edite à mão.",
    "",
    "Como usar: na conta do Gemini onde o estilo @painel_tatico_scifi está salvo, envie primeiro as",
    "instruções gerais (opcional) e depois 1 prompt por mensagem. Salve cada imagem com o nome indicado.",
    "Confira o texto de cada imagem com src/assets/cartas_solo.md antes de usar.",
    "",
    "=" * 72,
    "INSTRUÇÕES GERAIS (opcional, envie uma vez no início)",
    "=" * 72,
    doc["global_instructions"],
    "",
]
for n, c in enumerate(doc["cards"], 1):
    lines += ["=" * 72, f"{n:02d}/{len(doc['cards'])} — {c['title']} — salvar como: {c['file_name']}", "=" * 72, c["prompt"], ""]
path = os.path.join(ASSETS, "nano_banana_prompts.txt")
open(path, "w", encoding="utf-8").write("\n".join(lines).rstrip() + "\n")
print(path)
