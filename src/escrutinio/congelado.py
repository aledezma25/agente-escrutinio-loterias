"""Hito H1: congela lo que entra al modelo (esquemas, prompts y herramientas) con una huella SHA-256 por pieza.

    python -m escrutinio.congelado            # compara con config/congelado.json
    python -m escrutinio.congelado --fijar    # escribe la huella (solo al congelar o al volver a congelar)

Las grabaciones se buscan por el texto exacto de lo que entra al modelo: si una pieza cambia, sus grabaciones dejan de
servir. La prueba `tests/test_congelado.py` falla si alguna pieza cambió sin volver a congelar (y a grabar).
"""
from __future__ import annotations

import hashlib
import json
import sys
from datetime import date

from .configuracion import CARPETA_CONFIG

ARCHIVO = CARPETA_CONFIG / "congelado.json"


def _h(obj) -> str:
    texto = obj if isinstance(obj, str) else json.dumps(obj, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:16]


def piezas() -> dict[str, str]:
    """Cada pieza que entra al modelo, con su huella."""
    from . import agente as ag
    from . import conocimiento, filtro, prompts
    from .configuracion import modelos
    from .esquemas import ExtraccionFuente

    p = {f"prompt.nodo_c.{v}": _h(prompts.sistema(v)) for v in prompts.VARIANTES}
    p |= {"prompt.nodo_c.humano": _h(prompts.HUMANO),
          "prompt.filtro": _h(filtro._sistema()),
          "prompt.nodo_q": _h(conocimiento.SISTEMA),
          "prompt.agente": _h(ag.INSTRUCCIONES),
          "esquema.nodo_c": _h(ExtraccionFuente.model_json_schema()),
          "esquema.filtro": _h(filtro.ClasificacionSolicitud.model_json_schema()),
          "esquema.nodo_q": _h(conocimiento.RespuestaConsulta.model_json_schema())}
    p |= {f"herramienta.{n}": _h({"descripcion": ag.DESCRIPCIONES[n], "parametros": ag.ESQUEMAS[n].model_json_schema(),
                                  "permiso": ag.PERMISO[n]}) for n in ag.ORDEN}
    cfg = modelos()
    p |= {"modelo_proyecto": cfg["modelo_proyecto"], "variante_proyecto": cfg["variante_proyecto"],
          "limite_agente": str(ag.LIMITE_LLAMADAS), "largo_maximo_herramientas": str(ag.LARGO_MAXIMO)}
    return p


def fijar() -> dict:
    datos = {"fecha": date.today().isoformat(), "nota": "Hito H1. Cambiar una pieza obliga a volver a grabar sus "
             "llamadas y a congelar otra vez con --fijar.", "piezas": piezas()}
    ARCHIVO.write_text(json.dumps(datos, ensure_ascii=False, indent=1), encoding="utf-8")
    return datos


def diferencias() -> list[str]:
    """Las piezas que cambiaron desde el congelamiento (vacía si nada cambió)."""
    fijadas = json.loads(ARCHIVO.read_text(encoding="utf-8"))["piezas"]
    actuales = piezas()
    return sorted(k for k in fijadas.keys() | actuales.keys() if fijadas.get(k) != actuales.get(k))


if __name__ == "__main__":
    if "--fijar" in sys.argv:
        print(f"Congelado: {len(fijar()['piezas'])} piezas en {ARCHIVO.name}")
    else:
        d = diferencias()
        print("Nada cambió desde el congelamiento." if not d else f"Cambiaron: {', '.join(d)}")
