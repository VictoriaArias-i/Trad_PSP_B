# Game Script Translation Suite (JP -> EN) - PSP / CRI CPK + STCM2L

Herramientas para extraer, traducir por **paginas de dialogo**, ajustar al ancho de pantalla e inyectar el texto de juegos de PSP cuyo guion esta en un contenedor CPK en formato STCM2L (texto Shift-JIS/cp932).

---

## ⚠️ Aviso Legal / Legal Disclaimer

1. **Sin assets propietarios:** este repositorio **NO contiene ni distribuye** ISOs, CPK, EBOOT, guiones extraidos, textos del juego ni imagenes.
2. **Uso personal y educativo:** investigacion y aprendizaje sobre estructuras de datos de videojuegos.
3. **Responsabilidad del usuario:** extrae tus propios archivos a partir de tu copia adquirida legalmente.
4. **Propiedad intelectual:** marcas, personajes y dialogos pertenecen a sus desarrolladores y distribuidores oficiales.

---

## Requisitos
* Python 3.8-3.13 y `pip install cricodecs` (para leer y reconstruir el CPK; con Python mas nuevo puede no haber binarios listos).
* Tu copia legal del juego y el CPK que contiene la carpeta `script/`.
* Un emulador de PSP para probar.

## Flujo
1. **Extraer** los guiones del CPK original a `install/script` (`cricodecs file.cpk -o install --index N ...`).
2. **Glosario propio** (`glosario.json`, ver `glosario.example.json`): nombres, titulos y opciones ya traducidos. `python base_glosario.py ..\INSTALL.cpk` -> `INSTALL_base.cpk`.
3. **Traducir** con `python traducir_paginas.py --limite 4000` (Google; repetir hasta `Pendientes: 0`) -> `mt_paginas.json`. Lo escrito a mano en `trad_paginas.json` (`{guion: {pagina: texto}}`) tiene prioridad.
4. **Construir** `python construir_paginas.py INSTALL_base.cpk salida.cpk`. Genera `informe_paginas.txt` con paginas que no caben.
5. **Reemplazar en la ISO** `python reemplazar_iso.py juego.iso salida.cpk juego_en.iso` (agrega el CPK al final y corrige el directorio).

## Hallazgos tecnicos
* Cada frase es un bloque `[0][n][1][L]` + texto + ceros; una orden la apunta con un puntero absoluto. Se reinserta dentro del hueco o se **anexa al final** del guion cambiando el puntero (el juego lo acepta).
* Una **pagina** = 1 a 3 lineas de dialogo seguidas. No hay salto de linea automatico: el programa corta el ingles por palabras y reparte entre los bloques.
* `#Scale[x]` al inicio de cada linea achica el texto (0.8, 0.7, 0.6, 0.5); la fuente del juego usa ancho fijo por letra.
* La caja de opciones se dimensiona por los bytes del texto original; el ingles necesita `#Scale[0.7]`.
* Codigos de texto: `#Name[n]`, `#Scale[x]`, `#Speed[n]` (se respetan al traducir).
* Textos fuera del CPK (menus, ingreso de nombre) pueden estar en el EBOOT cifrado: fuera de alcance de estas herramientas.
