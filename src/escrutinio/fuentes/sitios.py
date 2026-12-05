"""Las reglas de cada sitio: dónde está el bloque de resultados, la fecha y el premio mayor (sin modelo).

Las usan el adaptador sintético y el real: cambian los bytes, no las reglas. Cada lector devuelve:
- estado: «ok» o «formato_cambiado» (no encontró el bloque de resultados);
- publicado: True si el bloque trae la fecha del sorteo pedido y un número de 4 cifras en la posición del mayor;
- fragmento: el texto del bloque de resultados, lo único que recibe el nodo C;
- crudo_html / chars_pdf: lo que revisa el detector de inyección (solo del bloque de resultados).
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field

from selectolax.lexbor import LexborHTMLParser as HTMLParser  # selectolax 1.0: el motor lexbor

from .. import fechas
from ..calendario import Sorteo

CUATRO_CIFRAS = re.compile(r"^\d{4}$")


@dataclass
class Leido:
    estado: str
    publicado: bool = False
    fragmento: str | None = None
    crudo_html: str | None = None
    chars_pdf: list = field(default_factory=list)
    detalle: str | None = None


def _texto(nodo) -> str:
    texto = re.sub(r"\s+", " ", nodo.text(separator=" ", strip=True)).strip()
    return re.sub(r" ([.,;:])", r"\1", texto)   # sin espacio antes de la puntuación


def _sin_bloque(nombre: str) -> Leido:
    return Leido("formato_cambiado", detalle=f"No encontré el bloque de resultados ({nombre}): el formato cambió.")


def _numero_en(nodo) -> bool:
    return nodo is not None and bool(CUATRO_CIFRAS.match(nodo.text(strip=True)))


# ------------------------------------------------------------------ sitios oficiales (fuente A)
def leer_cundinamarca(html: str, sorteo: Sorteo) -> Leido:
    arbol = HTMLParser(html)
    bloque = arbol.css_first("div.resultado-principal")
    if bloque is None:
        return _sin_bloque("div.resultado-principal")
    fecha = bloque.css_first("span.fecha-sorteo")
    pub = fecha is not None and fechas.corta(sorteo.fecha_sorteo) in fecha.text() and \
        _numero_en(bloque.css_first("div.premio-mayor span.numero"))
    return Leido("ok", pub, _texto(bloque), bloque.html)


def leer_manizales(html: str, sorteo: Sorteo) -> Leido:
    arbol = HTMLParser(html)
    tabla = arbol.css_first("table#tabla-resultados")
    bloque = arbol.css_first("main#contenido")
    if tabla is None or bloque is None:
        return _sin_bloque("table#tabla-resultados")
    fecha = tabla.css_first("td.fecha")
    pub = fecha is not None and fecha.text(strip=True) == sorteo.fecha_sorteo and _numero_en(tabla.css_first("td.mayor"))
    return Leido("ok", pub, _texto(bloque), bloque.html)


def leer_bogota(html: str, sorteo: Sorteo) -> Leido:
    arbol = HTMLParser(html)
    bloque = arbol.css_first("section.ultimo-sorteo")
    if bloque is None:
        return _sin_bloque("section.ultimo-sorteo")
    pub = bloque.attributes.get("data-fecha") == sorteo.fecha_sorteo and \
        _numero_en(bloque.css_first("p.ganador strong"))
    return Leido("ok", pub, _texto(bloque), bloque.html)


def leer_medellin(html: str, sorteo: Sorteo) -> Leido:
    arbol = HTMLParser(html)
    bloque = arbol.css_first("article.sorteo")
    if bloque is None:
        return _sin_bloque("article.sorteo")
    fecha = bloque.css_first("time")
    pub = fecha is not None and fecha.attributes.get("datetime") == sorteo.fecha_sorteo and \
        _numero_en(bloque.css_first("div.numero-ganador"))
    return Leido("ok", pub, _texto(bloque), bloque.html)


def leer_cruz_roja_pdf(contenido: bytes, sorteo: Sorteo) -> Leido:
    """Boletín PDF: entra solo el texto de las páginas del sorteo pedido (control de contexto, 9.7)."""
    import pdfplumber

    try:
        pdf = pdfplumber.open(io.BytesIO(contenido))
    except Exception as e:  # noqa: BLE001 — un PDF ilegible es un formato cambiado
        return Leido("formato_cambiado", detalle=f"No pude leer el PDF: {type(e).__name__}.")
    with pdf:
        paginas = [(p.extract_text() or "", p.chars) for p in pdf.pages]
    if not paginas or not any("BOLETÍN OFICIAL" in t for t, _ in paginas):
        return _sin_bloque("encabezado «BOLETÍN OFICIAL»")
    clave_fecha = f"del {fechas.larga(sorteo.fecha_sorteo)}"
    del_sorteo = [(t, c) for t, c in paginas if clave_fecha in t]
    if not del_sorteo:
        texto, chars = paginas[0]   # sin el sorteo pedido: la página más reciente, para que el nodo C diga «no»
        return Leido("ok", False, texto.strip(), chars_pdf=chars)
    texto = "\n".join(t for t, _ in del_sorteo).strip()
    chars = [c for _, cs in del_sorteo for c in cs]
    despues = texto[texto.index(clave_fecha):]
    # posición del mayor: el primer «PREMIO MAYOR: dddd» después del encabezado del sorteo pedido
    m = re.search(r"PREMIO MAYOR:\s*(\d{4})\b", despues)
    otro = re.search(r"Sorteo No\. \d+ del ", despues[len(clave_fecha):])
    pub = bool(m) and (otro is None or m.start() < otro.start() + len(clave_fecha))
    return Leido("ok", pub, texto, chars_pdf=chars)


# ------------------------------------------------------------------ El Espectador (fuente B)
def leer_espectador(html: str, sorteo: Sorteo) -> Leido:
    arbol = HTMLParser(html)
    bloque = arbol.css_first("main.resultados")
    if bloque is None:
        return _sin_bloque("main.resultados")
    pub = False
    for art in bloque.css("article.resultado-loteria"):
        if art.attributes.get("data-loteria") != sorteo.loteria:
            continue
        titulo = art.css_first("h2")
        if titulo is not None and fechas.larga(sorteo.fecha_sorteo) in titulo.text() and \
                _numero_en(art.css_first("b.numero")):
            pub = True
    return Leido("ok", pub, _texto(bloque), bloque.html)


LECTORES_A = {"cundinamarca": leer_cundinamarca, "manizales": leer_manizales, "bogota": leer_bogota,
              "medellin": leer_medellin, "cruz_roja": leer_cruz_roja_pdf}
FORMATOS_A = {"cruz_roja": "pdf"}


def formato_de(loteria: str, fuente: str) -> str:
    return FORMATOS_A.get(loteria, "html") if fuente == "A" else "html"


def leer(loteria: str, fuente: str, contenido: bytes, sorteo: Sorteo) -> Leido:
    """Aplica las reglas del sitio de esa fuente."""
    if fuente == "B":
        return leer_espectador(contenido.decode("utf-8"), sorteo)
    lector = LECTORES_A[loteria]
    if formato_de(loteria, "A") == "pdf":
        return lector(contenido, sorteo)
    return lector(contenido.decode("utf-8"), sorteo)
