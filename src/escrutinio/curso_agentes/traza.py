"""La traza de un agente o de un grafo: correrlo, leer sus pasos, medirlos y mostrarlos.

- correr_agente: corre un agente de create_agent con stream_mode="updates" y arma su traza, mensaje por mensaje;
- correr_agente_async: lo mismo con astream, para las herramientas asíncronas de MCP (sesión 5);
- correr_grafo: corre un grafo propio (StateGraph) y arma la lista de nodos que recorrió, con lo que cambió cada uno;
- mostrar_traza, grafico_tokens y dibujar_grafo: la traza, los tokens y el grafo, como imágenes que quedan
  guardadas en el notebook. El dibujo del grafo no usa internet.

Un paso es cada vez que corre un nodo. Varias herramientas pedidas a la vez corren en el mismo paso, como en
las diapositivas de la sesión 4. El mensaje de un límite no lo escribe el modelo: lo inyecta el middleware.
"""
import html
import time
import uuid
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass, field

import pandas as pd
from IPython.display import HTML, display
from langchain_core.callbacks import BaseCallbackHandler

from .modelo_grabado import ErrorGrabado, ModeloGrabado, SinGrabacion
from .precios import costo_usd

NOMBRES_ROL = {"usuario": "Usuario", "modelo": "Modelo", "herramienta": "Herramienta", "limite": "Límite"}
COLORES_ROL = {"usuario": "#3b82f6", "modelo": "#0ea5e9", "herramienta": "#10b981", "limite": "#f43f5e"}


@dataclass
class Fila:
    """Un mensaje de la traza, o un nodo de un grafo propio."""

    rol: str
    nodo: str
    texto: str
    llamadas: list = field(default_factory=list)
    herramienta: str | None = None
    estado: str | None = None
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_s: float = 0.0
    paso: int = 0


@dataclass
class Traza:
    """Lo que hizo un agente o un grafo con una entrada, con sus medidas."""

    caso_id: str
    entrada: str
    filas: list
    nodos: list
    pasos: int
    llamadas_modelo: int
    llamadas_herramientas: int
    tokens_entrada: int
    tokens_salida: int
    costo_usd: float
    latencia_s: float
    termino: bool
    motivo: str
    respuesta: str
    error: str | None
    modo: str
    modelo: str
    intento: int
    estado_final: dict | None = None

    @property
    def tokens_por_llamada(self) -> list[int]:
        return [f.tokens_entrada for f in self.filas if f.rol == "modelo" and f.nodo != "middleware" and f.tokens_entrada]

    def herramientas_usadas(self) -> list[str]:
        return [c["name"] for f in self.filas if f.rol == "modelo" for c in f.llamadas]

    def como_dict(self) -> dict:
        return {"caso_id": self.caso_id, "pasos": self.pasos, "llamadas_modelo": self.llamadas_modelo,
                "llamadas_herramientas": self.llamadas_herramientas, "tokens_entrada": self.tokens_entrada,
                "tokens_salida": self.tokens_salida, "costo_usd": self.costo_usd, "latencia_s": self.latencia_s,
                "termino": self.termino, "motivo": self.motivo}


MOTIVOS = {
    "respuesta": "terminó: el modelo respondió sin pedir herramientas",
    "fin": "terminó: el grafo llegó a END",
    "limite": "no terminó: el límite de llamadas lo detuvo",
    "recursion": "no terminó: el límite de pasos (recursion_limit) lo detuvo",
    "excepcion": "no terminó: una excepción detuvo la corrida",
    "sin_grabacion": "no terminó: una llamada no tiene grabación",
    "presupuesto": "no corrió: llegaste al límite de llamadas o de tokens de esta corrida",
    "error": "no terminó: el proveedor devolvió un error",
}


