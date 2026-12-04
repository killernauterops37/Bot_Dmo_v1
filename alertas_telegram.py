"""Envío opcional de alertas (texto o captura) a un chat privado de Telegram."""
import io
import json
import os
import uuid
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen


def _credenciales():
    ruta = Path(__file__).with_name("telegram_config.json")
    config = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    token = os.environ.get("BOT_DMO_TELEGRAM_TOKEN") or config.get("token")
    chat_id = os.environ.get("BOT_DMO_TELEGRAM_CHAT_ID") or config.get("chat_id")
    if not token or not chat_id:
        raise RuntimeError("Telegram no está configurado: ejecuta configurar_telegram.py.")
    return token, chat_id


def configurado():
    try:
        _credenciales()
        return True
    except (RuntimeError, OSError, ValueError):
        return False


def _llamar(metodo, datos, tipo, espera=20):
    token, _ = _credenciales()
    solicitud = Request(f"https://api.telegram.org/bot{token}/{metodo}", data=datos,
                        headers={"Content-Type": tipo}, method="POST")
    try:
        with urlopen(solicitud, timeout=espera) as respuesta:
            resultado = json.load(respuesta)
    except Exception:
        # La URL contiene el token: no mostrar excepciones de red que puedan revelarlo.
        raise RuntimeError("No se pudo enviar la alerta de Telegram; revisa la conexión y la configuración.") from None
    if not resultado.get("ok"):
        raise RuntimeError("Telegram no aceptó la alerta; revisa la configuración.")
    return resultado.get("result")


def _formulario(campos):
    return urlencode(campos).encode("utf-8"), "application/x-www-form-urlencoded"


def chat_autorizado():
    """Id del único chat al que se envía y del que se aceptan respuestas."""
    return str(_credenciales()[1])


def recibir(offset=None, espera=10):
    """Mensajes y pulsaciones de botones nuevos (getUpdates con espera larga)."""
    campos = {"timeout": espera, "allowed_updates": json.dumps(["message", "callback_query"])}
    if offset is not None:
        campos["offset"] = offset
    try:
        return _llamar("getUpdates", *_formulario(campos), espera=espera + 10) or []
    except RuntimeError:
        raise RuntimeError("No se pudo recibir de Telegram (¿conexión, u otro programa leyendo el bot?).") from None


def responder_boton(id_consulta, texto=""):
    """Quita el "cargando" del botón pulsado en Telegram y muestra un aviso corto."""
    _llamar("answerCallbackQuery", *_formulario({"callback_query_id": id_consulta, "text": texto[:190]}))


def quitar_botones(id_mensaje):
    """Quita los botones de un mensaje ya respondido."""
    _llamar("editMessageReplyMarkup", *_formulario({"chat_id": chat_autorizado(), "message_id": id_mensaje,
                                                    "reply_markup": json.dumps({"inline_keyboard": []})}))


def enviar_alerta(mensaje):
    _, chat_id = _credenciales()
    datos = urlencode({"chat_id": chat_id, "text": mensaje}).encode("utf-8")
    _llamar("sendMessage", datos, "application/x-www-form-urlencoded")


def enviar_foto(imagen, mensaje, botones=None):
    """Envía una imagen de PIL con un texto (máx. 1024 caracteres); devuelve el id del mensaje.

    botones: filas de [(texto, dato)] que se muestran bajo la foto (teclado en línea).
    """
    _, chat_id = _credenciales()
    archivo = io.BytesIO()
    imagen = imagen.convert("RGB")
    if imagen.width > 1600:
        imagen = imagen.resize((1600, round(imagen.height * 1600 / imagen.width)))
    imagen.save(archivo, format="JPEG", quality=75 if imagen.width > 800 else 90)
    limite = uuid.uuid4().hex
    partes = []
    campos = [("chat_id", chat_id), ("caption", mensaje[:1024])]
    if botones:
        teclado = [[{"text": texto, "callback_data": dato} for texto, dato in fila] for fila in botones]
        campos.append(("reply_markup", json.dumps({"inline_keyboard": teclado})))
    for nombre, valor in campos:
        partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode("utf-8"))
    partes.append(f'--{limite}\r\nContent-Disposition: form-data; name="photo"; filename="pantalla.jpg"\r\n'
                  f'Content-Type: image/jpeg\r\n\r\n'.encode("utf-8") + archivo.getvalue() + b"\r\n")
    partes.append(f"--{limite}--\r\n".encode("utf-8"))
    enviado = _llamar("sendPhoto", b"".join(partes), f"multipart/form-data; boundary={limite}")
    return (enviado or {}).get("message_id")
