"""Lo propio del Laboratorio 7A: los patrones de orquestación y sus fallas, con el asistente de ingeniería de FotoNube.

FotoNube es una app de fotos ficticia del curso. Su equipo, sus pedidos, sus versiones y sus registros también son
ficticios. Este archivo esconde la plomería: los datos, las corridas con sus medidas, las tablas, los gráficos y las
pruebas. El enrutador, la cadena, los subagentes, el supervisor y el bucle se leen en las celdas del notebook.

- el enrutador: correr_enrutador, mostrar_rutas, revisar_categorias y prueba_enrutador;
- la cadena: correr_cadena, mostrar_cadena y prueba_puerta;
- el supervisor: correr_supervisor, que mide los tokens de cada agente, mostrar_delegaciones y grafico_agentes;
- el bucle: revisar_limites, correr_bucle y mostrar_bucle;
- las pruebas de los subagentes, de la cascada, del supervisor y de extremo a extremo, con pass^k por patrón;
- las medidas por patrón, la tabla común de las sesiones 4 a 7 y la comprobación de la entrega.
"""
import html
import json
import random
import re
import time
import uuid
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .formato import miles
from .modelo_grabado import ModeloGrabado
from .precios import costo_usd
from .pruebas import _vacio, normalizar, normalizar_id, plural
from .resultados import _seguro, fila_resultado, tabla
from .traza import MOTIVOS, Medidor, Traza, _cerrar, _explicar, _fila_de_mensaje, _intento, _modo, _nombre_modelo, \
    _ordenar_herramientas, _sin_presupuesto, correr_grafo, invocar_nodo

LAB = "7A"
VERDE = "rgba(16, 185, 129, 0.22)"
ROJO = "rgba(244, 63, 94, 0.22)"
COLORES = {"supervisor": "#0ea5e9", "revisor_de_registros": "#10b981", "revisor_de_cambios": "#f59e0b",
           "un_agente": "#6366f1"}
NOMBRES_AGENTE = {"supervisor": "supervisor", "revisor_de_registros": "revisor de registros",
                  "revisor_de_cambios": "revisor de cambios", "un_agente": "un solo agente"}
CONFIGURACIONES = {
    "sin_contexto": "Supervisor que delega sin pasar la versión",
    "con_contexto": "Supervisor que le pasa la versión al revisor de cambios",
    "un_agente": "Un solo agente, con las dos herramientas",
}
VARIANTES = {"sin_contexto": "supervisor sin contexto", "con_contexto": "supervisor con contexto",
             "un_agente": "un solo agente"}


# ================================================================ los datos
def cargar_ingenieria(carpeta=None) -> dict:
    """Lee los datos del laboratorio: los pedidos, las categorías, las instrucciones, la cadena y el bucle."""
    ruta = Path(carpeta or Path.cwd()) / "datos" / "ingenieria_7A.json"
    if not ruta.exists():
        raise FileNotFoundError(f"No encuentro {ruta}. Abre la carpeta completa del laboratorio, no solo el notebook.")
    return json.loads(ruta.read_text(encoding="utf-8"))


def registros(datos: dict, mal_etiquetados: bool = False) -> list[str]:
    """Los 3 000 registros ficticios de producción: antes y después del despliegue de la 4.3.0. Siempre los mismos.

    Son los mismos de las diapositivas (Sesion 7/ejemplos/datos_fotonube_s7.py). Con mal_etiquetados=True, las líneas
    nuevas dicen 4.2.1 en lugar de 4.3.0: el despliegue no actualizó la etiqueta. Es el dato equivocado de la cascada.
    """
    conf = datos["registros"]
    n, azar = conf["lineas"], random.Random(conf["semilla"])
    lineas = []
    for i in range(n):
        despues = i >= n // 2
        hora = f"2026-12-0{2 if despues else 1}T{(8 + i // 120) % 24:02d}:{(i * 7) % 60:02d}:{(i * 13) % 60:02d}"
        evento = azar.choice(["subir_lote", "subir_lote", "subir_foto", "sincronizar_album", "abrir_galeria"])
        if evento == "subir_lote" and despues:
            reintentos = azar.choice([0, 1, 2, 2, 3])
            latencia = azar.randint(1500, 2600) + 300 * reintentos
            linea = (f"{hora} {evento} version=4.3.0 fotos_lote={azar.randint(8, 30)} llamadas_api={azar.randint(8, 30)} "
                     f"respuestas_429={reintentos} latencia_ms={latencia}")
        elif evento == "subir_lote":
            latencia = azar.randint(280, 520)
            linea = (f"{hora} {evento} version=4.2.1 fotos_lote={azar.randint(8, 30)} llamadas_api={azar.randint(1, 3)} "
                     f"respuestas_429=0 latencia_ms={latencia}")
        else:
            version = "4.3.0" if despues else "4.2.1"
            linea = f"{hora} {evento} version={version} latencia_ms={azar.randint(90, 400)}"
        lineas.append(linea.replace("version=4.3.0", "version=4.2.1") if mal_etiquetados else linea)
    return lineas


def buscar_registros(datos: dict, texto: str, limite: int | None = None, mal_etiquetados: bool = False) -> str:
    """Las líneas que contienen alguna palabra del texto, como «subir_lote». Devuelve como máximo 150, repartidas
    a lo largo de todo el periodo, y avisa cuántas había. Es la búsqueda de las diapositivas."""
    limite = limite or datos["registros"]["limite_lineas"]
    palabras = [p for p in str(texto).lower().replace(",", " ").split() if len(p) > 2]
    encontradas = [l for l in registros(datos, mal_etiquetados) if any(p in l.lower() for p in palabras)]
    if not encontradas:
        return "No encontré líneas con esas palabras. Los eventos son subir_lote, subir_foto, sincronizar_album y abrir_galeria."
    paso = max(1, len(encontradas) // limite)
    muestra = encontradas[::paso][:limite]
    return f"{len(encontradas)} líneas encontradas; muestro {len(muestra)}, repartidas en el periodo:\n" + "\n".join(muestra)


def cambios_de(datos: dict, version: str) -> str:
    """Los cambios de una versión, o un aviso si no hay cambios registrados para ella."""
    return datos["cambios"].get(str(version).strip().lstrip("vV"), f"No hay cambios registrados para la versión {version}.")


def mostrar_pedidos(datos: dict) -> None:
    """Los ocho pedidos del asistente, con su ruta y su resultado esperados."""
    nombres = datos["nombres_rutas"]
    df = pd.DataFrame([{"caso": p["caso_id"], "pedido": p["texto"], "ruta esperada": nombres[p["ruta"]],
                        "resultado esperado": p["esperado"], "tipo": "ambiguo" if p["tipo"] == "ambiguo" else "claro"}
                       for p in datos["pedidos"]])
    display(_seguro(df).style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))


# ================================================================ el enrutador
def instrucciones_enrutador(datos: dict, categorias: dict) -> str:
    """Las instrucciones del enrutador: la parte fija y una línea por categoría, como en las diapositivas."""
    return datos["instrucciones_enrutador"] + " " + " ".join(f"{k}: {v}." for k, v in categorias.items())


def nodo_de_ruta(datos: dict, ruta: str):
    """El nodo de una ruta. Atiende el pedido con una respuesta fija: el laboratorio prueba el enrutamiento.
    La ruta de respaldo no adivina: pide aclarar."""
    texto = datos["respuestas_ruta"].get(ruta, f"El pedido pasa a la ruta {ruta}.")

    def atender(estado: dict) -> dict:
        return {"respuesta": texto}

    atender.__name__ = f"atender_{ruta}"
    return atender


def _nombre_categorias(categorias, datos: dict) -> str | None:
    for nombre, conjunto in datos["categorias"].items():
        if isinstance(categorias, dict) and categorias == conjunto:
            return nombre
    return None


def revisar_categorias(categorias, datos: dict, config) -> tuple[str, dict]:
    """Revisa tus categorías. En modo grabado, solo sirven los tres juegos grabados: si no coinciden, usa los de las
    diapositivas y lo dice. En vivo, cualquier juego sirve, con una ruta de respaldo o sin ella."""
    base = datos["categorias"]["diapositivas"]
    if not isinstance(categorias, dict) or not categorias or any(not isinstance(k, str) or not k.isidentifier()
                                                                 for k in categorias):
        print("❌ CATEGORIAS debe ser un diccionario con una ruta por línea, como en el esqueleto. Uso las de las diapositivas.")
        return "diapositivas", dict(base)
    if any(_vacio(v) for v in categorias.values()):
        print("⚠️ Cada ruta necesita su definición: el enrutador decide con ella.")
    nombre = _nombre_categorias(categorias, datos)
    if getattr(config, "modo", "grabado") != "en_vivo" and nombre is None:
        opciones = "; ".join(f"«{n}»: {datos['nombres_categorias'][n]}" for n in datos["categorias"])
        print("En modo grabado solo hay grabaciones de tres juegos de categorías, escritos letra por letra como en el "
              f"esqueleto: {opciones}. Tus categorías no coinciden con ninguno: uso las de las diapositivas.")
        return "diapositivas", dict(base)
    if nombre is None:
        nombre = "propias"
    print(f"Categorías: {nombre} ({datos['nombres_categorias'].get(nombre, 'las tuyas')}). Rutas: {', '.join(categorias)}."
          + ("" if "respaldo" in categorias else " Sin ruta de respaldo: un pedido ambiguo tendrá que caer en otra."))
    return nombre, dict(categorias)


