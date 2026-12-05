"""Fechas escritas como las escriben las fuentes: larga en español, corta, abreviada e ISO."""
from __future__ import annotations

from datetime import date

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]


def a_fecha(valor) -> date:
    return valor if isinstance(valor, date) else date.fromisoformat(str(valor))


def larga(valor) -> str:
    """«martes 10 de noviembre de 2026»."""
    d = a_fecha(valor)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]} de {d.year}"


def corta(valor) -> str:
    """«10/11/2026»."""
    d = a_fecha(valor)
    return f"{d.day:02d}/{d.month:02d}/{d.year}"


def abreviada(valor) -> str:
    """«10 NOV 2026»."""
    d = a_fecha(valor)
    return f"{d.day:02d} {MESES[d.month - 1][:3].upper()} {d.year}"


def dia_semana(valor) -> str:
    return DIAS[a_fecha(valor).weekday()]
