"""Prueba independiente: responde /respuesta ID valor en el chat configurado.

Solo controla esta ventana de prueba; no interactúa con el juego ni modifica
el historial real. Cerrar la ventana detiene la recepción de mensajes.
"""
import json
import logging
import re
import secrets
import sys
import threading
import tkinter as tk
import unicodedata
from urllib.parse import urlencode
from urllib.request import Request, urlopen

import pyautogui
from alertas_telegram import _credenciales, enviar_alerta, enviar_foto

logging.basicConfig(filename="prueba_telegram.log", level=logging.INFO,
                    format="%(asctime)s %(message)s", encoding="utf-8")


def normalizar_opcion(texto):
    texto = unicodedata.normalize("NFKD", texto.strip().casefold())
    return " ".join("".join(c for c in texto if not unicodedata.combining(c)).split())


def actualizaciones(offset=None):
    token, _ = _credenciales()
    datos = {"timeout": 4, "allowed_updates": json.dumps(["message"])}
    if offset is not None:
        datos["offset"] = offset
    solicitud = Request(f"https://api.telegram.org/bot{token}/getUpdates",
                        data=urlencode(datos).encode(), method="POST")
    try:
        with urlopen(solicitud, timeout=10) as respuesta:
            datos = json.load(respuesta)
        if not datos.get("ok"):
            raise RuntimeError("Telegram rechazó la consulta")
        return datos.get("result", [])
    except Exception:
        raise RuntimeError("No se pudo recibir de Telegram; revisa la conexión y que no haya otro receptor activo.") from None


