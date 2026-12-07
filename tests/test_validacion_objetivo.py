"""La app de fixture contra la que se mide el barrido.

Aqui se prueba la app, no el barrido: que cada ruta del oraculo existe,
responde, y que las `vuln` dejan la huella que el detector busca mientras
las `safe` no. Que el barrido de verdad las distinga lo mide la validacion,
no estos tests.
"""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.parse
import urllib.request

import pytest

from luzxfer.core.tools import dast
from luzxfer.core.tools.dast_estrategias import pares_booleanos
from validacion.objetivo import app

CLASES = ("reflejo", "sqli_error", "redireccion", "traversal", "sqli_boolean")


class _SinRedireccion(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


_ABRIDOR = urllib.request.build_opener(_SinRedireccion)


def _pedir(url: str):
    """(estado, cabeceras en minuscula, cuerpo) sin seguir redirecciones."""
    try:
        with _ABRIDOR.open(url, timeout=5) as r:
            return r.status, {k.lower(): v for k, v in r.headers.items()}, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, {k.lower(): v for k, v in e.headers.items()}, e.read().decode()


@pytest.fixture
def objetivo():
    url, parar = app.arrancar()
    try:
        yield url
    finally:
        parar()


def _con(url: str, ruta: str, valor: str) -> str:
    param = app.ORACULO[ruta]["param"]
    return f"{url}{ruta}?{param}={urllib.parse.quote(valor, safe='')}"


def test_la_app_responde_vuln_y_safe_por_clase(objetivo):
    for clase in CLASES:
        for variante, esperado in (("vuln", "tp"), ("safe", "fp")):
            ruta = f"/{clase}/{variante}"
            assert app.ORACULO[ruta] == {**app.ORACULO[ruta], "clase": clase,
                                         "esperado": esperado}
            estado, _, _ = _pedir(_con(objetivo, ruta, app.ORACULO[ruta]["valor"]))
            assert estado in (200, 302), ruta
    assert app.ORACULO["/lento/safe"]["esperado"] == "fp"
    assert _pedir(objetivo + "/lento/safe")[0] == 200


def test_el_oraculo_es_json_valido_y_cada_ruta_tiene_su_forma():
    en_disco = json.loads(app.RUTA_ORACULO.read_text(encoding="utf-8"))
    assert en_disco == app.ORACULO
    for ruta, fila in en_disco.items():
        assert fila["esperado"] == ("tp" if ruta.endswith("/vuln") else "fp"), ruta
        assert fila["clase"] == ruta.split("/")[1], ruta


def test_el_endpoint_sqli_vuln_es_inyectable(objetivo):
    _, _, sano = _pedir(_con(objetivo, "/sqli_error/vuln", "1"))
    assert dast._eval_sqli(sano, 200, {}) is None
    estado, _, roto = _pedir(_con(objetivo, "/sqli_error/vuln", "1'"))
    assert estado == 500
    assert dast._eval_sqli(roto, estado, {}) is not None
    for sonda in ("'", '"', "')"):
        _, _, c = _pedir(_con(objetivo, "/sqli_error/vuln", sonda))
        assert dast._eval_sqli(c, 500, {}) is not None


def test_el_endpoint_sqli_safe_no_filtra_error(objetivo):
    for sonda in ("1", "'", '"', "')", "' OR 1=1-- "):
        estado, _, c = _pedir(_con(objetivo, "/sqli_error/safe", sonda))
        assert estado == 200
        assert dast._eval_sqli(c, estado, {}) is None


def test_reflejo_vuln_devuelve_el_marcador_y_safe_lo_escapa(objetivo):
    for p in dast.ESTRATEGIAS["reflejo"].payloads:
        _, _, c = _pedir(_con(objetivo, "/reflejo/vuln", p))
        assert dast._eval_reflejo(c, 200, {}, p) is not None
        _, _, c = _pedir(_con(objetivo, "/reflejo/safe", p))
        assert dast._eval_reflejo(c, 200, {}, p) is None
        assert dast.MARCA in c       # vuelve, pero escapado: ese es el punto


def test_redireccion_vuln_sigue_al_destino_y_safe_no(objetivo):
    for p in dast.ESTRATEGIAS["redireccion"].payloads:
        estado, cab, c = _pedir(_con(objetivo, "/redireccion/vuln", p))
        assert estado == 302
        assert dast._eval_redireccion(c, estado, cab) is not None
        estado, cab, c = _pedir(_con(objetivo, "/redireccion/safe", p))
        assert dast._eval_redireccion(c, estado, cab) is None
    # lo legitimo (una ruta propia) sigue funcionando en la segura
    estado, cab, _ = _pedir(_con(objetivo, "/redireccion/safe", "/inicio"))
    assert (estado, cab["location"]) == (302, "/inicio")


def test_traversal_vuln_trae_la_huella_y_safe_rechaza(objetivo):
    for p in dast.ESTRATEGIAS["traversal"].payloads:
        estado, _, c = _pedir(_con(objetivo, "/traversal/vuln", p))
        assert dast._eval_traversal(c, estado, {}) is not None
        estado, _, c = _pedir(_con(objetivo, "/traversal/safe", p))
        assert estado == 400
        assert dast._eval_traversal(c, estado, {}) is None


def _tam(objetivo, ruta, valor):
    estado, _, c = _pedir(_con(objetivo, ruta, valor))
    return estado, len(c)


def test_sqli_boolean_vuln_cambia_con_la_condicion_y_es_estable(objetivo):
    ruta = "/sqli_boolean/vuln"
    base = app.ORACULO[ruta]["valor"]
    assert _tam(objetivo, ruta, base) == _tam(objetivo, ruta, base)
    for verdadera, falsa in pares_booleanos(base):
        e_f, t_f = _tam(objetivo, ruta, falsa)
        e_v, t_v = _tam(objetivo, ruta, verdadera)
        assert e_f == e_v == 200
        assert abs(t_f - _tam(objetivo, ruta, base)[1]) <= 16   # la falsa se parece
        assert abs(t_v - t_f) > 16 * 3                           # la verdadera no


def test_sqli_boolean_safe_ignora_la_condicion(objetivo):
    ruta = "/sqli_boolean/safe"
    base = app.ORACULO[ruta]["valor"]
    esperado = _tam(objetivo, ruta, base)
    for verdadera, falsa in pares_booleanos(base):
        assert _tam(objetivo, ruta, verdadera) == esperado
        assert _tam(objetivo, ruta, falsa) == esperado


def test_lento_safe_tarda_lo_mismo_con_cualquier_entrada(objetivo, monkeypatch):
    # no se mide reloj (flaky): se comprueba que la espera es la constante
    # y que no depende de lo que llega
    esperas: list[float] = []
    monkeypatch.setattr(app.time, "sleep", esperas.append)
    cuerpos = {_pedir(objetivo + "/lento/safe" + q)[2]
               for q in ("", "?q=1", "?q=" + "a" * 500, "?q=%27+OR+1%3D1")}
    assert len(cuerpos) == 1
    assert esperas == [app.DEMORA_LENTO] * 4
    assert 0 < app.DEMORA_LENTO <= 0.1


def test_solo_escucha_en_loopback_y_no_deja_hilos():
    antes = {t.ident for t in threading.enumerate()}
    url, parar = app.arrancar()
    try:
        assert url.startswith("http://127.0.0.1:")
        assert int(url.rsplit(":", 1)[1]) > 0
    finally:
        parar()
    assert {t.ident for t in threading.enumerate()} <= antes


def test_ruta_desconocida_es_404(objetivo):
    assert _pedir(objetivo + "/no/existe")[0] == 404
