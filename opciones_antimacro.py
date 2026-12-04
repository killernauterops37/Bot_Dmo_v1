"""Localiza las opciones (botones) de la ventana "Anti-macro On" y lee su texto.

Se ancla en el título de la ventana y busca los botones azules por su borde superior
brillante; el texto blanco de cada botón se lee por separado con el OCR.
"""
from PIL import Image, ImageOps  # noqa: F401  (Image se usa para el lienzo)

from leer_nombres import leer, leer_lineas, normalizar

# Desde el título, dónde están los botones (píxeles, pantalla 1920×1080).
ZONA_BOTONES = (-230, 350, 230, 500)  # (izq, arriba, der, abajo) respecto al centro del título
ALTO_BOTON = 30


def _titulo(imagen):
    """Centro (x, y) del título "Anti-macro On", o None."""
    for linea in leer_lineas(imagen, escala=1.0):
        # El título exacto es "Anti-macro On" (así no cuenta, p. ej., el registro del panel).
        texto = normalizar(" ".join(palabra for palabra, _, _ in linea))
        if "antimacroon" in texto:
            return next((x, y) for palabra, x, y in linea if "antimacro" in normalizar(palabra))
    return None


def _es_borde(pixel):
    r, g, b = pixel
    return b >= 140 and g >= 95 and r <= 90 and b - r >= 90


def _bordes(imagen, zona):
    """Segmentos horizontales del borde brillante de los botones: (x0, x1, y)."""
    x0, y0, x1, y1 = zona
    px = imagen.load()
    segmentos = []
    for y in range(y0, y1):
        x = x0
        while x < x1:
            if _es_borde(px[x, y]):
                inicio = x
                huecos = 0
                while x < x1 and huecos <= 3:
                    huecos = 0 if _es_borde(px[x, y]) else huecos + 1
                    x += 1
                fin = x - huecos
                if 60 <= fin - inicio <= 160:
                    segmentos.append((inicio, fin, y))
            x += 1
    # Varias filas seguidas del mismo borde: quedarse con la primera de cada botón.
    botones = []
    for seg in sorted(segmentos, key=lambda s: (s[2], s[0])):
        if not any(abs(seg[0] - b[0]) < 20 and 0 <= seg[2] - b[2] < ALTO_BOTON for b in botones):
            botones.append(seg)
    return botones


# (copias, separación, escala) que se prueban en orden. El OCR de Windows no lee bien un
# carácter suelto ("1", "6"): repetirlo varias veces lo convierte en una "palabra" legible.
VARIANTES = [(1, 0, 3), (3, 12, 3), (3, 12, 2), (5, 20, 3), (3, 30, 3), (5, 20, 2), (3, 30, 4)]


def _repetido(texto, copias):
    """Si `texto` es la misma cosa repetida `copias` veces, devuelve una copia; si no, None."""
    texto = texto.strip()
    if not texto:
        return None
    if copias == 1:
        return texto
    palabras = texto.split()
    if len(palabras) % copias == 0:
        trozo = palabras[: len(palabras) // copias]
        if palabras == trozo * copias:
            return " ".join(trozo)
    junto = "".join(palabras)
    if len(junto) % copias == 0 and junto == junto[: len(junto) // copias] * copias:
        return junto[: len(junto) // copias]
    return None


def leer_boton(imagen, caja):
    """Texto blanco de un botón, o "" si no se pudo leer."""
    gris = imagen.crop(caja).convert("L")
    letras = ImageOps.invert(gris.point(lambda v: 255 if v >= 150 else 0))  # negro sobre blanco
    borde = ImageOps.invert(letras).getbbox()
    if borde is None:
        return ""
    letras = letras.crop(borde)
    w, h = letras.size
    for copias, separacion, escala in VARIANTES:
        lienzo = Image.new("L", (w * copias + separacion * (copias - 1) + 60, h + 40), 255)
        for k in range(copias):
            lienzo.paste(letras, (30 + k * (w + separacion), 20))
        texto = _repetido(leer(lienzo.convert("RGB"), escala=escala), copias)
        if texto:
            return texto
    return ""


def opciones(imagen):
    """Lista de (texto, (x, y)) de cada botón, en orden de lectura; [] si no hay ventana."""
    imagen = imagen.convert("RGB")
    titulo = _titulo(imagen)
    if titulo is None:
        return []
    tx, ty = titulo
    ancho, alto = imagen.size
    zona = (max(0, int(tx + ZONA_BOTONES[0])), max(0, int(ty + ZONA_BOTONES[1])),
            min(ancho, int(tx + ZONA_BOTONES[2])), min(alto, int(ty + ZONA_BOTONES[3])))
    resultado = []
    for x0, x1, y in _bordes(imagen, zona):
        caja = (x0 + 4, y + 3, x1 - 4, y + ALTO_BOTON - 3)
        # Aunque no se lea el texto, el botón cuenta: se puede elegir por posición.
        resultado.append((leer_boton(imagen, caja), ((x0 + x1) // 2, y + ALTO_BOTON // 2)))
    return resultado


def recorte_ventana(imagen):
    """La ventana del antimacro recortada (para mandarla por Telegram), o None."""
    titulo = _titulo(imagen)
    if titulo is None:
        return None
    tx, ty = titulo
    return imagen.crop((max(0, int(tx - 220)), max(0, int(ty - 20)),
                        min(imagen.width, int(tx + 230)), min(imagen.height, int(ty + 490))))
