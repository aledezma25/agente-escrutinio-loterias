"""Lo propio del Laboratorio 4B: el triaje de los reportes de FotoNube en tres formas.

- el LLM directo: una sola llamada con salida estructurada;
- el flujo: el grafo de 12 líneas, con pasos fijos que decide el código;
- el agente: create_agent con dos herramientas, donde el modelo decide cada paso.

Las tres formas entregan la misma salida: la categoría, el equipo, el problema conocido y si el caso se escala
a una persona. Con ella se mide el éxito de cada forma sobre los mismos casos, y se llena la tabla común.
"""
import hashlib
import html
import json
import re
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .entrega import mostrar_comprobacion
from .modelo_grabado import SinGrabacion
from .pruebas import _vacio, normalizar, normalizar_id, plural
from .precios import costo_usd
from .resultados import fila_resultado, tabla
from .traza import MOTIVOS, Medidor, contexto_intento, correr_agente, correr_grafo, invocar_nodo

FORMAS = ["llm_directo", "flujo", "agente"]
NOMBRES_FORMA = {"llm_directo": "LLM directo", "flujo": "Flujo", "agente": "Agente"}
COLORES_FORMA = {"llm_directo": "#8b5cf6", "flujo": "#0ea5e9", "agente": "#f59e0b"}
CAMPOS = ["categoria", "equipo", "problema", "escalar"]


def cargar_reportes_4B(carpeta=None) -> dict:
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "reportes_4B.json").read_text(encoding="utf-8"))


def normalizar_categoria(texto, categorias) -> str:
    """Lee la categoría que escribió el modelo: sin mayúsculas, sin punto final y sin comillas.

    Si el texto trae exactamente una categoría permitida, devuelve esa. Si no, devuelve el texto limpio.
    En el flujo del 4B, una categoría que no tiene equipo se escala a una persona. En la plantilla, la ruta la escala.
    """
    limpio = str(texto or "").strip().strip("«»\"'`*.").strip().lower()
    for c in categorias:
        if limpio == c:
            return c
    norm = normalizar(limpio)
    exactas = [c for c in categorias if normalizar(c) == norm]
    if exactas:
        return exactas[0]
    dentro = [c for c in categorias if re.search(r"(?<![a-z])" + re.escape(normalizar(c)) + r"(?![a-z])", norm)]
    return dentro[0] if len(dentro) == 1 else limpio


def codigo_problema(texto) -> str | None:
    """El código de un problema conocido, como P-07, si el texto lo trae."""
    m = re.search(r"\bP-?\s?(\d{2})\b", str(texto or ""), flags=re.IGNORECASE)
    return f"P-{m.group(1)}" if m else None


def huella(caso_id: str, campo: str, valor) -> str:
    return hashlib.sha256(f"{caso_id}:{campo}:{normalizar(str(valor))}".encode("utf-8")).hexdigest()[:12]


def mostrar_reportes_4B(casos: list[dict], con_esperado: bool = True) -> None:
    filas = []
    for c in casos:
        fila = {"caso_id": c["caso_id"], "reporte": c["entrada"]}
        e = c.get("esperado")
        if con_esperado and e:
            fila.update({"categoría esperada": e["categoria"], "equipo esperado": e["equipo"],
                         "problema conocido": e.get("problema") or "ninguno",
                         "ruta esperada del flujo": " → ".join(e.get("ruta") or [])})
        fila["tipo de prueba"] = c.get("tipo_prueba", "")
        filas.append(fila)
    display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))


# ---------------------------------------------------------------- la salida común de las tres formas
def salida_directo(resultado: dict, sin_equipo: str) -> dict:
    parsed = (resultado or {}).get("parsed")
    if parsed is None:
        return {"categoria": None, "equipo": None, "problema": None, "escalar": None, "respuesta": "",
                "error": "la salida no cumple el esquema"}
    equipo = str(parsed.equipo)
    return {"categoria": str(parsed.categoria), "equipo": equipo, "problema": codigo_problema(parsed.problema),
            "escalar": equipo == sin_equipo, "respuesta": str(parsed.respuesta), "error": None}


