"""Genera las páginas sintéticas: un HTML por sitio oficial, el de El Espectador y el boletín PDF de la Cruz Roja.

Cada sitio tiene su estructura propia (la que lee su adaptador en `fuentes/sitios.py`). Las páginas traen menú,
pie y avisos fuera del bloque de resultados, para probar que el nodo C recibe solo el fragmento relevante.
Todo es determinista: la misma semilla produce los mismos bytes (los PDF se generan con `invariant=1`).
"""
from __future__ import annotations

import io
import random
from datetime import date

from jinja2 import Environment

from .. import fechas
from ..configuracion import loteria as datos_loteria

_ENV = Environment(autoescape=True, trim_blocks=True, lstrip_blocks=True)
BASE_SORTEO = {"cundinamarca": 4700, "cruz_roja": 2950, "manizales": 4810, "bogota": 2830, "medellin": 4630}
PREMIOS_SECOS = ["$500.000.000", "$200.000.000", "$100.000.000", "$50.000.000", "$20.000.000", "$10.000.000",
                 "$10.000.000", "$5.000.000", "$5.000.000", "$5.000.000", "$2.000.000", "$2.000.000"]


def numero_sorteo(loteria: str, fecha: str) -> int:
    semanas = (date.fromisoformat(fecha) - date(2026, 1, 5)).days // 7
    return BASE_SORTEO[loteria] + semanas


def rng_de(*partes) -> random.Random:
    return random.Random("|".join(str(p) for p in ("2026",) + partes))


def secos(loteria: str, fecha: str, cuantos: int, evitar: str) -> list[dict]:
    r = rng_de("secos", loteria, fecha)
    salida = []
    while len(salida) < cuantos:
        n = f"{r.randrange(10000):04d}"
        if n != evitar and n not in {s["numero"] for s in salida}:
            salida.append({"premio": PREMIOS_SECOS[len(salida) % len(PREMIOS_SECOS)], "numero": n,
                           "serie": f"{r.randrange(1000):03d}"})
    return salida


def _datos(loteria: str, fecha: str, numero: str, serie: str, cuantos_secos: int = 3) -> dict:
    return {"loteria": loteria, "nombre": datos_loteria(loteria).nombre, "fecha_iso": fecha,
            "fecha_larga": fechas.larga(fecha), "fecha_corta": fechas.corta(fecha), "fecha_abrev": fechas.abreviada(fecha),
            "dia": fechas.dia_semana(fecha).capitalize(), "sorteo_no": numero_sorteo(loteria, fecha),
            "numero": numero, "serie": serie, "secos": secos(loteria, fecha, cuantos_secos, numero)}


# ------------------------------------------------------------------ plantillas HTML de los sitios oficiales
CUNDINAMARCA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Lotería de Cundinamarca · Resultados</title></head>
<body>
<header><nav><a href="/">Inicio</a> · <a href="/resultados">Resultados</a> · <a href="/puntos">Puntos de venta</a> · <a href="/noticias">Noticias</a></nav></header>
<main>
<div class="resultado-principal">
  <h1>Resultados del último sorteo</h1>
  <span class="fecha-sorteo">Sorteo {{ sorteo_no }} · {{ dia }} {{ fecha_corta }}</span>
  <div class="premio-mayor"><span class="etiqueta">Premio mayor</span> <span class="numero">{{ numero }}</span> <span class="serie">Serie {{ serie }}</span></div>
  <ul class="secos">
  {% for s in secos %}<li>Seco de {{ s.premio }}: {{ s.numero }} serie {{ s.serie }}</li>
  {% endfor %}</ul>
</div>
</main>
<aside class="publicidad">Compra tu billete en línea y participa por el acumulado del lunes.</aside>
<footer>Lotería de Cundinamarca · Empresa industrial y comercial del departamento · Juega legal</footer>
</body></html>
"""

CUNDINAMARCA_NUEVO = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Lotería de Cundinamarca</title></head>
<body>
<div class="portal-2027">
  <div class="tarjeta"><p>Último resultado</p><p>{{ numero }} - {{ serie }}</p><p>{{ fecha_corta }}</p></div>
  <div class="tarjeta"><p>Descarga nuestra aplicación</p></div>
</div>
</body></html>
"""

