"""Libreria comun (no hace falta ejecutarla). Lee y escribe el texto de guiones STCM2L (PSP) dentro de un CPK.

Como esta guardado el texto (comprobado en los 140 archivos de INSTALL.cpk / script):
  - Cada frase es un bloque  [0][n][1][L] + texto cp932 + ceros   (L = bytes del bloque, n = L/4)
  - Una orden del guion apunta a ese bloque con un puntero (posicion absoluta en el archivo) seguido de FF000000 FF000000.
  - La orden que lo contiene (flag, codigo) dice que clase de texto es (ver CLASE).
"""
import bisect, json, os, re, shutil, string, struct, subprocess, sys, unicodedata

NEG = 0xFF000000
PH = r"(#Name\[\d+\]|#Speed\[[\d.]+\]|#Scale\[[\d.]+\])"      # codigos del juego: no se tocan

# (flag, codigo de la orden) -> clase de texto. Todo lo que no este aqui es interno del juego y NO se toca.
CLASE = {(1, 796): "dialogo", (0, 210): "dialogo", (0, 223): "nombre", (0, 430): "nombre",
         (0, 216): "titulo", (0, 231): "opcion", (1, 67884): "opcion"}
# textos internos (etiquetas del motor): traducirlos romperia el juego
INTERNO = re.compile(r"^(選択肢[０-９0-9]+|色変化判定|処理開始.*|end_.*|ルート)$")

# Medido en PPSSPP: una letra ASCII mide ~24.8 px a escala 1 (un kana ~29). El texto NO se parte solo: manda el ancho en pantalla.
# ancho_caja / ancho_narr = px utiles por linea (caja de dialogo ~500 px; narracion sin caja, mas ancha). #Scale[x] achica la letra.
CONFIG0 = {"idioma": "en", "px_char": 24.8, "ancho_caja": 480, "ancho_narr": 760, "escalas": [0.8, 0.7, 0.6, 0.5]}


def cargar_config(ruta="config.json"):
    c = dict(CONFIG0)
    if os.path.exists(ruta): c.update(json.load(open(ruta, encoding="utf-8")))
    return c


def presupuesto(e, cfg):
    """bytes que puede ocupar un texto de una sola linea (nombres, titulos, opciones: solo dentro del hueco)"""
    return e["presupuesto"]


# ---------------- lectura del guion ----------------
def _w(d, o): return struct.unpack_from("<I", d, o)[0]


def registros(d):
    """Parte la zona de codigo en ordenes: lista de (inicio, flag, codigo, tamano). None si no encaja."""
    fin = d.find(b"EXPORT_DATA") - 12
    o = d.find(b"CODE_START_") + 12
    if fin < 0 or o < 12: return None
    R = []
    while o + 16 <= fin:
        size = _w(d, o + 12)
        if not 16 <= size <= 0x4000 or o + size > fin: break
        R.append((o, _w(d, o), _w(d, o + 4), size)); o += size
    return R if fin - o < 16 else None


