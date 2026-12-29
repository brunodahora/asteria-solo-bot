"""Render src/assets/manual_solo_v2.md as HTML for printing to PDF.

Usage (from the repo root):
  python3 sim/build_manual_html.py src/assets/manual_solo_v2.md /tmp/manual.html
  "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless=new --no-pdf-header-footer \
    --print-to-pdf=src/assets/manual_solo_v2.pdf file:///tmp/manual.html
"""
import html, re, sys
src, out = sys.argv[1], sys.argv[2]
lines = open(src, encoding="utf-8").read().split("\n")
def inline(t):
    t = html.escape(t, quote=False)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    t = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)
    return t
o, i, para = [], 0, []
def flush():
    if para: o.append("<p>" + inline(" ".join(para)) + "</p>"); para.clear()
while i < len(lines):
    l = lines[i]
    m = re.match(r"^(#{1,3}) (.*)", l)
    if m: flush(); n=len(m.group(1)); o.append(f"<h{n}>{inline(m.group(2))}</h{n}>"); i+=1; continue
    if l.strip()=="---": flush(); o.append("<hr>"); i+=1; continue
    if l.startswith("|"):
        flush(); rows=[]
        while i<len(lines) and lines[i].startswith("|"): rows.append(lines[i]); i+=1
        cells=lambda r:[c.strip() for c in r.strip().strip("|").split("|")]
        aligns=["center" if c.startswith(":") and c.endswith(":") else "left" for c in cells(rows[1])]
        t=["<table><thead><tr>"+"".join(f'<th style="text-align:{a}">{inline(c)}</th>' for c,a in zip(cells(rows[0]),aligns))+"</tr></thead><tbody>"]
        for r in rows[2:]: t.append("<tr>"+"".join(f'<td style="text-align:{a}">{inline(c)}</td>' for c,a in zip(cells(r),aligns))+"</tr>")
        o.append("".join(t)+"</tbody></table>"); continue
    m=re.match(r"^(\d+\.|-) (.*)",l)
    if m:
        flush(); tag="ol" if m.group(1)!="-" else "ul"; items=[]
        while i<len(lines):
            mm=re.match(r"^(\d+\.|-) (.*)",lines[i])
            if mm and (mm.group(1)=="-")==(tag=="ul"): items.append(mm.group(2)); i+=1
            elif re.match(r"^ +- ",lines[i]) and items:
                subs=[]
                while i<len(lines) and re.match(r"^ +- ",lines[i]): subs.append(lines[i].strip()[2:]); i+=1
                items[-1]+="\x00"+"\x01".join(subs)
            elif lines[i].startswith("   ") and items: items[-1]+=" "+lines[i].strip(); i+=1
            else: break
        o.append(f"<{tag}>"+"".join("<li>"+(inline(x.split("\x00")[0])+("<ul>"+"".join(f"<li>{inline(y)}</li>" for y in x.split("\x00")[1].split("\x01"))+"</ul>" if "\x00" in x else ""))+"</li>" for x in items)+f"</{tag}>"); continue
    if not l.strip(): flush(); i+=1; continue
    para.append(l.strip()); i+=1
    if l.strip().startswith("**") and l.strip().endswith("?**"): o.append('<p class="q">' + inline(para.pop()) + "</p>")
flush()
css="""@page{size:A4;margin:16mm 14mm}body{font-family:-apple-system,Helvetica,Arial,sans-serif;font-size:10pt;line-height:1.4;color:#111}
h1{font-size:18pt;border-bottom:2px solid #333;padding-bottom:4px}h2{font-size:13.5pt;margin-top:18px;break-after:avoid;color:#1b3a5c}
h3{font-size:11pt;break-after:avoid}table{border-collapse:collapse;width:100%;margin:8px 0;font-size:8.6pt;break-inside:auto}
th,td{border:1px solid #999;padding:4px 5px;vertical-align:top}th{background:#e8edf3}tr{break-inside:avoid}p.q{margin-bottom:2px;break-after:avoid}hr{border:0;border-top:1px solid #ccc;margin:14px 0}"""
open(out,"w",encoding="utf-8").write(f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Protocolo Asteria — Manual do Modo Solo</title><style>{css}</style></head><body>{"".join(o)}</body></html>')
