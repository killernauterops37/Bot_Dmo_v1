"""Uso de las skills y pociones que el usuario agrega en el panel."""
import json
import time
from pathlib import Path

from deteccion_recarga import brillo_casilla, capturar, reacciono
from teclas import pulsar

RUTA = Path(__file__).with_name("config_habilidades.json")

# Teclas que se pueden agregar a cada lista (las de la barra del juego).
SKILLS_DISPONIBLES = [f"f{n}" for n in range(1, 9)] + [str(n) for n in range(1, 9)]
POCIONES_DISPONIBLES = [f"alt{n}" for n in range(1, 9)] + [str(n) for n in range(1, 9)]

# Cuándo se usa una poción.
CONDICIONES = {"cada": "Cada (s)", "hp": "HP < %", "ds": "DS < %"}
VALOR_POR_DEFECTO = {"cada": 60.0, "hp": 60.0, "ds": 40.0}
RECARGA_SKILL = 3.0
# Golpe básico: el puño de la barra (fila C, tecla 1). Una orden de ataque basta
# para que el Digimon siga golpeando; se repite por si se pierde.
TECLA_BASICO = "1"
INTERVALO_BASICO = 2.0

# Tiempo mínimo entre dos skills seguidas para no pisar la animación anterior.
PAUSA_ENTRE_SKILLS = 1.0
PAUSA_ENTRE_POCIONES = 0.5
# Aunque el icono diga "lista", no repetir la misma tecla antes de esto
# (el juego tarda un instante en mostrar el icono oscurecido).
PAUSA_MISMA_TECLA = 1.5
# Una poción por HP/DS no se repite antes de esto (la barra tarda en subir).
PAUSA_POCION_CONDICION = 3.0
# Cada cuánto se vuelve a mirar la barra.
INTERVALO_LECTURA = 0.15
# Tiempo para ver el icono entrar en recarga tras pulsar; si no, el juego ignoró la tecla.
ESPERA_CONFIRMACION = 1.2
# Tras tantos intentos sin ver cambio en el icono, se cuenta el uso igualmente.
MAX_FALLOS = 3


def etiqueta(tecla):
    if tecla.startswith("alt"):
        return f"Alt {tecla[3:]}"
    return tecla.upper()


def describir_pocion(pocion):
    if pocion["condicion"] == "cada":
        return f"{etiqueta(pocion['tecla'])} cada {pocion['valor']:g} s"
    return f"{etiqueta(pocion['tecla'])} si {pocion['condicion'].upper()} < {pocion['valor']:g}%"


def _numero(valor, defecto, minimo, maximo):
    try:
        return min(maximo, max(minimo, float(str(valor).replace(",", "."))))
    except (TypeError, ValueError):
        return defecto


def normalizar(datos):
    """Limpia una configuración (del archivo o del panel)."""
    config: dict = {"skills": [], "pociones": [], "nombres": []}
    usadas = set()
    for skill in datos.get("skills", []):
        tecla = str(skill.get("tecla", "")).lower()
        if tecla in SKILLS_DISPONIBLES and tecla not in usadas:
            usadas.add(tecla)
            config["skills"].append({"tecla": tecla, "recarga": _numero(skill.get("recarga"), RECARGA_SKILL, .5, 3600)})
    for pocion in datos.get("pociones", []):
        tecla = str(pocion.get("tecla", "")).lower()
        condicion = pocion.get("condicion", "cada")
        if tecla not in POCIONES_DISPONIBLES or tecla in usadas or condicion not in CONDICIONES:
            continue
        usadas.add(tecla)
        defecto = VALOR_POR_DEFECTO[condicion]
        valor = _numero(pocion.get("valor"), defecto, .5, 3600) if condicion == "cada" else _numero(pocion.get("valor"), defecto, 1, 99)
        config["pociones"].append({"tecla": tecla, "condicion": condicion, "valor": valor})
    config["nombres"] = [str(n).strip() for n in datos.get("nombres", []) if str(n).strip()]
    config["telegram"] = bool(datos.get("telegram", True))
    config["solo_basico"] = bool(datos.get("solo_basico", False))
    tecla_basico = str(datos.get("tecla_basico", TECLA_BASICO)).lower()
    config["tecla_basico"] = tecla_basico if tecla_basico in SKILLS_DISPONIBLES else TECLA_BASICO
    return config


def _migrar(viejo):
    """Convierte el formato antiguo (todas las teclas con casilla) al de listas."""
    skills = [{"tecla": t, "recarga": v.get("recarga", RECARGA_SKILL)}
              for t, v in viejo.items() if isinstance(v, dict) and v.get("activa") and not t.startswith("alt")]
    pociones = [{"tecla": t, "condicion": "cada", "valor": v.get("recarga", 60)}
                for t, v in viejo.items() if isinstance(v, dict) and v.get("activa") and t.startswith("alt")]
    return {"skills": skills, "pociones": pociones}


def cargar():
    datos = {"skills": [{"tecla": "f1", "recarga": RECARGA_SKILL}]}
    if RUTA.exists():
        try:
            leido = json.loads(RUTA.read_text(encoding="utf-8"))
            datos = leido if "skills" in leido else _migrar(leido)
        except (ValueError, OSError, AttributeError):
            pass
    return normalizar(datos)


def guardar(config):
    RUTA.write_text(json.dumps(normalizar(config), ensure_ascii=False, indent=2), encoding="utf-8")


