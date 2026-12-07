"""Lo que el barrido no pudo probar tiene que verse.

Un punto que no se probo y un punto limpio daban la misma salida: ninguna.
Es el falso negativo mas caro, porque nadie vuelve a mirar lo que cree
probado.
"""
from __future__ import annotations

import json
import socket
from types import SimpleNamespace

import pytest

from luzxfer.core.models import Flow, Request, Response
from luzxfer.core.tools import dast, dast_puntos, exportar
from luzxfer.core.tools.alcance import Alcance
from luzxfer.core.tools.dast_puntos import con_payload, puntos


@pytest.fixture
def puerto_cerrado():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))        # reservado y sin listen: rechaza
        yield s.getsockname()[1]


def _escaneo(puerto, **kw):
    return dast.Escaneo(
        f"GET /?q=1 HTTP/1.1\r\nHost: 127.0.0.1:{puerto}\r\n\r\n",
        Alcance.desde_texto("+127.0.0.1"), por_segundo=0, timeout=2.0, **kw)


def _prueba(nombre, evalua, **kw):
    return dast.Prueba(nombre=nombre, titulo=nombre, payloads=["x"],
                       wstg=["WSTG-INPV-01"], evalua=evalua, **kw)


def _cuerpo(peticion):
    sep = b"\r\n\r\n" if isinstance(peticion, bytes) else "\r\n\r\n"
    return peticion.split(sep, 1)[1]


def _post(tipo, cuerpo: bytes) -> bytes:
    return (f"POST / HTTP/1.1\r\nHost: a\r\nContent-Type: {tipo}\r\n\r\n"
            .encode() + cuerpo)


# ------------------------------------------------------------- el barrido
def test_un_objetivo_caido_no_pasa_por_limpio(puerto_cerrado):
    e = _escaneo(puerto_cerrado)
    assert e.correr(lambda h: None) == []
    assert e.sin_respuesta == e.enviadas > 0
    assert any("sin respuesta" in i and "Refused" in i for i in e.incidencias)


def test_una_estrategia_que_revienta_queda_anotada(eco, monkeypatch):
    monkeypatch.setattr(dast, "ESTRATEGIAS", {})

    def rompe(cuerpo, estado, cab):
        raise KeyError("ups")

    e = _escaneo(eco[1], pruebas_extra=[_prueba("rota", rompe)])
    e.correr(lambda h: None)
    assert [(f.prueba, f.punto, f.donde) for f in e.fallidas] == [("rota", "q", "query")]
    assert any("rota" in i and "KeyError" in i for i in e.incidencias)


def test_omitidas_y_rechazadas_son_incidencias(eco):
    e = _escaneo(eco[1], pruebas_extra=[
        _prueba("con_canal", lambda *a: None, requiere=frozenset({"oob"})),
        SimpleNamespace(nombre="sin_contrato")])
    texto = "\n".join(e.incidencias)
    assert "con_canal" in texto and "sin_contrato" in texto


def test_un_barrido_sano_no_tiene_incidencias(eco):
    e = _escaneo(eco[1])
    e.correr(lambda h: None)
    assert e.incidencias == []


def test_abortar_no_tira_lo_ya_encontrado(eco, monkeypatch):
    monkeypatch.setattr(dast, "ESTRATEGIAS", {})

    def encuentra(cuerpo, estado, cab):
        e.abortar()                     # justo mientras se evalua
        return "visto"

    e = _escaneo(eco[1], pruebas_extra=[_prueba("a", encuentra)])
    assert len(e.correr(lambda h: None)) == 1
    assert e.abortado


def test_si_el_consumidor_revienta_no_sigue_saliendo_trafico(eco):
    e = dast.Escaneo(
        f"GET /refleja?q=hola HTTP/1.1\r\nHost: 127.0.0.1:{eco[1]}\r\n\r\n",
        Alcance.desde_texto("+127.0.0.1"), por_segundo=100, concurrencia=1)

    def revienta(h):
        raise RuntimeError("la interfaz ya no esta")

    with pytest.raises(RuntimeError):
        e.correr(revienta)
    assert e.abortado and e.enviadas < e.total


