"""Lo propio de la plantilla de la capa 3: el esqueleto del grafo de tu proyecto y sus pruebas.

La plantilla trae un ejemplo que corre de principio a fin: el triaje de FotoNube, con un paso agente.
Tu grupo cambia el estado, las herramientas, los nodos, el grafo y los casos. Las pruebas ya vienen escritas:
- cada nodo, solo y con entradas fijas (grafo.nodes["nombre"].invoke, Anexo J.4);
- la ruta esperada en cada caso;
- la condición de parada, con un agente que entra en bucle;
- un caso que no necesita herramientas.
Cada prueba queda en la tabla de resultados, con las columnas del Anexo J.7 que usa la capa.
"""
import html
import json
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .grabadora import ModeloGrabador
from .modelo_grabado import SinGrabacion
from .pruebas import _vacio, normalizar, plural
from .precios import costo_usd
from .resultados import fila_resultado, mostrar_tabla, tabla
from .traza import MOTIVOS, Medidor, contexto_intento, correr_agente, correr_grafo, invocar_nodo


def cargar_plantilla(carpeta=None) -> dict:
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "plantilla_capa3.json").read_text(encoding="utf-8"))


def ruta_de(texto) -> list[str]:
    """«clasificar, investigar, responder» o una lista: los nodos de una ruta, en orden."""
    if isinstance(texto, (list, tuple)):
        return [str(x).strip() for x in texto if str(x).strip()]
    return [x.strip() for x in str(texto or "").replace("→", ",").split(",") if x.strip()]


def revisar_casos(casos) -> tuple[list[dict], list[str]]:
    """Revisa la tabla de casos (Anexo J.9): cada fila con caso_id, etapa, entrada, esperado y tipo_prueba."""
    listos, avisos = [], []
    etapas = ("ruta", "sin_herramientas")
    for i, c in enumerate(casos or [], start=1):
        if not isinstance(c, dict):
            avisos.append(f"Fila {i}: escribe un diccionario.")
            continue
        faltan = [k for k in ("caso_id", "etapa", "entrada", "esperado", "tipo_prueba") if _vacio(c.get(k))]
        if faltan:
            avisos.append(f"Fila {i} ({c.get('caso_id', 'sin código')}): falta {', '.join(faltan)}.")
            continue
        if c["etapa"] not in etapas:
            avisos.append(f"{c['caso_id']}: la etapa debe ser \"ruta\" o \"sin_herramientas\".")
            continue
        if c["tipo_prueba"] not in ("funcionamiento", "robustez"):
            avisos.append(f"{c['caso_id']}: tipo_prueba debe ser \"funcionamiento\" o \"robustez\".")
            continue
        listos.append(dict(c))
    print(f"Casos listos: {len(listos)} de {len(casos or [])}.")
    for a in avisos:
        print("  •", a)
    return listos, avisos


def probar_nodos(grafo, pruebas, config, modelo, forma: str = "flujo") -> pd.DataFrame:
    """Cada nodo, solo y con una entrada fija. Pasa si el campo trae el valor esperado (se busca dentro del texto)."""
    filas = []
    for i, p in enumerate(pruebas or [], start=1):
        nodo, campo, esperado = p.get("nodo"), p.get("campo"), p.get("esperado")
        caso_id = p.get("caso_id") or f"N-{i:02d}"
        if nodo not in grafo.nodes:
            filas.append(fila_resultado("capa3", caso_id, str(nodo), p.get("tipo_prueba", "funcionamiento"),
                                        esperado, "", False, f"el grafo no tiene un nodo «{nodo}»", forma=forma))
            continue
        medidor = Medidor()
        try:
            with contexto_intento(modelo, 1):
                salida = invocar_nodo(grafo, nodo, dict(p.get("entrada") or {}), medidor)
            obtenido = (salida or {}).get(campo)
            pasa = obtenido is not None and normalizar(str(esperado)) in normalizar(str(obtenido))
            razon = "" if pasa else f"el campo «{campo}» no trae «{esperado}»"
        except SinGrabacion as e:
            obtenido, pasa, razon = "", False, str(e)
        except Exception as e:  # noqa: BLE001 — el error queda en la tabla
            obtenido, pasa, razon = "", False, f"{type(e).__name__}: {e}"
        entrada_t = sum(m["tokens_entrada"] for m in medidor.llamadas)
        salida_t = sum(m["tokens_salida"] for m in medidor.llamadas)
        filas.append(fila_resultado("capa3", caso_id, str(nodo), p.get("tipo_prueba", "funcionamiento"),
                                    f"{campo}: {esperado}", f"{campo}: {obtenido}", pasa, razon, forma=forma,
                                    modo=config.modo, modelo=config.nombre_modelo, tokens_entrada=entrada_t,
                                    tokens_salida=salida_t, costo_usd=costo_usd(config.nombre_modelo, entrada_t, salida_t),
                                    latencia_s=sum(m["latencia_s"] for m in medidor.llamadas), pasos=1,
                                    llamadas_herramientas=len(medidor.herramientas)))
    return tabla(filas)


