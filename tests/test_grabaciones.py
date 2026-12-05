"""Las grabaciones se reproducen sin clave y sin costo (modo grabado)."""
from escrutinio.evaluacion import humo


def test_humo_reproduce_y_el_esquema_pasa_en_los_dos_proveedores(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    df = humo.correr("grabado")
    assert len(df) == 6 and set(df.modelo) == {"gpt-6-luna", "gemini-3.5-flash-lite"}
    assert df.respuesta.all() and df.esquema.all() and df.campos.all() and (df.cortes == 0).all()


def test_corte_reproduce_en_los_dos_proveedores():
    df = humo.corte("grabado")
    assert (df.llamadas == 3).all() and (df.cortes == 3).all() and df.extraccion.isna().all()
    assert set(df.motivo_parada) == {"length", "max_tokens"}
