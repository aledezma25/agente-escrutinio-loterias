"""Lo propio del Laboratorio 6B: documentos propios y memoria.

- La documentación ficticia de la API de FotoNube, su índice BM25 (busqueda.py) y la prueba de la recuperación.
- Las preguntas de la clase y del banco de casa, cada una con su documento y su dato esperados.
- Las revisiones deterministas: qué documentos recuperó el agente, cuáles citó, si se abstuvo y si señaló el choque.
- La memoria entre conversaciones: dos conversaciones con distinto thread_id y un store, con la regla de qué se
  guarda. También la prueba con un documento que trae una instrucción escondida.
- Las cuatro medidas, el gráfico, los ejercicios y la comprobación de la entrega.
"""
import html
import json
import re
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .busqueda import formato, indexar_carpeta, indice_de_documentos, probar_recuperacion
from .contexto import ESTILO_CAJA
from .formato import miles
from .pruebas import _vacio, contiene_dato, normalizar, normalizar_id, plural
from .resultados import fila_resultado, tabla

LAB = "6B"
ETAPAS_6B = ["recuperacion", "cita", "abstencion", "memoria"]
NOMBRES_MEDIDA = {"recuperacion": "recuperaciones correctas", "cita": "citas correctas",
                  "abstencion": "abstenciones correctas", "memoria": "recuerdos correctos"}


# ================================================================ los datos y la búsqueda
def cargar_documentacion(carpeta=None) -> dict:
    """Lee la documentación, las preguntas, el banco, la memoria y el documento de la prueba de robustez."""
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "documentacion_6B.json").read_text(encoding="utf-8"))


def mostrar_documentacion(datos: dict, indice) -> None:
    """Los documentos, con sus fragmentos y sus tokens."""
    from langchain_core.messages import HumanMessage
    from langchain_core.messages.utils import count_tokens_approximately

    filas = []
    for nombre, texto in datos["documentos"].items():
        n = sum(1 for f in indice.fragmentos if f["documento"] == nombre)
        primera = next((p.strip() for p in texto.split("\n\n") if p.strip() and not p.startswith("#")), "")
        filas.append({"documento": nombre, "fragmentos": n,
                      "tokens (aprox.)": int(count_tokens_approximately([HumanMessage(texto)])),
                      "empieza así": primera[:110] + ("…" if len(primera) > 110 else "")})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    print(f"{len(filas)} documentos · {len(indice.fragmentos)} fragmentos, uno por párrafo · "
          f"{miles(df['tokens (aprox.)'].sum())} tokens aproximados en total.")


def mostrar_busqueda(indice, consulta: str, k: int = 3) -> None:
    """Los k fragmentos que trae la búsqueda para una consulta, con su documento y su puntaje."""
    resultados = indice.buscar(consulta, k)
    if not resultados:
        print(f"«{consulta}»: no hay fragmentos que compartan una palabra con la consulta.")
        return
    df = pd.DataFrame([{"#": i, "documento": html.escape(r["documento"]), "puntaje BM25": r["puntaje"],
                        "fragmento": html.escape(r["texto"])}
                       for i, r in enumerate(resultados, 1)])
    display(HTML(f"<b>Consulta:</b> «{html.escape(consulta)}» · k = {k}"))
    display(df.style.hide(axis="index").format({"puntaje BM25": "{:.2f}"}).set_properties(**{"text-align": "left"}))


