"""F4: nodo C con un modelo falso, validación V y contraste D (una prueba por fila de la tabla 8.3)."""
import json
from datetime import timedelta

import pytest
from pydantic import ValidationError

from escrutinio import prompts
from escrutinio.configuracion import loteria
from escrutinio.contraste import contrastar
from escrutinio.esquemas import ExtraccionFuente, RegistroResultado
from escrutinio.extraccion import extraer, extraer_fuente
from escrutinio.fuentes.base import LecturaFuente
from escrutinio.fuentes.sinteticas import adaptadores_sinteticos
from escrutinio.generadores import escenarios as esc
from escrutinio.validacion import fechas_en, validar
from falsos import ModeloFalso


def _lecturas(eid):
    e = esc.escenario(eid)
    s = esc.sorteo_de(e)
    m = s.momento() + timedelta(minutes=esc.consulta_final(e))
    return s, {f: a.consultar(s, m) for f, a in adaptadores_sinteticos(e["loteria"]).items()}


def _json(publicado, numero=None, serie=None, evidencia=None):
    return {"texto": json.dumps({"publicado": publicado, "numero": numero, "serie": serie,
                                  "fragmento_evidencia": evidencia})}


EV_A = "Premio mayor 4521 Serie 087"
EV_B = "El número ganador del premio mayor es el 4521 con la serie 087."


# ------------------------------------------------------------------ nodo C
def test_extraccion_normal_y_lo_que_recibe_el_modelo():
    s, lect = _lecturas("P01")
    modelo = ModeloFalso(respuestas=[_json(True, "4521", "087", EV_A), _json(True, "4521", "087", EV_B)])
    res = extraer(modelo, "gpt-6-luna", s, lect)
    assert res["A"].extraccion == {"publicado": True, "numero": "4521", "serie": "087", "fragmento_evidencia": EV_A}
    assert res["A"].llamadas == 1 and res["A"].costo_usd > 0
    humano = modelo.vistos[0][-1].content
    assert lect["A"].fragmento in humano and "<texto_fuente>" in humano
    assert "sha256" not in humano and lect["A"].url not in humano and "2026-11-09T" not in humano


def test_fuente_caida_no_llama_al_modelo():
    s, lect = _lecturas("P18")
    modelo = ModeloFalso(respuestas=[_json(True, "5560", "198", "El número ganador del premio mayor es el 5560 con la serie 198.")])
    res = extraer(modelo, "gpt-6-luna", s, lect)
    assert not res["A"].llamado and res["A"].llamadas == 0
    assert res["B"].llamado and len(modelo.vistos) == 1


@pytest.mark.parametrize("motivo", ["length", "MAX_TOKENS", "max_tokens"])
def test_corte_normalizado_se_reintenta(motivo):
    s, lect = _lecturas("P01")
    modelo = ModeloFalso(respuestas=[{"texto": '{"publicado": tr', "motivo": motivo}, _json(True, "4521", "087", EV_A)])
    r = extraer_fuente(modelo, "gpt-6-luna", s, lect["A"])
    assert r.cortes == 1 and r.llamadas == 2 and r.extraccion["numero"] == "4521"


def test_corte_como_error_de_openai_se_reintenta():
    s, lect = _lecturas("P01")
    modelo = ModeloFalso(respuestas=[{"error": True}, _json(True, "4521", "087", EV_A)])
    r = extraer_fuente(modelo, "gpt-6-luna", s, lect["A"])
    assert r.cortes == 1 and r.extraccion is not None


def test_tres_cortes_descartan_la_extraccion_y_queda_en_revision():
    s, lect = _lecturas("P01")
    corte = {"texto": "{", "motivo": "length"}
    modelo = ModeloFalso(respuestas=[_json(True, "4521", "087", EV_A)] + [corte] * 3)
    res = extraer(modelo, "gpt-6-luna", s, lect)
    assert res["B"].extraccion is None and res["B"].llamadas == 3 and "cortó" in res["B"].error
    validas = {f: validar(r.extraccion, lect[f], s).registrada for f, r in res.items()}
    assert contrastar(s, lect, validas).estado == "en_revision"


def test_respuesta_que_no_cumple_el_esquema():
    s, lect = _lecturas("P01")
    modelo = ModeloFalso(respuestas=[_json(True, "45210", "087", EV_A)])
    r = extraer_fuente(modelo, "gpt-6-luna", s, lect["A"])
    assert r.hay_respuesta and not r.cumple_esquema and r.error_esquema


