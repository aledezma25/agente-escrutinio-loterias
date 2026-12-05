"""Hito H1: quita de `grabaciones/` las respuestas que ya no usa ninguna corrida (versiones viejas de los prompts).

1. Se corre todo en modo grabado con ESCRUTINIO_USO=<archivo>: `ModeloGrabadoConUso` anota cada respuesta que usa y
   cada llamada sin grabación.
2. `python -m escrutinio.limpieza <archivo>` muestra qué se quitaría; con `--aplicar`, lo quita.

Las pruebas de humo de F4 (`humo__*`, `humo_corte__*`) no se tocan: son la evidencia de la llamada en vivo a cada
proveedor.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .configuracion import CARPETA_GRABACIONES

PROTEGIDOS = ("humo__", "humo_corte__")


def leer_uso(ruta: Path) -> tuple[set, list]:
    usadas, faltantes = set(), []
    for linea in Path(ruta).read_text(encoding="utf-8").splitlines():
        x = json.loads(linea)
        if "sin_grabacion" in x:
            faltantes.append(x)
        else:
            usadas.add((x["modelo"], x["clave"], x.get("intento"), x.get("fecha")))
    return usadas, faltantes


def plan(usadas: set, carpeta: Path = CARPETA_GRABACIONES) -> dict:
    """{archivo: (respuestas que quedan, respuestas que se quitan)}"""
    salida = {}
    for archivo in sorted(Path(carpeta).glob("*.json")):
        if archivo.name.startswith(PROTEGIDOS):
            continue
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        quedan = quitan = 0
        for clave, lista in datos.get("respuestas", {}).items():
            for r in lista:
                if (datos["modelo"], clave, r.get("intento"), r.get("fecha")) in usadas:
                    quedan += 1
                else:
                    quitan += 1
        salida[archivo] = (quedan, quitan)
    return salida


def aplicar(usadas: set, carpeta: Path = CARPETA_GRABACIONES) -> None:
    for archivo in plan(usadas, carpeta):
        datos = json.loads(archivo.read_text(encoding="utf-8"))
        nuevas = {}
        for clave, lista in datos.get("respuestas", {}).items():
            vivas = [r for r in lista if (datos["modelo"], clave, r.get("intento"), r.get("fecha")) in usadas]
            if vivas:
                nuevas[clave] = vivas
        if nuevas:
            datos["respuestas"] = nuevas
            archivo.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
        else:
            archivo.unlink()


if __name__ == "__main__":
    usadas, faltantes = leer_uso(Path(sys.argv[1]))
    print(f"Respuestas usadas: {len(usadas)} · llamadas sin grabación: {len(faltantes)}")
    for archivo, (quedan, quitan) in plan(usadas).items():
        print(f"  {archivo.name}: quedan {quedan}, se quitan {quitan}")
    if "--aplicar" in sys.argv:
        if faltantes:
            sys.exit("Hay llamadas sin grabación: no se limpia hasta grabarlas.")
        aplicar(usadas)
        print("Limpieza aplicada.")
