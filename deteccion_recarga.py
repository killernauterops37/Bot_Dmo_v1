"""Detecta si un icono de la barra de skills está en recarga (oscurecido).

Funciona comparando cada casilla con una foto de referencia tomada cuando
todas las skills y pociones estaban listas (botón "Calibrar iconos").
Las posiciones están medidas en una pantalla 1920x1080 y se escalan.
"""
import json
from pathlib import Path

import pyautogui
from PIL import ImageDraw, ImageStat

CARPETA = Path(__file__).parent
RUTA_REFERENCIA = CARPETA / "calibracion_barra.png"
RUTA_DATOS = CARPETA / "calibracion_barra.json"
RUTA_REVISION = CARPETA / "calibracion_revision.png"

BASE = (1920, 1080)
# Zona de la barra completa (en coordenadas de 1920x1080).
ZONA = (905, 912, 1225, 1048)
X_PRIMERA = 915
PASO = 38
FILAS_Y = {"x": 922, "alt": 966, "c": 1010}
LADO = 28

# Casilla de cada tecla: (fila, columna).
CASILLAS = {
    **{f"f{n}": ("x", n - 1) for n in range(1, 9)},
    **{f"alt{n}": ("alt", n - 1) for n in range(1, 9)},
    **{str(n): ("c", n - 1) for n in range(1, 9)},
}

# Un pixel cuenta como "oscurecido" si perdió este brillo respecto a la referencia.
CAIDA_MINIMA = 30
# Si más de esta fracción del icono está oscurecida, se considera en recarga.
FRACCION_CARGA = 0.25
# Una casilla de referencia con tan poca variación se considera vacía.
VARIACION_VACIA = 12

# Variación por debajo de la cual una casilla de la imagen actual está vacía.
VARIACION_VACIA_AHORA = 6
# Si el icono actual se parece menos que esto al de la referencia, es otro icono
# (otro Digimon o la barra cambió): la referencia no sirve para esa casilla.
PARECIDO_MINIMO = 0.6
# Cambio medio de brillo que indica que el icono reaccionó a una pulsación.
CAMBIO_PULSACION = 15

LISTA, CARGA, VACIA, CAMBIO = "lista", "carga", "vacia", "cambio"


def _parecido(a, b):
    """Correlación de brillo entre dos recortes (1 = misma forma, aunque uno esté oscurecido)."""
    n = len(a)
    media_a, media_b = sum(a) / n, sum(b) / n
    cov = sum((x - media_a) * (y - media_b) for x, y in zip(a, b))
    var_a = sum((x - media_a) ** 2 for x in a)
    var_b = sum((y - media_b) ** 2 for y in b)
    if var_a == 0 or var_b == 0:
        return 0.0
    return cov / (var_a * var_b) ** 0.5


def _zona_pantalla():
    ancho, alto = pyautogui.size()
    ex, ey = ancho / BASE[0], alto / BASE[1]
    x0, y0, x1, y1 = ZONA
    return round(x0 * ex), round(y0 * ey), round((x1 - x0) * ex), round((y1 - y0) * ey), ex, ey


def capturar():
    """Captura solo la zona de la barra (rápido)."""
    x, y, w, h, _, _ = _zona_pantalla()
    return pyautogui.screenshot(region=(x, y, w, h)).convert("RGB")


def _caja(tecla, ex, ey, solo_centro=True):
    fila, columna = CASILLAS[tecla]
    x = X_PRIMERA + PASO * columna - ZONA[0]
    y = FILAS_Y[fila] - ZONA[1]
    if solo_centro:
        # Parte superior del icono: evita el borde y el número de cantidad.
        caja = (x + 3, y + 3, x + LADO - 3, y + 15)
    else:
        caja = (x, y, x + LADO, y + LADO)
    x0, y0, x1, y1 = caja
    return round(x0 * ex), round(y0 * ey), round(x1 * ex), round(y1 * ey)


def _brillo(imagen):
    return list(imagen.convert("L").tobytes())


