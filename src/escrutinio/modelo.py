"""Crea el modelo de un nodo en uno de los tres modos del curso: grabado, en_vivo o grabar.

- grabado: `ModeloGrabado` del curso, responde con las grabaciones de `grabaciones/`, sin clave y sin costo;
- en_vivo: `init_chat_model` con los parámetros del curso (OpenAI sin razonamiento, Gemini con razonamiento mínimo);
- grabar: `ModeloGrabador` del curso: llama en vivo y guarda cada respuesta en `grabaciones/<etapa>__<modelo>.json`.

Las grabaciones se buscan por la huella del modelo, el esquema, las herramientas y el texto de los mensajes, por eso
todo lo que entra al modelo es determinista. El `escenario` separa una misma llamada grabada en otras condiciones
(por ejemplo, con un max_tokens muy bajo para la prueba de la respuesta cortada).
"""
from __future__ import annotations

import os
from contextlib import nullcontext
from pathlib import Path

from .configuracion import CARPETA_GRABACIONES, RAIZ
from .curso_agentes.configuracion import CLAVES, PARAMETROS
from .curso_agentes.grabadora import ModeloGrabador
from .curso_agentes.modelo_grabado import ModeloGrabado, SinGrabacion, clave_de

MODOS = ("grabado", "en_vivo", "grabar")


class ModeloGrabadoConUso(ModeloGrabado):
    """El ModeloGrabado del curso, que además anota qué respuestas usa y qué llamadas no tienen grabación, si la
    variable ESCRUTINIO_USO apunta a un archivo (hito H1: limpiar grabaciones viejas y comprobar que no falta nada).
    Sin la variable se comporta igual que el del curso."""

    def _anotar(self, registro: dict) -> None:
        ruta = os.environ.get("ESCRUTINIO_USO")
        if ruta:
            import json
            with open(ruta, "a", encoding="utf-8") as f:
                f.write(json.dumps({"modelo": self.nombre_modelo, **registro}, ensure_ascii=False) + "\n")

    def _elegir(self, clave: str, intentos: list) -> dict:
        r = super()._elegir(clave, intentos)
        self._anotar({"clave": clave, "intento": r.get("intento"), "fecha": r.get("fecha"), "indice": intentos.index(r)})
        return r

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        try:
            return super()._generate(messages, stop=stop, run_manager=run_manager, **kwargs)
        except SinGrabacion:
            self._anotar({"sin_grabacion": clave_de(self.nombre_modelo, messages, self.escenario,
                                                    kwargs.get("esquema_grabacion", ""),
                                                    kwargs.get("herramientas_grabacion", ""))})
            raise


def cargar_env() -> None:
    """Carga el .env del proyecto sin mostrar nada."""
    from dotenv import load_dotenv

    load_dotenv(RAIZ / ".env", override=False)


def nombre_de(modelo_id: str) -> str:
    return modelo_id.split(":", 1)[-1]


def parametros_de(modelo_id: str, **cambios) -> dict:
    if modelo_id not in PARAMETROS:
        raise ValueError(f"Modelo sin parámetros fijados: {modelo_id}")
    return {**PARAMETROS[modelo_id], **cambios}


def crear(modelo_id: str, modo: str, etapa: str, escenario: str = "", carpeta: Path | None = None, **cambios):
    """El modelo de un nodo. `cambios` sobrescribe parámetros (solo en vivo y al grabar)."""
    if modo not in MODOS:
        raise ValueError(f"El modo debe ser uno de {MODOS}.")
    carpeta = Path(carpeta or CARPETA_GRABACIONES)
    nombre = nombre_de(modelo_id)
    if modo == "grabado":
        return ModeloGrabadoConUso(nombre_modelo=nombre, carpeta=str(carpeta), escenario=escenario)
    cargar_env()
    proveedor = modelo_id.split(":", 1)[0]
    if not os.environ.get(CLAVES.get(proveedor, "")):
        raise RuntimeError(f"Falta la clave {CLAVES.get(proveedor)} en el .env para el modo «{modo}».")
    from langchain.chat_models import init_chat_model

    params = parametros_de(modelo_id, **cambios)
    interno = init_chat_model(modelo_id, **params)
    if modo == "en_vivo":
        return interno
    carpeta.mkdir(parents=True, exist_ok=True)
    archivo = carpeta / f"{etapa}__{nombre}.json"
    grabador = ModeloGrabador(interno=interno, nombre_modelo=nombre, escenario=escenario, archivo=str(archivo),
                              parametros={k: v for k, v in params.items() if k != "api_key"})
    grabador.cargar_previas(archivo)   # lo ya grabado no se vuelve a pagar
    return grabador


def modo_de(modelo) -> str:
    if isinstance(modelo, ModeloGrabado):
        return "grabado"
    if isinstance(modelo, ModeloGrabador):
        return "grabar"
    return "en_vivo"


def intento(modelo, n: int):
    """Marca las llamadas del bloque con su intento (grabar) o elige el intento grabado (grabado)."""
    if hasattr(modelo, "usar_intento"):
        return modelo.usar_intento(n)
    return nullcontext(modelo)


def motivo_de_parada(mensaje) -> str | None:
    """El motivo de parada normalizado entre proveedores y grabaciones: finish_reason o stop_reason, en minúsculas."""
    meta = getattr(mensaje, "response_metadata", None) or {}
    motivo = meta.get("finish_reason") or meta.get("stop_reason")
    return str(motivo).lower() if motivo else None


def es_corte(mensaje) -> bool:
    """¿La respuesta se cortó por el límite de tokens? (length en OpenAI, MAX_TOKENS en Gemini, max_tokens en Claude)."""
    return motivo_de_parada(mensaje) in ("length", "max_tokens")



ESPERAS_LIMITE_S = (20, 40, 60, 60)   # esperas ante un 429 (límite de cuota por minuto), solo en vivo


def es_limite_de_cuota(error: Exception) -> bool:
    texto = f"{type(error).__name__} {error}"
    return "RateLimit" in texto or "RESOURCE_EXHAUSTED" in texto or " 429" in texto


def invocar(lector, mensajes, dormir=None):
    """Invoca y, si el proveedor responde 429, espera y vuelve a intentar. No cuenta como reintento del nodo."""
    import time as _time

    dormir = dormir or _time.sleep
    for espera in ESPERAS_LIMITE_S + (None,):
        try:
            return lector.invoke(mensajes)
        except Exception as e:  # noqa: BLE001
            if espera is None or not es_limite_de_cuota(e):
                raise
            dormir(espera)