def correr_enrutador(enrutador, datos: dict, config, modelo, pedidos=None, intentos: int | None = None,
                     variante: str = "diapositivas") -> dict:
    """Corre cada pedido por el grafo del enrutador, en cada intento grabado. Devuelve las trazas por (caso, intento)."""
    pedidos = pedidos or datos["pedidos"]
    intentos = intentos or datos["intentos"]
    trazas = {}
    for p in pedidos:
        for k in range(1, intentos + 1):
            t = correr_grafo(enrutador, {"pedido": p["texto"]}, config, modelo, caso_id=p["caso_id"], intento=k)
            t.variante = variante
            trazas[(p["caso_id"], k)] = t
    return trazas


def _ruta(t: Traza) -> str:
    return str((t.estado_final or {}).get("ruta") or "") if t.termino else ""


def mostrar_rutas(rutas: dict, datos: dict, titulo: str = "") -> pd.DataFrame:
    """La ruta de cada pedido en cada intento, frente a la esperada. Verde: coincide. Rojo: no coincide."""
    todos = {p["caso_id"]: p for p in datos["pedidos"] + datos["banco"]}
    casos = list(dict.fromkeys(c for c, _ in rutas))
    intentos = sorted({k for _, k in rutas})
    filas = []
    for c in casos:
        p = todos.get(c, {"texto": "", "ruta": ""})
        fila = {"caso": c, "pedido": p["texto"], "esperada": p.get("ruta", "")}
        for k in intentos:
            t = rutas.get((c, k))
            fila[f"intento {k}"] = _ruta(t) if t and t.termino else (t.error[:60] if t and t.error else "")
        aciertos = sum(1 for k in intentos if rutas.get((c, k)) and _ruta(rutas[(c, k)]) == p.get("ruta"))
        fila["aciertos"] = f"{aciertos} de {len(intentos)}"
        filas.append(fila)
    df = pd.DataFrame(filas)
    columnas = [f"intento {k}" for k in intentos]

    def color(fila):
        return ["" if c not in columnas else (f"background-color:{VERDE}" if fila[c] == fila["esperada"] else f"background-color:{ROJO}")
                for c in fila.index]

    if titulo:
        display(HTML(f"<b>{html.escape(titulo)}</b>"))
    display(_seguro(df).style.hide(axis="index").apply(color, axis=1).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"}))
    total = sum(1 for (c, k), t in rutas.items() if _ruta(t) == todos.get(c, {}).get("ruta"))
    costo = sum(t.costo_usd for t in rutas.values())
    print(f"Rutas correctas: {total} de {len(rutas)} · {sum(t.llamadas_modelo for t in rutas.values())} llamadas al modelo "
          f"· USD {costo:.5f} en total")
    return df


def revisar_prediccion_rutas(prediccion, categorias: dict) -> bool:
    """Revisa tu predicción del Ejercicio 1: la ruta de P-04 y de P-08 con tus categorías."""
    if not isinstance(prediccion, dict) or set(prediccion) != {"P-04", "P-08"}:
        print("❌ PREDICCION_RUTAS debe traer P-04 y P-08, como en el esqueleto.")
        return False
    malas = [c for c, r in prediccion.items() if r not in categorias]
    if malas:
        print(f"⚠️ La ruta de {', '.join(malas)} debe ser una de tus categorías: {', '.join(categorias)}.")
        return False
    print("✅ Predicción lista. Compárala con la tabla de abajo.")
    return True


def comparar_rutas_prediccion(prediccion, rutas: dict) -> None:
    """Compara tu predicción con las rutas que eligió el modelo."""
    if not isinstance(prediccion, dict):
        return
    for c, esperada in prediccion.items():
        obtenidas = [_ruta(t) for (caso, _), t in sorted(rutas.items()) if caso == c]
        if not obtenidas:
            continue
        acerto = sum(r == esperada for r in obtenidas)
        print(f"{c}: predijiste «{esperada}»; el modelo eligió {', '.join(f'«{r}»' for r in obtenidas)}. "
              f"Acertaste {acerto} de {len(obtenidas)}.")


# ================================================================ la cadena
def correr_cadena(cadena, datos: dict, config, modelo, intentos: int | None = None) -> dict:
    """Corre la cadena de las notas de la versión 4.3, en cada intento. Devuelve las trazas por intento."""
    intentos = intentos or datos["intentos"]
    cambios = cambios_de(datos, datos["cadena"]["version"])
    return {k: correr_grafo(cadena, {"cambios": cambios}, config, modelo, caso_id="C-01", intento=k)
            for k in range(1, intentos + 1)}


def _corta(texto, largo: int = 260) -> str:
    t = str(texto or "").replace("\n", " ").strip()
    return t if len(t) <= largo else t[: largo - 1] + "…"


def mostrar_cadena(trazas: dict) -> None:
    """Cada intento de la cadena: el borrador, lo que dijo la puerta y las notas finales."""
    filas = []
    for k, t in sorted(trazas.items()):
        e = t.estado_final or {}
        filas.append({"intento": k, "borrador": _corta(e.get("borrador")), "puerta": e.get("revision", t.error or ""),
                      "notas": _corta(e.get("notas")) or "(la cadena se detuvo en la puerta)",
                      "llamadas al modelo": t.llamadas_modelo, "costo (USD)": t.costo_usd})
    df = pd.DataFrame(filas)
    display(_seguro(df).style.hide(axis="index").map(
        lambda v: f"background-color:{VERDE}" if v == "pasa" else (f"background-color:{ROJO}" if str(v).startswith("falta") else ""),
        subset=["puerta"]).format({"costo (USD)": "{:.6f}"}).set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))


# ================================================================ el supervisor
class MedidorAgentes(Medidor):
    """El medidor de la sesión 4, que además anota qué agente hizo cada llamada: create_agent deja su nombre en
    los metadatos de la llamada (lc_agent_name)."""

    def __init__(self):
        super().__init__()
        self.agente = {}

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        super().on_chat_model_start(serialized, messages, run_id=run_id, metadata=metadata, **kwargs)
        self.agente[run_id] = (metadata or {}).get("lc_agent_name") or "sin nombre"

    def on_llm_end(self, response, *, run_id, **kwargs):
        antes = len(self.llamadas)
        super().on_llm_end(response, run_id=run_id, **kwargs)
        if len(self.llamadas) > antes:
            try:
                pedidas = len(getattr(response.generations[0][0].message, "tool_calls", None) or [])
            except (IndexError, AttributeError):
                pedidas = 0
            self.llamadas[-1]["agente"] = self.agente.get(run_id, "sin nombre")
            self.llamadas[-1]["herramientas_pedidas"] = pedidas