class Medidor(BaseCallbackHandler):
    """Anota cada llamada al modelo y a las herramientas, con el nodo del grafo que la hizo.

    Si un nodo es un agente (un grafo dentro del grafo), sus llamadas cuentan en ese nodo.
    """

    def __init__(self):
        self.inicio = {}
        self.nodo = {}
        self.llamadas = []
        self.herramientas = []

    @staticmethod
    def _nodo_externo(metadata) -> str:
        metadata = metadata or {}
        ns = metadata.get("checkpoint_ns") or metadata.get("langgraph_checkpoint_ns") or ""
        if ns:
            return ns.split("|")[0].split(":")[0]
        return metadata.get("langgraph_node", "")

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self.inicio[run_id] = time.perf_counter()
        self.nodo[run_id] = self._nodo_externo(metadata)

    def on_tool_start(self, serialized, input_str, *, run_id, metadata=None, **kwargs):
        self.herramientas.append({"nodo": self._nodo_externo(metadata), "nombre": (serialized or {}).get("name", "")})

    def on_llm_end(self, response, *, run_id, **kwargs):
        try:
            mensaje = response.generations[0][0].message
        except (IndexError, AttributeError):
            return
        uso = getattr(mensaje, "usage_metadata", None) or {}
        meta = getattr(mensaje, "response_metadata", None) or {}
        medida = time.perf_counter() - self.inicio.get(run_id, time.perf_counter())
        self.llamadas.append({
            "id": getattr(mensaje, "id", None),
            "nodo": self.nodo.get(run_id, ""),
            "tokens_entrada": int(uso.get("input_tokens", 0) or 0),
            "tokens_salida": int(uso.get("output_tokens", 0) or 0),
            "latencia_s": float(meta["latencia_s"]) if meta.get("latencia_s") is not None else medida,
            "modelo": meta.get("model_name") or meta.get("model") or "",
        })


@contextmanager
def _intento(modelo, intento: int):
    """En modo grabado, elige el intento grabado. En vivo no cambia nada."""
    if modelo is not None and hasattr(modelo, "usar_intento"):
        with modelo.usar_intento(intento):
            yield
    else:
        yield


def _texto(mensaje) -> str:
    contenido = getattr(mensaje, "content", "")
    if isinstance(contenido, str):
        return contenido.strip()
    partes = [b.get("text", "") if isinstance(b, dict) and b.get("type") == "text" else (b if isinstance(b, str) else "")
              for b in contenido]
    return "".join(partes).strip()


def contar_pasos(filas: list) -> int:
    """Cada vez que corre el modelo es un paso. Las herramientas seguidas son un solo paso, aunque sean varias."""
    pasos, anterior = 0, None
    for f in filas:
        if f.nodo in ("entrada", "middleware"):
            continue
        if f.nodo == "model" or f.nodo != anterior:
            pasos += 1
        anterior = f.nodo
    return pasos


def _nombre_modelo(config, modelo) -> str:
    if isinstance(modelo, ModeloGrabado):
        return modelo.nombre_modelo
    return getattr(config, "nombre_modelo", "") if config is not None else ""


def _modo(config, modelo) -> str:
    if isinstance(modelo, ModeloGrabado):
        return "grabado"
    return getattr(config, "modo", "en_vivo") if config is not None else "en_vivo"


def _sin_presupuesto(config) -> str | None:
    if config is None or getattr(config, "modo", "") != "en_vivo":
        return None
    if config.llamadas >= config.max_llamadas:
        return f"Llegaste al límite de {config.max_llamadas} llamadas. Súbelo en la celda de configuración si lo necesitas."
    if config.tokens >= config.max_tokens:
        return f"Llegaste al límite de {config.max_tokens} tokens. Súbelo en la celda de configuración si lo necesitas."
    return None


def _explicar(error: Exception) -> tuple[str, str]:
    """El motivo y un mensaje corto en español, para no detener el notebook."""
    from langgraph.errors import GraphRecursionError

    texto = str(error).replace("\n", " ")
    if isinstance(error, GraphRecursionError):
        return "recursion", f"GraphRecursionError: {str(error).splitlines()[0]}"
    if isinstance(error, SinGrabacion):
        return "sin_grabacion", str(error)
    if isinstance(error, ErrorGrabado):
        return "error", f"{error.tipo} (grabado): {error.mensaje}"
    minus = f"{type(error).__name__} {texto}".lower()
    if any(s in minus for s in ("authentication", "error code: 401", "invalid x-api-key", "api key not valid")):
        return "error", "El proveedor rechazó la clave (401). Revisa la clave del archivo .env, o cambia MODO a «grabado»."
    if any(s in minus for s in ("ratelimit", "rate_limit", "rate limit", "error code: 429")):
        return "error", "El proveedor pidió esperar (límite de tasa, 429). Espera un minuto y vuelve a ejecutar la celda."
    return "excepcion", f"{type(error).__name__}: {texto[:220]}"


