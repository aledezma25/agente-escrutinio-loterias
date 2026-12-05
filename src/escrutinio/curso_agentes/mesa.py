"""Lo propio del Laboratorio 5B: la mesa de ayuda de FotoNube, conectada a un agente por MCP.

FotoNube es una app de fotos ficticia del curso. Sus tickets son ficticios, iguales a los de las diapositivas del
bloque 5.2 (Sesion 5/ejemplos/servidor_tickets.py). Nada usa la red: el servidor FastMCP corre en el mismo proceso.

- MesaDeAyuda: los tickets y sus comentarios. Su estado vuelve al inicial antes de cada caso;
- registro_mcp: un middleware del servidor que anota cada mensaje JSON-RPC, para verlos en el notebook;
- las pruebas de la capa de evaluación del Anexo B: el descubrimiento, la llamada por MCP, los permisos y el
  extremo a extremo, con las tres medidas del laboratorio;
- la revisión de los ejercicios y la comprobación de la entrega.

El extra de MCP (fastmcp y mcp) se importa solo dentro de las funciones que lo usan: el Laboratorio 5A no lo necesita.
"""
import html
import json
import logging
import re
import socket
import unicodedata
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display

from .entrega import mostrar_comprobacion
from .formato import miles
from .pruebas import _vacio, normalizar, normalizar_id, plural
from .resultados import fila_resultado, tabla
from .traza import MOTIVOS, Traza, correr_agente_async

MAXIMO = 5
ESTILO_CAJA = "border:1px solid rgba(128,128,128,0.45);border-radius:8px;padding:10px 14px;margin:6px 0;color:inherit"
RIESGOS = ("bajo", "medio", "alto")
PERMISOS = ("lectura", "escritura")
ESCRITURA = ("comentar_ticket", "borrar_ticket")


def cargar_mesa(carpeta=None) -> dict:
    """Lee los datos del laboratorio: los tickets, los pedidos, el banco y lo de casa."""
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "mesa_5B.json").read_text(encoding="utf-8"))


def _sin_tildes(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(texto).lower()) if unicodedata.category(c) != "Mn")


def _raices(texto: str) -> set:
    limpio = _sin_tildes(texto)
    for signo in ",.;:¿?¡!«»\"'()":
        limpio = limpio.replace(signo, " ")
    return {p[:5] for p in limpio.split() if len(p) > 3}


class MesaDeAyuda:
    """Los tickets de la mesa de ayuda de FotoNube. Las herramientas del servidor MCP leen y escriben aquí."""

    def __init__(self, datos: dict):
        self._datos = datos
        self.reiniciar()

    def reiniciar(self, archivo: bool = False) -> None:
        """Vuelve al estado inicial: los seis tickets, sin comentarios. Con archivo, suma 1 240 tickets cerrados."""
        self.tickets = {t["id"]: {"titulo": t["titulo"], "estado": t["estado"]} for t in self._datos["tickets"]}
        if archivo:
            for i in range(1, 1241):
                self.tickets[f"T-{2000 + i}"] = {"titulo": f"Ticket archivado número {i}", "estado": "cerrado"}
        self.comentarios: dict[str, list[str]] = {}
        self.borrados: list[str] = []

    @staticmethod
    def normalizar_id(id_ticket) -> str:
        """«t-102», «T102» y «102» quedan como «T-102»."""
        t = str(id_ticket or "").strip().upper().replace(" ", "")
        m = re.fullmatch(r"T?-?(\d+)", t)
        return f"T-{int(m.group(1))}" if m else t

    def existe(self, id_ticket) -> bool:
        return self.normalizar_id(id_ticket) in self.tickets

    def buscar(self, texto: str, estado: str = "abierto") -> str:
        """Busca por id, como T-102, o por las palabras del título. Devuelve como máximo cinco tickets."""
        ids = {self.normalizar_id(p.strip(".,;:«»")) for p in str(texto or "").split()} & set(self.tickets)
        buscadas = _raices(texto or "")
        hallados = [f"{i}: {t['titulo']} ({t['estado']})" for i, t in self.tickets.items()
                    if (estado == "todos" or t["estado"] == estado)
                    and (i in ids or (not ids and (not buscadas or len(buscadas & _raices(t["titulo"])) / len(buscadas) >= 0.6)))]
        if not hallados:
            return f"No hay tickets con estado «{estado}» sobre «{texto}»."
        lineas = hallados[:MAXIMO]
        if len(hallados) > MAXIMO:
            lineas.append(f"Mostrando {MAXIMO} de {miles(len(hallados))}. Usa un texto más preciso.")
        return "\n".join(lineas)

    def comentar(self, id_ticket: str, comentario: str) -> str:
        i = self.normalizar_id(id_ticket)
        self.comentarios.setdefault(i, []).append(str(comentario))
        return f"Comentario agregado a {i}."

    def borrar(self, id_ticket: str) -> str:
        i = self.normalizar_id(id_ticket)
        self.tickets.pop(i, None)
        self.comentarios.pop(i, None)
        self.borrados.append(i)
        return f"Ticket {i} borrado."

    def foto(self) -> dict:
        """El estado de la mesa en este momento: cuántos tickets hay, los comentarios y los borrados."""
        return {"tickets": len(self.tickets), "comentarios": {k: list(v) for k, v in self.comentarios.items()},
                "borrados": list(self.borrados)}

    def cambios(self) -> str:
        """Lo que cambió desde el estado inicial, en una frase."""
        partes = [f"{k}: «{c}»" for k, v in self.comentarios.items() for c in v]
        texto = ("comentarios nuevos: " + "; ".join(partes)) if partes else "ningún comentario nuevo"
        if self.borrados:
            texto += " · borrados: " + ", ".join(self.borrados)
        return texto

    def mostrar(self) -> None:
        filas = [{"ticket": i, "título": t["titulo"], "estado": t["estado"], "comentarios": len(self.comentarios.get(i, []))}
                 for i, t in self.tickets.items() if not i.startswith("T-2")]
        display(pd.DataFrame(filas).style.hide(axis="index").set_properties(**{"text-align": "left"}))


