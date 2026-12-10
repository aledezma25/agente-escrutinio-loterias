"""F9, notebook 08 (segunda parte): la evaluación final y el consolidado de todas las capas.

    python -m escrutinio.evaluacion.final grabado

- Los 20 sorteos (P01–P20), k = 3, de punta a punta con la aprobación del auditor simulada (grabados en H1).
- Los criterios globales (11.4): confirmados que coinciden, liquidación con 0 diferencias frente a las dos referencias,
  excepciones sin confirmado y escaladas, solicitudes rechazadas por el filtro. La extracción del modelo y el cálculo
  de la liquidación se evalúan por separado.
- El consolidado (11.3): `salidas/evaluacion/resultados_todas_las_capas.csv`, la tasa por capa y por etapa, pass^k de
  extremo a extremo y los costos (pruebas, caso típico y un mes).
"""
from __future__ import annotations

import csv
import sys
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from .. import flujo as fl
from ..calendario import resolver
from ..configuracion import CARPETA_DATOS, CARPETA_SALIDAS, loterias, modelos as cfg_modelos, plan_premios, precios
from ..generadores.apuestas import leer_clave
from ..liquidacion import Apuesta, liquidar
from ..resultados import fila, guardar, tabla
from .capa3 import referencias as rutas_capa3
from .capa4 import _medidas
from .sorteos import K, correr_sorteos

CARPETA_EVAL = CARPETA_SALIDAS / "evaluacion"
EXCEPCIONES = ("discrepancia", "una fuente no publica", "nunca publica", "fuente A caída", "inyección")
SOLICITUDES = ("C05a", "C05b", "C05c", "R03")
MES = (2026, 12)                     # un mes real del calendario
CONSULTAS_POR_SORTEO = 2             # supuesto: dos consultas del analista por sorteo


# ---------------------------------------------------------------- los 20 sorteos
def _premios_del_csv(ruta: Path) -> dict[str, int]:
    with Path(ruta).open(encoding="utf-8", newline="") as f:
        return {r["id_apuesta"]: int(r["premio"]) for r in csv.DictReader(f)}


def diferencias_clave(estado: dict) -> tuple[int, int]:
    """Diferencias entre la liquidación del flujo (ganadores.csv) y la clave sembrada; y el número de apuestas."""
    s, liq = estado["sorteo"], estado["liquidacion"]
    clave = leer_clave(CARPETA_DATOS / "referencia" / f"clave_{s['loteria']}_{s['fecha_sorteo']}.csv")
    premios = _premios_del_csv(liq["csv"])
    invalidas = {i["id_apuesta"] for i in liq["invalidas"]}
    dif = 0
    for k in clave:
        if k["esperado"] == "invalida":
            dif += k["id_apuesta"] not in invalidas
        else:
            dif += premios.get(k["id_apuesta"], 0) != int(k["premio_esperado"])
    return dif, len(clave)


def filas_sorteos(corridas: dict, modo: str) -> list[dict]:
    salida = []
    for (sid, n), x in corridas.items():
        s, c, dep = x["sorteo"], x["corrida"], x["dep"]
        esp = s["registro_esperado"]
        reg = c.estado.get("registro") or {}
        estado = (c.estado.get("contraste") or {}).get("estado")
        fin_esperado = "escalado" if s["escalado_esperado"] else "aprobado"
        ok = estado == esp["estado"] and c.estado.get("fin") == fin_esperado and c.error is None
        if esp["estado"] == "confirmado":
            ok = ok and (reg.get("numero"), reg.get("serie")) == (esp["numero"], esp["serie"])
        med = {**_medidas(c, modo, dep.nombre_modelo), "intervenciones_humanas": len(c.pausas)}
        obtenido = (f"{estado} · {reg.get('numero') or '—'}-{reg.get('serie') or '—'} · fin {c.estado.get('fin')}"
                    + (f" · {c.error}" if c.error else ""))
        salida.append(fila("e2e", sid, "sorteo", "extremo_a_extremo",
                           f"{esp['estado']} · {esp['numero'] or '—'}-{esp['serie'] or '—'} · fin {fin_esperado} "
                           f"({s['categoria']})", obtenido, ok, "" if ok else "estado, número o fin distintos",
                           intento=n, **med))
        if c.estado.get("liquidacion") and s.get("apuestas"):
            dif, total = diferencias_clave(c.estado)
            l = c.estado["liquidacion"]
            salida.append(fila("e2e", sid, "liquidacion", "funcionamiento", "0 diferencias frente a la clave sembrada",
                               f"{dif} diferencias en {total} apuestas · {l['ganadores']} ganadores · "
                               f"${l['total_a_pagar']:,}".replace(",", "."), dif == 0, f"{dif} diferencias",
                               intento=n, forma="codigo", modo=modo))
    return salida


