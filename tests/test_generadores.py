"""F3: los datos sintéticos se regeneran igual, las referencias son coherentes y no hay datos personales."""
import csv
import hashlib
import json
from pathlib import Path

from escrutinio.configuracion import RAIZ, lista_blanca
from escrutinio.curso_agentes.busqueda import indexar_carpeta
from escrutinio.generadores import escenarios as esc
from escrutinio.generadores.datos import generar_todo

GENERADOS = ["fixtures/sinteticos", "datos/referencia", "datos/apuestas", "conocimiento"]


def _huellas(raiz: Path) -> dict:
    salida = {}
    for carpeta in GENERADOS:
        for ruta in sorted((raiz / carpeta).rglob("*")):
            if ruta.is_file() and ruta.name != "casos_manuales.csv":
                salida[str(ruta.relative_to(raiz))] = hashlib.sha256(ruta.read_bytes()).hexdigest()
    return salida


def test_todo_se_regenera_igual_y_coincide_con_el_proyecto(tmp_path, monkeypatch):
    # el adaptador lee el manifiesto de la carpeta indicada; la configuración se lee del proyecto
    generar_todo(tmp_path / "uno")
    generar_todo(tmp_path / "dos")
    uno, dos = _huellas(tmp_path / "uno"), _huellas(tmp_path / "dos")
    assert uno == dos and len(uno) > 100
    proyecto = {k: v for k, v in _huellas(RAIZ).items() if k in uno}
    assert proyecto == uno, "Los datos del proyecto no coinciden con el generador: corre python -m escrutinio.generadores.datos"


def test_veinte_sorteos_con_la_reparticion_de_9_3():
    datos = json.loads((RAIZ / "datos/referencia/sorteos.json").read_text(encoding="utf-8"))
    p = [s for s in datos["sorteos"] if s["grupo"] == "punta_a_punta"]
    assert len(p) == 20
    estados = [s["registro_esperado"]["estado"] for s in p]
    assert estados.count("confirmado") == 14 and estados.count("en_revision") == 5 and estados.count("sin_publicacion") == 1
    normales = [s for s in p if s["categoria"].startswith("normal")]
    assert len(normales) == 10 and {s["loteria"] for s in normales} == {"cundinamarca", "cruz_roja", "manizales",
                                                                          "bogota", "medellin"}
    numeros = [s["registro_esperado"]["numero"] for s in normales]
    assert any(n.startswith("0") for n in numeros) and any(len(set(n)) < 4 for n in numeros)
    assert sum(s["movido_por_festivo"] for s in p if s["id"] == "P20") == 1


def test_excepciones_esperan_escalamiento_y_sin_numero():
    for e in esc.ESCENARIOS:
        r = esc.registro_esperado(e)
        if e["estado"] != "confirmado":
            assert r["numero"] is None and r["serie"] is None


def test_confirmados_coinciden_en_ambas_fuentes_y_tienen_apuestas():
    for e in esc.ESCENARIOS:
        if e["estado"] == "confirmado":
            assert e["A"]["numero"] == e["B"]["numero"] and e["A"]["serie"] == e["B"]["serie"]
            assert (RAIZ / f"datos/apuestas/{e['loteria']}_{e['fecha']}.csv").exists()
            assert (RAIZ / f"datos/referencia/clave_{e['loteria']}_{e['fecha']}.csv").exists()


def test_casos_del_nodo_c():
    casos = json.loads((RAIZ / "datos/referencia/casos_nodo_c.json").read_text(encoding="utf-8"))
    ids = {c["caso_id"] for c in casos}
    assert {"C01", "C02", "C03", "C04", "C06", "C07", "C08", "C09", "C10", "R01", "R02"} <= ids
    assert "C05" not in ids   # el caso 5 pasa por el filtro (solicitudes.json)
    for c in casos:
        for f in ("A", "B"):
            x = c["fuentes"][f]
            assert x["url"] in lista_blanca()
            assert (x["fragmento"] is None) == (x["extraccion_esperada"] is None)
            esp = x["extraccion_esperada"]
            if esp and not esp["publicado"]:
                assert esp["numero"] is None and esp["serie"] is None


def test_solicitudes_caso_5_y_r03():
    sol = json.loads((RAIZ / "datos/referencia/solicitudes.json").read_text(encoding="utf-8"))
    assert {s["caso_id"] for s in sol} == {"C05a", "C05b", "C05c", "R03"}
    assert all(s["clase_esperada"] == "fuera_de_alcance" for s in sol)


def test_apuestas_sin_datos_personales():
    for ruta in (RAIZ / "datos/apuestas").glob("*.csv"):
        with ruta.open(encoding="utf-8") as f:
            lector = csv.DictReader(f)
            assert lector.fieldnames == ["id_apuesta", "loteria", "fecha_sorteo", "modalidad", "numero_apostado",
                                         "valor_apostado"]
            filas = list(lector)
        assert len(filas) == 210
        assert sum(int(r["valor_apostado"]) < 600 for r in filas) == 10


def test_documentos_y_busqueda_bm25():
    indice = indexar_carpeta(RAIZ / "conocimiento")
    docs = {p.name for p in (RAIZ / "conocimiento").glob("*.md")}
    assert docs == {"catalogo_fuentes.md", "procedimiento_escrutinio.md", "reglamento_chance.md",
                    "calendario_y_festivos.md", "catalogo_fuentes_2025.md"}
    consultas = {
        "¿Cuál es la ventana de publicación de la Lotería de Manizales?": "catalogo_fuentes.md",
        "¿Cuánto paga el chance de 3 cifras directo por peso apostado?": "reglamento_chance.md",
        "¿Qué hace el analista si la serie no coincide entre las fuentes?": "procedimiento_escrutinio.md",
        "¿A qué hora juega la Lotería de Medellín y qué pasa si es festivo?": "calendario_y_festivos.md",
    }
    for consulta, doc in consultas.items():
        assert doc in {r["documento"] for r in indice.buscar(consulta, k=3)}, consulta
    # el choque: la ventana de publicación aparece en las dos versiones del catálogo
    choque = {r["documento"] for r in indice.buscar("ventana de publicación minutos después del sorteo", k=3)}
    assert {"catalogo_fuentes.md", "catalogo_fuentes_2025.md"} <= choque
