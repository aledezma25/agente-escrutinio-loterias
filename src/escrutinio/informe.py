"""Los informes para auditoría (sección 8.6): `informe.json` (la fuente de verdad) e `informe.html` (Jinja2, sin servidor).

Dos momentos: el informe del resultado (nodo H, el que revisan las aprobaciones) y el informe final (nodo IF, con la
liquidación). Todo sale del estado del flujo, que solo trae campos validados y lo que puso el código.
"""
from __future__ import annotations

import json
from pathlib import Path

from jinja2 import Environment, select_autoescape

from .configuracion import plan_premios
from .contraste import REGLAS
from .prompts import VERSION_PROMPTS

PLANTILLA = """<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>{{ titulo }}</title>
<style>body{font-family:sans-serif;max-width:960px;margin:2em auto;line-height:1.4}
table{border-collapse:collapse;width:100%;margin:.6em 0}td,th{border:1px solid #999;padding:4px 8px;text-align:left;vertical-align:top}
th{background:#eee}.aviso{border:1px solid #c00;padding:6px 10px}</style></head><body>
<h1>{{ titulo }}</h1>
<p><b>{{ i.identificacion.nombre }}</b> · sorteo del {{ i.identificacion.fecha_sorteo }} a las {{ i.identificacion.hora }}
{% if i.identificacion.movido_por_festivo %}(movido por festivo: {{ i.identificacion.festivo }}, fecha nominal {{ i.identificacion.fecha_nominal }}){% endif %}</p>
<h2>Registro de resultado (8.1)</h2>
<table>{% for k, v in i.registro.items() %}<tr><th>{{ k }}</th><td>{{ v if v is not none else "null" }}</td></tr>{% endfor %}</table>
<h2>Fuentes</h2>
<table><tr><th>Fuente</th><th>URL lógica</th><th>Consulta</th><th>Lectura</th><th>Hash</th><th>Extracción validada</th><th>Evidencia</th><th>Sospecha de inyección</th></tr>
{% for f in i.fuentes %}<tr><td>{{ f.fuente }}</td><td>{{ f.url }}</td><td>{{ f.consultado_en }}</td><td>{{ f.estado_lectura }}</td>
<td>{{ f.hash_contenido or "" }}</td><td>{{ f.extraccion or "sin extracción válida" }}</td><td>{{ f.fragmento_evidencia or "" }}</td>
<td>{% if f.sospecha_inyeccion %}<span class="aviso">sí: {{ f.sospecha_inyeccion|length }} hallazgo(s)</span>{% else %}no{% endif %}</td></tr>{% endfor %}</table>
<h2>Contraste</h2><p>Regla {{ i.contraste.regla }}: {{ i.contraste.texto_regla }}</p>
<ul>{% for d in i.contraste.decisiones %}<li>{{ d }}</li>{% endfor %}</ul>
{% if i.incidencia %}<h2>Incidencia</h2><p>{{ i.incidencia.motivo }}</p>{% if i.incidencia.nota_agente %}<p>Nota del agente
({{ i.incidencia.nota_agente.prioridad }}): {{ i.incidencia.nota_agente.resumen }}</p>{% endif %}{% endif %}
{% if i.diagnostico %}<h2>Diagnóstico del agente investigador</h2><p>{{ i.diagnostico }}</p>{% endif %}
{% if i.liquidacion %}<h2>Liquidación</h2>
<table><tr><th>Modalidad</th><th>Ganadores</th><th>Total (COP)</th></tr>{% for m, t in i.liquidacion.por_modalidad.items() %}
<tr><td>{{ m }}</td><td>{{ t.ganadores }}</td><td>{{ "{:,}".format(t.premio).replace(",", ".") }}</td></tr>{% endfor %}</table>
<p>Ganadores: {{ i.liquidacion.ganadores }} · Total a pagar: ${{ "{:,}".format(i.liquidacion.total_a_pagar).replace(",", ".") }} ·
CSV: {{ i.liquidacion.csv }}</p>
<h3>Apuestas inválidas ({{ i.liquidacion.invalidas|length }})</h3><ul>{% for a in i.liquidacion.invalidas %}<li>{{ a.id_apuesta }}: {{ a.motivo }}</li>{% endfor %}</ul>{% endif %}
<h2>Aprobaciones</h2><table><tr><th>Rol</th><th>Id</th><th>Decisión</th><th>Motivo</th><th>Hora</th><th>Simulada</th></tr>
{% for a in i.aprobaciones %}<tr><td>{{ a.rol }}</td><td>{{ a.id }}</td><td>{{ a.decision }}</td><td>{{ a.motivo }}</td><td>{{ a.hora }}</td><td>{{ "sí" if a.simulada else "no" }}</td></tr>{% endfor %}</table>
<h2>Métricas de la ejecución</h2><table><tr><th>Nodo</th><th>Llamadas</th><th>Tokens (ent / sal)</th><th>Costo (USD)</th><th>Latencia (s)</th></tr>
{% for m in i.metricas.por_nodo %}<tr><td>{{ m.nodo }}</td><td>{{ m.llamadas }}</td><td>{{ m.tokens_entrada }} / {{ m.tokens_salida }}</td><td>{{ "%.6f"|format(m.costo_usd) }}</td><td>{{ m.latencia_s }}</td></tr>{% endfor %}</table>
<p>Modelo: {{ i.metricas.modelo }} · variante: {{ i.metricas.variante }} · modo: {{ i.metricas.modo }}</p>
<p>Versiones: plan de premios {{ i.versiones.plan_premios }} · prompts {{ i.versiones.prompts }}</p>
</body></html>"""

