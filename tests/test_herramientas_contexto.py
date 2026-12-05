"""Capas 4 y 5: las herramientas reales, la búsqueda, el nodo Q y la robustez de la memoria. Sin clave."""
import json
from datetime import timedelta

import pytest

from falsos import ModeloFalso

from escrutinio import agente as ag
from escrutinio import flujo as fl
from escrutinio.busqueda import K, buscador, buscar
from escrutinio.calendario import resolver
from escrutinio.conocimiento import NO_SE, responder
from escrutinio.evaluacion.capa4 import ColaNoDisponible, _AdaptadorEnorme, _AdaptadorQueFalla, _entrada
from escrutinio.fuentes.sinteticas import adaptadores_sinteticos
from escrutinio.memoria import IncidenciaFuente, Memoria
from escrutinio.reloj import RelojSimulado


def _ctx(tmp_path, adaptadores=None, cola=list, buscador_=None, memoria=None):
    s = resolver("manizales", "2026-12-02")
    return ag.Contexto(sorteo=s.como_dict(), lecturas={}, reloj=RelojSimulado(s.momento() + timedelta(minutes=75)),
                       adaptadores=adaptadores or adaptadores_sinteticos("manizales"),
                       ruta_memoria=memoria or tmp_path / "incidencias.json", buscador=buscador_ or buscador(), cola=cola())


def _h(ctx, solo_lectura=False):
    return {t.name: t for t in ag.herramientas_reales(ctx, solo_lectura)}


# ---------------------------------------------------------------- herramientas reales
def test_las_herramientas_reales_tienen_el_mismo_contrato_que_las_simuladas(tmp_path):
    ctx = _ctx(tmp_path)
    reales, simuladas = ag.herramientas_reales(ctx), ag.herramientas_simuladas(ctx)
    assert [(t.name, t.description, t.args) for t in reales] == [(t.name, t.description, t.args) for t in simuladas]


def test_consultar_fuente_relee_el_sorteo_y_valida_los_argumentos(tmp_path):
    h = _h(_ctx(tmp_path))
    salida = h["consultar_fuente_oficial_a"].invoke({"loteria": "manizales", "fecha_sorteo": "2026-12-02"})
    assert salida.startswith("Fuente A (") and "4521" in salida
    assert "no existe" in h["consultar_fuente_oficial_a"].invoke({"loteria": "boyaca", "fecha_sorteo": "2026-12-02"})
    assert "AAAA-MM-DD" in h["consultar_fuente_oficial_b"].invoke({"loteria": "manizales", "fecha_sorteo": "02/12/2026"})
    assert "Solo se puede" in h["consultar_fuente_oficial_b"].invoke({"loteria": "manizales", "fecha_sorteo": "2026-11-18"})


def test_una_fuente_que_falla_devuelve_un_mensaje_y_no_una_excepcion(tmp_path):
    ad = {"A": _AdaptadorQueFalla(None), "B": adaptadores_sinteticos("manizales")["B"]}
    salida = _h(_ctx(tmp_path, adaptadores=ad))["consultar_fuente_oficial_a"].invoke(
        {"loteria": "manizales", "fecha_sorteo": "2026-12-02"})
    assert salida.startswith("Error: la fuente A no respondió") and "No supongas" in salida


def test_una_salida_enorme_se_recorta(tmp_path):
    base = adaptadores_sinteticos("manizales")
    ad = {"A": base["A"], "B": _AdaptadorEnorme(base["B"])}
    salida = _h(_ctx(tmp_path, adaptadores=ad))["consultar_fuente_oficial_b"].invoke(
        {"loteria": "manizales", "fecha_sorteo": "2026-12-02"})
    assert salida.endswith(ag.MARCA_RECORTE) and len(salida) <= ag.LARGO_MAXIMO + len(ag.MARCA_RECORTE) + 1


def test_escalar_con_la_cola_caida_no_guarda_y_lo_dice(tmp_path):
    ctx = _ctx(tmp_path, cola=ColaNoDisponible)
    salida = _h(ctx)["escalar_a_auditoria"].invoke({"prioridad": "alta", "resumen": "x"})
    assert salida.startswith("Error: la cola de auditoría no está disponible") and len(ctx.cola) == 0


def test_en_solo_lectura_las_reales_no_ofrecen_escalar(tmp_path):
    assert "escalar_a_auditoria" not in _h(_ctx(tmp_path), solo_lectura=True)


