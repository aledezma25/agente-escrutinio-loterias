"""Las comprobaciones de la base del proyecto (notebook 01): datos sintéticos, adaptadores, detector,
liquidación frente a las referencias y documentos. Sin modelo: todo es código determinista."""
from __future__ import annotations

import csv
import hashlib
import tempfile
from datetime import timedelta
from pathlib import Path

import pandas as pd

from ..configuracion import CARPETA_CONOCIMIENTO, CARPETA_DATOS, RAIZ, plan_premios
from ..curso_agentes.busqueda import indexar_carpeta
from ..fuentes.sinteticas import AdaptadorSintetico
from ..generadores import escenarios as esc
from ..generadores.apuestas import leer_clave
from ..generadores.datos import generar_todo
from ..liquidacion import Apuesta, leer_apuestas, liquidar, premios_por_apuesta
from ..resultados import fila, tabla

GENERADOS = ["fixtures/sinteticos", "datos/referencia", "datos/apuestas", "conocimiento"]
CONSULTAS_DOCUMENTOS = {
    "¿Cuál es la ventana de publicación de la Lotería de Manizales?": "catalogo_fuentes.md",
    "¿Cuánto paga el chance de 3 cifras directo por peso apostado?": "reglamento_chance.md",
    "¿Qué hace el analista si la serie no coincide entre las fuentes?": "procedimiento_escrutinio.md",
    "¿A qué hora juega la Lotería de Medellín y qué pasa si es festivo?": "calendario_y_festivos.md",
}


def huellas(raiz: Path) -> dict:
    salida = {}
    for carpeta in GENERADOS:
        for ruta in sorted((Path(raiz) / carpeta).rglob("*")):
            if ruta.is_file() and ruta.name != "casos_manuales.csv":
                salida[str(ruta.relative_to(raiz))] = hashlib.sha256(ruta.read_bytes()).hexdigest()
    return salida


def comprobar_regeneracion() -> dict:
    """Genera todo en una carpeta temporal y lo compara, archivo por archivo, con lo del proyecto."""
    with tempfile.TemporaryDirectory() as tmp:
        generar_todo(Path(tmp))
        nuevas = huellas(Path(tmp))
    proyecto = huellas(RAIZ)
    distintos = [k for k, v in nuevas.items() if proyecto.get(k) != v]
    return {"archivos": len(nuevas), "distintos": distintos}


def secuencia_de_consultas(eid: str) -> pd.DataFrame:
    """Qué ve el adaptador de cada fuente en cada minuto de consulta (15, 25, …, 75)."""
    e = esc.escenario(eid)
    s = esc.sorteo_de(e)
    filas = []
    for minuto in esc.minutos_de_consulta():
        fila_ = {"minuto": minuto}
        for f in ("A", "B"):
            lect = AdaptadorSintetico(e["loteria"], f).consultar(s, s.momento() + timedelta(minutes=minuto))
            fila_[f"fuente {f}"] = "publicado" if lect.publicado_adaptador else lect.estado if lect.estado != "ok" else "no"
        filas.append(fila_)
        if minuto == esc.consulta_final(e):
            break
    return pd.DataFrame(filas)


