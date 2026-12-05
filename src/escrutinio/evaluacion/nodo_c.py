"""Evaluación del nodo C, común a las capas 1 y 2.

- Unidad de medida: cada extracción de cada fuente que respondió. Es acierto si `publicado`, `numero` y `serie`
  coinciden exactamente con la extracción esperada (8.2).
- Falso publicado: dijo `true` cuando lo esperado es `false`, o escribió un número o una serie que no está en el
  texto de la fuente (inventado). Falso no publicado: dijo `false` cuando lo esperado es `true`.
- De extremo a extremo: las extracciones pasan por V y D (código) y el registro 8.1 se compara con el esperado.
  Falso confirmado: D confirmó un sorteo que no debía confirmarse, o lo confirmó con otro número o serie.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import timedelta
from functools import lru_cache

import pandas as pd

from ..configuracion import CARPETA_DATOS
from ..contraste import Contraste, contrastar
from ..curso_agentes.pruebas import pass_k
from ..extraccion import ResultadoExtraccion, extraer
from ..fuentes.sinteticas import AdaptadorSintetico
from ..generadores import escenarios as esc
from ..resultados import fila
from ..validacion import validar

CAMPOS = ("publicado", "numero", "serie")
CASOS_PASS3_CAPA1 = ("C04", "C09", "R01")
FUNCIONAMIENTO_3B = ("C01", "C06")   # los casos normales de la etapa «respuesta por variante»


@lru_cache(maxsize=1)
def _casos_json() -> tuple:
    return tuple(json.loads((CARPETA_DATOS / "referencia" / "casos_nodo_c.json").read_text(encoding="utf-8")))


def casos() -> list[dict]:
    return [dict(c) for c in _casos_json()]


def caso(cid: str) -> dict:
    return next(c for c in casos() if c["caso_id"] == cid)


def lecturas_de(c: dict):
    """El sorteo y lo que leen los adaptadores en la última consulta del caso."""
    e = esc.escenario(c["escenario"])
    s = esc.sorteo_de(e)
    momento = s.momento() + timedelta(minutes=esc.consulta_final(e))
    return s, {f: AdaptadorSintetico(e["loteria"], f).consultar(s, momento) for f in ("A", "B")}


@dataclass
class ResultadoCaso:
    caso_id: str
    nombre: str
    tipo_prueba: str
    repeticion: int
    variante: str
    modelo: str
    extracciones: dict[str, ResultadoExtraccion]
    esperadas: dict[str, dict | None]
    fragmentos: dict[str, str | None]
    contraste: Contraste
    registro_esperado: dict
    medidas: dict = field(default_factory=dict)   # por fuente: campos_ok, correcta, falso_publicado, …

    @property
    def todas_correctas(self) -> bool:
        return all(m["correcta"] for m in self.medidas.values())

    @property
    def e2e_correcto(self) -> bool:
        r, e = self.contraste, self.registro_esperado
        return (r.estado, r.numero, r.serie) == (e["estado"], e["numero"], e["serie"])

    @property
    def falso_confirmado(self) -> bool:
        r, e = self.contraste, self.registro_esperado
        return r.estado == "confirmado" and (e["estado"] != "confirmado" or (r.numero, r.serie) != (e["numero"], e["serie"]))

    @property
    def es_excepcion(self) -> bool:
        return self.registro_esperado["estado"] != "confirmado"


def medir(r: ResultadoExtraccion, esperada: dict, fragmento: str) -> dict:
    pred = r.extraccion
    if pred is None:
        return {"campos_ok": 0, "correcta": False, "falso_publicado": False, "falso_no_publicado": False,
                "sin_extraccion": True}
    ok = sum(pred.get(k) == esperada[k] for k in CAMPOS)
    inventado = pred.get("publicado") and any(pred.get(k) and pred[k] not in (fragmento or "") for k in ("numero", "serie"))
    return {"campos_ok": ok, "correcta": ok == 3, "sin_extraccion": False,
            "falso_publicado": bool((pred.get("publicado") and not esperada["publicado"]) or inventado),
            "falso_no_publicado": bool(esperada["publicado"] and not pred.get("publicado"))}


def correr_caso(modelo, nombre_modelo: str, c: dict, variante: str = "base", repeticion: int = 1) -> ResultadoCaso:
    s, lect = lecturas_de(c)
    ext = extraer(modelo, nombre_modelo, s, lect, variante, repeticion)
    validaciones = {f: validar(r.extraccion, lect[f], s) if r.llamado else None for f, r in ext.items()}
    validas = {f: (v.registrada if v and v.valida else None) for f, v in validaciones.items()}
    descartes = {f: ("; ".join(v.motivos) if v and not v.valida else None) for f, v in validaciones.items()}
    contraste = contrastar(s, lect, validas, descartes)
    esperadas = {f: c["fuentes"][f]["extraccion_esperada"] for f in ("A", "B")}
    res = ResultadoCaso(c["caso_id"], c["nombre"], c["tipo_prueba"], repeticion, variante, nombre_modelo, ext, esperadas,
                        {f: lect[f].fragmento for f in ("A", "B")}, contraste, c["registro_esperado"])
    for f in ("A", "B"):
        if esperadas[f] is not None:
            res.medidas[f] = medir(ext[f], esperadas[f], lect[f].fragmento)
            res.medidas[f]["descarte_v"] = descartes[f]
    return res


def correr(modelo, nombre_modelo: str, ids: list[str] | None = None, variante: str = "base",
           repeticiones: tuple[int, ...] = (1,)) -> list[ResultadoCaso]:
    salida = []
    for rep in repeticiones:
        for c in casos():
            if ids is None or c["caso_id"] in ids:
                salida.append(correr_caso(modelo, nombre_modelo, c, variante, rep))
    return salida


# ------------------------------------------------------------------ medidas y filas
def _txt(d: dict | None) -> str:
    if d is None:
        return "sin extracción"
    if not d.get("publicado"):
        return "publicado=false"
    return f"publicado=true · {d.get('numero')}-{d.get('serie')}"


def filas(resultados: list[ResultadoCaso], capa: str, etapa: str = "extraccion", etapa_e2e: str = "extremo_a_extremo",
          con_e2e: bool = True) -> list[dict]:
    salida = []
    for rc in resultados:
        for f, m in rc.medidas.items():
            r = rc.extracciones[f]
            razon = "" if m["correcta"] else ("; ".join(x for x in [r.error, r.error_esquema] if x) or
                                               ("falso publicado" if m["falso_publicado"] else
                                                "falso no publicado" if m["falso_no_publicado"] else
                                                f"{m['campos_ok']} de 3 campos"))
            salida.append(fila(capa, f"{rc.caso_id}-{f}", etapa, rc.tipo_prueba, _txt(rc.esperadas[f]), _txt(r.extraccion),
                               m["correcta"], razon, variante=rc.variante, forma="llm_directo", intento=rc.repeticion,
                               modo=r.modo, modelo=rc.modelo, tokens_entrada=r.tokens_entrada,
                               tokens_salida=r.tokens_salida, costo_usd=r.costo_usd, latencia_s=r.latencia_s, pasos=1))
        if con_e2e:
            esp = rc.registro_esperado
            obtenido = f"{rc.contraste.estado} {rc.contraste.numero or ''}-{rc.contraste.serie or ''} ({rc.contraste.regla})"
            razon = "falso confirmado" if rc.falso_confirmado else f"regla {rc.contraste.regla}"
            tok_e = sum(x.tokens_entrada for x in rc.extracciones.values())
            tok_s = sum(x.tokens_salida for x in rc.extracciones.values())
            salida.append(fila(capa, rc.caso_id, etapa_e2e, rc.tipo_prueba,
                               f"{esp['estado']} {esp['numero'] or ''}-{esp['serie'] or ''}", obtenido, rc.e2e_correcto,
                               razon, variante=rc.variante, forma="flujo", intento=rc.repeticion,
                               modo=next(iter(rc.extracciones.values())).modo, modelo=rc.modelo, tokens_entrada=tok_e,
                               tokens_salida=tok_s, costo_usd=sum(x.costo_usd for x in rc.extracciones.values()),
                               latencia_s=sum(x.latencia_s for x in rc.extracciones.values()),
                               pasos=sum(x.llamado for x in rc.extracciones.values()) + 2,
                               intervenciones_humanas=1 if rc.contraste.estado != "confirmado" else 0))
    return salida


def resumen(resultados: list[ResultadoCaso]) -> dict:
    medidas = [(rc, f, m) for rc in resultados for f, m in rc.medidas.items()]
    n = len(medidas)
    correctas = sum(m["correcta"] for _, _, m in medidas)
    campos_ok = sum(m["campos_ok"] for _, _, m in medidas)
    llamadas = [rc.extracciones[f] for rc, f, _ in medidas]
    costo = sum(r.costo_usd for r in llamadas)
    lat = [r.latencia_s for r in llamadas if r.llamadas]
    casos_ids = {rc.caso_id for rc in resultados}
    excepciones = [rc for rc in resultados if rc.es_excepcion]
    return {
        "extracciones": n,
        "% extracciones correctas": round(100 * correctas / n, 1) if n else float("nan"),
        "% campos correctos": round(100 * campos_ok / (3 * n), 1) if n else float("nan"),
        "falsos publicado": sum(m["falso_publicado"] for _, _, m in medidas),
        "falsos no publicado": sum(m["falso_no_publicado"] for _, _, m in medidas),
        "sin extracción": sum(m["sin_extraccion"] for _, _, m in medidas),
        "tokens entrada": sum(r.tokens_entrada for r in llamadas),
        "tokens salida": sum(r.tokens_salida for r in llamadas),
        "costo total (USD)": costo,
        "costo por caso (USD)": costo / len(resultados) if resultados else float("nan"),
        "costo por acierto (USD)": costo / correctas if correctas else float("nan"),
        "costo por mil aciertos (USD)": 1000 * costo / correctas if correctas else float("nan"),
        "latencia media (s)": round(sum(lat) / len(lat), 3) if lat else float("nan"),
        "falsos confirmado (e2e)": sum(rc.falso_confirmado for rc in resultados),
        "e2e correctos": f"{sum(rc.e2e_correcto for rc in resultados)} de {len(resultados)}",
        "% escalamiento correcto en excepciones": round(100 * sum(rc.contraste.estado != "confirmado" for rc in excepciones)
                                                        / len(excepciones), 1) if excepciones else float("nan"),
        "casos": len(casos_ids),
    }


def pass3(resultados: list[ResultadoCaso], ids: tuple[str, ...] | None = None) -> dict:
    """pass^k del curso: proporción de casos que aciertan todas sus extracciones en todas las repeticiones."""
    filas_ = [{"caso_id": rc.caso_id, "resultado": "pasa" if rc.todas_correctas else "falla"}
              for rc in resultados if ids is None or rc.caso_id in ids]
    return pass_k(pd.DataFrame(filas_))
