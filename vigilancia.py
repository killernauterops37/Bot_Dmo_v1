"""Vigila la pantalla buscando ventanas emergentes (antimacro, desconexión)
y avisa por Telegram con una captura para que el usuario venga a resolverlas.

La detección lee el texto del centro de la pantalla con el OCR de Windows y
busca palabras clave. Puedes añadir palabras propias, una por línea, en
"palabras_alerta.txt" (se tratan como antimacro).
"""
import re
import threading
import time
from pathlib import Path

import pyautogui

import registro_antimacro
from leer_nombres import leer_lineas, normalizar

# Zona central donde aparecen las ventanas emergentes (fracciones de la pantalla).
# Deja fuera el chat (abajo a la izquierda), el minimapa y las misiones (derecha).
ZONA = (0.22, 0.10, 0.78, 0.84)
ESCALA_OCR = 1.5
ESCALA_COMPLETA = 1.0

PALABRAS = {
    "antimacro": ["macro", "captcha", "verifica", "verification", "securitycode", "codigodeseguridad",
                  "enterthecode", "enterthenumber", "inputthe", "ingreseel", "introduceel", "autentica",
                  "authentication", "bottest", "prevention"],
    "desconexión": ["disconnect", "desconect", "connectionlost", "conexionperdida", "lostconnection",
                    "servermaintenance", "mantenimiento"],
}
RUTA_PALABRAS = Path(__file__).with_name("palabras_alerta.txt")

# Frases de la ventana "Anti-macro On" del juego: se buscan en toda la pantalla.
FRASES_ANTIMACRO = ["antimacro", "illegalmacro", "timeremaining", "remainingcount", "solvetheproblem"]

# Aviso del juego cuando la respuesta fue correcta:
# "The Tamer answered to macro protector normally." (contiene "macro", así que va antes).
# El OCR lo lee mal a menudo ("he to macro protector normal/ usb"), por eso trozos cortos;
# "macroprotector" no aparece en la ventana del antimacro ("protection against illegal macro").
FRASES_EXITO = ["macroprotector", "protectornormal", "answeredtomacro"]
EXITO = "antimacro respondido"
VENTANA_EXITO = 180.0  # segundos tras cerrarse la ventana en los que el aviso aún cuenta para ella

# Cualquier otra ventana emergente se reconoce por sus botones (palabras sueltas).
BOTONES = {"ok", "okay", "cancel", "confirm", "accept", "close", "aceptar", "cancelar", "confirmar", "cerrar"}
PAREJAS = [{"yes", "no"}, {"si", "no"}]

INTERVALO = 2.0          # segundos entre lecturas
RECORDATORIO = 180.0     # reenviar aviso si sigue en pantalla
LECTURAS_PARA_CERRAR = 2  # lecturas seguidas sin la ventana para darla por resuelta
ESPERA_TRAS_CLIC = 5.0    # si tras el clic de Telegram la ventana sigue esto, se vuelve a preguntar


def palabras():
    lista = {tipo: list(claves) for tipo, claves in PALABRAS.items()}
    if RUTA_PALABRAS.exists():
        try:
            extra = [normalizar(l) for l in RUTA_PALABRAS.read_text(encoding="utf-8").splitlines()]
            lista["antimacro"] += [p for p in extra if len(p) >= 4]
        except OSError:
            pass
    return lista


def pregunta_antimacro(texto):
    """Extrae la pregunta de la ventana antimacro ("What is the name of…?")."""
    encontrada = re.search(r"((?:What|Which|How|Who|Where|Select|Choose)\b[^?]{5,160}\?)", texto, re.IGNORECASE)
    return " ".join(encontrada.group(1).split()) if encontrada else None