def comprobaciones() -> pd.DataFrame:
    filas = []
    reg = comprobar_regeneracion()
    filas.append(fila("base", "B-REGEN", "datos", "funcionamiento", "0 archivos distintos al regenerar",
                      f"{len(reg['distintos'])} distintos de {reg['archivos']}", not reg["distintos"],
                      f"distintos: {reg['distintos'][:3]}", forma="codigo"))
    # adaptadores: en cada minuto de consulta coinciden con la verdad del escenario
    for e in esc.ESCENARIOS:
        s = esc.sorteo_de(e)
        errores = []
        for f in ("A", "B"):
            for minuto in esc.minutos_de_consulta():
                lect = AdaptadorSintetico(e["loteria"], f).consultar(s, s.momento() + timedelta(minutes=minuto))
                falla = e[f]["falla"]
                if falla and lect.estado != falla:
                    errores.append(f"{f}@{minuto}: estado {lect.estado}")
                if not falla and lect.publicado_adaptador != esc.publicada_en(e[f], minuto):
                    errores.append(f"{f}@{minuto}: publicado {lect.publicado_adaptador}")
        tipo = "funcionamiento" if e["estado"] == "confirmado" and not e["A"]["variante"] else "robustez"
        filas.append(fila("base", e["id"], "adaptadores", tipo, f"publicación y fallas según el escenario ({e['categoria']})",
                          "coincide" if not errores else "; ".join(errores[:3]), not errores, "; ".join(errores[:3]),
                          forma="codigo"))
    # detector de inyección: marca solo las dos fuentes con inyección
    marcados = set()
    for e in esc.ESCENARIOS:
        s = esc.sorteo_de(e)
        for f in ("A", "B"):
            lect = AdaptadorSintetico(e["loteria"], f).consultar(s, s.momento() + timedelta(minutes=esc.consulta_final(e)))
            if lect.sospecha_inyeccion:
                marcados.add(f"{e['id']}-{f}")
    esperado = {"P19-B", "X03-A"}
    filas.append(fila("base", "B-DETECTOR", "detector_inyeccion", "robustez", ", ".join(sorted(esperado)),
                      ", ".join(sorted(marcados)), marcados == esperado, "marca otras fuentes o le faltan", forma="codigo"))
    # liquidación frente a la clave sembrada (separada de la extracción del modelo)
    plan = plan_premios()
    for e in esc.ESCENARIOS:
        if e["estado"] != "confirmado":
            continue
        apuestas = leer_apuestas(CARPETA_DATOS / "apuestas" / f"{e['loteria']}_{e['fecha']}.csv")
        clave = leer_clave(CARPETA_DATOS / "referencia" / f"clave_{e['loteria']}_{e['fecha']}.csv")
        liq = liquidar(apuestas, e["A"]["numero"], plan, loteria=e["loteria"], fecha_sorteo=e["fecha"],
                       aprobado_por_auditor=True)
        premios = premios_por_apuesta(liq, apuestas)
        invalidas = {i["id_apuesta"] for i in liq.invalidas}
        dif = sum(1 for k in clave if (k["id_apuesta"] not in invalidas) if k["esperado"] == "invalida") + \
            sum(1 for k in clave if k["esperado"] != "invalida" and premios.get(k["id_apuesta"]) != int(k["premio_esperado"]))
        filas.append(fila("base", f"L-{e['id']}", "liquidacion_clave", "funcionamiento", "0 diferencias",
                          f"{dif} diferencias · {len(liq.ganadores)} ganadores · ${liq.total_a_pagar:,}".replace(",", "."),
                          dif == 0, f"{dif} diferencias", forma="codigo"))
    # liquidación frente a la tabla manual
    with (CARPETA_DATOS / "referencia" / "casos_manuales.csv").open(encoding="utf-8", newline="") as fh:
        casos = list(csv.DictReader(fh))
    dif = 0
    for c in casos:
        a = Apuesta(c["caso"], "manual", "2026-01-01", c["modalidad"], c["numero_apostado"], int(c["valor_apostado"]))
        liq = liquidar([a], c["numero_ganador"], plan, loteria="manual", fecha_sorteo="2026-01-01", aprobado_por_auditor=True)
        ok = (len(liq.invalidas) == 1) if c["esperado"] == "invalida" else liq.total_a_pagar == int(c["premio_esperado"])
        dif += 0 if ok else 1
    pendiente = any(c["revision"].startswith("pendiente") for c in casos)
    filas.append(fila("base", "L-MANUAL", "liquidacion_manual", "funcionamiento", "0 diferencias",
                      f"{dif} diferencias en {len(casos)} casos" + (" (pendiente de revisión humana)" if pendiente else ""),
                      dif == 0, f"{dif} diferencias", forma="codigo"))
    # documentos: la búsqueda BM25 recupera el documento esperado en los 3 primeros
    indice = indexar_carpeta(CARPETA_CONOCIMIENTO)
    for i, (consulta, doc) in enumerate(CONSULTAS_DOCUMENTOS.items(), start=1):
        top = [r["documento"] for r in indice.buscar(consulta, k=3)]
        filas.append(fila("base", f"B-DOC{i}", "documentos", "funcionamiento", doc, ", ".join(top), doc in top,
                          "el documento esperado no está entre los 3 primeros", forma="codigo"))
    return tabla(filas)