@pytest.mark.parametrize("falla", ["1=1", "1=2"])
def test_un_timeout_no_es_una_diferencia_booleana(falla):
    def enviar(payload):
        r = None if falla in payload else Response(status=200, body=b"x" * 100)
        return Flow(request=Request("GET", "http://a/"), response=r)

    ctx = dast.Contexto("", SimpleNamespace(valor="1"), enviar)
    assert dast.EstrategiaBooleana().probar(ctx) is None


# --------------------------------------------------------- lo que se manda
def test_fuzzear_un_campo_no_altera_los_bytes_de_otro():
    c = _post("application/x-www-form-urlencoded", b"u=admin&c=%FF\xfe&d=\xc3\xb1")
    assert _cuerpo(con_payload(c, puntos(c)[0], "ñ")) == b"u=%C3%B1&c=%FF%FE&d=%C3%B1"


@pytest.mark.parametrize("tipo", [str, bytes])
def test_una_query_utf8_cruda_no_se_codifica_dos_veces(tipo):
    c = "GET /?a=1&b=日 HTTP/1.1\r\nHost: a\r\n\r\n"
    c = c if tipo is str else c.encode()
    salida = con_payload(c, puntos(c)[0], "X")
    salida = salida if tipo is str else salida.decode()
    assert salida.startswith("GET /?a=X&b=%E6%97%A5 HTTP/1.1")


@pytest.mark.parametrize("cuerpo", [b'{"id": 5}', b'[1, {"a": "x"}]'])
def test_el_valor_original_manda_la_peticion_original(cuerpo):
    # {"id":5} salia como {"id":"5"}: la linea base ya era otra peticion
    c = _post("application/json", cuerpo)
    for p in puntos(c):
        assert con_payload(c, p, p.valor) == c


def test_un_json_que_es_solo_un_valor_tambien_se_inyecta():
    c = _post("application/json", b'"hola"')
    assert json.loads(_cuerpo(con_payload(c, puntos(c)[0], "X"))) == "X"


def test_si_el_payload_no_se_puede_colocar_se_dice():
    c = _post("multipart/form-data; boundary=X",
              b'--X\r\nContent-Disposition: form-data; name="a"\r\n\r\n1\r\n--X--\r\n')
    punto = next(p for p in puntos(c) if p.donde == "multipart")
    punto.indice = 99
    with pytest.raises(dast_puntos.PayloadSinSitio):
        con_payload(c, punto, "X")


# ------------------------------------------------------------- la interfaz
async def test_el_final_del_barrido_dice_lo_que_no_se_probo(puerto_cerrado):
    from textual.widgets import Static

    from luzxfer.tui.app import LuzxferApp
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test(size=(200, 40)) as pilot:
        e = _escaneo(puerto_cerrado)
        e.correr(lambda h: None)
        app._escaneo = e
        avisos = []
        app.notify = lambda msg, **kw: avisos.append((msg, kw))
        app._fin_barrido(e)
        await pilot.pause()
        assert "sin respuesta" in avisos[0][0]
        assert avisos[0][1]["severity"] == "warning"
        # el aviso se va; la barra se queda
        assert "BARRIDO INCOMPLETO" in app.query_one("#estado", Static).render().plain


async def test_salir_aborta_el_barrido(puerto_cerrado):
    from luzxfer.tui.app import LuzxferApp
    app = LuzxferApp(arrancar_motor=False)
    async with app.run_test():
        app._escaneo = e = _escaneo(puerto_cerrado)
    assert e.abortado


def test_exportar_un_cuerpo_binario_avisa_de_la_codificacion():
    def flujo(cuerpo):
        return Flow(request=Request("POST", "http://a/", body=cuerpo))
    assert "latin-1" in exportar.avisos_crudo(flujo(b"\x89PNG\xff"))[0]
    assert exportar.avisos_crudo(flujo("ñ".encode())) == []