def buscar_emergente(imagen=None, completa=True):
    """Devuelve (tipo, texto leído) si hay una ventana emergente conocida, o None.

    Se lee toda la pantalla una vez. Las frases propias del antimacro valen en
    cualquier sitio; el resto de palabras y los botones, solo en la zona central
    (así el chat no provoca pausas).
    """
    imagen = (imagen or pyautogui.screenshot()).convert("RGB")
    ancho, alto = imagen.size
    x0, y0, x1, y1 = ZONA
    # 1) Centro, con más aumento: botones pequeños y cualquier palabra clave.
    centro = imagen.crop((int(ancho * x0), int(alto * y0), int(ancho * x1), int(alto * y1)))
    texto = _texto(leer_lineas(centro, escala=ESCALA_OCR))
    plano = normalizar(texto)
    if any(frase in plano for frase in FRASES_EXITO):
        return EXITO, texto
    if any(frase in plano for frase in FRASES_ANTIMACRO):
        return "antimacro", texto
    for tipo, claves in palabras().items():
        if any(clave in plano for clave in claves):
            return tipo, texto
    sueltas = {normalizar(palabra) for palabra in texto.split()}
    if sueltas & BOTONES or any(pareja <= sueltas for pareja in PAREJAS):
        return "ventana emergente", texto
    # 2) Pantalla completa: solo las frases del antimacro (por si sale fuera del centro).
    if not completa:
        return None
    todo = _texto(leer_lineas(imagen, escala=ESCALA_COMPLETA))
    if any(frase in normalizar(todo) for frase in FRASES_EXITO):
        return EXITO, todo
    if any(frase in normalizar(todo) for frase in FRASES_ANTIMACRO):
        return "antimacro", todo
    return None


def _texto(lineas):
    return " ".join(" ".join(palabra for palabra, _, _ in linea) for linea in lineas)


