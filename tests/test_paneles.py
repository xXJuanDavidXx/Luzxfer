"""Repartir la pantalla, buscar en lo que se ve, ordenar e interceptar lo tuyo."""
from __future__ import annotations

import gzip
import threading

import pytest
from textual.widgets import DataTable, Input, TabbedContent

from luzxfer.core.engine.builtin import _componer, _descomponer
from luzxfer.core.models import Flow, Request, Response
from luzxfer.core.tools.intercepta import Interceptor
from luzxfer.tui import resaltado
from luzxfer.tui.app import LuzxferApp
from luzxfer.tui.paleta import P
from luzxfer.tui.widgets import Buscador, Panel


def _flujo(ruta="/", estado=200, cuerpo=b"hola", ms=1, ctype="text/plain"):
    return Flow(request=Request("GET", f"http://o.com{ruta}", headers=[("Host", "o.com")]),
                response=Response(status=estado, headers=[("Content-Type", ctype)],
                                  body=cuerpo), duration_ms=ms)


def _app(**kw):
    return LuzxferApp(arrancar_motor=False, cargar_plugins=False, **kw)


# ---------------------------------------------------------------- reparto
async def test_mas_y_menos_cambian_el_alto_y_se_recuerda(tmp_path):
    ruta = str(tmp_path / "s.db")
    app = _app(db=ruta)
    async with app.run_test(size=(120, 40)) as pilot:
        antes = app.query_one("#detalle").size.height
        await pilot.press("plus", "plus")
        await pilot.pause()
        alto = app.query_one("#detalle").size.height
        assert alto > antes
    otra = _app(db=ruta)
    async with otra.run_test(size=(120, 40)):
        assert otra.query_one("#detalle").size.height == alto


async def test_arrastrar_la_linea_con_el_raton(tmp_path):
    app = _app(db=str(tmp_path / "s.db"))
    async with app.run_test(size=(120, 40)) as pilot:
        y = app.query_one("#div-alto").region.y
        await pilot.mouse_down("#div-alto", offset=(60, 0))
        await pilot.hover(None, offset=(60, y - 8))
        await pilot.mouse_up(None, offset=(60, y - 8))
        await pilot.pause()
        assert abs(app.query_one("#div-alto").region.y - (y - 8)) <= 1
        assert app.store.get_meta("reparto_alto") == str(app.mesa.reparto["alto"])


async def test_el_ancho_de_peticion_y_candidatos_va_por_separado():
    app = _app()
    async with app.run_test(size=(140, 40)) as pilot:
        assert app.query_one("#detalle", TabbedContent).active == "tab-ambos"
        await pilot.press("greater_than_sign")
        app.query_one("#detalle", TabbedContent).active = "tab-hall"
        await pilot.pause()
        app.query_one("#flujos").focus()
        await pilot.press("less_than_sign")
        assert app.mesa.reparto["ancho"] == 55 and app.mesa.reparto["candidatos"] == 55


async def test_z_amplia_detalle_luego_historial_y_vuelve():
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        vistas = []
        for _ in range(3):
            await pilot.press("z")
            vistas.append((app.query_one("#flujos").display,
                           app.query_one("#detalle").display))
        assert vistas == [(False, True), (True, False), (True, True)]


async def test_el_filtro_no_se_encoge_con_avisos():
    app = _app()
    async with app.run_test(size=(100, 35)) as pilot:
        app.interceptor.activa = True
        app.poner_alcance("+o.com")
        app.poner_solo_alcance(True)
        await pilot.pause()
        assert app.query_one("#filtro").size.width >= 60


# --------------------------------------------------------------- busqueda
async def test_buscar_en_una_respuesta_larga_lleva_hasta_alli():
    cuerpo = "\n".join(f"linea {i} " + "x" * 90 for i in range(400)) + "\naguja\nAGUJA"
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        app._ingresar(_flujo(cuerpo=cuerpo.encode()))
        await pilot.pause()
        await pilot.press("f3")
        await pilot.press(*"aguja")
        await pilot.pause()
        bus = app.query_one("#buscador", Buscador)
        assert len(bus._hallados) == 2
        panel = app.query_one("#ambos-resp", Panel)
        scroll = panel.parent
        assert scroll.scroll_y >= scroll.max_scroll_y - scroll.size.height, \
            "la coincidencia tiene que quedar a la vista"
        await pilot.press("enter")
        assert bus._i == 1
        await pilot.press("escape")
        assert not bus.display and app.focused.id == "flujos"
        assert app._filtro == "", "no es el filtro del historial"


async def test_f3_en_el_repeater():
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        f = _flujo(cuerpo=b"uno dos uno")
        app._ingresar(f)
        rid = app.store.add_repeticion("t", "GET / HTTP/1.1\r\n\r\n", False)
        app.store.set_respuesta_repeticion(rid, f.id)
        await pilot.press("r")
        await pilot.pause()
        await pilot.press("f3")
        app.screen.query_one("#rep-buscador Input", Input).value = "uno"
        await pilot.pause()
        assert len(app.screen.query_one("#rep-buscador", Buscador)._hallados) == 2
        await pilot.press("escape")
        assert app.screen.query("#rep-caja"), "esc cierra la busqueda, no el repeater"