def brillo_casilla(imagen, tecla):
    """Brillo de la parte superior del icono de una tecla en una captura de la barra."""
    if imagen is None or tecla not in CASILLAS:
        return None
    _, _, _, _, ex, ey = _zona_pantalla()
    return _brillo(imagen.crop(_caja(tecla, ex, ey)))


def reacciono(antes, despues):
    """True si el icono cambió lo bastante tras pulsar (entró en recarga)."""
    if not antes or not despues or len(antes) != len(despues):
        return False
    diferencia = sum(abs(a - b) for a, b in zip(antes, despues)) / len(antes)
    oscuros = sum(1 for a, b in zip(antes, despues) if a - b >= CAIDA_MINIMA) / len(antes)
    return diferencia >= CAMBIO_PULSACION or oscuros >= FRACCION_CARGA


class Detector:
    def __init__(self):
        self.referencia = None
        self.vacias = set()
        self.cargar()

    @property
    def calibrado(self):
        return self.referencia is not None

    def cargar(self):
        self.referencia = None
        self.vacias = set()
        if not (RUTA_REFERENCIA.exists() and RUTA_DATOS.exists()):
            return
        try:
            datos = json.loads(RUTA_DATOS.read_text(encoding="utf-8"))
            if tuple(datos.get("pantalla", ())) != tuple(pyautogui.size()):
                return  # Calibración de otra resolución: no sirve.
            from PIL import Image
            self.referencia = Image.open(RUTA_REFERENCIA).convert("RGB")
            self.vacias = set(datos.get("vacias", []))
        except (OSError, ValueError):
            self.referencia = None

    def calibrar(self):
        """Guarda la barra actual como referencia. Todo debe estar listo."""
        imagen = capturar()
        _, _, _, _, ex, ey = _zona_pantalla()
        vacias = []
        for tecla in CASILLAS:
            recorte = imagen.crop(_caja(tecla, ex, ey))
            if ImageStat.Stat(recorte.convert("L")).stddev[0] < VARIACION_VACIA:
                vacias.append(tecla)
        imagen.save(RUTA_REFERENCIA)
        RUTA_DATOS.write_text(json.dumps({"pantalla": list(pyautogui.size()), "vacias": vacias}), encoding="utf-8")
        # Imagen para revisar a ojo que los cuadros caen sobre los iconos.
        revision = imagen.copy()
        dibujo = ImageDraw.Draw(revision)
        for tecla in CASILLAS:
            color = (120, 120, 120) if tecla in vacias else (255, 0, 255)
            dibujo.rectangle(_caja(tecla, ex, ey, solo_centro=False), outline=color)
        revision.resize((revision.width * 3, revision.height * 3)).save(RUTA_REVISION)
        self.cargar()
        return vacias

    def estados(self, teclas, imagen=None):
        """Devuelve {tecla: "lista" | "carga" | "vacia" | "cambio"}; vacío si no hay calibración.

        "cambio" = el icono no es el de la calibración: no se sabe si está en recarga.
        """
        referencia = self.referencia
        if referencia is None:
            return {}
        imagen = imagen or capturar()
        if imagen.size != referencia.size:
            return {}
        _, _, _, _, ex, ey = _zona_pantalla()
        resultado = {}
        for tecla in teclas:
            if tecla not in CASILLAS:
                continue
            caja = _caja(tecla, ex, ey)
            recorte = imagen.crop(caja)
            if ImageStat.Stat(recorte.convert("L")).stddev[0] < VARIACION_VACIA_AHORA:
                resultado[tecla] = VACIA
                continue
            if tecla in self.vacias:
                resultado[tecla] = CAMBIO  # Estaba vacía al calibrar y ahora tiene icono.
                continue
            ahora = _brillo(recorte)
            antes = _brillo(referencia.crop(caja))
            if _parecido(ahora, antes) < PARECIDO_MINIMO:
                resultado[tecla] = CAMBIO
                continue
            oscuros = sum(1 for a, b in zip(ahora, antes) if b - a >= CAIDA_MINIMA)
            resultado[tecla] = CARGA if oscuros / max(1, len(ahora)) >= FRACCION_CARGA else LISTA
        return resultado