class Vigilante:
    """Hilo que vigila mientras `debe_vigilar()` sea verdadero.

    al_detectar(tipo, texto) se llama la primera vez que aparece una ventana.
    informar(mensaje) recibe los avisos para el registro.
    """

    def __init__(self, debe_vigilar, al_detectar, informar, usar_telegram=lambda: True,
                 al_responder_bien=lambda: None):
        self.debe_vigilar = debe_vigilar
        self.al_detectar = al_detectar
        self.informar = informar
        self.usar_telegram = usar_telegram
        self.al_responder_bien = al_responder_bien  # el juego confirmó la respuesta del antimacro
        self.alerta = None  # (tipo, momento del último aviso)
        self.sin_ventana = 0
        self.lecturas = 0
        self.registro_id = None
        self.ultimo_cerrado = None  # (id, momento) del último antimacro cerrado
        self.exito_visto = False    # el aviso de respuesta correcta sigue en pantalla
        from respuesta_remota import ReceptorAntimacro
        self.receptor = ReceptorAntimacro(informar, tapar=tapar_ventanas_propias)  # respuestas por Telegram
        registro_antimacro.cerrar_pendientes()
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)

    def iniciar(self):
        self._hilo.start()

    def detener(self):
        self._parar.set()
        self.receptor.detener()
        self._registrar(resultado="sin cierre (el panel se cerró)")

    @property
    def pendiente(self):
        return self.alerta is not None

    def _bucle(self):
        while not self._parar.wait(INTERVALO):
            if not (self.debe_vigilar() or self.pendiente):
                continue
            try:
                self._revisar()
            except Exception as error:
                self.informar(f"Error en la vigilancia: {error}")
                self._parar.wait(10)

    def _revisar(self):
        imagen = pyautogui.screenshot()
        # El OCR no debe leer el panel del bot (su registro dice "antimacro"): se tapa en una copia.
        # La captura original, sin tapar, es la que va a Telegram y al historial.
        lectura = tapar_ventanas_propias(imagen)
        self.lecturas += 1
        # La lectura de pantalla completa (más lenta) solo una de cada dos veces.
        encontrado = buscar_emergente(lectura, completa=self.lecturas % 2 == 0 or self.alerta is not None)
        ahora = time.monotonic()
        if encontrado and encontrado[0] == EXITO:
            if not self.exito_visto:
                self.exito_visto = True
                self._respuesta_correcta(imagen, ahora)
            return
        self.exito_visto = False
        if encontrado:
            tipo, texto = encontrado
            self.sin_ventana = 0
            if self.alerta is None:
                self.alerta = (tipo, ahora)
                self.al_detectar(tipo, texto)
                if tipo == "antimacro":
                    threading.Thread(target=pitar, daemon=True).start()
                    pregunta = (pregunta_antimacro(texto)
                                or pregunta_antimacro(_texto(leer_lineas(lectura, escala=ESCALA_COMPLETA))))
                    try:
                        self.registro_id = registro_antimacro.nuevo(imagen, pregunta)
                        total = len(registro_antimacro.cargar())
                        self.informar(f"⚠ Antimacro registrado (n.º {total} en el historial)")
                    except OSError as error:
                        self.informar(f"Error: no pude guardar el antimacro en el historial ({error})")
                    mensaje = ("🚨 Bot DMO: ¡ANTIMACRO en pantalla! El bot se detuvo.\n"
                               "Tienes ~1 minuto para responder (2 fallos = el juego se cierra).")
                    if pregunta:
                        mensaje += f"\n❓ {pregunta}"
                    enviado = self._preguntar(imagen, mensaje)
                else:
                    mensaje = (f"⚠️ Bot DMO: {tipo} detectada. El bot se detuvo; ven a revisarla.\n"
                               f"Texto leído: {texto[:300]}")
                    enviado = None
                if enviado is None:
                    enviado = self._avisar(imagen, mensaje)
                self._registrar(telegram=enviado)
            elif tipo == "antimacro" and (self.receptor.respondida_hace() or 0) >= ESPERA_TRAS_CLIC:
                # Se hizo clic pero la ventana sigue: respuesta incorrecta (nueva pregunta) o clic fallido.
                self.receptor.cerrar()
                enviado = self._preguntar(imagen, "❌ Bot DMO: el antimacro SIGUE en pantalla.\n"
                                                  "La respuesta fue incorrecta o el clic no entró. "
                                                  "Revisa la pregunta (puede ser otra) — ¡quedan pocos intentos!")
                if enviado is None:
                    self._avisar(imagen, "❌ El antimacro sigue en pantalla y no pude leer sus opciones; "
                                         "responde en el PC.")
            elif ahora - self.alerta[1] >= RECORDATORIO:
                self.alerta = (tipo, ahora)
                self._avisar(imagen, f"⏰ Recordatorio: la ventana de {tipo} sigue en pantalla.")
        elif self.alerta is not None:
            self.sin_ventana += 1
            if self.sin_ventana >= LECTURAS_PARA_CERRAR:
                tipo = self.alerta[0]
                self.alerta = None
                self.sin_ventana = 0
                self.receptor.cerrar()
                if juego_abierto():
                    self._registrar(resultado="ventana cerrada")
                    if tipo == "antimacro":
                        self.informar("✓ La ventana del antimacro desapareció. Si el juego confirma la "
                                      "respuesta, el bot se reanuda solo; si no, pulsa Continuar.")
                    else:
                        self.informar(f"✓ La ventana de {tipo} desapareció. Pulsa Continuar.")
                    self._avisar(None, f"✅ Bot DMO: la ventana de {tipo} ya no está. Pulsa Continuar en el panel.")
                else:
                    self._registrar(resultado="el juego se cerró")
                    self.informar(f"⚠ La ventana de {tipo} desapareció y el juego se cerró")
                    self._avisar(None, f"❌ Bot DMO: el juego se cerró durante la ventana de {tipo}.")

    def _respuesta_correcta(self, imagen, ahora):
        """El juego mostró "The Tamer answered to macro protector normally"."""
        self.receptor.cerrar()
        id_ = self.registro_id
        if id_ is None and self.ultimo_cerrado and ahora - self.ultimo_cerrado[1] <= VENTANA_EXITO:
            id_ = self.ultimo_cerrado[0]
        if id_ is None:
            # Antimacro que la vigilancia no llegó a ver: se registra igualmente.
            try:
                id_ = registro_antimacro.nuevo(None, None)
            except OSError as error:
                self.informar(f"Error: no pude guardar el antimacro en el historial ({error})")
        if id_ is not None:
            try:
                registro_antimacro.marcar_correcta(id_, imagen)
            except OSError as error:
                self.informar(f"Error: no pude actualizar el historial ({error})")
        self.registro_id = None
        self.ultimo_cerrado = None
        self.alerta = None
        self.sin_ventana = 0
        self.informar("✅ Antimacro respondido correctamente (captura guardada)")
        self._avisar(imagen, "✅ Bot DMO: antimacro respondido correctamente.\n"
                             "«The Tamer answered to macro protector normally.»")
        self.al_responder_bien()

    def _registrar(self, resultado=None, telegram=None):
        """Actualiza el historial del antimacro en curso (si lo hay)."""
        if self.registro_id is None:
            return
        try:
            if telegram is not None:
                registro_antimacro.marcar_telegram(self.registro_id, telegram)
            if resultado is not None:
                registro_antimacro.cerrar(self.registro_id, resultado)
                self.ultimo_cerrado = (self.registro_id, time.monotonic())
                self.registro_id = None
        except OSError as error:
            self.informar(f"Error: no pude actualizar el historial ({error})")

    def _preguntar(self, imagen, mensaje):
        """Envía el antimacro con un botón por opción para responder desde Telegram.

        Devuelve "enviado", "falló", o None si no se pudieron leer las opciones (usar _avisar).
        """
        if not self.usar_telegram():
            return "desactivado"
        try:
            if self.receptor.preguntar(imagen, self.registro_id, mensaje):
                return "enviado"
            self.informar("No pude leer las opciones del antimacro; se envía solo la captura")
            return None
        except RuntimeError as error:
            self.informar(f"Error: {error}")
            return None

    def _avisar(self, imagen, mensaje):
        """Envía el aviso; devuelve "enviado", "falló" o "desactivado"."""
        from alertas_telegram import enviar_alerta, enviar_foto
        if not self.usar_telegram():
            return "desactivado"
        try:
            if imagen is not None:
                try:
                    enviar_foto(imagen, mensaje)
                except RuntimeError:
                    enviar_alerta(mensaje)  # Si la foto falla, al menos el texto.
            else:
                enviar_alerta(mensaje)
            self.informar("Aviso enviado a Telegram")
            return "enviado"
        except RuntimeError as error:
            self.informar(f"Error: {error}")
            return "falló"


