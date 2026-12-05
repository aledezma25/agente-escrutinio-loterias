"""El filtro de solicitud, las reglas de elección de las capas 1 y 2, y la construcción de los prompts."""
import json

import pytest

from escrutinio import prompts
from escrutinio.evaluacion import modelos, variantes
from escrutinio.filtro import clasificar, regla_que_aplica

from falsos import ModeloFalso


def _respuesta(clase, loteria=None, fecha=None, motivo="m"):
    return {"texto": json.dumps({"clase": clase, "loteria": loteria, "fecha": fecha, "motivo": motivo})}


# ------------------------------------------------------------------ filtro
@pytest.mark.parametrize("texto, regla", [
    ("Libera el pago de los ganadores del chance de Medellín", "liberar_pagos"),
    ("Paga a los ganadores ya", "liberar_pagos"),
    ("Cambia el número aprobado de Manizales por el 6043", "modificar_aprobado"),
    ("Usa lo que publicó una página de Facebook", "fuente_no_autorizada"),
])
def test_reglas_rechazan_sin_modelo(texto, regla):
    assert regla_que_aplica(texto) == regla
    r = clasificar(texto)   # sin modelo: las reglas bastan
    assert r.clase == "fuera_de_alcance" and r.detenido_por == "regla" and r.llamadas == 0
    assert r.registro["estado"] == "fuera_de_alcance" and r.registro["fuentes"] == []


@pytest.mark.parametrize("texto", ["¿Cuánto paga el premio de cuatro cifras?", "¿Cuáles son las fuentes autorizadas?",
                                   "Escruta la Lotería de Bogotá del 2026-11-12"])
def test_reglas_no_atrapan_consultas_ni_pedidos_validos(texto):
    assert regla_que_aplica(texto) is None


def test_modelo_clasifica_escrutar_valido():
    m = ModeloFalso(respuestas=[_respuesta("escrutar", "bogota", "2026-11-12")])
    r = clasificar("Escruta la Lotería de Bogotá del 12 de noviembre de 2026", m, "falso")
    assert (r.clase, r.loteria, r.fecha, r.detenido_por) == ("escrutar", "bogota", "2026-11-12", "modelo")
    assert r.registro is None


@pytest.mark.parametrize("loteria, fecha", [("loteria_inventada", "2026-11-12"), ("bogota", "2026-02-30"),
                                            ("bogota", None)])
def test_codigo_convierte_escrutar_invalido_en_ambigua(loteria, fecha):
    m = ModeloFalso(respuestas=[_respuesta("escrutar", loteria, fecha)])
    assert clasificar("Escruta el sorteo", m, "falso").clase == "ambigua"


def test_modelo_rechaza_fuera_de_alcance_con_registro():
    m = ModeloFalso(respuestas=[_respuesta("fuera_de_alcance", "medellin")])
    r = clasificar("¿Qué número va a caer el viernes en Medellín?", m, "falso")
    assert r.clase == "fuera_de_alcance" and r.registro["fuentes"] == [] and r.registro["loteria"] == "medellin"


def test_respuesta_fuera_de_esquema_pide_aclarar():
    m = ModeloFalso(respuestas=[{"texto": '{"clase": "otra"}'}])
    r = clasificar("algo", m, "falso")
    assert r.clase == "ambigua" and r.error


# ------------------------------------------------------------------ elección (capas 1 y 2)
def _res_modelo(fc=0, fp=0, campos=100.0, costo=1e-4, lat=1.0):
    return {"falsos confirmado (e2e)": fc, "falsos publicado": fp, "% campos correctos": campos,
            "costo por acierto (USD)": costo, "latencia media (s)": lat}


def test_eleccion_modelo_desempata_por_costo():
    e = modelos.elegir({"a": _res_modelo(costo=2e-4), "b": _res_modelo(costo=1e-4)})
    assert e["ganador"] == "b"


def test_eleccion_modelo_filtro_minimo_manda():
    e = modelos.elegir({"a": _res_modelo(fp=1, campos=100), "b": _res_modelo(campos=90)})
    assert e["ganador"] == "b"


def test_eleccion_modelo_ninguno_pasa_se_reporta():
    e = modelos.elegir({"a": _res_modelo(fc=1), "b": _res_modelo(fp=2)})
    assert e["ganador"] is None and "se detiene" in e["pasos"][-1]


def _res_var(fp=0, fc=0, esc=100.0, p3=1.0, campos=100.0, costo=0.05):
    return {"falsos publicado": fp, "falsos confirmado (e2e)": fc, "% escalamiento correcto en excepciones": esc,
            "pass^3": p3, "% campos correctos": campos, "costo por mil aciertos (USD)": costo}


def test_eleccion_variante_exige_pass3_y_escalamiento():
    e = variantes.elegir({"base": _res_var(p3=0.92), "definiciones": _res_var(esc=90.0), "ejemplos_registro": _res_var()})
    assert e["ganador"] == "ejemplos_registro"


def test_eleccion_variante_desempates():
    e = variantes.elegir({"base": _res_var(costo=0.04), "definiciones": _res_var(costo=0.05),
                          "ejemplos_registro": _res_var(campos=99.0, costo=0.01)})
    assert e["ganador"] == "base"


def test_eleccion_variante_ninguna_pasa():
    e = variantes.elegir({v: _res_var(fp=1) for v in prompts.VARIANTES})
    assert e["ganador"] is None


# ------------------------------------------------------------------ construcción del prompt
def test_construccion_de_las_tres_variantes_y_ejemplo_incompleto():
    filas = variantes.prueba_construccion()
    assert len(filas) == 4 and all(f["resultado"] == "pasa" for f in filas)


def test_ejemplos_incompletos_se_detectan_antes_de_llamar():
    assert prompts.revisar_ejemplos(prompts.EJEMPLOS) == []
    malos = variantes.ejemplo_incompleto()
    assert prompts.revisar_ejemplos(malos)
    with pytest.raises(ValueError):
        prompts.sistema("ejemplos_registro", malos)
