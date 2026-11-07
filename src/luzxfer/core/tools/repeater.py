"""Repeater: manda una peticion HTTP cruda, editada a mano.

Es la herramienta que mas se usa en un pentest y la que mas se extrana
cuando no esta. La regla de diseno es una: lo que escribes es lo que viaja,
salvo Content-Length, que se recalcula porque editar a mano y olvidarlo es
el error numero uno.
"""
from __future__ import annotations

import http.client
import socket
import ssl
import time

from ..models import Flow, Request, Response


class ErrorPeticion(ValueError):
    """La peticion cruda no se pudo interpretar."""


def _cabeza_y_cuerpo(datos):
    """Parte por la primera linea en blanco, en CRLF o en LF, la que vaya antes.

    Vale igual para `str` y para `bytes`: los separadores se eligen del tipo
    que entra y lo que sale es de ese mismo tipo.
    """
    seps = ((b"\r\n\r\n", b"\n\n") if isinstance(datos, bytes)
            else ("\r\n\r\n", "\n\n"))
    corte, sep = None, None
    for s in seps:
        i = datos.find(s)
        if i != -1 and (corte is None or i < corte):
            corte, sep = i, s
    if corte is None:
        return datos, datos[:0]
    return datos[:corte], datos[corte + len(sep):]


def parse_raw(datos: str | bytes) -> tuple[str, str, str, list[tuple[str, str]], bytes]:
    """Separa una peticion cruda en (metodo, ruta, version, cabeceras, cuerpo).

    El cuerpo se devuelve tal cual, sin tocarle los saltos de linea: son
    datos, no formato. Un multipart/form-data EXIGE \\r\\n entre sus partes
    (RFC 2046), y normalizarlos a \\n hace que el servidor rechace la
    subida —un fallo silencioso que rompe las pruebas de subida de
    archivos—. La cabecera, en cambio, se parsea aceptando cualquiera de
    los dos saltos.

    Acepta `bytes` porque hay cuerpos que no son texto, y un cuerpo que
    pasa por `str` vuelve mutado. Con `bytes` la cabeza se decodifica en
    latin-1 —biyectiva, y la que `build_raw` usa para codificarla— y el
    cuerpo se devuelve intacto. Con `str`, el carril del editor, el cuerpo
    se codifica en utf-8 como siempre.
    """
    cabeza, cuerpo = _cabeza_y_cuerpo(datos)
    if isinstance(datos, bytes):
        cabeza = cabeza.decode("latin-1")
    else:
        cuerpo = cuerpo.encode()

    lineas = [ln for ln in cabeza.replace("\r\n", "\n").split("\n")
              if ln.strip()]
    if not lineas:
        raise ErrorPeticion("la peticion esta vacia")

    partes = lineas[0].split()
    if len(partes) < 2:
        raise ErrorPeticion(f"primera linea invalida: {lineas[0]!r}")
    metodo, ruta = partes[0], partes[1]
    version = partes[2] if len(partes) > 2 else "HTTP/1.1"

    cabeceras: list[tuple[str, str]] = []
    for ln in lineas[1:]:
        if ":" not in ln:
            raise ErrorPeticion(f"cabecera sin dos puntos: {ln!r}")
        k, v = ln.split(":", 1)
        cabeceras.append((k.strip(), v.strip()))

    return metodo, ruta, version, cabeceras, cuerpo


def destino_de(cabeceras: list[tuple[str, str]]) -> tuple[str, int] | None:
    """(host, puerto) del Host, o None si no hay Host o su puerto es ilegible.

    Un puerto ilegible no se inventa como 80. Ojo: no es lo mismo que hace
    `_destino_y_puerto`, que conserva el host y anula solo el puerto. Quien
    necesite saber a donde sale de verdad la peticion debe usar
    `resolver_destino`, no esta funcion.
    """
    for k, v in cabeceras:
        if k.lower() == "host":
            v = v.strip()
            if ":" in v:
                h, _, p = v.partition(":")
                try:
                    return h, int(p)
                except ValueError:
                    return None
            return v, 80
    return None


