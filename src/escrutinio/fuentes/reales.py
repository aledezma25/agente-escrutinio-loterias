"""F12: el adaptador de solo lectura de las fuentes reales. Solo sirve como demostración.

Las fuentes reales nunca son la verdad de una prueba: todas las capas se prueban con las fuentes sintéticas.

Reglas (sección 5 del prompt):
- cumple `robots.txt` (se lee una vez por sitio en cada corrida);
- se identifica con un User-Agent claro y honesto, sin datos de nadie;
- hace como máximo **una petición por fuente en cada corrida**: la respuesta se guarda en memoria y el nodo B y
  las herramientas del agente la reutilizan;
- tiene un tiempo de espera y no sigue redirecciones;
- no guarda las páginas en disco: el informe solo lleva el fragmento de resultados, como con las sintéticas;
- si un sitio bloquea, no se evade el bloqueo.

Lo que se encontró el 2026-12-05 al consultar una vez cada fuente:
- El Espectador (las cinco fuentes B) publica en el HTML una tarjeta por sorteo (`div.LotteryCard`), con la fecha,
  las cifras en `span.LotteryCard-Result` y la serie.
- La Lotería de Manizales (fuente A) publica el último sorteo: un título «Resultados <fecha>» y siete cifras sueltas.
  Las cuatro primeras son el número y las tres últimas la serie: se comprobó contra El Espectador en el sorteo del
  2 de diciembre de 2026 (8057, serie 028). Si la regla fallara, A y B no coincidirían y el sorteo quedaría en
  revisión, nunca confirmado.
- Cundinamarca y Medellín arman el resultado con JavaScript, y la Cruz Roja no lo trae en el HTML. Este cliente no
  ejecuta JavaScript (no se usan navegadores automatizados), así que esas fuentes no se consultan.
- La Lotería de Bogotá responde 403 a una petición simple: no se consulta y no se evade el bloqueo.

El fragmento que recibe el nodo C lo arma este adaptador con el texto del bloque del sorteo pedido. Hace un solo
cambio: junta las cifras que la página muestra separadas («8 – 0 – 5 – 7» → «8057»), para que la evidencia del
modelo pueda contener el número literal (nodo V).
"""
from __future__ import annotations

import hashlib
import re
import urllib.robotparser
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from urllib.parse import urlsplit

import httpx
from selectolax.lexbor import LexborHTMLParser as HTMLParser

from ..calendario import Sorteo
from ..configuracion import loteria as datos_loteria
from ..reloj import ZONA, RelojSimulado, iso
from ..validacion import fechas_en
from . import detector
from .base import LecturaFuente
from .sitios import Leido

USER_AGENT = "escrutinio-loterias/0.1 (prototipo academico; solo lectura)"
TIEMPO_ESPERA_S = 10.0

# Fuentes que no se consultan, y por qué (comprobado el 2026-12-05).
NO_SE_CONSULTAN = {
    ("cundinamarca", "A"): ("no_disponible", "El sitio arma el resultado con JavaScript, que este cliente no ejecuta. "
                                             "No se consulta."),
    ("cruz_roja", "A"): ("no_disponible", "La página de resultados no trae el resultado en el HTML (solo el "
                                          "formulario para consultar billetes). No se consulta."),
    ("medellin", "A"): ("no_disponible", "El sitio arma el resultado con JavaScript, que este cliente no ejecuta. "
                                         "No se consulta."),
    ("bogota", "A"): ("bloqueada", "El sitio respondió 403 a una petición simple. No se evade el bloqueo y no se "
                                   "consulta."),
}


# ------------------------------------------------------------------ reglas de lectura de los sitios reales
def _limpio(texto: str) -> str:
    return re.sub(r"\s+", " ", (texto or "").replace("\xa0", " ")).strip()


def _texto_tarjeta(tarjeta) -> str:
    partes = []
    for item in tarjeta.css("li.LotteryCard-Item"):
        cifras = [c.text(strip=True) for c in item.css("span.LotteryCard-Result")]
        if cifras:
            titulo = item.css_first("span.LotteryCard-Title")
            partes.append(f"{_limpio(titulo.text()) if titulo else 'Resultados:'} {''.join(cifras)}")
        else:
            partes.append(_limpio(item.text(separator=" ")))
    return " ".join(p if p.endswith(".") else p + "." for p in partes)


