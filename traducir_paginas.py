"""Traduce TODAS las paginas de dialogo con Google (ja -> en) y las guarda en mt_paginas.json. Corre en TU PC (necesita internet).
Salta lo que ya esta en trad_paginas.json (traducido a mano). Se puede cortar con Ctrl+C: la proxima vez sigue donde quedo.
Uso (en la carpeta traductor_psp):
   python traducir_paginas.py --limite 100        prueba
   python traducir_paginas.py --limite 4000       tanda grande (repite hasta que diga 'Pendientes: 0')
   Opciones: --hilos 3  --pausa 0.6  --simulado (sin internet)  --cpk ..\\INSTALL.cpk (el ORIGINAL, solo si falta install\\script)"""
import argparse, json, os, re, subprocess, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from psp_lib import paginas, cricodecs, indices_cpk, limpiar, pulir, PH, cargar_config

ap = argparse.ArgumentParser()
ap.add_argument("--limite", type=int, default=100); ap.add_argument("--hilos", type=int, default=3)
ap.add_argument("--pausa", type=float, default=0.6); ap.add_argument("--simulado", action="store_true")
ap.add_argument("--cpk", default=os.path.join("..", "INSTALL.cpk"))
a = ap.parse_args(); cfg = cargar_config("config.json"); SAL = "mt_paginas.json"

if not os.path.isdir("install/script"):                      # sacar los guiones del CPK original
    idx = indices_cpk(a.cpk); sc = sorted(i for n, i in idx.items() if n.startswith("script/"))
    subprocess.run([cricodecs(), a.cpk, "-o", "install"] + [x for i in sc for x in ("--index", str(i))], check=True)
manual = json.load(open("trad_paginas.json", encoding="utf-8")) if os.path.exists("trad_paginas.json") else {}
hecho = json.load(open(SAL, encoding="utf-8")) if os.path.exists(SAL) else {}
glos = json.load(open("glosario.json", encoding="utf-8"))
# nombres propios: el glosario manda (se cambian por un nombre falso y se restituyen)
NOMBRES = {jp: en for jp, en in glos.items() if re.fullmatch(r"[ァ-ヶー]{2,5}", jp) and en.isalpha()}
NOMBRES.update({"若さん": "Waka-san", "ワカさん": "Waka-san"})
FALSOS = ["Zara", "Kovi", "Meli", "Tavi", "Nori", "Pelu", "Mako", "Dovi", "Lumi", "Rena", "Sabo", "Tuki", "Vero", "Hami"]

trabajo = []
for f in sorted(os.listdir("install/script"), key=lambda x: (len(x), x)):
    P, _ = paginas(open("install/script/" + f, "rb").read())
    for i, p in enumerate(P):
        if str(i) in manual.get(f, {}) or str(i) in hecho.get(f, {}): continue
        jp = "".join(t["jp"] for t in p["lineas"]).replace("　", " ").replace("…", "...").replace("～", "~")
        if re.search(r"#(Speed|Scale)", jp) or not re.search(r"[぀-ヿ一-鿿]", re.sub(PH, "", jp)): continue   # codigos especiales / sin texto: a mano
        trabajo.append((f, i, jp, p["kind"], len(p["lineas"])))


def mt(texto):
    if a.simulado: return "Sample line, just a test of the fitting system."
    url = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=ja&tl=%s&dt=t&q=%s" % (cfg["idioma"], urllib.parse.quote(texto))
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    for k in range(3):
        try:
            with urllib.request.urlopen(req, timeout=10) as r: return "".join(p[0] for p in json.loads(r.read().decode("utf-8"))[0] if p and p[0])
        except Exception: time.sleep(2 + k * 3)


def traducir(jp):
    src, rep = jp, []
    for x in dict.fromkeys(re.findall(PH, src)): rep.append((x, x))
    for n in sorted(NOMBRES, key=len, reverse=True):
        if n in src: rep.append((n, NOMBRES[n]))
    pares = []
    for k, (orig, fin) in enumerate(rep): src = src.replace(orig, FALSOS[k % len(FALSOS)]); pares.append((FALSOS[k % len(FALSOS)], fin, jp.count(orig)))
    time.sleep(a.pausa); r = mt(src)
    if r is None or any(r.count(f) != c for f, _, c in pares if c): return None
    for f, fin, _ in pares: r = r.replace(f, fin)
    return pulir(limpiar(re.sub(r"\s+", " ", r)).strip())


print(f"Pendientes: {len(trabajo)}. Esta tanda: {min(a.limite, len(trabajo))}{' (SIMULADO)' if a.simulado else ''}. Ctrl+C para parar y guardar.")
n = 0
try:
    with ThreadPoolExecutor(max_workers=max(1, a.hilos)) as ex:
        futs = {ex.submit(traducir, t[2]): t for t in trabajo[: a.limite]}
        for fu in as_completed(futs):
            f, i, *_ = futs[fu]; r = fu.result()
            if not r: continue
            hecho.setdefault(f, {})[str(i)] = r; n += 1
            if n % 200 == 0: json.dump(hecho, open(SAL, "w", encoding="utf-8"), ensure_ascii=False); print("  ", n)
except KeyboardInterrupt: print("Interrumpido: guardando...")
json.dump(hecho, open(SAL, "w", encoding="utf-8"), ensure_ascii=False)
print(f"Listo: {n} paginas nuevas. Pendientes ahora: {len(trabajo) - n}")
