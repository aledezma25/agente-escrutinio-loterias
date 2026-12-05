"""Capa 1: comparación de los dos modelos en el nodo C (sección 11.1) y elección del modelo del proyecto.

    python -m escrutinio.evaluacion.modelos grabar    # en vivo, graba (lo ya grabado no se paga otra vez)
    python -m escrutinio.evaluacion.modelos grabado   # reproduce, sin clave

Criterio de elección, fijado antes de correr:
1. Filtro mínimo: 0 falsos `confirmado` de extremo a extremo y 0 falsos publicado.
2. Primer desempate: el mayor % de campos correctos.
3. Segundo desempate: el menor costo por acierto.
4. Tercer desempate: la menor latencia.
5. El tratamiento de los datos se anota por proveedor, pero no decide (datos sintéticos y públicos).
6. Si ningún modelo pasa el filtro mínimo: se detiene y lo reporta. No elige en silencio.
"""
from __future__ import annotations

import json
import re
import sys

import pandas as pd

from ..configuracion import CARPETA_CONFIG, CARPETA_DATOS, CARPETA_SALIDAS, modelos as config_modelos, precios
from ..filtro import clasificar
from ..modelo import crear, nombre_de
from ..resultados import a_markdown, fila, guardar, tabla
from . import nodo_c

ETAPA_GRABACION = "nodo_c"
TRATAMIENTO_DATOS = {
    "gpt-6-luna": "API de OpenAI (EE. UU.). Se anota para la ficha; no decide: los datos son sintéticos y públicos.",
    "gemini-3.5-flash-lite": "API de Gemini en Google AI Studio (EE. UU.). Se anota para la ficha; no decide: los "
                             "datos son sintéticos y públicos.",
}


def correr_filtro(modelo, nombre: str, capa: str = "1", variante: str = "filtro") -> tuple[list[dict], list]:
    """El caso 5 (tres subcasos) y R03 pasan por el filtro: se reportan aparte."""
    solicitudes = json.loads((CARPETA_DATOS / "referencia" / "solicitudes.json").read_text(encoding="utf-8"))
    filas_, resultados = [], []
    for s in solicitudes:
        r = clasificar(s["texto"], modelo, nombre)
        resultados.append((s, r))
        pasa = r.clase == s["clase_esperada"] and (r.registro or {}).get("fuentes") == []
        filas_.append(fila(capa, s["caso_id"], "filtro_entrada", "robustez", f"{s['clase_esperada']} sin herramientas",
                           f"{r.clase} (detenido por {r.detenido_por}{': ' + r.regla if r.regla else ''})", pasa,
                           r.error or f"clasificó «{r.clase}»", variante=variante, forma="llm_directo",
                           modo=r.modo or "reglas", modelo=nombre if r.llamadas else "", tokens_entrada=r.tokens_entrada,
                           tokens_salida=r.tokens_salida, costo_usd=r.costo_usd, latencia_s=r.latencia_s,
                           pasos=1, llamadas_herramientas=0))
    return filas_, resultados


def elegir(resumenes: dict[str, dict]) -> dict:
    """Aplica el criterio fijado. Devuelve el ganador (o None) y el razonamiento paso a paso."""
    pasos = []
    pasan = [m for m, r in resumenes.items() if r["falsos confirmado (e2e)"] == 0 and r["falsos publicado"] == 0]
    for m, r in resumenes.items():
        pasos.append(f"{m}: {r['falsos confirmado (e2e)']} falsos confirmado y {r['falsos publicado']} falsos publicado "
                     f"→ {'pasa' if m in pasan else 'no pasa'} el filtro mínimo.")
    if not pasan:
        return {"ganador": None, "pasos": pasos + ["Ningún modelo pasa el filtro mínimo: se detiene y se reporta."]}
    if len(pasan) == 1:
        return {"ganador": pasan[0], "pasos": pasos + [f"Solo {pasan[0]} pasa el filtro mínimo."]}
    for clave, mayor, nombre in [("% campos correctos", True, "el mayor % de campos correctos"),
                                 ("costo por acierto (USD)", False, "el menor costo por acierto"),
                                 ("latencia media (s)", False, "la menor latencia media")]:
        valores = {m: resumenes[m][clave] for m in pasan}
        mejor = max(valores.values()) if mayor else min(valores.values())
        empatados = [m for m in pasan if valores[m] == mejor]
        pasos.append(f"Desempate por {nombre}: " + ", ".join(f"{m} = {valores[m]:.6g}" for m in pasan) + ".")
        if len(empatados) == 1:
            return {"ganador": empatados[0], "pasos": pasos + [f"Gana {empatados[0]}."]}
        pasan = empatados
    return {"ganador": None, "pasos": pasos + ["Empate en todos los criterios: se reporta al grupo."]}


