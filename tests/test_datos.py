"""Lo guardado: privado, y el alcance antes que el limite."""
from __future__ import annotations

import os
import stat

import pytest

from luzxfer.core import sesiones
from luzxfer.core.models import Flow, Request
from luzxfer.core.store import Store


def _modo(p):
    return stat.S_IMODE(p.stat().st_mode)


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_las_sesiones_no_las_lee_otro_usuario(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    vieja = tmp_path / "luzxfer" / "sesiones"
    vieja.mkdir(parents=True, mode=0o755)
    (vieja / "lab.db").touch(mode=0o644)            # como las dejaba la 0.17
    _n, ruta = sesiones.abrir("lab")
    st = Store(ruta)
    st.add_flow(Flow(request=Request("GET", "http://o.com/")))
    assert _modo(tmp_path / "luzxfer") == _modo(vieja) == 0o700
    for p in vieja.glob("lab.db*"):
        assert _modo(p) & 0o077 == 0, p


@pytest.mark.skipif(os.name != "posix", reason="permisos POSIX")
def test_una_base_en_otra_carpeta_tambien_es_privada(tmp_path):
    antes = _modo(tmp_path)
    Store(tmp_path / "x.db")
    assert _modo(tmp_path / "x.db") == 0o600 and _modo(tmp_path) == antes


def test_el_alcance_se_aplica_antes_que_el_limite():
    st = Store()
    for i in range(40):
        host = "lab" if i < 10 else "ruido"         # lo tuyo, al principio
        st.add_flow(Flow(request=Request("GET", f"http://{host}.com/{i}")))

    def lab(url):
        return "lab.com" in url
    assert len(st.list_flows(limite=10, interesa=lab)) == 10
    assert len(st.buscar("com", limite=10, interesa=lab)) == 10
    assert len(st.list_flows(limite=10, texto="/3", interesa=lab)) == 1
    assert len(st.list_flows(limite=50)) == 40