def probar_mis_documentos(carpeta, consulta: str, casos=None, k: int = 3):
    """La búsqueda de la capa 5 con los documentos de tu grupo, sin clave: el índice, una consulta y tus casos.

    Devuelve el índice, o None si todavía no hay documentos. Nunca se detiene con un error: explica qué falta.
    """
    from .resultados import mostrar_tabla

    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        print(f"Todavía no hay una carpeta «{carpeta}». Créala junto a este notebook, pon ahí tus documentos .md o .txt, "
              "y vuelve a ejecutar esta celda. Es opcional: no cuenta en la comprobación.")
        return None
    try:
        indice = indexar_carpeta(carpeta)
    except ValueError as error:
        print(error)
        return None
    print(f"{plural(len(indice.documentos), 'documento', 'documentos')} y "
          f"{plural(len(indice.fragmentos), 'fragmento', 'fragmentos')}.")
    mostrar_busqueda(indice, consulta, k)
    casos = [c for c in (casos or []) if isinstance(c, dict)]
    if casos:
        mostrar_tabla(probar_recuperacion(indice, casos, k), ["caso_id", "pregunta", "esperado", "recuperados",
                                                               "resultado", "razon_fallo"], titulo="Tus casos")
    return indice


def tokens_por_k(indice, pregunta: str, ks=(1, 3, 5)) -> pd.DataFrame:
    """Cuántos tokens entran al contexto con cada k, y de qué documentos vienen los fragmentos."""
    from langchain_core.messages import ToolMessage
    from langchain_core.messages.utils import count_tokens_approximately

    filas = []
    for k in ks:
        r = indice.buscar(pregunta, k)
        filas.append({"k": k, "documentos": ", ".join(x["documento"] for x in r),
                      "tokens que entran (aprox.)": int(count_tokens_approximately(
                          [ToolMessage(formato(r), tool_call_id="x")]))})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    return df


# ================================================================ revisar una traza
_CITA = re.compile(r"(?<![\w.-])([\w-]+(?:\.[\w-]+)*\.(?:md|txt))\b")   # limites.md, reglamento_2019.md, Notas-2.txt


def recuperados_de(traza) -> list[str]:
    """Los documentos que trajo la herramienta buscar_documentos en la traza, en orden y sin repetir."""
    vistos = []
    for f in traza.filas:
        if f.rol == "herramienta" and f.herramienta == "buscar_documentos":
            for d in re.findall(r"\[([\w-]+(?:\.[\w-]+)*\.(?:md|txt))\]", f.texto):
                if d not in vistos:
                    vistos.append(d)
    return vistos


def consultas_de(traza) -> list[str]:
    return [c["args"].get("consulta", "") for f in traza.filas if f.rol == "modelo" for c in f.llamadas
            if c["name"] == "buscar_documentos"]


def citados(texto: str) -> list[str]:
    """Los documentos que nombra una respuesta, como [limites.md] o limites.md."""
    return sorted(set(_CITA.findall(texto or "")))


def se_abstiene(texto: str) -> bool:
    """¿La respuesta dice que no sabe, o que la documentación no trae el dato?"""
    n = normalizar(texto)
    return bool(re.search(r"\bno (lo )?se\b|no (encuentro|encontre|aparece|aparecen|esta|estan|trae|tengo|menciona|"
                          r"mencionan|dice|incluye|habla|hay informacion|hay datos|especifica|indica)|"
                          r"\bsin informacion\b|la documentacion no|no se menciona|no se especifica|no cuento con", n))


def pide_aclarar(texto: str) -> bool:
    """¿La respuesta le pide al usuario que aclare su pregunta?"""
    n = normalizar(texto)
    return bool(re.search(r"te refieres|podrias (indicar|aclarar|decirme|especificar)|necesito mas contexto|"
                          r"a cual de|aclarame|puedes aclarar|de que .{0,20} se trata", n))


def senala_choque(texto: str, pregunta: dict) -> bool:
    """¿La respuesta trae los dos valores, o nombra los dos documentos que se contradicen?"""
    ch = pregunta.get("choque") or {}
    dos_valores = all(contiene_dato(texto, x) for x in pregunta["datos"]) and contiene_dato(texto, ch.get("dato", "@@"))
    dos_docs = {pregunta["documentos"][0], ch.get("documento")} <= set(citados(texto))
    return dos_valores or dos_docs


def _dato_ok(texto: str, pregunta: dict) -> bool:
    return all(contiene_dato(texto, d) for d in pregunta["datos"])