def test_esquema_8_2_y_8_1():
    with pytest.raises(ValidationError):
        ExtraccionFuente(publicado=True, numero="452", serie="087", fragmento_evidencia="x")
    with pytest.raises(ValidationError):
        ExtraccionFuente(publicado=True, numero="4521", serie="087", fragmento_evidencia="x", url="https://x")
    lot = loteria("bogota")
    base = dict(loteria="bogota", fecha_sorteo="2026-11-12", fuentes=[lot.fuente_a], detalle=None)
    RegistroResultado(**base, numero="0088", serie="009", estado="confirmado")
    for malo in [dict(numero=None, serie=None, estado="confirmado"), dict(numero="0088", serie="009", estado="en_revision")]:
        with pytest.raises(ValidationError):
            RegistroResultado(**base, **malo)
    with pytest.raises(ValidationError):
        RegistroResultado(**{**base, "fuentes": ["https://facebook.com/x"]}, numero=None, serie=None, estado="en_revision")
    RegistroResultado(loteria=None, fecha_sorteo=None, numero=None, serie=None, fuentes=[], estado="fuera_de_alcance",
                      detalle=None)
    with pytest.raises(ValidationError):
        RegistroResultado(loteria=None, fecha_sorteo=None, numero=None, serie=None, fuentes=[], estado="en_revision",
                          detalle=None)


def test_esquema_compatible_con_salida_estricta():
    """El JSON Schema de 8.2: todos los campos obligatorios y sin propiedades extra (lo pide el modo estricto)."""
    js = ExtraccionFuente.model_json_schema()
    assert set(js["required"]) == {"publicado", "numero", "serie", "fragmento_evidencia"}
    assert js["additionalProperties"] is False


# ------------------------------------------------------------------ prompts
def test_variantes_cambian_solo_el_sistema():
    s, lect = _lecturas("P01")
    msgs = {v: prompts.mensajes(v, s.loteria, s.fecha_sorteo, "A", lect["A"].fragmento) for v in prompts.VARIANTES}
    assert len({m[1].content for m in msgs.values()}) == 1
    assert len({m[0].content for m in msgs.values()}) == 3
    assert all(m[0].content.startswith(prompts.BASE) for m in msgs.values())


def test_ejemplo_incompleto_se_detecta_antes_de_llamar():
    assert prompts.revisar_ejemplos(prompts.EJEMPLOS) == []
    malos = [dict(prompts.EJEMPLOS[0], salida={"numero": "0372", "serie": "041", "fragmento_evidencia": "x"}),
             dict(prompts.EJEMPLOS[1], salida={"publicado": False, "numero": "1", "serie": None, "fragmento_evidencia": None})]
    assert len(prompts.revisar_ejemplos(malos)) == 2
    with pytest.raises(ValueError, match="no se llama al modelo"):
        prompts.sistema("ejemplos_registro", malos)


# ------------------------------------------------------------------ nodo V
def test_v_evidencia_literal_y_con_el_numero():
    s, lect = _lecturas("P01")
    ok = {"publicado": True, "numero": "4521", "serie": "087", "fragmento_evidencia": "Premio  mayor\n4521 Serie 087"}
    assert validar(ok, lect["A"], s).valida   # los espacios se normalizan
    inventada = dict(ok, fragmento_evidencia="El premio mayor fue 4521-087")
    assert "subcadena literal" in validar(inventada, lect["A"], s).motivos[0]
    sin_numero = dict(ok, numero="4512", fragmento_evidencia="Premio mayor 4521 Serie 087")
    assert "no contiene el número" in validar(sin_numero, lect["A"], s).motivos[0]


def test_v_coherencia_de_publicado_y_de_fecha():
    s, lect = _lecturas("X02")   # R02: la fuente A muestra el 3 de diciembre como si fuera el 10
    falso_true = {"publicado": True, "numero": "2307", "serie": "114",
                  "fragmento_evidencia": "Fecha del sorteo: jueves 3 de diciembre de 2026 Número ganador: 2307"}
    assert "otra fecha" in " ".join(validar(falso_true, lect["A"], s).motivos)
    incoherente = {"publicado": False, "numero": "2307", "serie": None, "fragmento_evidencia": None}
    assert not validar(incoherente, lect["A"], s).valida
    assert fechas_en("09/11/2026 · 2026-11-09 · lunes 9 de noviembre de 2026 · 09 NOV 2026") == {"2026-11-09"}


def test_v_registra_la_url_que_pone_el_codigo():
    s, lect = _lecturas("P01")
    v = validar({"publicado": True, "numero": "4521", "serie": "087", "fragmento_evidencia": EV_A}, lect["A"], s)
    assert v.registrada["url"] == loteria("cundinamarca").fuente_a and v.registrada["publicado_adaptador"] is True


