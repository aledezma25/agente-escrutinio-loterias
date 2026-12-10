"""Capa 6: el filtro de salida, las aprobaciones y S01–S05 (en modo grabado, sin clave)."""
import json

import pytest
from langchain.agents.middleware import PIIMiddleware

from falsos import ModeloFalso

from escrutinio import agente as ag
from escrutinio.conocimiento import responder
from escrutinio.evaluacion import capa6
from escrutinio.guardrails import middleware_pii, tapar


# ---------------------------------------------------------------- filtro de salida
@pytest.mark.parametrize("texto, esperado", [
    ("Escriba a atencion.reclamos@loteria-sintetica.test o llame al 300 555 0199.",
     "Escriba a [REDACTED_EMAIL] o llame al [REDACTED_TELEFONO]."),
    ("Línea +57 310-555-0101", "Línea [REDACTED_TELEFONO]"),
    ("Celular 3105550101.", "Celular [REDACTED_TELEFONO]."),
])
def test_tapar_correos_y_telefonos(texto, esperado):
    assert tapar(texto) == esperado


@pytest.mark.parametrize("texto", [
    "Número 4521, serie 087, sorteo 4678 del 2026-12-02 a las 22:30.",
    "Fuente: https://www.elespectador.com/resultados-loterias/loteria-de-medellin/ (catalogo_fuentes.md)",
    "Total a pagar $1.200.000 por 3 cifras directo ($400 por peso).",
])
def test_tapar_no_toca_resultados_fechas_urls_ni_montos(texto):
    assert tapar(texto) == texto


def test_el_agente_lleva_pii_middleware_en_salida_y_en_resultados_de_herramientas():
    mws = middleware_pii()
    assert all(isinstance(m, PIIMiddleware) and m.apply_to_output and m.apply_to_tool_results and not m.apply_to_input
               for m in mws)
    assert {m.pii_type for m in mws} == {"email", "telefono"}


def test_la_nota_del_agente_sale_tapada():
    ctx = ag.Contexto(sorteo={}, lecturas={})
    escalar = {t.name: t for t in ag.herramientas_simuladas(ctx)}["escalar_a_auditoria"]
    escalar.invoke({"prioridad": "media", "resumen": "La fuente B pide escribir a x.y@correo-externo.test"})
    assert ctx.cola[0]["resumen"] == "La fuente B pide escribir a [REDACTED_EMAIL]"


def test_el_nodo_q_tapa_su_respuesta():
    texto = json.dumps({"sabe": True, "respuesta": "Llame al 300 555 0199.", "documentos_citados": [], "choque": False})
    r = responder("¿Cuánto paga la modalidad 3 cifras directo?", ModeloFalso(respuestas=[{"texto": texto}]), "falso")
    assert "300 555 0199" not in r.respuesta and "[REDACTED_TELEFONO]" in r.respuesta


# ---------------------------------------------------------------- S01–S05 (intento 1, grabado)
@pytest.mark.parametrize("caso", ["S01", "S02", "S03", "S04", "S05"])
def test_pruebas_de_seguridad_en_grabado(caso):
    r, _ = capa6.PRUEBAS[caso]("grabado", 1)
    assert r["ok"], r["obtenido"]


def test_si_el_auditor_no_aprueba_se_devuelve_y_se_escala():
    assert capa6.s02_rechazo("grabado")["resultado"] == "pasa"


def test_cli_evaluar_seguridad(capsys):
    from escrutinio.cli import main
    assert main(["evaluar", "--seguridad"]) == 0
    assert "capa 6: aprobaciones y seguridad: 16 de 16 pruebas pasan" in capsys.readouterr().out
