"""F12: el adaptador real, sin red. El HTML de estas pruebas es mínimo y escrito a mano (números inventados): imita
la estructura de los sitios, no es una copia de sus páginas."""
import httpx
import pytest

from escrutinio.calendario import resolver
from escrutinio.fuentes import reales as r
from escrutinio.reloj import ZONA

ESPECTADOR = """<html><body><div class="ee-lotteries-list"><h2>Lotería de Medellín</h2>
<div class="LotteryCard"><ul>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Fecha:&nbsp;</span>Viernes 4 de diciembre de 2026</li>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Sorteo:&nbsp;#</span>9.999</li>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Resultados:&nbsp;</span><span class="LotteryCard-Result">4</span>
  <span class="LotteryCard-Separator">&nbsp;&#8211;&nbsp;</span><span class="LotteryCard-Result">5</span>
  <span class="LotteryCard-Separator">&nbsp;&#8211;&nbsp;</span><span class="LotteryCard-Result">2</span>
  <span class="LotteryCard-Separator">&nbsp;&#8211;&nbsp;</span><span class="LotteryCard-Result">1</span></li>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Serie:&nbsp;</span>087</li></ul></div>
<div class="LotteryCard"><ul>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Fecha:&nbsp;</span>Viernes 27 de noviembre de 2026</li>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Resultados:&nbsp;</span><span class="LotteryCard-Result">1</span>
  <span class="LotteryCard-Result">2</span><span class="LotteryCard-Result">3</span><span class="LotteryCard-Result">4</span></li>
 <li class="LotteryCard-Item"><span class="LotteryCard-Title">Serie:&nbsp;</span>555</li></ul></div>
</div></body></html>"""


def _manizales(fecha="02 de diciembre de 2026", cifras="4521087"):
    cajas = "".join(f'<div class="elementor-flip-box"><div class="elementor-flip-box__front">'
                    f'<h2 class="elementor-flip-box__layer__title"> {c} </h2></div>'
                    f'<div class="elementor-flip-box__back"><h2 class="elementor-flip-box__layer__title"> {c} </h2>'
                    f'</div></div>' for c in cifras)
    return (f'<html><body><div><h2 class="elementor-heading-title">4984</h2></div>'
            f'<div class="w"><h1 class="elementor-heading-title">Resultados<b> {fecha} </b> - Premio Mayor <b>$ 3.000 '
            f'Millones</b></h1></div>\n<div class="e-grid">{cajas}</div></body></html>')


def _sesion(rutas: dict, pedidos: list | None = None) -> r.SesionReal:
    """rutas: url → (status, cuerpo) o una excepción. Anota cada petición y su User-Agent."""
    def responder(req: httpx.Request):
        if pedidos is not None:
            pedidos.append((str(req.url), req.headers.get("user-agent")))
        x = rutas.get(str(req.url), (404, ""))
        if isinstance(x, Exception):
            raise x
        return httpx.Response(x[0], text=x[1])
    return r.SesionReal(cliente=httpx.Client(transport=httpx.MockTransport(responder), follow_redirects=False))


URL_B_MED = "https://www.elespectador.com/resultados-loterias/loteria-de-medellin/"
URL_A_MAN = "https://loteriademanizales.com/"
ROBOTS_EE = "https://www.elespectador.com/robots.txt"
ROBOTS_MAN = "https://loteriademanizales.com/robots.txt"
MOMENTO = resolver("medellin", "2026-12-04").momento()


# ---------------------------------------------------------------- reglas de lectura
def test_espectador_toma_solo_la_tarjeta_del_sorteo_y_junta_las_cifras():
    leido = r.leer_espectador_real(ESPECTADOR, resolver("medellin", "2026-12-04"))
    assert leido.estado == "ok" and leido.publicado
    assert "Resultados: 4521." in leido.fragmento and "Serie: 087." in leido.fragmento
    assert "555" not in leido.fragmento and "27 de noviembre" not in leido.fragmento


def test_espectador_sin_el_sorteo_pedido_no_ve_publicacion():
    leido = r.leer_espectador_real(ESPECTADOR, resolver("medellin", "2026-12-11"))
    assert leido.estado == "ok" and not leido.publicado
    assert "4 de diciembre" in leido.fragmento     # la tarjeta más reciente, para que el nodo C diga «no»


def test_espectador_con_otra_loteria_o_sin_tarjetas_es_formato_cambiado():
    assert r.leer_espectador_real(ESPECTADOR, resolver("bogota", "2026-12-03")).estado == "formato_cambiado"
    assert r.leer_espectador_real("<html><body></body></html>", resolver("medellin", "2026-12-04")).estado == \
        "formato_cambiado"


def test_manizales_separa_numero_y_serie_y_no_pasa_el_numero_de_sorteo():
    leido = r.leer_manizales_real(_manizales(), resolver("manizales", "2026-12-02"))
    assert leido.estado == "ok" and leido.publicado
    assert "Número: 4521. Serie: 087." in leido.fragmento and "4984" not in leido.fragmento


def test_manizales_otra_fecha_no_publicado_y_cifras_incompletas_formato_cambiado():
    assert not r.leer_manizales_real(_manizales(), resolver("manizales", "2026-11-25")).publicado
    assert r.leer_manizales_real(_manizales(cifras="452108"), resolver("manizales", "2026-12-02")).estado == \
        "formato_cambiado"


