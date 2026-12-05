"""Un modelo simulado de LangChain que responde con grabaciones de corridas reales.

Sigue la guía de pruebas de LangChain: es un BaseChatModel que no llama a ningún proveedor.
Cada grabación guarda el texto, los tokens, el costo y la latencia de una respuesta real.
Si una pregunta tiene varias respuestas grabadas, el modelo las entrega en orden, una por intento.

Desde la sesión 3 también acepta with_structured_output, con los mismos argumentos que un modelo en vivo.
La grabación guarda la respuesta cruda. Al reproducirla, el modelo la vuelve a leer y a validar con Pydantic,
con el mismo analizador que usa LangChain con Claude y con Gemini.

Desde la sesión 4 también trabaja dentro de un agente:
- bind_tools guarda el esquema de las herramientas en la huella de cada llamada;
- la respuesta grabada trae sus llamadas a herramientas, también varias a la vez (en paralelo);
- la huella suma las llamadas a herramientas de cada mensaje del modelo y el resultado de cada herramienta;
- usar_intento(k) elige el intento grabado k en todas las llamadas de una corrida.

Desde la sesión 5:
- la huella de las herramientas limpia la sangría de cada descripción. Python 3.11 y 3.12 conservan la sangría de un
  docstring de varias líneas, y Python 3.13 la quita: así la misma herramienta tiene la misma huella en las dos;
- las opciones de bind_tools que cambian la respuesta del modelo (tool_choice, parallel_tool_calls y strict) también
  entran a la huella;
- el modelo grabado responde igual dentro de un agente asíncrono (ainvoke y astream), como el del Laboratorio 5B.
"""
import hashlib
import json
from contextlib import contextmanager
from operator import itemgetter
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr


class SinGrabacion(LookupError):
    """La pregunta no tiene respuesta grabada."""


class ErrorGrabado(RuntimeError):
    """Un error real del proveedor, guardado en la grabación."""

    def __init__(self, tipo: str, mensaje: str):
        super().__init__(f"{tipo}: {mensaje}")
        self.tipo = tipo
        self.mensaje = mensaje


def _texto_mensaje(mensaje: BaseMessage) -> str:
    contenido = mensaje.content
    if isinstance(contenido, str):
        return contenido
    partes = []
    for bloque in contenido:
        if isinstance(bloque, str):
            partes.append(bloque)
        elif isinstance(bloque, dict) and bloque.get("type") == "text":
            partes.append(bloque.get("text", ""))
    return "".join(partes)


def _parte_de(mensaje: BaseMessage) -> str:
    """Cómo entra un mensaje a la huella. Sin llamadas a herramientas, es igual que en las sesiones 2 y 3."""
    parte = f"{mensaje.type}:{_texto_mensaje(mensaje)}"
    llamadas = getattr(mensaje, "tool_calls", None) or []
    if llamadas:
        parte += "→" + json.dumps([[c.get("name"), c.get("args")] for c in llamadas], sort_keys=True, ensure_ascii=False)
    if mensaje.type == "tool":
        parte += f"[{getattr(mensaje, 'name', '') or ''}]"
    return parte


def clave_esquema(esquema) -> str:
    """El esquema escrito siempre igual: el JSON Schema de la clase de Pydantic, con las claves ordenadas."""
    if isinstance(esquema, str):
        return esquema
    if isinstance(esquema, dict):
        return json.dumps(esquema, sort_keys=True, ensure_ascii=False)
    return json.dumps(esquema.model_json_schema(), sort_keys=True, ensure_ascii=False)


OPCIONES_HERRAMIENTAS = ("tool_choice", "parallel_tool_calls", "strict")


def limpiar_descripcion(texto) -> str:
    """La descripción sin la sangría de cada línea: Python 3.11 la conserva en un docstring de varias líneas, 3.13 no."""
    return "\n".join(linea.strip() for linea in str(texto or "").strip().splitlines())


def clave_herramientas(herramientas, opciones: dict | None = None) -> str:
    """Las herramientas escritas siempre igual: el nombre, la descripción y los parámetros de cada una.

    Es lo que viaja al modelo. Si cambia una descripción, cambia la huella y la llamada queda sin grabación.
    Las opciones de bind_tools que cambian la respuesta, como tool_choice o strict, se suman a la huella.
    """
    from langchain_core.utils.function_calling import convert_to_openai_tool

    esquemas = []
    for h in herramientas or []:
        f = convert_to_openai_tool(h)["function"]
        if "description" in f:
            f = {**f, "description": limpiar_descripcion(f["description"])}
        esquemas.append(f)
    texto = json.dumps(esquemas, sort_keys=True, ensure_ascii=False)
    usadas = {k: v for k, v in (opciones or {}).items() if k in OPCIONES_HERRAMIENTAS and v is not None}
    if usadas:
        texto += "|opciones:" + json.dumps(usadas, sort_keys=True, ensure_ascii=False)
    return texto