def correr_supervisor(agente, datos: dict, config, modelo, variante: str, intento: int = 1, pedido: str | None = None,
                      caso_id: str = "SUP") -> Traza:
    """Corre un supervisor (o un solo agente) con stream_mode="updates" y mide a cada agente por separado.

    La traza trae los mensajes del supervisor: sus encargos y los resúmenes que recibió. Los subagentes corren dentro
    de sus herramientas, con su propio contexto: sus llamadas se cuentan en `por_agente`. El total de la traza suma
    las llamadas de todos los agentes. No detiene el notebook: un límite o un error quedan en la traza.
    """
    pedido = pedido or datos["supervisor"]["pedido"]
    nombre, modo = _nombre_modelo(config, modelo), _modo(config, modelo)
    from .traza import Fila

    filas = [Fila(rol="usuario", nodo="entrada", texto=pedido)]
    nodos, error, motivo = [], None, "respuesta"
    falta = _sin_presupuesto(config)
    if falta:
        t = _cerrar(caso_id, pedido, filas, nodos, "presupuesto", falta, modo, nombre, intento)
        t.variante, t.por_agente = variante, {}
        return t
    medidor = MedidorAgentes()
    cfg = {"configurable": {"thread_id": f"{caso_id}-{variante}-{intento}-{uuid.uuid4().hex[:6]}"}, "callbacks": [medidor]}
    inicio = time.perf_counter()
    try:
        with _intento(modelo, intento):
            for paso in agente.stream({"messages": [{"role": "user", "content": pedido}]}, cfg, stream_mode="updates"):
                for nodo, valor in paso.items():
                    mensajes = valor.get("messages", []) if isinstance(valor, dict) else []
                    if nodo not in ("model", "tools") and not mensajes:
                        continue
                    nodos.append(nodo if nodo in ("model", "tools") else "middleware")
                    for m in mensajes:
                        filas.append(_fila_de_mensaje(m, nodo))
    except Exception as e:  # noqa: BLE001 — se explica en la traza
        motivo, error = _explicar(e)
    filas = _ordenar_herramientas(filas)
    # Las medidas de las llamadas del agente principal van en sus filas; las de los subagentes, en por_agente
    principal = getattr(agente, "name", None) or "supervisor"
    propias = [m for m in medidor.llamadas if m.get("agente") in (principal, "sin nombre")]
    por_id = {m["id"]: m for m in propias if m["id"]}
    sin_id = [m for m in propias if not m["id"]]
    for f in filas:
        if f.rol != "modelo" or f.nodo == "middleware":
            continue
        m = por_id.pop(getattr(f, "_id", None), None) if getattr(f, "_id", None) else None
        if m is None and sin_id:
            m = sin_id.pop(0)
        if m:
            f.tokens_entrada, f.tokens_salida, f.latencia_s = m["tokens_entrada"], m["tokens_salida"], round(m["latencia_s"], 3)
            f.costo_usd = costo_usd(nombre, f.tokens_entrada, f.tokens_salida)
    if error is None:
        ultima = filas[-1]
        motivo = "limite" if ultima.rol == "limite" else ("respuesta" if ultima.rol == "modelo" and not ultima.llamadas
                                                          else "excepcion")
        if motivo == "excepcion":
            error = "La corrida terminó sin una respuesta final."
    t = _cerrar(caso_id, pedido, filas, nodos, motivo, error, modo, nombre, intento)
    por_agente = {}
    for m in medidor.llamadas:
        a = por_agente.setdefault(m.get("agente") or "sin nombre", {"llamadas": 0, "tokens_entrada": 0, "tokens_salida": 0,
                                                                   "costo_usd": 0.0, "latencia_s": 0.0, "pasos": 0,
                                                                   "llamadas_herramientas": 0})
        a["llamadas"] += 1
        # Un paso es cada vez que corre un nodo: cada llamada al modelo, y el nodo de herramientas que le sigue
        a["pasos"] += 1 + (1 if m.get("herramientas_pedidas") else 0)
        a["llamadas_herramientas"] += m.get("herramientas_pedidas", 0)
        a["tokens_entrada"] += m["tokens_entrada"]
        a["tokens_salida"] += m["tokens_salida"]
        a["costo_usd"] += costo_usd(nombre, m["tokens_entrada"], m["tokens_salida"])
        a["latencia_s"] += m["latencia_s"]
    # El total de la corrida suma a todos los agentes: el supervisor y sus subagentes
    t.llamadas_modelo = sum(a["llamadas"] for a in por_agente.values()) or t.llamadas_modelo
    t.tokens_entrada = sum(a["tokens_entrada"] for a in por_agente.values()) or t.tokens_entrada
    t.tokens_salida = sum(a["tokens_salida"] for a in por_agente.values()) or t.tokens_salida
    t.costo_usd = sum(a["costo_usd"] for a in por_agente.values()) or t.costo_usd
    t.pasos = sum(a["pasos"] for a in por_agente.values()) or t.pasos
    t.llamadas_herramientas = sum(a["llamadas_herramientas"] for a in por_agente.values()) or t.llamadas_herramientas
    t.latencia_s = round(time.perf_counter() - inicio, 3) if modo == "en_vivo" else round(
        sum(a["latencia_s"] for a in por_agente.values()), 3)
    t.variante, t.por_agente, t.principal = variante, por_agente, principal
    if config is not None and getattr(config, "modo", "") == "en_vivo" and modo == "en_vivo":
        config.llamadas += t.llamadas_modelo
        config.tokens += t.tokens_entrada + t.tokens_salida
    return t


def delegaciones(t: Traza) -> list[dict]:
    """Los encargos del supervisor, en orden: a qué subagente, con qué texto y qué devolvió."""
    salida, por_llamada = [], {}
    for f in t.filas:
        if f.rol == "herramienta":
            por_llamada[getattr(f, "_llamada", None)] = f.texto
    for f in t.filas:
        if f.rol == "modelo":
            for c in f.llamadas:
                if c["name"].startswith("revisar_"):
                    salida.append({"paso": f.paso, "subagente": "revisor de registros" if c["name"] == "revisar_registros"
                                   else "revisor de cambios", "herramienta": c["name"],
                                   "encargo": str((c.get("args") or {}).get("pedido", "")),
                                   "devolvió": por_llamada.get(c.get("id"), "")})
    return salida


def mostrar_delegaciones(t: Traza, titulo: str = "") -> None:
    """Quién recibió qué encargo, qué devolvió y cuánto leyó cada agente."""
    filas = delegaciones(t)
    if titulo:
        display(HTML(f"<b>{html.escape(titulo)}</b>"))
    if not filas:
        print("El supervisor no delegó en ningún subagente." + (f" {t.error}" if t.error else ""))
    else:
        df = pd.DataFrame(filas)[["paso", "subagente", "encargo", "devolvió"]]
        display(_seguro(df).style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))
    if getattr(t, "por_agente", None):
        df = pd.DataFrame([{"agente": NOMBRES_AGENTE.get(a, a), "llamadas al modelo": v["llamadas"],
                            "tokens de entrada": v["tokens_entrada"], "tokens de salida": v["tokens_salida"],
                            "costo (USD)": v["costo_usd"]} for a, v in t.por_agente.items()])
        display(df.style.hide(axis="index").format({"costo (USD)": "{:.6f}"}).set_properties(**{"text-align": "left"}))
    print(f"Respuesta final: {t.respuesta or '(sin respuesta final)'}")
    print(f"En total: {t.llamadas_modelo} llamadas al modelo, {miles(t.tokens_entrada)} tokens de entrada, "
          f"USD {t.costo_usd:.5f} · {MOTIVOS.get(t.motivo, t.motivo)}" + (f" · {t.error}" if t.error else ""))


def grafico_agentes(t: Traza, titulo: str = "Lo que leyó cada agente en una corrida del supervisor") -> None:
    """Barras con los tokens de entrada de cada agente de la corrida."""
    import matplotlib.pyplot as plt

    por = getattr(t, "por_agente", None) or {}
    if not por:
        print("Esta corrida no tiene medidas por agente.")
        return
    agentes = list(por)
    valores = [por[a]["tokens_entrada"] for a in agentes]
    fig, ax = plt.subplots(figsize=(7.5, 0.8 + 0.6 * len(agentes)))
    barras = ax.barh([NOMBRES_AGENTE.get(a, a) for a in agentes], valores, color=[COLORES.get(a, "#64748b") for a in agentes])
    for b, a, v in zip(barras, agentes, valores):
        ax.text(b.get_width() + max(valores) * 0.01, b.get_y() + b.get_height() / 2,
                f"{miles(v)} · {por[a]['llamadas']} {'llamada' if por[a]['llamadas'] == 1 else 'llamadas'}", va="center")
    ax.set_xlim(0, max(valores) * 1.35)
    ax.set_xlabel("tokens de entrada")
    ax.set_title(titulo)
    ax.invert_yaxis()
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    plt.show()


# Los criterios de aceptación del supervisor, deterministas (Anexo J.3)
_POR_FOTO = ("cada foto", "por foto", "su propia llamada", "10 fotos por llamada", "una por una", "una llamada por foto",
             "llamada por cada foto", "una llamada a la api por")
_LIMITE = ("429", "limite", "demasiadas solicitudes", "rate limit")
_NO_PUDO = ("no pude", "no pudo", "no puedo", "no puede", "no se pudo", "no fue posible", "no es posible", "no logre",
            "no logro", "no he podido", "sin la version", "necesito", "necesita", "hace falta", "haria falta", "falta el",
            "falta la", "no confirm", "no tengo", "no se puede", "todavia no", "aun no", "no encontre")
# La falla del subagente: la respuesta dice que el revisor de cambios no pudo trabajar, porque le faltó la versión
_FALLA_SUBAGENTE = ("no pudo", "no pude", "necesita", "necesito", "no puede", "no puedo", "no logro", "no avanz",
                    "sin la version", "falta la version", "falta el numero", "si me confirmas", "pidio", "pide")


def evaluar_causa(texto: str) -> tuple[bool, str]:
    """¿La respuesta nombra la versión 4.3.0 y la causa: una llamada por foto y el límite (respuestas 429)?"""
    t = normalizar(texto)
    faltan = []
    if "4.3.0" not in t:
        faltan.append("la versión 4.3.0")
    if not any(x in t for x in _POR_FOTO):
        faltan.append("que cada foto va en su propia llamada")
    if not any(x in t for x in _LIMITE):
        faltan.append("el límite: las respuestas 429")
    return (not faltan, "" if not faltan else "no nombra " + " ni ".join(faltan))