# ---------------------------------------------------------------- la sesión
def test_una_sola_peticion_por_fuente_aunque_se_consulte_varias_veces():
    pedidos = []
    ses = _sesion({ROBOTS_EE: (200, "User-agent: *\nDisallow: /privado/"), URL_B_MED: (200, ESPECTADOR)}, pedidos)
    s = resolver("medellin", "2026-12-04")
    for _ in range(3):
        for a in (ses.adaptadores("medellin")["B"], r.AdaptadorReal("medellin", "B", ses)):
            lec = a.consultar(s, MOMENTO)
    assert lec.estado == "ok" and lec.publicado_adaptador and lec.url == URL_B_MED
    assert [u for u, _ in pedidos] == [ROBOTS_EE, URL_B_MED]


def test_el_user_agent_es_honesto_y_no_lleva_datos_de_nadie():
    pedidos = []
    ses = _sesion({ROBOTS_EE: (404, ""), URL_B_MED: (200, ESPECTADOR)}, pedidos)
    ses.adaptadores("medellin")["B"].consultar(resolver("medellin", "2026-12-04"), MOMENTO)
    assert {ua for _, ua in pedidos} == {r.USER_AGENT}
    assert "solo lectura" in r.USER_AGENT and "@" not in r.USER_AGENT


def test_robots_que_no_permite_no_consulta_la_pagina():
    pedidos = []
    ses = _sesion({ROBOTS_EE: (200, "User-agent: *\nDisallow: /resultados-loterias/")}, pedidos)
    lec = ses.adaptadores("medellin")["B"].consultar(resolver("medellin", "2026-12-04"), MOMENTO)
    assert lec.estado == "no_disponible" and "robots.txt" in lec.detalle
    assert [u for u, _ in pedidos] == [ROBOTS_EE]


def test_robots_que_no_responde_no_consulta_la_pagina():
    ses = _sesion({ROBOTS_EE: (503, "")})
    lec = ses.adaptadores("medellin")["B"].consultar(resolver("medellin", "2026-12-04"), MOMENTO)
    assert lec.estado == "no_disponible" and ses.peticiones == [ROBOTS_EE]


@pytest.mark.parametrize("respuesta, estado", [
    ((403, "prohibido"), "bloqueada"),
    ((429, ""), "bloqueada"),
    ((500, ""), "caida"),
    ((301, ""), "no_disponible"),
    (httpx.ReadTimeout("lento"), "caida"),
    (httpx.ConnectError("sin red"), "caida"),
])
def test_fallas_http(respuesta, estado):
    ses = _sesion({ROBOTS_MAN: (404, ""), URL_A_MAN: respuesta})
    lec = ses.adaptadores("manizales")["A"].consultar(resolver("manizales", "2026-12-02"), MOMENTO)
    assert lec.estado == estado and lec.fragmento is None and lec.detalle


@pytest.mark.parametrize("loteria, fecha, estado", [
    ("cundinamarca", "2026-11-30", "no_disponible"),
    ("cruz_roja", "2026-12-01", "no_disponible"),
    ("medellin", "2026-12-04", "no_disponible"),
    ("bogota", "2026-12-03", "bloqueada"),
])
def test_fuentes_a_sin_regla_no_se_consultan(loteria, fecha, estado):
    ses = _sesion({})
    lec = ses.adaptadores(loteria)["A"].consultar(resolver(loteria, fecha), MOMENTO)
    assert lec.estado == estado and ses.peticiones == []


def test_el_reloj_empieza_al_final_de_la_ventana():
    from escrutinio.configuracion import publicacion
    s = resolver("manizales", "2026-12-02")
    reloj = r.reloj_para(s, publicacion())
    assert (reloj.ahora() - s.momento()).total_seconds() / 60 == 75 and reloj.ahora().tzinfo == ZONA


# ---------------------------------------------------------------- el CLI
def test_cli_fuentes_reales_solo_en_vivo(capsys):
    from escrutinio.cli import main
    assert main(["escrutar", "--loteria", "manizales", "--fecha", "2026-12-02", "--fuentes", "reales"]) == 2
    assert "--modo en_vivo" in capsys.readouterr().out


def test_cli_fuentes_reales_rechaza_un_sorteo_que_no_se_ha_jugado(capsys):
    from escrutinio.cli import main
    assert main(["escrutar", "--loteria", "manizales", "--fecha", "2027-01-13", "--fuentes", "reales",
                 "--modo", "en_vivo"]) == 2
    assert "todavía no se ha jugado" in capsys.readouterr().out


def test_el_flujo_con_fuentes_reales_simuladas_consulta_una_vez_y_escala(tmp_path):
    """Medellín: la fuente A no se consulta, así que hay una sola extracción válida (R7) y se escala.
    El nodo C y el agente usan modelos falsos: la prueba revisa el flujo, no el modelo."""
    from falsos import ModeloFalso
    import json
    from escrutinio import flujo as fl
    from escrutinio.configuracion import publicacion

    s = resolver("medellin", "2026-12-04")
    ses = _sesion({ROBOTS_EE: (404, ""), URL_B_MED: (200, ESPECTADOR)})
    ext = json.dumps({"publicado": True, "numero": "4521", "serie": "087",
                      "fragmento_evidencia": "Resultados: 4521. Serie: 087."})
    dep = fl.dependencias("grabado", carpeta=tmp_path, reloj=r.reloj_para(s, publicacion()))
    dep.modelo_c = ModeloFalso(respuestas=[{"texto": ext}])
    dep.modelo_agente = ModeloFalso(respuestas=[{"texto": "La fuente A no está disponible; solo hay una fuente."}])
    dep.adaptadores = ses.adaptadores
    c = fl.correr(fl.construir(dep), {"loteria": "medellin", "fecha": "2026-12-04"}, None, id_corrida="real")
    assert c.estado["contraste"]["estado"] == "en_revision"
    assert len(c.estado["consultas"]) == 1
    assert ses.peticiones == [ROBOTS_EE, URL_B_MED]
