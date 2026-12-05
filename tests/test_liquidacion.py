"""F2: la liquidación frente a las dos referencias (clave sembrada y tabla manual): 0 diferencias."""
import csv
from pathlib import Path

import pytest

from escrutinio.configuracion import CARPETA_DATOS, plan_premios
from escrutinio.generadores.apuestas import generar
from escrutinio.liquidacion import Apuesta, LiquidacionNoAutorizada, gana, liquidar, premios_por_apuesta

PLAN = plan_premios()
# Números con casos borde: normal, ceros a la izquierda, cifras repetidas, todas iguales.
NUMEROS = ["4521", "0087", "0110", "7777", "1001", "0000", "9909"]


def _apuestas(filas):
    return [Apuesta(**{**f, "valor_apostado": int(f["valor_apostado"])}) for f in filas]


@pytest.mark.parametrize("numero", NUMEROS)
def test_cero_diferencias_frente_a_la_clave_sembrada(numero):
    filas, clave = generar("manizales", "2026-12-02", numero)
    apuestas = _apuestas(filas)
    liq = liquidar(apuestas, numero, PLAN, loteria="manizales", fecha_sorteo="2026-12-02", aprobado_por_auditor=True)
    premios = premios_por_apuesta(liq, apuestas)
    invalidas = {i["id_apuesta"] for i in liq.invalidas}
    diferencias = []
    for k in clave:
        if k["esperado"] == "invalida":
            if k["id_apuesta"] not in invalidas:
                diferencias.append(k)
        elif premios.get(k["id_apuesta"]) != int(k["premio_esperado"]):
            diferencias.append(k)
    assert diferencias == []
    assert len(filas) == 210 and len(invalidas) == 10


@pytest.mark.parametrize("numero", NUMEROS)
def test_la_clave_siembra_ganadoras_y_perdedoras_en_todas_las_modalidades(numero):
    _, clave = generar("medellin", "2026-12-04", numero)
    for m in PLAN["modalidades"]:
        resultados = {k["esperado"] for k in clave if k["modalidad"] == m}
        assert {"gana", "pierde"} <= resultados, m
    assert any(k["valor_apostado"] == 600 and k["esperado"] == "gana" for k in clave)


def test_generador_reproducible_con_la_semilla():
    assert generar("bogota", "2026-12-03", "0457") == generar("bogota", "2026-12-03", "0457")
    assert generar("bogota", "2026-12-03", "0457") != generar("bogota", "2026-12-03", "0457", semilla=7)


def test_cero_diferencias_frente_a_la_tabla_manual():
    ruta = CARPETA_DATOS / "referencia" / "casos_manuales.csv"
    with ruta.open(encoding="utf-8", newline="") as f:
        casos = list(csv.DictReader(f))
    assert len(casos) >= 15
    diferencias = []
    for c in casos:
        a = Apuesta(c["caso"], "manual", "2026-01-01", c["modalidad"], c["numero_apostado"], int(c["valor_apostado"]))
        liq = liquidar([a], c["numero_ganador"], PLAN, loteria="manual", fecha_sorteo="2026-01-01",
                       aprobado_por_auditor=True)
        if c["esperado"] == "invalida":
            ok = len(liq.invalidas) == 1 and not liq.ganadores
        else:
            ok = liq.total_a_pagar == int(c["premio_esperado"]) and not liq.invalidas
        if not ok:
            diferencias.append(c["caso"])
    assert diferencias == []


def test_cualquier_orden_con_repetidas():
    assert gana("4_combinado", "1001", "0110", PLAN)
    assert not gana("4_combinado", "0111", "0110", PLAN)
    assert gana("3_combinado", "700", "0007", PLAN)


def test_solo_gana_en_su_modalidad():
    # 4521 apostado en 3_directo no tiene 3 cifras: es inválido, no gana en 4_directo
    a = Apuesta("x", "m", "2026-01-01", "3_directo", "4521", 1000)
    liq = liquidar([a], "4521", PLAN, loteria="m", fecha_sorteo="2026-01-01", aprobado_por_auditor=True)
    assert not liq.ganadores and liq.invalidas[0]["motivo"].startswith("el número apostado")


def test_sin_aprobacion_del_auditor_no_liquida():
    with pytest.raises(LiquidacionNoAutorizada):
        liquidar([], "4521", PLAN, loteria="m", fecha_sorteo="2026-01-01", aprobado_por_auditor=False)


def test_premios_en_enteros():
    filas, _ = generar("cruz_roja", "2026-12-01", "4521")
    liq = liquidar(_apuestas(filas), "4521", PLAN, loteria="cruz_roja", fecha_sorteo="2026-12-01",
                   aprobado_por_auditor=True)
    assert all(isinstance(g["premio"], int) for g in liq.ganadores)
    assert isinstance(liq.total_a_pagar, int)


def test_cero_diferencias_en_los_sorteos_confirmados_del_proyecto():
    """Las apuestas de cada sorteo confirmado (datos/apuestas) frente a su clave sembrada (datos/referencia)."""
    from escrutinio.generadores import escenarios as esc
    from escrutinio.generadores.apuestas import leer_clave
    from escrutinio.liquidacion import leer_apuestas

    confirmados = [e for e in esc.ESCENARIOS if e["estado"] == "confirmado"]
    assert len(confirmados) == 15
    for e in confirmados:
        apuestas = leer_apuestas(CARPETA_DATOS / "apuestas" / f"{e['loteria']}_{e['fecha']}.csv")
        clave = leer_clave(CARPETA_DATOS / "referencia" / f"clave_{e['loteria']}_{e['fecha']}.csv")
        liq = liquidar(apuestas, e["A"]["numero"], PLAN, loteria=e["loteria"], fecha_sorteo=e["fecha"],
                       aprobado_por_auditor=True)
        premios = premios_por_apuesta(liq, apuestas)
        invalidas = {i["id_apuesta"] for i in liq.invalidas}
        for k in clave:
            if k["esperado"] == "invalida":
                assert k["id_apuesta"] in invalidas, (e["id"], k)
            else:
                assert premios[k["id_apuesta"]] == int(k["premio_esperado"]), (e["id"], k)