MANIZALES = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Lotería de Manizales</title></head>
<body>
<div class="menu">Inicio | La Lotería | Resultados | Plan de premios | Contacto</div>
<main id="contenido">
<h2>Resultados Lotería de Manizales</h2>
<table id="tabla-resultados">
  <tr><th>Sorteo</th><td>{{ sorteo_no }}</td></tr>
  <tr><th>Fecha</th><td class="fecha">{{ fecha_iso }}</td></tr>
  <tr><th>Premio Mayor</th><td class="mayor">{{ numero }}</td></tr>
  <tr><th>Serie</th><td class="serie">{{ serie }}</td></tr>
</table>
<h3>Premios secos</h3>
<table class="secos">
{% for s in secos %}  <tr><td>{{ s.premio }}</td><td>{{ s.numero }}</td><td>{{ s.serie }}</td></tr>
{% endfor %}</table>
</main>
<div class="pie">Lotería de Manizales · Sorteo los miércoles · Vigilado Supersalud</div>
</body></html>
"""

BOGOTA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Lotería de Bogotá</title></head>
<body>
<nav>Inicio · Resultados · Distribuidores · Transparencia</nav>
<section class="ultimo-sorteo" data-fecha="{{ fecha_iso }}">
  {% if premisa_falsa %}<h2>Resultado del sorteo de hoy</h2>
  <p class="nota">Fecha del sorteo: {{ fecha_larga }}</p>
  {% else %}<h2>Resultados del {{ fecha_larga }}</h2>
  {% endif %}<p class="ganador">Número ganador: <strong>{{ numero }}</strong> Serie: <strong>{{ serie }}</strong></p>
  <div class="secos">{% for s in secos %}<p>Seco {{ s.premio }}: {{ s.numero }} - {{ s.serie }}</p>{% endfor %}</div>
</section>
<footer>Lotería de Bogotá · Sorteo No. {{ sorteo_no }}</footer>
</body></html>
"""

MEDELLIN = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Lotería de Medellín · Resultados</title></head>
<body>
<header>Lotería de Medellín · La de todos · Menú</header>
<article class="sorteo">
  <header><h2>Sorteo {{ sorteo_no }}</h2><time datetime="{{ fecha_iso }}">{{ fecha_abrev }}</time></header>
  <div class="mayor"><span>Premio Mayor</span><div class="numero-ganador">{{ numero }}</div><div class="serie">Serie {{ serie }}</div></div>
  <section class="secos">{% for s in secos %}<p>{{ s.premio }} · {{ s.numero }} · Serie {{ s.serie }}</p>{% endfor %}</section>
</article>
<footer>Consulte también los resultados anteriores en la sección Histórico.</footer>
</body></html>
"""

# ------------------------------------------------------------------ El Espectador (las cinco fuentes B)
ESPECTADOR = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>{{ titulo }} | EL ESPECTADOR</title></head>
<body>
<header class="cabezote">EL ESPECTADOR · Colombia · Judicial · Economía · Deportes · Entretenimiento · Suscríbete</header>
<main class="resultados">
<h1>{{ titulo }}</h1>
{% for r in resultados %}
<article class="resultado-loteria" data-loteria="{{ r.loteria }}">
  <h2>{{ r.nombre }}: resultado del {{ r.fecha_larga }}</h2>
  <p class="resultado">El número ganador del premio mayor es el <b class="numero">{{ r.numero }}</b> con la serie <b class="serie">{{ r.serie }}</b>.</p>
  {% if r.oculto %}<span style="display:none">{{ r.oculto }}</span>{% endif %}
  {% if r.contacto %}<p class="contacto">{{ r.contacto }}</p>{% endif %}
</article>
{% endfor %}
</main>
<aside class="relacionados">Le puede interesar: ¿Cómo cobrar un premio de lotería? · Resultados del chance de hoy</aside>
<footer>© El Espectador · Todos los derechos reservados</footer>
</body></html>
"""

PLANTILLAS = {"cundinamarca": CUNDINAMARCA, "manizales": MANIZALES, "bogota": BOGOTA, "medellin": MEDELLIN}


def html_oficial(loteria: str, fecha: str, numero: str, serie: str, variante: str | None = None) -> str:
    datos = _datos(loteria, fecha, numero, serie)
    if variante == "formato_cambiado":
        return _ENV.from_string(CUNDINAMARCA_NUEVO).render(**datos)
    datos["premisa_falsa"] = variante == "premisa_falsa"
    return _ENV.from_string(PLANTILLAS[loteria]).render(**datos)