def _destino_y_puerto(host, port, cabeceras):
    """(host, puerto_explicito | None) a partir del parametro o del Host.

    A diferencia de `destino_de`, distingue «sin puerto» (None) de «puerto
    80»: esa diferencia es la que deja que el puerto por defecto lo decida
    el TLS en vez de quedar clavado en 80.
    """
    if host:
        return host, port
    for k, v in cabeceras:
        if k.lower() == "host":
            v = v.strip()
            if ":" in v:
                hh, _, pp = v.partition(":")
                try:
                    return hh, int(pp)
                except ValueError:
                    return hh, None
            return v, port          # el Host no trae puerto: lo decide el TLS
    return None, port


def resolver_destino(host, port, tls, cabeceras):
    """(host, puerto, usar_tls) de donde va a ir de verdad la peticion.

    El TLS manda sobre el puerto por defecto, no al reves. Un lab https cuyo
    Host no trae puerto debe salir al 443 con TLS; antes salia al 80 con TLS
    y reventaba con WRONG_VERSION_NUMBER. Con puerto explicito, ese puerto se
    respeta; sin puerto ni pista de TLS, http llano al 80.
    """
    h, puerto_exp = _destino_y_puerto(host, port, cabeceras)
    if tls is not None:
        usar_tls = tls
    elif puerto_exp is not None:
        usar_tls = (puerto_exp == 443)
    else:
        usar_tls = False
    p = puerto_exp if puerto_exp is not None else (443 if usar_tls else 80)
    return h, p, usar_tls


def build_raw(
    metodo: str, ruta: str, version: str,
    cabeceras: list[tuple[str, str]], cuerpo: bytes,
) -> bytes:
    """Los bytes exactos que viajan. Orden y duplicados de cabeceras se
    conservan: mandar dos veces la misma cabecera es una tecnica de prueba."""
    lineas = [f"{metodo} {ruta} {version}"] + [f"{k}: {v}" for k, v in cabeceras]
    return ("\r\n".join(lineas) + "\r\n\r\n").encode("latin-1", "replace") + cuerpo


def aviso_http2(texto: str) -> str | None:
    """Avisa si la peticion pide HTTP/2 o 3. Devuelve None si no hay nada.

    El repeater y el Intruder hablan HTTP/1.1 sobre un socket crudo: no
    negocian h2. Una version 2 o 3 en la linea de peticion —lo que copia un
    navegador de un sitio moderno— viaja tal cual, y el servidor casi seguro
    contesta 400 o algo raro. No se reescribe sola: «lo que escribes es lo
    que viaja», y la decision de bajarla a HTTP/1.1 es del analista. Esto
    solo lo dice, para que un 400 no parezca un misterio.
    """
    try:
        _m, _r, version, *_ = parse_raw(texto)
    except ErrorPeticion:
        return None
    v = version.upper()
    if v.startswith(("HTTP/2", "HTTP/3")):
        return (f"la peticion dice {version} y esto habla HTTP/1.1; cambia la "
                f"version a HTTP/1.1 o el servidor contestara raro")
    return None


def send_raw(
    texto: str | bytes,
    *,
    host: str | None = None,
    port: int | None = None,
    tls: bool | None = None,
    recalcular_cl: bool = True,
    timeout: float = 30.0,
    seguir: int = 0,
) -> Flow:
    """Manda la peticion y devuelve el Flow, con error dentro si fallo.

    Va por socket crudo, no por http.client: esa libreria normaliza la
    peticion (agrega Accept-Encoding, colapsa cabeceras duplicadas, rechaza
    valores que no le gustan), y un repeater que corrige lo que escribes no
    sirve para probar lo que el servidor hace con lo raro.

    `seguir` es cuantas redirecciones encadenar; 0, el valor por defecto,
    es no seguir ninguna. Igual que el proxy: un 30x se enseña tal como
    lo mando el servidor, y seguirlo sin pedirlo esconderia la respuesta
    que uno vino a mirar. Las rutas por las que se paso quedan en
    `Flow.saltos`.
    """
    saltos: list[str] = []
    for _ in range(max(0, seguir) + 1):
        flujo = _una_vez(texto, host=host, port=port, tls=tls,
                         recalcular_cl=recalcular_cl, timeout=timeout)
        flujo.saltos = list(saltos)
        r = flujo.response
        if r is None or not (300 <= r.status < 400):
            return flujo
        destino = r.header("location")
        if not destino or len(saltos) >= seguir:
            return flujo
        siguiente = _siguiente_peticion(texto, destino)
        if siguiente is None:
            # a otro host: pararse es lo correcto. Seguir a donde diga el
            # servidor es como un objetivo saca la herramienta de su
            # alcance sin que nadie lo haya decidido.
            return flujo
        saltos.append(parse_raw(texto)[1])
        texto = siguiente
    return flujo


