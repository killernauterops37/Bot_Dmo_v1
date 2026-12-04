import time
import ctypes

import pyautogui as teclado


def juego_activo():
    ventana = ctypes.windll.user32.GetForegroundWindow()
    titulo = ctypes.create_unicode_buffer(512)
    ctypes.windll.user32.GetWindowTextW(ventana, titulo, len(titulo))
    return titulo.value.startswith("Client Version ")


def farmear(leer_pantalla, debe_parar, rotacion=None):
    from habilidades import Rotacion, etiqueta
    rotacion = rotacion or Rotacion()
    lecturas_sin_objetivo = 0
    curacion_pendiente = None
    ultimo_tab = float("-inf")
    ultima_busqueda_visual = float("-inf")
    sin_objetivo_desde = None
    ultimo_movimiento = float("-inf")

    while not debe_parar():
        if not juego_activo():
            return "Pausa: la ventana del juego no está activa."
        hp, ds, objetivo_visible = leer_pantalla()
        ahora = time.monotonic()

        pocion = rotacion.usar_pocion(ahora, hp, ds)
        if pocion:
            print(f"Poción: {etiqueta(pocion['tecla'])}", flush=True)

        if hp is None or ds is None or hp <= 0:
            return "Pausa: OmegaA está sin HP o no pude leer sus barras."

        if curacion_pendiente is not None:
            momento, hp_anterior, ds_anterior = curacion_pendiente
            if ahora - momento < 2:
                time.sleep(0.2)
                continue
            if (hp < 45 and hp <= hp_anterior) or (ds < 25 and ds <= ds_anterior):
                return "Pausa: Alt+2 no recuperó el recurso que estaba bajo."
            curacion_pendiente = None

        if hp < 45 or ds < 25:
            from teclas import pulsar
            pulsar("alt2")
            curacion_pendiente = (ahora, hp, ds)
        elif objetivo_visible:
            sin_objetivo_desde = None
            lecturas_sin_objetivo = 0
            skill = rotacion.usar_skill(ahora)
            if skill:
                print(f"Ataque: {etiqueta(skill)}", flush=True)
        else:
            if sin_objetivo_desde is None:
                sin_objetivo_desde = ahora
            lecturas_sin_objetivo += 1
            if lecturas_sin_objetivo >= 3 and ahora - ultimo_tab >= 1.5:
                from teclas import pulsar
                pulsar("tab")
                ultimo_tab = ahora
            elif ahora - sin_objetivo_desde >= 3 and ahora - ultima_busqueda_visual >= 8:
                from diagnostico_enemigos import detectar_etiquetas
                imagen = teclado.screenshot().convert("RGB")
                candidatos = detectar_etiquetas(imagen)
                # Vienen ordenados del más cercano al personaje al más lejano.
                # Los nombres aparecen sobre el modelo: se pulsa un poco por debajo.
                if candidatos:
                    _, alto = imagen.size
                    x0, _, x1, y1 = candidatos[0]
                    if juego_activo() and not debe_parar():
                        teclado.click((x0 + x1) // 2, min(alto - 1, y1 + round(alto * 0.045)))
                        print("Buscando objetivo visual; verificando selección", flush=True)
                ultima_busqueda_visual = time.monotonic()
            elif ahora - sin_objetivo_desde >= 5 and ahora - ultimo_movimiento >= 8:
                from recorrido import reproducir
                print("Buscando objetivos: reproduciendo recorrido", flush=True)
                reproducir(leer_pantalla, debe_parar)
                ultimo_movimiento = time.monotonic()

        time.sleep(0.2)

def main():
    from probar_pantalla import leer_pantalla

    print("Tienes 4 segundos para volver a DMO. Ctrl+C detiene el bot.")
    try:
        time.sleep(4)
        resultado = farmear(leer_pantalla, lambda: False)
        if resultado:
            print(resultado)
    except KeyboardInterrupt:
        print("\nBot detenido.")
    except teclado.FailSafeException:
        print("\nBot detenido por la protección de PyAutoGUI.")


if __name__ == "__main__":
    main()
