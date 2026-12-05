"""La interfaz común de los adaptadores de fuentes y lo que devuelve una consulta."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime
from typing import Protocol

from ..calendario import Sorteo

# Estados de una consulta. Solo «ok» trae un fragmento para el nodo C.
ESTADOS = ("ok", "caida", "bloqueada", "formato_cambiado", "no_disponible")


@dataclass
class LecturaFuente:
    """Una consulta a una fuente. Todo es serializable: va al estado del grafo y al informe."""

    loteria: str
    fuente: str                     # "A" o "B"
    url: str                        # URL lógica (lista blanca). La pone el código, nunca el modelo.
    formato: str                    # "html" o "pdf"
    estado: str                     # uno de ESTADOS
    consultado_en: str              # hora del reloj inyectado
    publicado_adaptador: bool = False
    fragmento: str | None = None    # lo único que recibe el nodo C
    hash_contenido: str | None = None   # va al informe, nunca al modelo
    http_status: int | None = None
    detalle: str | None = None      # por qué falló, en palabras
    sospecha_inyeccion: list[dict] = field(default_factory=list)

    @property
    def respondio(self) -> bool:
        return self.estado == "ok" and bool(self.fragmento)

    def como_dict(self) -> dict:
        return asdict(self)


class Adaptador(Protocol):
    """Un adaptador por fuente. Apunta a la fuente sintética o a la real cambiando solo la configuración."""

    loteria: str
    fuente: str
    url: str

    def consultar(self, sorteo: Sorteo, momento: datetime) -> LecturaFuente: ...