def probar_rutas(grafo, casos: list[dict], config, modelo, campo_entrada: str = "reporte",
                 forma: str = "flujo", campo_escalar: str | None = "escalar") -> tuple[pd.DataFrame, dict]:
    """Corre cada caso y compara la ruta con la esperada. El caso sin herramientas también revisa que no las use.

    campo_escalar es el campo del estado que marca un caso que pasa a una persona: cuenta como intervención humana.
    """
    filas, trazas = [], {}
    for c in casos:
        t = correr_grafo(grafo, {campo_entrada: c["entrada"]}, config, modelo, caso_id=c["caso_id"])
        trazas[c["caso_id"]] = t
        esperada = ruta_de(c["esperado"])
        pasa = t.termino and t.nodos == esperada
        razon = "" if pasa else (t.error or f"siguió la ruta {' → '.join(t.nodos)}")
        intervencion = 1 if campo_escalar and (t.estado_final or {}).get(campo_escalar) else 0
        filas.append(fila_resultado("capa3", c["caso_id"], "ruta", c["tipo_prueba"], " → ".join(esperada),
                                    " → ".join(t.nodos), pasa, razon, forma=forma, traza=t,
                                    intervenciones_humanas=intervencion))
        if c["etapa"] == "sin_herramientas":
            sin = t.termino and t.llamadas_herramientas == 0
            razon = ("usó herramientas en un caso que no las necesita" if t.termino
                     else f"la corrida no terminó: {t.error or MOTIVOS.get(t.motivo, t.motivo)}")
            filas.append(fila_resultado("capa3", c["caso_id"], "sin_herramientas", c["tipo_prueba"], "ninguna herramienta",
                                        plural(t.llamadas_herramientas, "herramienta", "herramientas"), sin, razon,
                                        forma=forma, traza=t))
    return tabla(filas), trazas


def probar_parada(agente, caso: dict, limite: int, config, modelo, forma: str = "flujo") -> tuple[pd.DataFrame, object]:
    """La condición de parada: el agente termina con una respuesta, o el límite lo detiene y lo reporta."""
    t = correr_agente(agente, caso["entrada"], config, modelo, caso_id=caso["caso_id"])
    entro = t.llamadas_herramientas > 0
    pasa = entro and (t.motivo == "limite" or t.termino) and t.llamadas_modelo <= limite
    razon = ("el caso no entró al ciclo: el agente no llamó a ninguna herramienta" if not entro
             else "ni terminó ni lo detuvo el límite")
    fila = fila_resultado("capa3", caso["caso_id"], "parada", "robustez",
                          f"entra al ciclo, y termina o el límite lo detiene a las {limite} llamadas al modelo",
                          f"{t.llamadas_modelo} llamadas · {plural(t.llamadas_herramientas, 'herramienta', 'herramientas')} · "
                          f"{MOTIVOS.get(t.motivo, t.motivo)}", pasa, razon, variante=f"run_limit={limite}", forma=forma, traza=t)
    return tabla([fila]), t


def mostrar_ficha_nodos(nodos) -> None:
    """La tabla de los nodos para la sección 3 de la ficha (Anexo J.2): lista para copiar."""
    columnas = {"etapa": "Etapa", "recibe": "Qué recibe", "entrega": "Qué debe entregar",
                "criterio": "Criterio de aceptación", "fallo": "Cómo se ve un fallo"}
    filas = []
    for n in nodos or []:
        if isinstance(n, dict):
            filas.append({v: n.get(k, "") for k, v in columnas.items()})
    if not filas:
        print("Llena la lista FICHA_NODOS: una fila por nodo o por decisión de ruta.")
        return
    display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))
    vacias = [f["Etapa"] for f in filas if any(_vacio(v) for v in f.values())]
    if vacias:
        print("Quedan campos vacíos en: " + ", ".join(str(v) for v in vacias))


def guardar_grabaciones(modelo, carpeta="grabaciones", nombre: str = "mi_proyecto.json") -> None:
    """En el modo «grabar», guarda las respuestas de esta corrida para trabajar después sin gastar.

    La grabadora ya guarda cada respuesta al momento. Esta celda las guarda otra vez y cuenta cuántas son.
    """
    if not isinstance(modelo, ModeloGrabador):
        print("Este notebook no está en el modo «grabar»: no hay respuestas nuevas para guardar.")
        return
    ruta = modelo.guardar(Path(carpeta) / nombre, laboratorio="capa3")
    print(f"✅ Guardé {plural(modelo.cuantas(), 'respuesta', 'respuestas')} en «{ruta}». "
          "La próxima vez, usa MODO = \"grabado\".")
