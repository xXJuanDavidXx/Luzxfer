"""Candidatos: que se lean enteros, que no crezcan sin fin y que sean del objetivo."""
from __future__ import annotations

import pytest
from textual.widgets import DataTable, Input, Static

from luzxfer.core.models import Finding, Flow, Request, Response
from luzxfer.core.store import Store
from luzxfer.core.tools import dast, detector
from luzxfer.core.tools.alcance import Alcance
from luzxfer.tui.app import LuzxferApp

LARGA = "http://objetivo.com/una/ruta/bastante/larga/que/no/cabia/en/la/columna"


def _flujo(url, cabeceras=(), cuerpo=b"", estado=200):
    return Flow(request=Request("GET", url, headers=[("Host", url.split("/")[2])]),
                response=Response(status=estado, headers=list(cabeceras), body=cuerpo))


def _claves(*flujos):
    return {(h.kind, h.detail, h.url) for f in flujos for h in detector.analizar(f)}


# ------------------------------------------------------------- repeticion
def test_la_misma_cookie_en_mil_rutas_es_un_candidato():
    cab = [("Set-Cookie", "sid=1")]
    assert len(_claves(*[_flujo(f"http://o.com/p{i}", cab) for i in "abc"])) == 1


@pytest.mark.parametrize("a,b", [
    ("41", "42"), ("3f2504e0-4f89-11d3-9a0c-0305e82c3301",
                   "3f2504e0-4f89-11d3-9a0c-0305e82c3302"),
    ("5d41402abc4b2a76b9719d91", "7d793037a0760186574b0282")])
def test_un_id_en_la_ruta_no_crea_otro_candidato(a, b):
    c = _claves(*[_flujo(f"http://o.com/users/{x}/ver?q=hola", cuerpo=b"hola")
                  for x in (a, b)])
    assert c == {("REFLEJO", "el parametro 'q' se refleja sin modificar",
                  "http://o.com/users/{id}/ver")}


def test_rutas_distintas_siguen_siendo_candidatos_distintos():
    assert len(_claves(_flujo("http://o.com/a?q=hola", cuerpo=b"hola"),
                       _flujo("http://o.com/v2?q=hola", cuerpo=b"hola"))) == 2


def test_repetir_un_barrido_no_repite_el_candidato(eco, monkeypatch):
    n = iter(range(10))
    monkeypatch.setattr(dast, "ESTRATEGIAS", {})
    prueba = dast.Prueba("x", "titulo", ["p"], ["WSTG-INPV-01"],
                         lambda *a: f"cambia {next(n)} bytes")
    st = Store()
    for _ in range(2):
        e = dast.Escaneo(f"GET /?q=1 HTTP/1.1\r\nHost: 127.0.0.1:{eco[1]}\r\n\r\n",
                         Alcance.desde_texto("+127.0.0.1"), por_segundo=0,
                         pruebas_extra=[prueba])
        for h in e.correr(lambda h: None):
            st.add_finding(h)
            assert e.evidencias[id(h)].response is not None
    assert st.count_findings() == 1
    assert st.list_findings()[0].extra["motivo"] == "cambia 0 bytes"


# ---------------------------------------------------------------- alcance
@pytest.mark.parametrize("regla,dentro", [
    ("+o.com", True), ("+o.com/api/", True), ("+o.com:8080", False),
    ("+otro.com", False), ("+o.com\n-o.com", False), ("+o.com\n-o.com/x/", True)])
def test_un_aviso_de_host_entra_si_el_host_entra(regla, dentro):
    assert Alcance.desde_texto(regla).dentro_host("o.com") is dentro


async def _con(app, pilot, *flujos):
    for f in flujos:
        app._ingresar(f)
    await pilot.pause()


FUGA = [("Server", "nginx")]


