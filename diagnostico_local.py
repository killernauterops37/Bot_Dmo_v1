"""Local diagnostics, without recording credentials or exception arguments."""
import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import traceback

logger = logging.getLogger("bot_dmo.diagnostics")
logger.setLevel(logging.INFO)
logger.propagate = False
logger.addHandler(logging.NullHandler())


def configurar(ruta=None):
    if any(isinstance(h, RotatingFileHandler) for h in logger.handlers):
        return
    try:
        handler = RotatingFileHandler(ruta or Path(__file__).with_name("diagnostico.log"),
                                      maxBytes=512 * 1024, backupCount=3, encoding="utf-8")
    except OSError:
        return
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    logger.addHandler(handler)


def fallo(contexto, error):
    frames = traceback.extract_tb(error.__traceback__)
    ubicacion = " > ".join(f"{Path(f.filename).name}:{f.lineno} ({f.name})" for f in frames)
    logger.error("%s: %s | %s", contexto, type(error).__name__, ubicacion)