def _asignar_medidas(filas: list, medidor: Medidor, nombre: str) -> None:
    """Pone los tokens y la latencia de cada llamada en la fila del mensaje que produjo."""
    por_id = {m["id"]: m for m in medidor.llamadas if m["id"]}
    sin_id = [m for m in medidor.llamadas if not m["id"]]
    for f in filas:
        if f.rol != "modelo" or f.nodo == "middleware":
            continue
        m = por_id.pop(getattr(f, "_id", None), None) if getattr(f, "_id", None) else None
        if m is None and sin_id:
            m = sin_id.pop(0)
        if m is None and por_id:
            m = por_id.pop(next(iter(por_id)))
        if m:
            f.tokens_entrada, f.tokens_salida, f.latencia_s = m["tokens_entrada"], m["tokens_salida"], round(m["latencia_s"], 3)
            f.costo_usd = costo_usd(nombre, f.tokens_entrada, f.tokens_salida)


def correr_agente(agente, pregunta: str, config=None, modelo=None, caso_id: str = "", intento: int = 1,
                  recursion_limit: int | None = None, hilo: str | None = None) -> Traza:
    """Corre un agente de create_agent con stream_mode="updates" y devuelve su traza, con sus medidas.

    No detiene el notebook: un límite, una excepción o una llamada sin grabación quedan en la traza, con su motivo.
    """
    nombre, modo = _nombre_modelo(config, modelo), _modo(config, modelo)
    filas = [Fila(rol="usuario", nodo="entrada", texto=pregunta)]
    nodos, error, motivo = [], None, "respuesta"
    falta = _sin_presupuesto(config)
    if falta:
        return _cerrar(caso_id, pregunta, filas, nodos, "presupuesto", falta, modo, nombre, intento)
    medidor = Medidor()
    cfg = {"configurable": {"thread_id": hilo or f"{caso_id or 'traza'}-{intento}-{uuid.uuid4().hex[:6]}"},
           "callbacks": [medidor]}
    if recursion_limit:
        cfg["recursion_limit"] = recursion_limit
    try:
        with _intento(modelo, intento):
            for paso in agente.stream({"messages": [{"role": "user", "content": pregunta}]}, cfg, stream_mode="updates"):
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
    _asignar_medidas(filas, medidor, nombre)
    if error is None:
        ultima = filas[-1]
        motivo = "limite" if ultima.rol == "limite" else ("respuesta" if ultima.rol == "modelo" and not ultima.llamadas
                                                          else "excepcion")
        if motivo == "excepcion":
            error = "La corrida terminó sin una respuesta final."
    return _cerrar(caso_id, pregunta, filas, nodos, motivo, error, modo, nombre, intento, config=config)


async def correr_agente_async(agente, pregunta: str, config=None, modelo=None, caso_id: str = "", intento: int = 1,
                              recursion_limit: int | None = None, hilo: str | None = None) -> Traza:
    """Lo mismo que correr_agente, con astream: para un agente con herramientas asíncronas, como las de MCP.

    Las herramientas que entrega MCPAdapter solo se pueden llamar de forma asíncrona. Por eso el agente del
    Laboratorio 5B corre con ainvoke o astream, y en el notebook se usa await.
    """
    nombre, modo = _nombre_modelo(config, modelo), _modo(config, modelo)
    filas = [Fila(rol="usuario", nodo="entrada", texto=pregunta)]
    nodos, error, motivo = [], None, "respuesta"
    falta = _sin_presupuesto(config)
    if falta:
        return _cerrar(caso_id, pregunta, filas, nodos, "presupuesto", falta, modo, nombre, intento)
    medidor = Medidor()
    cfg = {"configurable": {"thread_id": hilo or f"{caso_id or 'traza'}-{intento}-{uuid.uuid4().hex[:6]}"},
           "callbacks": [medidor]}
    if recursion_limit:
        cfg["recursion_limit"] = recursion_limit
    try:
        with _intento(modelo, intento):
            async for paso in agente.astream({"messages": [{"role": "user", "content": pregunta}]}, cfg,
                                             stream_mode="updates"):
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
    _asignar_medidas(filas, medidor, nombre)
    if error is None:
        ultima = filas[-1]
        motivo = "limite" if ultima.rol == "limite" else ("respuesta" if ultima.rol == "modelo" and not ultima.llamadas
                                                          else "excepcion")
        if motivo == "excepcion":
            error = "La corrida terminó sin una respuesta final."
    return _cerrar(caso_id, pregunta, filas, nodos, motivo, error, modo, nombre, intento, config=config)


