"""La búsqueda en los documentos propios (capa 5): BM25 del laboratorio 6B (`curso_agentes/busqueda.py`), k = 3.

Indexa `conocimiento/` (un párrafo por fragmento). La usan el nodo Q y la herramienta `buscar_documentos` del agente.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from .configuracion import CARPETA_CONOCIMIENTO
from .curso_agentes.busqueda import Indice, formato, indexar_carpeta

K = 3


@lru_cache(maxsize=4)
def indice(carpeta: str | None = None) -> Indice:
    return indexar_carpeta(Path(carpeta or CARPETA_CONOCIMIENTO))


def buscar(consulta: str, k: int = K, carpeta: str | None = None) -> list[dict]:
    """Los k fragmentos más parecidos, con su documento y su puntaje (solo los que comparten alguna palabra)."""
    return indice(str(carpeta) if carpeta else None).buscar(consulta, k=k)


def buscador(carpeta: Path | None = None):
    """La función de búsqueda que se inyecta al agente (carpeta vacía = la falla simulada «sin documentos»)."""
    return lambda consulta: buscar(consulta, carpeta=str(carpeta) if carpeta else None)


__all__ = ["K", "buscar", "buscador", "formato", "indice"]
