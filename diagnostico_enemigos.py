"""Diagnóstico visual: localiza los nombres de enemigos (texto rojo/salmón) en la zona de juego.

detectar_etiquetas() devuelve las cajas ordenadas de la más cercana al personaje a la más lejana.
"""
import time
from collections import deque
from pathlib import Path

import pyautogui
from PIL import ImageChops, ImageDraw

# Zona de juego (fracciones de pantalla): sin barras de estado, chat, minimapa ni barra de skills.
ZONA = (0.14, 0.065, 0.88, 0.74)
# Dónde está el personaje en pantalla (la cámara lo deja centrado).
PERSONAJE = (0.5, 0.55)
# El nombre sale encima del enemigo: el cuerpo está un poco más abajo.
BAJO_NOMBRE = 0.045
PERSPECTIVA = 2.0  # cuánto pesa la distancia hacia arriba de la pantalla (más lejos en el juego)
ESCALA = 4  # se agrupa en bloques de 4×4 píxeles para ir rápido

# Colores de los nombres: rojo (255,125,125) y salmón (255,175,175).
# Ambos tienen el rojo alto y verde≈azul; así no cuentan flores rojas, barras naranjas ni el fondo.
ROJO_MIN = 190
VERDE_MIN, VERDE_MAX = 85, 205
DIFERENCIA_MIN = 45     # rojo - verde y rojo - azul
VERDE_AZUL_MAX = 18     # |verde - azul|: en los nombres casi 0; en las flores rojas/rosas 25-35
PROPORCION_MIN = 2.5    # un nombre es mucho más ancho que alto; una flor no
ANCHO_MIN = 12          # en bloques de 4 px (~48 px): nombres de 5 letras en adelante
RELLENO_MIN = 0.20      # fracción de la caja ocupada por letras: nombres 0.37-0.70, flores ~0.05
UNION = 5               # bloques de separación que aún cuentan como el mismo nombre
# Zona (fracciones) del cartel con el nombre propio, justo encima del personaje.
NOMBRE_PROPIO = (0.46, 0.38, 0.60, 0.47)


def _umbral(canal, prueba):
    return canal.point(lambda v: 255 if prueba(v) else 0)


def mascara_texto(imagen):
    """Imagen L con 255 donde el píxel tiene el color de un nombre de enemigo."""
    r, g, b = imagen.convert("RGB").split()
    pruebas = [
        _umbral(r, lambda v: v >= ROJO_MIN),
        _umbral(g, lambda v: VERDE_MIN <= v <= VERDE_MAX),
        _umbral(ImageChops.subtract(r, g), lambda v: v >= DIFERENCIA_MIN),
        _umbral(ImageChops.subtract(r, b), lambda v: v >= DIFERENCIA_MIN),
        _umbral(ImageChops.difference(g, b), lambda v: v <= VERDE_AZUL_MAX),
    ]
    mascara = pruebas[0]
    for prueba in pruebas[1:]:
        mascara = ImageChops.multiply(mascara, prueba)
    return mascara


def distancia_al_personaje(caja, tamano):
    ancho, alto = tamano
    x0, _, x1, y1 = caja
    cx, cy = (x0 + x1) / 2, y1 + alto * BAJO_NOMBRE
    px, py = ancho * PERSONAJE[0], alto * PERSONAJE[1]
    dy = cy - py
    if dy < 0:
        # La cámara está inclinada: lo que sale más arriba está mucho más lejos en el mapa.
        dy *= PERSPECTIVA
    return ((cx - px) ** 2 + dy ** 2) ** 0.5


def detectar_etiquetas(imagen):
    """Cajas (x0, y0, x1, y1) de los nombres de enemigos, de la más cercana a la más lejana."""
    ancho, alto = imagen.size
    zx0, zy0, zx1, zy1 = int(ancho * ZONA[0]), int(alto * ZONA[1]), int(ancho * ZONA[2]), int(alto * ZONA[3])
    zona = imagen.crop((zx0, zy0, zx1, zy1))
    # Cada bloque de 4×4 cuenta si tiene al menos 2 píxeles del color (media ≥ 2/16 de 255).
    reducida = mascara_texto(zona).reduce(ESCALA)
    w, _ = reducida.size
    mascara = {(i % w, i // w) for i, v in enumerate(reducida.tobytes()) if v >= 32}

    # Unir las letras de un mismo nombre (sin depender de la fuente).
    expandida = set()
    for x, y in mascara:
        for dx in range(-UNION, UNION + 1):
            for dy in range(-1, 2):
                expandida.add((x + dx, y + dy))

    cajas = []
    while expandida:
        cola = deque([expandida.pop()])
        xs, ys = [], []
        while cola:
            x, y = cola.popleft()
            if (x, y) in mascara:  # la caja abarca solo las letras, no el margen de unión
                xs.append(x)
                ys.append(y)
            for vecino in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                if vecino in expandida:
                    expandida.remove(vecino)
                    cola.append(vecino)
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        # Tamaño de un nombre: de ~5 letras ("Agumon") a uno largo; 1 línea de alto.
        ancho_caja, alto_caja = x1 - x0 + 1, y1 - y0 + 1
        if not (ANCHO_MIN <= ancho_caja <= 96 and 2 <= alto_caja <= 11
                and ancho_caja >= alto_caja * PROPORCION_MIN):
            continue
        # Las letras llenan buena parte de la caja; unas hojas sueltas, no.
        relleno = sum(1 for x, y in mascara if x0 <= x <= x1 and y0 <= y <= y1) / (ancho_caja * alto_caja)
        if relleno < RELLENO_MIN:
            continue
        caja = (zx0 + x0 * ESCALA, zy0 + y0 * ESCALA, zx0 + (x1 + 1) * ESCALA, zy0 + (y1 + 1) * ESCALA)
        if not _es_nombre_propio(caja, imagen.size):
            cajas.append(caja)
    cajas.sort(key=lambda caja: distancia_al_personaje(caja, imagen.size))
    return cajas


def _es_nombre_propio(caja, tamano):
    """El nombre del tamer/Digimon propio (encima del personaje) no es un enemigo."""
    ancho, alto = tamano
    cx, cy = (caja[0] + caja[2]) / 2 / ancho, (caja[1] + caja[3]) / 2 / alto
    x0, y0, x1, y1 = NOMBRE_PROPIO
    return x0 <= cx <= x1 and y0 <= cy <= y1


def main():
    print("Vuelve al juego en 4 segundos; se guardará una imagen de diagnóstico.")
    time.sleep(4)
    imagen = pyautogui.screenshot().convert("RGB")
    cajas = detectar_etiquetas(imagen)
    dibujo = ImageDraw.Draw(imagen)
    for orden, caja in enumerate(cajas, 1):
        # La más cercana en verde, el resto en amarillo; el número es la prioridad.
        dibujo.rectangle(caja, outline="lime" if orden == 1 else "yellow", width=3)
        dibujo.text((caja[0], caja[1] - 14), str(orden), fill="lime" if orden == 1 else "yellow")
    ruta = Path(__file__).with_name("diagnostico_enemigos.png")
    imagen.save(ruta)
    print(f"Se marcaron {len(cajas)} posibles etiquetas en {ruta.name} (1 = la más cercana).")


if __name__ == "__main__":
    main()