class Rotacion:
    """Recuerda cuándo se usó cada tecla y decide cuál toca pulsar.

    Cada pulsación se confirma mirando el icono: si no entra en recarga en
    ESPERA_CONFIRMACION segundos, el juego la ignoró (p. ej. otra skill aún
    se estaba ejecutando) y la tecla se puede volver a intentar enseguida.
    """

    def __init__(self, config=None, detector=None, informar=None, puede_pulsar=None):
        config = normalizar(config) if config else cargar()
        self.detector = detector if detector is not None and detector.calibrado else None
        self.informar = informar or (lambda mensaje: None)
        self.puede_pulsar = puede_pulsar or (lambda: True)
        # Último estado visto de cada tecla; el panel lo lee para mostrarlo.
        self.estado = {}
        self.imagen = None
        self.ultima_lectura = float("-inf")
        self.solo_basico = config["solo_basico"]
        if self.solo_basico:
            # Sin skills: solo la tecla de ataque básico, sin confirmar por icono
            # (el puño no entra en recarga).
            self.skills = [(config["tecla_basico"], INTERVALO_BASICO)]
            self.sin_confirmar = {config["tecla_basico"]}
        else:
            self.skills = [(s["tecla"], s["recarga"]) for s in config["skills"]]
            self.sin_confirmar = set()
        self.pociones = config["pociones"]
        self.ultimo_uso = {}
        self.pendientes = {}  # tecla -> (momento, brillo del icono antes de pulsar)
        self.fallos = {}
        self.ultima_skill = float("-inf")
        self.ultima_pocion = float("-inf")

    def teclas(self):
        return [t for t, _ in self.skills] + [p["tecla"] for p in self.pociones]

    def tiene_pocion(self, condicion):
        return any(p["condicion"] == condicion for p in self.pociones)

    def _refrescar(self, ahora):
        if ahora - self.ultima_lectura < INTERVALO_LECTURA:
            return
        self.ultima_lectura = ahora
        try:
            self.imagen = capturar()
        except Exception:
            self.imagen = None
            return
        if self.detector is not None:
            try:
                self.estado = self.detector.estados(self.teclas(), self.imagen)
            except Exception:
                self.estado = {}
        self._confirmar(ahora)

    def _confirmar(self, ahora):
        for tecla, (momento, antes) in list(self.pendientes.items()):
            if reacciono(antes, brillo_casilla(self.imagen, tecla)):
                del self.pendientes[tecla]
                self.fallos[tecla] = 0
                self.ultimo_uso[tecla] = momento
                self.informar(f"✓ {etiqueta(tecla)} usada")
            elif ahora - momento >= ESPERA_CONFIRMACION:
                del self.pendientes[tecla]
                self.fallos[tecla] = self.fallos.get(tecla, 0) + 1
                if self.fallos[tecla] >= MAX_FALLOS:
                    # El icono no cambia nunca: contar el uso para no bloquear la rotación.
                    self.fallos[tecla] = 0
                    self.ultimo_uso[tecla] = momento
                    self.informar(f"{etiqueta(tecla)}: el icono no cambia; se cuenta como usada")
                else:
                    self.informar(f"{etiqueta(tecla)} sin efecto; se reintentará")

    def _pulsar(self, tecla, ahora):
        antes = brillo_casilla(self.imagen, tecla)
        pulsar(tecla)
        if tecla in self.sin_confirmar:
            self.ultimo_uso[tecla] = ahora
            self.informar(f"Golpe básico ({etiqueta(tecla)})")
        elif antes is None:
            self.ultimo_uso[tecla] = ahora  # Sin captura no se puede confirmar.
        else:
            self.pendientes[tecla] = (ahora, antes)

    def _lista(self, tecla, recarga, ahora):
        if tecla in self.pendientes:
            return False
        pasado = ahora - self.ultimo_uso.get(tecla, float("-inf"))
        if tecla in self.sin_confirmar:
            return pasado >= recarga
        if self.detector is None:
            return pasado >= recarga
        # Con calibración: manda el icono; la "recarga" es solo el mínimo entre usos.
        if self.estado.get(tecla) in ("carga", "vacia"):
            return False
        return pasado >= max(recarga, PAUSA_MISMA_TECLA)

    def usar_skill(self, ahora=None):
        """Pulsa la primera skill de la lista que ya terminó su recarga. Devuelve la tecla o None."""
        ahora = time.monotonic() if ahora is None else ahora
        self._refrescar(ahora)
        if ahora - self.ultima_skill < PAUSA_ENTRE_SKILLS:
            return None
        for tecla, recarga in self.skills:
            if self._lista(tecla, recarga, ahora):
                if not self.puede_pulsar():
                    return None
                self._pulsar(tecla, ahora)
                self.ultima_skill = ahora
                return tecla
        return None

    def usar_pocion(self, ahora=None, hp=None, ds=None):
        """Pulsa la primera poción cuya condición se cumple. Devuelve la poción o None."""
        ahora = time.monotonic() if ahora is None else ahora
        self._refrescar(ahora)
        if ahora - self.ultima_pocion < PAUSA_ENTRE_POCIONES:
            return None
        for pocion in self.pociones:
            condicion, valor = pocion["condicion"], pocion["valor"]
            if condicion == "cada":
                minimo = valor
            else:
                actual = hp if condicion == "hp" else ds
                if actual is None or actual >= valor:
                    continue
                minimo = PAUSA_POCION_CONDICION
            if self._lista(pocion["tecla"], minimo, ahora):
                if not self.puede_pulsar():
                    return None
                self._pulsar(pocion["tecla"], ahora)
                self.ultima_pocion = ahora
                return pocion
        return None
