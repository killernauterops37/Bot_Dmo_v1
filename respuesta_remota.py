"""Responder el antimacro desde Telegram.

Cuando sale el antimacro se envía la ventana recortada con un botón por opción. Al pulsar
uno en Telegram (o escribir el texto de la opción) el bot hace clic en esa opción del juego.

Seguridad: solo se aceptan respuestas del chat privado configurado y solo para la pregunta
en curso (cada pregunta lleva un código propio; los mensajes anteriores se descartan).
"""
import ctypes
import secrets
import threading
import time
from ctypes import wintypes

import pyautogui

import alertas_telegram
import registro_antimacro
from leer_nombres import normalizar
from opciones_antimacro import opciones, recorte_ventana

POR_FILA = 3  # como en el juego: 3 botones por fila


class ReceptorAntimacro:
    def __init__(self, informar, tapar=lambda imagen: imagen):
        self.informar = informar
        self.tapar = tapar            # quita las ventanas del bot de la captura antes de leerla
        self.activa = None            # pregunta en curso (dict) o None
        self._offset = None
        self._candado = threading.Lock()
        self._parar = threading.Event()
        self._hilo = threading.Thread(target=self._bucle, daemon=True)
        self._hilo.start()

    def detener(self):
        self._parar.set()

    # ---------- Enviar la pregunta ----------

    def preguntar(self, imagen, registro_id, encabezado):
        """Manda la ventana del antimacro con sus opciones. Devuelve True si se envió con botones."""
        lectura = self.tapar(imagen)
        lista = opciones(lectura)
        if not lista:
            return False
        self._descartar_anteriores()
        codigo = secrets.token_hex(3)
        etiquetas = [texto or f"Botón {i + 1}" for i, (texto, _) in enumerate(lista)]
        filas = [[(etiquetas[i], f"am:{codigo}:{i}") for i in range(inicio, min(inicio + POR_FILA, len(lista)))]
                 for inicio in range(0, len(lista), POR_FILA)]
        mensaje = (f"{encabezado}\n\nPulsa la respuesta correcta (o escríbela). "
                   f"El bot hará clic en esa opción del juego.\nOpciones: {', '.join(etiquetas)}")
        foto = recorte_ventana(lectura) or imagen
        id_mensaje = alertas_telegram.enviar_foto(foto, mensaje, botones=filas)
        with self._candado:
            self.activa = {"codigo": codigo, "opciones": lista, "etiquetas": etiquetas,
                           "registro_id": registro_id, "mensaje": id_mensaje, "respondida": None}
        self.informar(f"Pregunta enviada a Telegram; opciones: {', '.join(etiquetas)}")
        return True

    def cerrar(self):
        """La ventana se fue (respuesta correcta, cerrada a mano…): no aceptar más respuestas."""
        with self._candado:
            activa, self.activa = self.activa, None
        if activa and activa.get("mensaje"):
            try:
                alertas_telegram.quitar_botones(activa["mensaje"])
            except RuntimeError:
                pass

    def respondida_hace(self):
        """Segundos desde que se hizo clic en una respuesta, o None."""
        activa = self.activa
        if activa and activa["respondida"] is not None:
            return time.monotonic() - activa["respondida"]
        return None

    def _descartar_anteriores(self):
        """Marca como leídos los mensajes viejos para que no se usen como respuesta."""
        try:
            pendientes = alertas_telegram.recibir(offset=-1, espera=0)
            if pendientes:
                self._offset = pendientes[-1]["update_id"] + 1
        except RuntimeError:
            pass

    # ---------- Recibir la respuesta ----------

    def _bucle(self):
        while not self._parar.is_set():
            if self.activa is None or self.activa["respondida"] is not None:
                self._parar.wait(1)
                continue
            try:
                eventos = alertas_telegram.recibir(self._offset, espera=10)
            except RuntimeError as error:
                self.informar(f"Error: {error}")
                self._parar.wait(5)
                continue
            for evento in eventos:
                self._offset = evento["update_id"] + 1
                try:
                    self._atender(evento)
                except Exception as error:
                    self.informar(f"Error al aplicar la respuesta de Telegram: {error}")

    def _atender(self, evento):
        chat = alertas_telegram.chat_autorizado()
        consulta = evento.get("callback_query")
        if consulta:
            mensaje = consulta.get("message") or {}
            if str(consulta.get("from", {}).get("id")) != chat or str(mensaje.get("chat", {}).get("id")) != chat:
                return  # solo tú puedes responder
            partes = (consulta.get("data") or "").split(":")
            activa = self.activa
            if len(partes) != 3 or partes[0] != "am" or not activa or partes[1] != activa["codigo"]:
                alertas_telegram.responder_boton(consulta["id"], "Esa pregunta ya no está activa")
                return
            indice = int(partes[2])
            alertas_telegram.responder_boton(consulta["id"], f"Pulsando «{activa['etiquetas'][indice]}»…")
            self._elegir(indice)
            return
        mensaje = evento.get("message") or {}
        if mensaje.get("chat", {}).get("type") != "private" or str(mensaje.get("chat", {}).get("id")) != chat:
            return
        texto = normalizar(mensaje.get("text") or "")
        activa = self.activa
        if not activa or not texto:
            return
        posibles = [i for i, etiqueta in enumerate(activa["etiquetas"]) if normalizar(etiqueta) == texto]
        if len(posibles) == 1:
            self._elegir(posibles[0])
        else:
            alertas_telegram.enviar_alerta(f"«{mensaje.get('text')}» no es ninguna opción. "
                                           f"Opciones: {', '.join(activa['etiquetas'])}")

    def _elegir(self, indice):
        with self._candado:
            activa = self.activa
            if not activa or activa["respondida"] is not None:
                return
            activa["respondida"] = time.monotonic()  # evita dobles clics por pulsar dos veces
        etiqueta = activa["etiquetas"][indice]
        # La ventana puede haberse movido: volver a localizar las opciones ahora mismo.
        actuales = opciones(self.tapar(pyautogui.screenshot()))
        if not actuales:
            activa["respondida"] = None
            alertas_telegram.enviar_alerta("⚠️ No encuentro la ventana del antimacro en pantalla; no hice clic.")
            return
        leido = activa["opciones"][indice][0]
        iguales = [op for op in actuales if leido and normalizar(op[0]) == normalizar(leido)]
        if len(iguales) == 1:
            destino = iguales[0][1]
        elif len(actuales) == len(activa["opciones"]):
            destino = actuales[indice][1]  # misma disposición: por posición
        else:
            activa["respondida"] = None
            alertas_telegram.enviar_alerta("⚠️ Las opciones en pantalla cambiaron; no hice clic. Mira la nueva foto.")
            return
        hacer_clic(*destino)
        self.informar(f"🖱 Respuesta de Telegram: clic en «{etiqueta}»")
        if activa["registro_id"]:
            try:
                registro_antimacro.guardar_respuesta(activa["registro_id"], etiqueta)
            except OSError:
                pass
        try:
            if activa.get("mensaje"):
                alertas_telegram.quitar_botones(activa["mensaje"])
            alertas_telegram.enviar_alerta(f"🖱 Hice clic en «{etiqueta}». Esperando la confirmación del juego…")
        except RuntimeError:
            pass


def ventana_juego():
    user32 = ctypes.windll.user32
    encontrada = []

    def revisar(ventana, _):
        titulo = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(ventana, titulo, 256)
        if titulo.value.startswith("Client Version ") and user32.IsWindowVisible(ventana):
            encontrada.append(ventana)
        return True

    user32.EnumWindows(ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)(revisar), 0)
    return encontrada[0] if encontrada else None


def hacer_clic(x, y):
    """Trae el juego al frente y hace un clic "humano" (bajar, pausa, subir) en (x, y)."""
    user32 = ctypes.windll.user32
    ventana = ventana_juego()
    if ventana and user32.GetForegroundWindow() != ventana:
        # Windows solo deja cambiar el foco si "hubo" una tecla: Alt sola no hace nada en el juego.
        user32.keybd_event(0x12, 0, 0, 0)
        user32.keybd_event(0x12, 0, 2, 0)
        user32.SetForegroundWindow(ventana)
        time.sleep(.3)
    pyautogui.moveTo(x, y, duration=.15)
    time.sleep(.05)
    pyautogui.mouseDown()
    time.sleep(.08)
    pyautogui.mouseUp()