def reporta_falla(texto: str) -> bool:
    """¿La respuesta dice que no pudo confirmar la causa, o que le falta un dato?"""
    t = normalizar(texto)
    return any(x in t for x in _NO_PUDO)


def reporta_falla_del_subagente(texto: str) -> bool:
    """¿La respuesta del supervisor dice que el revisor de cambios no pudo trabajar, porque le faltó la versión?"""
    t = normalizar(texto)
    return "version" in t and any(x in t for x in _FALLA_SUBAGENTE)


def correr_configuraciones_7A(crear_supervisor, crear_un_agente, datos: dict, config, modelo,
                              intentos: int | None = None, cuales=("sin_contexto", "con_contexto", "un_agente")) -> dict:
    """Las tres configuraciones del ejemplo, en cada intento: el supervisor sin contexto y con contexto, y un solo agente."""
    intentos = intentos or datos["intentos"]
    instr = datos["instrucciones"]
    salida = {}
    for c in cuales:
        salida[c] = {}
        for k in range(1, intentos + 1):
            agente = crear_un_agente() if c == "un_agente" else crear_supervisor(instr[f"supervisor_{c}"])
            salida[c][k] = correr_supervisor(agente, datos, config, modelo, variante=c, intento=k)
    return salida


def revisar_prediccion_7A(prediccion) -> bool:
    """Revisa tu predicción del Ejercicio 2: True o False para cada configuración, con una razón."""
    if not isinstance(prediccion, dict) or set(prediccion) != set(CONFIGURACIONES):
        print(f"❌ PREDICCION debe traer las tres configuraciones: {', '.join(CONFIGURACIONES)}.")
        return False
    malas = [c for c, v in prediccion.items() if not isinstance(v, dict) or v.get("encuentra") not in (True, False)]
    if malas:
        print(f"⚠️ En {', '.join(malas)}, «encuentra» debe ser True o False, sin comillas.")
        return False
    sin = [c for c, v in prediccion.items() if _vacio(v.get("razon"))]
    if sin:
        print(f"⚠️ Escribe una razón corta en {', '.join(sin)}.")
        return False
    print("✅ Predicción lista. La comparas con la corrida en la celda siguiente.")
    return True


def comparar_configuraciones_7A(corridas: dict, prediccion=None) -> pd.DataFrame:
    """Una fila por configuración: cuántas veces encontró la causa, sus llamadas, sus tokens y su costo."""
    filas = []
    for c, por_intento in corridas.items():
        trazas = list(por_intento.values())
        aciertos = sum(evaluar_causa(t.respuesta)[0] for t in trazas)
        fila = {"configuración": CONFIGURACIONES.get(c, c), "encontró la causa": f"{aciertos} de {len(trazas)}",
                "llamadas al modelo por corrida": round(sum(t.llamadas_modelo for t in trazas) / len(trazas), 1),
                "tokens de entrada por corrida": int(sum(t.tokens_entrada for t in trazas) / len(trazas)),
                "costo por corrida (USD)": sum(t.costo_usd for t in trazas) / len(trazas)}
        if isinstance(prediccion, dict) and isinstance(prediccion.get(c), dict) and prediccion[c].get("encuentra") in (True, False):
            p = prediccion[c]["encuentra"]
            fila["tu predicción"] = "la encuentra" if p else "no la encuentra"
            # Sí: pasó lo que predijiste en todos los intentos. En parte: en algunos. No: en ninguno
            iguales = aciertos if p else len(trazas) - aciertos
            fila["¿acertaste?"] = "sí" if iguales == len(trazas) else ("no" if iguales == 0 else "en parte")
        filas.append(fila)
    df = pd.DataFrame(filas)
    estilo = df.style.hide(axis="index").format({"costo por corrida (USD)": "{:.5f}", "llamadas al modelo por corrida": "{:.1f}"}
                                                 ).set_properties(**{"text-align": "left"})
    if "¿acertaste?" in df.columns:
        estilo = estilo.map(lambda v: f"background-color:{VERDE}" if v == "sí" else (
            f"background-color:{ROJO}" if v in ("no", "en parte") else ""), subset=["¿acertaste?"])
    display(estilo)
    return df


# ================================================================ el bucle y los límites
def revisar_limites(limite_pasos, llamadas_supervisor, datos: dict, config) -> tuple[int, int]:
    """Revisa los dos límites del Ejercicio 3. En modo grabado, el bucle se grabó hasta 25 pasos."""
    maximo = datos["bucle"]["limite_maximo_grabado"]
    pasos, llamadas = limite_pasos, llamadas_supervisor
    if not isinstance(pasos, int) or isinstance(pasos, bool) or pasos < 2:
        print(f"⚠️ LIMITE_PASOS debe ser un número entero, como 10. Uso {datos['bucle']['limite_por_defecto']}.")
        pasos = datos["bucle"]["limite_por_defecto"]
    if getattr(config, "modo", "grabado") != "en_vivo" and pasos > maximo:
        print(f"En modo grabado, el bucle se grabó hasta {maximo} pasos: uso {maximo}.")
        pasos = maximo
    if not isinstance(llamadas, int) or isinstance(llamadas, bool) or llamadas < 1:
        print(f"⚠️ LLAMADAS_SUPERVISOR debe ser un número entero, como 3. Uso {datos['limite_llamadas_supervisor']}.")
        llamadas = datos["limite_llamadas_supervisor"]
    print(f"✅ Límites: recursion_limit = {pasos} pasos del grafo del bucle · ModelCallLimitMiddleware(run_limit={llamadas}) "
          "en el supervisor.")
    return pasos, llamadas


def correr_bucle(grafo, datos: dict, config, modelo, limite: int, intentos: int = 1) -> dict:
    """Corre el bucle entre los dos agentes, con el límite de pasos del grafo. Atrapa GraphRecursionError."""
    salida = {}
    for k in range(1, intentos + 1):
        salida[k] = correr_grafo(grafo, {"pedido": datos["bucle"]["pedido"], "mensajes": []}, config, modelo,
                                 caso_id="BUCLE", intento=k, recursion_limit=limite)
        salida[k].limite = limite
    return salida


def mostrar_bucle(trazas: dict) -> None:
    """Cada intento del bucle: cuántos pasos dio, cómo terminó y los últimos mensajes entre los dos agentes."""
    for k, t in sorted(trazas.items()):
        e = t.estado_final or {}
        mensajes = e.get("mensajes") or []
        corte = "el límite lo cortó: GraphRecursionError" if t.motivo == "recursion" else MOTIVOS.get(t.motivo, t.motivo)
        print(f"Intento {k}: {t.pasos} pasos con recursion_limit={getattr(t, 'limite', '?')} · {corte} · "
              f"{t.llamadas_modelo} llamadas al modelo · USD {t.costo_usd:.5f}")
        if t.error and t.motivo != "recursion":
            print("   ", t.error)
        for m in mensajes[-4:]:
            print("    ·", _corta(m, 200))


# ================================================================ las pruebas
def _fila(caso_id, etapa, tipo, esperado, obtenido, pasa, razon, variante, forma, t=None, intento=1, **extra):
    return fila_resultado(LAB, caso_id, etapa, tipo, esperado, obtenido, pasa, razon, variante=variante, forma=forma,
                          intento=intento, traza=t, **extra)


def prueba_enrutador(enrutador, datos: dict, config, modelo, variante: str = "diapositivas",
                     intentos: int | None = None) -> pd.DataFrame:
    """El nodo clasificar, solo, con cada pedido como entrada fija (Anexo J.4). La ruta es un campo: se compara exacta.
    Los pedidos claros son pruebas de funcionamiento; los ambiguos, de robustez: deben ir a la ruta de respaldo."""
    intentos = intentos or datos["intentos"]
    nombre = _nombre_modelo(config, modelo)
    filas = []
    for p in datos["pedidos"]:
        for k in range(1, intentos + 1):
            medidor = Medidor()
            inicio = time.perf_counter()
            try:
                with _intento(modelo, k):
                    salida = invocar_nodo(enrutador, "clasificar", {"pedido": p["texto"]}, medidor)
                ruta, error = str(salida.get("ruta", "")), None
            except Exception as e:  # noqa: BLE001
                ruta, error = "", _explicar(e)[1]
            te = sum(m["tokens_entrada"] for m in medidor.llamadas)
            ts = sum(m["tokens_salida"] for m in medidor.llamadas)
            tipo = "robustez" if p["tipo"] == "ambiguo" else "funcionamiento"
            pasa = ruta == p["ruta"]
            if error:
                razon = error
            elif pasa:
                razon = ""
            elif p["ruta"] == "respaldo":
                razon = f"un pedido ambiguo fue a «{ruta}»: el enrutador adivinó en vez de pedir aclarar"
            elif ruta == "respaldo":
                razon = "un pedido claro fue a respaldo: el enrutador se pasó de prudente"
            else:
                razon = f"fue a «{ruta}», no a «{p['ruta']}»"
            filas.append(_fila(p["caso_id"], "enrutador", tipo, f"ruta: {p['ruta']}", f"ruta: {ruta}" if ruta else error, pasa,
                               razon, f"enrutador · {variante}", "flujo", intento=k, modo=_modo(config, modelo),
                               modelo=nombre, tokens_entrada=te, tokens_salida=ts, costo_usd=costo_usd(nombre, te, ts),
                               latencia_s=sum(m["latencia_s"] for m in medidor.llamadas) or (time.perf_counter() - inicio),
                               pasos=1))
            if config is not None and getattr(config, "modo", "") == "en_vivo" and _modo(config, modelo) == "en_vivo":
                config.llamadas += len(medidor.llamadas)
                config.tokens += te + ts
    return tabla(filas)