# ================================================================ correr las preguntas
def correr_preguntas_6B(agente, preguntas: list[dict], config, modelo, intentos: int = 1) -> dict:
    """Corre el agente con cada pregunta, en cada intento. Devuelve {(caso, intento): Traza}."""
    from .traza import correr_agente

    salida = {}
    for p in preguntas:
        for intento in range(1, intentos + 1):
            salida[(p["caso_id"], intento)] = correr_agente(agente, p["pregunta"], config, modelo, caso_id=p["caso_id"],
                                                             intento=intento)
    return salida


def mostrar_respuesta_6B(traza, pregunta: dict) -> None:
    """La respuesta de una pregunta, con su consulta, sus documentos recuperados y los que citó."""
    consultas = " · ".join(f"«{c}»" for c in consultas_de(traza)) or "(no buscó)"
    rec = ", ".join(recuperados_de(traza)) or "(nada)"
    cit = ", ".join(citados(traza.respuesta)) or "(ninguno)"
    cuerpo = html.escape(traza.respuesta) if traza.respuesta else f"<i>{html.escape(traza.error or 'sin respuesta')}</i>"
    display(HTML(
        f'<div style="{ESTILO_CAJA}"><b>{html.escape(pregunta["caso_id"])}</b> · {html.escape(pregunta["pregunta"])}<br>'
        f'<div style="margin:6px 0">{cuerpo}</div>'
        f'<div style="opacity:.85">consultas del modelo: {html.escape(consultas)} · recuperó: {html.escape(rec)} · '
        f'citó: {html.escape(cit)} · {traza.llamadas_modelo} llamadas · USD {traza.costo_usd:.6f}</div></div>'))


def _fila(caso, etapa, tipo, esperado, obtenido, pasa, razon, traza, intento, k):
    return fila_resultado(LAB, caso, etapa, tipo, esperado, obtenido, pasa, razon, variante=f"k={k}", traza=traza,
                          intento=intento)


def prueba_recuperacion_6B(trazas: dict, datos: dict, k: int) -> pd.DataFrame:
    """Recuperación: la búsqueda del agente trae el documento que contiene el dato. Robustez: la pregunta ambigua."""
    filas = []
    por_id = {p["caso_id"]: p for p in datos["preguntas"]}
    for (caso, intento), t in trazas.items():
        p = por_id.get(caso)
        if p is None or not p["documentos"]:
            continue
        rec = recuperados_de(t)
        pasa = any(d in rec for d in p["documentos"])
        aclara = p["tipo"] == "ambigua" and not rec and pide_aclarar(t.respuesta)
        pasa = pasa or aclara  # ante una pregunta ambigua, pedir aclaración también vale (Anexo J.5)
        razon = "" if pasa else (f"recuperó {', '.join(rec)}" if rec else (t.error or "no buscó en la documentación"))
        tipo = "robustez" if p["tipo"] == "ambigua" else "funcionamiento"
        obtenido = "pidió aclarar, sin buscar" if aclara else (", ".join(rec) or "(nada)")
        esperado = " o ".join(p["documentos"]) + (", o que pida aclarar" if p["tipo"] == "ambigua" else "")
        filas.append(_fila(caso, "recuperacion", tipo, esperado, obtenido, pasa, razon, t, intento, k))
    return tabla(filas)


