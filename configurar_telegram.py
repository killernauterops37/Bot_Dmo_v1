"""Configura el chat privado de Telegram para las alertas del bot."""
import getpass
import json
from pathlib import Path
from urllib.request import urlopen

from alertas_telegram import enviar_alerta


def main():
    print("Abre tu bot en Telegram y envíale /start antes de continuar.")
    token = getpass.getpass("Pega aquí el token de BotFather (no se mostrará): ").strip()
    if not token or any(c.isspace() for c in token):
        print("El token está vacío o tiene espacios. Vuelve a intentarlo.")
        return
    try:
        with urlopen(f"https://api.telegram.org/bot{token}/getUpdates", timeout=10) as respuesta:
            datos = json.load(respuesta)
    except Exception:
        print("No pude conectar con Telegram. Revisa el token y la conexión.")
        return
    chats = {}
    for evento in datos.get("result", []):
        mensaje = evento.get("message", {})
        chat = mensaje.get("chat", {})
        if chat.get("type") == "private" and chat.get("id") is not None:
            chats[chat["id"]] = chat.get("first_name", "Chat privado")
    if not chats:
        print("No encontré un mensaje privado. Abre tu bot, envíale /start y vuelve a ejecutar este programa.")
        return
    opciones = list(chats.items())
    for numero, (chat_id, nombre) in enumerate(opciones, 1):
        print(f"{numero}. {nombre} (chat {chat_id})")
    try:
        seleccion = int(input("Número de tu chat: "))
        if not 1 <= seleccion <= len(opciones):
            raise ValueError
    except ValueError:
        print("Selección inválida; no se guardó la configuración.")
        return
    ruta = Path(__file__).with_name("telegram_config.json")
    ruta.write_text(json.dumps({"token": token, "chat_id": opciones[seleccion - 1][0]}), encoding="utf-8")
    print("Configuración guardada en telegram_config.json. Mantén ese archivo privado.")
    if input("¿Enviar un mensaje de prueba? (s/n): ").strip().lower() == "s":
        try:
            enviar_alerta("Prueba de alerta del bot DMO: Telegram está conectado.")
            print("Mensaje de prueba enviado. Revisa Telegram.")
        except RuntimeError as error:
            print(error)


if __name__ == "__main__":
    main()
