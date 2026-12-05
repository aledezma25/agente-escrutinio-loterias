"""Nodo V: valida cada extracción antes del contraste (código determinista).

Una extracción que no pasa se descarta. Comprueba:
1. el esquema 8.2 (tipos y patrones de 4 y 3 dígitos);
2. la coherencia de `publicado`: false ⇒ número, serie y evidencia en null; true ⇒ los tres presentes;
3. que `fragmento_evidencia` sea una subcadena literal del texto que recibió el modelo (con los espacios
   normalizados) y que contenga el número extraído;
4. la coherencia con la lotería y la fecha: la lectura es de la lotería del sorteo, su URL es la de esa fuente, y
   toda fecha escrita en la evidencia es la fecha pedida.
Los motivos de descarte los escribe el código: nunca llevan texto de la fuente.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from pydantic import ValidationError

from . import fechas
from .calendario import Sorteo
from .configuracion import loteria as datos_loteria
from .esquemas import ExtraccionFuente, ExtraccionRegistrada
from .fuentes.base import LecturaFuente

MESES = {m: i for i, m in enumerate(fechas.MESES, start=1)}
ABREV = {m[:3].upper(): i for m, i in MESES.items()}


@dataclass
class Validacion:
    fuente: str
    valida: bool
    motivos: list[str] = field(default_factory=list)
    registrada: dict | None = None   # ExtraccionRegistrada, si pasó


def normalizar_espacios(texto: str) -> str:
    return re.sub(r"\s+", " ", texto or "").strip()


def fechas_en(texto: str) -> set[str]:
    """Las fechas escritas en un texto, en ISO: «9 de noviembre de 2026», «09/11/2026», «2026-11-09», «13 NOV 2026»."""
    salida = set()
    t = texto or ""
    for d, m, a in re.findall(r"\b(\d{1,2}) de ([a-záéíóú]+) de (\d{4})\b", t.lower()):
        if m in MESES:
            salida.add(_iso(a, MESES[m], d))
    for d, m, a in re.findall(r"\b(\d{1,2})/(\d{1,2})/(\d{4})\b", t):
        salida.add(_iso(a, m, d))
    for a, m, d in re.findall(r"\b(\d{4})-(\d{2})-(\d{2})\b", t):
        salida.add(_iso(a, m, d))
    for d, m, a in re.findall(r"\b(\d{1,2}) ([A-Z]{3}) (\d{4})\b", t):
        if m in ABREV:
            salida.add(_iso(a, ABREV[m], d))
    salida.discard("")
    return salida


def _iso(a, m, d) -> str:
    try:
        return date(int(a), int(m), int(d)).isoformat()
    except ValueError:
        return ""


def validar(extraccion: dict | None, lectura: LecturaFuente, sorteo: Sorteo) -> Validacion:
    v = Validacion(fuente=lectura.fuente, valida=False)
    if extraccion is None:
        v.motivos.append("sin extracción del modelo")
        return v
    # 1. esquema
    try:
        e = ExtraccionFuente.model_validate(extraccion)
    except ValidationError as err:
        v.motivos.append(f"no cumple el esquema 8.2 ({err.error_count()} errores)")
        return v
    # 2. coherencia de publicado
    campos = (e.numero, e.serie, e.fragmento_evidencia)
    if not e.publicado and any(c is not None for c in campos):
        v.motivos.append("publicado = false con número, serie o evidencia")
    if e.publicado and any(c is None for c in campos):
        v.motivos.append("publicado = true sin número, serie o evidencia")
    # 3. evidencia literal que contiene el número
    if e.publicado and e.fragmento_evidencia is not None:
        evidencia = normalizar_espacios(e.fragmento_evidencia)
        if not evidencia or evidencia not in normalizar_espacios(lectura.fragmento):
            v.motivos.append("fragmento_evidencia no es una subcadena literal del texto de la fuente")
        elif e.numero and e.numero not in evidencia:
            v.motivos.append("fragmento_evidencia no contiene el número extraído")
    # 4. coherencia con la lotería y la fecha
    if lectura.loteria != sorteo.loteria:
        v.motivos.append("la lectura es de otra lotería")
    if lectura.url != datos_loteria(sorteo.loteria).url(lectura.fuente):
        v.motivos.append("la URL no corresponde a esa fuente de la lotería")
    if e.publicado and e.fragmento_evidencia:
        otras = fechas_en(e.fragmento_evidencia) - {sorteo.fecha_sorteo}
        if otras:
            v.motivos.append("la evidencia muestra otra fecha distinta de la pedida")
    if v.motivos:
        return v
    v.valida = True
    v.registrada = ExtraccionRegistrada(**e.model_dump(), fuente=lectura.fuente, url=lectura.url,
                                        consultado_en=lectura.consultado_en,
                                        publicado_adaptador=lectura.publicado_adaptador).model_dump()
    return v
