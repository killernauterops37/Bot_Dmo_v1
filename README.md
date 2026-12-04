# Bot DMO v1

Proyecto Python para Digimon Masters Online (DMO), con interfaz gráfica, reconocimiento visual OCR, configuración de combate y gestión de notificaciones.

## Características

- Panel de control desarrollado con Tkinter.
- Reconocimiento de nombres mediante Windows OCR.
- Configuración de ataques, habilidades, pociones y tiempos de recarga.
- Calibración visual de la barra de habilidades.
- Pausa manual y detección de pérdida de foco.
- Registro de eventos y notificaciones mediante Telegram.
- Grabación de recorridos y herramientas de diagnóstico visual.

## Requisitos

- Windows 10 u 11.
- Python compatible con las dependencias del proyecto.
- Tkinter, PyAutoGUI, Pillow, pynput y componentes Windows Runtime OCR.
- Conexión a Internet para las notificaciones de Telegram (opcional).

## Instalación

```powershell
git clone https://github.com/killernauterops37/Bot_Dmo_v1.git
cd Bot_Dmo_v1
python -m venv .venv_panel
```

El archivo `requirements.txt` está pendiente de incorporación. Por ahora, es necesario instalar las dependencias del proyecto antes de ejecutarlo en un equipo nuevo.

## Ejecución

Una vez instalado el entorno, abre `Iniciar_Bot.bat` o ejecuta:

```powershell
.\.venv_panel\Scripts\python.exe control_bot.py
```

## Estructura del proyecto

| Archivo | Responsabilidad |
|---|---|
| `control_bot.py` | Interfaz gráfica y coordinación |
| `bot_dmo.py` | Lógica principal |
| `bot_por_nombre.py` | Selección de objetivos |
| `habilidades.py` | Configuración de habilidades y pociones |
| `deteccion_recarga.py` | Lectura visual de recargas |
| `leer_nombres.py` | Reconocimiento OCR |
| `vigilancia.py` | Supervisión de eventos |
| `alertas_telegram.py` | Notificaciones |
| `recorrido.py` | Gestión de recorridos |
| `config_habilidades.json` | Configuración guardada |

## Seguridad y privacidad

Las credenciales de Telegram, capturas locales, registros y entornos virtuales están excluidos mediante `.gitignore`. No publiques tokens ni archivos con información personal. Respeta las normas del juego y utiliza las herramientas únicamente en entornos autorizados.

## Estado del desarrollo

- [x] Primera versión del panel y módulos principales.
- [x] Control de versiones y respaldo en GitHub.
- [ ] Compatibilidad con distintas resoluciones.
- [ ] Pruebas de estabilidad prolongadas.
- [ ] Archivo `requirements.txt` e instalación reproducible.
- [ ] Mejoras en la documentación y registros persistentes.

## Autor

Samuel — [killernauterops37](https://github.com/killernauterops37).

Proyecto en desarrollo. La versión actual requiere pruebas adicionales de funcionamiento; no se garantiza compatibilidad con todas las configuraciones. Proyecto independiente, no afiliado oficialmente a DMO.
