"""Un candidato que se vuelve a ver tiene que notarse, y borrar, preguntar."""
from __future__ import annotations

import sqlite3

from textual.widgets import DataTable, Static

from luzxfer.core.models import Finding, Flow, Request, Response
from luzxfer.core.store import Store
from luzxfer.tui.app import LuzxferApp


def _flujo(ruta="/"):
    return Flow(request=Request("GET", f"http://o.com{ruta}", headers=[("Host", "o.com")]),
                response=Response(status=200, headers=[("Server", "nginx")], body=b""))


def _ver(st, f):
    st.add_flow(f)
    h = Finding("FUGA", "server: nginx", "o.com", flow_ids=[f.id])
    return h, st.add_findings([h])


def test_repetido_cuenta_y_conserva_la_primera_evidencia():
    st = Store()
    a, nuevos = _ver(st, _flujo("/1"))
    assert nuevos == [a]
    b, nuevos = _ver(st, _flujo("/2"))
    assert nuevos == [] and b.id == a.id and b.veces == 2
    assert st.get_finding(a.id).flow_ids == a.flow_ids


def test_si_la_evidencia_se_borro_se_toma_la_nueva():
    st = Store()
    a, _ = _ver(st, _flujo("/1"))
    st._con.execute("DELETE FROM flows")        # como lo dejaban las sesiones de antes
    f = _flujo("/2")
    _ver(st, f)
    assert st.get_finding(a.id).flow_ids == [f.id]


def test_borrar_el_historial_respeta_lo_marcado_y_la_evidencia():
    st = Store()
    flujos = [_flujo(f"/{i}") for i in range(4)]
    for f in flujos:
        st.add_flow(f)
    st.set_mark(flujos[0].id, True)
    st.set_note(flujos[1].id, "aqui esta")
    h = Finding("X", "x", "o.com", flow_ids=[flujos[2].id])
    st.add_finding(h)
    assert st.clear_flows() == 1
    assert [f.id for f in st.list_flows(ascendente=True)] == [f.id for f in flujos[:3]]


def test_una_sesion_antigua_se_abre(tmp_path):
    ruta = str(tmp_path / "v.db")
    con = sqlite3.connect(ruta)
    con.execute("CREATE TABLE findings (id INTEGER PRIMARY KEY AUTOINCREMENT, created REAL"
                " NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL, url TEXT NOT NULL,"
                " flow_ids TEXT NOT NULL DEFAULT '[]', wstg TEXT NOT NULL DEFAULT '[]',"
                " severity TEXT NOT NULL DEFAULT '', cvss_vector TEXT NOT NULL DEFAULT '',"
                " justification TEXT NOT NULL DEFAULT '', confirmed INTEGER NOT NULL"
                " DEFAULT 0, extra TEXT NOT NULL DEFAULT '{}', UNIQUE(kind, detail, url))")
    con.execute("INSERT INTO findings (created, kind, detail, url) VALUES (1,'X','x','o')")
    con.commit()
    con.close()
    assert Store(ruta).list_findings()[0].veces == 1


async def test_la_lista_se_mueve_cuando_el_aviso_se_repite():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(140, 40)) as pilot:
        for i in range(3):
            app._ingresar(_flujo(f"/{i}"))
        await pilot.pause()
        hall = app.query_one("#hallazgos", DataTable)
        assert hall.row_count == 1 and "3" in [str(c) for c in hall.get_row_at(0)]


async def test_borrar_el_historial_no_deja_candidatos_sin_peticion():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(140, 40)) as pilot:
        app._ingresar(_flujo("/prueba"))
        app._ingresar(_flujo("/otra"))
        await pilot.press("c", "enter")
        await pilot.pause()
        assert app.query_one("#flujos", DataTable).row_count == 1
        assert "GET /prueba" in app.query_one("#hall-detalle", Static).render().plain


async def test_una_sesion_que_ya_la_perdio_recupera_la_siguiente():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(140, 40)) as pilot:
        app._ingresar(_flujo("/vieja"))
        app.store._con.execute("DELETE FROM flows")
        app.refrescar_tabla()
        await pilot.pause()
        panel = app.query_one("#hall-detalle", Static)
        assert "ya no esta" in panel.render().plain
        app._ingresar(_flujo("/nueva"))
        await pilot.pause()
        assert "GET /nueva" in panel.render().plain


async def test_c_pregunta_antes_de_borrar():
    app = LuzxferApp(arrancar_motor=False, cargar_plugins=False)
    async with app.run_test(size=(120, 40)) as pilot:
        app.store.add_flow(_flujo())            # sin candidatos
        app.refrescar_tabla()
        await pilot.press("c")
        assert app.store.count_flows() == 1
        await pilot.press("c", "escape")
        assert app.store.count_flows() == 1
        await pilot.press("c", "enter")
        await pilot.pause()
        assert app.store.count_flows() == 0
        assert "borra" in next(d for i, _t, d in app.atajos() if i == "limpiar")