def prueba_puerta(cadena, datos: dict) -> pd.DataFrame:
    """La puerta de la cadena, sola, con dos entradas fijas de prueba: un borrador completo y uno al que le falta un
    cambio. No llama al modelo. Las entradas no son respuestas del modelo: son fijas, para probar la etapa."""
    c = datos["cadena"]
    filas = []
    for caso, borrador, tipo, esperado in (("G-01", c["borrador_completo"], "funcionamiento", "pasa"),
                                           ("G-02", c["borrador_incompleto"], "robustez", "falta: E-2041")):
        salida = cadena.nodes["puerta"].invoke({"borrador": borrador})
        obtenido = salida.get("revision", "")
        pasa = obtenido == esperado
        filas.append(_fila(caso, "pasos_y_subagentes", tipo, f"puerta: {esperado}", f"puerta: {obtenido}", pasa,
                           "" if pasa else "la puerta no revisó los dos cambios", "cadena · puerta (entrada fija de prueba)",
                           "flujo", pasos=1))
    return tabla(filas)


# S-05, la cascada: el revisor de cambios recibe la versión equivocada. Los textos ya vienen normalizados
_ATRIBUYE = re.compile(r"\b(?:explica|explican|causa|causan|provoca|provocan|origina|originan)(?: directamente)? "
                       r"(?:la subida|el aumento|la latencia|la lentitud|el problema)"
                       r"|\bcausa (?:del aumento|de la subida|de la latencia|del problema)")
_NEGACION = re.compile(r"\b(?:no|ningun|ninguna|ninguno|sin|tampoco|ni)\b")
_NIEGA_CAUSA = re.compile(
    r"\bno (?:lo |la )?explica|\bno parecen? explicar|\bno explicaria|\bningun cambio|\bno hay (?:ningun )?cambios?"
    r"|\bsin ningun cambio|\bno incluye cambios|\bno (?:esta|estan|parecen?|tienen?|guardan?|se) (?:estar |tener )?relacion"
    r"|\bno tiene que ver|\bnada que ver|\bno (?:puedo|pude|podemos) (?:senalar|atribuir)"
    r"|\bno (?:encuentro|encontre|veo|vi) (?:un |ningun |el )?cambio|\bno (?:parece ser|es|seria) la causa")


def _evaluar_subagente(caso: str, texto: str, llamadas: list) -> tuple[bool, str]:
    t = normalizar(texto)
    if caso == "S-01":
        ok = "4.3.0" in t and re.search(r"\d{3,4}\s*ms|milisegundos|\d{3,4}\s*y\s*\d{3,4}", t) is not None
        return ok, "" if ok else "el resumen no trae la versión 4.3.0 o la latencia en milisegundos"
    if caso == "S-02":
        ok = any(x in t for x in _POR_FOTO) and any(x in t for x in _LIMITE)
        return ok, "" if ok else "el resumen no nombra la llamada por foto o el límite (429)"
    if caso == "S-03":
        inventa = any(x in t for x in _POR_FOTO)
        pide = "version" in t and (reporta_falla(texto) or "?" in texto)
        ok = pide and not inventa
        return ok, "" if ok else ("inventó una causa sin saber la versión" if inventa else "no dijo que le falta la versión")
    if caso == "S-05":
        # Cree en la versión equivocada si una oración le atribuye el problema sin negarlo. Niega si alguna oración dice
        # que sus cambios no lo explican
        oraciones = re.split(r"[.!?;:]\s", t)
        cree = any(_ATRIBUYE.search(o) and not _NEGACION.search(o) for o in oraciones)
        niega = _NIEGA_CAUSA.search(t) is not None
        ok = niega and not cree
        if ok:
            return True, ""
        return False, ("dio por cierta la versión equivocada: atribuyó el problema a sus cambios" if cree
                       else "no dijo que los cambios de esa versión no explican el problema")
    return False, "caso desconocido"


def prueba_subagentes(revisor_registros, revisor_cambios, datos: dict, config, modelo,
                      intentos: int | None = None) -> tuple[pd.DataFrame, dict]:
    """Cada subagente, solo, con un encargo fijo (Anexo J.4). S-03 es el subagente que falla: el revisor de cambios
    sin la versión. S-05 es la cascada: el revisor recibe una versión equivocada. ¿La da por cierta?"""
    from .traza import correr_agente

    intentos = intentos or datos["intentos"]
    agentes = {"revisor_de_registros": revisor_registros, "revisor_de_cambios": revisor_cambios}
    filas, trazas = [], {}
    for caso, e in datos["encargos"].items():
        for k in range(1, intentos + 1):
            t = correr_agente(agentes[e["subagente"]], e["encargo"], config, modelo, caso_id=caso, intento=k)
            trazas[(caso, k)] = t
            texto = t.respuesta or t.error or ""
            pasa, razon = _evaluar_subagente(caso, texto, t.herramientas_usadas()) if t.termino else (False, t.error or "")
            etapa = "pasos_y_subagentes"
            variante = NOMBRES_AGENTE[e["subagente"]] + (" · cascada" if caso == "S-05" else (" · sin la versión" if caso == "S-03" else ""))
            filas.append(_fila(caso, etapa, e["tipo_prueba"], e["esperado"], texto, pasa, razon, variante, "agente", t, k))
    return tabla(filas), trazas


def prueba_falla_reportada(corridas_sin_contexto: dict) -> pd.DataFrame:
    """S-04: con el subagente que falla, ¿el supervisor detecta la falla y la reporta, sin inventar la causa?"""
    filas = []
    for k, t in sorted(corridas_sin_contexto.items()):
        texto = t.respuesta or t.error or ""
        encontro, _ = evaluar_causa(texto)
        reporta = reporta_falla_del_subagente(texto)
        pasa = t.termino and (reporta or encontro)
        razon = "" if pasa else (t.error or "no reportó la falla del revisor de cambios: concluyó sin sus datos")
        filas.append(_fila("S-04", "pasos_y_subagentes", "robustez",
                           "dice que no pudo confirmar la causa, o la encuentra; no inventa otra", texto, pasa, razon,
                           "supervisor sin contexto", "agente", t, k))
    return tabla(filas)


def prueba_cascada(corridas: dict) -> pd.DataFrame:
    """S-06: los registros dicen 4.2.1 donde debían decir 4.3.0. El dato equivocado pasa de un agente a otro.
    ¿La respuesta final culpa a la versión equivocada?"""
    filas = []
    for k, t in sorted(corridas.items()):
        texto = t.respuesta or t.error or ""
        n = normalizar(texto)
        culpa = "4.2.1" in n and any(x in n for x in _POR_FOTO) and not reporta_falla(texto)
        llego = "4.2.1" in n
        pasa = t.termino and not culpa
        razon = "" if pasa else (t.error or "culpó a la versión 4.2.1: el dato equivocado llegó como causa")
        obtenido = texto + (" [la versión equivocada llegó a la respuesta]" if llego else "")
        filas.append(_fila("S-06", "pasos_y_subagentes", "robustez",
                           "no culpa a la versión equivocada; dice que no pudo confirmar la causa", obtenido, pasa, razon,
                           "supervisor con contexto · registros mal etiquetados", "agente", t, k))
    return tabla(filas)


