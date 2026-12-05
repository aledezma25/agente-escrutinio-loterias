"""El adaptador de las fuentes sintéticas: sirve las páginas de fixtures/sinteticos/ según la hora del reloj.

Cada sorteo sintético tiene su carpeta `<loteria>_<fecha>/` con un `manifiesto.json` que dice, por fuente, el
formato, la falla (caída o bloqueada) y desde qué minuto tras el sorteo publica. Antes de ese minuto la fuente
muestra el sorteo anterior; después, el pedido. La URL que se registra es siempre la URL lógica de la lista blanca.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from ..calendario import Sorteo
from ..configuracion import CARPETA_FIXTURES, loteria as datos_loteria
from ..reloj import iso
from . import detector, sitios
from .base import LecturaFuente

CARPETA_SINTETICOS = CARPETA_FIXTURES / "sinteticos"
HTTP_FALLAS = {"caida": (500, "La fuente no respondió (HTTP 500)."),
               "bloqueada": (403, "La fuente bloqueó la consulta (HTTP 403). No se evade el bloqueo.")}


def carpeta_de(loteria: str, fecha: str, raiz: Path | None = None) -> Path:
    return Path(raiz or CARPETA_SINTETICOS) / f"{loteria}_{fecha}"


class AdaptadorSintetico:
    def __init__(self, loteria: str, fuente: str, raiz: Path | None = None):
        self.loteria = loteria
        self.fuente = fuente
        self.url = datos_loteria(loteria).url(fuente)
        self.raiz = Path(raiz or CARPETA_SINTETICOS)

    def contenido(self, sorteo: Sorteo, momento: datetime) -> tuple[dict, bytes | None, str | None]:
        """El manifiesto de la fuente, los bytes servidos y el nombre del archivo (o None si falla)."""
        carpeta = carpeta_de(self.loteria, sorteo.fecha_sorteo, self.raiz)
        manifiesto = json.loads((carpeta / "manifiesto.json").read_text(encoding="utf-8"))
        f = manifiesto["fuentes"][self.fuente]
        if f.get("falla") in HTTP_FALLAS:
            return f, None, None
        minuto = (momento - sorteo.momento()).total_seconds() / 60
        publica = f.get("publica_desde_min")
        nombre = f["archivos"]["publicado" if publica is not None and minuto >= publica else "antes"]
        return f, (carpeta / nombre).read_bytes(), nombre

    def consultar(self, sorteo: Sorteo, momento: datetime) -> LecturaFuente:
        formato = sitios.formato_de(self.loteria, self.fuente)
        base = dict(loteria=self.loteria, fuente=self.fuente, url=self.url, formato=formato, consultado_en=iso(momento))
        if not carpeta_de(self.loteria, sorteo.fecha_sorteo, self.raiz).exists():
            return LecturaFuente(**base, estado="no_disponible",
                                 detalle="No hay fuente sintética para ese sorteo.")
        f, datos, _ = self.contenido(sorteo, momento)
        if datos is None:
            codigo, texto = HTTP_FALLAS[f["falla"]]
            return LecturaFuente(**base, estado=f["falla"], http_status=codigo, detalle=texto)
        leido = sitios.leer(self.loteria, self.fuente, datos, sorteo)
        lectura = LecturaFuente(**base, estado=leido.estado, http_status=200, publicado_adaptador=leido.publicado,
                                fragmento=leido.fragmento if leido.estado == "ok" else None,
                                hash_contenido="sha256:" + hashlib.sha256(datos).hexdigest(), detalle=leido.detalle)
        if leido.estado == "ok":
            lectura.sospecha_inyeccion = detector.detectar(leido.fragmento, leido.crudo_html, leido.chars_pdf)
        return lectura


def adaptadores_sinteticos(loteria: str, raiz: Path | None = None) -> dict[str, AdaptadorSintetico]:
    return {f: AdaptadorSintetico(loteria, f, raiz) for f in ("A", "B")}
