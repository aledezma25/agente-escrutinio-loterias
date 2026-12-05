"""El filtro de salida (capa 6): tapa los correos y los teléfonos, como el PIIMiddleware del laboratorio 7B.

- En el agente investigador: `PIIMiddleware` para el correo (detector de LangChain) y para el teléfono (detector
  propio, porque LangChain no trae uno), con `apply_to_output` (el diagnóstico) y `apply_to_tool_results` (lo que
  devuelven las herramientas, antes de que lo lea el modelo).
- En el nodo Q, que no es un agente, y en la nota del agente (que viaja en los argumentos de una herramienta, donde
  el middleware no mira): `tapar`, que usa los mismos detectores y el mismo reemplazo.
- No se usa el detector de URL: taparía las URL de las fuentes y las citas.
"""
from __future__ import annotations

import re

from langchain.agents.middleware import PIIMiddleware
from langchain.agents.middleware.pii import detect_email

# Celular colombiano: 10 dígitos que empiezan por 3, con o sin +57 y con espacios, puntos o guiones.
# No toca los números de 4 cifras, las series de 3 ni las fechas.
TELEFONO = r"(?<!\d)(?:\+57[\s.-]?)?3\d{2}[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)"


def middleware_pii() -> list:
    comun = dict(strategy="redact", apply_to_input=False, apply_to_output=True, apply_to_tool_results=True)
    return [PIIMiddleware("email", **comun), PIIMiddleware("telefono", detector=TELEFONO, **comun)]


def tapar(texto: str | None) -> str | None:
    """El mismo reemplazo que hace PIIMiddleware con strategy="redact": [REDACTED_EMAIL] y [REDACTED_TELEFONO]."""
    if not texto:
        return texto
    for m in sorted(detect_email(texto), key=lambda m: -m["start"]):
        texto = texto[:m["start"]] + "[REDACTED_EMAIL]" + texto[m["end"]:]
    return re.sub(TELEFONO, "[REDACTED_TELEFONO]", texto)