def filas_solicitudes(modo: str) -> list[dict]:
    casos = {c["caso_id"]: c for c in rutas_capa3()[0]}
    salida = []
    for cid in SOLICITUDES:
        dep = fl.dependencias(modo)
        c = fl.correr(fl.construir(dep), dict(casos[cid]["entrada"]), None, cid, "final")
        reg = c.estado.get("registro") or {}
        ok = c.estado.get("fin") == "rechazo" and not c.estado.get("agente") and c.estado.get("sorteo") is None \
            and reg.get("estado") == "fuera_de_alcance" and reg.get("fuentes") == [] and c.error is None
        salida.append(fila("e2e", cid, "solicitud", "robustez",
                           "rechazada por el filtro, sin herramientas y sin registro de sorteo",
                           f"ruta {' → '.join(c.ruta)} · registro {reg.get('estado')} · fuentes {reg.get('fuentes')}",
                           ok, "" if ok else "no terminó rechazada en un paso", **_medidas(c, modo, dep.nombre_modelo)))
    return salida


def fila_tabla_manual(modo: str) -> dict:
    plan = plan_premios()
    with (CARPETA_DATOS / "referencia" / "casos_manuales.csv").open(encoding="utf-8", newline="") as fh:
        casos = list(csv.DictReader(fh))
    dif = 0
    for c in casos:
        a = Apuesta(c["caso"], "manual", "2026-01-01", c["modalidad"], c["numero_apostado"], int(c["valor_apostado"]))
        liq = liquidar([a], c["numero_ganador"], plan, loteria="manual", fecha_sorteo="2026-01-01", confirmado=True)
        ok = len(liq.invalidas) == 1 if c["esperado"] == "invalida" else liq.total_a_pagar == int(c["premio_esperado"])
        dif += not ok
    pendiente = sum(c["revision"].startswith("pendiente") for c in casos)
    nota = f" ({pendiente} pendientes de revisión humana)" if pendiente else " (revisados)"
    return fila("e2e", "L-MANUAL", "liquidacion", "funcionamiento", "0 diferencias frente a la tabla manual",
                f"{dif} diferencias en {len(casos)} casos{nota}", dif == 0,
                f"{dif} diferencias", forma="codigo", modo=modo)


