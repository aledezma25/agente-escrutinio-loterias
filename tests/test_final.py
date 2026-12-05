"""F9: la evaluación final en modo grabado (los 20 sorteos con k = 1, para que sea rápida)."""
import csv

import pandas as pd
import pytest

from escrutinio.evaluacion import final
from escrutinio.evaluacion.sorteos import correr_sorteos


@pytest.fixture(scope="module")
def corridas():
    return correr_sorteos("grabado", k=1)


def test_los_20_sorteos_terminan_como_la_referencia(corridas):
    df = pd.DataFrame(final.filas_sorteos(corridas, "grabado"))
    assert len(corridas) == 20
    assert (df.resultado == "pasa").all(), df[df.resultado == "falla"][["caso_id", "etapa", "obtenido"]]


def test_la_comparacion_con_la_clave_detecta_una_liquidacion_alterada(corridas, tmp_path):
    x = corridas[("P01", 1)]
    estado = x["corrida"].estado
    assert final.diferencias_clave(estado)[0] == 0
    with open(estado["liquidacion"]["csv"], encoding="utf-8", newline="") as f:
        filas = list(csv.DictReader(f))
    filas[0]["premio"] = str(int(filas[0]["premio"]) + 1)
    alterado = tmp_path / "ganadores.csv"
    with alterado.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    falso = {**estado, "liquidacion": {**estado["liquidacion"], "csv": str(alterado)}}
    assert final.diferencias_clave(falso)[0] == 1


def test_las_solicitudes_fuera_de_alcance_y_la_tabla_manual():
    assert all(f["resultado"] == "pasa" for f in final.filas_solicitudes("grabado"))
    assert final.fila_tabla_manual("grabado")["resultado"] == "pasa"


def test_el_costo_del_mes_usa_un_mes_real_del_calendario():
    from escrutinio.calendario import resolver
    from datetime import date
    assert resolver("cruz_roja", date(2026, 12, 9)) is not None   # movido por el festivo del 8 de diciembre
    assert final.MES == (2026, 12)
