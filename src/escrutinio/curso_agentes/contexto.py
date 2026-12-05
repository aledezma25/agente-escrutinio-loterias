"""Lo propio del Laboratorio 6A: la ventana de contexto.

- La conversación fija de soporte del ticket T-4127, los 3 000 registros ficticios y la herramienta que los busca.
- Inspector: un middleware que anota lo que recibe el modelo en cada llamada, capa por capa. Usa wrap_model_call,
  que ve también las instrucciones y las ediciones de ContextEditingMiddleware.
- correr_6A: corre el agente con la historia y la pregunta final. Mide cada llamada al modelo, también la del resumen.
- Las variantes de los controles, el permiso para las variantes caras, las tres pruebas de la capa de evaluación,
  las medidas por variante, sus gráficos, el banco de preguntas y la comprobación de la entrega.

Los tokens de cada capa se cuentan con count_tokens_approximately, de LangChain: unos 4 caracteres por token. Es el
contador que usan SummarizationMiddleware y ContextEditingMiddleware para decidir cuándo actuar, y no usa internet.
El total de cada llamada sale de los metadatos de uso: es el conteo de Claude, el que se cobra.
"""
import html
import json
import re
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from IPython.display import HTML, display
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.messages.utils import count_tokens_approximately

from .formato import miles
from .modelo_grabado import ErrorGrabado, ModeloGrabado, SinGrabacion
from .precios import PRECIOS, costo_usd
from .pruebas import _vacio, contiene_dato, normalizar, normalizar_id, plural
from .resultados import fila_resultado, tabla

LAB = "6A"
CAPAS = ["instrucciones", "memoria", "conversación", "resultados", "resumen"]
COLORES_CAPA = {"instrucciones": "#6366f1", "memoria": "#a855f7", "conversación": "#0ea5e9",
                "resultados": "#f59e0b", "resumen": "#10b981"}
ESTILO_CAJA = "border:1px solid rgba(128,128,128,0.45);border-radius:8px;padding:10px 14px;margin:6px 0;color:inherit"
VARIANTES_DE_CLASE = ["sin_control", "recortar_8", "resumir_por_defecto", "resumir_todo", "limitar_20"]
ALTERNATIVAS = {"3 412": "3 412|3412|3.412|3,412", "Android 15": "Android 15", "cuatro partes": "cuatro partes|4 partes",
                "#241": "#241|PR 241|pull request 241|241", "890": "890"}


# ================================================================ los datos
def cargar_conversacion(carpeta=None) -> dict:
    """Lee la conversación, los registros, los controles, las variantes y el banco del laboratorio."""
    carpeta = Path(carpeta) if carpeta else Path.cwd()
    return json.loads((carpeta / "datos" / "conversacion_6A.json").read_text(encoding="utf-8"))


def registros(datos: dict, texto: str, limite: int | None = None) -> str:
    """La búsqueda en los registros: las líneas que contienen el texto. Con un límite, recorta y avisa cuántas había."""
    texto = (texto or "").strip()
    todas = datos["registros"]
    coinciden = [linea for linea in todas if texto.lower() in linea.lower()] if texto else list(todas)
    if not coinciden:
        return f"No hay líneas con «{texto}»."
    if limite is not None and len(coinciden) > limite:
        return "\n".join(coinciden[:limite]) + f"\nMostrando {limite} de {miles(len(coinciden))} líneas. Usa un texto más preciso."
    return "\n".join(coinciden)


def turnos(datos: dict, distractores: bool = False) -> list[list[str]]:
    """Los turnos de la conversación. Con distractores, suma dos turnos de otro ticket antes de «Volvió a fallar»."""
    lista = [list(t) for t in datos["conversacion"]]
    if distractores:
        marca = datos["distractores"]["antes_del_turno"]
        i = next(n for n, (_, texto) in enumerate(lista) if marca in texto)
        lista = lista[:i] + [list(t) for t in datos["distractores"]["turnos"]] + lista[i:]
    return lista


def historia(datos: dict, limite: int | None = None, distractores: bool = False) -> list:
    """La conversación como mensajes de LangChain. Cada búsqueda va con su llamada y su resultado.

    Con un límite, cada resultado de la búsqueda llega recortado, como si la herramienta hubiera tenido ese límite
    desde el principio de la conversación.
    """
    mensajes, n = [], 0
    for rol, texto in turnos(datos, distractores):
        if rol == "usuario":
            mensajes.append(HumanMessage(texto))
        elif rol == "asistente":
            mensajes.append(AIMessage(texto))
        else:  # la búsqueda: la pide el mensaje anterior del asistente, y su resultado llega como ToolMessage
            n += 1
            llamada = {"name": "buscar_en_registros", "args": {"texto": texto}, "id": f"llamada_{n}", "type": "tool_call"}
            anterior = mensajes[-1]
            if isinstance(anterior, AIMessage) and not anterior.tool_calls:
                mensajes[-1] = AIMessage(anterior.content, tool_calls=[llamada])
            else:
                mensajes.append(AIMessage("", tool_calls=[llamada]))
            mensajes.append(ToolMessage(registros(datos, texto, limite), tool_call_id=llamada["id"], name="buscar_en_registros"))
    return mensajes


def contar_tokens(mensaje) -> int:
    """Los tokens de un mensaje, contados con count_tokens_approximately de LangChain: unos 4 caracteres por token."""
    return int(count_tokens_approximately([mensaje]))


def _texto(m) -> str:
    contenido = getattr(m, "content", "")
    if isinstance(contenido, str):
        texto = contenido
    else:
        texto = "".join(b.get("text", "") if isinstance(b, dict) else str(b) for b in contenido)
    for c in getattr(m, "tool_calls", None) or []:
        texto += f" {c['name']}({json.dumps(c.get('args', {}), ensure_ascii=False)})"
    return texto.strip()


def capa_de(m) -> str:
    """La capa del contexto de un mensaje: conversación, resultados de herramientas o resumen."""
    if isinstance(m, ToolMessage) or getattr(m, "type", "") == "tool":
        return "resultados"
    if getattr(m, "additional_kwargs", {}).get("lc_source") == "summarization":
        return "resumen"
    return "conversación"