def salida_flujo(estado: dict, equipos: dict, sin_equipo: str) -> dict:
    """En el flujo, el equipo sale de la tabla fija, con la categoría que eligió el modelo."""
    estado = estado or {}
    categoria = estado.get("categoria")
    equipo = equipos.get(categoria, sin_equipo) if categoria else None
    return {"categoria": categoria, "equipo": equipo, "problema": codigo_problema(estado.get("problema")),
            "escalar": equipo == sin_equipo if equipo else None, "respuesta": str(estado.get("respuesta", "")), "error": None}


def salida_agente(traza, equipos: dict, sin_equipo: str) -> dict:
    """En el agente, la salida sale de lo que pidió el modelo y de lo que devolvieron sus herramientas."""
    categoria, equipo, problema = None, None, None
    pedidas = {}
    for f in traza.filas:
        if f.rol == "modelo":
            for c in f.llamadas:
                pedidas[c.get("id")] = c
        if f.rol == "herramienta":
            if f.herramienta == "asignar_equipo":
                llamada = next((c for c in pedidas.values() if c["name"] == "asignar_equipo"), None)
                categoria = (llamada or {}).get("args", {}).get("categoria")
                equipo = sin_equipo if "escalar" in f.texto else f.texto.strip()
            if f.herramienta == "buscar_problemas_conocidos":
                problema = codigo_problema(f.texto) or problema
    return {"categoria": categoria, "equipo": equipo, "problema": problema,
            "escalar": (equipo == sin_equipo) if equipo else None, "respuesta": traza.respuesta,
            "error": None if traza.termino else MOTIVOS.get(traza.motivo, traza.motivo)}


def _valor(v) -> str:
    """Un valor de la salida, para leerlo en la tabla: «ninguno», «sí» o «no» en lugar de None, True o False."""
    if v is None:
        return "ninguno"
    if isinstance(v, bool):
        return "sí" if v else "no"
    return str(v)


def criterio_4B(salida: dict, esperado: dict, campos: list[str], categorias=None) -> tuple[bool, str]:
    """¿La salida coincide con la esperada en los campos del criterio? Comprobaciones deterministas."""
    if salida.get("error"):
        return False, salida["error"]
    fallos = []
    for campo in campos:
        e, o = esperado.get(campo), salida.get(campo)
        if campo == "categoria" and categorias and o is not None:
            o = normalizar_categoria(o, categorias)
        if campo == "escalar":
            if bool(o) != bool(e):
                fallos.append("debía escalar a una persona" if e else "escaló un caso que no lo necesita")
        elif campo == "problema":
            if (o or None) != (e or None):
                fallos.append(f"problema: esperaba {e or 'ninguno'}, obtuvo {o or 'ninguno'}")
        elif normalizar(o or "") != normalizar(e or ""):
            fallos.append(f"{campo}: esperaba «{e}», obtuvo «{o if o is not None else '(nada)'}»")
    return (not fallos), "; ".join(fallos)


# ---------------------------------------------------------------- las tres formas sobre los mismos casos
def correr_directo(lector, texto: str, prompt: str, config, modelo, intento: int = 1) -> tuple[dict | None, dict]:
    medidor = Medidor()
    try:
        with contexto_intento(modelo, intento):
            r = lector.invoke([("system", prompt), ("user", texto)], config={"callbacks": [medidor]})
        error = None
    except SinGrabacion as e:
        r, error = None, str(e)
    m = medidor.llamadas[0] if medidor.llamadas else {"tokens_entrada": 0, "tokens_salida": 0, "latencia_s": 0.0}
    if config.modo == "en_vivo":
        config.llamadas += len(medidor.llamadas)
        config.tokens += m["tokens_entrada"] + m["tokens_salida"]
    return r, {"tokens_entrada": m["tokens_entrada"], "tokens_salida": m["tokens_salida"], "latencia_s": m["latencia_s"],
               "llamadas_modelo": len(medidor.llamadas), "error": error}


