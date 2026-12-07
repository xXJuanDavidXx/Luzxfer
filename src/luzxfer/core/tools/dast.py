"""DAST con correa: probar activamente, sin soltar la herramienta.

Esto es lo ÚNICO de luzxfer que origina peticiones por su cuenta contra
un objetivo. Todo lo demás observa, o manda lo que el analista escribió.
Por eso lleva correa, y la correa son cuatro reglas:

  1. **Exige alcance.** Sin un alcance configurado no corre, y no corre
     contra nada que el alcance no autorice. Mirar de más es ruido;
     disparar de más puede ser el contrato.
  2. **Se dispara a mano**, sobre una petición que el analista eligió.
     No rastrea, no descubre, no se lanza solo.
  3. **Ritmo prudente de fábrica.** Un DAST que de serie tumba el
     entorno de un cliente es una llamada telefónica, no un hallazgo.
  4. **No confirma nada.** Lo que encuentra son candidatos con sus IDs
     de la WSTG, igual que los del detector pasivo. La raya entre
     candidato y hallazgo la cruza una persona, con `v`.

Lo que aporta frente al detector pasivo: el pasivo ve que un valor
vuelve; el activo manda un marcador propio y mira si vuelve ENTERO. Un
reflejo escapado no es explotable, y decir que sí lo es sería el falso
positivo que hace inútil la salida de un escáner.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from urllib.parse import urlsplit

from ..models import Finding, Flow
from . import repeater
from .alcance import Alcance
from .dast_estrategias import (
    Abortado,
    Contexto,
    EstrategiaBooleana,
    EstrategiaPayloads,
    Hallazgo,
    Prueba,
    validar,
)
from .dast_puntos import Punto, con_payload, puntos
from .ritmo import Acelerador

# Un marcador que no sale por casualidad en una respuesta y que no lleva
# nada peligroso: solo sirve para saber si vuelve entero o escapado.
MARCA = "lzx9q7z"


# Lo que este modulo reexporta a proposito: un plugin importa `Prueba` y
# `Punto` desde aqui desde la primera version, y mudarlos de archivo no
# puede romper los plugins que ya existen.
__all__ = [
    "Abortado", "Contexto", "ESTRATEGIAS", "Escaneo", "EstrategiaPayloads",
    "EstrategiaBooleana", "Fallida", "FueraDeAlcance", "Hallazgo",
    "PRUEBAS", "Prueba", "Punto",
    "SinPuntos", "con_payload", "preparar", "puntos",
]


class FueraDeAlcance(RuntimeError):
    """El objetivo no está autorizado por el alcance."""


class SinPuntos(ValueError):
    """La petición no tiene parámetros donde inyectar."""


# --------------------------------------------------------------- pruebas
_ERRORES_SQL = (
    "you have an error in your sql syntax",
    "warning: mysql", "unclosed quotation mark",
    "ora-01756", "ora-00933", "quoted string not properly terminated",
    "unterminated quoted string", "psql: error", "pg_query",
    "sqlite_error", "sqlite3::", "unrecognized token",
    "sqlstate[", "odbc microsoft access driver",
)

_HOST_SONDA = "luzxfer-prueba.invalid"


def _eval_reflejo(cuerpo: str, estado: int, cab: dict, payload: str) -> str | None:
    # Solo el payload que se mando en ESTA vuelta, nunca los tres a la vez:
    # mirar la lista entera dejaba que una pagina con el texto de OTRO
    # marcador -una sobra de cache, un log- picara con un motivo que no
    # hablaba del payload que de verdad se mando.
    if payload in cuerpo:
        return f"el marcador vuelve sin escapar: {payload}"
    return None


def _eval_sqli(cuerpo: str, estado: int, cab: dict) -> str | None:
    bajo = cuerpo.lower()
    for e in _ERRORES_SQL:
        if e in bajo:
            return f"el servidor devuelve un error de SQL: {e!r}"
    return None


def _eval_redireccion(cuerpo: str, estado: int, cab: dict) -> str | None:
    destino = cab.get("location", "")
    if _HOST_SONDA in destino:
        return f"redirige a un destino que le dimos nosotros: {destino}"
    return None


def _eval_traversal(cuerpo: str, estado: int, cab: dict) -> str | None:
    if "root:x:0:0" in cuerpo or "[extensions]" in cuerpo.lower():
        return "la respuesta trae contenido de un archivo del sistema"
    return None


_PAYLOADS_REFLEJO = [f"<{MARCA}>", f'"{MARCA}"', f"'{MARCA}'"]

ESTRATEGIAS: dict[str, EstrategiaPayloads] = {
    "reflejo": EstrategiaPayloads(
        nombre="reflejo",
        titulo="entrada reflejada sin escapar",
        payloads=list(_PAYLOADS_REFLEJO),
        wstg=["WSTG-INPV-01", "WSTG-INPV-02"],
        evalua_con_payload=_eval_reflejo,
        severidad="high", confianza="media",
        ignorar_error_nuevo=True,
    ),
    "sqli_error": EstrategiaPayloads(
        nombre="sqli_error",
        titulo="error de SQL al romper la comilla",
        payloads=["'", '"', "')"],
        wstg=["WSTG-INPV-05"],
        evalua=_eval_sqli,
        severidad="high", confianza="alta",
    ),
    "redireccion": EstrategiaPayloads(
        nombre="redireccion",
        titulo="redireccion abierta",
        payloads=[f"https://{_HOST_SONDA}/", f"//{_HOST_SONDA}/"],
        wstg=["WSTG-CLNT-04"],
        evalua=_eval_redireccion,
        severidad="medium", confianza="alta",
    ),
    "traversal": EstrategiaPayloads(
        nombre="traversal",
        titulo="traversal de ruta",
        payloads=["../../../../etc/passwd", "....//....//etc/passwd"],
        wstg=["WSTG-ATHZ-01"],
        evalua=_eval_traversal,
        severidad="high", confianza="alta",
    ),
    "sqli_boolean": EstrategiaBooleana(),
}


# El nombre de siempre, para lo que ya lo importaba.
PRUEBAS = ESTRATEGIAS


# --------------------------------------------------------------- escaneo
@dataclass(slots=True, frozen=True)
class Fallida:
    """Una prueba que revento en un punto: ese punto NO quedo probado."""
    prueba: str
    punto: str
    donde: str
    motivo: str

    def __str__(self) -> str:
        return f"{self.prueba} en '{self.punto}' ({self.donde}): {self.motivo}"


@dataclass(slots=True)
class Escaneo:
    """Un escaneo preparado. No manda nada hasta que se llama a correr().

    Todo lo que puede impedirlo se comprueba en el constructor: el
    alcance y que haya donde inyectar. Descubrir que el objetivo estaba
    fuera del contrato en la petición número cien es tarde.
    """
    crudo: str | bytes
    alcance: Alcance
    concurrencia: int = 2
    por_segundo: float = 5.0
    tls: bool | None = None
    timeout: float = 15.0
    # las que anaden los plugins, sumadas a las de serie
    pruebas_extra: list = field(default_factory=list)
    # canal fuera de banda, si hay. None = las estrategias que lo pidan
    # se omiten, y se anotan: una omision silenciosa seria un falso
    # negativo disfrazado de "probado y limpio"
    oob: object | None = None

    puntos: list[Punto] = field(default_factory=list, init=False)
    total: int = field(default=0, init=False)
    enviadas: int = field(default=0, init=False)
    terminado: bool = field(default=False, init=False)
    omitidas: list = field(default_factory=list, init=False)
    # una por estrategia que no cumple el contrato. Aparte de `omitidas` a
    # proposito: aquella es «no probada por falta de un canal» y esta es
    # «rota»; juntas, un falso negativo se veria como una omision normal
    rechazadas: list[str] = field(default_factory=list, init=False)
    # lo que se intento y no salio. Sin esto, un punto que revento y un
    # objetivo caido se veian igual que un objetivo limpio
    fallidas: list[Fallida] = field(default_factory=list, init=False)
    sin_respuesta: int = field(default=0, init=False)
    ultimo_error: str = field(default="", init=False)
    # id(Finding) -> el envio que lo delato. Aparte del Finding porque ese
    # se guarda como json
    evidencias: dict[int, Flow] = field(default_factory=dict, init=False)
    # a donde va a salir de verdad, que es lo que miro el alcance
    url: str = field(default="", init=False)
    _validas: list = field(default_factory=list, init=False)
    _parar: bool = field(default=False, init=False)
    # `enviadas` lo tocan los hilos trabajadores: sin candado, dos hilos
    # pueden leer el mismo valor viejo y pisarse el incremento, igual que
    # `ritmo.Acelerador` ya protege su propio turno
    _cuenta_lock: threading.Lock = field(default_factory=threading.Lock,
                                         init=False, repr=False)

    def __post_init__(self) -> None:
        if not self.alcance.configurado:
            raise FueraDeAlcance(
                "no hay alcance configurado. El DAST manda peticiones por su "
                "cuenta y no sale sin un alcance que lo autorice: pon uno "
                "con la tecla a."
            )
        self.url = _url_de(self.crudo, tls=self.tls)
        if not self.alcance.dentro(self.url):
            raise FueraDeAlcance(
                f"{self.url} esta fuera del alcance. Si de verdad entra en el "
                f"contrato, anadelo con la tecla a."
            )
        self.puntos = puntos(self.crudo)
        if not self.puntos:
            raise SinPuntos(
                "esta peticion no tiene parametros donde inyectar: ni query "
                "ni cuerpo de formulario."
            )
        # se parte ANTES de sumar `peticiones`: una estrategia de un
        # plugin sin ese campo no puede tumbar el constructor, y el barrido
        # arranca con las que si cumplen
        validas = []
        for e in self.todas_las_pruebas:
            motivos = validar(e)
            if motivos:
                nombre = getattr(e, "nombre", type(e).__name__)
                self.rechazadas.append(f"{nombre}: {'; '.join(motivos)}")
            else:
                validas.append(e)
        self._validas = validas
        self.omitidas = [e for e in validas if not self._aplicable(e)]
        # COTA de peticiones, no cuenta exacta: una estrategia para en
        # cuanto encuentra. Es el numero que se le ensena al analista
        # antes de disparar contra un sistema ajeno, asi que tiene que ser
        # un techo de verdad —nunca quedarse corto—, y por eso suma todos
        # los payloads aunque casi nunca se manden todos.
        self.total = len(self.puntos) * sum(
            e.peticiones for e in self.aplicables)

    @property
    def todas_las_pruebas(self) -> list:
        return list(ESTRATEGIAS.values()) + list(self.pruebas_extra)

    @property
    def capacidades(self) -> frozenset:
        """Lo que este escaneo puede hacer. Hoy solo el canal OOB."""
        return frozenset({"oob"}) if self.oob is not None else frozenset()

    def _aplicable(self, estrategia) -> bool:
        return getattr(estrategia, "requiere", frozenset()) <= self.capacidades

    @property
    def aplicables(self) -> list:
        return [e for e in self._validas if self._aplicable(e)]

    def abortar(self) -> None:
        self._parar = True

    @property
    def abortado(self) -> bool:
        return self._parar

    @property
    def incidencias(self) -> list[str]:
        """Lo que este barrido NO probo, en frases para el analista.

        Vacia quiere decir que «sin candidatos» significa algo.
        """
        salida = []
        if self.sin_respuesta:
            salida.append(f"{self.sin_respuesta} de {self.enviadas} peticiones "
                          f"sin respuesta ({self.ultimo_error})")
        salida += [f"fallo {f}" for f in self.fallidas]
        salida += [f"rechazada {r}" for r in self.rechazadas]
        salida += [f"omitida {getattr(e, 'nombre', type(e).__name__)}: necesita "
                   f"{', '.join(sorted(e.requiere - self.capacidades))}"
                   for e in self.omitidas]
        return salida

    def correr(self, on_resultado: Callable[[Finding], None]) -> list[Finding]:
        """Lanza el escaneo. Bloquea: llamalo desde un hilo.

        `on_resultado` se invoca desde los hilos trabajadores, como en el
        Intruder y en el motor.
        """
        acelerador = Acelerador(self.por_segundo)
        hallazgos: list[Finding] = []
        base = self.url.split("?")[0]

        # la unidad de trabajo es (punto, estrategia): cuantas peticiones
        # manda cada estrategia lo decide ella, que es justo lo que el
        # modelo viejo no permitia
        tareas = [(p, e) for p in self.puntos for e in self.aplicables]

        def enviar_para(punto):
            def enviar(payload: str):
                acelerador.esperar()
                flujo = repeater.send_raw(
                    con_payload(self.crudo, punto, payload),
                    tls=self.tls, timeout=self.timeout)
                with self._cuenta_lock:
                    self.enviadas += 1
                    if flujo.response is None:
                        self.sin_respuesta += 1
                        self.ultimo_error = flujo.error or "sin detalle"
                return flujo
            return enviar

        # un baseline por PUNTO, compartido por todas sus estrategias, y
        # un candado por punto para que pedirlo sea de verdad una sola vez
        # aunque dos estrategias del mismo punto corran a la vez
        bases: dict[int, dict] = {}
        candados: dict[int, threading.Lock] = {}

        def trabajo(tarea):
            punto, estrategia = tarea
            if self._parar:
                return None
            cache = bases.setdefault(id(punto), {})
            candado = candados.setdefault(id(punto), threading.Lock())
            ctx = Contexto(self.crudo, punto, enviar_para(punto),
                           oob=self.oob, cache_baseline=cache,
                           cache_lock=candado, parado=lambda: self._parar)
            try:
                hallazgo = estrategia.probar(ctx)
            except Abortado:
                # aparte del generico: «lo paro el analista» y «esta
                # estrategia esta rota» no son lo mismo y no deben
                # poder confundirse
                return None
            except Exception as err:
                # una estrategia rota —sobre todo de un plugin— no puede
                # llevarse por delante el resto del barrido, y tampoco puede
                # pasar por «probado y limpio»
                with self._cuenta_lock:
                    self.fallidas.append(Fallida(
                        getattr(estrategia, "nombre", type(estrategia).__name__),
                        punto.nombre, punto.donde,
                        f"{type(err).__name__}: {err}"))
                return None
            # aunque se haya abortado: lo que ya se vio, se vio
            if hallazgo is None:
                return None
            candidato = Finding(
                kind="DAST",
                # sin el motivo: trae bytes y payloads que cambian, y cada
                # barrido volvia a crear el mismo candidato
                detail=f"{estrategia.titulo} en '{punto.nombre}' ({punto.donde})",
                url=base,
                wstg=list(estrategia.wstg),
                severity=getattr(estrategia, "severidad", ""),
                extra={"param": punto.nombre, "donde": punto.donde,
                       "prueba": estrategia.nombre,
                       "payload": hallazgo.payload,
                       "motivo": hallazgo.motivo,
                       "confianza": hallazgo.confianza},
            )
            flujo = hallazgo.flujo or (ctx.flujos[-1] if ctx.flujos else None)
            if flujo is not None:
                self.evidencias[id(candidato)] = flujo
            return candidato

        try:
            with ThreadPoolExecutor(max_workers=max(1, self.concurrencia),
                                    thread_name_prefix="luzxfer-dast") as ex:
                try:
                    for h in ex.map(trabajo, tareas):
                        if h is not None:
                            hallazgos.append(h)
                            on_resultado(h)
                except BaseException:
                    # si quien escucha revienta, salir del `with` espera a
                    # los hilos: sin esto seguirian disparando sin nadie
                    # mirando
                    self._parar = True
                    raise
        finally:
            self.terminado = True
        return hallazgos


def preparar(flujo: Flow, alcance: Alcance, *,
             pruebas_extra: list = ()) -> Escaneo:
    """El escaneo que le toca a ese flujo. Nada se manda todavia.

    Esto decidia la interfaz, y son dos reglas del dominio: de donde sale
    el TLS y por que carril va el cuerpo. Decididas en `app.py` no se
    podian probar sin levantar la aplicacion entera, que es justo lo que
    hace que nadie las pruebe.

    El TLS sale del esquema del flujo, y el constructor se lo pasa a
    `resolver_destino` —la misma funcion que elige el socket—, para que el
    alcance mire el destino al que de verdad va a salir la peticion.

    El cuerpo va en `bytes` de punta a punta: `raw()` lo decodifica para
    poder pintarlo en un editor y eso destruye lo que no es texto, asi que
    una subida de un PNG volvia mutada de un barrido que ni la tocaba.

    Lanza `FueraDeAlcance` o `SinPuntos` igual que el constructor: lo que
    puede impedir el barrido se sabe antes de la primera peticion.
    """
    return Escaneo(
        flujo.request.raw_bytes(), alcance,
        tls=urlsplit(flujo.request.url).scheme == "https",
        pruebas_extra=list(pruebas_extra),
    )


def _url_de(crudo: str | bytes, *, tls: bool | None = None) -> str:
    """La URL a la que iria esa peticion cruda, con el esquema con que saldria.

    El destino lo decide `resolver_destino`, la misma funcion que elige el
    socket: si el alcance mirara otra cosa, una regla del puerto 80 podria
    autorizar un barrido que sale por TLS al 443. Un puerto explicito que
    no es el del esquema se conserva en la autoridad.
    """
    try:
        _m, ruta, _v, cabeceras, _b = repeater.parse_raw(crudo)
    except repeater.ErrorPeticion:
        return ""
    host, puerto, usar_tls = repeater.resolver_destino(None, None, tls, cabeceras)
    if not host:
        return ""
    esquema = "https" if usar_tls else "http"
    por_defecto = 443 if usar_tls else 80
    autoridad = host if puerto == por_defecto else f"{host}:{puerto}"
    return f"{esquema}://{autoridad}{ruta}"
