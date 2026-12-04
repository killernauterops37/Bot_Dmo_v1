"""Lectura local de etiquetas mediante el reconocimiento de texto de Windows."""
import asyncio
import io
import re

from PIL import Image
from winrt.windows.media.ocr import OcrEngine
from winrt.windows.graphics.imaging import BitmapDecoder
from winrt.windows.storage.streams import InMemoryRandomAccessStream, DataWriter


def normalizar(texto):
    return re.sub(r"[^a-z0-9]", "", texto.casefold())


async def _leer(imagen, palabras=False):
    motor = OcrEngine.try_create_from_user_profile_languages()
    if motor is None:
        raise RuntimeError("Windows no tiene un idioma de reconocimiento de texto instalado.")
    buffer = io.BytesIO()
    imagen.save(buffer, format="PNG")
    flujo = InMemoryRandomAccessStream()
    escritor = DataWriter(flujo)
    escritor.write_bytes(buffer.getvalue())
    await escritor.store_async()
    await escritor.flush_async()
    escritor.detach_stream()
    flujo.seek(0)
    decodificador = await BitmapDecoder.create_async(flujo)
    bitmap = await decodificador.get_software_bitmap_async()
    resultado = await motor.recognize_async(bitmap)
    if not palabras:
        return resultado.text
    return [[(p.text, p.bounding_rect.x + p.bounding_rect.width / 2, p.bounding_rect.y + p.bounding_rect.height / 2)
             for p in linea.words] for linea in resultado.lines]


def leer_lineas(imagen, escala=1.5):
    """Lee el texto con posiciones: lista de líneas, cada una [(palabra, x, y)] en
    coordenadas de la imagen original."""
    imagen = imagen.convert("RGB")
    if escala != 1:
        imagen = imagen.resize((round(imagen.width * escala), round(imagen.height * escala)), Image.Resampling.LANCZOS)
    lineas = asyncio.run(_leer(imagen, palabras=True))
    return [[(texto, x / escala, y / escala) for texto, x, y in linea] for linea in lineas]


def leer(imagen, rojo=False, escala=3):
    imagen = imagen.convert("RGB")
    if rojo:
        imagen = imagen.point(lambda x: x)  # copia RGB antes del filtrado
        pixeles = imagen.load()
        for y in range(imagen.height):
            for x in range(imagen.width):
                r, g, b = pixeles[x, y]
                valor = 0 if r > 100 and r > g * 1.4 and r > b * 1.3 else 255
                pixeles[x, y] = (valor, valor, valor)
    if escala != 1:
        imagen = imagen.resize((round(imagen.width * escala), round(imagen.height * escala)), Image.Resampling.LANCZOS)
    return asyncio.run(_leer(imagen))