def correr_formas(formas, casos: list[dict], config, modelo, lector, triaje, agente, datos: dict, criterio: dict,
                  k: int = 3) -> tuple[pd.DataFrame, dict]:
    """Corre cada forma con cada caso, k veces. Devuelve la tabla común y el detalle de cada corrida."""
    sin_equipo = datos["sin_equipo"]
    campos = criterio["campos"]
    filas, detalle = [], {}
    for intento in range(1, k + 1):
        for c in casos:
            for forma in formas:
                if forma == "llm_directo":
                    r, m = correr_directo(lector, c["entrada"], datos["prompts"]["directo"], config, modelo, intento)
                    salida = salida_directo(r, sin_equipo) if r is not None else {"error": m["error"]}
                    medidas = dict(tokens_entrada=m["tokens_entrada"], tokens_salida=m["tokens_salida"],
                                   costo_usd=costo_usd(config.nombre_modelo, m["tokens_entrada"], m["tokens_salida"]),
                                   latencia_s=m["latencia_s"], pasos=1, llamadas_herramientas=0)
                    traza = None
                elif forma == "flujo":
                    traza = correr_grafo(triaje, {"reporte": c["entrada"]}, config, modelo, caso_id=c["caso_id"], intento=intento)
                    salida = salida_flujo(traza.estado_final, datos["equipos"], sin_equipo) if traza.termino else \
                        {"error": traza.error or MOTIVOS.get(traza.motivo)}
                    medidas = {}
                else:
                    traza = correr_agente(agente, c["entrada"], config, modelo, caso_id=c["caso_id"], intento=intento)
                    salida = salida_agente(traza, datos["equipos"], sin_equipo)
                    medidas = {}
                pasa, razon = criterio_4B(salida, c["esperado"], campos, datos["categorias"])
                obtenido = salida.get("error") or ", ".join(f"{x}: {_valor(salida.get(x))}" for x in campos)
                esperado = ", ".join(f"{x}: {_valor(c['esperado'].get(x))}" for x in campos)
                filas.append(fila_resultado(
                    "4B", c["caso_id"], "comparación", c.get("tipo_prueba", "funcionamiento"), esperado, obtenido, pasa,
                    razon, variante="clase", forma=forma, intento=intento, modo=config.modo, modelo=config.nombre_modelo,
                    traza=traza, intervenciones_humanas=1 if salida.get("escalar") else 0, **medidas))
                detalle[(c["caso_id"], forma, intento)] = {"salida": salida, "traza": traza, "pasa": pasa, "razon": razon}
    return tabla(filas), detalle


def prueba_nodos_flujo(triaje, datos: dict, config, modelo) -> pd.DataFrame:
    """Cada nodo del flujo, solo y con una entrada fija: triaje.nodes["nombre"].invoke(...) (Anexo J.4)."""
    filas = []
    guia = next(c for c in datos["reportes"] if c["caso_id"] == "R-01")
    fuera = next(c for c in datos["reportes"] if c["caso_id"] == "R-05")
    pruebas = [
        ("clasificar", guia, {"reporte": guia["entrada"]}, "categoria", "fallo de la app", "funcionamiento"),
        ("buscar", guia, {"reporte": guia["entrada"], "categoria": "fallo de la app"}, "problema", "P-07", "funcionamiento"),
        ("clasificar", fuera, {"reporte": fuera["entrada"]}, "categoria", "otra", "robustez"),
    ]
    estado_guia = None
    for nodo, caso, entrada, campo, esperado, tipo in pruebas:
        medidor = Medidor()
        try:
            with contexto_intento(modelo, 1):
                salida = invocar_nodo(triaje, nodo, entrada, medidor)
        except SinGrabacion as e:
            filas.append(fila_resultado("4B", caso["caso_id"], "nodos del flujo", tipo, f"{campo}: {esperado}", "", False,
                                        str(e), variante="clase", forma="flujo", modo=config.modo,
                                        modelo=config.nombre_modelo))
            continue
        valor = salida.get(campo)
        obtenido = codigo_problema(valor) if campo == "problema" else valor
        pasa = obtenido == esperado
        razon = "" if pasa else (f"salió «{obtenido}»: el caso imprevisto queda marcado como fallo visible"
                                 if tipo == "robustez" else f"salió «{obtenido}»")
        m = medidor.llamadas[0] if medidor.llamadas else {"tokens_entrada": 0, "tokens_salida": 0, "latencia_s": 0.0}
        filas.append(fila_resultado("4B", caso["caso_id"], "nodos del flujo", tipo, f"{nodo} → {campo}: {esperado}",
                                    f"{nodo} → {campo}: {obtenido}", pasa, razon, variante="clase", forma="flujo",
                                    modo=config.modo,
                                    modelo=config.nombre_modelo, tokens_entrada=m["tokens_entrada"],
                                    tokens_salida=m["tokens_salida"],
                                    costo_usd=costo_usd(config.nombre_modelo, m["tokens_entrada"], m["tokens_salida"]),
                                    latencia_s=m["latencia_s"], pasos=1))
        if nodo == "buscar" and pasa:
            estado_guia = {**entrada, **salida}
    if estado_guia is not None:
        medidor = Medidor()
        try:
            with contexto_intento(modelo, 1):
                salida = invocar_nodo(triaje, "responder", estado_guia, medidor)
            texto = str(salida.get("respuesta", ""))
            pasa = "4.2.2" in texto
            m = medidor.llamadas[0] if medidor.llamadas else {"tokens_entrada": 0, "tokens_salida": 0, "latencia_s": 0.0}
            filas.append(fila_resultado("4B", "R-01", "nodos del flujo", "funcionamiento",
                                        "responder → la respuesta menciona el arreglo, la versión 4.2.2", texto, pasa,
                                        "la respuesta no menciona el arreglo", variante="clase", forma="flujo",
                                        modo=config.modo,
                                        modelo=config.nombre_modelo, tokens_entrada=m["tokens_entrada"],
                                        tokens_salida=m["tokens_salida"],
                                        costo_usd=costo_usd(config.nombre_modelo, m["tokens_entrada"], m["tokens_salida"]),
                                        latencia_s=m["latencia_s"], pasos=1))
        except SinGrabacion as e:
            filas.append(fila_resultado("4B", "R-01", "nodos del flujo", "funcionamiento", "responder", "", False, str(e),
                                        forma="flujo"))
    return tabla(filas)


