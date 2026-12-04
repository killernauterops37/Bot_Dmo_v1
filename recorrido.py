"""Graba y reproduce movimientos mientras el juego está activo."""
import json
import time
from pathlib import Path

import pyautogui
from pynput import keyboard, mouse

from bot_dmo import juego_activo

RUTA = Path(__file__).with_name("recorrido.json")
TECLAS = {"w", "a", "s", "d", "up", "down", "left", "right"}


def nombre_tecla(tecla):
    if hasattr(tecla, "char") and tecla.char:
        return tecla.char.lower()
    return getattr(tecla, "name", "")


def grabar(detener, informar):
    eventos = []
    pulsadas = set()
    botones = set()
    ultimo_movimiento = [0.0]
    inicio = time.monotonic()
    def registrar(tipo, **datos):
        eventos.append({"tiempo": round(time.monotonic() - inicio, 3), "tipo": tipo, **datos})
    def al_pulsar(tecla):
        nombre = nombre_tecla(tecla)
        if juego_activo() and nombre in TECLAS and nombre not in pulsadas:
            pulsadas.add(nombre)
            registrar("bajar", tecla=nombre)
    def al_soltar(tecla):
        nombre = nombre_tecla(tecla)
        if nombre in pulsadas:
            pulsadas.remove(nombre)
            registrar("subir", tecla=nombre)
    def al_clic(x, y, boton, presionado):
        if boton not in (mouse.Button.left, mouse.Button.right):
            return
        nombre = "left" if boton == mouse.Button.left else "right"
        if presionado and juego_activo():
            botones.add(nombre)
            registrar("mouse_bajar", x=x, y=y, boton=nombre)
        elif not presionado and nombre in botones:
            botones.remove(nombre)
            registrar("mouse_subir", x=x, y=y, boton=nombre)
    def al_mover(x, y):
        ahora = time.monotonic()
        if botones and juego_activo() and ahora - ultimo_movimiento[0] >= 0.05:
            ultimo_movimiento[0] = ahora
            registrar("mouse_mover", x=x, y=y)
    with keyboard.Listener(on_press=al_pulsar, on_release=al_soltar), mouse.Listener(on_click=al_clic, on_move=al_mover):
        while time.monotonic() - inicio < 10 and not detener.is_set() and juego_activo():
            time.sleep(0.05)
    if detener.is_set() or not juego_activo():
        informar("Grabación cancelada: vuelve al juego y prueba de nuevo.")
        return
    for tecla in pulsadas:
        registrar("subir", tecla=tecla)
    for boton in botones:
        registrar("mouse_subir", boton=boton)
    if not eventos:
        informar("No se registraron movimientos ni clics.")
        return
    RUTA.write_text(json.dumps(eventos, ensure_ascii=False, indent=2), encoding="utf-8")
    informar(f"Recorrido guardado: {len(eventos)} eventos.")


def reproducir(leer_pantalla, debe_parar):
    if not RUTA.exists():
        return
    eventos = json.loads(RUTA.read_text(encoding="utf-8"))
    pulsadas = set()
    botones = set()
    inicio = time.monotonic()
    ultima_lectura = 0
    try:
        for evento in eventos:
            while time.monotonic() - inicio < evento["tiempo"]:
                ahora = time.monotonic()
                if debe_parar() or not juego_activo():
                    return
                if ahora - ultima_lectura >= 0.3:
                    hp, ds, objetivo = leer_pantalla()
                    ultima_lectura = ahora
                    if objetivo or hp is None or ds is None or hp < 45 or ds < 25:
                        return
                time.sleep(0.03)
            if debe_parar() or not juego_activo():
                return
            tipo = evento["tipo"]
            if tipo == "bajar":
                pyautogui.keyDown(evento["tecla"])
                pulsadas.add(evento["tecla"])
            elif tipo == "subir":
                pyautogui.keyUp(evento["tecla"])
                pulsadas.discard(evento["tecla"])
            elif tipo == "clic":
                pyautogui.click(evento["x"], evento["y"], button=evento["boton"])
            elif tipo == "mouse_bajar":
                pyautogui.mouseDown(evento["x"], evento["y"], button=evento["boton"])
                botones.add(evento["boton"])
            elif tipo == "mouse_mover":
                pyautogui.moveTo(evento["x"], evento["y"])
            elif tipo == "mouse_subir":
                if "x" in evento:
                    pyautogui.moveTo(evento["x"], evento["y"])
                pyautogui.mouseUp(button=evento["boton"])
                botones.discard(evento["boton"])
    finally:
        for boton in botones:
            pyautogui.mouseUp(button=boton)
        for tecla in pulsadas:
            pyautogui.keyUp(tecla)
