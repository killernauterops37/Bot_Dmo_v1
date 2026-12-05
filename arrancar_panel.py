"""Check the desktop application's runtime prerequisites before importing it."""
import importlib
import ctypes
from ctypes import wintypes


def check_dependencies():
    missing=[]
    for name in ('tkinter','pyautogui','PIL','pynput','winrt.windows.media.ocr','winrt.windows.graphics.imaging','winrt.windows.storage.streams'):
        try: importlib.import_module(name)
        except Exception: missing.append(name)
    return missing


def open_panel():
    user32=ctypes.windll.user32
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.CreateMutexW.argtypes=[ctypes.c_void_p,wintypes.BOOL,wintypes.LPCWSTR]
    kernel.CreateMutexW.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    mutex=kernel.CreateMutexW(None,False,'Local\\BotDMO.DesktopPanel.v1')
    if not mutex: raise OSError('Cannot create instance lock')
    already=ctypes.get_last_error()==183
    try:
        if already:
            user32.MessageBoxW(None,'Ya existe un panel abierto.','Bot DMO',0x40); return
        missing=check_dependencies()
        if missing:
            user32.MessageBoxW(None,'Dependencias no disponibles: '+', '.join(missing)+'\nRevisa requirements.txt.','Bot DMO',0x10); return
        import runpy
        runpy.run_module('control_bot',run_name='__main__')
    finally: kernel.CloseHandle(mutex)


if __name__ == '__main__': open_panel()
