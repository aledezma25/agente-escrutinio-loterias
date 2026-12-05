"""La grabadora: envuelve un modelo en vivo y guarda cada llamada para reproducirla después sin clave.

Sirve para dos cosas:
- grabar.py la usa para grabar las respuestas reales de los laboratorios;
- la plantilla de la capa 3 la usa en el modo «grabar»: tu grupo graba sus propias respuestas mientras
  desarrolla, y después trabaja con ellas sin gastar crédito (Anexo C.1).

Cada llamada se guarda con la misma huella que usa el modelo grabado. Así, al reproducir la misma corrida,
cada llamada encuentra su respuesta. Se guardan el texto, las llamadas a herramientas, los tokens, la latencia,
la razón de parada y el intento. Nunca se guarda la clave.

Proyecto de escrutinio: también graba el error determinista del corte por longitud (el LengthFinishReasonError de
OpenAI cuando la salida estructurada se corta por el límite de tokens). Los errores transitorios (429, tiempo
agotado, 5xx) no se graban: grabarlos haría que el modo grabado repitiera una falla de cuota como si fuera del modelo. El modelo grabado los reproduce como ErrorGrabado,
así el corte y su reintento se repiten igual sin clave.
"""
import json
import threading
import time
from contextlib import contextmanager
from datetime import date, datetime
from pathlib import Path
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from .llamadas import texto_de
from .modelo_grabado import armar_lector, clave_de, clave_herramientas


