"""Panel para iniciar y detener el bot sin usar la terminal."""
import threading
import time
import tkinter as tk
from tkinter import ttk, simpledialog

import alertas_telegram
import habilidades
import registro_antimacro
from bot_dmo import juego_activo
from bot_por_nombre import buscar_y_atacar
from deteccion_recarga import Detector, capturar
from vigilancia import Vigilante

FUENTE = ("Segoe UI", 8)
MAX_LINEAS_LOG = 300
CUENTA_ATRAS = 5
LATIDO = 30 * 60  # cada cuánto avisar por Telegram que el bot sigue funcionando
COLORES = {"lista": ("●", "#2a2"), "carga": ("●", "#d33"), "vacia": ("○", "gray"), "cambio": ("?", "#e80")}
COLORES_LOG = {"hora": "#777", "ok": "#5e5", "aviso": "#fa4", "error": "#f55", "pausa": "#ff6", "info": "#6cf"}


def panel_en_primer_plano():
    """True si la ventana activa es de este programa (el usuario está usando el panel)."""
    import ctypes
    import os
    proceso = ctypes.c_ulong()
    ctypes.windll.user32.GetWindowThreadProcessId(ctypes.windll.user32.GetForegroundWindow(), ctypes.byref(proceso))
    return proceso.value == os.getpid()


def tipo_mensaje(mensaje):
    if mensaje.startswith("✓"):
        return "ok"
    if mensaje.startswith("⚠") or "sin efecto" in mensaje or "no cambia" in mensaje:
        return "aviso"
    if mensaje.startswith("Error") or "No pude" in mensaje:
        return "error"
    if mensaje.startswith(("Pausa", "Detenido", "Deteniendo")):
        return "pausa"
    if mensaje.startswith(("Objetivo encontrado", "Poción", "Bot activo", "Buscando")):
        return "info"
    return None


