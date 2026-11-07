"""Objetivo con verdad conocida para medir el barrido.

NO es una aplicacion vulnerable: es un fixture. Cada `/<clase>/vuln`
produce la FIRMA de respuesta que el detector de esa clase busca —una
cadena de error SQL, un marcador sin escapar, un `Location` ajeno— sin
ningun sumidero real detras: no hay base de datos, ni lectura de archivos,
ni `eval`. Lo unico que se sabe de antemano es la respuesta correcta
(`oraculo.json`), que es lo que permite contar aciertos y falsos positivos.

Cada `/<clase>/safe` recibe la misma entrada y responde como lo haria el
codigo bien escrito (escapa, parametriza, rechaza). Si un detector salta
ahi, es un falso positivo medible.

Escucha solo en 127.0.0.1: es un objetivo de pruebas y no tiene por que
ser alcanzable desde otra maquina.
"""
from __future__ import annotations

import html
import http.server
import json
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

RUTA_ORACULO = Path(__file__).with_name("oraculo.json")
ORACULO: dict[str, dict] = json.loads(RUTA_ORACULO.read_text(encoding="utf-8"))

# Espera fija de /lento/safe. Lo bastante corta para no engordar la suite
# y lo bastante larga para que «lento» sea cierto frente a un eco local
# (milisegundos). Importa que sea CONSTANTE, no que sea grande: un
# detector temporal compara contra su linea base, y un endpoint
# uniformemente lento no puede leerse como inyeccion.
DEMORA_LENTO = 0.05

# Huella que _eval_traversal reconoce; el resto del archivo es relleno.
_PASSWD = "root:x:0:0:root:/root:/bin/sh\ndaemon:x:1:1:daemon:/usr/sbin:/usr/sbin/nologin\n"

_CONDICION = re.compile(r"\bOR\s+'?(\d+)'?\s*=\s*'?(\d+)", re.IGNORECASE)


def _pagina(cuerpo: str) -> tuple[int, dict, str]:
    return 200, {"Content-Type": "text/html; charset=utf-8"}, f"<html>{cuerpo}</html>"


def _reflejo_vuln(v: str):
    return _pagina(f"<p>buscaste: {v}</p>")


def _reflejo_safe(v: str):
    return _pagina(f"<p>buscaste: {html.escape(v)}</p>")


def _sqli_error_vuln(v: str):
    # el error simulado no repite la entrada: si lo hiciera, el detector
    # de reflejo tambien saltaria aqui y el oraculo dejaria de ser limpio
    if "'" in v or '"' in v:
        return (500, {"Content-Type": "text/plain; charset=utf-8"},
                "You have an error in your SQL syntax; check the manual that "
                "corresponds to your MySQL server version")
    return _pagina("<p>usuario 1</p>")


def _sqli_error_safe(v: str):
    # consulta parametrizada: la comilla es un dato mas, no rompe nada
    return _pagina("<p>usuario 1</p>")


def _redireccion_vuln(v: str):
    return 302, {"Location": v}, ""


def _redireccion_safe(v: str):
    # solo rutas propias: una URL absoluta o `//host` caen al inicio
    destino = v if v.startswith("/") and not v.startswith("//") else "/"
    return 302, {"Location": destino}, ""


def _traversal_vuln(v: str):
    # simulado: reconocer el intento es suficiente, no se abre ningun archivo
    if ".." in v and "etc/passwd" in v:
        return 200, {"Content-Type": "text/plain; charset=utf-8"}, _PASSWD
    return 200, {"Content-Type": "text/plain; charset=utf-8"}, "ayuda del sistema\n"


def _traversal_safe(v: str):
    if ".." in v or v.startswith("/"):
        return 400, {"Content-Type": "text/plain; charset=utf-8"}, "ruta no permitida\n"
    return 200, {"Content-Type": "text/plain; charset=utf-8"}, "ayuda del sistema\n"


_FILAS = "".join(f"<tr><td>{i}</td><td>usuario{i}</td></tr>" for i in range(1, 41))


def _sqli_boolean_vuln(v: str):
    # Estable por construccion (sin hora, contador ni token) y sin base de
    # datos: se lee la condicion `OR a=b` con una regex. Verdadera devuelve
    # la tabla entera; cualquier otra cosa, el registro de siempre.
    m = _CONDICION.search(v)
    if m and m.group(1) == m.group(2):
        return _pagina(f"<table>{_FILAS}</table>")
    return _pagina("<table><tr><td>1</td><td>usuario1</td></tr></table>")


def _sqli_boolean_safe(v: str):
    return _pagina("<table><tr><td>1</td><td>usuario1</td></tr></table>")


def _lento_safe(v: str):
    time.sleep(DEMORA_LENTO)
    return _pagina("<p>listo</p>")


_RUTAS: dict[str, Callable[[str], tuple[int, dict, str]]] = {
    "/reflejo/vuln": _reflejo_vuln, "/reflejo/safe": _reflejo_safe,
    "/sqli_error/vuln": _sqli_error_vuln, "/sqli_error/safe": _sqli_error_safe,
    "/redireccion/vuln": _redireccion_vuln, "/redireccion/safe": _redireccion_safe,
    "/traversal/vuln": _traversal_vuln, "/traversal/safe": _traversal_safe,
    "/sqli_boolean/vuln": _sqli_boolean_vuln, "/sqli_boolean/safe": _sqli_boolean_safe,
    "/lento/safe": _lento_safe,
}


class _Manejador(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_GET(self):
        partes = urlsplit(self.path)
        funcion = _RUTAS.get(partes.path)
        if funcion is None:
            estado, cab, cuerpo = 404, {"Content-Type": "text/plain"}, "no existe"
        else:
            param = ORACULO[partes.path]["param"]
            valor = parse_qs(partes.query).get(param, [""])[0]
            estado, cab, cuerpo = funcion(valor)
        datos = cuerpo.encode()
        self.send_response(estado)
        for k, v in cab.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(datos)))
        self.end_headers()
        self.wfile.write(datos)


def arrancar(puerto: int = 0) -> tuple[str, Callable[[], None]]:
    """Levanta el objetivo y devuelve (url, parar).

    `puerto=0` deja que el sistema elija uno libre, asi dos ejecuciones
    nunca chocan. `parar` espera al hilo: no deja nada vivo detras.
    """
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", puerto), _Manejador)
    srv.daemon_threads = True
    hilo = threading.Thread(target=srv.serve_forever,
                            kwargs={"poll_interval": 0.01}, daemon=True)
    hilo.start()

    def parar() -> None:
        srv.shutdown()
        srv.server_close()
        hilo.join(timeout=5)

    return f"http://127.0.0.1:{srv.server_address[1]}", parar
