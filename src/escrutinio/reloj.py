"""El reloj inyectado: uno real y uno simulado, para que las pruebas no esperen tiempo real.

Lo que entra al modelo nunca lleva la hora real: el flujo usa siempre el reloj que se le inyecta.
"""
from __future__ import annotations

import time as _time
from datetime import datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

ZONA = ZoneInfo("America/Bogota")


class Reloj(Protocol):
    def ahora(self) -> datetime: ...

    def esperar(self, minutos: float) -> None: ...


class RelojReal:
    """La hora de Bogotá y una espera de verdad."""

    def ahora(self) -> datetime:
        return datetime.now(ZONA).replace(microsecond=0)

    def esperar(self, minutos: float) -> None:
        _time.sleep(minutos * 60)


class RelojSimulado:
    """Empieza en una hora fija y avanza solo cuando el flujo espera. Registra cada espera."""

    def __init__(self, inicio: datetime | None = None):
        """Sin `inicio`, el flujo lo fija a la hora del sorteo en el nodo K."""
        if inicio is not None and inicio.tzinfo is None:
            inicio = inicio.replace(tzinfo=ZONA)
        self._ahora = inicio
        self.esperas: list[float] = []

    @property
    def fijado(self) -> bool:
        return self._ahora is not None

    def ahora(self) -> datetime:
        if self._ahora is None:
            raise RuntimeError("El reloj simulado no tiene hora: fíjala con fijar().")
        return self._ahora

    def esperar(self, minutos: float) -> None:
        self.esperas.append(minutos)
        self._ahora = self._ahora + timedelta(minutes=minutos)

    def fijar(self, momento: datetime) -> None:
        """Mueve el reloj a un momento dado (por ejemplo, a la hora de la primera consulta)."""
        if momento.tzinfo is None:
            momento = momento.replace(tzinfo=ZONA)
        self._ahora = momento


def iso(momento: datetime) -> str:
    """La hora en texto, siempre igual: AAAA-MM-DDTHH:MM:SS-05:00."""
    return momento.isoformat(timespec="seconds")
