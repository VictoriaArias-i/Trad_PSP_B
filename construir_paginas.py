"""Arma un CPK con las paginas traducidas en trad_paginas.json ({guion: {indice_pagina: texto}}).
Uso: python construir_paginas.py [base.cpk] [salida.cpk]"""
import os, re, sys, json, subprocess
from psp_lib import *
cfg = cargar_config("config.json")
GL = json.load(open("glosario.json", encoding="utf-8"))   # nombres, titulos y opciones ya fijados
TR = json.load(open("trad_paginas.json", encoding="utf-8"))
MT = json.load(open("mt_paginas.json", encoding="utf-8")) if os.path.exists("mt_paginas.json") else {}   # Google: solo rellena lo que no esta a mano
SOBRA = re.compile(r"\b(very|really|just|quite|rather|actually|simply|certainly|definitely)\s+", re.I)
CONTR = [(r"\bdo not\b", "don't"), (r"\bdoes not\b", "doesn't"), (r"\bis not\b", "isn't"), (r"\bare not\b", "aren't"), (r"\bI am\b", "I'm"),
         (r"\bit is\b", "it's"), (r"\bthat is\b", "that's"), (r"\bcannot\b", "can't"), (r"\bI will\b", "I'll"), (r"\byou are\b", "you're")]


def compactar(t):
    t = SOBRA.sub("", t)
    for a_, b_ in CONTR: t = re.sub(a_, b_, t)
    return t


def ajustar_pagina(tr, n, kind, c):
    if tr.startswith("@"): return [tr[1:]] + [" "] * (n - 1)
    L = lineas_pagina(tr, n, kind, c) or lineas_pagina(compactar(tr), n, kind, c)
    return L or lineas_pagina(compactar(tr), n, kind, dict(c, escalas=c["escalas"] + [0.4]))   # ultimo recurso: letra 0.4 (se anota en el informe)

ANCHO = {("700", 0): 600}   # paginas que empiezan mas a la derecha: ancho propio (px)
base = sys.argv[1] if len(sys.argv) > 1 else "INSTALL_base.cpk"; out = sys.argv[2] if len(sys.argv) > 2 else "INSTALL_paginas.cpk"
os.makedirs("salida_pag/script", exist_ok=True); hechos = []
NOFIT = []
for f in sorted(set(TR) | set(MT), key=lambda x: (len(x), x)):
    trs = dict(MT.get(f, {})); trs.update(TR.get(f, {}))        # lo hecho a mano gana
    orig = open("install/script/" + f, "rb").read(); d = bytearray(orig)
    P, _ = paginas(orig); cam = []
    for i, tr in trs.items():
        p = P[int(i)]; n = len(p["lineas"])
        c = dict(cfg, ancho_narr=ANCHO[(f, int(i))]) if (f, int(i)) in ANCHO else cfg
        L = ajustar_pagina(tr, n, p["kind"], c)               # "@..." = texto crudo con sus codigos
        if L is None: NOFIT.append("%s:%s (%d lineas, %s) %s" % (f, i, n, p["kind"], tr)); continue
        if any(x.startswith("#Scale[0.4]") for x in L): NOFIT.append("%s:%s CHICA 0.4: %s" % (f, i, tr))
        cam += [(t, bytes_t(s)) for t, s in zip(p["lineas"], L)]
    cam += [(t, bytes_t(glos(t, GL))) for t in textos(orig) if t["clase"] in ("nombre", "titulo", "opcion") and t["jp"] in GL]
    aplicar(d, cam, anexar=True)
    for t, b in cam: assert leer_puntero(d, t["ptrs"][0]) == b
    open("salida_pag/script/" + f, "wb").write(d); hechos.append(f)
open("informe_paginas.txt", "w", encoding="utf-8").write("\n".join(NOFIT))
print(len(NOFIT), "paginas sin cupo o con letra 0.4 -> informe_paginas.txt (para reescribir a mano)")
idx = indices_cpk(base); args = [cricodecs(), base, "-o", out]
for f in hechos: args += ["--replace", f"{idx['script/' + f]}=salida_pag/script/{f}"]
subprocess.run(args, check=True, capture_output=True); print("ok", hechos, out)
