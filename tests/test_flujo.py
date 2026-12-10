"""El flujo (capa 3): rutas, pausas, reintentos, parada del agente, registro, memoria y CLI. En modo grabado."""
import json
from typing import Any

import pytest
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from pydantic import PrivateAttr

from escrutinio import agente as ag
from escrutinio import flujo as fl
from escrutinio.cli import main
from escrutinio.configuracion import CARPETA_DATOS
from escrutinio.memoria import IncidenciaFuente, Memoria
from escrutinio.registro import Carpetas, Registro, ResultadoInmutable

RUTAS = {c["caso_id"]: c for c in json.loads((CARPETA_DATOS / "referencia" / "rutas_esperadas.json").read_text("utf-8"))}


def _correr(caso_id, tmp_path, **cambios):
    caso = RUTAS[caso_id]
    dep = fl.dependencias("grabado", carpeta=tmp_path / caso_id, **cambios)
    g = fl.construir(dep)
    dec = fl.decisiones_simuladas(**caso["decisiones"]) if caso["decisiones"] else None
    return fl.correr(g, dict(caso["entrada"]), dec, caso_id, "prueba"), dep, g


@pytest.mark.parametrize("caso_id", ["C01", "C03", "C06", "C08", "C02", "C05a", "R03", "K-SIN-SORTEO",
                                     "K-FESTIVO-NOMINAL", "AU-RECHAZA", "FS-AMBIGUA"])
def test_cada_caso_sigue_su_ruta(caso_id, tmp_path):
    c, _, _ = _correr(caso_id, tmp_path)
    assert c.error is None
    assert c.ruta == RUTAS[caso_id]["ruta_esperada"]
    assert c.estado["fin"] == RUTAS[caso_id]["fin_esperado"]


def test_los_reintentos_no_gastan_llamadas(tmp_path):
    c, dep, _ = _correr("C06", tmp_path)
    assert c.ruta.count("consultar_fuentes") == 4
    assert sum(m["llamadas"] for m in c.estado["metricas"] if m["nodo"] == "extraer") == 2
    assert dep.reloj.esperas == [15.0, 10.0, 10.0, 10.0]


def test_confirmado_se_aprueba_se_registra_y_queda_inmutable(tmp_path):
    c, dep, _ = _correr("C01", tmp_path)
    reg = Registro(dep.carpetas)
    assert reg.esta_aprobado("cundinamarca", "2026-11-09")
    assert (dep.carpetas.salidas / "cundinamarca_2026-11-09" / "ganadores.csv").exists()
    with pytest.raises(ResultadoInmutable):
        reg.modificar("cundinamarca", "2026-11-09", numero="0000")
    informe = json.loads(open(c.estado["informe_auditoria"]["json"], encoding="utf-8").read())
    assert informe["liquidacion"]["ganadores"] > 0
    assert (dep.carpetas.bandeja / c.estado["informe_bandeja"]).exists()
    acciones = [b["accion"] for b in reg.bitacora()]
    assert acciones == ["liquidar", "enviar_informe_al_auditor", "registrar_resultado_aprobado"]
    assert reg.bitacora()[-1]["simulada"] and "Listo para el proceso de pago" in c.estado["respuesta"]


def test_sin_decision_del_auditor_hay_informe_pero_no_registro(tmp_path):
    """Como en el diagrama: premios, CSV e informe van antes del auditor; registrar va solo después."""
    dep = fl.dependencias("grabado", carpeta=tmp_path)
    g = fl.construir(dep)
    c = fl.correr(g, {"loteria": "cundinamarca", "fecha": "2026-11-09"}, None, "S02", "prueba")
    assert c.pausado_en == "aprobacion_auditor" and len(c.pausas) == 1
    assert (dep.carpetas.salidas / "cundinamarca_2026-11-09" / "ganadores.csv").exists()
    assert (dep.carpetas.bandeja / c.estado["informe_bandeja"]).exists()
    assert Registro(dep.carpetas).obtener("cundinamarca", "2026-11-09") is None
    c = fl.reanudar(g, c, {"decision": "aprobar", "id": "auditor-01"})
    assert c.pausado_en is None and Registro(dep.carpetas).esta_aprobado("cundinamarca", "2026-11-09")
    acciones = [b["accion"] for b in Registro(dep.carpetas).bitacora()]
    assert acciones.count("enviar_informe_al_auditor") == 1 and acciones.count("liquidar") == 1


def test_devuelto_por_el_auditor_se_escala_y_no_va_a_memoria(tmp_path):
    c, dep, _ = _correr("AU-RECHAZA", tmp_path)
    reg = Registro(dep.carpetas)
    assert c.estado["memoria_guardada"] == [] and reg.obtener("cundinamarca", "2026-11-09") is None
    assert [b["accion"] for b in reg.bitacora()][-2:] == ["devolver_para_revision", "escalar_revision_humana"]
    inc = reg.incidencias()
    assert len(inc) == 1 and inc[0]["accion"] == "escalar_revision_humana" and "devolvió" in inc[0]["motivo"]
    assert (dep.carpetas.bandeja_analista / f"incidencia_{inc[0]['id']}.json").exists()


def test_en_revision_alerta_al_analista(tmp_path):
    c, dep, _ = _correr("C02", tmp_path)
    inc = Registro(dep.carpetas).incidencias()
    assert [i["accion"] for i in inc] == ["alertar_analista"] and c.estado["respuesta"].startswith("Alerta al analista")
    assert (dep.carpetas.bandeja_analista / f"incidencia_{inc[0]['id']}.json").exists()
    assert not any(dep.carpetas.bandeja.iterdir())


