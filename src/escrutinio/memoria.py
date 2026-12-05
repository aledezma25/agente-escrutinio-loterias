"""Memoria de largo plazo: las incidencias de las fuentes (sección 9.6), en un store de LangGraph.

- Espacio: ("escrutinio", "incidencias_fuentes"), como en el laboratorio 6B.
- Persiste en un archivo JSON (por defecto `datos/memoria/incidencias.json`): se carga al abrir y se escribe al
  guardar. Las pruebas y los notebooks usan una copia en una carpeta de estado temporal.
- Solo la escribe el nodo M, por código y con campos fijos validados. Nunca guarda texto de la fuente ni
  `fragmento_evidencia`, ni datos personales. El modelo no escribe en la memoria.
"""
from __future__ import annotations

import json
from pathlib import Path

from langgraph.store.memory import InMemoryStore
from pydantic import BaseModel, ConfigDict, Field

from .configuracion import CARPETA_DATOS, loterias

ESPACIO = ("escrutinio", "incidencias_fuentes")
TIPOS = ("caida", "bloqueada", "formato_cambiado", "no_publico", "discrepancia")
DESCRIPCION_TIPO = {"caida": "no respondió (caída)", "bloqueada": "bloqueó la consulta",
                    "formato_cambiado": "cambió el formato de la página", "no_publico": "no publicó el resultado",
                    "discrepancia": "discrepó de la otra fuente"}


class IncidenciaFuente(BaseModel):
    """Una incidencia de una fuente, con campos fijos. Nada de texto libre."""

    model_config = ConfigDict(extra="forbid")

    loteria: str
    fuente: str = Field(pattern=r"^[AB]$")
    fecha_sorteo: str = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    tipo: str
    publicado: bool | None = None
    numero: str | None = Field(default=None, pattern=r"^\d{4}$")
    serie: str | None = Field(default=None, pattern=r"^\d{3}$")
    registrada_en: str

    def model_post_init(self, _):
        if self.loteria not in loterias():
            raise ValueError(f"lotería desconocida: {self.loteria}")
        if self.tipo not in TIPOS:
            raise ValueError(f"tipo de incidencia fuera de la lista: {self.tipo}")

    @property
    def clave(self) -> str:
        return f"{self.loteria}-{self.fuente}-{self.fecha_sorteo}-{self.tipo}"

    def frase(self) -> str:
        """La frase que lee el agente, armada solo con los campos fijos."""
        valores = f" (número {self.numero}, serie {self.serie})" if self.numero else ""
        return f"La fuente {self.fuente} de {self.loteria} {DESCRIPCION_TIPO[self.tipo]} el {self.fecha_sorteo}{valores}."


class Memoria:
    """El store de LangGraph con su archivo JSON."""

    def __init__(self, ruta: Path | None = None):
        self.ruta = Path(ruta or CARPETA_DATOS / "memoria" / "incidencias.json")
        self.store = InMemoryStore()
        if self.ruta.exists():
            for d in json.loads(self.ruta.read_text(encoding="utf-8")):
                inc = IncidenciaFuente(**d)
                self.store.put(ESPACIO, inc.clave, inc.model_dump())

    def todas(self) -> list[IncidenciaFuente]:
        items = self.store.search(ESPACIO, limit=10_000)
        return sorted((IncidenciaFuente(**i.value) for i in items), key=lambda x: (x.fecha_sorteo, x.loteria, x.fuente))

    def guardar(self, incidencias: list[IncidenciaFuente]) -> list[str]:
        claves = []
        for inc in incidencias:
            self.store.put(ESPACIO, inc.clave, inc.model_dump())
            claves.append(inc.clave)
        self._escribir()
        return claves

    def leer(self, loteria: str, fuente: str | None = None) -> list[IncidenciaFuente]:
        return [i for i in self.todas() if i.loteria == loteria and (fuente is None or i.fuente == fuente)]

    def _escribir(self) -> None:
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self.ruta.write_text(json.dumps([i.model_dump() for i in self.todas()], ensure_ascii=False, indent=1),
                             encoding="utf-8")
