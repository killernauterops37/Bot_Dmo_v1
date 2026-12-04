import time

import pyautogui


def porcentaje_barra(imagen, x_inicio, x_fin, y, color):
    ancho, alto = imagen.size
    inicio = round(x_inicio * ancho / 1911)
    fin = round(x_fin * ancho / 1911)
    fila = round(y * alto / 1068)
    if fin <= inicio or not 1 <= fila < alto - 1:
        raise ValueError("La resolución de pantalla no permite leer las barras.")
    llenos = 0
    for x in range(inicio, fin):
        # El texto blanco cubre parte de la barra; buscar en filas vecinas
        # permite leer el color sin contar cada carácter como vida perdida.
        for y_actual in range(max(0, fila - 2), min(alto, fila + 3)):
            rojo, verde, azul = imagen.getpixel((x, y_actual))[:3]
            if color == "rojo":
                coincide = rojo > 100 and rojo > verde + 40 and rojo > azul + 30
            else:
                coincide = azul > 100 and azul > rojo + 40
            if coincide:
                llenos += 1
                break
    return round(100 * llenos / (fin - inicio))


def leer_pantalla():
    imagen = pyautogui.screenshot()
    hp = porcentaje_barra(imagen, 99, 228, 124, "rojo")
    ds = porcentaje_barra(imagen, 99, 228, 138, "azul")
    barra_enemigo = porcentaje_barra(imagen, 825, 975, 54, "rojo")
    return hp, ds, barra_enemigo >= 5


def main():
    print("Tienes 4 segundos para volver a DMO. Ctrl+C detiene la prueba.")
    time.sleep(4)
    try:
        while True:
            hp, ds, objetivo_visible = leer_pantalla()
            objetivo = "visible" if objetivo_visible else "sin detectar"
            print(f"HP {hp}% | DS {ds}% | Objetivo {objetivo}")
            time.sleep(0.7)
    except KeyboardInterrupt:
        print("\nPrueba terminada.")


if __name__ == "__main__":
    main()