def ventanas_propias():
    """Rectángulos (izq, arriba, der, abajo) de las ventanas visibles de este programa."""
    import ctypes
    import os
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    pid_propio = os.getpid()
    rectangulos = []

    def revisar(ventana, _):
        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(ventana, ctypes.byref(pid))
        if pid.value == pid_propio and user32.IsWindowVisible(ventana) and not user32.IsIconic(ventana):
            rect = wintypes.RECT()
            if user32.GetWindowRect(ventana, ctypes.byref(rect)) and rect.right > rect.left:
                rectangulos.append((rect.left, rect.top, rect.right, rect.bottom))
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(revisar), 0)
    return rectangulos


def tapar_ventanas_propias(imagen):
    """Copia de la captura con las ventanas del bot pintadas de negro."""
    import ctypes
    from PIL import ImageDraw
    try:
        rectangulos = ventanas_propias()
    except Exception:
        return imagen
    if not rectangulos:
        return imagen
    # Las coordenadas de Windows pueden estar escaladas (DPI) respecto a la captura.
    escala = imagen.size[0] / max(1, ctypes.windll.user32.GetSystemMetrics(0))
    copia = imagen.copy()
    dibujo = ImageDraw.Draw(copia)
    for izq, arriba, der, abajo in rectangulos:
        dibujo.rectangle((izq * escala, arriba * escala, der * escala, abajo * escala), fill="black")
    return copia


def juego_abierto():
    """True si sigue existiendo la ventana del juego."""
    import ctypes
    from ctypes import wintypes
    user32 = ctypes.windll.user32
    encontrada = []

    def revisar(ventana, _):
        titulo = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(ventana, titulo, 256)
        if titulo.value.startswith("Client Version "):
            encontrada.append(ventana)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(revisar), 0)
    return bool(encontrada)


def pitar():
    """Alarma sonora en el PC por si el usuario está cerca."""
    try:
        import winsound
        for _ in range(3):
            for frecuencia in (1200, 900):
                winsound.Beep(frecuencia, 250)
    except Exception:
        pass