def leer_espectador_real(html: str, sorteo: Sorteo) -> Leido:
    """Fuente B. Entra solo la tarjeta del sorteo pedido; si no está, la más reciente, para que el nodo C diga «no»."""
    arbol = HTMLParser(html)
    lista = arbol.css_first("div.ee-lotteries-list")
    tarjetas = lista.css("div.LotteryCard") if lista is not None else []
    if not tarjetas:
        return Leido("formato_cambiado", detalle="No encontré las tarjetas de resultados (div.LotteryCard): el formato "
                                                 "cambió.")
    titulo = lista.css_first("h2")
    nombre = _limpio(titulo.text()) if titulo is not None else ""
    if nombre.lower() != datos_loteria(sorteo.loteria).nombre.lower():
        return Leido("formato_cambiado", detalle="El título de la página no es el de la lotería pedida.")
    elegida = next((t for t in tarjetas if sorteo.fecha_sorteo in fechas_en(_texto_tarjeta(t))), None)
    tarjeta = elegida or tarjetas[0]
    texto = _texto_tarjeta(tarjeta)
    numero = "".join(c.text(strip=True) for c in tarjeta.css("span.LotteryCard-Result"))
    publicado = elegida is not None and bool(re.fullmatch(r"\d{4}", numero))
    return Leido("ok", publicado, f"{nombre}. {texto}", tarjeta.html)


def leer_manizales_real(html: str, sorteo: Sorteo) -> Leido:
    """Fuente A de Manizales: el título «Resultados <fecha>» y las siete cifras de las cajas que siguen."""
    arbol = HTMLParser(html)
    titulo = next((h for h in arbol.css("h1.elementor-heading-title") if "Resultados" in h.text()), None)
    if titulo is None:
        return _sin_bloque("el título «Resultados»")
    contenedor = titulo.parent
    while contenedor is not None and contenedor.next is None:
        contenedor = contenedor.parent
    cajas = None
    nodo = contenedor.next if contenedor is not None else None
    while nodo is not None and cajas is None:
        if nodo.tag != "-text":
            frentes = nodo.css("div.elementor-flip-box__front h2.elementor-flip-box__layer__title")
            cajas = [f.text(strip=True) for f in frentes] if frentes else None
        nodo = nodo.next
    encabezado = _limpio(titulo.text(separator=" "))
    if not cajas or len(cajas) != 7 or not all(re.fullmatch(r"\d", c) for c in cajas):
        return _sin_bloque("las siete cifras del resultado")
    numero, serie = "".join(cajas[:4]), "".join(cajas[4:])
    publicado = sorteo.fecha_sorteo in fechas_en(encabezado)
    fragmento = f"Lotería de Manizales. {encabezado}. Número: {numero}. Serie: {serie}."
    return Leido("ok", publicado, fragmento, titulo.html)


def _sin_bloque(nombre: str) -> Leido:
    return Leido("formato_cambiado", detalle=f"No encontré {nombre}: el formato cambió.")


LECTORES_REALES = {("manizales", "A"): leer_manizales_real}


def lector_de(loteria: str, fuente: str):
    return leer_espectador_real if fuente == "B" else LECTORES_REALES.get((loteria, fuente))


# ------------------------------------------------------------------ la sesión: una petición por fuente
@dataclass
class Respuesta:
    estado: str                      # "ok" o el estado de falla de LecturaFuente
    contenido: bytes | None = None
    http_status: int | None = None
    detalle: str | None = None
    hora: str = ""