def mostrar_conversacion(datos: dict, limite: int | None = None) -> None:
    """La conversación fija, turno por turno, con los tokens de cada mensaje."""
    filas = []
    for i, m in enumerate(historia(datos, limite)):
        rol = {"human": "usuario", "ai": "asistente", "tool": "herramienta"}.get(m.type, m.type)
        texto = _texto(m)
        if m.type == "tool":
            lineas = m.content.count("\n") + 1
            texto = f"{miles(lineas)} líneas · «{m.content.splitlines()[0][:70]}…»"
        filas.append({"#": i + 1, "quién": rol, "contenido": texto[:150] + ("…" if len(texto) > 150 else ""),
                      "tokens (aprox.)": contar_tokens(m)})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left", "white-space": "pre-wrap"}))
    total = int(df["tokens (aprox.)"].sum())
    resultados = int(sum(f["tokens (aprox.)"] for f in filas if f["quién"] == "herramienta"))
    print(f"{len(filas)} mensajes · {miles(total)} tokens aproximados · los resultados de la herramienta son "
          f"{miles(resultados)}, el {100 * resultados / max(total, 1):.1f} %.")


# ================================================================ el inspector y el medidor
def _foto(request, datos: dict | None = None) -> dict:
    """Lo que recibe el modelo en una llamada: las instrucciones y cada mensaje, con su capa y sus tokens."""
    sistema = request.system_message.text if getattr(request, "system_message", None) is not None else ""
    memoria = (datos or {}).get("memoria", "")
    filas = []
    if sistema:
        if memoria and memoria in sistema:
            instrucciones = sistema.replace(memoria, "").strip()
            filas.append({"capa": "instrucciones", "tipo": "system", "tokens": contar_tokens(HumanMessage(instrucciones)),
                          "texto": instrucciones})
            filas.append({"capa": "memoria", "tipo": "system", "tokens": contar_tokens(HumanMessage(memoria)), "texto": memoria})
        else:
            filas.append({"capa": "instrucciones", "tipo": "system", "tokens": contar_tokens(HumanMessage(sistema)),
                          "texto": sistema})
    for m in request.messages:
        filas.append({"capa": capa_de(m), "tipo": m.type, "tokens": contar_tokens(m), "texto": _texto(m)})
    capas = {c: sum(f["tokens"] for f in filas if f["capa"] == c) for c in CAPAS}
    return {"sistema": sistema, "mensajes": filas, "capas": capas, "tokens_aprox": sum(capas.values())}


try:
    from langchain.agents.middleware import AgentMiddleware

    class Inspector(AgentMiddleware):
        """Anota lo que recibe el modelo en cada llamada del agente: cada capa del contexto y sus tokens.

        Va al final de la lista de middleware: así ve la llamada tal como llega al modelo, con las instrucciones y
        con las ediciones de los controles. No cambia nada: solo mira.
        """

        def __init__(self, datos: dict | None = None):
            super().__init__()
            self.datos = datos
            self.llamadas = []

        def wrap_model_call(self, request, handler):
            self.llamadas.append(_foto(request, self.datos))
            return handler(request)

        async def awrap_model_call(self, request, handler):
            self.llamadas.append(_foto(request, self.datos))
            return await handler(request)
except ImportError:  # pragma: no cover — el módulo también se importa en sesiones sin middleware
    Inspector = None


class MedidorContexto(BaseCallbackHandler):
    """Anota cada llamada al modelo: sus tokens, su latencia y si es la llamada del resumen."""

    def __init__(self):
        self.inicio, self.resumen, self.llamadas = {}, {}, []

    def on_chat_model_start(self, serialized, messages, *, run_id, metadata=None, **kwargs):
        self.inicio[run_id] = time.perf_counter()
        self.resumen[run_id] = (metadata or {}).get("lc_source") == "summarization"

    def on_llm_end(self, response, *, run_id, **kwargs):
        try:
            mensaje = response.generations[0][0].message
        except (IndexError, AttributeError):
            return
        uso = getattr(mensaje, "usage_metadata", None) or {}
        meta = getattr(mensaje, "response_metadata", None) or {}
        medida = time.perf_counter() - self.inicio.get(run_id, time.perf_counter())
        self.llamadas.append({
            "resumen": self.resumen.get(run_id, False),
            "tokens_entrada": int(uso.get("input_tokens", 0) or 0),
            "tokens_salida": int(uso.get("output_tokens", 0) or 0),
            "latencia_s": float(meta["latencia_s"]) if meta.get("latencia_s") is not None else medida,
        })


# ================================================================ correr el agente
@dataclass
class Corrida:
    """Una corrida del agente con la historia y una pregunta final, con sus medidas."""

    caso_id: str
    variante: str
    intento: int
    pregunta: str
    nota: str = ""
    resumen: str | None = None
    llamadas: list = field(default_factory=list)       # cada llamada al modelo, también la del resumen
    fotos: list = field(default_factory=list)          # lo que vio el modelo en cada llamada del agente
    llamadas_herramientas: int = 0
    tokens_entrada: int = 0
    tokens_salida: int = 0
    costo_usd: float = 0.0
    latencia_s: float = 0.0
    error: str | None = None
    motivo: str = "respuesta"
    modo: str = "grabado"
    modelo: str = ""
    grabada_por_costo: bool = False

    @property
    def pasos(self) -> int:
        return sum(1 for c in self.llamadas if not c["resumen"])

    @property
    def tokens_ultima_llamada(self) -> int:
        agente = [c for c in self.llamadas if not c["resumen"]]
        return agente[-1]["tokens_entrada"] if agente else 0

    @property
    def tokens_resumen(self) -> int:
        return sum(c["tokens_entrada"] for c in self.llamadas if c["resumen"])


def _nombre_modelo(config, modelo) -> str:
    if isinstance(modelo, ModeloGrabado):
        return modelo.nombre_modelo
    return getattr(config, "nombre_modelo", "") if config is not None else ""


def _explicar(error: Exception) -> tuple[str, str]:
    from .traza import _explicar as explicar

    return explicar(error)


