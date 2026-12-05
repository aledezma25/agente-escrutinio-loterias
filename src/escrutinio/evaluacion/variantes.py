"""Capa 2, notebook 04: las tres variantes de prompt del nodo C con las etapas del laboratorio 3B (sección 11.2).

    python -m escrutinio.evaluacion.variantes grabar [--fijar]    # en vivo, graba (lo ya grabado no se paga otra vez)
    python -m escrutinio.evaluacion.variantes grabado [--fijar]   # reproduce, sin clave

| Etapa                   | Funcionamiento                                      | Robustez                                 |
| construccion_prompt     | La plantilla arma los mensajes sin llamar al modelo | Un ejemplo de extracción incompleto      |
| respuesta_variante      | Las tres variantes resuelven los casos 1 y 6        | Casos 2, 3, 4, 7 a 10, R01 y R02         |
| consistencia            | Cada caso del nodo C se repite k = 3 por variante   | La variación entre corridas              |

Con el modelo del proyecto (capa 1). Las métricas por variante (las de 11.1 más el costo por mil aciertos) se
calculan sobre las 3 repeticiones de los 13 casos: es lo más estricto para el filtro mínimo.

Criterio de elección, fijado antes de correr:
1. Filtro mínimo: 0 falsos publicado, 0 falsos `confirmado` de extremo a extremo, 100 % de escalamiento correcto en
   las excepciones y pass^3 = 1,00.
2. Primer desempate: el mayor % de campos correctos.
3. Segundo desempate: el menor costo por mil aciertos.
4. Si ninguna variante pasa el filtro mínimo: se detiene y lo reporta. No elige en silencio.
"""
from __future__ import annotations

import copy
import re
import sys

import pandas as pd

from ..configuracion import CARPETA_CONFIG, CARPETA_SALIDAS, precios
from ..generadores import escenarios as esc
from ..modelo import crear, nombre_de
from ..prompts import EJEMPLOS, VARIANTES, VERSION_PROMPTS, mensajes, revisar_ejemplos
from ..resultados import a_markdown, fila, guardar, tabla
from . import nodo_c
from .etapas_3a import modelo_proyecto

K = 3
ETAPA_GRABACION = "nodo_c"   # las mismas grabaciones de la capa 1: la variante base no se paga dos veces


# ------------------------------------------------------------------ etapa 1: construcción del prompt
def ejemplo_incompleto() -> list[dict]:
    """Los ejemplos de la variante `ejemplos_registro` con un defecto: al primero le falta `publicado`."""
    ejemplos = copy.deepcopy(EJEMPLOS)
    del ejemplos[0]["salida"]["publicado"]
    return ejemplos


def prueba_construccion() -> list[dict]:
    c = nodo_c.caso("C01")
    s, lect = nodo_c.lecturas_de(c)
    filas_ = []
    for v in VARIANTES:
        try:
            m = mensajes(v, s.loteria, s.fecha_sorteo, "A", lect["A"].fragmento)
            tipos = [type(x).__name__ for x in m]
            ok = tipos == ["SystemMessage", "HumanMessage"] and "<texto_fuente>" in m[1].content and \
                lect["A"].fragmento in m[1].content and "{" not in m[1].content.replace(lect["A"].fragmento, "")
            obtenido = f"{len(m)} mensajes ({', '.join(tipos)}), {len(m[0].content)} caracteres de sistema"
            razon = "" if ok else "faltan piezas en los mensajes"
        except Exception as e:  # noqa: BLE001
            ok, obtenido, razon = False, f"{type(e).__name__}", str(e)[:200]
        filas_.append(fila("2", f"P-{v}", "construccion_prompt", "funcionamiento",
                           "sistema + humano con el fragmento, sin llamar al modelo", obtenido, ok, razon, variante=v,
                           forma="plantilla", pasos=0))
    problemas = revisar_ejemplos(ejemplo_incompleto())
    try:
        mensajes("ejemplos_registro", s.loteria, s.fecha_sorteo, "A", lect["A"].fragmento,
                 ejemplos=ejemplo_incompleto())
        detenido, detalle = False, "la plantilla armó el prompt con un ejemplo incompleto"
    except ValueError as e:
        detenido, detalle = True, str(e)
    filas_.append(fila("2", "P-ejemplo-incompleto", "construccion_prompt", "robustez",
                       "la plantilla detecta el ejemplo incompleto antes de llamar al modelo",
                       detalle[:200], detenido and bool(problemas), "" if detenido else detalle,
                       variante="ejemplos_registro", forma="plantilla", pasos=0))
    return filas_