def main():
    _, chat_id = _credenciales()
    palabras = "--palabras" in sys.argv
    opciones = ("Gato", "Perro", "Conejo", "Pájaro") if palabras else ("5", "22", "8", "10", "6")
    correcta = "Conejo" if palabras else "5"
    ventana = tk.Tk()
    ventana.title("Prueba de respuesta por Telegram")
    ventana.attributes("-topmost", True)
    ventana.geometry("420x220")
    id_ = secrets.token_hex(3)
    estado = tk.StringVar(value="Preparando la prueba…")
    tk.Label(ventana, text=("SIMULACIÓN: ¿qué animal tiene orejas largas?" if palabras else
                            "SIMULACIÓN: ¿cuál es la posición del lápiz?")).pack(pady=10)
    if not palabras:
        tk.Label(ventana, text="Lápiz  ·  Pizza  ·  Pollo  ·  Dona  ·  Hamburguesa").pack()
        tk.Label(ventana, text="Cuenta desde la derecha.").pack()
    tk.Label(ventana, text=f"En Telegram: envía la opción (prueba {id_})").pack()
    fila = tk.Frame(ventana)
    fila.pack(pady=12)
    botones = {}
    terminado = threading.Event()
    ventana_lista = threading.Event()
    ventana.after(500, ventana_lista.set)
    seleccion_pendiente = [None]

    def seleccionado(valor):
        if terminado.is_set():
            return
        if seleccion_pendiente[0] != valor:
            logging.info("Clic no asociado a comando Telegram: opcion %s", valor)
            estado.set("Usa el comando de Telegram para realizar la prueba.")
            return
        terminado.set()
        logging.info("Clic confirmado en opcion %s", valor)
        estado.set(f"Respuesta seleccionada: {valor}. " + ("Correcta." if valor == correcta else "Incorrecta."))
        def avisar_resultado():
            try:
                mensaje = (f"✅ Prueba {id_}: se confirmó el antimacro simulado correctamente. Respuesta: {valor}. "
                           "La protección del juego no se verifica en esta prueba."
                           if valor == correcta else
                           f"❌ Prueba {id_}: respuesta {valor} incorrecta en el antimacro simulado.")
                enviar_alerta(mensaje)
                logging.info("Confirmacion enviada a Telegram")
                ventana.after(0, lambda: estado.set("Resultado enviado a Telegram. Cerrando…"))
                ventana.after(3000, ventana.destroy)
            except RuntimeError as error:
                logging.error("No se pudo enviar la confirmacion: %s", error)
                ventana.after(0, lambda: estado.set("No se pudo enviar el resultado a Telegram."))
                ventana.after(5000, ventana.destroy)

        threading.Thread(target=avisar_resultado, daemon=True).start()

    for valor in opciones:
        boton = tk.Button(fila, text=valor, width=8 if palabras else 6, command=lambda v=valor: seleccionado(v))
        boton.pack(side="left", padx=3)
        botones[valor] = boton
    tk.Label(ventana, textvariable=estado, wraplength=390).pack(pady=5)

    def aplicar(valor):
        if terminado.is_set() or valor not in botones:
            return
        boton = botones[valor]
        seleccion_pendiente[0] = valor
        logging.info("Intentando clic en opcion %s", valor)
        estado.set(f"Comando recibido. Seleccionando {valor}…")
        ventana.lift()
        ventana.update_idletasks()
        x = boton.winfo_rootx() + boton.winfo_width() // 2
        y = boton.winfo_rooty() + boton.winfo_height() // 2
        pyautogui.click(x, y)

        def comprobar_clic():
            if not terminado.is_set() and seleccion_pendiente[0] == valor:
                logging.warning("El clic no llego al boton %s", valor)
                seleccion_pendiente[0] = None
                estado.set("El clic no llegó al botón. Revisa que la ventana no esté tapada y vuelve a enviar el comando.")

        # Tk procesa el clic después de volver al bucle de eventos.
        ventana.after(500, comprobar_clic)

    def recibir():
        try:
            # Se descartan comandos anteriores al inicio de esta prueba.
            previos = actualizaciones()
            offset = max((e["update_id"] for e in previos), default=-1) + 1
            if not ventana_lista.wait(5) or terminado.is_set():
                return
            pregunta = ("¿Qué animal tiene orejas largas?" if palabras else
                        "¿Cuál es la posición del lápiz contando desde la derecha?\n"
                        "Lápiz · Pizza · Pollo · Dona · Hamburguesa")
            mensaje = (f"🧪 Prueba simulada {id_}\n❓ {pregunta}\n"
                       f"Opciones: {', '.join(opciones)}\nResponde con el texto de una opción.")
            enviar_foto(pyautogui.screenshot(), mensaje)
            logging.info("Foto enviada; prueba %s lista", id_)
            ventana.after(0, estado.set, "Esperando tu respuesta en Telegram.")
            while not terminado.is_set():
                for evento in actualizaciones(offset):
                    offset = max(offset, evento["update_id"] + 1)
                    mensaje = evento.get("message", {})
                    chat = mensaje.get("chat", {})
                    if chat.get("type") != "private" or str(chat.get("id")) != str(chat_id):
                        logging.info("Mensaje ignorado: chat no autorizado")
                        continue
                    texto = mensaje.get("text", "").strip()
                    logging.info("Mensaje recibido del chat autorizado: %r", texto)
                    coincidencia = re.fullmatch(r"/respuesta\s+(\w+)\s+(.+)", texto, re.I)
                    valor = coincidencia.group(2) if coincidencia and coincidencia.group(1) == id_ else texto
                    posibles = [opcion for opcion in botones if normalizar_opcion(opcion) == normalizar_opcion(valor)]
                    if len(posibles) == 1:
                        ventana.after(0, aplicar, posibles[0])
                    else:
                        logging.info("Mensaje ignorado: no corresponde a una opcion")
        except RuntimeError as error:
            logging.error("Error de Telegram: %s", error)
            if not terminado.is_set():
                ventana.after(0, estado.set, str(error))

    def cerrar():
        terminado.set()
        ventana.destroy()

    ventana.protocol("WM_DELETE_WINDOW", cerrar)
    threading.Thread(target=recibir, daemon=True).start()
    ventana.mainloop()


if __name__ == "__main__":
    main()