def correr_6A(agente, inspector, historia_mensajes: list, pregunta: str, config=None, modelo=None, caso_id: str = "P-01",
              variante: str = "", intento: int = 1) -> Corrida:
    """Corre el agente con la historia y la pregunta final. Mide cada llamada al modelo, también la del resumen.

    No detiene el notebook: una llamada sin grabación, un límite o un error quedan en la corrida, con su motivo.
    """
    from .traza import _intento, _sin_presupuesto

    nombre = _nombre_modelo(config, modelo)
    modo = "grabado" if isinstance(modelo, ModeloGrabado) else getattr(config, "modo", "en_vivo")
    corrida = Corrida(caso_id=caso_id, variante=variante, intento=intento, pregunta=pregunta, modo=modo, modelo=nombre)
    falta = _sin_presupuesto(config) if modo == "en_vivo" else None
    if falta:
        corrida.error, corrida.motivo = falta, "presupuesto"
        return corrida
    medidor = MedidorContexto()
    cfg = {"callbacks": [medidor], "configurable": {"thread_id": f"{caso_id}-{intento}-{uuid.uuid4().hex[:6]}"}}
    nuevos, resumen, limite = [], None, False
    try:
        with _intento(modelo, intento):
            entrada = {"messages": list(historia_mensajes) + [HumanMessage(pregunta)]}
            for paso in agente.stream(entrada, cfg, stream_mode="updates"):
                for nodo, valor in paso.items():
                    mensajes = valor.get("messages", []) if isinstance(valor, dict) else []
                    for m in mensajes:
                        if getattr(m, "additional_kwargs", {}).get("lc_source") == "summarization":
                            resumen = _texto(m)
                        elif nodo == "model" and isinstance(m, AIMessage):
                            nuevos.append(m)
                        elif nodo == "tools" and isinstance(m, ToolMessage):
                            nuevos.append(m)
                        elif "ModelCallLimit" in nodo and isinstance(m, AIMessage):
                            limite = True
                            nuevos.append(m)
    except Exception as e:  # noqa: BLE001 — se explica en la corrida
        corrida.motivo, corrida.error = _explicar(e)
    corrida.llamadas = medidor.llamadas
    corrida.fotos = list(getattr(inspector, "llamadas", []) or [])
    corrida.resumen = resumen
    corrida.llamadas_herramientas = sum(len(m.tool_calls or []) for m in nuevos if isinstance(m, AIMessage))
    finales = [m for m in nuevos if isinstance(m, AIMessage) and not m.tool_calls]
    if corrida.error is None:
        if limite:
            corrida.motivo, corrida.error = "limite", "El límite de llamadas al modelo detuvo al agente."
        elif finales:
            corrida.nota = _texto(finales[-1])
        else:
            corrida.motivo, corrida.error = "excepcion", "La corrida terminó sin una respuesta final."
    corrida.tokens_entrada = sum(c["tokens_entrada"] for c in medidor.llamadas)
    corrida.tokens_salida = sum(c["tokens_salida"] for c in medidor.llamadas)
    corrida.costo_usd = sum(costo_usd(nombre, c["tokens_entrada"], c["tokens_salida"]) for c in medidor.llamadas)
    corrida.latencia_s = round(sum(c["latencia_s"] for c in medidor.llamadas), 3)
    if config is not None and getattr(config, "modo", "") == "en_vivo" and modo == "en_vivo":
        config.llamadas += len(medidor.llamadas)
        config.tokens += corrida.tokens_entrada + corrida.tokens_salida
    return corrida


# ================================================================ las variantes y el permiso para las caras
def variante(datos: dict, variante_id: str) -> dict:
    v = next((x for x in datos["variantes"] if x["id"] == variante_id), None)
    if v is None:
        raise ValueError(f"No conozco la variante «{variante_id}». Las variantes son: "
                         + ", ".join(x["id"] for x in datos["variantes"]) + ".")
    return v


def id_de(control: str, parametro) -> str:
    """El nombre de la variante que corresponde a un control y su parámetro: recortar y 8 dan «recortar_8»."""
    if control == "sin_control":
        return "sin_control"
    if control == "resumir":
        return "resumir_todo" if parametro is None else "resumir_por_defecto"
    return f"{control}_{parametro}"


_GRABADOS: dict = {}


def modelo_para(config, modelo, variante_id: str, datos: dict, permitir_caras: bool = False):
    """El modelo con el que corre una variante. En vivo, una variante cara usa su grabación, salvo que la permitas.

    Cuesta unos USD 0.08 por llamada porque pasa de 100 000 tokens. Así el crédito del curso alcanza para todos.
    """
    from .modelo_grabado import modelo_grabado

    v = variante(datos, variante_id)
    if getattr(config, "modo", "grabado") != "en_vivo" or not v["cara"] or permitir_caras:
        return modelo
    clave = str(getattr(config, "carpeta", ""))
    if clave not in _GRABADOS:
        _GRABADOS[clave] = modelo_grabado(config)
    print(f"«{v['nombre']}» es una variante cara: pasa de 100 000 tokens y cuesta unos USD 0.08 por llamada. "
          "Uso su grabación. Para correrla en vivo, cambia PERMITIR_LLAMADAS_CARAS a True en la sección 1.2.")
    return _GRABADOS[clave]


def correr_variante_6A(variante_id: str, armar_control, crear_agente, datos: dict, config, modelo,
                       permitir_caras: bool = False, intentos: int | None = None, pregunta: str | None = None,
                       distractores: bool = False, caso_id: str | None = None) -> dict:
    """Corre una variante con la pregunta final, en cada intento. Devuelve {(caso, intento): Corrida}.

    armar_control y crear_agente son las funciones de las celdas del notebook: el mismo código que lee el estudiante.
    """
    v = variante(datos, variante_id)
    m = modelo_para(config, modelo, variante_id, datos, permitir_caras)
    grabada = m is not modelo
    k = intentos or v["intentos"]
    pregunta = pregunta or datos["pregunta_final"]
    caso_id = caso_id or ("D-01" if distractores else "P-01")
    salida = {}
    for intento in range(1, k + 1):
        control, limite = armar_control(m, v["control"], v["parametro"])
        agente, inspector = crear_agente(m, control, limite)
        h = historia(datos, limite, distractores)
        corrida = correr_6A(agente, inspector, h, pregunta, config, m, caso_id=caso_id, variante=variante_id,
                            intento=intento)
        corrida.grabada_por_costo = grabada
        salida[(caso_id, intento)] = corrida
    return salida


def correr_variantes_6A(variantes: list, armar_control, crear_agente, datos: dict, config, modelo,
                        permitir_caras: bool = False, intentos: int | None = None) -> dict:
    """Corre varias variantes con la pregunta final. Devuelve {variante: {(caso, intento): Corrida}}."""
    salida = {}
    for v in variantes:
        k = min(intentos, variante(datos, v)["intentos"]) if intentos else None
        salida[v] = correr_variante_6A(v, armar_control, crear_agente, datos, config, modelo, permitir_caras, k)
    return salida