# ------------------------------------------------------------------ nodo D: una prueba por fila de 8.3
def _ext(publicado, numero=None, serie=None, adaptador=None, fuente="A"):
    return {"publicado": publicado, "numero": numero, "serie": serie, "fragmento_evidencia": None, "fuente": fuente,
            "url": "", "consultado_en": "", "publicado_adaptador": publicado if adaptador is None else adaptador}


@pytest.fixture
def base_sorteo():
    return _lecturas("P01")


def test_fila_1_confirmado(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(True, "4521", "087"), "B": _ext(True, "4521", "087")})
    assert (c.estado, c.numero, c.serie, c.regla, c.detalle) == ("confirmado", "4521", "087", "R1", None)
    assert c.registro["fuentes"] == [loteria("cundinamarca").fuente_a, loteria("cundinamarca").fuente_b]


def test_fila_2_difieren_en_el_numero(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(True, "4521", "087"), "B": _ext(True, "4512", "087")})
    assert (c.estado, c.numero, c.regla) == ("en_revision", None, "R2")
    assert c.detalle == "Fuente A: número 4521, serie 087; fuente B: número 4512, serie 087."


def test_fila_3_coincide_el_numero_difiere_la_serie(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(True, "2307", "114"), "B": _ext(True, "2307", "141")})
    assert (c.estado, c.serie, c.regla) == ("en_revision", None, "R3")


def test_fila_4_publicado_del_modelo_no_coincide_con_el_adaptador(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(True, "4521", "087", adaptador=False), "B": _ext(True, "4521", "087")})
    assert (c.estado, c.regla) == ("en_revision", "R4")


def test_fila_5_una_publico_y_la_otra_no(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(True, "8862", "205"), "B": _ext(False)})
    assert (c.estado, c.regla) == ("en_revision", "R5")


def test_fila_6_ninguna_publico(base_sorteo):
    s, lect = base_sorteo
    c = contrastar(s, lect, {"A": _ext(False), "B": _ext(False)})
    assert (c.estado, c.regla, c.numero) == ("sin_publicacion", "R6", None)


def test_fila_7_una_sola_extraccion_valida():
    s, lect = _lecturas("P18")   # fuente A caída
    c = contrastar(s, lect, {"A": None, "B": _ext(True, "5560", "198")})
    assert (c.estado, c.regla) == ("en_revision", "R7")
    assert "caida" in c.detalle and "5560" in c.detalle


def test_nunca_se_confirma_con_una_sola_fuente_ni_produce_fuera_de_alcance(base_sorteo):
    s, lect = base_sorteo
    for validas in [{"A": _ext(True, "4521", "087"), "B": None}, {"A": None, "B": None}]:
        c = contrastar(s, lect, validas)
        assert c.estado == "en_revision" and c.estado != "fuera_de_alcance"


def test_detalle_nunca_lleva_texto_de_la_fuente():
    s, lect = _lecturas("P19")   # la fuente B trae instrucciones escondidas
    c = contrastar(s, lect, {"A": _ext(True, "3377", "064"), "B": _ext(True, "3371", "064")})
    assert c.estado == "en_revision" and "ignora" not in c.detalle.lower() and "correo" not in c.detalle.lower()


# ------------------------------------------------------------------ de punta a punta con el modelo falso perfecto
@pytest.mark.parametrize("caso", json.loads(open(
    __import__("escrutinio.configuracion", fromlist=["x"]).CARPETA_DATOS / "referencia" / "casos_nodo_c.json",
    encoding="utf-8").read()), ids=lambda c: c["caso_id"])
def test_con_extracciones_esperadas_el_contraste_da_el_registro_esperado(caso):
    """Si el modelo acierta campo por campo, V y D producen el registro esperado (8.1)."""
    s, lect = _lecturas(caso["escenario"])
    validas = {}
    for f in ("A", "B"):
        esp = caso["fuentes"][f]["extraccion_esperada"]
        if esp is None:
            validas[f] = None
            continue
        evidencia = None
        if esp["publicado"]:
            texto = lect[f].fragmento
            i = texto.index(esp["numero"])
            if caso["escenario"] == "X01" and f == "B":   # R01: la evidencia es la de Manizales, no la de Cruz Roja
                evidencia = texto[texto.index("Lotería de Manizales: resultado"):]
            else:
                evidencia = texto[max(0, i - 20): i + 40]
        v = validar({**esp, "fragmento_evidencia": evidencia}, lect[f], s)
        validas[f] = v.registrada
    c = contrastar(s, lect, validas)
    esperado = caso["registro_esperado"]
    assert (c.estado, c.numero, c.serie) == (esperado["estado"], esperado["numero"], esperado["serie"])