# ------------------------------------------------------------------ orden
def _ids(app):
    t = app.query_one("#flujos", DataTable)
    return [int(str(t.get_row_at(i)[0]).lstrip("●")) for i in range(t.row_count)]


async def test_ordenar_por_codigo_tamano_y_tiempo():
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        for f in (_flujo(estado=200, cuerpo=b"x" * 2000, ms=5),
                  _flujo(estado=500, cuerpo=b"x", ms=10),
                  _flujo(estado=302, cuerpo=b"x" * 900, ms=99)):
            app._ingresar(f)
        await pilot.pause()
        vistos = []
        for _ in range(4):
            await pilot.press("O")
            vistos.append(_ids(app))
        assert vistos == [[2, 3, 1], [1, 3, 2], [3, 2, 1], [1, 2, 3]]


async def test_ordenado_lo_nuevo_entra_en_su_sitio_y_no_mueve_tu_seleccion():
    app = _app()
    async with app.run_test(size=(120, 40)) as pilot:
        for e in (200, 404):
            app._ingresar(_flujo(estado=e))
        await pilot.pause()
        await pilot.press("O")
        await pilot.pause()
        elegido = app._flujo_actual.id
        app._ingresar(_flujo(estado=500))
        await pilot.pause(0.8)
        assert _ids(app) == [3, 2, 1]
        assert app._flujo_actual.id == elegido


# ------------------------------------------------------------------ color
@pytest.mark.parametrize("ctype,texto,trozo,color", [
    ("application/json", '{"a": 12}', "12", "acento"),
    ("text/html", "<p>hola</p>", "<p", "info")])
def test_el_cuerpo_sale_coloreado_y_entero(ctype, texto, trozo, color):
    partes = resaltado.colorear(texto, ctype)
    assert "".join(t for t, _e in partes) == texto
    assert any(trozo[-1] in t and e == getattr(P, color) for t, e in partes)


def test_un_cuerpo_enorme_no_se_colorea():
    assert len(resaltado.colorear('{"a":1}' * 20_000, "application/json")) == 1


# ---------------------------------------------------------- interceptacion
def test_solo_se_para_lo_que_interesa():
    i = Interceptor(interesa=lambda u: "objetivo" in u, timeout=5)
    i.activa = True
    assert i.detener("X", "https://telemetria.mozilla.org/") == "X"
    h = threading.Thread(target=i.detener, args=("X", "http://objetivo.lab/"))
    h.start()
    while not i.pendientes():
        pass
    assert i.pendientes()[0].url == "http://objetivo.lab/"
    i.cerrar()
    h.join(timeout=2)


async def test_con_alcance_la_app_solo_intercepta_tu_objetivo():
    app = _app()
    async with app.run_test():
        app.interceptor.activa = True
        assert app.interceptor.para("http://mozilla.org/")
        app.poner_alcance("+objetivo.lab")
        assert not app.interceptor.para("http://mozilla.org/")
        assert app.interceptor.para("http://objetivo.lab/x")
        app.interceptor.activa = False


GZ = [("Content-Encoding", "gzip"), ("Content-Type", "application/json")]


def test_un_cuerpo_gzip_se_lee_y_se_edita_en_claro():
    original = gzip.compress(b'{"rol":"user"}')
    texto = _componer("POST", "/", "HTTP/1.1", GZ, original)
    assert '{"rol":"user"}' in texto
    assert _descomponer(texto, "POST", "/", GZ, original)[3] == original
    _m, _r, cab, cue = _descomponer(texto.replace("user", "admin"), "POST", "/",
                                    GZ, original)
    assert gzip.decompress(cue) == b'{"rol":"admin"}'
    assert dict(cab)["Content-Length"] == str(len(cue))
    # quien borra la cabecera lo quiere mandar en claro
    sin = texto.replace("user", "admin").replace("Content-Encoding: gzip\r\n", "")
    assert _descomponer(sin, "POST", "/", GZ, original)[3] == b'{"rol":"admin"}'


def test_un_binario_se_anuncia_en_vez_de_volcarse():
    png = b"\x89PNG\r\n\x1a\n\x00\xff\xfe"
    cab = [("Content-Type", "image/png")]
    texto = _componer("POST", "/", "HTTP/1.1", cab, png)
    assert f"binario de {len(png)} bytes" in texto and "�" not in texto
    assert _descomponer(texto, "POST", "/", cab, png)[3] == png


def test_mitm_no_comprime_dos_veces_al_editar_una_cabecera():
    pytest.importorskip("mitmproxy")
    from mitmproxy.http import Request as Pet

    from luzxfer.core.engine import mitm
    original = gzip.compress(b'{"a":1}')
    pet = Pet.make("POST", "http://o.com/", b"", {"Content-Encoding": "gzip"})
    pet.raw_content = original
    mitm._editar(pet, mitm._a_crudo(pet).replace("HTTP/1.1\r\n", "HTTP/1.1\r\nX-P: 1\r\n"))
    assert pet.raw_content == original and pet.headers["X-P"] == "1"
    assert pet.headers.get_all("content-length") == [str(len(original))]
