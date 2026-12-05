"""Un modelo falso para probar el nodo C sin clave: responde en orden con textos y motivos de parada fijos."""
from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from escrutinio.curso_agentes.modelo_grabado import armar_lector


class ErrorDeCorte(Exception):
    """Imita el LengthFinishReasonError de OpenAI."""


ErrorDeCorte.__name__ = "LengthFinishReasonError"


class ModeloFalso(BaseChatModel):
    respuestas: list   # cada una: {"texto": str, "motivo": "stop"|"length"|"MAX_TOKENS", "error": bool}
    _i: int = PrivateAttr(default=0)
    _vistos: list = PrivateAttr(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "falso"

    @property
    def vistos(self) -> list:
        return self._vistos

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self._vistos.append(messages)
        r = self.respuestas[min(self._i, len(self.respuestas) - 1)]
        self._i += 1
        if r.get("error"):
            raise ErrorDeCorte("Could not parse response content as the length limit was reached")
        msg = AIMessage(content=r["texto"], usage_metadata={"input_tokens": 100, "output_tokens": 20, "total_tokens": 120},
                        response_metadata={"finish_reason": r.get("motivo", "stop")})
        return ChatResult(generations=[ChatGeneration(message=msg)])

    def with_structured_output(self, schema, *, include_raw: bool = False, method: str = "json_schema", **kwargs):
        return armar_lector(self, schema, include_raw)