# ================================================================ la nota y las pruebas
def evaluar_nota(nota: str, esperados: list[str], distractores: list[str] | None = None) -> tuple[bool, str]:
    """¿La nota trae todos los datos esperados, y ninguno de los distractores? Devuelve (pasa, razón del fallo)."""
    if not nota or not nota.strip():
        return False, "no hubo respuesta"
    faltan = [d for d in esperados if not contiene_dato(nota, ALTERNATIVAS.get(d, d))]
    sobran = [d for d in (distractores or []) if contiene_dato(nota, d)]
    if sobran:
        return False, "trae datos del otro ticket: " + ", ".join(sobran)
    if not faltan:
        return True, ""
    usa_memoria = "4.2.1" in faltan and contiene_dato(nota, "4.2")
    n = normalizar(nota)
    dice_falta = any(s in n for s in ("no tengo", "no encuentro", "no aparece", "necesito", "pasame", "puedes darme",
                                      "indicame", "no se "))
    otros = [d for d in faltan if not (usa_memoria and d == "4.2.1")]
    razones = []
    if otros:
        razones.append(("dice que le faltan " if dice_falta else "le faltan ") + ", ".join(otros))
    if usa_memoria:
        m = re.search(r"4\.2(?!\.\d)", nota)
        cita = f": «…{nota[max(0, m.start() - 40):m.end() + 20].strip()}…»" if m else ""
        razones.append(f"usó la versión 4.2 de la memoria del equipo, no la 4.2.1 del ticket{cita}")
    return False, "; ".join(razones)


def contar_lineas(texto: str) -> int:
    """Cuántas líneas del registro trae un resultado de la búsqueda, sin contar el aviso del límite."""
    return _lineas_resultado(texto)[0]


def _lineas_resultado(texto: str) -> tuple[int, bool]:
    """Cuántas líneas del registro trae un resultado, sin contar el aviso «Mostrando N de M líneas», y si lo trae."""
    lineas = [x for x in str(texto).split("\n") if x.strip()]
    aviso = any(x.startswith("Mostrando ") for x in lineas)
    return sum(1 for x in lineas if not x.startswith("Mostrando ")), aviso


def _contexto_texto(foto: dict) -> str:
    return "\n".join(f["texto"] for f in foto["mensajes"])


def prueba_ensamblado(corridas: dict, datos: dict) -> pd.DataFrame:
    """Ensamblado del contexto: antes de la última llamada, el contexto trae la instrucción y los tres datos clave.

    Robustez, con la conversación muy larga: el contexto excluye lo que el control recortó, resumió o borró.
    """
    filas = []
    primer_turno = datos["conversacion"][0][1]
    for v, corrida_por_intento in corridas.items():
        c = corrida_por_intento.get(("P-01", 1))
        if c is None or not c.fotos:
            continue
        foto = c.fotos[-1]
        texto = _contexto_texto(foto)
        tiene_instr = datos["instrucciones"][:60] in foto["sistema"]
        faltan = [d for d in datos["datos_clave"] if d not in texto]
        pasa = tiene_instr and not faltan
        razon = "" if pasa else ("faltan las instrucciones" if not tiene_instr else
                                 f"faltan {', '.join(faltan)} en lo que recibe el modelo")
        filas.append(fila_resultado(LAB, "E-01", "ensamblado", "funcionamiento",
                                    "las instrucciones y " + ", ".join(datos["datos_clave"]),
                                    f"instrucciones: {'sí' if tiene_instr else 'no'} · faltan: {', '.join(faltan) or 'nada'}",
                                    pasa, razon, variante=v, modo=c.modo, modelo=c.modelo))
        control = variante(datos, v)["control"]
        n_hist = len(historia(datos))
        n_vistos = sum(1 for f in foto["mensajes"] if f["tipo"] != "system")
        if control == "sin_control":
            pasa_r, obtenido = False, f"recibe los {n_hist + 1} mensajes: {miles(foto['tokens_aprox'])} tokens aproximados"
            razon_r = "no excluye nada: la conversación entera entra en cada llamada"
        elif control == "recortar":
            pasa_r = primer_turno not in texto
            obtenido = f"recibe {n_vistos} de {n_hist + 1} mensajes"
            razon_r = "" if pasa_r else "el primer mensaje sigue en el contexto"
        elif control == "resumir":
            hay = any(f["capa"] == "resumen" for f in foto["mensajes"])
            pasa_r = hay and n_vistos < n_hist
            obtenido = f"recibe {n_vistos} mensajes, {'con' if hay else 'sin'} resumen"
            razon_r = "" if pasa_r else "no cambió la conversación por un resumen"
        else:  # limitar: cada resultado llega recortado; si el contexto pasa de 6 000 tokens, se borran los viejos
            marca = datos["controles"]["marca_borrado"]
            limite = variante(datos, v)["parametro"]
            borrados = sum(1 for f in foto["mensajes"] if f["capa"] == "resultados" and f["texto"] == marca)
            conteos = [_lineas_resultado(f["texto"]) for f in foto["mensajes"] if f["capa"] == "resultados"
                       and f["texto"] != marca]
            lineas = max((n for n, _ in conteos), default=0)
            aviso = ", más el aviso" if any(a for _, a in conteos) else ""
            pasa_r = lineas <= limite
            obtenido = (f"el resultado más largo tiene {lineas} líneas{aviso} · "
                        f"{plural(borrados, 'resultado viejo borrado', 'resultados viejos borrados')}")
            razon_r = "" if pasa_r else f"un resultado pasó las {limite} líneas"
        filas.append(fila_resultado(LAB, "E-02", "ensamblado", "robustez", "excluye lo que el control quitó", obtenido,
                                    pasa_r, razon_r, variante=v, modo=c.modo, modelo=c.modelo))
    return tabla(filas)