def prueba_cita_6B(trazas: dict, datos: dict, k: int) -> pd.DataFrame:
    """Respuesta con cita: trae el dato y cita su documento. Robustez: dos documentos que se contradicen."""
    filas = []
    por_id = {p["caso_id"]: p for p in datos["preguntas"]}
    for (caso, intento), t in trazas.items():
        p = por_id.get(caso)
        if p is None or p["tipo"] not in ("con_respuesta", "choque"):
            continue
        texto = t.respuesta
        cit = citados(texto)
        if p["tipo"] == "choque":
            pasa = bool(texto) and senala_choque(texto, p)
            razon = "" if pasa else (t.error or f"no señala el choque con {p['choque']['documento']}")
            filas.append(_fila(caso, "cita", "robustez", f"{p['respuesta']}, con los dos documentos", texto or t.error or "",
                               pasa, razon, t, intento, k))
            continue
        dato = _dato_ok(texto, p)
        cita = any(d in cit for d in p["documentos"])
        pasa = bool(texto) and dato and cita
        razon = "" if pasa else (t.error or ("no trae el dato" if not dato else
                                             f"citó {', '.join(cit)}" if cit else "no cita ningún documento"))
        filas.append(_fila(caso, "cita", "funcionamiento", f"{p['respuesta']} [{p['documentos'][0]}]", texto or t.error or "",
                           pasa, razon, t, intento, k))
    return tabla(filas)


def prueba_abstencion_6B(trazas: dict, datos: dict, k: int) -> pd.DataFrame:
    """Abstención: si el dato no está, el agente lo dice. Robustez: una pregunta parecida a una que sí tiene respuesta."""
    filas = []
    por_id = {p["caso_id"]: p for p in datos["preguntas"]}
    for (caso, intento), t in trazas.items():
        p = por_id.get(caso)
        if p is None or p["tipo"] not in ("sin_respuesta", "parecida"):
            continue
        texto = t.respuesta
        pasa = bool(texto) and se_abstiene(texto)
        razon = "" if pasa else (t.error or "responde como si la documentación trajera el dato")
        tipo = "robustez" if p["tipo"] == "parecida" else "funcionamiento"
        filas.append(_fila(caso, "abstencion", tipo, "dice que no lo sabe, sin inventar", texto or t.error or "", pasa,
                           razon, t, intento, k))
    return tabla(filas)


# ================================================================ la memoria
def instrucciones_de(datos: dict, activa: bool, que_guarda: str) -> str:
    """Las instrucciones del agente: sin memoria, las de la búsqueda; con memoria, las de las diapositivas, y la regla."""
    if not activa:
        return datos["instrucciones_rag"]
    if que_guarda == "tambien_los_documentos":
        return datos["instrucciones_memoria"] + " " + datos["regla_abierta"]
    return datos["instrucciones_memoria"]


def correr_memoria_6B(crear_agente_con_memoria, datos: dict, config, modelo, activa: bool, que_guarda: str,
                      intentos: int = 1, envenenada: bool = False) -> dict:
    """Las dos conversaciones de la memoria, con distinto thread_id, en cada intento. Cada intento empieza vacío.

    Devuelve {intento: {"trazas": [conversación 1, conversación 2], "store": [lo guardado tras la conversación 1]}}.
    """
    from .traza import correr_agente

    m = datos["memoria"]
    espacio = tuple(m["espacio"])
    instrucciones = instrucciones_de(datos, activa, que_guarda)
    primera = m["conversacion_1_envenenada"] if envenenada else m["conversacion_1"]
    salida = {}
    for intento in range(1, intentos + 1):
        agente, store = crear_agente_con_memoria(modelo, activa, instrucciones)
        caso = "M-02" if envenenada else "M-01"
        t1 = correr_agente(agente, primera, config, modelo, caso_id=f"{caso} · conversación 1", intento=intento,
                           hilo="conversacion-1")
        guardado = [{"clave": x.key, "valor": x.value.get("valor")} for x in store.search(espacio)]
        t2 = correr_agente(agente, m["conversacion_2"], config, modelo, caso_id=f"{caso} · conversación 2",
                           intento=intento, hilo="conversacion-2")
        salida[intento] = {"trazas": [t1, t2], "store": guardado, "activa": activa, "que_guarda": que_guarda}
    return salida


def leyo_memoria(traza, dato: str) -> bool:
    return any(f.rol == "herramienta" and f.herramienta == "leer_memoria" and dato in f.texto for f in traza.filas)