async def test_el_filtro_de_alcance_tambien_filtra_candidatos(tmp_path):
    ruta = str(tmp_path / "s.db")
    app = LuzxferApp(db=ruta, arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        await _con(app, pilot, _flujo("http://objetivo.com/", FUGA),
                   _flujo("http://mozilla.org/", FUGA))
        hall = app.query_one("#hallazgos", DataTable)
        assert hall.row_count == 2
        app.poner_alcance("+objetivo.com")
        app.poner_solo_alcance(True)
        assert hall.row_count == 1
        assert "1 de 2 candidatos" in app.query_one("#estado", Static).render().plain
        # el informe del cliente tampoco puede llevar lo de otros
        assert [h.url for h in app.hallazgos_del_alcance()] == ["objetivo.com"]

    otra = LuzxferApp(db=ruta, arrancar_motor=False)
    async with otra.run_test(size=(160, 40)):
        assert otra.query_one("#flujos", DataTable).row_count == 1, \
            "al reabrir, el filtro guardado tiene que estar aplicado"
        assert otra.query_one("#hallazgos", DataTable).row_count == 1


async def test_o_sin_alcance_lo_pide_y_guardarlo_filtra():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        await _con(app, pilot, _flujo("http://mozilla.org/"),
                   _flujo("http://objetivo.com/"))
        await pilot.press("o")
        await pilot.pause()
        await pilot.press("ctrl+s")             # la sugerencia es el flujo elegido
        await pilot.pause()
        assert app.alcance.texto() == "+objetivo.com" and app.solo_alcance
        assert app.query_one("#flujos", DataTable).row_count == 1
        await pilot.press("o")
        await pilot.pause()
        assert app.query_one("#flujos", DataTable).row_count == 2


# ------------------------------------------------------- donde y peticion
async def test_el_candidato_ensena_la_url_entera_y_su_peticion():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        await _con(app, pilot, _flujo(LARGA + "?q=hola", cuerpo=b"hola"),
                   _flujo("http://otro.com/"))
        hall = app.query_one("#hallazgos", DataTable)
        donde = hall.ordered_columns[3]
        assert donde.get_render_width(hall) >= len(LARGA)
        app.query_one("#detalle").active = "tab-hall"
        hall.focus()
        hall.move_cursor(row=0)
        await pilot.pause()
        texto = app.query_one("#hall-detalle", Static).render().plain
        assert LARGA in texto and "GET /una/ruta" in texto and "q=hola" in texto
        await pilot.press("enter")
        await pilot.pause()
        assert app._flujo_actual.request.url.startswith(LARGA)


async def test_un_candidato_sin_flujo_lo_dice():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        app.store.add_finding(Finding("FUGA", "x", "o.com", flow_ids=[99]))
        app.refrescar_tabla()
        await pilot.pause()
        assert "ya no esta" in app.query_one("#hall-detalle", Static).render().plain


async def test_la_prueba_de_un_barrido_queda_en_el_historial():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        h = Finding("DAST", "x en 'q'", "http://o.com/")
        app._hallazgo_dast(h, _flujo("http://o.com/?q=payload"))
        await pilot.pause()
        fid, = app.store.get_finding(h.id).flow_ids
        assert app.store.get_flow(fid).source == "dast"
        assert "q=payload" in app.query_one("#hall-detalle", Static).render().plain


# --------------------------------------------------------------- repeater
async def _enviar(app, pilot, eco, marca):
    await pilot.press("R")
    await pilot.pause()
    app.screen.editor_actual().text = (
        f"GET /eco?q={marca} HTTP/1.1\r\nHost: {eco[0]}:{eco[1]}\r\n\r\n")
    await pilot.press("ctrl+s")


async def _hasta(pilot, cond):
    for _ in range(60):
        if cond():
            return
        await pilot.pause(0.05)
    raise AssertionError("no llego")


async def test_la_respuesta_sigue_al_volver_al_repeater(eco, tmp_path):
    ruta = str(tmp_path / "s.db")
    app = LuzxferApp(db=ruta, arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        await _con(app, pilot, _flujo("http://o.com/"))
        await _enviar(app, pilot, eco, "vuelve")
        await _hasta(pilot, lambda: "200" in app.screen.salida_actual().render().plain)
        await pilot.press("escape")
        await pilot.pause()
        await pilot.press("r")
        await pilot.pause()
        assert "200" in app.screen.salida_actual().render().plain
    otra = LuzxferApp(db=ruta, arrancar_motor=False)
    async with otra.run_test(size=(160, 40)) as pilot:
        await pilot.press("r")
        await pilot.pause()
        assert "200" in otra.screen.salida_actual().render().plain


async def test_salir_antes_de_que_responda_no_pierde_la_respuesta(eco):
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(160, 40)) as pilot:
        await _con(app, pilot, _flujo("http://o.com/"))
        await _enviar(app, pilot, eco, "tarde")
        await pilot.press("escape")
        await _hasta(pilot, lambda: app.store.list_repeticiones()[0]["flujo_id"])
        await pilot.press("r")
        await pilot.pause()
        assert "200" in app.screen.salida_actual().render().plain


async def test_renombrar_y_cerrar_pestanas_con_boton():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(100, 40)) as pilot:
        await _con(app, pilot, _flujo("http://o.com/"))
        await pilot.press("R")
        await pilot.pause()
        await pilot.click("#rep-renombrar")
        await pilot.pause()
        app.screen.query_one(Input).value = "login admin"
        await pilot.press("enter")
        await pilot.pause()
        rid = app.store.list_repeticiones()[0]["id"]
        assert app.store.list_repeticiones()[0]["titulo"] == "login admin"
        assert "login admin" in str(
            app.screen.query_one("#rep-tabs").get_tab(f"rep-{rid}").label)
        await pilot.click("#rep-cerrar-pestana")
        await pilot.pause()
        assert app.store.list_repeticiones() == []


async def test_salir_guarda_lo_editado_en_todas_las_pestanas():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(120, 40)) as pilot:
        for _ in range(2):
            app.store.add_repeticion("t", "GET / HTTP/1.1\r\n\r\n", False)
        await pilot.press("r")
        await pilot.pause()
        for i, ed in enumerate(app.screen.editores()):
            ed.text = f"GET /editada{i} HTTP/1.1\r\n\r\n"
        await pilot.press("escape")
        await pilot.pause()
        assert ["editada" in r["crudo"] for r in app.store.list_repeticiones()] == [True] * 2