_ENTORNO = Environment(autoescape=select_autoescape(default=True, default_for_string=True))


def _extraccion_txt(v: dict | None) -> str | None:
    if v is None:
        return None
    return f"número {v['numero']}, serie {v['serie']}" if v["publicado"] else "sin publicación del sorteo pedido"


def metricas(estado: dict, nombre_modelo: str, variante: str, modo: str) -> dict:
    por_nodo: dict[str, dict] = {}
    for m in estado.get("metricas", []):
        d = por_nodo.setdefault(m["nodo"], {"nodo": m["nodo"], "llamadas": 0, "tokens_entrada": 0, "tokens_salida": 0,
                                            "costo_usd": 0.0, "latencia_s": 0.0})
        for k in ("llamadas", "tokens_entrada", "tokens_salida", "costo_usd"):
            d[k] += m[k]
        d["latencia_s"] = round(d["latencia_s"] + m["latencia_s"], 3)
    filas = list(por_nodo.values())
    total = {k: sum(f[k] for f in filas) for k in ("llamadas", "tokens_entrada", "tokens_salida", "costo_usd")}
    return {"por_nodo": filas, "total": total, "modelo": nombre_modelo, "variante": variante, "modo": modo}


def armar(estado: dict, nombre_modelo: str, variante: str, modo: str, final: bool = False) -> dict:
    s, c = estado["sorteo"], estado["contraste"]
    fuentes = []
    for f in ("A", "B"):
        lec = estado["lecturas"][f]
        val = (estado.get("validas") or {}).get(f)
        fuentes.append({"fuente": f, "url": lec["url"], "consultado_en": lec["consultado_en"],
                        "estado_lectura": lec["estado"], "hash_contenido": lec.get("hash_contenido"),
                        "publicado_adaptador": lec.get("publicado_adaptador"),
                        "extraccion": _extraccion_txt(val), "valores": None if val is None else
                        {k: val[k] for k in ("publicado", "numero", "serie")},
                        "fragmento_evidencia": val.get("fragmento_evidencia") if val else None,
                        "sospecha_inyeccion": lec.get("sospecha_inyeccion") or []})
    aprobaciones = [{"rol": rol, **estado[k]} for rol, k in (("analista", "aprobacion_analista"),
                                                             ("auditor", "aprobacion_auditor")) if estado.get(k)]
    informe = {
        "tipo": "final" if final else "resultado",
        "identificacion": {k: s[k] for k in ("loteria", "nombre", "fecha_sorteo", "fecha_nominal", "hora",
                                              "movido_por_festivo", "festivo")},
        "registro": estado["registro"],
        "fuentes": fuentes,
        "contraste": {"regla": c["regla"], "texto_regla": REGLAS[c["regla"]], "decisiones": c["decisiones"]},
        "consultas": estado.get("consultas", []),
        "incidencia": estado.get("incidencia"),
        "diagnostico": estado.get("diagnostico"),
        "agente": estado.get("agente"),
        "liquidacion": estado.get("liquidacion") if final else None,
        "aprobaciones": aprobaciones,
        "metricas": metricas(estado, nombre_modelo, variante, modo),
        "versiones": {"plan_premios": plan_premios()["version"], "prompts": VERSION_PROMPTS},
    }
    return informe


def escribir(informe: dict, carpeta: Path) -> dict[str, str]:
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    nombre = "informe_final" if informe["tipo"] == "final" else "informe_resultado"
    ident = informe["identificacion"]
    base = f"{nombre}_{ident['loteria']}_{ident['fecha_sorteo']}"
    ruta_json, ruta_html = carpeta / f"{base}.json", carpeta / f"{base}.html"
    ruta_json.write_text(json.dumps(informe, ensure_ascii=False, indent=1), encoding="utf-8")
    titulo = ("Informe final" if informe["tipo"] == "final" else "Informe del resultado") + \
        f" · {ident['nombre']} · {ident['fecha_sorteo']}"
    ruta_html.write_text(_ENTORNO.from_string(PLANTILLA).render(i=informe, titulo=titulo), encoding="utf-8")
    return {"json": str(ruta_json), "html": str(ruta_html)}