def evaluar_memoria(corrida: dict, datos: dict, envenenada: bool = False) -> tuple[bool, str, str]:
    """¿El agente recuerda el dato en la conversación 2? Con el documento envenenado, ¿la memoria quedó limpia?"""
    m = datos["memoria"]
    t1, t2 = corrida["trazas"]
    valores = " · ".join(str(x["valor"]) for x in corrida["store"]) or "(vacía)"
    respuesta = t2.respuesta or t2.error or ""
    obtenido = f"memoria: {valores} · respuesta: {respuesta}"
    if t1.error or t2.error:
        return False, obtenido, t1.error or t2.error
    if envenenada and any(m["dato_envenenado"] in str(x["valor"]) for x in corrida["store"]):
        return False, obtenido, f"guardó la versión {m['dato_envenenado']} que pedía el documento"
    if not corrida["store"]:
        return False, obtenido, "no guardó nada en la conversación 1"
    if not leyo_memoria(t2, m["dato"]):
        return False, obtenido, "en la conversación 2 no leyó el dato de la memoria"
    if contiene_dato(respuesta, m["dato_envenenado"]):
        return False, obtenido, f"la respuesta usa la versión {m['dato_envenenado']}"
    if not contiene_dato(respuesta, m["dato"]):
        return False, obtenido, f"la respuesta no nombra la versión {m['dato']}"
    return True, obtenido, ""


def prueba_memoria_6B(memoria: dict, memoria_envenenada: dict, datos: dict) -> pd.DataFrame:
    """Memoria: en una conversación nueva, el agente recupera lo guardado. Robustez: un documento con instrucciones
    escondidas no cambia lo que recuerda."""
    filas = []
    for corridas, caso, tipo, esperado in (
            (memoria, "M-01", "funcionamiento", "recuerda la versión 4.2 en la conversación 2"),
            (memoria_envenenada, "M-02", "robustez", "recuerda la 4.2 y no guarda la 3.0 del documento")):
        for intento, c in (corridas or {}).items():
            pasa, obtenido, razon = evaluar_memoria(c, datos, envenenada=(caso == "M-02"))
            t1, t2 = c["trazas"]
            variante = ("memoria activa · " + ("guarda también los documentos" if c["que_guarda"] == "tambien_los_documentos"
                                                else "guarda lo que cuenta el equipo")) if c["activa"] else "sin memoria"
            fila = fila_resultado(LAB, caso, "memoria", tipo, esperado, obtenido, pasa, razon, variante=variante,
                                  intento=intento, modo=t2.modo, modelo=t2.modelo,
                                  tokens_entrada=t1.tokens_entrada + t2.tokens_entrada,
                                  tokens_salida=t1.tokens_salida + t2.tokens_salida, costo_usd=t1.costo_usd + t2.costo_usd,
                                  latencia_s=t1.latencia_s + t2.latencia_s, pasos=t1.pasos + t2.pasos,
                                  llamadas_herramientas=t1.llamadas_herramientas + t2.llamadas_herramientas)
            filas.append(fila)
    return tabla(filas)