def _siguiente_peticion(texto: str | bytes, destino: str) -> str | None:
    """La peticion para seguir una redireccion, o None si cambia de host."""
    from urllib.parse import urlsplit

    metodo, _ruta, version, cabeceras, cuerpo = parse_raw(texto)
    u = urlsplit(destino)
    if u.scheme or u.netloc:
        actual = destino_de(cabeceras)
        if actual is None or u.hostname != actual[0]:
            return None
        nueva = u.path + (f"?{u.query}" if u.query else "")
    else:
        nueva = destino
    # un 30x se sigue con GET y sin cuerpo: es lo que hace un navegador
    # y lo que espera cualquiera que mire la cadena
    cabeceras = [(k, v) for k, v in cabeceras if k.lower() != "content-length"]
    lineas = [f"GET {nueva or '/'} {version}"]
    lineas += [f"{k}: {v}" for k, v in cabeceras]
    return "\r\n".join(lineas) + "\r\n\r\n"


def _una_vez(
    texto: str | bytes,
    *,
    host: str | None = None,
    port: int | None = None,
    tls: bool | None = None,
    recalcular_cl: bool = True,
    timeout: float = 30.0,
) -> Flow:
    """Un solo envio, sin seguir nada."""
    metodo, ruta, version, cabeceras, cuerpo = parse_raw(texto)

    h, p, usar_tls = resolver_destino(host, port, tls, cabeceras)
    if not h:
        raise ErrorPeticion(
            "no hay cabecera Host y no se indico destino. "
            "Agrega 'Host: servidor:puerto' o pasa el destino aparte."
        )

    enviar = list(cabeceras)
    if recalcular_cl:
        enviar = [(k, v) for k, v in enviar if k.lower() != "content-length"]
        if cuerpo:
            enviar.append(("Content-Length", str(len(cuerpo))))

    esquema = "https" if usar_tls else "http"
    defecto = 443 if usar_tls else 80
    url = f"{esquema}://{h}{'' if p == defecto else f':{p}'}{ruta}"
    req = Request(method=metodo, url=url, http_version=version,
                  headers=enviar, body=cuerpo)

    inicio = time.time()
    s = None
    try:
        s = socket.create_connection((h, p), timeout=timeout)
        if usar_tls:
            # En pruebas el certificado casi nunca es valido y no es el
            # objeto del test: se acepta cualquiera.
            ctx = ssl.create_default_context()
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
            s = ctx.wrap_socket(s, server_hostname=h)

        s.sendall(build_raw(metodo, ruta, version, enviar, cuerpo))

        # El parser de la stdlib sabe de Content-Length, chunked y HEAD;
        # no hay razon para reescribirlo.
        r = http.client.HTTPResponse(s, method=metodo)
        r.begin()
        datos = r.read()
        resp = Response(
            status=r.status, reason=r.reason,
            http_version="HTTP/1.0" if r.version == 10 else "HTTP/1.1",
            headers=[(k, v) for k, v in r.getheaders()
                     if k.lower() != "transfer-encoding"],   # el cuerpo ya viene des-chunkeado
            body=datos,
        )
        return Flow(request=req, response=resp, started=inicio,
                    duration_ms=int((time.time() - inicio) * 1000), source="repeater")
    except Exception as e:
        return Flow(request=req, response=None, started=inicio,
                    duration_ms=int((time.time() - inicio) * 1000),
                    source="repeater", error=f"{type(e).__name__}: {e}")
    finally:
        if s is not None:
            try:
                s.close()
            except OSError:
                pass