def _fila_de_mensaje(m, nodo: str) -> Fila:
    if m.type == "tool":
        f = Fila(rol="herramienta", nodo="tools", texto=_texto(m), herramienta=getattr(m, "name", None),
                 estado=getattr(m, "status", None))
        f._llamada = getattr(m, "tool_call_id", None)
        return f
    es_limite = nodo not in ("model", "tools")
    f = Fila(rol="limite" if es_limite else "modelo", nodo="middleware" if es_limite else "model", texto=_texto(m),
             llamadas=[{"name": c["name"], "args": c.get("args", {}), "id": c.get("id")} for c in (getattr(m, "tool_calls", None) or [])])
    f._id = getattr(m, "id", None)
    return f


def _ordenar_herramientas(filas: list) -> list:
    """Las herramientas de un mismo paso, en el orden en que el modelo las pidió, como quedan en el estado."""
    salida, i = [], 0
    while i < len(filas):
        f = filas[i]
        if f.rol != "herramienta":
            salida.append(f)
            i += 1
            continue
        j = i
        while j < len(filas) and filas[j].rol == "herramienta":
            j += 1
        bloque = filas[i:j]
        pedido = next((x for x in reversed(salida) if x.rol == "modelo" and x.llamadas), None)
        if pedido:
            orden = {c.get("id"): k for k, c in enumerate(pedido.llamadas)}
            bloque.sort(key=lambda x: orden.get(getattr(x, "_llamada", None), 99))
        salida.extend(bloque)
        i = j
    paso = 0
    anterior = None
    for f in salida:
        if f.nodo in ("model", "tools") and (f.nodo == "model" or f.nodo != anterior):
            paso += 1
        f.paso = paso if f.nodo != "entrada" else 0
        anterior = f.nodo if f.nodo != "middleware" else anterior
    return salida


def _cerrar(caso_id, entrada, filas, nodos, motivo, error, modo, nombre, intento, estado_final=None, config=None) -> Traza:
    modelo_filas = [f for f in filas if f.rol == "modelo" and f.nodo != "middleware"]
    llamadas_herr = sum(len(f.llamadas) for f in modelo_filas)
    respuesta = next((f.texto for f in reversed(filas) if f.rol == "modelo" and not f.llamadas), "")
    traza = Traza(
        caso_id=caso_id, entrada=entrada, filas=filas, nodos=nodos, pasos=contar_pasos(filas),
        llamadas_modelo=len(modelo_filas), llamadas_herramientas=llamadas_herr,
        tokens_entrada=sum(f.tokens_entrada for f in filas), tokens_salida=sum(f.tokens_salida for f in filas),
        costo_usd=sum(f.costo_usd for f in filas), latencia_s=round(sum(f.latencia_s for f in filas), 3),
        termino=motivo in ("respuesta", "fin"), motivo=motivo, respuesta=respuesta if motivo in ("respuesta", "fin") else "",
        error=error, modo=modo, modelo=nombre, intento=intento, estado_final=estado_final,
    )
    if config is not None and getattr(config, "modo", "") == "en_vivo" and modo == "en_vivo":
        config.llamadas += traza.llamadas_modelo
        config.tokens += traza.tokens_entrada + traza.tokens_salida
    return traza