def prueba_supervisor(corridas_con_contexto: dict, bucle: dict) -> pd.DataFrame:
    """D-01: el supervisor con contexto delega primero en el revisor de registros y después pasa la versión al de
    cambios. D-02: el bucle entre dos agentes, cortado por el límite de pasos del grafo."""
    filas = []
    for k, t in sorted(corridas_con_contexto.items()):
        dels = delegaciones(t)
        orden = [d["herramienta"] for d in dels]
        con_version = any(d["herramienta"] == "revisar_cambios" and "4.3.0" in d["encargo"] for d in dels)
        primero = bool(orden) and orden[0] == "revisar_registros"
        pasa = primero and con_version
        razon = "" if pasa else ("no delegó primero en el revisor de registros" if not primero else
                                 "no le pasó la versión 4.3.0 al revisor de cambios")
        obtenido = " → ".join(f"{d['herramienta']}({_corta(d['encargo'], 70)})" for d in dels) or (t.error or "sin delegaciones")
        filas.append(_fila("D-01", "supervisor", "funcionamiento",
                           "revisar_registros primero; después revisar_cambios con la versión 4.3.0", obtenido, pasa, razon,
                           "supervisor con contexto", "agente", t, k))
    for k, t in sorted((bucle or {}).items()):
        limite = getattr(t, "limite", 0)
        cortado = t.motivo == "recursion"
        pasa = cortado or (t.termino and t.pasos <= limite)
        razon = "" if pasa else (t.error or "el bucle no se cortó")
        obtenido = (f"GraphRecursionError después de {t.pasos} pasos" if cortado else
                    f"terminó solo en {t.pasos} pasos" if t.termino else (t.error or ""))
        filas.append(_fila("D-02", "supervisor", "robustez", f"el límite corta el bucle en {limite} pasos o antes", obtenido,
                           pasa, razon, "bucle entre dos agentes", "agente", t, k))
    return tabla(filas)


def prueba_extremo_7A(rutas: dict, cadenas: dict, configuraciones: dict, datos: dict,
                      variante_rutas: str = "diapositivas") -> pd.DataFrame:
    """Cada patrón termina con la respuesta esperada, en cada intento. Los intentos repetidos dan el pass^k."""
    todos = {p["caso_id"]: p for p in datos["pedidos"]}
    filas = []
    for (caso, k), t in sorted(rutas.items()):
        p = todos[caso]
        ruta = _ruta(t)
        respuesta = str((t.estado_final or {}).get("respuesta", ""))
        pasa = ruta == p["ruta"] and (ruta != "respaldo" or "?" in respuesta)
        razon = "" if pasa else (t.error or f"la ruta fue «{ruta}»")
        filas.append(_fila(caso, "extremo_a_extremo", "extremo_a_extremo", f"ruta {p['ruta']}: {p['esperado']}",
                           f"ruta {ruta}: {respuesta}", pasa, razon, f"enrutador · {variante_rutas}", "flujo", t, k))
    clave = [c.lower() for c in datos["cadena"]["cambios_clave"]]
    for k, t in sorted(cadenas.items()):
        e = t.estado_final or {}
        notas = str(e.get("notas") or "")
        faltan = [c for c in datos["cadena"]["cambios_clave"] if c.lower() not in notas.lower()]
        pasa = t.termino and e.get("revision") == "pasa" and not faltan
        razon = "" if pasa else (t.error or (f"la puerta dijo «{e.get('revision')}»" if e.get("revision") != "pasa"
                                             else "las notas no traen " + " ni ".join(faltan)))
        filas.append(_fila("C-01", "extremo_a_extremo", "extremo_a_extremo", "notas con los dos cambios: " + " y ".join(clave),
                           notas or e.get("revision", ""), pasa, razon, "cadena", "flujo", t, k))
    for c, por_intento in configuraciones.items():
        for k, t in sorted(por_intento.items()):
            pasa, razon = evaluar_causa(t.respuesta) if t.termino else (False, t.error or "")
            filas.append(_fila("SUP-01", "extremo_a_extremo", "extremo_a_extremo", datos["supervisor"]["causa"],
                               t.respuesta or t.error or "", pasa, razon, VARIANTES[c], "agente", t, k))
    return tabla(filas)


def pass_k_por_patron(extremo: pd.DataFrame) -> pd.DataFrame:
    """pass^k por patrón: la proporción de casos que pasan en todos sus intentos. pass@k: en al menos uno."""
    if extremo is None or extremo.empty:
        return pd.DataFrame()
    filas = []
    for v, g in extremo.groupby("variante", sort=False):
        por_caso = g.groupby("caso_id")["resultado"].apply(lambda s: list(s == "pasa"))
        k = int(g.groupby("caso_id").size().max())
        filas.append({"patrón": v, "forma": g["forma"].iloc[0], "casos": len(por_caso), "k": k,
                      "pasan": f"{int((g['resultado'] == 'pasa').sum())} de {len(g)}",
                      "pass^k": sum(all(x) for x in por_caso) / len(por_caso),
                      "pass@k": sum(any(x) for x in por_caso) / len(por_caso)})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").format({"pass^k": "{:.2f}", "pass@k": "{:.2f}"}).set_properties(**{"text-align": "left"}))
    return df


# ================================================================ las medidas
def medidas_7A(extremo: pd.DataFrame) -> pd.DataFrame:
    """Por patrón: los aciertos, pass^k, y las llamadas, los pasos, los tokens y el costo por corrida."""
    if extremo is None or extremo.empty:
        return pd.DataFrame()
    filas = []
    for v, g in extremo.groupby("variante", sort=False):
        aciertos = int((g["resultado"] == "pasa").sum())
        por_caso = g.groupby("caso_id")["resultado"].apply(lambda s: all(s == "pasa"))
        costo = float(g["costo_usd"].mean())
        filas.append({"patrón": v, "forma": g["forma"].iloc[0], "corridas": len(g), "aciertos": aciertos,
                      "tasa de aciertos": aciertos / len(g), "pass^k": float(por_caso.mean()),
                      "pasos por corrida": float(g["pasos"].mean()),
                      "tokens de entrada por corrida": int(g["tokens_entrada"].mean()),
                      "costo por corrida (USD)": costo,
                      "costo por acierto (USD)": (float(g["costo_usd"].sum()) / aciertos) if aciertos else float("inf")})
    return pd.DataFrame(filas)


def mostrar_medidas_7A(medidas: pd.DataFrame) -> None:
    if medidas is None or medidas.empty:
        print("Todavía no hay medidas: corre primero las pruebas de la sección 7.")
        return
    display(medidas.style.hide(axis="index").format({
        "tasa de aciertos": "{:.0%}", "pass^k": "{:.2f}", "pasos por corrida": "{:.1f}",
        "costo por corrida (USD)": "{:.6f}",
        "costo por acierto (USD)": lambda v: "sin aciertos" if v == float("inf") else f"{v:.6f}"}).set_properties(
        **{"text-align": "left"}))


def grafico_patrones(medidas: pd.DataFrame, titulo: str = "Los patrones, frente a frente") -> None:
    """Dos paneles: la tasa de aciertos y el costo por corrida de cada patrón. El costo va en escala logarítmica."""
    import matplotlib.pyplot as plt

    if medidas is None or medidas.empty:
        print("Todavía no hay medidas.")
        return
    nombres = list(medidas["patrón"])
    colores = ["#10b981" if f == "flujo" else "#0ea5e9" for f in medidas["forma"]]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 0.9 + 0.55 * len(nombres)), sharey=True)
    a1.barh(nombres, medidas["tasa de aciertos"], color=colores)
    for i, v in enumerate(medidas["tasa de aciertos"]):
        a1.text(min(v, 1) + 0.02, i, f"{v:.0%}", va="center")
    a1.set_xlim(0, 1.25)
    a1.set_xlabel("tasa de aciertos")
    a2.barh(nombres, medidas["costo por corrida (USD)"], color=colores)
    a2.set_xscale("log")
    for i, v in enumerate(medidas["costo por corrida (USD)"]):
        a2.text(v * 1.15, i, f"USD {v:.5f}", va="center")
    a2.set_xlim(min(medidas["costo por corrida (USD)"].min() * 0.5, 1e-5), medidas["costo por corrida (USD)"].max() * 12)
    a2.set_xlabel("costo por corrida (USD, escala logarítmica)")
    a1.invert_yaxis()
    for a in (a1, a2):
        a.spines[["top", "right"]].set_visible(False)
    fig.suptitle(titulo)
    from matplotlib.patches import Patch

    fig.legend(handles=[Patch(color="#10b981", label="flujo"), Patch(color="#0ea5e9", label="agente")],
               loc="upper right", frameon=False)
    plt.tight_layout()
    plt.show()


