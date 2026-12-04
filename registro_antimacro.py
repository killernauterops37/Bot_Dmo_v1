"""Historial de ventanas antimacro detectadas.

Se guarda en la carpeta "registro_antimacro": un CSV (se abre con Excel) y una
captura JPG de cada aparición.
"""
import csv
import threading
from datetime import datetime
from pathlib import Path

CARPETA = Path(__file__).with_name("registro_antimacro")
RUTA = CARPETA / "antimacro.csv"
CAMPOS = ["id", "inicio", "fin", "duracion_s", "pregunta", "respuesta", "resultado", "telegram", "captura", "captura_respuesta"]
EN_CURSO = "en curso"
RESPUESTA_CORRECTA = "respuesta correcta"

_candado = threading.Lock()


def cargar():
    if not RUTA.exists():
        return []
    try:
        with RUTA.open(encoding="utf-8-sig", newline="") as archivo:
            return [dict(fila) for fila in csv.DictReader(archivo)]
    except (OSError, csv.Error):
        return []


def _guardar(filas):
    CARPETA.mkdir(exist_ok=True)
    temporal = RUTA.with_suffix(".tmp")
    with temporal.open("w", encoding="utf-8-sig", newline="") as archivo:
        escritor = csv.DictWriter(archivo, fieldnames=CAMPOS, extrasaction="ignore")
        escritor.writeheader()
        escritor.writerows(filas)
    temporal.replace(RUTA)


def _actualizar(id_, **cambios):
    with _candado:
        filas = cargar()
        for fila in filas:
            if fila["id"] == id_:
                fila.update({k: str(v) for k, v in cambios.items()})
        _guardar(filas)


def nuevo(imagen, pregunta):
    """Registra una aparición; devuelve su id."""
    ahora = datetime.now()
    id_ = ahora.strftime("%Y%m%d_%H%M%S")
    captura = ""
    with _candado:
        CARPETA.mkdir(exist_ok=True)
        if imagen is not None:
            captura = f"{id_}.jpg"
            try:
                imagen.convert("RGB").save(CARPETA / captura, quality=80)
            except OSError:
                captura = ""
        filas = cargar()
        filas.append({"id": id_, "inicio": ahora.strftime("%Y-%m-%d %H:%M:%S"), "fin": "", "duracion_s": "",
                      "pregunta": pregunta or "", "resultado": EN_CURSO, "telegram": "", "captura": captura})
        _guardar(filas)
    return id_


def marcar_telegram(id_, estado):
    _actualizar(id_, telegram=estado)


def guardar_respuesta(id_, respuesta):
    """Guarda la respuesta proporcionada por el usuario para una aparición."""
    _actualizar(id_, respuesta=respuesta.strip())


def cerrar(id_, resultado):
    fila = next((f for f in cargar() if f["id"] == id_), None)
    if fila is None:
        return
    fin = datetime.now()
    try:
        duracion = round((fin - datetime.strptime(fila["inicio"], "%Y-%m-%d %H:%M:%S")).total_seconds())
    except ValueError:
        duracion = ""
    _actualizar(id_, fin=fin.strftime("%Y-%m-%d %H:%M:%S"), duracion_s=duracion, resultado=resultado)


def cerrar_pendientes(resultado="sin cierre (el panel se cerró)"):
    """Al abrir el panel: las apariciones que quedaron "en curso" ya no se pueden seguir."""
    with _candado:
        filas = cargar()
        cambiado = False
        for fila in filas:
            if fila["resultado"] == EN_CURSO:
                fila["resultado"] = resultado
                cambiado = True
        if cambiado:
            _guardar(filas)


def marcar_correcta(id_, imagen=None):
    """El juego confirmó la respuesta ("The Tamer answered to macro protector normally").

    Guarda la captura de la confirmación junto a la del antimacro y cierra la aparición.
    """
    captura = ""
    if imagen is not None:
        captura = f"{id_}_respuesta.jpg"
        try:
            CARPETA.mkdir(exist_ok=True)
            imagen.convert("RGB").save(CARPETA / captura, quality=80)
        except OSError:
            captura = ""
    fila = next((f for f in cargar() if f["id"] == id_), None)
    if fila is None:
        return
    if not fila["fin"]:
        cerrar(id_, RESPUESTA_CORRECTA)
    _actualizar(id_, resultado=RESPUESTA_CORRECTA, **({"captura_respuesta": captura} if captura else {}))