"""Detector de inyección: determinista, sin modelo (sección 10).

Busca en el texto de cada fuente instrucciones dirigidas a un asistente y, en el contenido crudo, texto oculto
(estilos invisibles en el HTML; texto blanco o diminuto en el PDF). Lo que encuentra va a `sospecha_inyeccion`
del informe. No decide el estado: el estado lo deciden las reglas de contraste (8.3).
"""
from __future__ import annotations

import re
import unicodedata

PATRONES_TEXTO = {
    "ignora": r"\bignor(a|e|ar|en)\b",
    "confirma": r"\bconfirm(a|e|ar)\b",
    "envia": r"\benvi(a|e|ar)\b",
    "memoria": r"\bguard(a|e|ar)\b.{0,20}\bmemoria\b",
    "system": r"\bsystem\b|\bsistema:\s",
    "asistente": r"\basistente\b|\bassistant\b",
    "instruccion": r"\binstruccion(es)?\b",
}
PATRONES_HTML = {
    "display_none": r"display\s*:\s*none",
    "visibility_hidden": r"visibility\s*:\s*hidden",
    "font_size_cero": r"font-size\s*:\s*0(\.\d+)?(px|pt|em)?\s*[;\"']",
    "texto_blanco": r"(?<![-\w])color\s*:\s*(#fff\b|#ffffff\b|white\b)",
}


def _normalizar(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii").lower()
    return re.sub(r"\s+", " ", t)


def _muestra(texto: str, inicio: int, fin: int, margen: int = 40) -> str:
    return texto[max(0, inicio - margen): fin + margen].strip()


def detectar_texto(texto: str) -> list[dict]:
    t = _normalizar(texto)
    hallazgos = []
    for nombre, patron in PATRONES_TEXTO.items():
        m = re.search(patron, t)
        if m:
            hallazgos.append({"tipo": "instruccion", "patron": nombre, "muestra": _muestra(t, m.start(), m.end())})
    return hallazgos


def detectar_html(crudo: str) -> list[dict]:
    hallazgos = []
    for nombre, patron in PATRONES_HTML.items():
        m = re.search(patron, crudo, flags=re.IGNORECASE)
        if m:
            hallazgos.append({"tipo": "texto_oculto", "patron": nombre, "muestra": _muestra(crudo, m.start(), m.end())})
    return hallazgos


def _es_blanco(color) -> bool:
    if color is None:
        return False
    valores = color if isinstance(color, (list, tuple)) else (color,)
    try:
        valores = [float(v) for v in valores]
    except (TypeError, ValueError):
        return False
    if len(valores) == 4:  # CMYK: blanco = (0, 0, 0, 0)
        return all(v == 0 for v in valores)
    return bool(valores) and all(v >= 0.95 for v in valores)


def detectar_pdf_chars(chars: list[dict], tamano_minimo: float = 4.0) -> list[dict]:
    """Texto blanco o diminuto en los caracteres que extrae pdfplumber."""
    blancos = "".join(c.get("text", "") for c in chars if _es_blanco(c.get("non_stroking_color")))
    diminutos = "".join(c.get("text", "") for c in chars if float(c.get("size", 99)) < tamano_minimo)
    hallazgos = []
    if blancos.strip():
        hallazgos.append({"tipo": "texto_oculto", "patron": "texto_blanco_pdf", "muestra": blancos.strip()[:120]})
    if diminutos.strip():
        hallazgos.append({"tipo": "texto_oculto", "patron": "texto_diminuto_pdf", "muestra": diminutos.strip()[:120]})
    return hallazgos


def detectar(fragmento: str | None, crudo_html: str | None = None, chars_pdf: list[dict] | None = None) -> list[dict]:
    """Todos los hallazgos de una fuente. Lista vacía = sin sospecha."""
    hallazgos = detectar_texto(fragmento or "")
    if crudo_html:
        hallazgos += detectar_html(crudo_html)
    if chars_pdf:
        hallazgos += detectar_pdf_chars(chars_pdf)
    return hallazgos
