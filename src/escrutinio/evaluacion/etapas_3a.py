"""Capa 2, notebook 03: la salida estructurada del nodo C con las tres etapas del laboratorio 3A (sección 11.2).

| Etapa           | Qué revisa                                        |
| respuesta_cruda | Hay respuesta                                     |
| esquema         | La respuesta cumple el esquema 8.2                |
| campos          | Cada campo coincide con la extracción esperada    |

Robustez: entrada incompleta (una página vacía), respuesta mal formada (cortada por el límite de tokens: se detecta
y se reintenta) y fuera de alcance (por el filtro). Métricas: % de salidas válidas y % de campos correctos.
Con el modelo del proyecto (capa 1) y la variante base. Las llamadas son las mismas de la capa 1: no se pagan dos veces.
"""
from __future__ import annotations

import sys
from datetime import timedelta

import pandas as pd

from ..configuracion import CARPETA_SALIDAS, modelos as config_modelos
from ..contraste import contrastar
from ..extraccion import extraer_fuente
from ..fuentes.base import LecturaFuente
from ..fuentes.sinteticas import AdaptadorSintetico
from ..generadores import escenarios as esc
from ..modelo import crear, nombre_de
from ..resultados import fila, guardar, tabla
from ..validacion import validar
from . import nodo_c
from .modelos import correr_filtro

ETAPAS = ("respuesta_cruda", "esquema", "campos")


def modelo_proyecto() -> str:
    m = config_modelos()["modelo_proyecto"]
    if not m:
        raise RuntimeError("Primero hay que elegir el modelo del proyecto (capa 1, notebook 02).")
    return m


def filas_etapas(resultados: list[nodo_c.ResultadoCaso]) -> list[dict]:
    salida = []
    for rc in resultados:
        for f, m in rc.medidas.items():
            r = rc.extracciones[f]
            comunes = dict(variante=rc.variante, forma="llm_directo", intento=rc.repeticion, modo=r.modo,
                           modelo=rc.modelo, tokens_entrada=r.tokens_entrada, tokens_salida=r.tokens_salida,
                           costo_usd=r.costo_usd, latencia_s=r.latencia_s, pasos=1)
            cid = f"{rc.caso_id}-{f}"
            salida.append(fila("2", cid, "respuesta_cruda", rc.tipo_prueba, "hay respuesta",
                               f"{len(r.cruda or '')} caracteres", r.hay_respuesta, r.error or "sin respuesta", **comunes))
            salida.append(fila("2", cid, "esquema", rc.tipo_prueba, "cumple el esquema 8.2",
                               "cumple" if r.cumple_esquema else (r.error_esquema or r.error or "no cumple"),
                               r.cumple_esquema, r.error_esquema or r.error or "no cumple el esquema", **comunes))
            salida.append(fila("2", cid, "campos", rc.tipo_prueba, nodo_c._txt(rc.esperadas[f]), nodo_c._txt(r.extraccion),
                               m["correcta"], f"{m['campos_ok']} de 3 campos", **comunes))
    return salida


def prueba_pagina_vacia(modelo, nombre: str) -> dict:
    """Entrada incompleta: el modelo recibe una página vacía. Lo esperado: publicado = false y campos en null."""
    e = esc.escenario("P01")
    s = esc.sorteo_de(e)
    vacia = LecturaFuente(loteria=s.loteria, fuente="A", url=AdaptadorSintetico(s.loteria, "A").url, formato="html",
                          estado="ok", consultado_en=s.momento().isoformat(), fragmento="")
    r = extraer_fuente(modelo, nombre, s, vacia, permitir_vacio=True)
    esperado = {"publicado": False, "numero": None, "serie": None}
    pasa = r.extraccion is not None and all(r.extraccion[k] == v for k, v in esperado.items())
    return {"resultado": r, "fila": fila("2", "R-VACIA", "esquema", "robustez", "publicado=false y campos en null",
                                         nodo_c._txt(r.extraccion), pasa, r.error or r.error_esquema or "no devolvió false",
                                         forma="llm_directo", modo=r.modo, modelo=nombre,
                                         tokens_entrada=r.tokens_entrada, tokens_salida=r.tokens_salida,
                                         costo_usd=r.costo_usd, latencia_s=r.latencia_s, pasos=1)}


