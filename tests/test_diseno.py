"""La interfaz, medida: centrada, entera y usable en una terminal de 80x24.

Una ventana que se dibuja no es una ventana que se puede usar. A 80x24 el
editor del alcance no tenia ni una linea visible y ningun test lo notaba.
"""
from __future__ import annotations

import pytest
from textual.widgets import DataTable, Static, TextArea

from luzxfer.core.models import Flow, Request, Response
from luzxfer.tui.app import LuzxferApp
from luzxfer.tui.paleta import P

TAMANOS = [(80, 24), (120, 35), (180, 50)]
# tecla -> (caja, titulo)
VENTANAS = {
    "question_mark": "ayuda", "R": "rep", "i": "int", "a": "alc", "e": "mapa",
    "w": "cob", "d": "cod", "u": "exp", "s": "ses",
}


def _flujo():
    return Flow(request=Request("GET", "http://tienda.lab/api/v1/productos?q=1",
                                headers=[("Host", "tienda.lab")]),
                response=Response(status=200, headers=[("Server", "nginx")],
                                  body=b"hola"))


async def _abrir(app, pilot, tecla):
    app._ingresar(_flujo())
    await pilot.pause()
    app.query_one("#flujos", DataTable).focus()
    await pilot.press(tecla)
    await pilot.pause()
    await pilot.pause()


@pytest.mark.parametrize("tam", TAMANOS, ids=lambda t: f"{t[0]}x{t[1]}")
@pytest.mark.parametrize("tecla", VENTANAS)
async def test_cada_ventana_centrada_y_con_el_titulo_entero(tecla, tam):
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=tam) as pilot:
        await _abrir(app, pilot, tecla)
        pre = VENTANAS[tecla]
        caja = app.screen.query_one(f"#{pre}-caja").region
        assert abs(caja.x - (tam[0] - caja.right)) <= 1, f"descentrada: {caja}"
        assert abs(caja.y - (tam[1] - caja.bottom)) <= 1, f"descentrada: {caja}"
        titulo = app.screen.query_one(f"#{pre}-titulo", Static)
        ancho = titulo.content_size.width
        lineas = titulo.render().plain
        assert titulo.content_size.height * ancho >= len(lineas), \
            f"la ayuda sale cortada: {titulo.content_size} para {len(lineas)}"


async def test_en_80x24_se_puede_trabajar():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(80, 24)) as pilot:
        assert app.query_one("#filtro").size.width >= 30
        await _abrir(app, pilot, "a")
        assert app.screen.query_one("#alc-editor").content_size.height >= 4
        await pilot.press("escape")
        await _abrir(app, pilot, "R")
        assert app.screen.editor_actual().content_size.height >= 5
        assert app.screen.query_one(".rep-scroll").content_size.height >= 5
        await pilot.press("escape")
        await _abrir(app, pilot, "i")
        lado = app.screen.query_one("#int-lado").region
        assert app.screen.query_one("#int-grep").region.bottom <= lado.bottom
        assert app.screen.query_one("#int-payloads").content_size.height >= 1
        assert app.screen.query_one("#int-resultados").size.height >= 5


async def test_en_ancho_el_repeater_va_lado_a_lado():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(140, 40)) as pilot:
        await _abrir(app, pilot, "R")
        ed = app.screen.editor_actual().region
        resp = app.screen.query_one(".rep-scroll").region
        assert ed.y == resp.y and resp.x >= ed.right and abs(ed.width - resp.width) <= 1
        await pilot.resize_terminal(90, 40)
        await pilot.pause()
        assert app.screen.query_one(".rep-scroll").region.y >= \
            app.screen.editor_actual().region.bottom


async def test_los_colores_de_textual_salen_de_la_paleta():
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test():
        assert app.current_theme.primary == P.acento


async def test_el_intruder_se_marca_con_una_tecla_que_la_terminal_manda():
    # ctrl+m ES enter en casi cualquier terminal: ahi solo metia un salto
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(120, 35)) as pilot:
        await _abrir(app, pilot, "i")
        ed = app.screen.query_one("#int-editor", TextArea)
        ed.move_cursor((0, 6))
        await pilot.press("ctrl+t")
        assert "§" in ed.text
        await pilot.click("#int-marcar")
        assert ed.text.count("§") > 1


async def test_sin_trafico_se_explica_como_empezar():
    app = LuzxferApp(arrancar_motor=False, port=8099)
    async with app.run_test(size=(120, 35)) as pilot:
        await pilot.pause()
        texto = app.query_one("#panel-req", Static).render().plain
        assert "127.0.0.1:8099" in texto and "mitm" in texto
