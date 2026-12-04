"""Base: INSTALL.cpk original + nombres, titulos y opciones del glosario en TODOS los guiones -> INSTALL_base.cpk
Uso: python base_glosario.py [INSTALL.cpk original]"""
import json, os, subprocess, sys
from psp_lib import *
GL = json.load(open("glosario.json", encoding="utf-8")); orig_cpk = sys.argv[1] if len(sys.argv) > 1 else os.path.join("..", "INSTALL.cpk")
os.makedirs("salida_base/script", exist_ok=True); hechos = []
for f in sorted(os.listdir("install/script")):
    o = open("install/script/" + f, "rb").read(); d = bytearray(o)
    cam = [(t, bytes_t(glos(t, GL))) for t in textos(o) if t["clase"] in ("nombre", "titulo", "opcion") and t["jp"] in GL]
    if not cam: continue
    aplicar(d, cam, anexar=True)
    for t, b in cam: assert leer_puntero(d, t["ptrs"][0]) == b
    open("salida_base/script/" + f, "wb").write(d); hechos.append(f)
idx = indices_cpk(orig_cpk); a = [cricodecs(), orig_cpk, "-o", "INSTALL_base.cpk"]
for f in hechos: a += ["--replace", f"{idx['script/' + f]}=salida_base/script/{f}"]
subprocess.run(a, check=True, capture_output=True); print(len(hechos), "guiones -> INSTALL_base.cpk")
