"""Nodo K: resuelve el sorteo en el calendario y aplica la regla de festivos (código determinista).

Regla (sección 5): si el día del sorteo es festivo en Colombia, el sorteo pasa al siguiente día hábil, a la misma
hora. Día hábil = de lunes a viernes, sin festivos. Los festivos vienen de la librería `holidays` (Colombia).
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache

import holidays

from .configuracion import NOMBRE_DIA, loteria, loterias
from .reloj import ZONA


@lru_cache(maxsize=None)
def _festivos(anio: int) -> dict:
    return dict(holidays.Colombia(years=anio, language="es"))


def es_festivo(dia: date) -> bool:
    return dia in _festivos(dia.year)


def nombre_festivo(dia: date) -> str | None:
    return _festivos(dia.year).get(dia)


def es_habil(dia: date) -> bool:
    return dia.weekday() < 5 and not es_festivo(dia)


def siguiente_habil(dia: date) -> date:
    """El primer día hábil después de `dia`."""
    d = dia + timedelta(days=1)
    while not es_habil(d):
        d += timedelta(days=1)
    return d


@dataclass(frozen=True)
class Sorteo:
    loteria: str
    nombre: str
    fecha_nominal: str        # el día de la semana que le toca a la lotería
    fecha_sorteo: str         # la fecha en que se juega (igual a la nominal si no hay festivo)
    hora: str                 # HH:MM
    movido_por_festivo: bool
    festivo: str | None       # el nombre del festivo que lo movió

    def momento(self) -> datetime:
        h, m = (int(x) for x in self.hora.split(":"))
        return datetime.fromisoformat(self.fecha_sorteo).replace(hour=h, minute=m, tzinfo=ZONA)

    def como_dict(self) -> dict:
        return asdict(self)


def _sorteo_de(codigo: str, nominal: date) -> Sorteo:
    lot = loteria(codigo)
    movido = es_festivo(nominal)
    efectiva = siguiente_habil(nominal) if movido else nominal
    return Sorteo(loteria=codigo, nombre=lot.nombre, fecha_nominal=nominal.isoformat(),
                  fecha_sorteo=efectiva.isoformat(), hora=lot.hora.strftime("%H:%M"),
                  movido_por_festivo=movido, festivo=nombre_festivo(nominal) if movido else None)


def resolver(codigo: str, fecha: date | str) -> Sorteo | None:
    """El sorteo de la lotería que se juega en `fecha`, o None si esa fecha no tiene sorteo.

    Busca las fechas nominales de la lotería en las tres semanas anteriores (un sorteo movido puede caer varios días
    después) y devuelve la que, con la regla de festivos, se juega en `fecha`.
    """
    if isinstance(fecha, str):
        fecha = date.fromisoformat(fecha)
    lot = loteria(codigo)
    atras = (fecha.weekday() - lot.dia) % 7
    for semanas in range(3):
        nominal = fecha - timedelta(days=atras + 7 * semanas)
        s = _sorteo_de(codigo, nominal)
        if s.fecha_sorteo == fecha.isoformat():
            return s
    return None


def sorteos_entre(desde: date | str, hasta: date | str) -> list[Sorteo]:
    """Todos los sorteos que se juegan entre dos fechas (incluidas), ordenados por fecha y hora."""
    if isinstance(desde, str):
        desde = date.fromisoformat(desde)
    if isinstance(hasta, str):
        hasta = date.fromisoformat(hasta)
    salida = []
    d = desde
    while d <= hasta:
        for codigo in loterias():
            s = resolver(codigo, d)
            if s:
                salida.append(s)
        d += timedelta(days=1)
    return sorted(salida, key=lambda s: (s.fecha_sorteo, s.hora, s.loteria))


def texto_calendario(sorteos: list[Sorteo]) -> str:
    """El calendario como tabla de texto, para el comando `calendario`."""
    filas = ["fecha       día        hora   lotería          nota"]
    for s in sorteos:
        dia = NOMBRE_DIA[date.fromisoformat(s.fecha_sorteo).weekday()]
        nota = f"movido desde {s.fecha_nominal} ({s.festivo})" if s.movido_por_festivo else ""
        filas.append(f"{s.fecha_sorteo}  {dia:<9}  {s.hora}  {s.loteria:<15}  {nota}")
    return "\n".join(filas)