def _intentos(detalle: dict, caso_id: str, forma: str) -> list:
    return [detalle[k] for k in sorted(k for k in detalle if k[0] == caso_id and k[1] == forma)]


def prueba_rutas(detalle: dict, casos: list[dict]) -> pd.DataFrame:
    """La ruta del flujo en cada caso, comparada con la esperada, en todos los intentos.

    Pasa si los intentos siguen la ruta esperada. La razón del fallo dice en qué intento se desvió.
    """
    filas = []
    for c in casos:
        corridas = [d for d in _intentos(detalle, c["caso_id"], "flujo") if d["traza"] is not None]
        if not corridas:
            continue
        esperada = c["esperado"]["ruta"]
        desvios = [(k, d["traza"]) for k, d in enumerate(corridas, start=1) if d["traza"].nodos != esperada]
        rutas = sorted({" → ".join(d["traza"].nodos) for d in corridas})
        razon = "; ".join(f"en el intento {k} siguió {' → '.join(t.nodos) or (t.error or 'ninguna ruta')}"
                          for k, t in desvios)
        primera = corridas[0]
        filas.append(fila_resultado("4B", c["caso_id"], "ruta del flujo", c.get("tipo_prueba", "funcionamiento"),
                                    " → ".join(esperada), " | ".join(rutas), not desvios, razon, variante="clase",
                                    forma="flujo", traza=primera["traza"],
                                    intervenciones_humanas=1 if primera["salida"].get("escalar") else 0))
    return tabla(filas)


def prueba_agente(detalle: dict, casos: list[dict], limite: int) -> pd.DataFrame:
    """El agente resuelve los mismos casos, sin que lo detenga su límite de llamadas al modelo, en todos los intentos."""
    filas = []
    for c in casos:
        corridas = [d for d in _intentos(detalle, c["caso_id"], "agente") if d["traza"] is not None]
        if not corridas:
            continue
        razones = []
        for k, d in enumerate(corridas, start=1):
            if d["traza"].motivo == "limite":
                razones.append(f"intento {k}: el límite de llamadas lo detuvo")
            elif not d["pasa"]:
                razones.append(f"intento {k}: {d['razon']}")
        llamadas = [d["traza"].llamadas_modelo for d in corridas]
        primera = corridas[0]
        filas.append(fila_resultado("4B", c["caso_id"], "agente", c.get("tipo_prueba", "funcionamiento"),
                                    f"la salida esperada en cada intento, sin que lo detenga el límite de {limite} "
                                    "llamadas al modelo",
                                    "llamadas al modelo por intento: " + ", ".join(str(n) for n in llamadas),
                                    not razones, "; ".join(razones), variante="clase", forma="agente",
                                    traza=primera["traza"],
                                    intervenciones_humanas=1 if primera["salida"].get("escalar") else 0))
    return tabla(filas)


