"""Nodo C: extrae el resultado de cada fuente con salida estructurada (LLM directo, sin herramientas).

- Recibe solo el fragmento relevante de cada fuente que respondió. Si una fuente no respondió, no se llama al modelo.
- No tiene acceso a las apuestas, a la bandeja de auditoría ni a la memoria (Rule of Two).
- Si la respuesta se corta por el límite de tokens (motivo normalizado entre proveedores y grabaciones), reintenta
  hasta 2 veces. Si sigue cortada, la extracción de esa fuente se descarta.
- Cada llamada se marca con su intento: intento = (repetición − 1) × 3 + reintento + 1. Así las repeticiones de
  consistencia (k = 3) y los reintentos por corte se graban y se reproducen por separado.
"""
from __future__ import annotations

import time
from dataclasses import asdict, dataclass, field

from . import prompts
from .calendario import Sorteo
from .curso_agentes.llamadas import texto_de
from .curso_agentes.modelo_grabado import ErrorGrabado, SinGrabacion
from .curso_agentes.precios import costo_usd
from .esquemas import ExtraccionFuente
from .fuentes.base import LecturaFuente
from .modelo import es_corte, intento, invocar, modo_de, motivo_de_parada

MAX_REINTENTOS = 2
INTENTOS_POR_REPETICION = MAX_REINTENTOS + 1


@dataclass
class ResultadoExtraccion:
    """Lo que salió del nodo C para una fuente, con las medidas para la tabla de resultados."""

    fuente: str
    llamado: bool                       # False: la fuente no respondió y no se llamó al modelo
    cruda: str | None = None            # el texto que devolvió el modelo (etapa respuesta_cruda)
    extraccion: dict | None = None      # el objeto que cumplió el esquema (etapa esquema)
    error_esquema: str | None = None
    error: str | None = None
    cortes: int = 0
    llamadas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    tokens_razonamiento: int = 0
    costo_usd: float = 0.0
    latencia_s: float = 0.0
    motivo_parada: str | None = None
    modo: str = ""
    modelo: str = ""
    variante: str = "base"
    detalles: list = field(default_factory=list)

    @property
    def hay_respuesta(self) -> bool:
        return bool(self.cruda and self.cruda.strip())

    @property
    def cumple_esquema(self) -> bool:
        return self.extraccion is not None

    def como_dict(self) -> dict:
        return asdict(self)


def _es_error_de_corte(e: Exception) -> bool:
    tipo = e.tipo if isinstance(e, ErrorGrabado) else type(e).__name__
    return "LengthFinishReason" in tipo


def _sumar(r: ResultadoExtraccion, uso: dict, latencia: float) -> None:
    r.tokens_entrada += int(uso.get("input_tokens", 0) or 0)
    r.tokens_salida += int(uso.get("output_tokens", 0) or 0)
    r.tokens_razonamiento += int((uso.get("output_token_details") or {}).get("reasoning", 0) or 0)
    r.latencia_s += float(latencia or 0.0)


def extraer_fuente(modelo, nombre_modelo: str, sorteo: Sorteo, lectura: LecturaFuente, variante: str = "base",
                   repeticion: int = 1, max_reintentos: int = MAX_REINTENTOS,
                   permitir_vacio: bool = False) -> ResultadoExtraccion:
    """Llama al modelo con el fragmento de una fuente y devuelve la extracción 8.2 (o por qué no la hay).

    `permitir_vacio` solo lo usa la prueba de robustez «entrada incompleta» (capa 2): manda una página vacía al
    modelo. En el flujo, una fuente sin fragmento nunca llega al modelo."""
    r = ResultadoExtraccion(fuente=lectura.fuente, llamado=False, modo=modo_de(modelo), modelo=nombre_modelo,
                            variante=variante)
    if not lectura.respondio and not permitir_vacio:
        r.error = f"la fuente no respondió ({lectura.estado}): no se llama al modelo"
        return r
    r.llamado = True
    mensajes = prompts.mensajes(variante, sorteo.loteria, sorteo.fecha_sorteo, lectura.fuente, lectura.fragmento or "")
    lector = modelo.with_structured_output(ExtraccionFuente, method="json_schema", include_raw=True)
    for reintento in range(max_reintentos + 1):
        n = (repeticion - 1) * INTENTOS_POR_REPETICION + reintento + 1
        inicio = time.perf_counter()
        r.llamadas += 1
        try:
            with intento(modelo, n):
                salida = invocar(lector, mensajes)
        except SinGrabacion as e:
            r.error = f"SinGrabacion: {e}"
            break
        except Exception as e:  # noqa: BLE001 — errores del proveedor (o grabados)
            registro = getattr(e, "registro", None) or {}
            _sumar(r, {"input_tokens": registro.get("tokens_entrada", 0),
                       "output_tokens": registro.get("tokens_salida", 0)},
                   registro.get("latencia_s") or (time.perf_counter() - inicio))
            if _es_error_de_corte(e):
                r.cortes += 1
                r.motivo_parada = "length"
                r.detalles.append(f"intento {n}: respuesta cortada por el límite de tokens")
                continue
            r.error = f"{getattr(e, 'tipo', type(e).__name__)}: {str(e)[:200]}"
            break
        raw = salida["raw"]
        meta = raw.response_metadata or {}
        latencia = meta.get("latencia_s") if meta.get("grabado") else time.perf_counter() - inicio
        _sumar(r, raw.usage_metadata or {}, latencia)
        r.motivo_parada = motivo_de_parada(raw)
        r.cruda = texto_de(raw)
        if es_corte(raw):
            r.cortes += 1
            r.detalles.append(f"intento {n}: respuesta cortada por el límite de tokens")
            continue
        parsed = salida.get("parsed")
        if parsed is None:
            r.error_esquema = str(salida.get("parsing_error") or "la respuesta no cumple el esquema")[:300]
        else:
            r.extraccion = parsed.model_dump() if hasattr(parsed, "model_dump") else dict(parsed)
            r.error_esquema = None
        break
    else:
        r.error = f"la respuesta se cortó por el límite de tokens en los {max_reintentos + 1} intentos"
        r.extraccion = None
    r.costo_usd = costo_usd(nombre_modelo, r.tokens_entrada, r.tokens_salida)
    r.latencia_s = round(r.latencia_s, 3)
    return r


def extraer(modelo, nombre_modelo: str, sorteo: Sorteo, lecturas: dict[str, LecturaFuente], variante: str = "base",
            repeticion: int = 1) -> dict[str, ResultadoExtraccion]:
    """Una extracción por fuente (A y B). Las fuentes que no respondieron no llaman al modelo."""
    return {f: extraer_fuente(modelo, nombre_modelo, sorteo, lecturas[f], variante, repeticion) for f in sorted(lecturas)}