def clave_de(nombre_modelo: str, mensajes, escenario: str = "", esquema: str = "", herramientas: str = "") -> str:
    """Identifica una conversación por el modelo, el escenario, el esquema, las herramientas y sus mensajes.

    El escenario distingue una misma conversación grabada en otras condiciones, como un máximo de tokens muy bajo.
    El esquema solo cuenta en las salidas estructuradas, y las herramientas, en las llamadas de un agente.
    Sin escenario, esquema ni herramientas, la clave es la misma de las sesiones 2 y 3.
    """
    partes = [nombre_modelo] + ([f"escenario:{escenario}"] if escenario else [])
    partes += [f"esquema:{esquema}"] if esquema else []
    partes += [f"herramientas:{herramientas}"] if herramientas else []
    partes += [_parte_de(m) for m in mensajes]
    return hashlib.sha256("\x1f".join(partes).encode("utf-8")).hexdigest()[:20]


def mensaje_grabado(r: dict, nombre_modelo: str) -> AIMessage:
    """Arma el mensaje del modelo a partir de una respuesta grabada: su texto, sus llamadas y sus tokens."""
    uso = {
        "input_tokens": r["tokens_entrada"],
        "output_tokens": r["tokens_salida"],
        "total_tokens": r["tokens_entrada"] + r["tokens_salida"],
    }
    if r.get("tokens_razonamiento"):
        uso["output_token_details"] = {"reasoning": r["tokens_razonamiento"]}
    metadatos = {
        "model_name": nombre_modelo,
        "stop_reason": r.get("stop_reason"),
        "latencia_s": r.get("latencia_s"),
        "fecha_grabacion": r.get("fecha"),
        "grabado": True,
    }
    if r.get("stop_details"):  # el detalle de un rechazo, como la categoría reasoning_extraction
        metadatos["stop_details"] = r["stop_details"]
    llamadas = [{"name": c["name"], "args": c.get("args", {}), "id": c.get("id") or f"llamada_{i}", "type": "tool_call"}
                for i, c in enumerate(r.get("llamadas") or [])]
    return AIMessage(content=r["texto"], tool_calls=llamadas, usage_metadata=uso, response_metadata=metadatos)


def armar_lector(modelo, schema, include_raw: bool, extra: dict | None = None):
    """La misma cadena que with_structured_output con method="json_schema" en vivo: respuesta cruda y lectura.

    La respuesta cruda pasa por PydanticOutputParser. Con include_raw=True devuelve un diccionario con «raw»,
    «parsed» y «parsing_error», y un error de lectura no detiene el programa.
    """
    from langchain_core.output_parsers import JsonOutputParser, PydanticOutputParser
    from langchain_core.runnables import RunnableMap, RunnablePassthrough
    from langchain_core.utils.pydantic import is_basemodel_subclass

    if isinstance(schema, type) and is_basemodel_subclass(schema):
        analizador = PydanticOutputParser(pydantic_object=schema)
    else:
        analizador = JsonOutputParser()
    llm = modelo.bind(esquema_grabacion=clave_esquema(schema), **(extra or {}))
    if not include_raw:
        return llm | analizador
    con_registro = RunnablePassthrough.assign(parsed=itemgetter("raw") | analizador, parsing_error=lambda _: None)
    sin_registro = RunnablePassthrough.assign(parsed=lambda _: None)
    return RunnableMap(raw=llm) | con_registro.with_fallbacks([sin_registro], exception_key="parsing_error")


