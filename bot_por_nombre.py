"""Modo de búsqueda de un Digimon por su nombre visible."""
import time
from difflib import SequenceMatcher

import pyautogui
from PIL import ImageOps

from bot_dmo import juego_activo
from leer_nombres import leer, normalizar

MAX_ETIQUETAS = 8      # nombres en pantalla que se leen por búsqueda (los más cercanos)
MARGEN_ETIQUETA = 6    # píxeles alrededor del nombre al recortarlo para el OCR
BAJO_ETIQUETA = 0.045  # el cuerpo del enemigo está esta fracción de pantalla bajo su nombre


def nombre_objetivo(imagen):
    ancho, alto = imagen.size
    return leer(imagen.crop((int(ancho * .426), int(alto * .020), int(ancho * .513), int(alto * .047))))


def coincide_nombre(buscado, observado):
    if not observado:
        return False
    if buscado in observado:
        return True
    # Permite errores pequeños de escritura u OCR sin comparar nombres cortos.
    if len(buscado) < 5:
        return False
    longitud = len(buscado)
    return any(SequenceMatcher(None, buscado, observado[i:i+n]).ratio() >= .90
               for n in range(max(5, longitud-2), longitud+3)
               for i in range(max(1, len(observado)-n+1)))


def coincide_etiqueta(buscado, observado):
    """Como coincide_nombre, pero acepta un nombre cortado (tapado o en el borde): "mushro"."""
    return coincide_nombre(buscado, observado) or (len(observado) >= 6 and buscado.startswith(observado))


def leer_etiqueta(imagen, caja):
    """OCR de un nombre sobre la máscara de color (letras negras sobre blanco): mucho más fiable."""
    from diagnostico_enemigos import mascara_texto
    x0, y0, x1, y1 = caja
    recorte = imagen.crop((max(0, x0 - MARGEN_ETIQUETA), max(0, y0 - MARGEN_ETIQUETA),
                           min(imagen.width, x1 + MARGEN_ETIQUETA), min(imagen.height, y1 + MARGEN_ETIQUETA)))
    return normalizar(leer(ImageOps.invert(mascara_texto(recorte)).convert("RGB")))


def misma_caja(a, b, tolerancia=40):
    return abs((a[0] + a[2]) - (b[0] + b[2])) / 2 <= tolerancia and abs(a[3] - b[3]) <= tolerancia


def buscar_en_pantalla(imagen, nombres, descartadas):
    """El enemigo buscado más cercano al personaje: (caja, texto leído) o None.

    `descartadas` son cajas en las que ya se hizo clic sin conseguir seleccionarlo.
    """
    from diagnostico_enemigos import detectar_etiquetas
    from vigilancia import tapar_ventanas_propias
    imagen = tapar_ventanas_propias(imagen)  # que el panel del bot no cuente
    for caja in detectar_etiquetas(imagen)[:MAX_ETIQUETAS]:
        if any(misma_caja(caja, otra) for otra in descartadas):
            continue
        texto = leer_etiqueta(imagen, caja)
        if any(coincide_etiqueta(nombre, texto) for nombre in nombres):
            return caja, texto
    return None