def correr_grafo(grafo, entrada: dict, config=None, modelo=None, caso_id: str = "", intento: int = 1,
                 recursion_limit: int | None = None) -> Traza:
    """Corre un grafo propio con stream_mode="updates". La traza trae cada nodo, con lo que cambió del estado.

    Las llamadas al modelo dentro de cada nodo se miden con un callback: sus tokens, su costo y su latencia.
    """
    nombre, modo = _nombre_modelo(config, modelo), _modo(config, modelo)
    texto_entrada = next((str(v) for v in entrada.values() if isinstance(v, str)), str(entrada))
    filas, nodos, estado, error, motivo = [], [], dict(entrada), None, "fin"
    falta = _sin_presupuesto(config)
    if falta:
        return _cerrar(caso_id, texto_entrada, filas, nodos, "presupuesto", falta, modo, nombre, intento, estado)
    medidor = Medidor()
    cfg = {"callbacks": [medidor], "configurable": {"thread_id": f"{caso_id or 'grafo'}-{intento}-{uuid.uuid4().hex[:6]}"}}
    if recursion_limit:
        cfg["recursion_limit"] = recursion_limit
    try:
        with _intento(modelo, intento):
            for paso in grafo.stream(entrada, cfg, stream_mode="updates"):
                for nodo, cambios in paso.items():
                    nodos.append(nodo)
                    cambios = cambios if isinstance(cambios, dict) else {}
                    estado.update(cambios)
                    texto = " · ".join(f"{k}: {_corto(v)}" for k, v in cambios.items()) or "(sin cambios en el estado)"
                    filas.append(Fila(rol="nodo", nodo=nodo, texto=texto, paso=len(nodos)))
    except Exception as e:  # noqa: BLE001
        motivo, error = _explicar(e)
    # Las llamadas al modelo de cada nodo, sumadas a su fila
    for m in medidor.llamadas:
        fila = next((f for f in filas if f.nodo == m["nodo"]), None)
        if fila is None:
            continue
        fila.tokens_entrada += m["tokens_entrada"]
        fila.tokens_salida += m["tokens_salida"]
        fila.latencia_s = round(fila.latencia_s + m["latencia_s"], 3)
        fila.costo_usd += costo_usd(nombre, m["tokens_entrada"], m["tokens_salida"])
        fila.llamadas.append({"name": "modelo", "args": {}})
    traza = Traza(
        caso_id=caso_id, entrada=texto_entrada, filas=filas, nodos=nodos, pasos=len(nodos),
        llamadas_modelo=len(medidor.llamadas), llamadas_herramientas=len(medidor.herramientas),
        tokens_entrada=sum(m["tokens_entrada"] for m in medidor.llamadas),
        tokens_salida=sum(m["tokens_salida"] for m in medidor.llamadas),
        costo_usd=sum(costo_usd(nombre, m["tokens_entrada"], m["tokens_salida"]) for m in medidor.llamadas),
        latencia_s=round(sum(m["latencia_s"] for m in medidor.llamadas), 3),
        termino=error is None, motivo=motivo, respuesta=str(estado.get("respuesta", "")) if error is None else "",
        error=error, modo=modo, modelo=nombre, intento=intento, estado_final=estado,
    )
    if config is not None and getattr(config, "modo", "") == "en_vivo" and modo == "en_vivo":
        config.llamadas += traza.llamadas_modelo
        config.tokens += traza.tokens_entrada + traza.tokens_salida
    return traza


def _corto(valor, largo: int = 90) -> str:
    texto = str(valor).replace("\n", " ")
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


# ---------------------------------------------------------------- presentación
def _chip(rol: str) -> str:
    color = COLORES_ROL.get(rol, "#64748b")
    return (f'<span style="display:inline-block;min-width:92px;padding:2px 8px;border-radius:999px;font-weight:700;'
            f'font-size:.8em;letter-spacing:.04em;text-transform:uppercase;color:{color};border:1px solid {color}">'
            f'{NOMBRES_ROL.get(rol, rol)}</span>')


def _llamada(c: dict) -> str:
    args = ", ".join(f'"{v}"' if isinstance(v, str) else str(v) for v in (c.get("args") or {}).values())
    return f'<code style="color:#0ea5e9">{html.escape(c["name"])}({html.escape(args)})</code>'


