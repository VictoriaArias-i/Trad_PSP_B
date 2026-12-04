"""Reemplaza INSTALL.cpk dentro de un ISO de PSP SIN programas externos (solo Python).
No toca el ISO original: crea una copia nueva.

Uso:
   python reemplazar_iso.py ISO_ORIGINAL.iso INSTALL_NUEVO.cpk [SALIDA.iso]
Ejemplo (en la carpeta parche):
   python reemplazar_iso.py "juego.iso" INSTALL.cpk juego_en.iso

Como funciona: el archivo nuevo se agrega al FINAL del ISO y se cambia la entrada de INSTALL.cpk en el directorio
(posicion y tamano), igual que hace cualquier editor de ISO. El archivo viejo queda como espacio sin usar.
Al final comprueba que el ISO nuevo contiene el CPK nuevo byte a byte."""
import hashlib, os, shutil, struct, sys

SEC = 2048
RUTA = ["PSP_GAME", "USRDIR"]
NOMBRE = "INSTALL.CPK"


def limpio(n, joliet):
    n = n.decode("utf-16-be" if joliet else "latin1")
    return n.split(";")[0].upper().rstrip(".")


def registros(f, lba, size, joliet):
    """lista de (posicion del registro en el archivo, nombre, lba, size, es_carpeta)"""
    f.seek(lba * SEC); datos = f.read(size); out = []; o = 0
    while o < len(datos):
        n = datos[o]
        if n == 0:                                   # relleno hasta el final del sector
            o = (o // SEC + 1) * SEC; continue
        r, pos = datos[o:o + n], lba * SEC + o
        o += n
        nombre = r[33:33 + r[32]]
        if nombre in (b"\0", b"\1"): continue         # "." y ".."
        out.append((pos, nombre, struct.unpack_from("<I", r, 2)[0], struct.unpack_from("<I", r, 10)[0], bool(r[25] & 2)))
    return out


def buscar(f, raiz, joliet):
    """-> posicion del registro de INSTALL.CPK dentro de ese arbol, o None"""
    lba, size = raiz
    for carpeta in RUTA:
        for pos, nom, l, s, dir_ in registros(f, lba, size, joliet):
            if dir_ and limpio(nom, joliet) == carpeta: lba, size = l, s; break
        else: return None
    for pos, nom, l, s, dir_ in registros(f, lba, size, joliet):
        if not dir_ and limpio(nom, joliet) == NOMBRE: return pos, l, s
    return None


def descriptores(f):
    """volume descriptors: (posicion, tipo, raiz(lba,size), joliet)"""
    out = []; n = 16
    while True:
        f.seek(n * SEC); d = f.read(SEC)
        if len(d) < SEC or d[1:6] != b"CD001": break
        t = d[0]
        if t == 255: break
        if t in (1, 2):
            raiz = (struct.unpack_from("<I", d, 156 + 2)[0], struct.unpack_from("<I", d, 156 + 10)[0])
            joliet = t == 2 and d[88:91] in (b"%/@", b"%/C", b"%/E")
            out.append((n * SEC, t, raiz, joliet))
        n += 1
    return out


def sha(f, pos, size):
    h = hashlib.sha1(); f.seek(pos); falta = size
    while falta:
        b = f.read(min(1 << 20, falta)); h.update(b); falta -= len(b)
    return h.hexdigest()


def main(iso, cpk, salida):
    if os.path.abspath(iso) == os.path.abspath(salida): sys.exit("La salida tiene que ser otro archivo (el original no se toca).")
    nuevo = os.path.getsize(cpk)
    print("Copiando el ISO (1 GB, tarda un poco)..."); shutil.copyfile(iso, salida)
    with open(salida, "r+b") as f:
        vds = descriptores(f)
        if not vds: sys.exit("Esto no parece un ISO9660.")
        total = os.path.getsize(salida)
        if total % SEC: f.seek(0, 2); f.write(b"\0" * (SEC - total % SEC)); total = f.tell()
        lba_nuevo = total // SEC
        # ubicar INSTALL.CPK en cada arbol (ISO9660 y Joliet, si hay) ANTES de escribir nada
        hallados = []
        for pos, t, raiz, joliet in vds:
            r = buscar(f, raiz, joliet)
            if r: hallados.append(r)
            print("  arbol", "Joliet" if joliet else "ISO9660", "->", "INSTALL.CPK encontrado" if r else "sin INSTALL.CPK")
        if not hallados: sys.exit("No encuentro PSP_GAME/USRDIR/INSTALL.CPK dentro del ISO.")
        print("INSTALL.cpk original: %d bytes | nuevo: %d bytes" % (hallados[0][2], nuevo))
        # agregar el CPK nuevo al final
        f.seek(0, 2)
        with open(cpk, "rb") as g: shutil.copyfileobj(g, f, 1 << 20)
        if nuevo % SEC: f.write(b"\0" * (SEC - nuevo % SEC))
        sectores = f.tell() // SEC
        # apuntar la entrada del directorio al archivo nuevo (valores en little y big endian)
        for pos, l, s in hallados:
            f.seek(pos + 2); f.write(struct.pack("<I", lba_nuevo) + struct.pack(">I", lba_nuevo) + struct.pack("<I", nuevo) + struct.pack(">I", nuevo))
        # tamano del volumen en los descriptores
        for pos, t, raiz, joliet in vds:
            f.seek(pos + 80); f.write(struct.pack("<I", sectores) + struct.pack(">I", sectores))
    # verificacion con el ISO nuevo, leido desde cero
    h_cpk = hashlib.sha1(open(cpk, "rb").read()).hexdigest()
    with open(salida, "rb") as f:
        for pos, t, raiz, joliet in descriptores(f):
            r = buscar(f, raiz, joliet)
            assert r and r[2] == nuevo, "el tamano no coincide"
            assert sha(f, r[1] * SEC, nuevo) == h_cpk, "el contenido no coincide"
        f.seek(16 * SEC + 80); assert struct.unpack("<I", f.read(4))[0] == os.path.getsize(salida) // SEC, "tamano del volumen"
    print("LISTO ->", salida, "(verificado: contiene el INSTALL.cpk nuevo)")


if __name__ == "__main__":
    if len(sys.argv) < 3: sys.exit(__doc__)
    iso, cpk = sys.argv[1], sys.argv[2]
    main(iso, cpk, sys.argv[3] if len(sys.argv) > 3 else os.path.splitext(iso)[0] + "_nuevo.iso")
