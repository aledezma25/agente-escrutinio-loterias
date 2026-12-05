"""Llamada de humo por proveedor (F4): ¿el esquema 8.2 pasa la salida estructurada de OpenAI y de Gemini?

    python -m escrutinio.evaluacion.humo grabar     # en vivo, guarda las respuestas en grabaciones/humo__<modelo>.json
    python -m escrutinio.evaluacion.humo grabado    # reproduce lo grabado, sin clave

También prueba el corte por límite de tokens en los dos proveedores (escenario «max_tokens_bajo», max_tokens = 12):
OpenAI lanza LengthFinishReasonError y Gemini termina con MAX_TOKENS; los dos se detectan, se reintentan 2 veces y
la extracción se descarta.

Tres casos por modelo: C01 (normal), C04 (PDF con secos) y C03 (sin publicación). Reporta si hubo respuesta, si
cumplió el esquema, si los campos coinciden, los cortes por límite de tokens y los tokens de razonamiento.
"""
from __future__ import annotations

import json
import sys
from datetime import timedelta

import pandas as pd

from ..configuracion import CARPETA_DATOS, modelos
from ..extraccion import extraer_fuente
from ..fuentes.sinteticas import AdaptadorSintetico
from ..generadores import escenarios as esc
from ..modelo import crear, nombre_de

CASOS_HUMO = [("C01", "A"), ("C04", "A"), ("C03", "B")]


def correr(modo: str = "grabado") -> pd.DataFrame:
    casos = {c["caso_id"]: c for c in json.loads((CARPETA_DATOS / "referencia" / "casos_nodo_c.json").read_text("utf-8"))}
    filas = []
    for modelo_id in modelos()["candidatos"]:
        modelo = crear(modelo_id, modo, etapa="humo")
        for cid, fuente in CASOS_HUMO:
            c = casos[cid]
            e = esc.escenario(c["escenario"])
            s = esc.sorteo_de(e)
            lect = AdaptadorSintetico(e["loteria"], fuente).consultar(s, s.momento() + timedelta(minutes=esc.consulta_final(e)))
            r = extraer_fuente(modelo, nombre_de(modelo_id), s, lect)
            esp = c["fuentes"][fuente]["extraccion_esperada"]
            campos = r.extraccion is not None and all(r.extraccion[k] == esp[k] for k in ("publicado", "numero", "serie"))
            filas.append({"modelo": nombre_de(modelo_id), "caso": f"{cid}-{fuente}", "respuesta": r.hay_respuesta,
                          "esquema": r.cumple_esquema, "campos": campos, "cortes": r.cortes,
                          "motivo_parada": r.motivo_parada, "tokens_entrada": r.tokens_entrada,
                          "tokens_salida": r.tokens_salida, "tokens_razonamiento": r.tokens_razonamiento,
                          "costo_usd": round(r.costo_usd, 6), "latencia_s": r.latencia_s,
                          "error": r.error or r.error_esquema, "extraccion": r.extraccion})
    return pd.DataFrame(filas)


def corte(modo: str = "grabado") -> pd.DataFrame:
    """C01-A con max_tokens = 12: la respuesta se corta en los 3 intentos y la extracción se descarta."""
    e = esc.escenario("P01")
    s = esc.sorteo_de(e)
    lect = AdaptadorSintetico("cundinamarca", "A").consultar(s, s.momento() + timedelta(minutes=15))
    filas = []
    for modelo_id in modelos()["candidatos"]:
        extra = {"max_tokens": 12} if modo != "grabado" else {}
        m = crear(modelo_id, modo, etapa="humo_corte", escenario="max_tokens_bajo", **extra)
        r = extraer_fuente(m, nombre_de(modelo_id), s, lect)
        filas.append({"modelo": nombre_de(modelo_id), "llamadas": r.llamadas, "cortes": r.cortes,
                      "motivo_parada": r.motivo_parada, "extraccion": r.extraccion, "error": r.error,
                      "tokens_entrada": r.tokens_entrada, "tokens_salida": r.tokens_salida,
                      "costo_usd": round(r.costo_usd, 6)})
    return pd.DataFrame(filas)


if __name__ == "__main__":
    pd.set_option("display.width", 250, "display.max_colwidth", 80)
    df = correr(sys.argv[1] if len(sys.argv) > 1 else "grabado")
    print(df.drop(columns=["extraccion"]).to_string(index=False))
    for _, f in df.iterrows():
        print(f["modelo"], f["caso"], "→", f["extraccion"])
    print(corte(sys.argv[1] if len(sys.argv) > 1 else "grabado").to_string(index=False))
