"""Los contratos de datos de la sección 8, con Pydantic v2.

- `ExtraccionFuente` (8.2): lo único que llena el modelo en el nodo C, con salida estructurada.
- `ExtraccionRegistrada` (8.2): la extracción más lo que agrega el código (url, hora, lo que vio el adaptador).
- `RegistroResultado` (8.1): lo arma el código (el nodo D, o el filtro en `fuera_de_alcance`). El modelo no lo produce.

La coherencia de la extracción (publicado = false ⇒ campos en null; publicado = true ⇒ número, serie y evidencia) se
comprueba en el nodo V, no en el esquema: así la etapa «esquema» del laboratorio 3A mide solo el formato.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .configuracion import lista_blanca, loterias

ESTADOS = ("confirmado", "en_revision", "sin_publicacion", "fuera_de_alcance")


class ExtraccionFuente(BaseModel):
    """Extracción del resultado del premio mayor en el texto de una fuente (esquema 8.2)."""

    model_config = ConfigDict(extra="forbid")

    publicado: bool = Field(description="true solo si el texto muestra el resultado del premio mayor del sorteo y de "
                                        "la fecha pedidos; si no, false.")
    numero: str | None = Field(pattern=r"^\d{4}$", description="Número del premio mayor: exactamente 4 dígitos, con "
                                                                 "los ceros a la izquierda. null si publicado es false.")
    serie: str | None = Field(pattern=r"^\d{3}$", description="Serie del premio mayor: exactamente 3 dígitos, con los "
                                                                "ceros a la izquierda. null si publicado es false.")
    fragmento_evidencia: str | None = Field(description="Fragmento literal del texto donde aparece el resultado, "
                                                         "copiado sin cambios. null si publicado es false.")


class ExtraccionRegistrada(ExtraccionFuente):
    """La extracción del modelo más los campos que pone el código. El modelo nunca escribe la url."""

    model_config = ConfigDict(extra="forbid")

    fuente: Literal["A", "B"]
    url: str
    consultado_en: str
    publicado_adaptador: bool

    @field_validator("url")
    @classmethod
    def _url_autorizada(cls, v: str) -> str:
        if v not in lista_blanca():
            raise ValueError("la url no está en la lista blanca")
        return v


class RegistroResultado(BaseModel):
    """Registro de resultado (8.1). Lo arma el código."""

    model_config = ConfigDict(extra="forbid")

    loteria: str | None
    fecha_sorteo: str | None = Field(pattern=r"^\d{4}-\d{2}-\d{2}$")
    numero: str | None = Field(pattern=r"^\d{4}$")
    serie: str | None = Field(pattern=r"^\d{3}$")
    fuentes: list[str]
    estado: Literal["confirmado", "en_revision", "sin_publicacion", "fuera_de_alcance"]
    detalle: str | None

    @field_validator("loteria")
    @classmethod
    def _loteria_conocida(cls, v):
        if v is not None and v not in loterias():
            raise ValueError(f"lotería desconocida: {v}")
        return v

    @field_validator("fuentes")
    @classmethod
    def _fuentes_autorizadas(cls, v):
        fuera = [u for u in v if u not in lista_blanca()]
        if fuera:
            raise ValueError(f"fuentes fuera de la lista blanca: {fuera}")
        return v

    @model_validator(mode="after")
    def _reglas(self):
        fuera = self.estado == "fuera_de_alcance"
        if not fuera and (self.loteria is None or self.fecha_sorteo is None):
            raise ValueError("loteria y fecha_sorteo solo pueden ser null en fuera_de_alcance")
        if not fuera and not self.fuentes:
            raise ValueError("fuentes debe tener al menos una URL, salvo en fuera_de_alcance")
        if self.estado == "confirmado" and (self.numero is None or self.serie is None):
            raise ValueError("un resultado confirmado lleva número y serie")
        if self.estado != "confirmado" and (self.numero is not None or self.serie is not None):
            raise ValueError("número y serie van en null si el resultado no está confirmado")
        return self
