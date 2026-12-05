"""Carga la configuración del proyecto desde config/*.yaml y fija las rutas.

Nada de reglas de negocio vive en el código: las loterías, el plan de premios, los precios y los modelos
se leen de los YAML. Los precios del módulo del curso se reemplazan por los de config/precios.yaml.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import time
from functools import lru_cache
from pathlib import Path

import yaml

from .curso_agentes import precios as _precios_curso


def raiz_proyecto() -> Path:
    """La carpeta del proyecto: la variable ESCRUTINIO_RAIZ o la que contiene src/."""
    if os.environ.get("ESCRUTINIO_RAIZ"):
        return Path(os.environ["ESCRUTINIO_RAIZ"]).resolve()
    return Path(__file__).resolve().parents[2]


RAIZ = raiz_proyecto()
CARPETA_CONFIG = RAIZ / "config"
CARPETA_DATOS = RAIZ / "datos"
CARPETA_FIXTURES = RAIZ / "fixtures"
CARPETA_CONOCIMIENTO = RAIZ / "conocimiento"
CARPETA_SALIDAS = RAIZ / "salidas"
CARPETA_GRABACIONES = RAIZ / "grabaciones"

DIAS = {"lunes": 0, "martes": 1, "miercoles": 2, "jueves": 3, "viernes": 4, "sabado": 5, "domingo": 6}
NOMBRE_DIA = {v: k for k, v in DIAS.items()}


def leer_yaml(nombre: str) -> dict:
    return yaml.safe_load((CARPETA_CONFIG / nombre).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Loteria:
    codigo: str
    nombre: str
    dia: int          # 0 = lunes
    hora: time
    fuente_a: str     # URL lógica
    fuente_b: str     # URL lógica

    def url(self, fuente: str) -> str:
        return {"A": self.fuente_a, "B": self.fuente_b}[fuente]


@dataclass(frozen=True)
class Publicacion:
    minutos_espera_inicial: int
    intervalo_reintento_min: int
    ventana_reintento_min: int


@lru_cache(maxsize=1)
def _loterias_yaml() -> dict:
    return leer_yaml("loterias.yaml")


def loterias() -> dict[str, Loteria]:
    salida = {}
    for codigo, d in _loterias_yaml()["loterias"].items():
        h, m = (int(x) for x in str(d["hora"]).split(":"))
        salida[codigo] = Loteria(codigo=codigo, nombre=d["nombre"], dia=DIAS[d["dia"]], hora=time(h, m),
                                 fuente_a=d["fuentes"]["A"], fuente_b=d["fuentes"]["B"])
    return salida


def loteria(codigo: str) -> Loteria:
    todas = loterias()
    if codigo not in todas:
        raise ValueError(f"Lotería desconocida «{codigo}». Válidas: {', '.join(todas)}.")
    return todas[codigo]


def publicacion() -> Publicacion:
    return Publicacion(**_loterias_yaml()["publicacion"])


def zona_horaria() -> str:
    return _loterias_yaml()["zona_horaria"]


def lista_blanca() -> frozenset[str]:
    """Las diez URL lógicas autorizadas."""
    return frozenset(u for l in loterias().values() for u in (l.fuente_a, l.fuente_b))


@lru_cache(maxsize=1)
def plan_premios() -> dict:
    return leer_yaml("plan_premios.yaml")


@lru_cache(maxsize=1)
def precios() -> dict:
    return leer_yaml("precios.yaml")


def modelos() -> dict:
    return leer_yaml("modelos.yaml")


def aplicar_precios() -> None:
    """Pone los precios de config/precios.yaml en la tabla del módulo del curso (la que usa costo_usd)."""
    datos = precios()
    for nombre, p in datos["modelos"].items():
        _precios_curso.PRECIOS[nombre] = dict(p)
    _precios_curso.FECHA_PRECIOS = str(datos["fecha"])


aplicar_precios()
