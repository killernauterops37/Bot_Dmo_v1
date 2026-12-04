"""Envío de teclas al juego como un teclado físico.

pyautogui manda las teclas con código de escaneo 0 y sin mantenerlas
pulsadas; el cliente del juego lee la entrada directa y las ignora.
Aquí se usa SendInput con el código de escaneo real y una pulsación
sostenida de unos milisegundos.
"""
import ctypes
import time
from ctypes import wintypes

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008
INPUT_KEYBOARD = 1

# Tiempo que se mantiene pulsada cada tecla (el juego lee el teclado por fotograma).
DURACION = 0.06
PAUSA_MODIFICADOR = 0.03

ESCANEO = {
    **{f"f{n}": 0x3A + n for n in range(1, 11)},  # F1=0x3B … F10=0x44
    **{str(n): 0x01 + n for n in range(1, 10)},   # 1=0x02 … 9=0x0A
    "0": 0x0B,
    "tab": 0x0F,
    "alt": 0x38,
    "enter": 0x1C,
    "esc": 0x01,
}


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class _UNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT)]


class _INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("u", _UNION)]


_user32 = ctypes.WinDLL("user32", use_last_error=True)
_user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(_INPUT), ctypes.c_int)
_user32.SendInput.restype = wintypes.UINT


def _enviar(nombre, soltar):
    entrada = _INPUT(type=INPUT_KEYBOARD)
    entrada.u.ki = _KEYBDINPUT(0, ESCANEO[nombre], KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if soltar else 0), 0, 0)
    if _user32.SendInput(1, ctypes.byref(entrada), ctypes.sizeof(_INPUT)) != 1:
        raise OSError(f"Windows rechazó la tecla {nombre} (error {ctypes.get_last_error()})")


def pulsar(tecla):
    """Pulsa una tecla ("f1", "3", "tab") o una combinación con Alt ("alt2")."""
    tecla = tecla.lower()
    if tecla.startswith("alt") and len(tecla) > 3:
        _enviar("alt", False)
        try:
            time.sleep(PAUSA_MODIFICADOR)
            pulsar(tecla[3:])
            time.sleep(PAUSA_MODIFICADOR)
        finally:
            _enviar("alt", True)
        return
    _enviar(tecla, False)
    try:
        time.sleep(DURACION)
    finally:
        _enviar(tecla, True)
