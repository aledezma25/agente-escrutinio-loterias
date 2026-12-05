"""Hito H1: nada de lo que entra al modelo cambió desde el congelamiento."""
from escrutinio.congelado import diferencias


def test_nada_cambio_desde_el_congelamiento():
    d = diferencias()
    assert not d, (f"Cambiaron {d}: sus grabaciones ya no sirven. Vuelve a grabar y congela otra vez con "
                   "`python -m escrutinio.congelado --fijar`.")