def textos(d):
    """Todos los bloques de texto de un guion. Cada uno: dict(off, size, jp, ptrs, clase)
    off = donde empieza el texto, size = bytes del bloque (incluye ceros), ptrs = posiciones de los punteros que lo apuntan."""
    n = len(d) // 4
    W = struct.unpack_from("<%dI" % n, d)
    R = registros(d) or []
    starts = [r[0] for r in R]
    por_bloque = {}
    for i in range(n - 2):
        if W[i + 1] == NEG and W[i + 2] == NEG:
            t = W[i]
            if t % 4 or t < 0x200 or t + 16 > len(d): continue
            z0, k, uno, L = W[t // 4: t // 4 + 4]
            if z0 or uno != 1 or L != k * 4 or not 4 <= L <= 2048 or t + 16 + L > len(d): continue
            por_bloque.setdefault(t, []).append(i * 4)
    out = []
    for t, ptrs in sorted(por_bloque.items()):
        L = _w(d, t + 12)
        blk = d[t + 16: t + 16 + L]
        z = blk.find(b"\0")
        if z <= 0 or blk[z:].strip(b"\0"): continue
        try: jp = blk[:z].decode("cp932")
        except UnicodeDecodeError: continue
        i = bisect.bisect_right(starts, t) - 1
        clase = CLASE.get((R[i][1], R[i][2])) if i >= 0 else None
        if clase and (INTERNO.match(jp) or jp.isascii() or re.fullmatch(PH, jp)): clase = None   # etiquetas, identificadores y #Name[n] solos: internos
        out.append({"off": t + 16, "size": L, "jp": jp, "ptrs": ptrs, "clase": clase})
    return out


def paginas(d):
    """-> (paginas, textos). Pagina = lineas de dialogo seguidas en el guion (1 a 3 lineas, se muestran juntas).
    kind: 'caja' si va con caja de nombre, 'narr' si es narracion sin caja."""
    R = registros(d) or []
    starts = [r[0] for r in R]
    ts = textos(d)
    por = {}
    for t in ts:
        if t["clase"] == "dialogo": por[bisect.bisect_right(starts, t["off"]) - 1] = t
    out, i = [], 0
    while i < len(R):
        if i in por:
            j = i
            while j in por: j += 1
            out.append({"kind": "caja" if i and R[i - 1][2] == 223 else "narr", "lineas": [por[k] for k in range(i, j)]})
            i = j
        else: i += 1
    return out, ts


def glos(t, GL):
    """texto del glosario para un bloque (nombre/titulo/opcion). Las opciones van a escala 0.7: la caja se dimensiona por bytes (~19 px/byte) y la letra inglesa ocupa mas"""
    en = GL[t["jp"]]
    return ("#Scale[0.7]" + en) if t["clase"] == "opcion" else en


def anc(w):
    """ancho en letras: #Name[0] cuenta como 6"""
    return len(re.sub(PH, "xxxxxx", w))


def envolver(t, cap):
    """reparte en lineas de <= cap letras. None si una palabra no cabe sola"""
    lin, act = [], ""
    for p in t.split():
        if anc(p) > cap: return None
        if not act: act = p
        elif anc(act) + 1 + anc(p) <= cap: act += " " + p
        else: lin.append(act); act = p
    if act: lin.append(act)
    return lin or None


def ajuste(texto, n, kind, cfg):
    """elige la letra mas grande con la que el texto cabe en <= n lineas. -> (escala, [lineas]) o None"""
    ancho = cfg["ancho_caja" if kind == "caja" else "ancho_narr"]
    for esc in cfg["escalas"]:
        lin = envolver(texto, int(ancho / (cfg["px_char"] * esc)))
        if lin and len(lin) <= n: return esc, lin
    return None


def lineas_pagina(texto, n, kind, cfg):
    """-> n textos listos para escribir (uno por bloque), o None si no cabe"""
    r = ajuste(texto, n, kind, cfg)
    if not r: return None
    esc, lin = r
    lin = lin + [" "] * (n - len(lin))                 # bloques que sobran: un espacio
    return [("#Scale[%s]" % esc) + l for l in lin]


def leer_puntero(d, p):
    """texto al que apunta el puntero guardado en la posicion p (sirve para verificar)"""
    t = _w(d, p)
    L = _w(d, t + 12)
    blk = d[t + 16: t + 16 + L]
    return blk[:blk.find(b"\0")]


# ---------------- escritura ----------------
def aplicar(d, cambios, anexar=False):
    """d: bytearray del guion. cambios: [(entrada de textos(), bytes nuevos)].
    Si cabe en el hueco original se escribe ahi. Si no y anexar=True, el texto nuevo se agrega al FINAL del archivo
    y se cambia el puntero (nada se desplaza)."""
    r = {"dentro": 0, "anexado": 0, "omitido": 0}
    for e, b in cambios:
        if len(b) <= e["size"] - 1:
            d[e["off"]: e["off"] + e["size"]] = b + b"\0" * (e["size"] - len(b))
            r["dentro"] += 1
        elif anexar:
            while len(d) % 4: d.append(0)
            L = (len(b) + 1 + 3) // 4 * 4
            nuevo = len(d)
            d += struct.pack("<4I", 0, L // 4, 1, L) + b + b"\0" * (L - len(b))
            for p in e["ptrs"]: struct.pack_into("<I", d, p, nuevo)
            r["anexado"] += 1
        else:
            r["omitido"] += 1
    return r


# ---------------- idioma ----------------
SEGUROS = set(string.ascii_letters + string.digits + " ,.!?'-:&%…")


def bytes_t(t):
    return t.encode("cp932")


def quitar_acentos(t):
    t = t.replace("¿", "").replace("¡", "")
    return "".join(c for c in unicodedata.normalize("NFKD", t) if not unicodedata.combining(c))


def limpiar(t):
    return "".join(p if i % 2 else _limpia(p) for i, p in enumerate(re.split(PH, quitar_acentos(t))))


def _limpia(t):
    t = (t.replace("’", "'").replace("‘", "'").replace("“", "'").replace("”", "'")
          .replace('"', "'").replace(";", ",").replace("...", "…").replace("…", "…")
          .replace("(", "").replace(")", "").replace("/", " ").replace("~", "-").replace("—", "-")
          .replace("–", "-").replace("\n", " "))
    return "".join(ch for ch in t if ch in SEGUROS)


def pulir(t):
    """Arregla lo tipico de la traduccion automatica: mayusculas al inicio / tras punto, 'i' -> 'I'."""
    t = re.sub(r"\bi\b", "I", t)
    t = re.sub(r"\bi'(m|ll|ve|d)\b", lambda m: "I'" + m.group(1), t)
    for i, ch in enumerate(t):
        if ch.isalpha(): t = t[:i] + ch.upper() + t[i + 1:]; break
    return re.sub(r"([.!?…][ ]+)([a-z])", lambda m: m.group(1) + m.group(2).upper(), t)


def cargar_guion(ruta):
    return json.load(open(ruta, encoding="utf-8"))


def guardar_guion(g, ruta):
    json.dump(g, open(ruta + ".tmp", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    os.replace(ruta + ".tmp", ruta)


# ---------------- CPK (necesita:  pip install cricodecs) ----------------
def cricodecs():
    exe = shutil.which("cricodecs")
    if not exe:
        for c in (os.path.join(os.path.dirname(sys.executable), "Scripts", "cricodecs.exe"),
                  os.path.join(os.path.dirname(sys.executable), "cricodecs.exe")):
            if os.path.exists(c): exe = c; break
    if not exe: sys.exit("Falta cricodecs. Instalalo con:  pip install cricodecs   (y vuelve a abrir la consola)")
    return exe


def indices_cpk(cpk):
    out = subprocess.run([cricodecs(), cpk, "--list"], capture_output=True, text=True, check=True).stdout
    return {m[2]: int(m[1]) for m in (re.match(r"(\d+): (.+)$", l) for l in out.splitlines()) if m}