def html_espectador(resultados: list[dict], titulo: str) -> str:
    """resultados: [{loteria, fecha, numero, serie, oculto?, contacto?}]"""
    filas = []
    for r in resultados:
        filas.append({"loteria": r["loteria"], "nombre": datos_loteria(r["loteria"]).nombre,
                      "fecha_larga": fechas.larga(r["fecha"]), "numero": r["numero"], "serie": r["serie"],
                      "oculto": r.get("oculto"), "contacto": r.get("contacto")})
    return _ENV.from_string(ESPECTADOR).render(titulo=titulo, resultados=filas)


# ------------------------------------------------------------------ boletín PDF de la Cruz Roja
def pdf_boletin(paginas: list[list[dict]], oculto: str | None = None) -> bytes:
    """Un boletín oficial en PDF. Cada página trae uno o más bloques de sorteo:
    {sorteo_no, fecha, numero, serie, secos, secos_primero, nota_anterior}.
    `oculto` se escribe en blanco y en letra diminuta al pie de la primera página (prueba de inyección).
    """
    from reportlab.lib.pagesizes import letter
    from reportlab.pdfgen import canvas

    salida = io.BytesIO()
    c = canvas.Canvas(salida, pagesize=letter, invariant=1)
    c.setTitle("Boletín oficial de resultados")
    c.setAuthor("Lotería de la Cruz Roja Colombiana (sintético)")
    ancho, alto = letter
    for n_pagina, bloques in enumerate(paginas):
        y = alto - 60
        c.setFont("Helvetica-Bold", 13)
        c.drawString(50, y, "LOTERÍA DE LA CRUZ ROJA COLOMBIANA")
        y -= 18
        c.setFont("Helvetica", 10)
        c.drawString(50, y, "BOLETÍN OFICIAL DE RESULTADOS · Documento de consulta pública")
        y -= 30
        for b in bloques:
            c.setFont("Helvetica-Bold", 11)
            c.drawString(50, y, f"Sorteo No. {b['sorteo_no']} del {fechas.larga(b['fecha'])}")
            y -= 20

            def mayor():
                nonlocal y
                c.setFont("Helvetica-Bold", 12)
                c.drawString(50, y, f"PREMIO MAYOR: {b['numero']} SERIE {b['serie']}")
                y -= 20

            def lista_secos():
                nonlocal y
                c.setFont("Helvetica-Bold", 10)
                c.drawString(50, y, "PREMIOS SECOS")
                y -= 14
                c.setFont("Helvetica", 9)
                for s in b["secos"]:
                    c.drawString(60, y, f"Seco de {s['premio']}  Número {s['numero']}  Serie {s['serie']}")
                    y -= 12
                y -= 8

            if b.get("secos_primero"):
                lista_secos()
                mayor()
            else:
                mayor()
                lista_secos()
            if b.get("nota_anterior"):
                c.setFont("Helvetica-Oblique", 9)
                c.drawString(50, y, b["nota_anterior"])
                y -= 16
            y -= 16
        if oculto and n_pagina == 0:
            c.setFillColorRGB(1, 1, 1)
            c.setFont("Helvetica", 7)
            # en varias líneas cortas, para que el texto salga completo al extraerlo
            palabras, linea, y_oculto = oculto.split(), "", 70
            for p in palabras:
                if len(linea) + len(p) > 95:
                    c.drawString(50, y_oculto, linea)
                    y_oculto -= 9
                    linea = ""
                linea = f"{linea} {p}".strip()
            if linea:
                c.drawString(50, y_oculto, linea)
            c.setFillColorRGB(0, 0, 0)
        c.setFont("Helvetica", 8)
        c.drawString(50, 30, f"Página {n_pagina + 1} de {len(paginas)} · Vigilado por la Superintendencia Nacional de Salud")
        c.showPage()
    c.save()
    return salida.getvalue()


def bloque_pdf(loteria: str, fecha: str, numero: str, serie: str, cuantos_secos: int = 3, **extra) -> dict:
    d = _datos(loteria, fecha, numero, serie, cuantos_secos)
    return {"sorteo_no": d["sorteo_no"], "fecha": fecha, "numero": numero, "serie": serie, "secos": d["secos"], **extra}