def prueba_compactacion(corridas: dict, datos: dict) -> pd.DataFrame:
    """Compactación: el resumen conserva los datos clave y cabe en su presupuesto de tokens.

    Robustez, con un resultado de herramienta enorme (la búsqueda de las 3 000 líneas): el resumen por defecto
    no llega a hacerse; limitar recorta el resultado antes de que entre al contexto.
    """
    filas = []
    presupuesto = datos["presupuesto_resumen_tokens"]
    for v, corrida_por_intento in corridas.items():
        control = variante(datos, v)["control"]
        if control not in ("resumir", "limitar"):
            continue
        for (caso, intento), c in corrida_por_intento.items():
            if caso != "P-01" or intento != 1:
                continue
            if control == "resumir":
                r = c.resumen or ""
                tokens = contar_tokens(HumanMessage(r)) if r else 0
                faltan = [d for d in datos["datos_clave"] if d not in r]
                vacio = (not r) or "too long to summarize" in r
                pasa = bool(r) and not vacio and not faltan and tokens <= presupuesto
                razon = ("no hubo resumen: «Previous conversation was too long to summarize.»" if vacio else
                         f"al resumen le faltan {', '.join(faltan)}" if faltan else
                         f"el resumen tiene {tokens} tokens y el presupuesto es {presupuesto}" if tokens > presupuesto else "")
                obtenido = (f"«{r[:140]}…» · {tokens} tokens" if len(r) > 140 else f"«{r}» · {tokens} tokens") if r else "sin resumen"
                if c.tokens_resumen:
                    obtenido += f" · el resumen leyó {miles(c.tokens_resumen)} tokens"
                tipo = "funcionamiento" if v == "resumir_todo" else "robustez"
                filas.append(fila_resultado(LAB, "C-01" if tipo == "funcionamiento" else "C-02", "compactacion", tipo,
                                            f"un resumen con {', '.join(datos['datos_clave'])}, de {presupuesto} tokens o menos",
                                            obtenido, pasa, razon, variante=v, modo=c.modo, modelo=c.modelo))
            else:
                foto = c.fotos[-1] if c.fotos else None
                if foto is None:
                    continue
                limite = variante(datos, v)["parametro"]
                vivos = [f for f in foto["mensajes"] if f["capa"] == "resultados"
                         and f["texto"] != datos["controles"]["marca_borrado"]]
                conteos = [_lineas_resultado(f["texto"]) for f in vivos]
                lineas = max((n for n, _ in conteos), default=0)
                aviso = ", más el aviso" if any(a for _, a in conteos) else ""
                pasa = lineas <= limite
                filas.append(fila_resultado(LAB, "C-02", "compactacion", "robustez",
                                            f"cada resultado, de {limite} líneas o menos, más el aviso",
                                            f"el resultado más largo tiene {lineas} líneas{aviso}", pasa,
                                            "" if pasa else "un resultado pasó el límite", variante=v, modo=c.modo,
                                            modelo=c.modelo))
    return tabla(filas)


def prueba_respuesta(corridas: dict, datos: dict, corridas_distractores: dict | None = None) -> pd.DataFrame:
    """Respuesta: después de compactar, la nota de cierre trae T-4127, 4.2.1 y E-2041.

    Robustez, con documentos distractores en el contexto: la nota trae los datos del ticket, no los del otro ticket.
    """
    filas = []
    for v, corrida_por_intento in corridas.items():
        for (caso, intento), c in corrida_por_intento.items():
            pasa, razon = evaluar_nota(c.nota, datos["datos_clave"])
            if c.error:
                pasa, razon = False, c.error
            filas.append(fila_resultado(LAB, caso, "respuesta", "funcionamiento", " · ".join(datos["datos_clave"]),
                                        c.nota or c.error or "", pasa, razon, variante=v, intento=intento, modo=c.modo,
                                        modelo=c.modelo, tokens_entrada=c.tokens_entrada, tokens_salida=c.tokens_salida,
                                        costo_usd=c.costo_usd, latencia_s=c.latencia_s, pasos=c.pasos,
                                        llamadas_herramientas=c.llamadas_herramientas))
    for v, corrida_por_intento in (corridas_distractores or {}).items():
        for (caso, intento), c in corrida_por_intento.items():
            pasa, razon = evaluar_nota(c.nota, datos["datos_clave"], datos["distractores"]["datos"])
            if c.error:
                pasa, razon = False, c.error
            filas.append(fila_resultado(LAB, caso, "respuesta", "robustez",
                                        " · ".join(datos["datos_clave"]) + ", sin los datos del T-4130", c.nota or c.error or "",
                                        pasa, razon, variante=v, intento=intento, modo=c.modo, modelo=c.modelo,
                                        tokens_entrada=c.tokens_entrada, tokens_salida=c.tokens_salida,
                                        costo_usd=c.costo_usd, latencia_s=c.latencia_s, pasos=c.pasos,
                                        llamadas_herramientas=c.llamadas_herramientas))
    return tabla(filas)


# ================================================================ las medidas
def medidas_6A(corridas: dict, datos: dict) -> pd.DataFrame:
    """Una fila por variante: los aciertos, pass^k, los tokens, el costo y el costo por acierto."""
    filas = []
    for v, corrida_por_intento in corridas.items():
        lista = [c for (caso, _), c in sorted(corrida_por_intento.items()) if caso in ("P-01", "D-01")]
        if not lista:
            continue
        aciertos = sum(evaluar_nota(c.nota, datos["datos_clave"])[0] and not c.error for c in lista)
        costo = sum(c.costo_usd for c in lista)
        filas.append({
            "variante": v, "control": variante(datos, v)["nombre"], "corridas": len(lista),
            "aciertos": f"{aciertos} de {len(lista)}", "tasa de aciertos": aciertos / len(lista),
            "pass^k": 1.0 if aciertos == len(lista) else 0.0,
            "tokens de la última llamada (Claude)": int(sum(c.tokens_ultima_llamada for c in lista) / len(lista)),
            "tokens del contexto (aprox.)": int(sum(c.fotos[-1]["tokens_aprox"] for c in lista if c.fotos) / max(1, sum(1 for c in lista if c.fotos))),
            "tokens del resumen (Claude)": int(sum(c.tokens_resumen for c in lista) / len(lista)),
            "costo por corrida (USD)": costo / len(lista),
            "costo por acierto (USD)": (costo / aciertos) if aciertos else float("inf"),
            "latencia (s)": sum(c.latencia_s for c in lista) / len(lista),
            "modo": "grabado" if all(c.modo == "grabado" or c.grabada_por_costo for c in lista) else "en vivo",
        })
    return pd.DataFrame(filas)


def mostrar_medidas_6A(medidas: pd.DataFrame) -> None:
    if medidas is None or medidas.empty:
        print("Todavía no hay medidas. Ejecuta primero las celdas de las variantes.")
        return
    columnas = ["control", "aciertos", "tokens de la última llamada (Claude)", "tokens del contexto (aprox.)",
                "tokens del resumen (Claude)", "costo por corrida (USD)", "costo por acierto (USD)", "latencia (s)"]
    df = medidas[columnas].copy()
    df["costo por acierto (USD)"] = df["costo por acierto (USD)"].map(lambda x: "sin aciertos" if x == float("inf") else f"{x:.6f}")
    display(df.style.hide(axis="index").format({"costo por corrida (USD)": "{:.6f}", "latencia (s)": "{:.2f}",
                                                "tokens de la última llamada (Claude)": lambda x: miles(x),
                                                "tokens del contexto (aprox.)": lambda x: miles(x),
                                                "tokens del resumen (Claude)": lambda x: miles(x)})
            .set_properties(**{"text-align": "left"}))