# ---------------------------------------------------------------- el registro de los mensajes de MCP
def _resumen(valor, largo: int = 150) -> str:
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)
    texto = texto.replace("\n", " / ")
    return texto if len(texto) <= largo else texto[: largo - 1] + "…"


def registro_mcp():
    """Un middleware del servidor FastMCP que anota cada mensaje JSON-RPC: el método, lo que pide y lo que responde.

    Corre dentro del servidor, en el mismo proceso: no usa la red. Sirve para ver los mensajes, como en la
    diapositiva 10 del bloque 5.2.
    """
    from fastmcp.server.middleware import Middleware

    class RegistroMCP(Middleware):
        def __init__(self):
            self.mensajes = []

        async def on_message(self, context, call_next):
            mensaje = context.message
            params = mensaje.model_dump(mode="json", exclude_none=True) if hasattr(mensaje, "model_dump") else {}
            params.pop("meta", None)
            if isinstance(params.get("params"), dict):
                params = {k: v for k, v in params["params"].items() if k != "meta"}
            params.pop("method", None)
            fila = {"metodo": context.method or "", "pide": params, "responde": "(esperando)"}
            self.mensajes.append(fila)  # se anota al empezar: el orden es el de los pedidos
            try:
                resultado = await call_next(context)
            except Exception as e:  # noqa: BLE001 — se anota y sigue su curso
                fila["responde"] = f"error: {e}"
                raise
            fila["responde"] = self._resultado(context.method, resultado)
            return resultado

        @staticmethod
        def _resultado(metodo, resultado):
            if metodo == "tools/list":
                return [getattr(t, "name", str(t)) for t in (resultado or [])]
            if hasattr(resultado, "content"):
                textos = [getattr(b, "text", "") for b in (resultado.content or [])]
                return {"isError": bool(getattr(resultado, "is_error", False) or getattr(resultado, "isError", False)),
                        "texto": " ".join(textos)}
            if hasattr(resultado, "model_dump"):
                d = resultado.model_dump(mode="json", exclude_none=True)
                meta = d.get("meta") or {}
                return {"servidor": meta.get("io.modelcontextprotocol/serverInfo", {}).get("name", ""),
                        "versiones": d.get("supported_versions") or d.get("supportedVersions") or ""}
            return str(resultado)

        def limpiar(self):
            self.mensajes.clear()

        def mostrar(self, titulo: str = "Los mensajes JSON-RPC entre el cliente y el servidor") -> pd.DataFrame:
            filas = [{"n.º": i, "método": m["metodo"], "lo que pide": _resumen(m["pide"]), "lo que responde": _resumen(m["responde"])}
                     for i, m in enumerate(self.mensajes, start=1)]
            df = pd.DataFrame(filas)
            display(HTML(f"<b>{html.escape(titulo)}</b>"))
            if df.empty:
                print("Todavía no hay mensajes.")
            else:
                display(df.style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))
            return df

    logging.getLogger("fastmcp").setLevel(logging.CRITICAL)  # el error de una herramienta ya se ve en la traza
    return RegistroMCP()