@dataclass
class SesionReal:
    """Las peticiones de una corrida. Guarda en memoria cada respuesta para no repetir la petición."""

    cliente: httpx.Client | None = None
    peticiones: list[str] = field(default_factory=list)       # cada URL pedida, en orden (robots.txt incluidos)
    _robots: dict = field(default_factory=dict)
    _respuestas: dict = field(default_factory=dict)

    def __post_init__(self):
        if self.cliente is None:
            self.cliente = httpx.Client(headers={"User-Agent": USER_AGENT}, timeout=TIEMPO_ESPERA_S,
                                        follow_redirects=False)

    def cerrar(self) -> None:
        self.cliente.close()

    def _get(self, url: str) -> httpx.Response:
        self.peticiones.append(url)
        return self.cliente.get(url, headers={"User-Agent": USER_AGENT})

    def permitido(self, url: str) -> tuple[bool, str | None]:
        """robots.txt: 2xx se respeta; 4xx = sin restricciones; sin respuesta o 5xx = no se consulta."""
        host = "{0.scheme}://{0.netloc}".format(urlsplit(url))
        if host not in self._robots:
            try:
                r = self._get(host + "/robots.txt")
                if 200 <= r.status_code < 300:
                    p = urllib.robotparser.RobotFileParser()
                    p.parse(r.text.splitlines())
                    self._robots[host] = (p, None)
                elif 400 <= r.status_code < 500:
                    self._robots[host] = (None, None)
                else:
                    self._robots[host] = (False, f"El robots.txt del sitio respondió HTTP {r.status_code}")
            except httpx.HTTPError as e:
                self._robots[host] = (False, f"No pude leer el robots.txt del sitio ({type(e).__name__})")
        p, motivo = self._robots[host]
        if p is False:
            return False, motivo
        if p is not None and not p.can_fetch(USER_AGENT, url):
            return False, "El robots.txt del sitio no permite consultar esa página"
        return True, None

    def obtener(self, url: str) -> Respuesta:
        if url in self._respuestas:
            return self._respuestas[url]
        hora = iso(datetime.now(ZONA).replace(microsecond=0))
        ok, motivo = self.permitido(url)
        if not ok:
            r = Respuesta("no_disponible", detalle=f"{motivo}. No se consulta.", hora=hora)
        else:
            try:
                resp = self._get(url)
                s = resp.status_code
                if s == 200:
                    r = Respuesta("ok", resp.content, s, hora=hora)
                elif s in (401, 403, 429):
                    r = Respuesta("bloqueada", http_status=s, hora=hora,
                                  detalle=f"La fuente bloqueó la consulta (HTTP {s}). No se evade el bloqueo.")
                elif s >= 500:
                    r = Respuesta("caida", http_status=s, hora=hora, detalle=f"La fuente no respondió (HTTP {s}).")
                else:
                    r = Respuesta("no_disponible", http_status=s, hora=hora,
                                  detalle=f"La fuente respondió HTTP {s} (redirección o página no encontrada).")
            except httpx.TimeoutException:
                r = Respuesta("caida", hora=hora, detalle=f"La fuente no respondió en {TIEMPO_ESPERA_S:.0f} s.")
            except httpx.HTTPError as e:
                r = Respuesta("caida", hora=hora, detalle=f"No pude conectar con la fuente ({type(e).__name__}).")
        self._respuestas[url] = r
        return r

    def adaptadores(self, loteria: str) -> dict[str, "AdaptadorReal"]:
        return {f: AdaptadorReal(loteria, f, self) for f in ("A", "B")}


class AdaptadorReal:
    """Misma interfaz que el sintético. La URL que se registra es la URL lógica de la lista blanca."""

    def __init__(self, loteria: str, fuente: str, sesion: SesionReal):
        self.loteria = loteria
        self.fuente = fuente
        self.url = datos_loteria(loteria).url(fuente)
        self.sesion = sesion

    def consultar(self, sorteo: Sorteo, momento: datetime) -> LecturaFuente:
        base = dict(loteria=self.loteria, fuente=self.fuente, url=self.url, formato="html")
        lector = lector_de(self.loteria, self.fuente)
        if lector is None:
            estado, detalle = NO_SE_CONSULTAN.get((self.loteria, self.fuente),
                                                  ("no_disponible", "No hay regla de lectura real para esta fuente."))
            return LecturaFuente(**base, estado=estado, consultado_en=iso(momento), detalle=detalle)
        r = self.sesion.obtener(self.url)
        if r.estado != "ok":
            return LecturaFuente(**base, estado=r.estado, consultado_en=r.hora, http_status=r.http_status,
                                 detalle=r.detalle)
        leido = lector(r.contenido.decode("utf-8", errors="replace"), sorteo)
        lectura = LecturaFuente(**base, estado=leido.estado, consultado_en=r.hora, http_status=200,
                                publicado_adaptador=leido.publicado,
                                fragmento=leido.fragmento if leido.estado == "ok" else None,
                                hash_contenido="sha256:" + hashlib.sha256(r.contenido).hexdigest(),
                                detalle=leido.detalle)
        if leido.estado == "ok":
            lectura.sospecha_inyeccion = detector.detectar(leido.fragmento, leido.crudo_html)
        return lectura


def reloj_para(sorteo: Sorteo, publicacion) -> RelojSimulado:
    """Con fuentes reales, el reloj empieza al final de la ventana de publicación: el flujo consulta una sola vez,
    sin reintentos (repetir la consulta no cambia nada y la regla es una petición por fuente)."""
    return RelojSimulado(sorteo.momento() + timedelta(minutes=publicacion.minutos_espera_inicial +
                                                       publicacion.ventana_reintento_min))