def test_leer_memoria_con_datos_vacia_y_danada(tmp_path):
    ruta = tmp_path / "incidencias.json"
    leer = lambda: _h(_ctx(tmp_path, memoria=ruta))["leer_memoria_incidencias"]  # noqa: E731
    assert "No hay incidencias previas" in leer().invoke({"loteria": "manizales"})
    Memoria(ruta).guardar([IncidenciaFuente(loteria="manizales", fuente="A", fecha_sorteo="2026-11-04", tipo="caida",
                                            registrada_en="2026-11-04T23:40:00-05:00")])
    assert "2026-11-04" in leer().invoke({"loteria": "manizales", "fuente": "A"})
    assert "No hay incidencias" in leer().invoke({"loteria": "manizales", "fuente": "B"})
    ruta.write_text("{dañado", encoding="utf-8")
    assert leer().invoke({"loteria": "manizales"}).startswith("Error: no se pudo leer la memoria")


def test_buscar_documentos_cita_el_documento_y_falla_sin_documentos(tmp_path):
    h = _h(_ctx(tmp_path))
    assert "[catalogo_fuentes.md]" in h["buscar_documentos"].invoke({"consulta": "ventana de publicación Medellín"})
    vacia = tmp_path / "vacia"
    vacia.mkdir()
    h = _h(_ctx(tmp_path, buscador_=buscador(vacia)))
    assert h["buscar_documentos"].invoke({"consulta": "ventana"}).startswith("Error: la búsqueda falló")


# ---------------------------------------------------------------- búsqueda
@pytest.mark.parametrize("pregunta, documento", [
    ("¿Cuál es la ventana de publicación de la Lotería de Medellín?", "catalogo_fuentes.md"),
    ("¿Cuánto paga la modalidad 3 cifras directo?", "reglamento_chance.md"),
])
def test_la_busqueda_trae_el_documento_esperado_en_k3(pregunta, documento):
    r = buscar(pregunta)
    assert len(r) <= K and documento in {x["documento"] for x in r}


# ---------------------------------------------------------------- nodo Q
def _respuesta(**c):
    return {"texto": json.dumps({"sabe": True, "respuesta": "Paga 400 por peso.", "documentos_citados": [],
                                 "choque": False} | c)}


def test_nodo_q_cita_lo_recuperado_y_marca_la_cita_inventada():
    ok = responder("¿Cuánto paga la modalidad 3 cifras directo?",
                   ModeloFalso(respuestas=[_respuesta(documentos_citados=["reglamento_chance.md"])]), "falso")
    assert ok.cita_valida and ok.respuesta.endswith("(Fuente: reglamento_chance.md)")
    malo = responder("¿Cuánto paga la modalidad 3 cifras directo?",
                     ModeloFalso(respuestas=[_respuesta(documentos_citados=["inventado.md"])]), "falso")
    assert not malo.cita_valida and "Aviso" in malo.respuesta


def test_nodo_q_recibe_solo_los_fragmentos_recuperados():
    m = ModeloFalso(respuestas=[_respuesta(sabe=False, respuesta=NO_SE)])
    r = responder("¿Cuánto cuesta el billete entero de la Lotería de Medellín?", m, "falso")
    humano = m.vistos[0][-1].content
    assert not r.sabe and r.citas == [] and humano.count("\n[") + humano.startswith("[") <= K + 1
    assert all(f"[{x['documento']}]" in humano for x in r.recuperados)


def test_nodo_q_sin_documentos_se_abstiene_sin_llamar_al_modelo(tmp_path):
    m = ModeloFalso(respuestas=[_respuesta()])
    r = responder("¿Cuánto paga?", m, "falso", carpeta=str(tmp_path))
    assert r.respuesta == NO_SE and r.llamadas == 0 and r.error and m.vistos == []


# ---------------------------------------------------------------- memoria dañada en el flujo
def test_con_la_memoria_danada_el_flujo_escala_igual_y_no_la_sobrescribe(tmp_path):
    danada = tmp_path / "semilla.json"
    danada.write_text("{esto no es un JSON válido", encoding="utf-8")
    dep = fl.dependencias("grabado", carpeta=tmp_path / "estado", memoria_inicial=danada)
    c = fl.correr(fl.construir(dep), _entrada("C08"), None, "F-MEMORIA", "capa5")
    assert c.error is None and c.estado["fin"] == "escalado" and c.estado["aviso_memoria"]
    assert c.estado["memoria_guardada"] == []
    assert dep.carpetas.archivo_memoria.read_text(encoding="utf-8") == "{esto no es un JSON válido"
