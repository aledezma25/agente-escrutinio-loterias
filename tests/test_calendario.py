"""F1: pruebas del calendario y de la regla de festivos, con las fechas que da la librería `holidays`."""
from datetime import date

import pytest

from escrutinio import calendario as cal
from escrutinio.calendario import es_festivo, es_habil, resolver, sorteos_entre
from escrutinio.configuracion import lista_blanca, loterias


def test_cinco_loterias_y_lista_blanca_de_diez():
    assert set(loterias()) == {"cundinamarca", "cruz_roja", "manizales", "bogota", "medellin"}
    assert len(lista_blanca()) == 10


def test_festivos_de_holidays_que_usan_las_pruebas():
    # Comprobados con holidays.Colombia: si la librería cambia, estas pruebas lo avisan.
    for d in ("2026-11-02", "2026-11-16", "2026-12-08", "2026-04-02", "2026-04-03", "2026-12-25"):
        assert es_festivo(date.fromisoformat(d)), d
    assert not es_festivo(date(2026, 12, 9))
    assert not es_habil(date(2026, 12, 12))  # sábado


def test_dia_normal_sin_festivo():
    s = resolver("manizales", "2026-12-02")
    assert s and s.fecha_sorteo == "2026-12-02" and not s.movido_por_festivo and s.hora == "22:30"


def test_dia_sin_sorteo():
    assert resolver("manizales", "2026-12-03") is None   # jueves: no juega Manizales
    assert resolver("medellin", "2026-12-12") is None    # sábado


def test_lunes_festivo_cundinamarca_juega_el_martes_con_cruz_roja():
    assert resolver("cundinamarca", "2026-11-02") is None
    s = resolver("cundinamarca", "2026-11-03")
    assert s.movido_por_festivo and s.fecha_nominal == "2026-11-02"
    del_dia = {x.loteria for x in sorteos_entre("2026-11-03", "2026-11-03")}
    assert del_dia == {"cundinamarca", "cruz_roja"}


def test_caso_10_cruz_roja_8_dic_pasa_al_9_con_manizales():
    assert resolver("cruz_roja", "2026-12-08") is None
    s = resolver("cruz_roja", "2026-12-09")
    assert s.movido_por_festivo and s.fecha_nominal == "2026-12-08"
    assert "Inmaculada" in s.festivo
    del_dia = {x.loteria for x in sorteos_entre("2026-12-09", "2026-12-09")}
    assert del_dia == {"cruz_roja", "manizales"}


def test_jueves_y_viernes_festivos_seguidos():
    # Jueves Santo (2 abr 2026) y Viernes Santo (3 abr 2026): Bogotá y Medellín pasan al lunes 6 con Cundinamarca.
    assert resolver("bogota", "2026-04-02") is None
    assert resolver("bogota", "2026-04-03") is None
    assert resolver("bogota", "2026-04-06").fecha_nominal == "2026-04-02"
    assert resolver("medellin", "2026-04-06").fecha_nominal == "2026-04-03"
    del_dia = {x.loteria for x in sorteos_entre("2026-04-06", "2026-04-06")}
    assert del_dia == {"cundinamarca", "bogota", "medellin"}


def test_jueves_festivo_bogota_juega_el_viernes_con_medellin():
    # 1 ene 2026 es jueves festivo y el viernes 2 es hábil.
    s = resolver("bogota", "2026-01-02")
    assert s.movido_por_festivo and s.fecha_nominal == "2026-01-01"
    assert {x.loteria for x in sorteos_entre("2026-01-02", "2026-01-02")} == {"bogota", "medellin"}


def test_viernes_festivo_medellin_juega_el_lunes_con_cundinamarca():
    s = resolver("medellin", "2026-12-28")
    assert s.movido_por_festivo and s.fecha_nominal == "2026-12-25"
    assert {x.loteria for x in sorteos_entre("2026-12-28", "2026-12-28")} == {"cundinamarca", "medellin"}


def test_viernes_festivo_y_lunes_festivo_pasa_al_martes(monkeypatch):
    # Entre 2026 y 2030 no hay un viernes festivo seguido de un lunes festivo en holidays.Colombia.
    # La regla se prueba inyectando, solo en esta prueba, un lunes festivo después del 25 dic 2026.
    originales = cal._festivos(2026)
    falsos = {**originales, date(2026, 12, 28): "festivo inyectado para la prueba"}
    monkeypatch.setattr(cal, "_festivos", lambda anio: falsos if anio == 2026 else originales)
    assert resolver("medellin", "2026-12-28") is None
    s = resolver("medellin", "2026-12-29")
    assert s.fecha_nominal == "2026-12-25"
    assert resolver("cundinamarca", "2026-12-29").fecha_nominal == "2026-12-28"


def test_rango_de_los_sorteos_sinteticos():
    sorteos = sorteos_entre("2026-11-02", "2026-12-11")
    # 6 semanas menos 1 día (no llega al sábado): 30 sorteos, todos en día hábil
    assert len(sorteos) == 30
    assert all(es_habil(date.fromisoformat(s.fecha_sorteo)) for s in sorteos)


@pytest.mark.parametrize("codigo", ["cundinamarca", "cruz_roja", "manizales", "bogota", "medellin"])
def test_loteria_desconocida_y_codigo_valido(codigo):
    assert resolver(codigo, "2026-11-30") is None or resolver(codigo, "2026-11-30").loteria == codigo
    with pytest.raises(ValueError):
        resolver("quindio", "2026-11-30")