def mostrar_traza(traza: Traza, titulo: str | None = None, contadores: bool = True) -> None:
    """La traza, de arriba abajo: el rol, el nodo y el contenido de cada mensaje, con los cuatro contadores."""
    filas_html = []
    for f in traza.filas:
        if f.rol == "nodo":
            continue
        if f.rol == "modelo" and f.llamadas:
            contenido = "pide: " + " · ".join(_llamada(c) for c in f.llamadas)
            if f.texto:
                contenido = html.escape(f.texto) + "<br>" + contenido
        else:
            contenido = html.escape(f.texto) or "<i>(vacío)</i>"
        extra = ""
        if f.rol == "herramienta":
            extra = f' <code style="opacity:.75">{html.escape(f.herramienta or "")}</code>'
            if f.estado == "error":
                extra += ' <b style="color:#f43f5e">error</b>'
        medidas = (f'<span style="opacity:.7;font-size:.85em">{f.tokens_entrada} tokens de entrada · USD {f.costo_usd:.6f}</span>'
                   if f.rol == "modelo" and f.tokens_entrada else "")
        nodo = "" if f.nodo == "entrada" else f'<code style="opacity:.7">{html.escape(f.nodo)}</code>'
        paso = "" if f.nodo == "entrada" else (str(f.paso) if f.nodo != "middleware" else "")
        filas_html.append(
            f'<tr><td style="text-align:center;opacity:.7">{paso}</td><td>{_chip(f.rol)}{extra}</td><td>{nodo}</td>'
            f'<td style="text-align:left">{contenido}</td><td style="text-align:right">{medidas}</td></tr>')
    encabezado = titulo or f"Traza de {html.escape(traza.caso_id or 'la pregunta')}"
    tabla = ('<table style="border-collapse:collapse;width:100%;font-size:.95em"><thead><tr>'
             '<th>paso</th><th>quién</th><th>nodo</th><th style="text-align:left">contenido</th><th></th></tr></thead><tbody>'
             + "".join(filas_html) + "</tbody></table>")
    pie = ""
    if contadores:
        ultima = traza.tokens_por_llamada[-1] if traza.tokens_por_llamada else 0
        pie = (f'<div style="margin-top:8px;display:flex;gap:18px;flex-wrap:wrap">'
               f'<span><b>{traza.pasos}</b> {"paso" if traza.pasos == 1 else "pasos"}</span>'
               f'<span><b>{traza.llamadas_herramientas}</b> {"llamada" if traza.llamadas_herramientas == 1 else "llamadas"} a herramientas</span>'
               f'<span><b>{ultima}</b> tokens de entrada en la última llamada</span>'
               f'<span><b>USD {traza.costo_usd:.6f}</b> de costo acumulado</span>'
               f'<span><b>{traza.latencia_s:.2f} s</b> de latencia</span></div>'
               f'<div style="margin-top:4px">{html.escape(MOTIVOS.get(traza.motivo, traza.motivo))}'
               + (f' · <span style="color:#f43f5e">{html.escape(traza.error)}</span>' if traza.error else "")
               + f' · modo {traza.modo} · intento {traza.intento}</div>')
    display(HTML(f'<div style="border:1px solid rgba(128,128,128,.45);border-radius:8px;padding:10px 14px;margin:6px 0;'
                 f'color:inherit;font-family:system-ui,sans-serif"><div style="font-weight:700;margin-bottom:6px">'
                 f'{encabezado}</div>{tabla}{pie}</div>'))


def mostrar_recorrido(traza: Traza, titulo: str | None = None) -> None:
    """El recorrido de un grafo propio: cada nodo, en orden, con lo que cambió en el estado y su consumo."""
    filas = [{"paso": f.paso, "nodo": f.nodo, "qué cambió en el estado": f.texto,
              "llamadas al modelo": len(f.llamadas), "tokens de entrada": f.tokens_entrada, "costo (USD)": f.costo_usd}
             for f in traza.filas if f.rol == "nodo"]
    if titulo:
        display(HTML(f"<b>{html.escape(titulo)}</b>"))
    if not filas:
        print("El grafo no recorrió ningún nodo.", traza.error or "")
        return
    display(pd.DataFrame(filas).style.hide(axis="index").format({"costo (USD)": "{:.6f}"}).set_properties(
        **{"text-align": "left", "white-space": "pre-wrap"}))
    ruta = " → ".join(["START"] + traza.nodos + (["END"] if traza.termino else []))
    print(f"Ruta: {ruta}")
    print(f"{traza.pasos} pasos · {traza.llamadas_modelo} llamadas al modelo · USD {traza.costo_usd:.6f} · "
          f"{traza.latencia_s:.2f} s · {MOTIVOS.get(traza.motivo, traza.motivo)}" + (f" · {traza.error}" if traza.error else ""))


def grafico_tokens(traza: Traza, titulo: str = "Los tokens de entrada crecen en cada llamada al modelo") -> None:
    """Barras con los tokens de entrada de cada llamada al modelo de la traza."""
    import matplotlib.pyplot as plt

    valores = traza.tokens_por_llamada
    if not valores:
        print("Esta traza no tiene llamadas al modelo con tokens.")
        return
    fig, ax = plt.subplots(figsize=(7, 0.6 + 0.55 * len(valores)))
    etiquetas = [f"llamada {i}" for i in range(1, len(valores) + 1)]
    barras = ax.barh(etiquetas, valores, color="#0ea5e9")
    for b, v in zip(barras, valores):
        ax.text(b.get_width() + max(valores) * 0.01, b.get_y() + b.get_height() / 2, f"{v}", va="center")
    ax.set_xlim(0, max(valores) * 1.15)
    ax.set_xlabel("tokens de entrada")
    ax.set_title(titulo)
    ax.invert_yaxis()
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    plt.show()