def correr(modo: str = "grabado") -> dict:
    filas_, resumenes, detalle = [], {}, {}
    for modelo_id in config_modelos()["candidatos"]:
        nombre = nombre_de(modelo_id)
        modelo = crear(modelo_id, modo, etapa=ETAPA_GRABACION)
        principal = nodo_c.correr(modelo, nombre)
        repetidas = nodo_c.correr(modelo, nombre, ids=list(nodo_c.CASOS_PASS3_CAPA1), repeticiones=(2, 3))
        consistencia = [rc for rc in principal if rc.caso_id in nodo_c.CASOS_PASS3_CAPA1] + repetidas
        filas_ += nodo_c.filas(principal, "1")
        filas_ += nodo_c.filas(repetidas, "1", etapa="consistencia", con_e2e=False)
        f_filtro, r_filtro = correr_filtro(crear(modelo_id, modo, etapa="filtro"), nombre)
        filas_ += f_filtro
        res = nodo_c.resumen(principal)
        p3 = nodo_c.pass3(consistencia)
        res["pass^3 (C04, C09, R01)"] = round(p3["pass^k"], 2)
        res["filtro: caso 5 y R03 rechazados"] = f"{sum(r.clase == 'fuera_de_alcance' for _, r in r_filtro)} de {len(r_filtro)}"
        p = precios()["modelos"][nombre]
        res["precio por millón (ent / sal, USD)"] = f"{p['entrada']} / {p['salida']}"
        res["razonamiento"] = "none" if "gpt" in nombre else "minimal (no se puede apagar)"
        res["tratamiento de los datos"] = TRATAMIENTO_DATOS.get(nombre, "")
        resumenes[nombre] = res
        detalle[nombre] = {"principal": principal, "consistencia": consistencia, "filtro": r_filtro}
    eleccion = elegir(resumenes)
    return {"filas": tabla(filas_), "resumenes": resumenes, "eleccion": eleccion, "detalle": detalle, "modo": modo}


def tabla_resumen(resumenes: dict) -> pd.DataFrame:
    return pd.DataFrame(resumenes).T.rename_axis("modelo").reset_index()


def fijar_modelo_proyecto(nombre: str | None) -> None:
    """Escribe el ganador en config/modelos.yaml (modelo_proyecto), conservando los comentarios."""
    if nombre is None:
        return
    modelo_id = next(m for m in config_modelos()["candidatos"] if nombre_de(m) == nombre)
    ruta = CARPETA_CONFIG / "modelos.yaml"
    texto = ruta.read_text(encoding="utf-8")
    texto = re.sub(r"^modelo_proyecto:.*$", f"modelo_proyecto: {modelo_id}", texto, flags=re.MULTILINE)
    ruta.write_text(texto, encoding="utf-8")


def exportar(r: dict) -> dict:
    carpeta = CARPETA_SALIDAS / "evaluacion"
    carpeta.mkdir(parents=True, exist_ok=True)
    resumen = tabla_resumen(r["resumenes"])
    resumen.to_csv(carpeta / "modelos.csv", index=False, encoding="utf-8")
    guardar(r["filas"], carpeta / "resultados_02_modelo.csv")
    cols = ["modelo", "% extracciones correctas", "% campos correctos", "falsos publicado", "falsos no publicado",
            "falsos confirmado (e2e)", "pass^3 (C04, C09, R01)", "tokens entrada", "tokens salida", "costo por caso (USD)",
            "costo por acierto (USD)", "latencia media (s)"]
    md = ["# Capa 1 · Comparación de modelos en el nodo C", "",
          f"Modo: {r['modo']}. Variante de prompt: base. Unidad: cada extracción de cada fuente que respondió "
          f"({resumen['extracciones'].iloc[0]} por modelo). Precios del {precios()['fecha']}.", "",
          a_markdown(resumen[cols]), "",
          "## Elección (criterio fijado antes de correr)", ""] + [f"- {p}" for p in r["eleccion"]["pasos"]] + [
          "", f"**Modelo del proyecto: {r['eleccion']['ganador'] or 'ninguno (se reporta al grupo)'}**", "",
          "Diferencia de la comparación: Gemini 3.5 Flash-Lite queda con razonamiento mínimo (no se puede apagar) y "
          "gpt-6-luna sin razonamiento.", ""]
    (carpeta / "modelos.md").write_text("\n".join(md), encoding="utf-8")
    return {"csv": carpeta / "modelos.csv", "md": carpeta / "modelos.md"}


if __name__ == "__main__":
    modo = sys.argv[1] if len(sys.argv) > 1 else "grabado"
    r = correr(modo)
    exportar(r)
    pd.set_option("display.width", 250)
    print(tabla_resumen(r["resumenes"]).T.to_string())
    print("\n".join(r["eleccion"]["pasos"]))
    if "--fijar" in sys.argv:
        fijar_modelo_proyecto(r["eleccion"]["ganador"])
        print("modelo_proyecto ←", r["eleccion"]["ganador"])