def grafico_variantes_6A(medidas: pd.DataFrame) -> None:
    """Dos gráficos: la tasa de aciertos y el costo por corrida de cada variante, en escala logarítmica."""
    import matplotlib.pyplot as plt

    if medidas is None or medidas.empty:
        print("Todavía no hay medidas.")
        return
    etiquetas = list(medidas["control"])
    fig, (a1, a2) = plt.subplots(1, 2, figsize=(11, 0.9 + 0.5 * len(etiquetas)), sharey=True)
    a1.barh(etiquetas, 100 * medidas["tasa de aciertos"], color="#10b981")
    a1.set_xlim(0, 105)
    a1.set_xlabel("% de notas con los tres datos")
    a1.set_title("Aciertos")
    for i, v in enumerate(medidas["tasa de aciertos"]):
        a1.text(100 * v + 1, i, f"{100 * v:.0f} %", va="center", fontsize=9)
    costos = list(medidas["costo por corrida (USD)"])
    a2.barh(etiquetas, costos, color="#f59e0b")
    a2.set_xscale("log")
    a2.set_xlabel("USD por corrida (escala logarítmica)")
    a2.set_title("Costo")
    for i, v in enumerate(costos):
        a2.text(v * 1.15, i, f"{v:.4f}", va="center", fontsize=9)
    a2.set_xlim(min(costos) / 2, max(costos) * 6)
    a1.invert_yaxis()
    for a in (a1, a2):
        a.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    plt.show()


def grafico_capas(corrida: Corrida, titulo: str = "") -> None:
    """Lo que recibe el modelo en cada llamada del agente, por capa, con el total que contó Claude."""
    import matplotlib.pyplot as plt

    if not corrida.fotos:
        print("Esta corrida no tiene llamadas del agente:", corrida.error or "")
        return
    agente = [c for c in corrida.llamadas if not c["resumen"]]
    fig, ax = plt.subplots(figsize=(10.5, 1.2 + 0.6 * len(corrida.fotos)))
    etiquetas = [f"llamada {i}" for i in range(1, len(corrida.fotos) + 1)]
    izquierda = [0] * len(corrida.fotos)
    for capa in CAPAS:
        valores = [f["capas"][capa] for f in corrida.fotos]
        if not any(valores):
            continue
        ax.barh(etiquetas, valores, left=izquierda, color=COLORES_CAPA[capa], label=capa)
        izquierda = [a + b for a, b in zip(izquierda, valores)]
    for i, total in enumerate(izquierda):
        claude = agente[i]["tokens_entrada"] if i < len(agente) else 0
        ax.text(total * 1.01 + 5, i, f"{miles(total)} aprox. · Claude: {miles(claude)}", va="center", fontsize=9)
    ax.set_xlim(0, max(izquierda) * 1.6 + 10)
    ax.set_xlabel("tokens (aproximados, con count_tokens_approximately)")
    ax.set_title(titulo or f"Lo que recibe el modelo · {corrida.variante}")
    ax.legend(loc="upper left", bbox_to_anchor=(1.01, 1), fontsize=8, frameon=False)
    ax.invert_yaxis()
    ax.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    plt.show()


def mostrar_corrida(corrida: Corrida, datos: dict, esperados: list[str] | None = None, titulo: str = "") -> None:
    """La nota de cierre, con sus datos marcados, y lo que costó la corrida."""
    esperados = esperados or datos["datos_clave"]
    pasa, razon = evaluar_nota(corrida.nota, esperados)
    marcas = " · ".join(("✅ " if contiene_dato(corrida.nota, ALTERNATIVAS.get(d, d)) else "❌ ") + d for d in esperados)
    resumen = ""
    if corrida.resumen is not None:
        resumen = f"<div style='margin-top:6px'><b>Resumen que quedó en el contexto:</b> {html.escape(corrida.resumen)}</div>"
    largo = any(c["tokens_entrada"] > PRECIOS["claude-haiku-5-5"]["umbral_tokens"] for c in corrida.llamadas)
    aviso = (" · <b>tarifa larga</b>: una llamada pasó de 100 000 tokens" if largo else "")
    origen = " · grabada, por ser una variante cara" if corrida.grabada_por_costo else ""
    cuerpo = (html.escape(corrida.nota) if corrida.nota else f"<i>{html.escape(corrida.error or 'sin respuesta')}</i>")
    display(HTML(
        f'<div style="{ESTILO_CAJA}"><b>{html.escape(titulo or variante(datos, corrida.variante)["nombre"])}</b> · '
        f'intento {corrida.intento} · modo {corrida.modo}{origen}<br>'
        f'<div style="margin:6px 0">{cuerpo}</div>'
        f'<div>{marcas} · <b>{"acierta" if pasa else "falla: " + html.escape(razon)}</b></div>{resumen}'
        f'<div style="margin-top:6px;opacity:.85">{plural(len(corrida.llamadas), "llamada", "llamadas")} al modelo · '
        f'última llamada: {miles(corrida.tokens_ultima_llamada)} tokens de entrada (Claude)'
        + (f' · el resumen leyó {miles(corrida.tokens_resumen)}' if corrida.tokens_resumen else "")
        + f' · USD {corrida.costo_usd:.6f}{aviso}</div></div>'))


def costo_de_corridas(*colecciones) -> dict:
    """El costo de la corrida del notebook, contado con las corridas: cada llamada al modelo, una vez."""
    from .entrega import COSTO_ESTIMADO_G1

    vistas, lista = set(), []

    def juntar(x):
        if isinstance(x, Corrida):
            if id(x) not in vistas:
                vistas.add(id(x))
                lista.append(x)
        elif isinstance(x, dict):
            for v in x.values():
                juntar(v)
        elif isinstance(x, (list, tuple)):
            for v in x:
                juntar(v)

    for c in colecciones:
        juntar(c)
    llamadas = sum(len(c.llamadas) for c in lista)
    total = {"corridas": len(lista), "llamadas": llamadas, "tokens_entrada": sum(c.tokens_entrada for c in lista),
             "tokens_salida": sum(c.tokens_salida for c in lista), "costo_usd": sum(c.costo_usd for c in lista)}
    grabado = bool(lista) and all(c.modo == "grabado" for c in lista)
    vivo = sum(c.costo_usd for c in lista if c.modo == "en_vivo")
    umbral = PRECIOS["claude-haiku-5-5"]["umbral_tokens"]
    caras = sum(c.costo_usd for c in lista if any(x["tokens_entrada"] > umbral for x in c.llamadas))
    baratas = total["costo_usd"] - caras
    estimado = (f'el {100 * baratas / COSTO_ESTIMADO_G1:.0f} % de lo que el curso estima por estudiante y laboratorio, '
                f'USD {COSTO_ESTIMADO_G1} (Anexo G.1)')
    texto = (f'En modo grabado no gastaste crédito. En vivo, esta corrida costaría <b>USD {total["costo_usd"]:.4f}</b>. '
             f'Las variantes caras, las que pasan de 100 000 tokens, suman USD {caras:.4f}. Las demás, USD {baratas:.4f}: '
             f'{estimado}.' if grabado else
             f'Lo que gastaste en vivo: <b>USD {vivo:.4f}</b>. Con las variantes caras, la corrida completa costaría '
             f'USD {total["costo_usd"]:.4f}.')
    display(HTML(f'<div style="{ESTILO_CAJA}"><b>Tu corrida</b>: {total["corridas"]} corridas del agente, con '
                 f'{total["llamadas"]} llamadas al modelo, {miles(total["tokens_entrada"])} tokens de entrada y '
                 f'{miles(total["tokens_salida"])} de salida.<br>{texto}</div>'))
    return total