class Panel:
    def __init__(self, ventana):
        self.ventana = ventana
        self.detener = threading.Event()
        self.hilo = None
        self.cuenta = None
        self.rotacion = None
        self.detector = Detector()
        self.ultimo_log = None
        config = habilidades.cargar()
        self.nombres = config["nombres"]
        self.skills = [{"tecla": s["tecla"], "recarga": tk.StringVar(value=f"{s['recarga']:g}")}
                       for s in config["skills"]]
        self.pociones = [{"tecla": p["tecla"],
                          "condicion": tk.StringVar(value=habilidades.CONDICIONES[p["condicion"]]),
                          "valor": tk.StringVar(value=f"{p['valor']:g}")}
                         for p in config["pociones"]]

        ventana.title("Bot DMO v1")
        ventana.attributes("-topmost", True)
        ventana.resizable(False, False)
        ventana.option_add("*Font", FUENTE)
        self.estado = tk.StringVar(value="Detenido")
        self.tiempo_texto = tk.StringVar(value="Tiempo activo: 00:00:00")
        self.tiempo_acumulado = 0.0
        self.tiempo_inicio = None
        self.reiniciar_tiempo = True

        cabecera = tk.Frame(ventana)
        cabecera.pack(fill="x", padx=6, pady=(4, 2))
        self.iniciar = tk.Button(cabecera, text="▶ Iniciar", width=8, command=self.programar)
        self.iniciar.pack(side="left")
        self.continuar = tk.Button(cabecera, text="⟳ Continuar", width=10, command=self.programar_continuar)
        self.continuar.pack(side="left", padx=(3, 0))
        self.pausar = tk.Button(cabecera, text="■ Pausar", width=8, command=self.parar, state="disabled")
        self.pausar.pack(side="left", padx=(3, 0))
        self.plegar_boton = tk.Button(cabecera, text="▴", width=2, command=self.plegar)
        self.plegar_boton.pack(side="right")
        self.etiqueta_estado = tk.Label(ventana, textvariable=self.estado, anchor="w", justify="left",
                                        wraplength=300, fg="#333")
        self.etiqueta_estado.pack(fill="x", padx=6)
        tk.Label(ventana, textvariable=self.tiempo_texto, anchor="w", fg="#555").pack(fill="x", padx=6)

        self.cuerpo = tk.Frame(ventana)
        self.cuerpo.pack(fill="x")
        fila_basico = tk.Frame(self.cuerpo)
        fila_basico.pack(fill="x", padx=6, pady=(2, 0))
        self.solo_basico = tk.BooleanVar(value=config["solo_basico"])
        tk.Checkbutton(fila_basico, text="Solo golpe básico (sin skills) — tecla", variable=self.solo_basico,
                       padx=0, command=self.aplicar_modo).pack(side="left")
        self.tecla_basico = ttk.Combobox(fila_basico, width=4, state="readonly", font=FUENTE,
                                         values=[habilidades.etiqueta(t) for t in habilidades.SKILLS_DISPONIBLES])
        self.tecla_basico.set(habilidades.etiqueta(config["tecla_basico"]))
        self.tecla_basico.pack(side="left", padx=(3, 0))
        self.marco_skills = tk.LabelFrame(self.cuerpo, text="Skills (prioridad de arriba a abajo)", padx=3, pady=1)
        self.marco_skills.pack(fill="x", padx=6, pady=2)
        self.marco_pociones = tk.LabelFrame(self.cuerpo, text="Pociones", padx=3, pady=1)
        self.marco_pociones.pack(fill="x", padx=6, pady=2)
        fila_calibrar = tk.Frame(self.cuerpo)
        fila_calibrar.pack(fill="x", padx=6, pady=(2, 2))
        self.calibrar_boton = tk.Button(fila_calibrar, text="Calibrar iconos", command=self.programar_calibracion)
        self.calibrar_boton.pack(side="left", padx=(0, 4))
        self.estado_calibracion = tk.Label(fila_calibrar, fg="gray")
        self.estado_calibracion.pack(side="left")
        fila_telegram = tk.Frame(self.cuerpo)
        fila_telegram.pack(fill="x", padx=6, pady=(0, 2))
        self.avisar = tk.BooleanVar(value=config["telegram"] and alertas_telegram.configurado())
        self.vigilar = self.avisar.get()  # copia para el hilo de vigilancia
        self.avisar.trace_add("write", lambda *_: setattr(self, "vigilar", self.avisar.get()))
        tk.Checkbutton(fila_telegram, text="Avisar por Telegram (estado, ventanas, fallos)",
                       variable=self.avisar, padx=0).pack(side="left")
        tk.Button(fila_telegram, text="Probar", padx=4, pady=0, command=self.probar_telegram).pack(side="right")
        fila_historial = tk.Frame(self.cuerpo)
        fila_historial.pack(fill="x", padx=6, pady=(0, 2))
        tk.Button(fila_historial, text="Historial de antimacros", padx=4, pady=0,
                  command=self.ver_historial).pack(side="left")
        self.resumen_historial = tk.Label(fila_historial, fg="gray")
        self.resumen_historial.pack(side="left", padx=(4, 0))

        marco_log = tk.LabelFrame(ventana, text="Registro", padx=2, pady=2)
        marco_log.pack(fill="both", padx=6, pady=(2, 6))
        self.registro = tk.Text(marco_log, height=9, width=48, wrap="word", state="disabled",
                                font=("Consolas", 8), bg="#000", fg="#ddd", relief="flat",
                                selectbackground="#444", padx=3, pady=2)
        for etiqueta, color in COLORES_LOG.items():
            self.registro.tag_config(etiqueta, foreground=color)
        barra = tk.Scrollbar(marco_log, command=self.registro.yview)
        self.registro.config(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        self.registro.pack(side="left", fill="both", expand=True)

        self.redibujar()
        self.mostrar_calibracion()
        ventana.protocol("WM_DELETE_WINDOW", self.cerrar)
        self.motivo_pausa = None
        self.pausa_manual = False
        self.pausa_antimacro = False  # el bot está parado por un antimacro (se reanuda solo si se acierta)
        self.inicio_bot = None       # momento en que arrancó la sesión actual
        self.ultimo_latido = None
        self.objetivos = 0
        self.descripcion_bot = ""
        self.vigilante = Vigilante(
            # También en la pausa por antimacro: así se ve el aviso de respuesta correcta.
            debe_vigilar=lambda: (self.hilo is not None and self.hilo.is_alive()) or self.pausa_antimacro,
            al_detectar=self.ventana_detectada,
            informar=lambda mensaje: self.ventana.after(0, self.log, mensaje),
            usar_telegram=lambda: self.vigilar,
            al_responder_bien=lambda: self.ventana.after(0, self.reanudar_tras_antimacro))
        self.vigilante.iniciar()
        self.actualizar_tiempo()
        self.actualizar_resumen_historial()
        if not alertas_telegram.configurado():
            self.log("⚠ Telegram sin configurar: ejecuta configurar_telegram.py")
        self.actualizar_botones(False)
        if self.nombres:
            self.log(f"Panel listo. Continuar retoma: {', '.join(self.nombres)}")
        else:
            self.log("Panel listo. Pulsa Iniciar y escribe el Digimon.")
        self.colocar()
        self.ventana.after(500, self.refrescar_indicadores)
        self.ventana.after(30000, self.latido)

    # ---------- Ventana ----------

    def colocar(self):
        self.ventana.update_idletasks()
        ancho = self.ventana.winfo_reqwidth()
        alto = self.ventana.winfo_reqheight()
        x = max(0, self.ventana.winfo_screenwidth() - ancho - 12)
        y = max(0, self.ventana.winfo_screenheight() - alto - 80)
        self.ventana.geometry(f"+{x}+{y}")

    def plegar(self):
        if self.cuerpo.winfo_ismapped():
            self.cuerpo.pack_forget()
            self.plegar_boton.config(text="▾")
        else:
            self.cuerpo.pack(fill="x", after=self.etiqueta_estado)
            self.plegar_boton.config(text="▴")
        self.colocar()

    def log(self, mensaje):
        self.registro.config(state="normal")
        if mensaje == self.ultimo_log:
            # Mensaje repetido: se reescribe la última línea con un contador.
            self.repeticiones += 1
            self.registro.delete("ultima", "end-1c")
            texto = f"{mensaje} (×{self.repeticiones})"
        else:
            self.ultimo_log = mensaje
            self.repeticiones = 1
            self.registro.mark_set("ultima", "end-1c")
            self.registro.mark_gravity("ultima", "left")
            texto = mensaje
        self.registro.insert("end-1c", time.strftime("%H:%M:%S "), "hora")
        self.registro.insert("end-1c", texto + "\n", tipo_mensaje(mensaje) or ())
        lineas = int(self.registro.index("end-1c").split(".")[0])
        if lineas > MAX_LINEAS_LOG:
            self.registro.delete("1.0", f"{lineas - MAX_LINEAS_LOG}.0")
        self.registro.see("end")
        self.registro.config(state="disabled")

    def informar(self, mensaje):
        """Mensaje del bot: va al estado y al registro."""
        if mensaje.startswith("Objetivo encontrado"):
            self.objetivos += 1
        self.estado.set(mensaje)
        self.log(mensaje)

    # ---------- Listas de skills y pociones ----------

    def _usadas(self):
        return {s["tecla"] for s in self.skills} | {p["tecla"] for p in self.pociones}

    def _fila_agregar(self, marco, disponibles, agregar):
        libres = [habilidades.etiqueta(t) for t in disponibles if t not in self._usadas()]
        if not libres:
            return
        fila = tk.Frame(marco)
        fila.pack(fill="x", pady=(2, 1))
        eleccion = ttk.Combobox(fila, values=libres, width=6, state="readonly", font=FUENTE)
        eleccion.set(libres[0])
        eleccion.pack(side="left")
        por_etiqueta = {habilidades.etiqueta(t): t for t in disponibles}
        tk.Button(fila, text="+ Agregar", padx=4, pady=0,
                  command=lambda: agregar(por_etiqueta[eleccion.get()])).pack(side="left", padx=(3, 0))

    def _botones_fila(self, fila, lista, indice):
        def quitar():
            lista.pop(indice)
            self.redibujar()

        def subir():
            lista[indice - 1], lista[indice] = lista[indice], lista[indice - 1]
            self.redibujar()

        tk.Button(fila, text="✕", width=2, padx=0, pady=0, command=quitar).pack(side="right")
        if indice:
            tk.Button(fila, text="▲", width=2, padx=0, pady=0, command=subir).pack(side="right", padx=(0, 2))

    def _indicador(self, fila, elemento):
        indicador = tk.Label(fila, text="●", fg="#bbb", padx=2)
        indicador.pack(side="left")
        elemento["indicador"] = indicador

    def dibujar_skills(self):
        for hijo in self.marco_skills.winfo_children():
            hijo.destroy()
        if not self.skills:
            tk.Label(self.marco_skills, text="Sin skills: agrega al menos una.", fg="gray").pack(anchor="w")
        for i, skill in enumerate(self.skills):
            fila = tk.Frame(self.marco_skills)
            fila.pack(fill="x")
            tk.Label(fila, text=habilidades.etiqueta(skill["tecla"]), width=5, anchor="w").pack(side="left")
            tk.Label(fila, text="cada").pack(side="left")
            tk.Spinbox(fila, from_=0.5, to=3600, increment=0.5, textvariable=skill["recarga"], width=4).pack(side="left")
            tk.Label(fila, text="s").pack(side="left")
            self._indicador(fila, skill)
            self._botones_fila(fila, self.skills, i)

        def agregar(tecla):
            self.skills.append({"tecla": tecla, "recarga": tk.StringVar(value=f"{habilidades.RECARGA_SKILL:g}")})
            self.redibujar()

        self._fila_agregar(self.marco_skills, habilidades.SKILLS_DISPONIBLES, agregar)

    def dibujar_pociones(self):
        for hijo in self.marco_pociones.winfo_children():
            hijo.destroy()
        if not self.pociones:
            tk.Label(self.marco_pociones, text="Sin pociones.", fg="gray").pack(anchor="w")
        for i, pocion in enumerate(self.pociones):
            fila = tk.Frame(self.marco_pociones)
            fila.pack(fill="x")
            tk.Label(fila, text=habilidades.etiqueta(pocion["tecla"]), width=5, anchor="w").pack(side="left")
            condicion = ttk.Combobox(fila, values=list(habilidades.CONDICIONES.values()), width=7,
                                     state="readonly", textvariable=pocion["condicion"], font=FUENTE)
            condicion.pack(side="left")
            tk.Spinbox(fila, from_=1, to=3600, increment=1, textvariable=pocion["valor"], width=4).pack(side="left", padx=(2, 0))
            self._indicador(fila, pocion)
            self._botones_fila(fila, self.pociones, i)

        def agregar(tecla):
            self.pociones.append({"tecla": tecla,
                                  "condicion": tk.StringVar(value=habilidades.CONDICIONES["hp"]),
                                  "valor": tk.StringVar(value=f"{habilidades.VALOR_POR_DEFECTO['hp']:g}")})
            self.redibujar()

        self._fila_agregar(self.marco_pociones, habilidades.POCIONES_DISPONIBLES, agregar)

    def redibujar(self):
        # Se dibujan las dos: una tecla usada en una lista deja de estar libre en la otra.
        self.dibujar_skills()
        self.dibujar_pociones()
        self.aplicar_modo()

    def leer_config(self):
        por_condicion = {v: k for k, v in habilidades.CONDICIONES.items()}
        config = habilidades.normalizar({
            "skills": [{"tecla": s["tecla"], "recarga": s["recarga"].get()} for s in self.skills],
            "pociones": [{"tecla": p["tecla"], "condicion": por_condicion.get(p["condicion"].get(), "cada"),
                          "valor": p["valor"].get()} for p in self.pociones],
            "nombres": self.nombres,
            "telegram": self.avisar.get(),
            "solo_basico": self.solo_basico.get(),
            "tecla_basico": self.tecla_basico.get().lower(),
        })
        for skill, limpio in zip(self.skills, config["skills"]):
            skill["recarga"].set(f"{limpio['recarga']:g}")
        for pocion, limpio in zip(self.pociones, config["pociones"]):
            pocion["valor"].set(f"{limpio['valor']:g}")
        return config

    def bloquear_config(self, bloquear, widget=None):
        for hijo in (widget or self.cuerpo).winfo_children():
            if isinstance(hijo, ttk.Combobox):
                hijo.config(state="disabled" if bloquear else "readonly")
            elif isinstance(hijo, (tk.Button, tk.Entry, tk.Spinbox)):
                hijo.config(state="disabled" if bloquear else "normal")
            self.bloquear_config(bloquear, hijo)

    # ---------- Indicadores y calibración ----------

    def mostrar_calibracion(self):
        if self.detector.calibrado:
            self.estado_calibracion.config(text="Detección visual ✓", fg="green")
        else:
            self.estado_calibracion.config(text="Sin calibrar (por tiempo)", fg="gray")

    def refrescar_indicadores(self):
        try:
            elementos = [e for e in self.skills + self.pociones if e.get("indicador")]
            if self.hilo and self.hilo.is_alive() and self.rotacion is not None:
                estados = dict(self.rotacion.estado)
            elif self.detector.calibrado and juego_activo():
                estados = self.detector.estados([e["tecla"] for e in elementos], capturar())
            else:
                estados = None
            if estados is not None:
                for elemento in elementos:
                    texto, color = COLORES.get(estados.get(elemento["tecla"]), ("●", "#bbb"))
                    elemento["indicador"].config(text=texto, fg=color)
        except Exception:
            pass
        self.ventana.after(400, self.refrescar_indicadores)

    def programar_calibracion(self):
        if self.hilo and self.hilo.is_alive():
            return
        self.calibrar_boton.config(state="disabled")
        self.log("Calibrar: vuelve al juego con todas las skills listas")
        self.contar_calibracion(3)

    def contar_calibracion(self, segundos):
        if segundos:
            self.estado.set(f"Vuelve al juego con todo listo: {segundos}")
            self.ventana.after(1000, self.contar_calibracion, segundos - 1)
            return
        self.calibrar_boton.config(state="normal")
        if not juego_activo():
            self.informar("Calibración cancelada: el juego no estaba activo")
            return
        try:
            vacias = self.detector.calibrar()
        except Exception as error:
            self.informar(f"Error al calibrar: {error}")
            return
        self.informar("Calibrado. Revisa calibracion_revision.png")
        en_uso = [habilidades.etiqueta(t) for t in vacias if t in self._usadas()]
        if en_uso:
            self.log(f"⚠ Casillas vacías en tus listas: {', '.join(en_uso)}")
        self.mostrar_calibracion()

    # ---------- Inicio ----------

    def _config_para_iniciar(self):
        if self.hilo and self.hilo.is_alive() or self.cuenta is not None:
            return None
        if self.vigilante.pendiente:
            self.log("⚠ La ventana emergente parece seguir en pantalla; resuélvela antes de seguir")
        config = self.leer_config()
        if not config["skills"] and not config["solo_basico"]:
            self.informar("Agrega al menos una skill antes de iniciar")
            return None
        return config

    def programar(self):
        config = self._config_para_iniciar()
        if config is not None:
            self.pedir_nombres(lambda nombres: self.iniciar_bot(config, nombres, nueva_sesion=True))

    def programar_continuar(self):
        """Retoma con los mismos Digimon, sin volver a preguntar."""
        config = self._config_para_iniciar()
        if config is None:
            return
        if not self.nombres:
            self.pedir_nombres(lambda nombres: self.iniciar_bot(config, nombres, nueva_sesion=False))
        else:
            self.log("Continuando con la búsqueda anterior")
            self.iniciar_bot(config, self.nombres, nueva_sesion=False)

    def actualizar_botones(self, activo):
        self.iniciar.config(state="disabled" if activo else "normal")
        self.continuar.config(state="disabled" if activo or not self.nombres else "normal")
        self.pausar.config(state="normal" if activo else "disabled")
        self.bloquear_config(activo)
        self.aplicar_modo()

    def aplicar_modo(self):
        """Con "Solo golpe básico" la lista de skills no se usa: se muestra desactivada."""
        if str(self.iniciar["state"]) != "disabled":  # con el bot activo ya está todo bloqueado
            self.bloquear_config(self.solo_basico.get(), self.marco_skills)
        self.marco_skills.config(fg="gray" if self.solo_basico.get() else "black")

    def pedir_nombres(self, continuar):
        dialogo = tk.Toplevel(self.ventana)
        dialogo.title("Buscar Digimon")
        dialogo.attributes("-topmost", True)
        dialogo.resizable(False, False)
        dialogo.transient(self.ventana)
        tk.Label(dialogo, text="¿Qué Digimon quieres buscar?").pack(anchor="w", padx=8, pady=(8, 2))
        filas = tk.Frame(dialogo)
        filas.pack(fill="x", padx=8)
        campos = []
        aviso = tk.Label(dialogo, fg="#d33")

        def dibujar(valores):
            for hijo in filas.winfo_children():
                hijo.destroy()
            campos.clear()
            for i, valor in enumerate(valores):
                fila = tk.Frame(filas)
                fila.pack(fill="x", pady=1)
                campo = tk.Entry(fila, width=24)
                campo.insert(0, valor)
                campo.pack(side="left")
                campos.append(campo)
                if len(valores) > 1:
                    tk.Button(fila, text="✕", width=2, padx=0, pady=0,
                              command=lambda i=i: quitar(i)).pack(side="left", padx=(3, 0))
            campos[-1].focus_set()

        def quitar(indice):
            dibujar([c.get() for j, c in enumerate(campos) if j != indice])

        def agregar():
            dibujar([c.get() for c in campos] + [""])

        def empezar(_evento=None):
            nombres = [c.get().strip() for c in campos if c.get().strip()]
            if not nombres:
                aviso.config(text="Escribe al menos un nombre.")
                return
            dialogo.destroy()
            continuar(nombres)

        tk.Button(dialogo, text="+ Agregar otro Digimon", command=agregar).pack(anchor="w", padx=8, pady=(4, 0))
        aviso.pack(anchor="w", padx=8)
        botones = tk.Frame(dialogo)
        botones.pack(fill="x", padx=8, pady=(2, 8))
        tk.Button(botones, text="Cancelar", width=9, command=dialogo.destroy).pack(side="right")
        tk.Button(botones, text="▶ Empezar", width=9, command=empezar).pack(side="right", padx=(0, 4))
        dialogo.bind("<Return>", empezar)
        dialogo.bind("<Escape>", lambda _e: dialogo.destroy())
        dibujar(list(self.nombres) or [""])
        dialogo.update_idletasks()
        x = max(0, self.ventana.winfo_rootx() - dialogo.winfo_reqwidth() - 8)
        dialogo.geometry(f"+{x}+{self.ventana.winfo_rooty()}")
        dialogo.grab_set()

    def iniciar_bot(self, config, nombres, nueva_sesion=True):
        self.reiniciar_tiempo = nueva_sesion
        self.nombres = nombres
        config["nombres"] = nombres
        try:
            habilidades.guardar(config)
        except OSError as error:
            self.log(f"No pude guardar la configuración: {error}")
        self.rotacion = habilidades.Rotacion(
            config, self.detector,
            informar=lambda mensaje: self.ventana.after(0, self.log, mensaje),
            puede_pulsar=lambda: juego_activo() and not self.detener.is_set())
        self.log(f"Buscando: {', '.join(nombres)}")
        if config["solo_basico"]:
            modo = f"Modo: solo golpe básico (tecla {habilidades.etiqueta(config['tecla_basico'])}), sin skills"
        else:
            modo = "Skills: " + ", ".join(f"{habilidades.etiqueta(s['tecla'])} ({s['recarga']:g} s)" for s in config["skills"])
        pociones = "Pociones: " + (", ".join(habilidades.describir_pocion(p) for p in config["pociones"]) or "ninguna")
        self.log(modo)
        self.log(pociones)
        self.descripcion_bot = f"🎯 Buscando: {', '.join(nombres)}\n⚔️ {modo}\n🧪 {pociones}"
        if self.detector.calibrado:
            try:
                estados = self.detector.estados(self.rotacion.teclas())
            except Exception:
                estados = {}
            vacias = [habilidades.etiqueta(t) for t, e in estados.items() if e == "vacia"]
            cambiadas = [habilidades.etiqueta(t) for t, e in estados.items() if e == "cambio"]
            if vacias:
                self.log(f"⚠ Vacías en la barra (no se usarán): {', '.join(vacias)}")
            if cambiadas:
                self.log(f"⚠ Iconos distintos a la calibración: {', '.join(cambiadas)}. "
                         "Se usan por tiempo; recalibra con todo listo.")
        else:
            self.log("Sin calibrar: las teclas se usan solo por tiempo")
        self.log("Vigilancia de ventanas emergentes activa" + (" (avisos por Telegram)" if self.vigilar else ""))
        self.detener.clear()
        self.pausa_manual = False
        self.pausa_antimacro = False
        self.motivo_pausa = None
        self.actualizar_botones(True)
        self.log(f"Vuelve al juego: empieza en {CUENTA_ATRAS} s")
        self.contar(CUENTA_ATRAS, nombres)

    def contar(self, segundos, nombres):
        if self.detener.is_set():
            self.terminado("Detenido")
        elif segundos:
            self.estado.set(f"Vuelve al juego: {segundos} s")
            self.cuenta = self.ventana.after(1000, self.contar, segundos - 1, nombres)
        else:
            self.cuenta = None
            if self.reiniciar_tiempo:
                self.tiempo_acumulado = 0.0
            self.tiempo_inicio = time.monotonic()
            self.inicio_bot = self.ultimo_latido = time.monotonic()
            self.objetivos = 0
            self.informar("Bot activo")
            self.hilo = threading.Thread(target=self.trabajar, args=(nombres,), daemon=True)
            self.hilo.start()
            self.avisar_telegram(f"▶️ Bot DMO iniciado ({time.strftime('%H:%M')})\n{self.descripcion_bot}")

    @staticmethod
    def _duracion(segundos):
        minutos = int(segundos // 60)
        return f"{minutos // 60} h {minutos % 60} min" if minutos >= 60 else f"{minutos} min"

    def actualizar_tiempo(self):
        segundos = self.tiempo_acumulado
        if self.tiempo_inicio is not None:
            segundos += time.monotonic() - self.tiempo_inicio
        segundos = int(segundos)
        horas, resto = divmod(segundos, 3600)
        minutos, segundos = divmod(resto, 60)
        self.tiempo_texto.set(f"Tiempo activo: {horas:02d}:{minutos:02d}:{segundos:02d}")
        self.ventana.after(1000, self.actualizar_tiempo)

    def _resumen_sesion(self):
        if self.inicio_bot is None:
            return ""
        return (f"⏱ Activo: {self._duracion(time.monotonic() - self.inicio_bot)} · "
                f"objetivos encontrados: {self.objetivos}")

    def latido(self):
        """Cada LATIDO segundos con el bot en marcha: aviso de que todo va bien."""
        self.ventana.after(30000, self.latido)
        if not (self.hilo and self.hilo.is_alive()) or self.detener.is_set() or self.ultimo_latido is None:
            return
        if time.monotonic() - self.ultimo_latido < LATIDO:
            return
        self.ultimo_latido = time.monotonic()
        self.avisar_telegram(f"✅ Bot DMO funcionando correctamente ({time.strftime('%H:%M')})\n"
                             f"{self._resumen_sesion()}\n📋 Estado: {self.estado.get()}")

    def trabajar(self, nombres):
        def informar(mensaje):
            self.ventana.after(0, self.informar, mensaje)
        try:
            mensaje = buscar_y_atacar(nombres, self.detener.is_set, informar, self.rotacion) or "Pausado"
        except Exception as error:
            mensaje = f"Error: {error}"
        self.ventana.after(0, self.terminado, mensaje)

    def terminado(self, mensaje):
        if self.tiempo_inicio is not None:
            self.tiempo_acumulado += time.monotonic() - self.tiempo_inicio
            self.tiempo_inicio = None
        resumen = self._resumen_sesion()
        if self.motivo_pausa:
            # Ventana emergente: el aviso (con captura) ya lo mandó la vigilancia.
            mensaje, self.motivo_pausa = self.motivo_pausa, None
        elif mensaje.startswith("Error"):
            # Fallo del bot: avisar siempre.
            self.avisar_telegram(f"❌ Bot DMO falló y se detuvo ({time.strftime('%H:%M')})\n{mensaje}\n{resumen}".strip())
        elif not self.pausa_manual and mensaje not in ("Pausado", "Detenido") and not panel_en_primer_plano():
            # Se paró solo (HP bajo, juego sin foco…): avisar si no estás delante.
            self.avisar_telegram(f"⏸ Bot DMO se detuvo ({time.strftime('%H:%M')}): {mensaje}\n{resumen}".strip())
        self.inicio_bot = self.ultimo_latido = None
        self.pausa_manual = False
        self.informar(mensaje)
        self.actualizar_botones(False)
        if self.nombres:
            self.log(f"Pulsa Continuar para retomar ({', '.join(self.nombres)})")

    # ---------- Telegram y ventanas emergentes ----------

    def ventana_detectada(self, tipo, texto):
        """Lo llama el hilo de vigilancia: detiene el bot de inmediato."""
        self.motivo_pausa = f"⚠ Pausa: ventana de {tipo} detectada"
        # Solo se reanuda solo si lo que paró al bot (estando en marcha) fue un antimacro.
        en_marcha = (self.hilo is not None and self.hilo.is_alive()) or self.cuenta is not None
        self.pausa_antimacro = tipo == "antimacro" and (en_marcha or self.pausa_antimacro)
        self.detener.set()
        self.ventana.after(0, self.log, f"⚠ {tipo.upper()} en pantalla: «{texto[:80]}»")
        # El historial se escribe justo después en el hilo de vigilancia.
        self.ventana.after(1500, self.actualizar_resumen_historial)

    def reanudar_tras_antimacro(self, intentos=10):
        """El juego confirmó la respuesta del antimacro: retoma la búsqueda sin pulsar Continuar."""
        if not self.pausa_antimacro:
            if not (self.hilo and self.hilo.is_alive() or self.cuenta is not None):
                self.log("Pulsa Continuar para retomar" if self.nombres else "Pulsa Iniciar para empezar")
            return
        if self.hilo and self.hilo.is_alive() or self.cuenta is not None:
            # El bot todavía se está deteniendo: esperar un poco.
            if intentos > 0:
                self.ventana.after(1000, self.reanudar_tras_antimacro, intentos - 1)
            return
        self.pausa_antimacro = False
        if not self.nombres:
            self.log("Pulsa Iniciar para empezar")
            return
        self.log("▶ Respuesta correcta: el bot se reanuda solo")
        self.programar_continuar()

    def avisar_telegram(self, mensaje, foto=False):
        if not self.vigilar:
            return

        def enviar():
            try:
                if foto:
                    import pyautogui
                    alertas_telegram.enviar_foto(pyautogui.screenshot(), mensaje)
                else:
                    alertas_telegram.enviar_alerta(mensaje)
                self.ventana.after(0, self.log, "Aviso enviado a Telegram")
            except Exception as error:
                self.ventana.after(0, self.log, f"Error: {error}")

        threading.Thread(target=enviar, daemon=True).start()

    def actualizar_resumen_historial(self):
        filas = registro_antimacro.cargar()
        hoy = time.strftime("%Y-%m-%d")
        de_hoy = sum(1 for f in filas if f["inicio"].startswith(hoy))
        self.resumen_historial.config(text=f"{len(filas)} en total · {de_hoy} hoy")

    def ver_historial(self):
        filas = list(reversed(registro_antimacro.cargar()))
        ventana = tk.Toplevel(self.ventana)
        ventana.title("Historial de antimacros")
        ventana.attributes("-topmost", True)
        correctos = sum(1 for f in filas if f["resultado"] == registro_antimacro.RESPUESTA_CORRECTA)
        cerrados = correctos + sum(1 for f in filas if f["resultado"] == "ventana cerrada")
        juego_cerrado = sum(1 for f in filas if f["resultado"] == "el juego se cerró")
        tk.Label(ventana, anchor="w", text=f"Total: {len(filas)}   ·   resueltos: {cerrados} "
                                             f"({correctos} confirmados)   ·   "
                                             f"el juego se cerró: {juego_cerrado}").pack(fill="x", padx=8, pady=(6, 2))
        columnas = {"inicio": ("Fecha y hora", 120), "duracion_s": ("Duró", 45), "resultado": ("Resultado", 130),
                    "telegram": ("Telegram", 80), "pregunta": ("Pregunta", 330), "respuesta": ("Respuesta", 90)}
        marco = tk.Frame(ventana)
        marco.pack(fill="both", expand=True, padx=8)
        tabla = ttk.Treeview(marco, columns=list(columnas), show="headings", height=12)
        for clave, (titulo, ancho) in columnas.items():
            tabla.heading(clave, text=titulo)
            tabla.column(clave, width=ancho, anchor="w", stretch=clave == "pregunta")
        barra = tk.Scrollbar(marco, command=tabla.yview)
        tabla.config(yscrollcommand=barra.set)
        barra.pack(side="right", fill="y")
        tabla.pack(side="left", fill="both", expand=True)
        for fila in filas:
            duracion = f"{fila['duracion_s']} s" if fila["duracion_s"] else "—"
            tabla.insert("", "end", iid=fila["id"], values=(fila["inicio"], duracion, fila["resultado"],
                                                             fila["telegram"] or "—", fila["pregunta"] or "—",
                                                             fila.get("respuesta") or "—"))

        def ver_captura(_evento=None):
            import os
            elegida = tabla.selection()
            fila = next((f for f in filas if elegida and f["id"] == elegida[0]), None)
            if fila and fila["captura"] and (registro_antimacro.CARPETA / fila["captura"]).exists():
                os.startfile(registro_antimacro.CARPETA / fila["captura"])

        def ver_confirmacion():
            import os
            elegida = tabla.selection()
            fila = next((f for f in filas if elegida and f["id"] == elegida[0]), None)
            nombre = fila.get("captura_respuesta") if fila else ""
            if nombre and (registro_antimacro.CARPETA / nombre).exists():
                os.startfile(registro_antimacro.CARPETA / nombre)

        def abrir_carpeta():
            import os
            registro_antimacro.CARPETA.mkdir(exist_ok=True)
            os.startfile(registro_antimacro.CARPETA)

        def editar_respuesta():
            elegida = tabla.selection()
            fila = next((f for f in filas if elegida and f["id"] == elegida[0]), None)
            if not fila:
                return
            respuesta = simpledialog.askstring("Respuesta", "Escribe la respuesta que seleccionaste:",
                                               initialvalue=fila.get("respuesta", ""), parent=ventana)
            if respuesta is None:
                return
            registro_antimacro.guardar_respuesta(fila["id"], respuesta)
            fila["respuesta"] = respuesta.strip()
            tabla.set(fila["id"], "respuesta", fila["respuesta"] or "—")

        tabla.bind("<Double-1>", ver_captura)
        botones = tk.Frame(ventana)
        botones.pack(fill="x", padx=8, pady=6)
        tk.Button(botones, text="Ver captura", command=ver_captura).pack(side="left")
        tk.Button(botones, text="Ver confirmación", command=ver_confirmacion).pack(side="left", padx=(4, 0))
        tk.Button(botones, text="Guardar respuesta", command=editar_respuesta).pack(side="left", padx=(4, 0))
        tk.Button(botones, text="Abrir carpeta", command=abrir_carpeta).pack(side="left", padx=(4, 0))
        tk.Button(botones, text="Cerrar", command=ventana.destroy).pack(side="right")
        if not filas:
            tk.Label(ventana, text="Todavía no se ha detectado ningún antimacro.", fg="gray").pack(pady=(0, 6))

    def probar_telegram(self):
        if not alertas_telegram.configurado():
            self.log("⚠ Telegram sin configurar: ejecuta configurar_telegram.py")
            return
        self.log("Enviando prueba con captura a Telegram…")
        vigilar, self.vigilar = self.vigilar, True
        self.avisar_telegram("🧪 Prueba del bot DMO: así llegarán los avisos de antimacro.", foto=True)
        self.vigilar = vigilar

    def parar(self):
        self.pausa_manual = True
        self.pausa_antimacro = False
        self.detener.set()
        if self.cuenta is not None:
            self.ventana.after_cancel(self.cuenta)
            self.cuenta = None
            self.terminado("Pausado")
        else:
            self.informar("Deteniendo…")
            self.pausar.config(state="disabled")

    def cerrar(self):
        self.pausa_manual = True
        self.vigilante.detener()
        self.detener.set()
        if self.cuenta is not None:
            self.ventana.after_cancel(self.cuenta)
            self.cuenta = None
        if self.hilo and self.hilo.is_alive():
            self.ventana.after(100, self.cerrar)
        else:
            self.ventana.destroy()


if __name__ == "__main__":
    ventana = tk.Tk()
    Panel(ventana)
    ventana.mainloop()
