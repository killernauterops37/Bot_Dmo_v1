"""Local desktop preferences and portable configuration files."""
import json
import hashlib
import math
from datetime import datetime
import shutil
import re
import os
from pathlib import Path
import tempfile

BASE = Path(__file__).resolve().parent
PREFS = BASE / 'preferencias_panel.json'
PROFILES = BASE / 'perfiles'
LEGACY_PROFILES = BASE / 'perfiles_locales.json'
SESSIONS = BASE / 'sesiones_panel.json'


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return default


def write_json(path, value):
    path = Path(path)
    fd, name = tempfile.mkstemp(dir=path.parent, suffix='.tmp')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=False, indent=2)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def visible_rect(rect, areas):
    x, y, w, h = rect
    area = max(areas, key=lambda a: max(0, min(x+w,a[2])-max(x,a[0])) * max(0,min(y+h,a[3])-max(y,a[1])))
    l,t,r,b = area
    w,h = min(w,r-l), min(h,b-t)
    return max(l,min(x,r-w)),max(t,min(y,b-h)),w,h


def work_areas():
    import ctypes
    from ctypes import wintypes
    class Info(ctypes.Structure):
        _fields_ = [('cbSize',wintypes.DWORD),('monitor',wintypes.RECT),('work',wintypes.RECT),('flags',wintypes.DWORD)]
    areas=[]
    callback_type=ctypes.WINFUNCTYPE(wintypes.BOOL,wintypes.HMONITOR,wintypes.HDC,ctypes.POINTER(wintypes.RECT),wintypes.LPARAM)
    @callback_type
    def callback(monitor,dc,rect,data):
        info=Info(); info.cbSize=ctypes.sizeof(info)
        if ctypes.windll.user32.GetMonitorInfoW(monitor,ctypes.byref(info)):
            a=info.work; areas.append((a.left,a.top,a.right,a.bottom))
        return True
    ctypes.windll.user32.EnumDisplayMonitors(None,None,callback,0)
    return areas


def restore_window(window):
    import ctypes
    data=read_json(PREFS,{})
    rect=data.get('rect') if isinstance(data,dict) else None
    if not isinstance(rect,list) or len(rect)!=4 or any(type(v) is not int for v in rect) or min(rect[2:])<=0:
        return
    areas=work_areas()
    if not areas: return
    x,y,w,h=visible_rect(rect,areas)
    window.geometry(f'{w}x{h}')
    window.update_idletasks()
    from ctypes import wintypes
    user32=ctypes.windll.user32
    user32.GetParent.argtypes=[wintypes.HWND]
    user32.GetParent.restype=wintypes.HWND
    user32.SetWindowPos.argtypes=[wintypes.HWND,wintypes.HWND,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_int,wintypes.UINT]
    hwnd=user32.GetParent(window.winfo_id()) or window.winfo_id()
    ctypes.windll.user32.SetWindowPos(hwnd,None,x,y,w,h,0x0004|0x0010|0x0001)


def save_window(window):
    write_json(PREFS,{'rect':[window.winfo_x(),window.winfo_y(),window.winfo_width(),window.winfo_height()]})


def profile_path(name):
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name).strip("_")[:48] or "perfil"
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:16]
    return PROFILES / f"{slug}_{digest}.json"


def load_profiles():
    PROFILES.mkdir(exist_ok=True)
    legacy = read_json(LEGACY_PROFILES, {})
    profiles = dict(legacy) if isinstance(legacy, dict) else {}
    for path in sorted(PROFILES.glob("*.json")):
        entry = read_json(path, None)
        if isinstance(entry, dict) and isinstance(entry.get("nombre"), str) and isinstance(entry.get("config"), dict):
            profiles[entry["nombre"]] = entry["config"]
    return profiles


def save_profile(name, config):
    PROFILES.mkdir(exist_ok=True)
    path = profile_path(name)
    if path.exists(): shutil.copy2(path, path.with_suffix(".json.bak"))
    write_json(path, {"nombre": name, "config": config})


def validate_config(data):
    if not isinstance(data, dict):
        raise ValueError("El archivo debe contener un objeto JSON.")
    for key in ("skills", "pociones", "nombres"):
        if not isinstance(data.get(key), list):
            raise ValueError(f"{key}: se esperaba una lista.")
    if any(not isinstance(n, str) for n in data["nombres"]):
        raise ValueError("nombres: se esperaba texto.")
    for key in ("telegram", "solo_basico"):
        if key in data and type(data[key]) is not bool:
            raise ValueError(f"{key}: se esperaba verdadero o falso.")
    if "tecla_basico" in data and not isinstance(data["tecla_basico"], str):
        raise ValueError("tecla_basico: se esperaba texto.")
    for key, field in (("skills", "recarga"), ("pociones", "valor")):
        for i, item in enumerate(data[key], 1):
            if not isinstance(item, dict) or not isinstance(item.get("tecla"), str):
                raise ValueError(f"{key}, elemento {i}: formato invalido.")
            if key == "pociones" and not isinstance(item.get("condicion"), str):
                raise ValueError(f"{key}, elemento {i}: condicion invalida.")
            try:
                number = float(str(item.get(field)).replace(",", "."))
            except (TypeError, ValueError):
                raise ValueError(f"{key}, elemento {i}: valor numerico invalido.") from None
            if not math.isfinite(number) or number <= 0:
                raise ValueError(f"{key}, elemento {i}: valor fuera de rango.")
    return data


def save_session(started, duration):
    rows = read_json(SESSIONS, [])
    if not isinstance(rows, list): rows = []
    rows.append({"inicio": started, "fin": datetime.now().isoformat(timespec="seconds"), "duracion_s": max(0, int(duration))})
    write_json(SESSIONS, rows[-1000:])


def session_summary():
    rows = read_json(SESSIONS, [])
    if not isinstance(rows, list): return 0, 0
    valid = [r for r in rows if isinstance(r, dict) and type(r.get("duracion_s")) is int and r["duracion_s"] >= 0]
    return len(valid), sum(r["duracion_s"] for r in valid)