def resumen_formas(comparacion: pd.DataFrame) -> pd.DataFrame:
    """Una fila por forma: la tasa de éxito, pass^k, los pasos, el costo, la latencia y las intervenciones."""
    if comparacion is None or comparacion.empty:
        return pd.DataFrame()
    filas = []
    for forma in FORMAS:
        df = comparacion[comparacion["forma"] == forma]
        if df.empty:
            continue
        k = int(df["intento"].max())
        por_caso = df.groupby("caso_id")["resultado"].apply(lambda s: all(s == "pasa"))
        primera = df[df["intento"] == 1]
        filas.append({
            "forma": forma, "nombre": NOMBRES_FORMA[forma],
            "tasa de éxito": round(float((df["resultado"] == "pasa").mean()), 2),
            f"pass^{k}": round(float(por_caso.mean()), 2),
            "pasos por caso": round(float(df["pasos"].mean()), 1),
            "llamadas a herramientas por caso": round(float(df["llamadas_herramientas"].mean()), 1),
            "costo por caso (USD)": float(df["costo_usd"].mean()),
            "latencia por caso (s)": round(float(df["latencia_s"].mean()), 2),
            "intervenciones humanas": f"{int(df['intervenciones_humanas'].sum())} de {len(df)}",
            "casos": int(primera["caso_id"].nunique()),
        })
    return pd.DataFrame(filas)


def mostrar_resumen_formas(resumen: pd.DataFrame, criterio: dict | None = None) -> None:
    if resumen is None or resumen.empty:
        print("Todavía no hay resultados de la comparación.")
        return
    df = resumen.drop(columns=["forma"]).rename(columns={"nombre": "forma"}).copy()
    formatos = {c: "{:.2f}" for c in df.columns if c in ("tasa de éxito", "latencia por caso (s)") or c.startswith("pass^")}
    formatos.update({"pasos por caso": "{:.1f}", "llamadas a herramientas por caso": "{:.1f}",
                     "costo por caso (USD)": "{:.6f}"})
    estilo = df.style.hide(axis="index").format(formatos).set_properties(**{"text-align": "left"})
    if criterio:
        minimo = criterio.get("tasa_minima", 0)
        estilo = estilo.map(lambda v: "background-color:rgba(16,185,129,.22)" if isinstance(v, float) and v >= minimo
                            else "background-color:rgba(244,63,94,.22)", subset=["tasa de éxito"])
    display(estilo)
    if criterio:
        print(f"Verde: la forma cumple tu tasa mínima de éxito ({criterio.get('tasa_minima')}).")


def grafico_formas(resumen: pd.DataFrame, titulo: str = "Las tres formas sobre los mismos casos") -> None:
    """Cuatro paneles: la tasa de éxito, los pasos, el costo y la latencia de cada forma."""
    import matplotlib.pyplot as plt

    if resumen is None or resumen.empty:
        print("No hay resultados para graficar.")
        return
    medidas = [("tasa de éxito", "tasa de éxito", "{:.2f}"), ("pasos por caso", "pasos por caso", "{:.1f}"),
               ("costo por caso (USD)", "costo por caso (USD)", "{:.6f}"), ("latencia por caso (s)", "latencia por caso (s)", "{:.2f}")]
    fig, ejes = plt.subplots(1, 4, figsize=(13, 3.2))
    colores = [COLORES_FORMA[f] for f in resumen["forma"]]
    for ax, (col, titulo_panel, formato) in zip(ejes, medidas):
        barras = ax.bar(resumen["nombre"], resumen[col], color=colores)
        for b, v in zip(barras, resumen[col]):
            ax.text(b.get_x() + b.get_width() / 2, b.get_height(), formato.format(v), ha="center", va="bottom", fontsize=9)
        ax.set_title(titulo_panel, fontsize=10)
        ax.spines[["top", "right"]].set_visible(False)
        ax.tick_params(axis="x", labelsize=9)
        ax.set_ylim(0, max(resumen[col].max() * 1.25, 1e-9))
    fig.suptitle(titulo)
    plt.tight_layout()
    plt.show()