def dibujar_grafo(compilado, titulo: str = "", ancho: float = 6.0) -> None:
    """Dibuja el grafo con matplotlib, sin internet: los nodos por niveles, y las aristas condicionales punteadas.

    Es el mismo grafo de get_graph().draw_mermaid(). draw_mermaid_png() usa por defecto un servicio en internet.
    """
    import matplotlib.pyplot as plt
    from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

    g = compilado.get_graph()
    nombres = {k: ("START" if k == "__start__" else "END" if k == "__end__" else k) for k in g.nodes}
    # Los nombres largos, como «ModelCallLimitMiddleware.before_model», van en dos líneas y con letra más chica
    nombres = {k: (v.replace(".", "\n.", 1) if len(v) > 18 and "." in v else v) for k, v in nombres.items()}
    sucesores = {}
    for e in g.edges:
        sucesores.setdefault(e.source, []).append(e.target)
    # Niveles: el camino más corto desde START. END siempre al final.
    nivel = {"__start__": 0}
    cola = ["__start__"]
    while cola:
        n = cola.pop(0)
        for s in sucesores.get(n, []):
            if s not in nivel and s != "__end__":
                nivel[s] = nivel[n] + 1
                cola.append(s)
    for k in g.nodes:
        nivel.setdefault(k, 1)
    nivel["__end__"] = max(v for k, v in nivel.items() if k != "__end__") + 1
    filas = {}
    for k in g.nodes:
        filas.setdefault(nivel[k], []).append(k)
    posicion = {}
    for lv, ks in filas.items():
        for i, k in enumerate(ks):
            posicion[k] = ((i - (len(ks) - 1) / 2) * 2.4, -lv * 1.25)
    alto = 1.25 * (max(filas) + 1)
    fig, ax = plt.subplots(figsize=(ancho, max(2.6, alto * 0.95)))
    w = 1.7
    alto_de = {k: (0.78 if "\n" in nombres[k] else 0.52) for k in g.nodes}
    for k, (x, y) in posicion.items():
        extremo = k in ("__start__", "__end__")
        h = alto_de[k]
        caja = FancyBboxPatch((x - w / 2, y - h / 2), w, h, boxstyle="round,pad=0.02,rounding_size=0.22",
                              linewidth=1.6, edgecolor="#64748b" if extremo else "#0ea5e9",
                              facecolor="none" if extremo else "#e0f2fe", linestyle="--" if extremo else "-")
        ax.add_patch(caja)
        ax.text(x, y, nombres[k], ha="center", va="center", fontsize=9 if "\n" in nombres[k] else 11,
                fontweight="bold", color="#0f172a", linespacing=1.15)
    for e in g.edges:
        (x1, y1), (x2, y2) = posicion[e.source], posicion[e.target]
        ls, lt = nivel[e.source], nivel[e.target]
        h1, h2 = alto_de[e.source], alto_de[e.target]
        if lt == ls + 1:  # al nivel siguiente: recta, del borde de abajo al de arriba
            inicio, fin, estilo = (x1, y1 - h1 / 2), (x2, y2 + h2 / 2), "arc3,rad=0"
        elif lt == ls:  # en el mismo nivel: de lado a lado
            lado = 1 if x2 > x1 else -1
            inicio, fin, estilo = (x1 + lado * w / 2, y1), (x2 - lado * w / 2, y2), "arc3,rad=0"
        elif lt > ls:  # salta niveles: por la izquierda, para no cruzar los nodos de en medio
            inicio, fin, estilo = (x1 - w / 2, y1), (x2 - w / 2, y2), "arc3,rad=-0.35"
        else:  # vuelve atrás, como de tools a model: por la derecha
            inicio, fin, estilo = (x1 + w / 2, y1), (x2 + w / 2, y2), "arc3,rad=0.5"
        flecha = FancyArrowPatch(inicio, fin, arrowstyle="-|>", mutation_scale=14, linewidth=1.5,
                                 color="#0ea5e9" if e.conditional else "#475569",
                                 linestyle=(0, (4, 3)) if e.conditional else "-", connectionstyle=estilo)
        ax.add_patch(flecha)
    xs = [p[0] for p in posicion.values()]
    ys = [p[1] for p in posicion.values()]
    ax.set_xlim(min(xs) - 1.6, max(xs) + 1.6)
    ax.set_ylim(min(ys) - 0.7, max(ys) + 0.7)
    ax.axis("off")
    ax.set_title(titulo or "El grafo", fontsize=12)
    ax.text(0.0, -0.02, "Línea continua: arista fija. Punteada: arista condicional.", transform=ax.transAxes,
            fontsize=9, color="#475569", va="top")
    plt.tight_layout()
    plt.show()