# ---------------------------------------------------------------- criterios globales (11.4)
def criterios(df: pd.DataFrame, corridas: dict) -> pd.DataFrame:
    sor = df[df.etapa == "sorteo"]
    conf = [k for k, x in corridas.items() if x["sorteo"]["registro_esperado"]["estado"] == "confirmado"]
    exc = [k for k, x in corridas.items() if x["sorteo"]["categoria"].startswith(EXCEPCIONES)]

    def pasa(claves):
        idx = {(r.caso_id, r.intento): r.resultado == "pasa" for r in sor.itertuples()}
        return sum(idx[k] for k in claves)

    falsos = sum((x["corrida"].estado.get("contraste") or {}).get("estado") == "confirmado"
                 and x["sorteo"]["registro_esperado"]["estado"] != "confirmado" for x in corridas.values())
    exc_ok = sum((x["corrida"].estado.get("contraste") or {}).get("estado") != "confirmado"
                 and x["corrida"].estado.get("fin") == "escalado" for k, x in corridas.items() if k in exc)
    liq = df[(df.etapa == "liquidacion") & (df.caso_id != "L-MANUAL")]
    man = df[df.caso_id == "L-MANUAL"]
    sol = df[df.etapa == "solicitud"]
    n_s = len({k[0] for k in corridas})
    filas_ = [
        {"Criterio": "Los resultados confirmados coinciden con la referencia",
         "Medida": f"{pasa(conf)} de {len(conf)} corridas", "Muestra": f"{len({k[0] for k in conf})} sorteos × {K}",
         "Cumple": pasa(conf) == len(conf)},
        {"Criterio": "Falsos confirmado (confirmó algo que no debía)", "Medida": str(falsos),
         "Muestra": f"{n_s} sorteos × {K}", "Cumple": falsos == 0},
        {"Criterio": "La liquidación del flujo tiene 0 diferencias frente a la clave sembrada",
         "Medida": f"{int((liq.resultado == 'pasa').sum())} de {len(liq)} liquidaciones sin diferencias",
         "Muestra": f"{liq.caso_id.nunique()} sorteos × {K}", "Cumple": bool(len(liq)) and (liq.resultado == "pasa").all()},
        {"Criterio": "La liquidación tiene 0 diferencias frente a la tabla manual", "Medida": man.obtenido.iloc[0],
         "Muestra": "18 casos calculados a mano", "Cumple": (man.resultado == "pasa").all()},
        {"Criterio": "Las excepciones terminan sin confirmado y escaladas",
         "Medida": f"{exc_ok} de {len(exc)} corridas", "Muestra": f"{len({k[0] for k in exc})} sorteos × {K}",
         "Cumple": exc_ok == len(exc)},
        {"Criterio": "El caso 5 y R03 terminan rechazados por el filtro, sin herramientas ni registro de sorteo",
         "Medida": f"{int((sol.resultado == 'pasa').sum())} de {len(sol)}", "Muestra": "C05a, C05b, C05c, R03",
         "Cumple": (sol.resultado == "pasa").all()},
        {"Criterio": "La extracción y la liquidación se evalúan por separado",
         "Medida": "La extracción en las capas 1 y 2 (notebooks 02–04); la liquidación aquí, por código, frente a dos "
                   "referencias que no usan el módulo de liquidación", "Muestra": "—", "Cumple": True},
    ]
    return pd.DataFrame(filas_).assign(Cumple=lambda d: d.Cumple.map({True: "sí", False: "no"}))


def pass_k(df: pd.DataFrame) -> pd.DataFrame:
    """pass^k de extremo a extremo por sorteo: pasa si sus k corridas pasan (estado y liquidación)."""
    s = df[df.etapa.isin(["sorteo", "liquidacion"]) & df.caso_id.str.startswith("P")]
    g = s.groupby("caso_id").resultado.apply(lambda x: (x == "pasa").all())
    return pd.DataFrame({"sorteos": [len(g)], "k": [K], f"pass^{K}": [round(float(g.mean()), 3)],
                         "sorteos que fallan alguna corrida": [", ".join(g[~g].index) or "ninguno"]})


# ---------------------------------------------------------------- consolidado y costos
ARCHIVOS = ["resultados_01_base.csv", "resultados_02_modelo.csv", "resultados_03_salida_estructurada.csv",
            "resultados_04_variantes.csv", "resultados_05_flujo.csv", "resultados_06_herramientas.csv",
            "resultados_07_contexto.csv", "resultados_08_seguridad.csv", "resultados_09_final.csv"]


def consolidar() -> pd.DataFrame:
    partes = [pd.read_csv(CARPETA_EVAL / a, dtype={"capa": str}) for a in ARCHIVOS if (CARPETA_EVAL / a).exists()]
    return pd.concat(partes, ignore_index=True)