class ModeloGrabado(BaseChatModel):
    """Responde con las grabaciones del modelo indicado, sin clave y sin costo."""

    nombre_modelo: str
    carpeta: str
    escenario: str = ""

    _respuestas: dict = PrivateAttr(default_factory=dict)
    _contadores: dict = PrivateAttr(default_factory=dict)
    _info: dict = PrivateAttr(default_factory=dict)
    _intento: int | None = PrivateAttr(default=None)

    def model_post_init(self, __context: Any) -> None:
        archivos = sorted(Path(self.carpeta).glob("*.json"))
        for archivo in archivos:
            datos = json.loads(archivo.read_text(encoding="utf-8"))
            if datos.get("modelo") != self.nombre_modelo:
                continue
            for clave, lista in datos.get("respuestas", {}).items():
                self._respuestas.setdefault(clave, []).extend(lista)
            self._info = {k: datos.get(k) for k in ("modelo", "fecha", "parametros", "simulado")}
        if not self._respuestas:
            raise SinGrabacion(
                f"No hay grabaciones del modelo «{self.nombre_modelo}» en la carpeta «{self.carpeta}». "
                "Revisa que la carpeta «grabaciones» esté junto al notebook."
            )
        if self._info.get("simulado"):
            print("Aviso: estas grabaciones son simuladas, solo para probar el notebook. No son respuestas reales.")

    @property
    def _llm_type(self) -> str:
        return "modelo-grabado"

    @property
    def info(self) -> dict:
        return dict(self._info)

    def reiniciar(self) -> None:
        """Vuelve al primer intento de cada pregunta."""
        self._contadores.clear()

    @contextmanager
    def usar_intento(self, intento: int):
        """Dentro del bloque, cada llamada usa la respuesta grabada en ese intento. Así una corrida repite su traza."""
        anterior = self._intento
        self._intento = int(intento)
        try:
            yield self
        finally:
            self._intento = anterior

    def tiene_grabacion(self, mensajes, esquema=None, herramientas=None, opciones: dict | None = None) -> bool:
        """¿Esta conversación tiene respuesta grabada? Sirve para avisar antes de correr."""
        from langchain_core.messages import convert_to_messages

        clave = clave_de(self.nombre_modelo, convert_to_messages(mensajes), self.escenario,
                         clave_esquema(esquema) if esquema is not None else "",
                         clave_herramientas(herramientas, opciones) if herramientas else "")
        return bool(self._respuestas.get(clave))

    def _elegir(self, clave: str, intentos: list) -> dict:
        """Con usar_intento, la respuesta de ese intento. Sin él, la siguiente, en orden, como en la sesión 3."""
        con_numero = [r for r in intentos if "intento" in r]
        if con_numero:
            deseado = self._intento or 1
            iguales = [r for r in con_numero if r["intento"] == deseado]
            if iguales:  # si se grabó otra vez la misma llamada, gana la grabación más reciente
                return max(iguales, key=lambda r: str(r.get("fecha") or ""))
            # Este intento no pasó por aquí al grabar: se usa el más cercano, para no detener la corrida
            return min(con_numero, key=lambda r: abs(r["intento"] - deseado))
        i = self._contadores.get(clave, 0)
        self._contadores[clave] = i + 1
        return intentos[i % len(intentos)]

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        clave = clave_de(self.nombre_modelo, messages, self.escenario, kwargs.get("esquema_grabacion", ""),
                         kwargs.get("herramientas_grabacion", ""))
        intentos = self._respuestas.get(clave)
        if not intentos:
            raise SinGrabacion("Esta llamada no tiene respuesta grabada. En modo grabado, cada llamada debe ser igual "
                               "a una grabada: los mismos casos, instrucciones y herramientas. En un laboratorio, usa "
                               "las opciones del notebook. En tu proyecto, graba primero con tu clave.")
        r = self._elegir(clave, intentos)
        if r.get("error"):
            error = ErrorGrabado(r["error"].get("tipo", "Error"), r["error"].get("mensaje", ""))
            error.registro = r  # proyecto: los tokens que cobró la llamada fallida, para el costo
            raise error
        return ChatResult(generations=[ChatGeneration(message=mensaje_grabado(r, self.nombre_modelo))])

    async def _agenerate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        """Dentro de un agente asíncrono responde igual: leer una grabación no espera a nadie."""
        return self._generate(messages, stop=stop, **kwargs)

    def bind_tools(self, tools, **kwargs: Any):
        """Como pide la guía de pruebas de LangChain, el modelo no cambia. Solo suma las herramientas a la huella."""
        return self.bind(herramientas_grabacion=clave_herramientas(tools, kwargs))

    def with_structured_output(self, schema, *, include_raw: bool = False, method: str = "json_schema", **kwargs: Any):
        """Lo mismo que with_structured_output en vivo, con la respuesta cruda de la grabación."""
        return armar_lector(self, schema, include_raw)


def modelo_grabado(config, modelo: str | None = None, escenario: str = "") -> ModeloGrabado:
    """Crea el modelo grabado del modelo elegido.

    Sin `modelo`, usa el de la configuración. Si ese modelo no tiene grabaciones, lo dice y usa el del curso.
    Con `modelo`, crea ese y avisa con SinGrabacion si no tiene grabaciones: quien lo llama decide qué hacer.
    """
    from .configuracion import MODELO_POR_DEFECTO, PARAMETROS

    carpeta = str(Path(config.carpeta) / "grabaciones")
    if modelo is not None:
        return ModeloGrabado(nombre_modelo=modelo.split(":", 1)[-1], carpeta=carpeta, escenario=escenario)
    try:
        return ModeloGrabado(nombre_modelo=config.nombre_modelo, carpeta=carpeta, escenario=escenario)
    except SinGrabacion:
        if config.modelo == MODELO_POR_DEFECTO:
            raise
        print(f"No hay grabaciones de «{config.nombre_modelo}». Uso las de «{MODELO_POR_DEFECTO.split(':', 1)[-1]}».")
        config.modelo = MODELO_POR_DEFECTO
        config.parametros = dict(PARAMETROS[MODELO_POR_DEFECTO])
        return ModeloGrabado(nombre_modelo=config.nombre_modelo, carpeta=carpeta, escenario=escenario)