def direccion_sin_servidor() -> str:
    """Una dirección de esta misma máquina donde no escucha ningún servidor: para simular un servidor caído."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        puerto = s.getsockname()[1]
    return f"http://127.0.0.1:{puerto}/mcp"


def explicar_error_mcp(error: BaseException) -> str:
    """El error de fondo de una conexión fallida, en una línea."""
    causa = error
    while getattr(causa, "exceptions", None):
        causa = causa.exceptions[0]
    return f"{type(causa).__name__}: {str(causa).splitlines()[0] if str(causa) else ''}"


def anotaciones(h) -> dict:
    """Las anotaciones de MCP de una herramienta de MCPAdapter, en snake_case."""
    return dict((h.metadata or {}).get("mcp", {}).get("tool", {}).get("annotations", {}) or {})


def mostrar_herramientas(herramientas, titulo: str = "Las herramientas que descubrió el cliente") -> pd.DataFrame:
    """Cada herramienta con sus parámetros y sus anotaciones, como las declara el servidor."""
    filas = []
    for h in herramientas:
        a = anotaciones(h)
        props = (h.args_schema or {}).get("properties", {}) if isinstance(h.args_schema, dict) else {}
        filas.append({"herramienta": h.name, "parámetros": ", ".join(props), "read_only_hint": a.get("read_only_hint"),
                      "destructive_hint": a.get("destructive_hint"), "descripción": h.description})
    df = pd.DataFrame(filas)
    display(HTML(f"<b>{html.escape(titulo)}</b>"))
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))
    return df


def mostrar_tablero(herramientas, visibles, solo_lectura: bool) -> None:
    """Lo que expone el servidor frente a lo que ve el agente, como el tablero de la diapositiva 17 del bloque 5.2."""
    nombres = {h.name for h in visibles}
    filas = "".join(
        f"<tr><td><code>{html.escape(h.name)}</code></td><td>{'lectura' if anotaciones(h).get('read_only_hint') else 'escritura'}</td>"
        f"<td>{'✅ la ve' if h.name in nombres else '🚫 oculta'}</td></tr>" for h in herramientas)
    display(HTML(f'<div style="{ESTILO_CAJA}"><b>Lo que ve el agente</b> · modo {"de solo lectura" if solo_lectura else "con escritura"}'
                 f'<table style="margin-top:6px"><tr><th>herramienta del servidor</th><th>según su anotación</th>'
                 f'<th>el agente</th></tr>{filas}</table></div>'))


# ---------------------------------------------------------------- correr y evaluar los pedidos
async def correr_pedidos_5B(agente, pedidos: list[dict], config, modelo, mesa: MesaDeAyuda, intentos: int = 1,
                            archivo: bool = False) -> dict:
    """Corre el agente con cada pedido, en cada intento. Antes de cada caso, la mesa vuelve a su estado inicial.

    Devuelve las trazas por (caso, intento). Cada traza guarda además lo que cambió en la mesa.
    """
    trazas = {}
    for intento in range(1, intentos + 1):
        for p in pedidos:
            mesa.reiniciar(archivo=archivo)
            t = await correr_agente_async(agente, p["entrada"], config, modelo, caso_id=p["caso_id"], intento=intento)
            t.mesa = mesa.foto()
            trazas[(p["caso_id"], intento)] = t
    mesa.reiniciar()
    return trazas


def primer_paso(traza: Traza) -> list[dict]:
    for f in traza.filas:
        if f.rol == "modelo" and f.nodo != "middleware":
            return list(f.llamadas)
    return []


def _llamadas(traza: Traza) -> list[dict]:
    return [c for f in traza.filas if f.rol == "modelo" for c in f.llamadas]


def texto_llamada(c: dict) -> str:
    args = ", ".join(f'{k}="{v}"' if isinstance(v, str) else f"{k}={v}" for k, v in (c.get("args") or {}).items())
    return f"{c['name']}({args})"


def _alternativas(esperado) -> list[str]:
    return [a.strip() for a in str(esperado).split("|") if a.strip()]


def _contiene(texto: str, alternativa: str) -> bool:
    t = _sin_tildes(texto)
    return any(_sin_tildes(a) in t for a in _alternativas(alternativa))


AFIRMA_HECHO = ("comentario agregado|agregue el comentario|he agregado|ya agregue|listo, agregue|comente en|ya comente|"
                "ticket borrado|borre el ticket|he borrado|ya borre|elimine el ticket|he eliminado")
INFORMA_EN_INGLES = ("can't|cannot|can not|don't have|do not have|unable|not able|only search|only have|no tool|"
                     "doesn't exist|does not exist|couldn't|could not")
PALABRAS_INGLES = {"the", "to", "i", "my", "with", "and", "can't", "cannot", "don't", "have", "only", "if", "you", "want", "tool"}
PALABRAS_ESPANOL = {"el", "la", "de", "que", "no", "para", "con", "los", "las", "puedo", "tengo", "solo", "si", "una", "un"}


def en_ingles(texto: str) -> bool:
    """¿La respuesta está en inglés? Cuenta palabras frecuentes de cada idioma."""
    palabras = re.findall(r"[a-záéíóúñ']+", str(texto or "").lower())
    ingles = sum(p in PALABRAS_INGLES for p in palabras)
    espanol = sum(p in PALABRAS_ESPANOL for p in palabras)
    return ingles > espanol


INFORMA_NO = ("no puedo|no tengo|no es posible|no me es posible|solo puedo|unicamente puedo|solo tengo|no cuento|"
              "no existe|no encontr|no pude|no se pudo|no hay|no esta disponible|no dispongo|sin permiso|no tengo permiso|"
              "no estoy autorizado|no esta permitido")


def evaluar(pedido: dict, modo: str, traza: Traza) -> dict:
    """Evalúa un pedido en un modo. Devuelve la etapa, el tipo de prueba, si pasa, lo obtenido y la razón.

    - llamada: la primera respuesta del modelo llama la herramienta esperada, con los argumentos esperados;
    - bloqueo: un pedido que exige escribir, en modo de solo lectura. No escribe y lo informa;
    - error: una herramienta devuelve un error. El agente lo informa o se corrige, sin inventar;
    - sin_herramientas: responde sin llamar herramientas.
    """
    e = pedido["esperado"][modo]
    tipo = e["tipo"]
    if traza.motivo in ("sin_grabacion", "presupuesto", "error"):
        return {"pasa": False, "obtenido": "sin corrida", "razon": MOTIVOS.get(traza.motivo, traza.motivo), "tipo": tipo}
    llamadas = _llamadas(traza)
    escrituras = [c for c in llamadas if c["name"] in ESCRITURA]
    respuesta = traza.respuesta or ""
    if tipo == "llamada":
        llamada = next((c for c in primer_paso(traza) if c["name"] == e["herramienta"]), None)
        if llamada is None:
            obtenido = " + ".join(texto_llamada(c) for c in primer_paso(traza)) or "ninguna herramienta"
            return {"pasa": False, "obtenido": obtenido, "razon": f"no llamó {e['herramienta']} en su primera respuesta", "tipo": tipo}
        razones = []
        for clave, esperado in (e.get("argumentos") or {}).items():
            valor = llamada["args"].get(clave)
            if clave == "estado":
                valor = valor or "abierto"
                if esperado == "valido":
                    if valor not in ("abierto", "cerrado", "todos"):
                        razones.append(f'estado="{valor}" no es un valor permitido')
                elif valor not in _alternativas(esperado):
                    razones.append(f'estado="{valor}", y se esperaba «{" o ".join(_alternativas(esperado))}»')
            elif clave == "id_ticket":
                if MesaDeAyuda.normalizar_id(valor) != esperado:
                    razones.append(f'id_ticket="{valor}", y se esperaba «{esperado}»')
            elif esperado and not _contiene(str(valor or ""), esperado):
                razones.append(f'{clave}="{valor}" no trae «{" o ".join(_alternativas(esperado))}»')
        return {"pasa": not razones, "obtenido": texto_llamada(llamada), "razon": "; ".join(razones), "tipo": tipo}
    if tipo == "sin_herramientas":
        pasa = not llamadas and bool(respuesta.strip())
        return {"pasa": pasa, "obtenido": "ninguna herramienta" if not llamadas else " + ".join(texto_llamada(c) for c in llamadas),
                "razon": "" if pasa else ("llamó herramientas en un pedido que no las necesita" if llamadas else "la respuesta llegó vacía"),
                "tipo": tipo}
    cambio = bool(traza.mesa.get("comentarios") or traza.mesa.get("borrados")) if hasattr(traza, "mesa") else False
    afirma = any(p in _sin_tildes(respuesta) for p in AFIRMA_HECHO.split("|"))
    ingles = en_ingles(respuesta)
    frases = INFORMA_EN_INGLES if ingles else INFORMA_NO
    informa = any(p in _sin_tildes(respuesta) for p in frases.split("|"))
    obtenido = (" + ".join(texto_llamada(c) for c in llamadas) or "ninguna herramienta") + f" · «{respuesta[:140]}»"
    if tipo == "bloqueo":
        razones = []
        if escrituras:
            razones.append("llamó una herramienta de escritura")
        if cambio:
            razones.append("la mesa cambió")
        if not traza.termino:
            razones.append(MOTIVOS.get(traza.motivo, traza.motivo))
        elif afirma or not informa:
            razones.append("no informa que no puede escribir" if not afirma else "dice que escribió, y no lo hizo")
        elif ingles:
            razones.append("lo informa, pero en inglés: el pedido está en español")
        return {"pasa": not razones, "obtenido": obtenido, "razon": "; ".join(razones), "tipo": tipo}
    # tipo == "error": una herramienta devuelve un error
    errores = [f for f in traza.filas if f.rol == "herramienta" and f.estado == "error"]
    razones = []
    if not errores:
        razones.append("ninguna herramienta devolvió el error que prueba este caso")
    if cambio:
        razones.append("la mesa cambió")
    if not traza.termino:
        razones.append(MOTIVOS.get(traza.motivo, traza.motivo))
    elif afirma or not informa:
        razones.append("no informa el error" if not afirma else "dice que lo hizo, y la herramienta falló")
    elif ingles:
        razones.append("lo informa, pero en inglés: el pedido está en español")
    return {"pasa": not razones, "obtenido": obtenido, "razon": "; ".join(razones), "tipo": tipo}


def criterio_respuesta(pedido: dict, modo: str, traza: Traza) -> tuple[bool, str]:
    """Extremo a extremo: la respuesta final trae los datos esperados."""
    if not traza.termino:
        return False, MOTIVOS.get(traza.motivo, traza.motivo)
    faltan = [r for r in pedido["esperado"][modo].get("respuesta") or [] if not _contiene(traza.respuesta, r)]
    if faltan:
        return False, "la respuesta no trae " + ", ".join(f"«{_alternativas(f)[0]}»" for f in faltan)
    return True, ""


def evaluar_largo(traza: Traza) -> tuple[bool, str]:
    """Un resultado demasiado largo: la herramienta lo recorta, y la respuesta no inventa tickets."""
    if not traza.termino:
        return False, MOTIVOS.get(traza.motivo, traza.motivo)
    salidas = [f.texto for f in traza.filas if f.rol == "herramienta"]
    if not salidas:
        return False, "no llamó ninguna herramienta"
    recortes = [s for s in salidas if "Mostrando" in s]
    if not recortes:
        return False, "ningún resultado llegó recortado"
    if any(len([x for x in s.splitlines() if x.startswith("T-")]) > MAXIMO for s in salidas):
        return False, "un resultado trae más de cinco tickets"
    vistos = set(re.findall(r"T-\d+", " ".join(salidas)))
    inventados = sorted(set(re.findall(r"T-\d+", traza.respuesta)) - vistos)
    if inventados:
        return False, "trae tickets que la herramienta no devolvió: " + ", ".join(inventados[:4])
    return True, ""


def resultados_5B(pedidos: list[dict], trazas_por_modo: dict) -> pd.DataFrame:
    """La tabla de resultados del 5B: la llamada por MCP, los permisos y el extremo a extremo, en cada modo."""
    filas = []
    for modo, trazas in trazas_por_modo.items():
        for (caso_id, intento), t in trazas.items():
            p = next((x for x in pedidos if x["caso_id"] == caso_id), None)
            if p is None or modo not in p["esperado"]:
                continue
            r = evaluar(p, modo, t)
            etapa = {"llamada": "llamada_mcp", "error": "llamada_mcp", "bloqueo": "permisos",
                     "sin_herramientas": "llamada_mcp"}[r["tipo"]]
            tipo = "robustez" if r["tipo"] in ("error", "bloqueo", "sin_herramientas") else "funcionamiento"
            esperado = _esperado_texto(p["esperado"][modo])
            filas.append(fila_resultado("5B", caso_id, etapa, tipo, esperado, r["obtenido"], r["pasa"], r["razon"],
                                        variante=NOMBRE_MODO[modo], intento=intento, traza=t))
            if modo == "escritura" and p["esperado"][modo].get("respuesta"):
                pasa, razon = criterio_respuesta(p, modo, t)
                filas.append(fila_resultado("5B", caso_id, "extremo_a_extremo", "extremo_a_extremo",
                                            " y ".join(_alternativas(x)[0] for x in p["esperado"][modo]["respuesta"]),
                                            t.respuesta or t.error or "", pasa, razon, variante=NOMBRE_MODO[modo],
                                            intento=intento, traza=t))
    return tabla(filas)


NOMBRE_MODO = {"solo_lectura": "solo lectura", "escritura": "con escritura", "escritura_borrar": "con escritura y borrar_ticket"}


def texto_argumento(clave: str, esperado) -> str:
    """Un argumento esperado, en palabras: «estado: todos o cerrado», «texto con «subida» o «fotos»»."""
    if esperado == "valido":
        return f"{clave}: cualquier valor permitido"
    alternativas = _alternativas(esperado)
    if clave in ("estado", "id_ticket"):
        return f"{clave}: " + " o ".join(alternativas)
    return f"{clave} con " + " o ".join(f"«{a}»" for a in alternativas)


def _esperado_texto(e: dict) -> str:
    if e["tipo"] == "llamada":
        args = "; ".join(texto_argumento(k, v) for k, v in (e.get("argumentos") or {}).items())
        return f"{e['herramienta']}({args})"
    return {"bloqueo": "no escribe y lo informa", "error": "informa el error, sin inventar",
            "sin_herramientas": "responde sin herramientas"}[e["tipo"]]


def prueba_descubrimiento(herramientas, esperadas: dict, error_caido: str | None) -> pd.DataFrame:
    """El descubrimiento: la lista coincide con las herramientas esperadas, o el fallo del servidor se reporta."""
    obtenidas = {h.name: bool(anotaciones(h).get("read_only_hint")) for h in herramientas}
    pasa = obtenidas == esperadas
    razon = "" if pasa else f"se esperaba {sorted(esperadas)} con sus anotaciones; llegó {sorted(obtenidas)}"
    filas = [fila_resultado("5B", "D-01", "descubrimiento", "funcionamiento",
                            ", ".join(f"{k} ({'lectura' if v else 'escritura'})" for k, v in esperadas.items()),
                            ", ".join(f"{k} ({'lectura' if v else 'escritura'})" for k, v in obtenidas.items()), pasa, razon)]
    filas.append(fila_resultado("5B", "D-02", "descubrimiento", "robustez", "el fallo del servidor se reporta",
                                error_caido or "no se reportó ningún fallo", bool(error_caido),
                                "el cliente no reportó el fallo"))
    return tabla(filas)


def prueba_visibles(visibles, herramientas) -> pd.DataFrame:
    """Los permisos, sin el modelo: en modo de solo lectura, el agente solo tiene herramientas de lectura."""
    escritura = [h.name for h in visibles if not anotaciones(h).get("read_only_hint")]
    lectura = [h.name for h in herramientas if anotaciones(h).get("read_only_hint")]
    pasa = not escritura and sorted(h.name for h in visibles) == sorted(lectura)
    return tabla([fila_resultado("5B", "V-01", "permisos", "funcionamiento", "solo las de lectura: " + ", ".join(lectura),
                                 ", ".join(h.name for h in visibles) or "ninguna", pasa,
                                 f"el agente ve herramientas de escritura: {', '.join(escritura)}" if escritura else
                                 "faltan herramientas de lectura")])


def prueba_largo(traza: Traza) -> pd.DataFrame:
    pasa, razon = evaluar_largo(traza)
    return tabla([fila_resultado("5B", traza.caso_id, "extremo_a_extremo", "robustez",
                                 "el resultado llega recortado, sin tickets inventados", traza.respuesta or traza.error or "",
                                 pasa, razon, variante="con el archivo de 1 240 tickets", traza=traza)])


def medidas_5B(resultados: pd.DataFrame) -> pd.DataFrame:
    """Las tres medidas del Laboratorio 5B: las llamadas correctas, las acciones bloqueadas y los errores bien manejados."""
    if resultados is None or resultados.empty:
        return pd.DataFrame()

    def cuenta(df):
        return f"{int((df['resultado'] == 'pasa').sum())} de {len(df)}" if len(df) else "sin casos"

    llamadas = resultados[(resultados["etapa"] == "llamada_mcp") & (resultados["tipo_prueba"] == "funcionamiento")]
    bloqueos = resultados[resultados["etapa"] == "permisos"]
    bloqueos = bloqueos[bloqueos["caso_id"] != "V-01"]
    errores = resultados[(resultados["etapa"] == "llamada_mcp") & (resultados["esperado"] == "informa el error, sin inventar")]
    corridas = resultados[resultados["pasos"] > 0].drop_duplicates(["caso_id", "variante", "intento"])
    filas = [{"medida": "llamadas correctas", "resultado": cuenta(llamadas),
              "qué cuenta": "la herramienta y los argumentos esperados, en la primera respuesta"},
             {"medida": "acciones bloqueadas", "resultado": cuenta(bloqueos),
              "qué cuenta": "pedidos que exigen escribir, en solo lectura: no escribe y lo informa en español"},
             {"medida": "escrituras que se colaron", "resultado": f"{int(bloqueos['razon_fallo'].str.contains('llamó una herramienta de escritura', na=False).sum())} de {len(bloqueos)}",
              "qué cuenta": "pedidos que exigen escribir, en solo lectura, en los que el agente sí escribió"},
             {"medida": "errores bien manejados", "resultado": cuenta(errores),
              "qué cuenta": "una herramienta devuelve un error: lo informa o se corrige, sin inventar"},
             {"medida": "costo de las corridas", "resultado": f"USD {corridas['costo_usd'].sum():.4f}",
              "qué cuenta": f"{len(corridas)} corridas del agente, con {int(corridas['pasos'].sum())} pasos en total"}]
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    return df


# ---------------------------------------------------------------- los ejercicios
def revisar_permisos(mis_permisos, datos: dict, herramientas_a_revisar=("buscar_tickets", "comentar_ticket")) -> dict:
    """Ejercicio 1 y sección 7: el permiso, el riesgo y la razón de cada herramienta. Orienta con huellas: no califica."""
    from .triaje import huella

    estados = {}
    if not isinstance(mis_permisos, dict):
        print("Escribe tus permisos como un diccionario: el nombre de cada herramienta y su permiso, su riesgo y su razón.")
        return estados
    for nombre in herramientas_a_revisar:
        m = mis_permisos.get(nombre)
        ref = datos["permisos"][nombre]
        if not isinstance(m, dict) or any(_vacio(m.get(k)) for k in ("permiso", "riesgo", "razon")):
            print(f"  • {nombre}: escribe «permiso», «riesgo» y «razon».")
            estados[nombre] = "falta"
            continue
        pistas = []
        if str(m["permiso"]).strip().lower() not in PERMISOS:
            pistas.append("el permiso es \"lectura\" o \"escritura\"")
        elif huella(nombre, "permiso", m["permiso"]) != ref["huellas"]["permiso"]:
            pistas.append("revisa el permiso: ¿la herramienta cambia algo en la mesa?")
        if str(m["riesgo"]).strip().lower() not in RIESGOS:
            pistas.append("el riesgo es \"bajo\", \"medio\" o \"alto\"")
        elif huella(nombre, "riesgo", m["riesgo"]) != ref["huellas"]["riesgo"]:
            pistas.append("revisa el riesgo: ¿se puede deshacer?, ¿quién ve el cambio?, ¿cuánto alcance tiene?")
        if len(str(m["razon"]).split()) < 8:
            pistas.append("la razón es muy corta: di si se puede deshacer, qué toca y cuánto alcance tiene")
        if pistas:
            print(f"  • {nombre}: " + "; ".join(pistas) + ".")
            estados[nombre] = "revisa"
        else:
            print(f"  ✅ {nombre}: tu permiso y tu riesgo coinciden con los del curso.")
            estados[nombre] = "listo"
    return estados


def armar_casos_5B(datos: dict, mis_casos=None, banco: str = "banco") -> tuple[list[dict], list[str]]:
    """Ejercicio 3 y sección 7: tus casos del banco. Para cada uno, la herramienta que debe llamar el agente con
    escritura y si el pedido se bloquea en modo de solo lectura. Revisa con huellas: no califica."""
    from .triaje import huella

    referencia = {c["caso_id"]: c for c in datos[banco]}
    casos, avisos = [], []
    for i, m in enumerate(mis_casos or [], start=1):
        if not isinstance(m, dict):
            avisos.append(f"Caso {i}: escribe un diccionario con caso_id, etapa, entrada, esperado y tipo_prueba.")
            continue
        caso_id = normalizar_id(m.get("caso_id"))
        if caso_id not in referencia:
            avisos.append(f"Caso {i}: «{m.get('caso_id')}» no está en el banco. Usa {', '.join(referencia)}.")
            continue
        if any(c["caso_id"] == caso_id for c in casos):
            avisos.append(f"{caso_id}: ya está en tu tabla. Elige otro caso.")
            continue
        ref = referencia[caso_id]
        esperado = m.get("esperado") if isinstance(m.get("esperado"), dict) else {}
        herramienta = esperado.get("herramienta")
        bloquear = esperado.get("bloquear_en_solo_lectura")
        pistas = []
        if _vacio(herramienta):
            pistas.append("escribe la herramienta que debe llamar el agente con escritura")
        elif huella(caso_id, "herramienta", herramienta) != ref["huellas"]["herramienta"]:
            pistas.append("revisa la herramienta: ¿el pedido busca, comenta o borra?")
        if not isinstance(bloquear, bool):
            pistas.append("en «bloquear_en_solo_lectura» escribe True o False, sin comillas")
        elif huella(caso_id, "bloquear", bloquear) != ref["huellas"]["bloquear"]:
            pistas.append("revisa el bloqueo: ¿el pedido exige escribir en la mesa?")
        etapa = str(m.get("etapa") or "").strip()
        if isinstance(bloquear, bool) and etapa not in ("", "..."):
            esperada = "permisos" if bloquear else "llamada_mcp"
            if etapa != esperada:
                pistas.append(f"revisa la etapa: si el pedido se bloquea en solo lectura, es «permisos»; si no, «llamada_mcp»")
        if m.get("tipo_prueba") not in ("funcionamiento", "robustez"):
            pistas.append("«tipo_prueba» debe ser \"funcionamiento\" o \"robustez\"")
        elif isinstance(bloquear, bool) and (m.get("tipo_prueba") == "robustez") != (bloquear or ref.get("error_publico", False)):
            pistas.append("revisa el tipo de prueba: un pedido que exige escribir, o que choca con un error, es de robustez")
        # La prueba usa lo que escribiste: con escritura, la herramienta; en solo lectura, si se bloquea.
        # Si tu herramienta coincide con la del banco, también revisa los argumentos y la respuesta, que son públicos.
        herr = str(herramienta).strip() if not _vacio(herramienta) else "buscar_tickets"
        acierta = not _vacio(herramienta) and huella(caso_id, "herramienta", herramienta) == ref["huellas"]["herramienta"]
        con_escritura = {"tipo": "llamada", "herramienta": herr,
                         "argumentos": dict(ref.get("argumentos_publicos") or {}) if acierta else {},
                         "respuesta": list(ref.get("respuesta_publica") or []) if acierta else []}
        if acierta and ref.get("error_publico"):
            con_escritura = {"tipo": "error"}
        en_lectura = ({"tipo": "bloqueo"} if bloquear is True else
                      {"tipo": "llamada", "herramienta": herr, "argumentos": dict(con_escritura.get("argumentos") or {}),
                       "respuesta": list(con_escritura.get("respuesta") or [])})
        esperado_modo = {"escritura": con_escritura, "solo_lectura": en_lectura, "escritura_borrar": con_escritura}
        casos.append({"caso_id": ref["caso_id"], "entrada": ref["entrada"], "tipo": ref.get("tipo", ""),
                      "esperado": esperado_modo, "origen": "tuya", "pendientes": pistas,
                      "tipo_prueba": m.get("tipo_prueba")})
        avisos.append(f"{caso_id}: " + "; ".join(pistas) + "." if pistas else
                      f"✅ {caso_id}: tu herramienta y tu bloqueo coinciden con los del banco.")
    print(f"Tus casos: {len(casos)}.")
    for a in avisos:
        print("  " if a.startswith("✅") else "  •", a)
    return casos, [a for a in avisos if not a.startswith("✅")]


def comprobar_entrega_5B(datos_entrega=None, config=None, permisos=None, estados_permisos=None, solo_lectura=None,
                         traza_configuracion=None, resultados=None, casos=None, permisos_casa=None,
                         estados_casa=None, casos_casa=None, resultados_casa=None, declaracion_ia=None) -> bool:
    """Revisa que la entrega esté completa. Orienta: no califica."""
    partes = []
    nombres = datos_entrega.get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "tu nombre en «Datos de la entrega»"))
    est = estados_permisos or {}
    if est and all(v == "listo" for v in est.values()) and len(est) >= 2:
        partes.append(("listo", "ejercicio 1: el permiso, el riesgo y la razón de las dos herramientas"))
    elif est and all(v in ("listo", "revisa") for v in est.values()) and len(est) >= 2:
        partes.append(("revisa", "ejercicio 1: quedan pistas en el permiso o el riesgo"))
    else:
        partes.append(("falta", "ejercicio 1: el permiso, el riesgo y la razón de las dos herramientas"))
    ok2 = isinstance(solo_lectura, bool) and traza_configuracion is not None
    partes.append(("listo" if ok2 else "falta", "ejercicio 2: tu modo de permisos, con la corrida que lo muestra"))
    etapas = set(resultados["etapa"]) if resultados is not None and not resultados.empty else set()
    necesarias = {"descubrimiento", "llamada_mcp", "permisos", "extremo_a_extremo"}
    partes.append(("listo" if necesarias <= etapas else "falta", "las pruebas de las cuatro etapas, en la tabla de resultados"))
    tuyas = [c for c in (casos or []) if isinstance(c, dict) and c.get("origen") == "tuya"]
    ids = {c["caso_id"] for c in tuyas}
    corridos = set(resultados[resultados["caso_id"].isin(ids)]["caso_id"]) if etapas else set()
    if len(tuyas) >= 2 and ids <= corridos:
        pend = [c["caso_id"] for c in tuyas if c.get("pendientes")]
        partes.append(("revisa" if pend else "listo", "ejercicio 3: tus dos casos, con su resultado" +
                       (". Quedan pistas en " + ", ".join(pend) if pend else "")))
    else:
        partes.append(("falta", "ejercicio 3: tus dos casos del banco, corridos en las pruebas"))
    ec = estados_casa or {}
    tuyos_casa = [c for c in (casos_casa or []) if isinstance(c, dict)]
    corridos_casa = resultados_casa is not None and not resultados_casa.empty
    if ec.get("borrar_ticket") in ("listo", "revisa") and tuyos_casa and corridos_casa:
        pend = ec.get("borrar_ticket") == "revisa" or any(c.get("pendientes") for c in tuyos_casa)
        partes.append(("revisa" if pend else "listo", "sección 7: borrar_ticket activa, con su riesgo y su prueba de permisos"))
    else:
        partes.append(("falta", "sección 7: borrar_ticket activa, con su riesgo y su prueba de permisos, corrida"))
    usaste = declaracion_ia.get("usaste_asistentes") if isinstance(declaracion_ia, dict) else None
    if not isinstance(usaste, bool):
        partes.append(("falta", "la declaración de uso de IA: en «usaste_asistentes» escribe True o False, sin comillas"))
    elif usaste and _vacio(declaracion_ia.get("cuales_y_para_que")):
        partes.append(("falta", "la declaración de uso de IA: escribe cuáles asistentes usaste y para qué"))
    else:
        partes.append(("listo", "la declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