# ------------------------------------------------------------------ etapas 2 y 3: respuesta y consistencia
def tipo_3b(caso_id: str) -> str:
    return "funcionamiento" if caso_id in nodo_c.FUNCIONAMIENTO_3B else "robustez"


def correr_variante(modelo, nombre: str, variante: str) -> list[nodo_c.ResultadoCaso]:
    resultados = nodo_c.correr(modelo, nombre, variante=variante, repeticiones=tuple(range(1, K + 1)))
    for rc in resultados:
        rc.tipo_prueba = tipo_3b(rc.caso_id)
    return resultados


def metricas(resultados: list[nodo_c.ResultadoCaso]) -> dict:
    r = nodo_c.resumen(resultados)
    r["pass^3"] = round(nodo_c.pass3(resultados)["pass^k"], 2)
    r["casos normales (1 y 6) en la repetición 1"] = (
        f"{sum(rc.todas_correctas for rc in resultados if rc.repeticion == 1 and rc.caso_id in nodo_c.FUNCIONAMIENTO_3B)}"
        f" de {len(nodo_c.FUNCIONAMIENTO_3B)}")
    variacion = {}
    for rc in resultados:
        variacion.setdefault(rc.caso_id, set()).add(tuple(nodo_c._txt(rc.extracciones[f].extraccion)
                                                         for f in sorted(rc.medidas)))
    r["casos con variación entre corridas"] = sorted(c for c, v in variacion.items() if len(v) > 1)
    return r


def elegir(resumenes: dict[str, dict]) -> dict:
    pasos, pasan = [], []
    for v, r in resumenes.items():
        ok = (r["falsos publicado"] == 0 and r["falsos confirmado (e2e)"] == 0
              and r["% escalamiento correcto en excepciones"] == 100.0 and r["pass^3"] == 1.0)
        if ok:
            pasan.append(v)
        pasos.append(f"{v}: {r['falsos publicado']} falsos publicado, {r['falsos confirmado (e2e)']} falsos confirmado, "
                     f"{r['% escalamiento correcto en excepciones']} % de escalamiento, pass^3 = {r['pass^3']:.2f} "
                     f"→ {'pasa' if ok else 'no pasa'} el filtro mínimo.")
    if not pasan:
        return {"ganador": None, "pasos": pasos + ["Ninguna variante pasa el filtro mínimo: se detiene y se reporta."]}
    if len(pasan) == 1:
        return {"ganador": pasan[0], "pasos": pasos + [f"Solo {pasan[0]} pasa el filtro mínimo."]}
    for clave, mayor, texto in [("% campos correctos", True, "el mayor % de campos correctos"),
                                ("costo por mil aciertos (USD)", False, "el menor costo por mil aciertos")]:
        valores = {v: resumenes[v][clave] for v in pasan}
        mejor = max(valores.values()) if mayor else min(valores.values())
        pasos.append(f"Desempate por {texto}: " + ", ".join(f"{v} = {valores[v]:.6g}" for v in pasan) + ".")
        pasan = [v for v in pasan if valores[v] == mejor]
        if len(pasan) == 1:
            return {"ganador": pasan[0], "pasos": pasos + [f"Gana {pasan[0]}."]}
    return {"ganador": None, "pasos": pasos + ["Empate en todos los criterios: se reporta al grupo."]}


def correr(modo: str = "grabado") -> dict:
    modelo_id = modelo_proyecto()
    nombre = nombre_de(modelo_id)
    modelo = crear(modelo_id, modo, etapa=ETAPA_GRABACION)
    filas_ = prueba_construccion()
    resumenes, detalle = {}, {}
    for v in VARIANTES:
        res = correr_variante(modelo, nombre, v)
        primera = [rc for rc in res if rc.repeticion == 1]
        repetidas = [rc for rc in res if rc.repeticion > 1]
        filas_ += nodo_c.filas(primera, "2", etapa="respuesta_variante", etapa_e2e="extremo_a_extremo")
        filas_ += nodo_c.filas(repetidas, "2", etapa="consistencia", etapa_e2e="extremo_a_extremo")
        resumenes[v] = metricas(res)
        detalle[v] = res
    return {"filas": tabla(filas_), "resumenes": resumenes, "eleccion": elegir(resumenes), "detalle": detalle,
            "modo": modo, "modelo": nombre}


