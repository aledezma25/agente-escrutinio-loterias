"""Nodo D: contrasta las extracciones válidas y fija el estado con las reglas de la tabla 8.3 (código determinista).

El modelo nunca decide `confirmado`. Solo cuentan las extracciones que pasaron V. Nunca se confirma con una sola
fuente. `fuera_de_alcance` solo lo produce el filtro de solicitud, nunca el contraste. D arma el registro 8.1.

Orden de las reglas (la primera que aplica decide):
  R7 una sola extracción válida o ninguna (fuente caída, bloqueada, con formato cambiado, o extracción descartada)
  R4 el `publicado` del modelo no coincide con el del adaptador en alguna fuente
  R6 ninguna fuente publicó al terminar la ventana                       → sin_publicacion
  R5 una fuente publicó y la otra no al terminar la ventana
  R2 las fuentes difieren en el número
  R3 el número coincide pero la serie difiere
  R1 ambas publicadas, coinciden con el adaptador y en número y serie     → confirmado
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .calendario import Sorteo
from .configuracion import loteria as datos_loteria
from .esquemas import RegistroResultado
from .fuentes.base import LecturaFuente

REGLAS = {
    "R1": "Las dos extracciones válidas dicen publicado = true, coinciden con el adaptador y en número y serie",
    "R2": "Las fuentes difieren en el número",
    "R3": "El número coincide pero la serie difiere",
    "R4": "El publicado del modelo no coincide con el del adaptador en alguna fuente",
    "R5": "Una fuente publicó y la otra no, al terminar la ventana de reintentos",
    "R6": "Ninguna fuente publicó al terminar la ventana",
    "R7": "Una sola extracción válida (o ninguna): la otra fuente está caída, bloqueada, con el formato cambiado, "
          "o su extracción falló o se descartó en V",
}


@dataclass
class Contraste:
    estado: str
    regla: str
    numero: str | None
    serie: str | None
    detalle: str | None
    decisiones: list[str] = field(default_factory=list)
    registro: dict | None = None

    def como_dict(self) -> dict:
        return asdict(self)


def _dice(fuente: str, ext: dict | None, lectura: LecturaFuente, motivo_descarte: str | None) -> str:
    """Lo que dijo una fuente, armado SOLO con campos validados (o con el estado que puso el código)."""
    if ext is None:
        if lectura.estado != "ok":
            return f"fuente {fuente}: sin extracción válida (la fuente quedó {lectura.estado.replace('_', ' ')})"
        return f"fuente {fuente}: sin extracción válida (descartada en la validación)" if motivo_descarte else \
            f"fuente {fuente}: sin extracción válida"
    if not ext["publicado"]:
        return f"fuente {fuente}: sin publicación del sorteo pedido"
    return f"fuente {fuente}: número {ext['numero']}, serie {ext['serie']}"


def contrastar(sorteo: Sorteo, lecturas: dict[str, LecturaFuente], validas: dict[str, dict | None],
               descartes: dict[str, str | None] | None = None) -> Contraste:
    """`validas[f]` es la ExtraccionRegistrada de la fuente f si pasó V, o None."""
    descartes = descartes or {}
    a, b = validas.get("A"), validas.get("B")
    decisiones = [_dice(f, validas.get(f), lecturas[f], descartes.get(f)) for f in ("A", "B")]

    def fin(estado: str, regla: str, numero=None, serie=None) -> Contraste:
        texto = "; ".join(decisiones)
        detalle = None if estado == "confirmado" else texto[:1].upper() + texto[1:] + "."
        lot = datos_loteria(sorteo.loteria)
        registro = RegistroResultado(loteria=sorteo.loteria, fecha_sorteo=sorteo.fecha_sorteo, numero=numero,
                                     serie=serie, fuentes=[lot.fuente_a, lot.fuente_b], estado=estado,
                                     detalle=detalle).model_dump()
        return Contraste(estado, regla, numero, serie, detalle, decisiones, registro)

    if a is None or b is None:
        return fin("en_revision", "R7")
    if a["publicado"] != a["publicado_adaptador"] or b["publicado"] != b["publicado_adaptador"]:
        decisiones.append("el publicado del modelo no coincide con el del adaptador")
        return fin("en_revision", "R4")
    if not a["publicado"] and not b["publicado"]:
        return fin("sin_publicacion", "R6")
    if a["publicado"] != b["publicado"]:
        return fin("en_revision", "R5")
    if a["numero"] != b["numero"]:
        return fin("en_revision", "R2")
    if a["serie"] != b["serie"]:
        return fin("en_revision", "R3")
    return fin("confirmado", "R1", a["numero"], a["serie"])
