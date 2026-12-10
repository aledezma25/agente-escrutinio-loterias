"""Los 20 sorteos de punta a punta (P01–P20), cada uno k = 3 veces (sección 15), con la aprobación del auditor simulada.

    python -m escrutinio.evaluacion.sorteos grabar     # hito H1: graba las corridas finales
    python -m escrutinio.evaluacion.sorteos grabado

Las métricas y los criterios globales (11.4) se calculan en F9 sobre estas corridas.
"""
from __future__ import annotations

import json
import sys

from .. import flujo as fl
from ..configuracion import CARPETA_DATOS

K = 3


def referencia() -> list[dict]:
    datos = json.loads((CARPETA_DATOS / "referencia" / "sorteos.json").read_text(encoding="utf-8"))
    return [s for s in datos["sorteos"] if s["grupo"] == "punta_a_punta"]


def correr_sorteos(modo: str = "grabado", k: int = K) -> dict:
    """{(id, intento): {"sorteo": ..., "corrida": Corrida, "dep": Dependencias}}"""
    corridas = {}
    for s in referencia():
        for n in range(1, k + 1):
            dep = fl.dependencias(modo, intento=n)
            c = fl.correr(fl.construir(dep), {"loteria": s["loteria"], "fecha": s["fecha_sorteo"]},
                          fl.decisiones_simuladas(), s["id"], f"final-{n}")
            corridas[(s["id"], n)] = {"sorteo": s, "corrida": c, "dep": dep}
    return corridas


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabado"
    cs = correr_sorteos(modo)
    errores = {k: x["corrida"].error for k, x in cs.items() if x["corrida"].error}
    agentes = {k: x["corrida"].estado["agente"]["error"] for k, x in cs.items()
               if (x["corrida"].estado.get("agente") or {}).get("error")}
    costo = sum(x["corrida"].costo_usd for x in cs.values())
    print(f"{len(cs)} corridas · errores del flujo: {errores or 'ninguno'} · errores del agente: {agentes or 'ninguno'}"
          f" · costo US$ {costo:.4f}")
    for (sid, n), x in cs.items():
        if n == 1:
            c = x["corrida"]
            print(sid, x["sorteo"]["categoria"], "→", (c.estado.get("contraste") or {}).get("estado"), c.estado.get("fin"))