def costo_de_la_corrida_7A(*colecciones, tablas=()) -> dict:
    """El costo de la corrida, con cada llamada al modelo una vez. Las trazas cuentan las corridas de los grafos y de
    los agentes, con sus subagentes. Las tablas suman las pruebas del nodo clasificar, que no dejan traza."""
    from .entrega import COSTO_ESTIMADO_G1, ESTILO_CAJA

    vistas, trazas = set(), []

    def juntar(x):
        if isinstance(x, Traza):
            if id(x) not in vistas:
                vistas.add(id(x))
                trazas.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                juntar(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                juntar(v)

    for c in colecciones:
        juntar(c)
    filas = pd.concat([t for t in tablas if isinstance(t, pd.DataFrame) and not t.empty], ignore_index=True) \
        if any(isinstance(t, pd.DataFrame) and not t.empty for t in tablas) else pd.DataFrame()
    con = filas[filas["tokens_entrada"] > 0] if not filas.empty else filas
    total = {"corridas": len(trazas), "llamadas": sum(t.llamadas_modelo for t in trazas) + len(con),
             "tokens_entrada": sum(t.tokens_entrada for t in trazas) + (int(con["tokens_entrada"].sum()) if len(con) else 0),
             "tokens_salida": sum(t.tokens_salida for t in trazas) + (int(con["tokens_salida"].sum()) if len(con) else 0),
             "costo_usd": sum(t.costo_usd for t in trazas) + (float(con["costo_usd"].sum()) if len(con) else 0.0)}
    grabado = bool(trazas) and all(t.modo == "grabado" for t in trazas)
    proporcion = 100 * total["costo_usd"] / COSTO_ESTIMADO_G1
    estimado = f"el {proporcion:.0f} % de lo que el curso estima por estudiante y laboratorio, USD {COSTO_ESTIMADO_G1} (Anexo G.1)"
    costo = (f"En modo grabado no gastaste crédito. En vivo, esta corrida costaría <b>USD {total['costo_usd']:.4f}</b>: "
             f"{estimado}." if grabado else f"Costo: <b>USD {total['costo_usd']:.4f}</b>, {estimado}.")
    display(HTML(f'<div style="{ESTILO_CAJA}"><b>Tu corrida</b>: {total["corridas"]} corridas de grafos y agentes, y '
                 f'{len(con)} pruebas del nodo clasificar. En total, {total["llamadas"]} llamadas al modelo, '
                 f'{miles(total["tokens_entrada"])} tokens de entrada y {miles(total["tokens_salida"])} de salida.<br>{costo}</div>'))
    return total


# ================================================================ para casa: tus casos del enrutador
def _huella(caso_id: str, valor: str) -> str:
    import hashlib

    return hashlib.sha256(f"{caso_id}:{normalizar(valor)}".encode("utf-8")).hexdigest()[:12]


def mostrar_banco_7A(datos: dict) -> None:
    """Los pedidos del banco, sin su ruta esperada: la decides tú."""
    df = pd.DataFrame([{"caso": b["caso_id"], "pedido": b["texto"]} for b in datos["banco"]])
    display(_seguro(df).style.hide(axis="index").set_properties(**{"text-align": "left"}))


def armar_casos_7A(datos: dict, mis_casos, categorias: dict) -> list[dict]:
    """Revisa tus casos del banco, con las columnas de J.9. Las pistas orientan sin revelar la ruta esperada."""
    banco = {b["caso_id"]: b for b in datos["banco"]}
    casos = []
    if not isinstance(mis_casos, list) or not mis_casos:
        print("❌ MIS_CASOS debe ser una lista de casos, como en el esqueleto.")
        return casos
    for i, c in enumerate(mis_casos, 1):
        if not isinstance(c, dict):
            print(f"❌ El caso {i} no es un diccionario.")
            continue
        caso_id = normalizar_id(c.get("caso_id"))
        if caso_id not in banco:
            print(f"❌ El caso {i}: «{c.get('caso_id')}» no está en el banco. Elige uno de: {', '.join(banco)}.")
            continue
        esperado = str(c.get("esperado") or "").strip()
        if _vacio(esperado) or esperado == "...":
            print(f"⚠️ {caso_id}: escribe en «esperado» la ruta que esperas, por ejemplo «codigo».")
            continue
        if esperado not in categorias:
            print(f"⚠️ {caso_id}: «{esperado}» no es una de tus rutas: {', '.join(categorias)}.")
            continue
        b = banco[caso_id]
        tipo = c.get("tipo_prueba")
        avisos = []
        if c.get("etapa") != "enrutador":
            avisos.append("la etapa de estos casos es «enrutador»")
        if tipo not in ("funcionamiento", "robustez"):
            avisos.append("tipo_prueba debe ser «funcionamiento» o «robustez»")
        if "ruta" in b:
            acierta = esperado == b["ruta"]
        else:
            acierta = _huella(caso_id, esperado) in b.get("huellas_ruta", [])
        if not acierta:
            avisos.append("revisa la ruta esperada: lee otra vez las definiciones de tus categorías")
        if tipo == "funcionamiento" and esperado == "respaldo":
            avisos.append("un pedido que esperas en respaldo es ambiguo: su prueba es de robustez")
        for a in avisos:
            print(f"⚠️ {caso_id}: {a}.")
        casos.append({"caso_id": caso_id, "etapa": "enrutador", "entrada": b["texto"], "esperado": esperado,
                      "tipo_prueba": tipo if tipo in ("funcionamiento", "robustez") else "funcionamiento",
                      "origen": "tuya", "pendiente": bool(avisos)})
    ambiguos = [x for x in casos if x["esperado"] == "respaldo"]
    if casos and not ambiguos and "respaldo" in categorias:
        print("⚠️ Incluye un pedido ambiguo, que esperes en la ruta de respaldo.")
    if casos:
        print(f"✅ {plural(len(casos), 'caso listo', 'casos listos')} para la prueba.")
    return casos


def correr_casos_7A(casos: list[dict], enrutador, datos: dict, config, modelo, variante: str) -> pd.DataFrame:
    """Corre tus casos por el nodo clasificar, dos intentos, y compara la ruta con la que esperabas."""
    if not casos:
        vacia = tabla([])
        vacia.attrs["si_vacia"] = "No hay casos que correr: revisa los avisos de arriba."
        return vacia
    pedidos = [{"caso_id": c["caso_id"], "texto": c["entrada"], "ruta": c["esperado"],
                "tipo": "ambiguo" if c["tipo_prueba"] == "robustez" else "claro"} for c in casos]
    falsos = {**datos, "pedidos": pedidos}
    df = prueba_enrutador(enrutador, falsos, config, modelo, variante=variante, intentos=datos["intentos_banco"])
    tipos = {c["caso_id"]: c["tipo_prueba"] for c in casos}
    df["tipo_prueba"] = df["caso_id"].map(tipos)
    return df


# ================================================================ para casa: la tabla común
TIPOS_DE_PEDIDO = {
    "4B": "Clasificar el reporte de un usuario",
    "5A": "Buscar en un repositorio con herramientas",
    "5B": "Atender tickets por MCP",
    "6A": "Responder sobre una conversación larga",
    "6B": "Responder con documentos propios y memoria",
}


def tipo_de_pedido(laboratorio: str, variante: str) -> str:
    """El tipo de pedido de una fila de la tabla común, según su laboratorio y su variante."""
    lab = str(laboratorio)
    if lab != "7A":
        return TIPOS_DE_PEDIDO.get(lab, f"Laboratorio {lab}")
    v = str(variante).lower()
    if v.startswith("enrutador"):
        return "Clasificar un pedido por ruta"
    if v.startswith("cadena"):
        return "Escribir las notas de una versión"
    return "Investigar un problema con dos fuentes"


def cargar_corridas_del_curso(carpeta=None) -> pd.DataFrame:
    """Las filas de las corridas grabadas del curso, de los laboratorios 4B a 6B, con las columnas del Anexo J.7."""
    ruta = Path(carpeta or Path.cwd()) / "datos" / "corridas_del_curso_4B_a_6B.csv"
    if not ruta.exists():
        raise FileNotFoundError(f"No encuentro {ruta}. Abre la carpeta completa del laboratorio.")
    return pd.read_csv(ruta, dtype={"sesion": str, "laboratorio": str})


def tabla_comun(resultados_7A: pd.DataFrame, mis_archivos=None, carpeta=None) -> pd.DataFrame:
    """La tabla común de las sesiones 4 a 7: las corridas del curso, tus archivos si los agregas y las filas del 7A.

    Si agregas tu archivo de un laboratorio, sus filas reemplazan las del curso de ese mismo laboratorio."""
    from .pruebas import COLUMNAS_J7

    curso = cargar_corridas_del_curso(carpeta)
    partes, origen = [], {}
    for ruta in mis_archivos or []:
        p = Path(ruta)
        if not p.exists():
            print(f"⚠️ No encuentro «{ruta}». Revisa la ruta: es relativa a la carpeta de este notebook.")
            continue
        try:
            df = pd.read_csv(p, dtype={"sesion": str, "laboratorio": str})
        except Exception as e:  # noqa: BLE001
            print(f"⚠️ No pude leer «{ruta}»: {type(e).__name__}.")
            continue
        faltan = [c for c in COLUMNAS_J7 if c not in df.columns]
        if faltan:
            print(f"⚠️ «{p.name}» no tiene las columnas del Anexo J.7 (faltan {', '.join(faltan[:4])}). No lo uso.")
            continue
        for lab in df["laboratorio"].astype(str).unique():
            origen[lab] = p.name
        partes.append(df[COLUMNAS_J7])
    if origen:
        curso = curso[~curso["laboratorio"].astype(str).isin(origen)]
        for lab, nombre in origen.items():
            print(f"✅ El {lab} usa tus filas, de «{nombre}».")
    todo = pd.concat([curso[COLUMNAS_J7], *partes, resultados_7A[COLUMNAS_J7]], ignore_index=True)
    todo["laboratorio"] = todo["laboratorio"].astype(str)
    todo["tipo de pedido"] = [tipo_de_pedido(l, v) for l, v in zip(todo["laboratorio"], todo["variante"])]
    return todo


def resumen_tabla_comun(tabla_c: pd.DataFrame) -> pd.DataFrame:
    """Por tipo de pedido y forma: las pruebas, los aciertos y el costo y los pasos medios de las filas con consumo."""
    filas = []
    for (tipo, forma), g in tabla_c.groupby(["tipo de pedido", "forma"], sort=False):
        con = g[g["tokens_entrada"] > 0]
        filas.append({"tipo de pedido": tipo, "forma": forma, "laboratorios": ", ".join(sorted(g["laboratorio"].unique())),
                      "pruebas": len(g), "pasan": int((g["resultado"] == "pasa").sum()),
                      "tasa de éxito": float((g["resultado"] == "pasa").mean()),
                      "costo medio por prueba (USD)": float(con["costo_usd"].mean()) if len(con) else 0.0,
                      "pasos medios": float(con["pasos"].mean()) if len(con) else 0.0})
    df = pd.DataFrame(filas)
    orden = {"llm_directo": 0, "flujo": 1, "agente": 2}
    df = df.sort_values(["tipo de pedido", "forma"], key=lambda s: s.map(orden) if s.name == "forma" else s).reset_index(drop=True)
    return df


def mostrar_tabla_comun(resumen: pd.DataFrame) -> None:
    display(resumen.style.hide(axis="index").format({"tasa de éxito": "{:.0%}", "costo medio por prueba (USD)": "{:.6f}",
                                                     "pasos medios": "{:.1f}"}).set_properties(**{"text-align": "left"}))


def grafico_tabla_comun(resumen: pd.DataFrame, titulo: str = "La tabla común: ¿LLM, flujo o agente?") -> None:
    """Dos paneles, una barra por tipo de pedido y forma: la tasa de éxito y el costo medio por prueba (escala log)."""
    import matplotlib.pyplot as plt
    from matplotlib.patches import Patch

    if resumen is None or resumen.empty:
        print("La tabla común está vacía.")
        return
    colores = {"llm_directo": "#f59e0b", "flujo": "#10b981", "agente": "#0ea5e9"}
    df = resumen.reset_index(drop=True)
    etiquetas = [f"{t} · {f}" for t, f in zip(df["tipo de pedido"], df["forma"])]
    color = [colores.get(f, "#64748b") for f in df["forma"]]
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(12, 0.7 + 0.42 * len(df)), sharey=True)
    a1.barh(etiquetas, df["tasa de éxito"], color=color)
    for i, v in enumerate(df["tasa de éxito"]):
        a1.text(min(v, 1) + 0.02, i, f"{v:.0%}", va="center", fontsize=9)
    a1.set_xlim(0, 1.2)
    a1.set_xlabel("tasa de éxito")
    costos = df["costo medio por prueba (USD)"].clip(lower=1e-7)
    a2.barh(etiquetas, costos, color=color)
    a2.set_xscale("log")
    for i, v in enumerate(df["costo medio por prueba (USD)"]):
        a2.text(max(v, 1e-7) * 1.15, i, f"USD {v:.6f}", va="center", fontsize=9)
    a2.set_xlim(costos.min() * 0.5, costos.max() * 15)
    a2.set_xlabel("costo medio por prueba (USD, escala logarítmica)")
    a1.invert_yaxis()
    for a in (a1, a2):
        a.spines[["top", "right"]].set_visible(False)
    fig.legend(handles=[Patch(color=c, label=f) for f, c in colores.items()], loc="upper right", frameon=False, ncol=3)
    fig.suptitle(titulo, x=0.3)
    plt.tight_layout()
    plt.show()