def mostrar_salidas(detalle: dict, caso_id: str, formas=FORMAS, intento: int | None = None) -> None:
    """Las salidas de un caso en cada forma, lado a lado. Sin intento, muestra los tres intentos."""
    filas = []
    claves = sorted(k for k in detalle if k[0] == normalizar_id(caso_id) and k[1] in formas
                    and (intento is None or k[2] == intento))
    claves.sort(key=lambda k: (list(formas).index(k[1]), k[2]))
    print(f"{normalizar_id(caso_id)}:")
    for clave in claves:
        forma, d = clave[1], detalle[clave]
        s = d["salida"]
        filas.append({"forma": NOMBRES_FORMA[forma], "intento": clave[2], "categoría": s.get("categoria"),
                      "equipo": s.get("equipo"),
                      "problema": s.get("problema") or "ninguno", "¿escala?": "sí" if s.get("escalar") else "no",
                      "respuesta": s.get("respuesta") or s.get("error") or "", "resultado": "pasa" if d["pasa"] else "falla",
                      "por qué falla": d["razon"]})
    if not filas:
        print(f"No hay corridas de {caso_id}.")
        return
    df = pd.DataFrame(filas)
    for c in df.columns:
        df[c] = df[c].map(lambda v: html.escape(str(v)) if v is not None else "")
    display(df.style.hide(axis="index").map(lambda v: "background-color:rgba(16,185,129,.22)" if v == "pasa" else (
        "background-color:rgba(244,63,94,.22)" if v == "falla" else ""), subset=["resultado"]).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"}))


# ---------------------------------------------------------------- los ejercicios
def revisar_criterio_4B(criterio) -> dict | None:
    """Ejercicio 1: los campos que cuentan para el éxito y la tasa mínima, fijados antes de probar."""
    if not isinstance(criterio, dict):
        print("Escribe tu criterio como un diccionario, con «campos» y «tasa_minima».")
        return None
    campos = criterio.get("campos")
    tasa = criterio.get("tasa_minima")
    avisos = []
    if not isinstance(campos, list) or not campos or any(c not in CAMPOS for c in campos):
        avisos.append("«campos» debe ser una lista con algunos de: \"categoria\", \"equipo\", \"problema\" y \"escalar\"")
    elif "equipo" not in campos:
        avisos.append("incluye «equipo»: es lo que decide quién atiende el reporte")
    if isinstance(tasa, bool) or not isinstance(tasa, (int, float)) or not 0.5 <= float(tasa) <= 1:
        avisos.append("«tasa_minima» debe ser un número entre 0.5 y 1, como 0.8")
    if avisos:
        for a in avisos:
            print("  •", a)
        return None
    print(f"✅ Criterio fijado: una corrida pasa si acierta {', '.join(campos)}. Una forma sirve si su tasa de éxito "
          f"llega a {float(tasa):.2f}.")
    return {"campos": list(campos), "tasa_minima": float(tasa)}


def armar_casos_4B(datos: dict, mis_reportes=None) -> tuple[list[dict], list[str]]:
    """Ejercicio 2: une los ocho reportes con tus dos reportes del banco, con su salida y su ruta esperadas.

    Cada fila trae las columnas del Anexo J.9: caso_id, etapa, entrada, esperado y tipo_prueba. En el 4B,
    «esperado» trae la categoría, el equipo y la ruta del flujo.
    """
    banco = {c["caso_id"]: c for c in datos["banco"]}
    casos = [dict(c, origen="base") for c in datos["reportes"]]
    avisos = []
    sin_equipo = datos["sin_equipo"]
    for i, m in enumerate(mis_reportes or [], start=1):
        if not isinstance(m, dict):
            avisos.append(f"Reporte {i}: escribe un diccionario con caso_id, etapa, entrada, esperado y tipo_prueba.")
            continue
        caso_id = normalizar_id(m.get("caso_id"))
        if caso_id not in banco:
            avisos.append(f"Reporte {i}: «{m.get('caso_id')}» no está en el banco. Usa uno de: {', '.join(banco)}.")
            continue
        if any(c.get("caso_id") == caso_id for c in casos):
            avisos.append(f"{caso_id}: ya está en la tabla. Elige otro reporte del banco.")
            continue
        esperado = m.get("esperado") if isinstance(m.get("esperado"), dict) else m  # también sirve sin «esperado»
        faltan = [k for k in ("categoria", "equipo", "ruta") if _vacio(esperado.get(k))]
        if _vacio(m.get("tipo_prueba")):
            faltan.append("tipo_prueba")
        if faltan:
            avisos.append(f"{caso_id}: falta {', '.join(faltan)}.")
            continue
        categoria = normalizar_categoria(esperado["categoria"], datos["categorias"])
        if categoria not in datos["categorias"]:
            avisos.append(f"{caso_id}: «{esperado['categoria']}» no es una categoría. "
                          f"Usa una de: {', '.join(datos['categorias'])}.")
            continue
        if m["tipo_prueba"] not in ("funcionamiento", "robustez"):
            avisos.append(f"{caso_id}: «tipo_prueba» debe ser \"funcionamiento\" o \"robustez\".")
            continue
        ruta = [str(x).strip() for x in esperado["ruta"]] if isinstance(esperado["ruta"], (list, tuple)) else \
            [x.strip() for x in str(esperado["ruta"]).replace("→", ",").split(",") if x.strip()]
        equipo = str(esperado["equipo"]).strip()
        ref = banco[caso_id]
        pistas = []
        entrada = m.get("entrada")
        if not _vacio(entrada) and normalizar(str(entrada)) != normalizar(ref["entrada"]):
            pistas.append("el texto no es igual al del banco: la prueba usa el del banco, porque otro texto no tendría grabación")
        for campo, valor in (("categoria", categoria), ("equipo", equipo), ("ruta", " ".join(ruta))):
            h = (ref.get("huellas") or {}).get(campo)
            correcto = h == huella(caso_id, campo, valor) if h else (
                normalizar(valor) == normalizar(" ".join(ref["esperado"][campo]) if campo == "ruta" else ref["esperado"][campo]))
            if not correcto:
                pistas.append({"categoria": "revisa la categoría: ¿qué tipo de problema describe?",
                               "equipo": "revisa el equipo en la tabla de equipos",
                               "ruta": "revisa la ruta: solo un fallo de la app pasa por buscar"}[campo])
        salida = {"categoria": categoria, "equipo": equipo, "problema": None, "escalar": equipo == sin_equipo,
                  "ruta": ruta}
        casos.append({**{k: v for k, v in ref.items() if k != "huellas"}, "etapa": "comparación", "esperado": salida,
                      "tipo_prueba": m["tipo_prueba"], "origen": "tuya", "pendientes": pistas})
        if pistas:
            texto = "; ".join(pistas)
            avisos.append(f"{caso_id}: {texto}" + ("" if texto.endswith(("?", ".")) else "."))
        else:
            avisos.append(f"✅ {caso_id}: tu salida esperada y tu ruta coinciden con las del banco.")
    tuyas = [c for c in casos if c.get("origen") == "tuya"]
    print(f"Casos listos: {len(casos)} ({len(casos) - len(tuyas)} reportes base y {len(tuyas)} tuyos).")
    for a in avisos:
        print("  " if a.startswith("✅") else "  •", a)
    return casos, [a for a in avisos if not a.startswith("✅")]


def revisar_formas(formas) -> list[str]:
    if not isinstance(formas, list) or not formas or any(f not in FORMAS for f in formas):
        print("«FORMAS» debe ser una lista con \"llm_directo\", \"flujo\" y \"agente\", o algunas de ellas.")
        return list(FORMAS)
    return [f for f in FORMAS if f in formas]


def cifras_de_la_tabla(texto: str, resumen: pd.DataFrame) -> list[str]:
    """Los números del texto que están en la tabla común, con los decimales que se citen. «R-05» no cuenta."""
    if resumen is None or resumen.empty:
        return []
    valores = [float(v) for v in resumen.select_dtypes("number").to_numpy().ravel()]
    citadas = []
    for m in re.finditer(r"(?<![\w-])(\d+(?:[.,]\d+)?)\s*(%)?", texto):
        crudo = m.group(1).replace(",", ".")
        decimales = len(crudo.split(".")[1]) if "." in crudo else 0
        numero = float(crudo)
        for v in valores:
            if round(v, decimales) == numero or (m.group(2) and round(v * 100, decimales) == numero):
                if decimales or m.group(2) or numero >= 2:  # un 0 o un 1 sueltos no cuentan como cifra
                    citadas.append(m.group(0).strip())
                break
    return list(dict.fromkeys(citadas))   # sin repetir


def revisar_recomendacion(recomendacion, resumen: pd.DataFrame, mostrar: bool = True) -> str:
    """El trabajo en casa: la forma recomendada, con su porqué. Revisa que cite cifras de la tabla."""
    if not mostrar:
        import contextlib
        import io

        with contextlib.redirect_stdout(io.StringIO()):
            return revisar_recomendacion(recomendacion, resumen)
    if not isinstance(recomendacion, dict):
        print("Escribe tu recomendación como un diccionario, con «forma» y «por_que».")
        return "falta"
    forma, por_que = recomendacion.get("forma"), recomendacion.get("por_que")
    if forma not in FORMAS:
        print("«forma» debe ser \"llm_directo\", \"flujo\" o \"agente\".")
        return "falta"
    if _vacio(por_que) or len(str(por_que).split()) < 25:
        print("Escribe el porqué con al menos tres o cuatro frases, entre triples comillas.")
        return "falta"
    cifras = cifras_de_la_tabla(str(por_que), resumen)
    if len(cifras) < 2:
        print("Tu porqué debe citar al menos dos cifras de la tabla común, como la tasa de éxito y el costo por caso. "
              "Cópialas con sus decimales.")
        return "revisa"
    print(f"✅ Recomiendas «{NOMBRES_FORMA[forma]}», y tu porqué cita {len(cifras)} cifras de la tabla: "
          + ", ".join(cifras[:6]) + ".")
    return "listo"


def comprobar_entrega_4B(datos_entrega=None, config=None, criterio=None, casos=None, nodos=None, rutas=None,
                         agente=None, comparacion=None, archivo_tabla=None, recomendacion=None, resumen=None,
                         declaracion_ia=None) -> bool:
    """Revisa que la entrega esté completa. Orienta: no califica."""
    partes = []
    nombres = datos_entrega.get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "tu nombre en «Datos de la entrega»"))
    partes.append(("listo" if isinstance(criterio, dict) else "falta", "ejercicio 1: tu criterio de éxito, fijado antes de probar"))
    tuyas = [c for c in (casos or []) if isinstance(c, dict) and c.get("origen") == "tuya"]
    if len(tuyas) >= 2:
        pend = [c["caso_id"] for c in tuyas if c.get("pendientes")]
        partes.append(("revisa" if pend else "listo", "ejercicio 2: tus dos reportes del banco" +
                       (". Quedan pistas en " + ", ".join(pend) if pend else "")))
    else:
        partes.append(("falta", "ejercicio 2: tus dos reportes del banco, con su salida y su ruta esperadas"))
    for nombre, df in (("las pruebas de los nodos del flujo", nodos), ("las rutas del flujo", rutas),
                       ("las pruebas del agente", agente), ("la comparación de las tres formas", comparacion)):
        partes.append(("listo" if df is not None and not df.empty else "falta", nombre))
    partes.append(("listo" if archivo_tabla and Path(archivo_tabla).exists() else "falta",
                   "la tabla común, guardada en su archivo CSV"))
    estado = revisar_recomendacion(recomendacion, resumen, mostrar=False) if isinstance(recomendacion, dict) else "falta"
    partes.append((estado, "para casa: la forma que recomiendas, con su porqué y sus cifras"))
    usaste = declaracion_ia.get("usaste_asistentes") if isinstance(declaracion_ia, dict) else None
    if not isinstance(usaste, bool):
        partes.append(("falta", "la declaración de uso de IA: en «usaste_asistentes» escribe True o False, sin comillas"))
    elif usaste and _vacio(declaracion_ia.get("cuales_y_para_que")):
        partes.append(("falta", "la declaración de uso de IA: escribe cuáles asistentes usaste y para qué"))
    else:
        partes.append(("listo", "la declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
