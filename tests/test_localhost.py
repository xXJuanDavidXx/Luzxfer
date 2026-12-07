"""Interceptar un laboratorio local.

Los navegadores no mandan localhost por el proxy salvo que se lo pidas
(comprobado con Firefox y Brave reales el 2026-12-06). Eso no lo puede
arreglar el proxy; lo que si puede es decirlo y no empeorarlo.
"""
from __future__ import annotations

import http.client

import pytest

from luzxfer.core.engine import Builtin, puerto_libre
from luzxfer.core.tools.alcance import Alcance
from luzxfer.tui.app import LuzxferApp


@pytest.mark.parametrize("regla", ["+localhost:3000", "+127.0.0.1:3000"])
@pytest.mark.parametrize("host", ["localhost", "127.0.0.1", "[::1]"])
def test_las_formas_de_decir_esta_maquina_son_la_misma(regla, host):
    a = Alcance.desde_texto(regla)
    assert a.dentro(f"http://{host}:3000/x") and a.dentro_host(f"{host}:3000")
    assert not a.dentro(f"http://{host}:9999/x"), "otro puerto es otro servicio"
    assert a.toca_loopback


def test_excluir_esta_maquina_tambien_vale_para_todas_sus_formas():
    assert not Alcance.desde_texto("+*\n-localhost").dentro("http://127.0.0.1/")


def test_un_dominio_parecido_no_es_esta_maquina():
    a = Alcance.desde_texto("+localhost")
    assert not a.dentro("http://localhost.evil.com/")
    assert not Alcance.desde_texto("+objetivo.com").toca_loopback


@pytest.fixture
def proxy():
    puerto = next(p for p in range(18080, 18200) if puerto_libre("127.0.0.1", p))
    flujos = []
    e = Builtin(flujos.append, host="127.0.0.1", port=puerto)
    e.start()
    yield puerto, flujos
    e.stop()


@pytest.mark.parametrize("como", ["proxy", "directo"])
def test_pedirle_al_proxy_su_propio_puerto_no_hace_un_bucle(proxy, como):
    puerto, flujos = proxy
    con = http.client.HTTPConnection("127.0.0.1", puerto, timeout=5)
    con.request("GET", f"http://localhost:{puerto}/" if como == "proxy" else "/")
    r = con.getresponse()
    assert r.status == 508
    assert b"-u" in r.read(), "tiene que decir como mirar un lab local"
    assert flujos == []


async def test_un_alcance_local_explica_lo_del_navegador():
    avisos = []
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test():
        app.notify = lambda m, **kw: avisos.append(m)
        app.poner_alcance("+objetivo.com")
        assert avisos == []
        app.poner_alcance("+localhost:3000")
        assert "allow_hijacking_localhost" in avisos[0] and "proxy-bypass-list" in avisos[0]


async def test_en_modo_inverso_no_hace_falta_el_aviso():
    avisos = []
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False,
                     upstream="http://localhost:3000")
    async with app.run_test():
        app.notify = lambda m, **kw: avisos.append(m)
        app.poner_alcance("+localhost:3000")
        assert avisos == []