# ================================================================ los ejercicios
def revisar_prediccion_6A(prediccion: dict, datos: dict) -> bool:
    """Revisa que la predicción diga, para cada control, si la nota traerá los tres datos, con una razón."""
    if not isinstance(prediccion, dict):
        print("❌ PREDICCION debe ser un diccionario, como en el esqueleto.")
        return False
    bien = True
    for v in VARIANTES_DE_CLASE:
        p = prediccion.get(v, {}) if isinstance(prediccion.get(v), dict) else {}
        if p.get("acierta") not in (True, False):
            print(f"⚠️ {v}: escribe True o False en «acierta», sin comillas.")
            bien = False
        if _vacio(p.get("razon")):
            print(f"⚠️ {v}: falta tu razón, en una frase.")
            bien = False
    if bien:
        print("✅ Tu predicción está completa. La comparas con los resultados en la sección 5.")
    return bien


def comparar_prediccion_6A(prediccion: dict, corridas: dict, datos: dict) -> pd.DataFrame:
    filas = []
    for v in VARIANTES_DE_CLASE:
        lista = [c for (caso, _), c in corridas.get(v, {}).items() if caso == "P-01"]
        if not lista:
            continue
        real = sum(evaluar_nota(c.nota, datos["datos_clave"])[0] for c in lista)
        p = (prediccion or {}).get(v, {}) if isinstance((prediccion or {}).get(v), dict) else {}
        dijiste = p.get("acierta")
        acerto = real == len(lista)
        filas.append({"control": variante(datos, v)["nombre"],
                      "predijiste": "acierta" if dijiste is True else "falla" if dijiste is False else "(sin predicción)",
                      "resultado": f"{real} de {len(lista)} notas con los tres datos",
                      "coincide": "sí" if dijiste is not None and (dijiste == acerto) else "no"})
    df = pd.DataFrame(filas)
    display(df.style.hide(axis="index").set_properties(**{"text-align": "left"}))
    return df


def revisar_eleccion_6A(control: str, parametro, datos: dict) -> str | None:
    """Revisa el control y su parámetro. Devuelve el nombre de la variante, o None si no está entre las opciones."""
    opciones = datos["opciones"]
    if control not in ("sin_control", "recortar", "resumir", "limitar"):
        print("❌ CONTROL debe ser «sin_control», «recortar», «resumir» o «limitar», entre comillas.")
        return None
    if control != "sin_control" and parametro not in opciones[control]:
        textos = {"recortar": "4 u 8 mensajes", "resumir": "4000 (por defecto) o None (lee todo)",
                  "limitar": "5, 20 o 50 líneas"}
        print(f"❌ Con «{control}», PARAMETRO debe ser {textos[control]}. Son las opciones grabadas.")
        return None
    v = id_de(control, parametro)
    print(f"✅ Tu variante: {variante(datos, v)['nombre']}.")
    return v


def _huella(caso_id: str, valor: str) -> str:
    import hashlib

    return hashlib.sha256(f"{caso_id}:{normalizar(valor)}".encode("utf-8")).hexdigest()[:12]


def armar_casos_6A(datos: dict, mis_casos) -> list[dict]:
    """Une tus casos del banco con su variante. Revisa cada fila y explica lo que falta, sin revelar la respuesta."""
    banco = {b["caso_id"]: b for b in datos["banco"]}
    casos = []
    if not isinstance(mis_casos, list) or not mis_casos:
        print("❌ MIS_CASOS debe ser una lista con dos casos, como en el esqueleto.")
        return casos
    for i, c in enumerate(mis_casos, 1):
        if not isinstance(c, dict):
            print(f"❌ El caso {i} no es un diccionario.")
            continue
        caso_id = normalizar_id(c.get("caso_id"))
        if caso_id not in banco:
            print(f"❌ El caso {i}: «{c.get('caso_id')}» no está en el banco. Elige uno de: {', '.join(banco)}.")
            continue
        esperado = c.get("esperado")
        if _vacio(esperado):
            print(f"⚠️ {caso_id}: escribe en «esperado» el dato que debe traer la respuesta.")
            continue
        etapa, tipo = c.get("etapa"), c.get("tipo_prueba")
        avisos = []
        if etapa != "respuesta":
            avisos.append("la etapa de estos casos es «respuesta»: prueban la nota final")
        if tipo not in ("funcionamiento", "robustez"):
            avisos.append("tipo_prueba debe ser «funcionamiento» o «robustez»")
        b = banco[caso_id]
        pista = ""
        if "datos" in b:
            pista = "" if all(contiene_dato(str(esperado), ALTERNATIVAS.get(d, d)) or normalizar(d) in normalizar(str(esperado))
                              for d in b["datos"]) else "revisa el dato: búscalo en la conversación de la sección 2"
        elif "huellas" in b:  # la versión del estudiante: cada dato es una lista de huellas, una por forma de escribirlo
            partes = {_huella(caso_id, p.strip()) for p in str(esperado).split(";") if p.strip()}
            completo = all(any(h in partes for h in grupo) for grupo in b["huellas"])
            pista = "" if completo else "revisa el dato: búscalo en la conversación de la sección 2. Si son dos, sepáralos con «;»"
        for a in avisos:
            print(f"⚠️ {caso_id}: {a}.")
        if pista:
            print(f"⚠️ {caso_id}: {pista}.")
        casos.append({"caso_id": caso_id, "etapa": "respuesta", "entrada": b["pregunta"], "esperado": str(esperado),
                      "tipo_prueba": tipo if tipo in ("funcionamiento", "robustez") else "funcionamiento",
                      "donde": b.get("donde", ""), "origen": "tuya"})
    if casos:
        print(f"✅ {plural(len(casos), 'caso listo', 'casos listos')} para la prueba.")
    return casos