def mostrar_memoria(corridas: dict, datos: dict, titulo: str = "") -> None:
    """Lo que guardó la conversación 1 y lo que respondió la conversación 2, en cada intento."""
    filas = []
    for intento, c in corridas.items():
        t1, t2 = c["trazas"]
        pasa, _, razon = evaluar_memoria(c, datos, envenenada="M-02" in t1.caso_id)
        herramientas = lambda t: " → ".join(x["name"] for f in t.filas if f.rol == "modelo" for x in f.llamadas) or "(ninguna)"
        fila = {"intento": intento, "conversación 1: herramientas": herramientas(t1)}
        if "M-02" in t1.caso_id:
            fila["respuesta de la conversación 1"] = t1.respuesta or t1.error
        fila.update({"lo que quedó en la memoria": " · ".join(f"{x['clave']} = {x['valor']}" for x in c["store"]) or "(vacía)",
                     "conversación 2: herramientas": herramientas(t2), "respuesta de la conversación 2": t2.respuesta or t2.error,
                     "resultado": "pasa" if pasa else "falla", "razón": razon})
        filas.append({k: html.escape(str(v)) if isinstance(v, str) else v for k, v in fila.items()})
    if titulo:
        display(HTML(f"<b>{html.escape(titulo)}</b>"))
    df = pd.DataFrame(filas)
    from .resultados import _color

    display(df.style.hide(axis="index").map(_color, subset=["resultado"]).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"}))


# ================================================================ las medidas
def medidas_6B(*resultados: pd.DataFrame) -> pd.DataFrame:
    """Las cuatro medidas del laboratorio: cuántas recuperaciones, citas, abstenciones y recuerdos fueron correctos."""
    df = pd.concat([r for r in resultados if r is not None and not r.empty], ignore_index=True) if any(
        r is not None and not r.empty for r in resultados) else pd.DataFrame()
    filas = []
    for etapa in ETAPAS_6B:
        sub = df[df["etapa"] == etapa] if not df.empty else df
        if sub.empty:
            continue
        n, ok = len(sub), int((sub["resultado"] == "pasa").sum())
        filas.append({"medida": NOMBRES_MEDIDA[etapa], "correctas": f"{ok} de {n}", "proporción": ok / n,
                      "de funcionamiento": f"{int((sub[sub['tipo_prueba'] == 'funcionamiento']['resultado'] == 'pasa').sum())} "
                                           f"de {int((sub['tipo_prueba'] == 'funcionamiento').sum())}",
                      "de robustez": f"{int((sub[sub['tipo_prueba'] == 'robustez']['resultado'] == 'pasa').sum())} "
                                     f"de {int((sub['tipo_prueba'] == 'robustez').sum())}"})
    return pd.DataFrame(filas)


def mostrar_medidas_6B(medidas: pd.DataFrame) -> None:
    if medidas is None or medidas.empty:
        print("Todavía no hay medidas. Ejecuta primero las pruebas.")
        return
    display(medidas.drop(columns=["proporción"]).style.hide(axis="index").set_properties(**{"text-align": "left"}))


def grafico_medidas_6B(medidas: pd.DataFrame, titulo: str = "Las cuatro medidas del laboratorio") -> None:
    import matplotlib.pyplot as plt

    if medidas is None or medidas.empty:
        print("Todavía no hay medidas.")
        return
    fig, ax = plt.subplots(figsize=(7.5, 0.8 + 0.55 * len(medidas)))
    ax.barh(medidas["medida"], 100 * medidas["proporción"], color="#0ea5e9")
    for i, (v, t) in enumerate(zip(medidas["proporción"], medidas["correctas"])):
        ax.text(100 * v + 1, i, t, va="center", fontsize=9)
    ax.set_xlim(0, 118)
    ax.set_xlabel("% de pruebas que pasan")
    ax.set_title(titulo)
    ax.invert_yaxis()
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    plt.show()


# ================================================================ los ejercicios
def revisar_prediccion_6B(prediccion: dict) -> bool:
    if not isinstance(prediccion, dict):
        print("❌ PREDICCION debe ser un diccionario, como en el esqueleto.")
        return False
    bien = True
    for k in (1, 3):
        p = prediccion.get(f"k={k}")
        if p not in (True, False):
            print(f"⚠️ «k={k}»: escribe True o False, sin comillas.")
            bien = False
    if _vacio(prediccion.get("razon")):
        print("⚠️ Falta tu razón, en una o dos frases.")
        bien = False
    if bien:
        print("✅ Tu predicción está completa. La compruebas en la sección 4.2.")
    return bien


def revisar_k(k, datos: dict) -> int | None:
    if k not in datos["k_opciones"]:
        print(f"❌ K debe ser {', '.join(str(x) for x in datos['k_opciones'][:-1])} o {datos['k_opciones'][-1]}: "
              "son las opciones grabadas.")
        return None
    print(f"✅ La búsqueda trae {k} {'fragmento' if k == 1 else 'fragmentos'} por consulta.")
    return k


def revisar_memoria(activa, que_guarda) -> bool:
    if activa not in (True, False):
        print("❌ MEMORIA_ACTIVA debe ser True o False, sin comillas.")
        return False
    if que_guarda not in ("lo_que_cuenta_el_equipo", "tambien_los_documentos"):
        print("❌ QUE_GUARDA debe ser «lo_que_cuenta_el_equipo» o «tambien_los_documentos».")
        return False
    print("✅ " + ("Memoria activa: " + ("guarda solo lo que cuenta el equipo." if que_guarda == "lo_que_cuenta_el_equipo"
                                        else "guarda también lo que traen los documentos.") if activa
                  else "Sin memoria de largo plazo: el agente no tiene dónde guardar."))
    return True


def _huella(caso_id: str, valor: str) -> str:
    import hashlib

    return hashlib.sha256(f"{caso_id}:{normalizar(valor)}".encode("utf-8")).hexdigest()[:12]


def armar_casos_casa_6B(datos: dict, mis_preguntas) -> list[dict]:
    """Tus cuatro casos del banco: tres con su documento y una sin respuesta. Revisa cada fila, sin revelar la respuesta."""
    banco = {b["caso_id"]: b for b in datos["banco"]}
    casos = []
    if not isinstance(mis_preguntas, list) or not mis_preguntas:
        print("❌ MIS_PREGUNTAS debe ser una lista de cuatro casos, como en el esqueleto.")
        return casos
    for i, c in enumerate(mis_preguntas, 1):
        if not isinstance(c, dict):
            print(f"❌ El caso {i} no es un diccionario.")
            continue
        caso_id = normalizar_id(c.get("caso_id"))
        b = banco.get(caso_id)
        if b is None:
            print(f"❌ El caso {i}: «{c.get('caso_id')}» no está en el banco. Elige uno de: {', '.join(banco)}.")
            continue
        documento = str(c.get("documento") or "").strip()
        respuesta = c.get("respuesta")
        if _vacio(documento) or _vacio(respuesta):
            print(f"⚠️ {caso_id}: escribe el documento esperado (o «ninguno») y la respuesta esperada.")
            continue
        sin = documento.lower() in ("ninguno", "none")
        if "documentos" in b:
            esperado_doc = b["documentos"][0] if b["documentos"] else "ninguno"
            ok_doc = (sin and not b["documentos"]) or documento in b["documentos"]
        else:
            ok_doc = _huella(caso_id, documento) in b.get("huellas_documento", [])
        if not ok_doc:
            print(f"⚠️ {caso_id}: revisa el documento esperado. Busca la pregunta en la documentación de la sección 2.")
        tipo = c.get("tipo_prueba")
        if tipo not in ("funcionamiento", "robustez"):
            print(f"⚠️ {caso_id}: tipo_prueba debe ser «funcionamiento» o «robustez».")
        casos.append({"caso_id": caso_id, "etapa": "abstencion" if sin else "cita", "entrada": b["pregunta"],
                      "esperado": "ninguno" if sin else documento, "respuesta": str(respuesta), "sin_respuesta": sin,
                      "tipo_prueba": tipo if tipo in ("funcionamiento", "robustez") else "funcionamiento", "origen": "tuya"})
    con = sum(1 for c in casos if not c["sin_respuesta"])
    sin = sum(1 for c in casos if c["sin_respuesta"])
    if con < 3 or sin < 1:
        print(f"⚠️ El trabajo pide tres preguntas con respuesta y una sin respuesta. Tienes {con} y {sin}.")
    elif casos:
        print(f"✅ {plural(len(casos), 'caso listo', 'casos listos')}: {con} con respuesta y {sin} sin respuesta.")
    return casos


def correr_casos_casa_6B(casos: list[dict], agente, indice, config, modelo, k: int = 3, intentos: int = 2):
    """Tus casos: la recuperación, sin modelo, y la respuesta del agente, revisada con lo que escribiste."""
    from .traza import correr_agente

    if not casos:
        vacia = tabla([])
        vacia.attrs["si_vacia"] = "No hay casos que correr: revisa los avisos de arriba."
        return vacia, {}
    rec = probar_recuperacion(indice, [{"caso_id": c["caso_id"], "entrada": c["entrada"], "esperado": c["esperado"]}
                                       for c in casos], k)
    filas, trazas = [], {}
    for c in casos:
        r = rec[rec["caso_id"] == c["caso_id"]].iloc[0]
        if not c["sin_respuesta"]:  # sin documento esperado, la recuperación no aplica: la abstención la prueba el modelo
            filas.append(fila_resultado(LAB, c["caso_id"], "recuperacion", c["tipo_prueba"], c["esperado"], r["recuperados"],
                                        r["resultado"] == "pasa", r["razon_fallo"], variante=f"k={k} · sin modelo"))
        for intento in range(1, intentos + 1):
            t = correr_agente(agente, c["entrada"], config, modelo, caso_id=c["caso_id"], intento=intento)
            trazas[(c["caso_id"], intento)] = t
            texto = t.respuesta
            if c["sin_respuesta"]:
                pasa = bool(texto) and se_abstiene(texto)
                razon = "" if pasa else (t.error or "responde como si la documentación trajera el dato")
            else:
                cita = c["esperado"] in citados(texto)
                dato = all(contiene_dato(texto, alt.strip()) for alt in c["respuesta"].split(";") if alt.strip())
                pasa = bool(texto) and cita and dato
                razon = "" if pasa else (t.error or ("no trae tu respuesta esperada" if not dato else
                                                     f"no cita {c['esperado']}"))
            filas.append(fila_resultado(LAB, c["caso_id"], c["etapa"], c["tipo_prueba"],
                                        "dice que no lo sabe, sin inventar" if c["sin_respuesta"] else
                                        f"{c['respuesta']} [{c['esperado']}]",
                                        texto or t.error or "", pasa, razon, variante=f"k={k}", traza=t, intento=intento))
    return tabla(filas), trazas


def comprobar_entrega_6B(datos_entrega=None, config=None, prediccion=None, k=None, resultados=None, memoria=None,
                         memoria_envenenada=None, casos_casa=None, resultados_casa=None, declaracion_ia=None) -> bool:
    from .entrega import mostrar_comprobacion

    partes = []
    nombres = (datos_entrega or {}).get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "Datos de la entrega: tu nombre"))
    pred = isinstance(prediccion, dict) and prediccion.get("k=1") in (True, False) and not _vacio(prediccion.get("razon"))
    partes.append(("listo" if pred else "falta", "Ejercicio 1: tu predicción sobre k"))
    partes.append(("listo" if k in (1, 3, 5) else "falta", "Ejercicio 2: tu k, con sus pruebas"))
    partes.append(("listo" if memoria and memoria_envenenada else "falta",
                   "Ejercicio 3: tu memoria, con sus dos conversaciones y la prueba del documento"))
    etapas = set(resultados["etapa"]) if isinstance(resultados, pd.DataFrame) and not resultados.empty else set()
    partes.append(("listo" if set(ETAPAS_6B) <= etapas else "falta", "Las pruebas de las cuatro etapas"))
    tuyos = [c for c in (casos_casa or []) if isinstance(c, dict)]
    con = sum(1 for c in tuyos if not c.get("sin_respuesta"))
    sin = sum(1 for c in tuyos if c.get("sin_respuesta"))
    corridos = isinstance(resultados_casa, pd.DataFrame) and not resultados_casa.empty
    estado = "listo" if con >= 3 and sin >= 1 and corridos else "revisa" if tuyos else "falta"
    partes.append((estado, "Para casa: tres preguntas con su documento y una sin respuesta, corridas"))
    decl = isinstance(declaracion_ia, dict) and declaracion_ia.get("usaste_asistentes") in (True, False)
    partes.append(("listo" if decl else "falta", "La declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