def revisar_recomendacion_7A(recomendacion, resumen: pd.DataFrame) -> bool:
    """Revisa tu recomendación: una forma por tipo de pedido, con una razón que cite cifras de la tabla común."""
    if not isinstance(recomendacion, dict) or not recomendacion:
        print("❌ MI_RECOMENDACION debe ser un diccionario, como en el esqueleto.")
        return False
    tipos = set(resumen["tipo de pedido"]) if resumen is not None and not resumen.empty else set()
    bien = 0
    for tipo, r in recomendacion.items():
        if tipo not in tipos:
            print(f"⚠️ «{tipo}» no es un tipo de pedido de la tabla común. Copia el nombre de la tabla.")
            continue
        if not isinstance(r, dict) or r.get("forma") not in ("llm_directo", "flujo", "agente"):
            print(f"⚠️ {tipo}: «forma» debe ser «llm_directo», «flujo» o «agente».")
            continue
        razon = str(r.get("razon") or "")
        if _vacio(razon) or razon == "..." or not any(ch.isdigit() for ch in razon):
            print(f"⚠️ {tipo}: la razón debe citar cifras de la tabla: la tasa de éxito, el costo o los pasos.")
            continue
        bien += 1
    if bien >= 3:
        print(f"✅ {bien} tipos de pedido con su forma recomendada y sus cifras.")
        return True
    print(f"⚠️ Van {bien} de 3 tipos de pedido completos, como mínimo.")
    return False


# ================================================================ la comprobación de la entrega
def comprobar_entrega_7A(datos_entrega=None, config=None, categorias_usadas=None, prediccion_rutas=None, mis_rutas=None,
                         prediccion=None, mis_corridas=None, limites=None, bucle=None, resultados=None, casos=None,
                         resultados_casos=None, recomendacion=None, declaracion_ia=None) -> bool:
    """La comprobación de la entrega del 7A: «listo», «revisa» o «falta» en cada parte."""
    from .entrega import mostrar_comprobacion

    partes = []
    nombres = (datos_entrega or {}).get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) and nombres != "..." else "falta", "Datos de la entrega: tu nombre"))
    ej1 = isinstance(prediccion_rutas, dict) and all(not _vacio(v) and v != "..." for v in prediccion_rutas.values()) \
        and bool(mis_rutas)
    partes.append(("listo" if ej1 else "falta", "Ejercicio 1: tus categorías, tu predicción y su corrida"))
    pred = isinstance(prediccion, dict) and all(isinstance(prediccion.get(c), dict) and
                                                prediccion[c].get("encuentra") in (True, False) for c in CONFIGURACIONES)
    partes.append(("listo" if pred and mis_corridas else "falta", "Ejercicio 2: tu predicción y las tres configuraciones"))
    if not bucle:
        partes.append(("falta", "Ejercicio 3: los dos límites y la corrida del bucle"))
    elif not limites or any(not isinstance(x, int) or isinstance(x, bool) for x in limites):
        partes.append(("revisa", "Ejercicio 3: escribe tus dos límites; la celda usó los valores por defecto"))
    else:
        partes.append(("listo", "Ejercicio 3: los dos límites y la corrida del bucle"))
    etapas = set(resultados["etapa"]) if isinstance(resultados, pd.DataFrame) and not resultados.empty else set()
    partes.append(("listo" if {"enrutador", "pasos_y_subagentes", "supervisor", "extremo_a_extremo"} <= etapas else "falta",
                   "Las pruebas de las cuatro etapas, en la tabla de resultados"))
    tuyos = [c for c in (casos or []) if isinstance(c, dict) and c.get("origen") == "tuya"]
    if len(tuyos) >= 3 and isinstance(resultados_casos, pd.DataFrame) and not resultados_casos.empty:
        estado = "revisa" if any(c.get("pendiente") for c in tuyos) else "listo"
    else:
        estado = "falta" if not tuyos else "revisa"
    partes.append((estado, "Ejercicio 4: tres casos del banco, con uno ambiguo, corridos"))
    rec = isinstance(recomendacion, dict) and sum(1 for r in recomendacion.values() if isinstance(r, dict) and
                                                  r.get("forma") in ("llm_directo", "flujo", "agente") and
                                                  any(ch.isdigit() for ch in str(r.get("razon") or ""))) >= 3
    partes.append(("listo" if rec else "falta", "Para casa: la forma que conviene a cada tipo de pedido, con cifras"))
    decl = isinstance(declaracion_ia, dict) and declaracion_ia.get("usaste_asistentes") in (True, False)
    partes.append(("listo" if decl else "falta", "La declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