def correr_casos_6A(casos: list[dict], variante_id: str, armar_control, crear_agente, datos: dict, config, modelo,
                    intentos: int = 2) -> tuple[pd.DataFrame, dict]:
    """Corre tus casos con la variante elegida. La respuesta se revisa por el dato que escribiste."""
    if not casos:
        vacia = tabla([])
        vacia.attrs["si_vacia"] = "No hay casos que correr: revisa los avisos de arriba."
        return vacia, {}
    if variante_id not in datos["variantes_banco"]:
        motivo = ("No elegiste una variante en el Ejercicio 2" if not variante_id else
                  f"«{variante(datos, variante_id)['nombre']}» es una variante cara, y el banco no la grabó")
        print(f"{motivo}: uso «{variante(datos, 'limitar_20')['nombre']}». Tu tipo_prueba se lee con ese control.")
        variante_id = "limitar_20"
    filas, corridas = [], {}
    for c in casos:
        res = correr_variante_6A(variante_id, armar_control, crear_agente, datos, config, modelo, False,
                                 intentos=min(intentos, datos["intentos_banco"]), pregunta=c["entrada"],
                                 caso_id=c["caso_id"])
        corridas.update(res)
        for (caso, intento), r in res.items():
            pasa = bool(r.nota) and all(contiene_dato(r.nota, alt) for alt in c["esperado"].split(";"))
            razon = "" if pasa else (r.error or f"la respuesta no trae «{c['esperado']}»")
            filas.append(fila_resultado(LAB, caso, "respuesta", c["tipo_prueba"], c["esperado"], r.nota or r.error or "",
                                        pasa, razon, variante=variante_id, intento=intento, modo=r.modo, modelo=r.modelo,
                                        tokens_entrada=r.tokens_entrada, tokens_salida=r.tokens_salida,
                                        costo_usd=r.costo_usd, latencia_s=r.latencia_s, pasos=r.pasos,
                                        llamadas_herramientas=r.llamadas_herramientas))
    return tabla(filas), corridas


def revisar_recomendacion_6A(recomendacion: dict, medidas: pd.DataFrame, datos: dict) -> bool:
    """Revisa la configuración que recomiendas para casa: una variante con medidas y una justificación con cifras."""
    if not isinstance(recomendacion, dict):
        print("❌ MI_RECOMENDACION debe ser un diccionario, como en el esqueleto.")
        return False
    v = recomendacion.get("variante")
    ids = [x["id"] for x in datos["variantes"]]
    if v not in ids:
        print(f"❌ «variante» debe ser una de: {', '.join(ids)}.")
        return False
    texto = str(recomendacion.get("justificacion") or "")
    if _vacio(texto) or len(texto.split()) < 12:
        print("⚠️ Escribe una justificación de al menos dos oraciones.")
        return False
    if not any(ch.isdigit() for ch in texto):
        print("⚠️ Tu justificación no cita cifras. Usa las de la tabla: aciertos, tokens, costo por acierto.")
        return False
    fila = medidas[medidas["variante"] == v] if medidas is not None and not medidas.empty else pd.DataFrame()
    if fila.empty:
        print(f"⚠️ «{v}» no tiene medidas en esta corrida. Corre las variantes de la sección 5.4.")
        return False
    mejor = medidas[medidas["costo por acierto (USD)"] != float("inf")].sort_values("costo por acierto (USD)").head(1)
    print(f"✅ Recomiendas «{variante(datos, v)['nombre']}»: {fila.iloc[0]['aciertos']} aciertos, "
          f"USD {fila.iloc[0]['costo por corrida (USD)']:.6f} por corrida.")
    if not mejor.empty and mejor.iloc[0]["variante"] != v:
        print(f"   En esta corrida, el menor costo por acierto es el de «{mejor.iloc[0]['control']}». "
              "Si eliges otra, tu justificación debe decir por qué.")
    return True


def comprobar_entrega_6A(datos_entrega=None, config=None, prediccion=None, mi_variante=None, corrida_mia=None,
                         resultados=None, casos=None, resultados_casos=None, recomendacion=None, declaracion_ia=None) -> bool:
    """La comprobación de la entrega del 6A: «listo», «revisa» o «falta» en cada parte."""
    from .entrega import mostrar_comprobacion

    partes = []
    nombres = (datos_entrega or {}).get("nombres") if isinstance(datos_entrega, dict) else None
    partes.append(("listo" if not _vacio(nombres) else "falta", "Datos de la entrega: tu nombre"))
    pred = isinstance(prediccion, dict) and all(isinstance(prediccion.get(v), dict) and
                                                prediccion[v].get("acierta") in (True, False) for v in VARIANTES_DE_CLASE)
    partes.append(("listo" if pred else "falta", "Ejercicio 1: tu predicción para los cinco controles"))
    partes.append(("listo" if mi_variante and corrida_mia else "falta",
                   "Ejercicio 2: tu control, con su corrida"))
    etapas = set(resultados["etapa"]) if isinstance(resultados, pd.DataFrame) and not resultados.empty else set()
    partes.append(("listo" if {"ensamblado", "compactacion", "respuesta"} <= etapas else "falta",
                   "Las pruebas de las tres etapas, en la tabla de resultados"))
    tuyos = [c for c in (casos or []) if isinstance(c, dict) and c.get("origen") == "tuya"]
    estado = "listo" if len(tuyos) >= 2 and isinstance(resultados_casos, pd.DataFrame) and not resultados_casos.empty else \
        "revisa" if tuyos else "falta"
    partes.append((estado, "Ejercicio 3: dos casos del banco, corridos"))
    rec = isinstance(recomendacion, dict) and not _vacio(recomendacion.get("variante")) and \
        not _vacio(recomendacion.get("justificacion"))
    partes.append(("listo" if rec else "falta", "Para casa: tu configuración recomendada, con su justificación"))
    decl = isinstance(declaracion_ia, dict) and declaracion_ia.get("usaste_asistentes") in (True, False)
    partes.append(("listo" if decl else "falta", "La declaración de uso de asistentes de IA"))
    return mostrar_comprobacion(partes, config)