def clic_en_enemigo(caja, detener):
    """Clic sobre el cuerpo del enemigo (un poco por debajo de su nombre) para seleccionarlo."""
    if detener() or not juego_activo():
        return False
    _, alto = pyautogui.size()
    x0, _, x1, y1 = caja
    pyautogui.click((x0 + x1) // 2, min(alto - 1, y1 + round(alto * BAJO_ETIQUETA)))
    return True


def girar_camara(detener):
    if detener() or not juego_activo():
        return
    ancho, alto = pyautogui.size()
    x, y = ancho // 2, alto // 2
    pyautogui.moveTo(x, y)
    pyautogui.mouseDown(button="right")
    try:
        if not detener() and juego_activo():
            pyautogui.moveRel(round(ancho * .07), 0, duration=.4)
    finally:
        pyautogui.mouseUp(button="right")


# Si hay una poción para ese recurso, el bot solo se pausa por debajo de esto.
HP_EMERGENCIA, DS_EMERGENCIA = 25, 10
# Sin poción configurada se pausa antes, como hasta ahora.
HP_MINIMO, DS_MINIMO = 45, 25


def buscar_y_atacar(nombres, detener, informar, rotacion=None):
    from habilidades import Rotacion, describir_pocion
    from probar_pantalla import porcentaje_barra
    from teclas import pulsar
    rotacion = rotacion or Rotacion()
    if isinstance(nombres, str):
        nombres = [nombres]
    nombres = [normalizar(nombre) for nombre in nombres if normalizar(nombre)]
    if not nombres:
        return "Escribe el nombre del Digimon."
    def minimo(condicion, emergencia, sin_pocion):
        umbrales = [p["valor"] for p in rotacion.pociones if p["condicion"] == condicion]
        # Con poción, pausar solo bastante por debajo de su umbral para que llegue a usarse.
        return min(emergencia, min(umbrales) / 2) if umbrales else sin_pocion

    hp_minimo = minimo("hp", HP_EMERGENCIA, HP_MINIMO)
    ds_minimo = minimo("ds", DS_EMERGENCIA, DS_MINIMO)
    ultima_busqueda = 0
    ultimo_movimiento = 0
    objetivo_confirmado = False
    lecturas_sin_objetivo = 0
    ultimo_leido = None
    ultimo_clic = None   # caja del nombre en el que se hizo clic en la última búsqueda
    descartadas = []     # cajas en las que el clic no seleccionó al enemigo
    while not detener():
        if not juego_activo():
            return "Pausa: la ventana del juego no está activa."
        imagen = pyautogui.screenshot().convert('RGB')
        hp = porcentaje_barra(imagen, 99, 228, 124, 'rojo')
        ds = porcentaje_barra(imagen, 99, 228, 138, 'azul')
        ahora = time.monotonic()
        pocion = rotacion.usar_pocion(ahora, hp, ds)
        if pocion:
            informar(f"Poción {describir_pocion(pocion)} (HP {hp}%, DS {ds}%)")
        if hp < hp_minimo or ds < ds_minimo:
            # Dar tiempo a que una poción recién usada haga efecto.
            if ahora - rotacion.ultima_pocion < 4:
                time.sleep(.3)
                continue
            return f"Pausa: HP {hp}% / DS {ds}% demasiado bajos."
        texto = normalizar(nombre_objetivo(imagen))
        nombre_coincide = any(coincide_nombre(nombre, texto) for nombre in nombres)
        if not nombre_coincide and objetivo_confirmado:
            lecturas_sin_objetivo += 1
            if lecturas_sin_objetivo >= 3:
                informar("Objetivo terminado; buscando otro")
                objetivo_confirmado = False
                lecturas_sin_objetivo = 0
                ultima_busqueda = 0
        elif nombre_coincide:
            lecturas_sin_objetivo = 0
        if nombre_coincide:
            ultimo_clic = None
            descartadas.clear()
            if not objetivo_confirmado:
                informar(f"Objetivo encontrado: {texto}")
            objetivo_confirmado = True
            rotacion.usar_skill(ahora)
        if ahora - ultima_busqueda >= .8:
            if nombre_coincide or objetivo_confirmado:
                ultima_busqueda = ahora
            else:
                if detener() or not juego_activo():
                    return "Pausado"
                if ultimo_clic is not None:
                    # El clic anterior no seleccionó al enemigo: no volver a intentarlo ahí.
                    descartadas.append(ultimo_clic)
                    ultimo_clic = None
                # 1) El enemigo buscado más cercano que se vea en pantalla: clic sobre él.
                try:
                    encontrado = buscar_en_pantalla(imagen, nombres, descartadas)
                except Exception as error:
                    informar(f"Búsqueda en pantalla falló ({error}); uso Tab")
                    encontrado = None
                if encontrado:
                    caja, leido = encontrado
                    informar(f"Clic en «{leido}», el más cercano en pantalla")
                    if clic_en_enemigo(caja, detener):
                        ultimo_clic = caja
                    ultima_busqueda = time.monotonic()
                    ultimo_movimiento = time.monotonic()  # va hacia él: no girar la cámara
                    time.sleep(.2)
                    continue
                # 2) Ninguno a la vista: Tab, como antes.
                if texto != ultimo_leido:
                    informar(f"Tab: «{texto or 'sin objetivo'}» no coincide")
                    ultimo_leido = texto
                pulsar("tab")
                ultima_busqueda = time.monotonic()
                if ultimo_movimiento == 0:
                    ultimo_movimiento = time.monotonic()
                elif ahora - ultimo_movimiento >= 12:
                    informar("Girando la cámara para buscar")
                    girar_camara(detener)
                    descartadas.clear()  # con la cámara girada las posiciones cambian
                    ultimo_movimiento = time.monotonic()
        time.sleep(.2)
    return "Pausado"