# ------------------------------------------------------------------ tabla 11.2 y exportación
def tabla_variantes(resumenes: dict) -> pd.DataFrame:
    filas_ = []
    for v, r in resumenes.items():
        filas_.append({
            "Variante": v,
            "% de campos correctos": r["% campos correctos"],
            "Falsos publicado": r["falsos publicado"],
            "Tokens (ent / sal)": f"{r['tokens entrada']} / {r['tokens salida']}",
            "Costo / mil aciertos (USD)": round(r["costo por mil aciertos (USD)"], 6),
            "Latencia media (s)": r["latencia media (s)"],
            "pass^3": f"{r['pass^3']:.2f}",
            'Falsos "confirmado" (extremo a extremo)': r["falsos confirmado (e2e)"],
        })
    return pd.DataFrame(filas_)


def fijar_variante_proyecto(variante: str | None) -> None:
    if variante is None:
        return
    ruta = CARPETA_CONFIG / "modelos.yaml"
    texto = ruta.read_text(encoding="utf-8")
    texto = re.sub(r"^variante_proyecto:[^#\n]*", f"variante_proyecto: {variante}   ", texto, flags=re.MULTILINE)
    ruta.write_text(texto, encoding="utf-8")


def exportar(r: dict) -> dict:
    carpeta = CARPETA_SALIDAS / "evaluacion"
    carpeta.mkdir(parents=True, exist_ok=True)
    t = tabla_variantes(r["resumenes"])
    t.to_csv(carpeta / "variantes.csv", index=False, encoding="utf-8")
    guardar(r["filas"], carpeta / "resultados_04_variantes.csv")
    otros = pd.DataFrame({v: {k: x[k] for k in ("% extracciones correctas", "falsos no publicado", "sin extracción",
                                                 "% escalamiento correcto en excepciones", "e2e correctos",
                                                 "casos normales (1 y 6) en la repetición 1",
                                                 "casos con variación entre corridas")}
                          for v, x in r["resumenes"].items()}).T.rename_axis("variante").reset_index()
    otros["casos con variación entre corridas"] = otros["casos con variación entre corridas"].map(
        lambda c: ", ".join(c) or "ninguno")
    n = r["resumenes"][VARIANTES[0]]["extracciones"]
    md = ["# Capa 2 · Variantes de prompt del nodo C", "",
          f"Modo: {r['modo']}. Modelo: {r['modelo']} (elegido en la capa 1). Prompts: {VERSION_PROMPTS}. "
          f"Cada variante corre los 13 casos del nodo C {K} veces ({n} extracciones). "
          f"Precios del {precios()['fecha']}.", "",
          a_markdown(t), "", "## Otras medidas", "", a_markdown(otros), "",
          "## Elección (criterio fijado antes de correr)", ""] + [f"- {p}" for p in r["eleccion"]["pasos"]] + [
          "", f"**Variante del proyecto: {r['eleccion']['ganador'] or 'ninguna (se reporta al grupo)'}**", "",
          "Sin cadena de pensamiento escrita: el razonamiento del modelo queda apagado (reasoning_effort = none).", ""]
    (carpeta / "variantes.md").write_text("\n".join(md), encoding="utf-8")
    return {"csv": carpeta / "variantes.csv", "md": carpeta / "variantes.md"}


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabado"
    r = correr(modo)
    exportar(r)
    pd.set_option("display.width", 250)
    print(tabla_variantes(r["resumenes"]).to_string(index=False))
    print("\n".join(r["eleccion"]["pasos"]))
    for v, x in r["resumenes"].items():
        print(v, "variación:", x["casos con variación entre corridas"])
    if "--fijar" in sys.argv:
        fijar_variante_proyecto(r["eleccion"]["ganador"])
        print("variante_proyecto ←", r["eleccion"]["ganador"])