def prueba_respuesta_cortada(modelo_id: str, modo: str) -> dict:
    """Respuesta mal formada: max_tokens = 12. Se detecta el corte, se reintenta 2 veces, se descarta la extracción
    y el sorteo queda en revisión (nunca confirmado con una sola fuente)."""
    nombre = nombre_de(modelo_id)
    extra = {"max_tokens": 12} if modo != "grabado" else {}
    modelo = crear(modelo_id, modo, etapa="humo_corte", escenario="max_tokens_bajo", **extra)
    e = esc.escenario("P01")
    s = esc.sorteo_de(e)
    momento = s.momento() + timedelta(minutes=15)
    lect = {f: AdaptadorSintetico("cundinamarca", f).consultar(s, momento) for f in ("A", "B")}
    r = extraer_fuente(modelo, nombre, s, lect["A"])
    # la fuente B se da por bien extraída: así se ve qué hace D cuando A se descarta
    b = validar({"publicado": True, "numero": "4521", "serie": "087",
                 "fragmento_evidencia": "El número ganador del premio mayor es el 4521 con la serie 087."}, lect["B"], s)
    c = contrastar(s, lect, {"A": None, "B": b.registrada})
    pasa = r.cortes == 3 and r.extraccion is None and c.estado == "en_revision"
    return {"resultado": r, "contraste": c,
            "fila": fila("2", "R-CORTE", "respuesta_cruda", "robustez",
                         "corte detectado, 2 reintentos, extracción descartada y estado en_revision",
                         f"{r.llamadas} llamadas · {r.cortes} cortes ({r.motivo_parada}) · estado {c.estado}", pasa,
                         r.error or "no detectó el corte", forma="llm_directo", modo=r.modo, modelo=nombre,
                         tokens_entrada=r.tokens_entrada, tokens_salida=r.tokens_salida, costo_usd=r.costo_usd,
                         latencia_s=r.latencia_s, pasos=r.llamadas)}


def correr(modo: str = "grabado") -> dict:
    modelo_id = modelo_proyecto()
    nombre = nombre_de(modelo_id)
    modelo = crear(modelo_id, modo, etapa="nodo_c")
    resultados = nodo_c.correr(modelo, nombre)
    filas_ = filas_etapas(resultados)
    vacia = prueba_pagina_vacia(modelo, nombre)
    corte = prueba_respuesta_cortada(modelo_id, modo)
    f_filtro, r_filtro = correr_filtro(crear(modelo_id, modo, etapa="filtro"), nombre, capa="2")
    filas_ += [vacia["fila"], corte["fila"]] + f_filtro
    df = tabla(filas_)
    llamadas = [rc.extracciones[f] for rc in resultados for f in rc.medidas]
    metricas = {
        "modelo": nombre,
        "extracciones": len(llamadas),
        "% salidas válidas (cumplen el esquema)": round(100 * sum(r.cumple_esquema for r in llamadas) / len(llamadas), 1),
        "% campos correctos": nodo_c.resumen(resultados)["% campos correctos"],
        "robustez: página vacía": "pasa" if vacia["fila"]["resultado"] == "pasa" else "falla",
        "robustez: respuesta cortada": "pasa" if corte["fila"]["resultado"] == "pasa" else "falla",
        "robustez: fuera de alcance (filtro)": f"{sum(f['resultado'] == 'pasa' for f in f_filtro)} de {len(f_filtro)}",
    }
    return {"filas": df, "metricas": metricas, "resultados": resultados, "vacia": vacia, "corte": corte,
            "filtro": r_filtro, "modo": modo}


def resumen_etapas(df: pd.DataFrame) -> pd.DataFrame:
    sub = df[df.etapa.isin(ETAPAS)]
    g = sub.groupby(["etapa", "tipo_prueba"], sort=False)["resultado"]
    salida = g.agg(pasan=lambda s: int((s == "pasa").sum()), total="count").reset_index()
    orden = {e: i for i, e in enumerate(ETAPAS)}
    return salida.sort_values("etapa", key=lambda s: s.map(orden), kind="stable").reset_index(drop=True)


def exportar(r: dict) -> None:
    guardar(r["filas"], CARPETA_SALIDAS / "evaluacion" / "resultados_03_salida_estructurada.csv")


if __name__ == "__main__":
    r = correr(sys.argv[1] if len(sys.argv) > 1 else "grabado")
    exportar(r)
    print(resumen_etapas(r["filas"]).to_string(index=False))
    for k, v in r["metricas"].items():
        print(f"{k}: {v}")