class ModeloGrabador(BaseChatModel):
    """Llama al modelo de verdad y guarda cada respuesta con su huella."""

    interno: Any
    nombre_modelo: str
    escenario: str = ""
    archivo: str = ""          # si trae una ruta, guarda cada respuesta nueva al momento: no se pierde si la corrida se detiene
    parametros: dict = {}      # los parámetros del modelo, para dejarlos junto a la grabación

    _respuestas: dict = PrivateAttr(default_factory=dict)
    _indice: dict = PrivateAttr(default_factory=dict)
    _intento: int = PrivateAttr(default=1)
    _etiqueta: str = PrivateAttr(default="")
    _usadas: set = PrivateAttr(default_factory=set)   # las huellas que usó esta corrida (sesión 6)
    # Sesión 7: un supervisor puede llamar a dos subagentes a la vez, en dos hilos. El candado protege el archivo
    _candado: object = PrivateAttr(default_factory=threading.RLock)

    @property
    def _llm_type(self) -> str:
        return "modelo-grabador"

    @contextmanager
    def usar_intento(self, intento: int):
        """Marca las llamadas del bloque con su número de intento, para repetirlas igual en modo grabado."""
        anterior = self._intento
        self._intento = int(intento)
        try:
            yield self
        finally:
            self._intento = anterior

    @contextmanager
    def etiquetar(self, texto: str):
        """Una etiqueta legible para el índice de la grabación, como «4A · P-01 · base»."""
        anterior = self._etiqueta
        self._etiqueta = texto
        try:
            yield self
        finally:
            self._etiqueta = anterior

    def _generate(self, messages: list[BaseMessage], stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        clave = clave_de(self.nombre_modelo, messages, self.escenario, kwargs.get("esquema_grabacion", ""),
                         kwargs.get("herramientas_grabacion", ""))
        self._usadas.add(clave)
        ya = [r for r in self._respuestas.get(clave, []) if r.get("intento") == self._intento]
        if ya:  # la misma llamada en el mismo intento ya se grabó: se reutiliza, como hará el modelo grabado
            from .modelo_grabado import ErrorGrabado, mensaje_grabado

            if ya[0].get("error"):
                error = ErrorGrabado(ya[0]["error"].get("tipo", "Error"), ya[0]["error"].get("mensaje", ""))
                error.registro = ya[0]
                raise error

            return ChatResult(generations=[ChatGeneration(message=mensaje_grabado(ya[0], self.nombre_modelo))])
        herramientas = kwargs.get("herramientas_objeto")
        esquema = kwargs.get("esquema_objeto")
        if esquema is not None:
            llamador = self.interno.with_structured_output(esquema, method="json_schema", include_raw=True)
        elif herramientas:
            llamador = self.interno.bind_tools(herramientas, **(kwargs.get("opciones_herramientas") or {}))
        else:
            llamador = self.interno
        inicio = time.perf_counter()
        # La llamada de adentro corre aislada, sin los callbacks del nodo: así no se cuenta dos veces.
        # Dentro de un grafo, LangGraph deja la configuración del nodo en una variable de contexto, y un
        # RunnableBinding la vuelve a mezclar. Por eso se vacía esa variable mientras dura la llamada.
        from langchain_core.runnables.config import var_child_runnable_config

        marca = var_child_runnable_config.set(None)
        try:
            salida = llamador.invoke(messages, config={"callbacks": []})
        except Exception as e:  # noqa: BLE001 — se graba solo un error determinista (el corte) y se vuelve a lanzar
            if "Length" in type(e).__name__:
                e.registro = self._grabar_error(clave, messages, e, time.perf_counter() - inicio)
            raise   # los errores transitorios (429, tiempo agotado, 5xx) no se graban: se repiten en vivo
        finally:
            var_child_runnable_config.reset(marca)
        r = salida["raw"] if esquema is not None else salida
        uso = r.usage_metadata or {}
        meta = r.response_metadata or {}
        registro = {
            "fecha": datetime.now().isoformat(timespec="seconds"),
            "intento": self._intento,
            "texto": texto_de(r),  # solo el texto: los bloques de razonamiento no se guardan
            "llamadas": [{"name": c["name"], "args": c.get("args", {}), "id": c.get("id")} for c in (r.tool_calls or [])],
            "tokens_entrada": int(uso.get("input_tokens", 0)),
            "tokens_salida": int(uso.get("output_tokens", 0)),
            "tokens_razonamiento": int((uso.get("output_token_details") or {}).get("reasoning", 0) or 0),
            "latencia_s": round(meta.get("latencia_s") or (time.perf_counter() - inicio), 3),
            "stop_reason": meta.get("stop_reason") or meta.get("finish_reason"),
            "stop_details": meta.get("stop_details") if isinstance(meta.get("stop_details"), dict) else None,
            "error": None,
        }
        with self._candado:
            self._respuestas.setdefault(clave, []).append(registro)
            self._indice.setdefault(clave, {"etiqueta": self._etiqueta, "ultimo_mensaje": texto_de(messages[-1])[:120]})
            if self.archivo:
                self.guardar(self.archivo)
        # La corrida sigue con el mensaje tal como lo entregará el modelo grabado: el mismo texto y las mismas
        # llamadas. Así la conversación grabada y la reproducida son iguales, y cada huella coincide.
        from .modelo_grabado import mensaje_grabado

        return ChatResult(generations=[ChatGeneration(message=mensaje_grabado(registro, self.nombre_modelo))])

    def _grabar_error(self, clave: str, messages, error: Exception, latencia: float) -> dict:
        """Guarda un error del proveedor con los tokens que haya cobrado (un corte por longitud sí cobra)."""
        uso = getattr(getattr(error, "completion", None), "usage", None)
        tipo = type(error).__name__
        registro = {
            "fecha": datetime.now().isoformat(timespec="seconds"), "intento": self._intento, "texto": "", "llamadas": [],
            "tokens_entrada": int(getattr(uso, "prompt_tokens", 0) or 0),
            "tokens_salida": int(getattr(uso, "completion_tokens", 0) or 0), "tokens_razonamiento": 0,
            "latencia_s": round(latencia, 3), "stop_reason": "length" if "Length" in tipo else None, "stop_details": None,
            "error": {"tipo": tipo, "mensaje": str(error).replace("\n", " ")[:300]},
        }
        with self._candado:
            self._respuestas.setdefault(clave, []).append(registro)
            self._indice.setdefault(clave, {"etiqueta": self._etiqueta, "ultimo_mensaje": texto_de(messages[-1])[:120]})
            if self.archivo:
                self.guardar(self.archivo)
        return registro

    def bind_tools(self, tools, **kwargs: Any):
        """Las herramientas van al modelo de verdad, con sus opciones, y su esquema va a la huella."""
        from .modelo_grabado import OPCIONES_HERRAMIENTAS

        opciones = {k: v for k, v in kwargs.items() if k in OPCIONES_HERRAMIENTAS and v is not None}
        return self.bind(herramientas_grabacion=clave_herramientas(tools, opciones), herramientas_objeto=list(tools),
                         opciones_herramientas=opciones)

    def with_structured_output(self, schema, *, include_raw: bool = False, method: str = "json_schema", **kwargs: Any):
        """El modelo de verdad responde con el esquema. La grabación guarda la respuesta cruda."""
        return armar_lector(self, schema, include_raw, extra={"esquema_objeto": schema})

    @property
    def respuestas(self) -> dict:
        return self._respuestas

    def cuantas(self) -> int:
        return sum(len(v) for v in self._respuestas.values())

    def cargar_previas(self, ruta) -> int:
        """Carga una grabación anterior del mismo modelo: sus llamadas se reutilizan y no se vuelven a pagar.

        Sirve para grabar de nuevo después de un cambio pequeño: solo las llamadas nuevas van al modelo en vivo.
        """
        ruta = Path(ruta)
        if not ruta.exists():
            return 0
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        if datos.get("simulado") or datos.get("modelo") != self.nombre_modelo:
            return 0
        for clave, lista in datos.get("respuestas", {}).items():
            self._respuestas.setdefault(clave, []).extend(lista)
        self._indice.update(datos.get("indice", {}))
        return sum(len(v) for v in datos.get("respuestas", {}).values())

    def solo_usadas(self) -> int:
        """Deja solo las respuestas que usó esta corrida. Devuelve cuántas quitó."""
        antes = self.cuantas()
        self._respuestas = {c: v for c, v in self._respuestas.items() if c in self._usadas}
        self._indice = {c: v for c, v in self._indice.items() if c in self._usadas}
        return antes - self.cuantas()

    def guardar(self, ruta, laboratorio: str = "", parametros: dict | None = None, simulado: bool = False,
                versiones: dict | None = None) -> Path:
        """Escribe la grabación en el formato del curso. Si el archivo existe, suma las respuestas nuevas."""
        from .configuracion import versiones as versiones_del_kernel

        ruta = Path(ruta)
        ruta.parent.mkdir(parents=True, exist_ok=True)
        previo = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
        parametros = parametros or self.parametros
        versiones = versiones or versiones_del_kernel()
        respuestas = previo.get("respuestas", {})
        for clave, lista in self._respuestas.items():
            vistos = {(r.get("intento"), r.get("fecha")) for r in respuestas.get(clave, [])}
            respuestas.setdefault(clave, []).extend(r for r in lista if (r.get("intento"), r.get("fecha")) not in vistos)
        archivo = {
            "modelo": self.nombre_modelo, "laboratorio": laboratorio or previo.get("laboratorio", ""),
            "fecha": date.today().isoformat(), "parametros": parametros or previo.get("parametros", {}),
            "versiones": versiones or previo.get("versiones", {}), "simulado": bool(simulado or previo.get("simulado")),
            "indice": {**previo.get("indice", {}), **self._indice}, "respuestas": respuestas,
        }
        ruta.write_text(json.dumps(archivo, ensure_ascii=False, indent=1), encoding="utf-8")
        return ruta