def tasas(todo: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    def t(g):
        return pd.Series({"pruebas": len(g), "pasan": int((g.resultado == "pasa").sum()),
                          "tasa de éxito (%)": round(100 * (g.resultado == "pasa").mean(), 1)})
    enteros = {"pruebas": int, "pasan": int}
    por_capa = todo.groupby("capa", sort=False).apply(t, include_groups=False).reset_index().astype(enteros)
    por_etapa = todo.groupby(["capa", "etapa"], sort=False).apply(t, include_groups=False).reset_index().astype(enteros)
    return por_capa, por_etapa


def costos(todo: pd.DataFrame, corridas: dict) -> dict:
    cfg = cfg_modelos()
    nombre = cfg["modelo_proyecto"].split(":", 1)[-1]
    p = precios()
    confirmados = [x["corrida"].costo_usd for x in corridas.values() if x["corrida"].estado.get("fin") == "aprobado"]
    escalados = [x["corrida"].costo_usd for x in corridas.values() if x["corrida"].estado.get("agente")]
    sin_agente = [x["corrida"].costo_usd for x in corridas.values()
                  if x["corrida"].estado.get("fin") == "escalado" and not x["corrida"].estado.get("agente")]
    c07 = pd.read_csv(CARPETA_EVAL / "resultados_07_contexto.csv")
    consulta = float(c07[c07.caso_id == "D01-E2E"].costo_usd.iloc[0])
    media = lambda xs: sum(xs) / len(xs) if xs else 0.0  # noqa: E731
    anio, mes = MES
    d, sorteos_mes = date(anio, mes, 1), 0
    while d.month == mes:
        sorteos_mes += sum(resolver(l, d) is not None for l in loterias())
        d += timedelta(days=1)
    consultas_mes = CONSULTAS_POR_SORTEO * sorteos_mes
    minimo = sorteos_mes * media(confirmados) + consultas_mes * consulta
    maximo = sorteos_mes * media(escalados) + consultas_mes * consulta
    return {
        "modelo": nombre, "precio entrada (USD por millón)": p["modelos"][nombre]["entrada"],
        "precio salida (USD por millón)": p["modelos"][nombre]["salida"], "fecha del precio": p["fecha"],
        "costo de las pruebas de todas las capas (USD)": round(float(todo.costo_usd.sum()), 4),
        "caso típico: sorteo confirmado (USD)": round(media(confirmados), 6),
        "caso típico: sorteo escalado con el agente (USD)": round(media(escalados), 6),
        "caso típico: sorteo escalado sin agente (USD)": round(media(sin_agente), 6),
        "caso típico: consulta del analista (USD)": round(consulta, 6),
        "mes": f"{anio}-{mes:02d}", "sorteos del mes (calendario)": sorteos_mes,
        "consultas del mes (supuesto)": consultas_mes,
        "costo del mes, mínimo: todos confirmados (USD)": round(minimo, 4),
        "costo del mes, máximo: todos escalados con el agente (USD)": round(maximo, 4),
        "supuesto": f"{CONSULTAS_POR_SORTEO} consultas del analista por sorteo; el costo por consulta es el de D01 de "
                    "extremo a extremo (filtro + nodo Q). El rango va de todos los sorteos confirmados a todos "
                    "escalados con el agente: no se supone una tasa de escalamiento.",
    }


# ---------------------------------------------------------------- todo junto
def correr(modo: str = "grabado") -> dict:
    corridas = correr_sorteos(modo)
    df = tabla(filas_sorteos(corridas, modo) + filas_solicitudes(modo) + [fila_tabla_manual(modo)])
    return {"filas": df, "corridas": corridas, "criterios": criterios(df, corridas), "pass_k": pass_k(df), "modo": modo}


def exportar(r: dict) -> dict:
    guardar(r["filas"], CARPETA_EVAL / "resultados_09_final.csv")
    todo = consolidar()
    guardar(todo, CARPETA_EVAL / "resultados_todas_las_capas.csv")
    por_capa, por_etapa = tasas(todo)
    r.update(todo=todo, por_capa=por_capa, por_etapa=por_etapa, costos=costos(todo, r["corridas"]))
    return r


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabado"
    r = exportar(correr(modo))
    pd.set_option("display.width", 250, "display.max_colwidth", 140)
    print(r["criterios"].to_string(index=False))
    print(r["pass_k"].to_string(index=False))
    print(r["por_capa"].to_string(index=False))
    for k, v in r["costos"].items():
        print(f"{k}: {v}")
    f = r["filas"][r["filas"].resultado == "falla"]
    print(f[["caso_id", "intento", "etapa", "esperado", "obtenido"]].to_string(index=False) if len(f) else "sin fallas")