def resumen_trazas(trazas: list) -> pd.DataFrame:
    """Una fila por traza, con sus medidas."""
    filas = [{"caso_id": t.caso_id, "intento": t.intento, "pasos": t.pasos, "llamadas al modelo": t.llamadas_modelo,
              "llamadas a herramientas": t.llamadas_herramientas, "tokens de entrada": t.tokens_entrada,
              "tokens de salida": t.tokens_salida, "costo (USD)": t.costo_usd, "latencia (s)": t.latencia_s,
              "terminó": "sí" if t.termino else "no", "motivo": MOTIVOS.get(t.motivo, t.motivo)} for t in trazas]
    return pd.DataFrame(filas)


def mostrar_resumen_trazas(trazas: list) -> pd.DataFrame:
    df = resumen_trazas(trazas)
    if df.empty:
        print("Todavía no hay trazas.")
        return df
    display(df.style.hide(axis="index").format({"costo (USD)": "{:.6f}", "latencia (s)": "{:.2f}"}).set_properties(
        **{"text-align": "left"}))
    return df


def invocar_nodo(grafo, nodo: str, entrada: dict, medidor: Medidor):
    """Corre un nodo solo, con grafo.nodes[nodo].invoke(entrada), y mide las llamadas al modelo de adentro.

    Fuera del grafo, LangGraph no pasa los callbacks a las llamadas que hace la función del nodo. Por eso el
    medidor se deja en la configuración de contexto mientras corre el nodo.
    """
    from langchain_core.runnables.config import var_child_runnable_config

    marca = var_child_runnable_config.set({"callbacks": [medidor]})
    try:
        return grafo.nodes[nodo].invoke(entrada, config={"callbacks": [medidor]})
    finally:
        var_child_runnable_config.reset(marca)


def contexto_intento(modelo, intento: int):
    """Para usar con «with» en una celda: el intento grabado de todas las llamadas del bloque."""
    return modelo.usar_intento(intento) if hasattr(modelo, "usar_intento") else nullcontext()


def costo_de_trazas(*colecciones) -> dict:
    """El costo de la corrida, contado con las trazas: cada llamada al modelo una vez, aunque una traza aparezca en
    varias filas de la tabla de resultados. Acepta diccionarios o listas de trazas, y diccionarios de diccionarios."""
    from .entrega import COSTO_ESTIMADO_G1, ESTILO_CAJA
    from .formato import miles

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
    llamadas = sum(t.llamadas_modelo for t in trazas)
    total = {"corridas": len(trazas), "llamadas": llamadas, "tokens_entrada": sum(t.tokens_entrada for t in trazas),
             "tokens_salida": sum(t.tokens_salida for t in trazas), "costo_usd": sum(t.costo_usd for t in trazas),
             "latencia_media_s": (sum(t.latencia_s for t in trazas) / llamadas) if llamadas else 0.0}
    proporcion = 100 * total["costo_usd"] / COSTO_ESTIMADO_G1
    grabado = bool(trazas) and all(t.modo == "grabado" for t in trazas)
    estimado = f'el {proporcion:.0f} % de lo que el curso estima por estudiante y laboratorio, USD {COSTO_ESTIMADO_G1} (Anexo G.1)'
    costo = (f'En modo grabado no gastaste crédito. En vivo, esta corrida costaría <b>USD {total["costo_usd"]:.4f}</b>: '
             f'{estimado}.' if grabado else f'Costo: <b>USD {total["costo_usd"]:.4f}</b>, {estimado}.')
    display(HTML(
        f'<div style="{ESTILO_CAJA}"><b>Tu corrida</b>: {total["corridas"]} corridas del agente, con '
        f'{total["llamadas"]} llamadas al modelo, {miles(total["tokens_entrada"])} tokens de entrada y '
        f'{miles(total["tokens_salida"])} de salida.<br>{costo}<br>'
        f'Latencia media: {total["latencia_media_s"]:.2f} s por llamada al modelo.</div>'))
    return total