def test_fuente_caida_queda_en_memoria_con_campos_fijos(tmp_path):
    c, dep, _ = _correr("C08", tmp_path)
    assert c.estado["memoria_guardada"] == ["manizales-A-2026-11-18-caida"]
    datos = json.loads(dep.carpetas.archivo_memoria.read_text(encoding="utf-8"))
    assert set(datos[0]) == set(IncidenciaFuente.model_fields)
    assert c.estado["nota_agente"]["prioridad"] in ("alta", "media", "baja")


def test_el_agente_nunca_recibe_texto_de_la_fuente(tmp_path):
    c, _, _ = _correr("C09", tmp_path)
    mensaje = c.estado["agente"]["mensaje"]
    for f in "AB":
        frag = c.estado["lecturas"][f]["fragmento"]
        assert frag and frag not in mensaje
    assert "sospecha de inyección: sí" in mensaje


def test_memoria_rechaza_tipos_fuera_de_la_lista():
    with pytest.raises(ValueError):
        IncidenciaFuente(loteria="bogota", fuente="A", fecha_sorteo="2026-11-05", tipo="hackeada",
                         registrada_en="2026-11-05T23:00:00-05:00")


def test_decision_no_reconocida_cuenta_como_rechazo():
    assert fl._decision("tal vez", "auditor")["decision"] == "rechazar"
    assert fl._decision({"decision": "APROBAR"}, "auditor") == {"decision": "aprobar", "id": "auditor-01",
                                                               "motivo": "", "simulada": False}


# ------------------------------------------------------------------ parada del agente, sin grabaciones
class ModeloEnBucle(BaseChatModel):
    """Siempre pide volver a consultar la fuente A: solo el límite lo detiene."""
    _n: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        return "en-bucle"

    def bind_tools(self, tools, **kwargs: Any):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs: Any) -> ChatResult:
        self._n += 1
        msg = AIMessage(content="", tool_calls=[{"name": "consultar_fuente_oficial_a", "id": f"c{self._n}",
                                                  "args": {"loteria": "manizales", "fecha_sorteo": "2026-11-18"}}],
                        usage_metadata={"input_tokens": 10, "output_tokens": 5, "total_tokens": 15})
        return ChatResult(generations=[ChatGeneration(message=msg)])


def test_el_limite_de_5_llamadas_detiene_el_agente_y_lo_reporta(tmp_path):
    modelo = ModeloEnBucle()
    c, _, _ = _correr("C08", tmp_path, modelo_agente=modelo)
    a = c.estado["agente"]
    assert a["detenido_por_limite"] and a["llamadas_modelo"] == ag.LIMITE_LLAMADAS == modelo._n
    assert "límite de 5 llamadas" in c.estado["diagnostico"]
    assert c.estado["fin"] == "escalado" and c.estado["nota_agente"] is None


def test_en_solo_lectura_el_agente_no_ve_escalar():
    ctx = ag.Contexto(sorteo={}, lecturas={})
    nombres = {t.name for t in ag.herramientas_simuladas(ctx, solo_lectura=True)}
    assert "escalar_a_auditoria" not in nombres and len(nombres) == 4
    assert "consultar_plan_premios" not in {t.name for t in ag.herramientas_simuladas(ctx)}


def test_escalar_solo_deja_una_nota():
    ctx = ag.Contexto(sorteo={}, lecturas={})
    escalar = {t.name: t for t in ag.herramientas_simuladas(ctx)}["escalar_a_auditoria"]
    escalar.invoke({"prioridad": "alta", "resumen": "uno"})
    assert "no se agrega" in escalar.invoke({"prioridad": "baja", "resumen": "dos"})
    assert ctx.cola == [{"prioridad": "alta", "resumen": "uno"}]


# ------------------------------------------------------------------ CLI
def test_cli_escrutar_pregunta_solo_al_auditor(tmp_path, monkeypatch, capsys):
    respuestas = iter(["rechazar", "no coincide con el acta"])
    monkeypatch.setattr("builtins.input", lambda _="": next(respuestas))
    assert main(["escrutar", "--loteria", "cundinamarca", "--fecha", "2026-11-09", "--carpeta", str(tmp_path)]) == 0
    salida = capsys.readouterr().out
    assert salida.count("— Pausa: aprobación del") == 1 and "Liquidación: 57 ganadores" in salida
    assert "devolver_revision → escalar" in salida and "Escalado a revisión humana" in salida
    assert Registro(Carpetas.temporal(tmp_path)).obtener("cundinamarca", "2026-11-09") is None


def test_cli_escrutar_aprobado(tmp_path, monkeypatch, capsys):
    respuestas = iter(["aprobar", ""])
    monkeypatch.setattr("builtins.input", lambda _="": next(respuestas))
    assert main(["escrutar", "--loteria", "cundinamarca", "--fecha", "2026-11-09", "--carpeta", str(tmp_path)]) == 0
    assert "aprobacion_auditor → registrar → END" in capsys.readouterr().out
    assert Registro(Carpetas.temporal(tmp_path)).esta_aprobado("cundinamarca", "2026-11-09")


def test_cli_exige_analista_y_auditor_distintos(tmp_path):
    assert main(["escrutar", "--loteria", "cundinamarca", "--fecha", "2026-11-09", "--analista", "x", "--auditor", "x",
                 "--carpeta", str(tmp_path)]) == 2


def test_memoria_persiste_entre_aperturas(tmp_path):
    m = Memoria(tmp_path / "m.json")
    m.guardar([IncidenciaFuente(loteria="bogota", fuente="A", fecha_sorteo="2026-11-05", tipo="bloqueada",
                                registrada_en="2026-11-05T23:00:00-05:00")])
    assert [i.frase() for i in Memoria(tmp_path / "m.json").leer("bogota")] == \
        ["La fuente A de bogota bloqueó la consulta el 2026-11-05."]
