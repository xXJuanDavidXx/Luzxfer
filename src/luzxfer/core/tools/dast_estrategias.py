"""Como se confirma una vulnerabilidad: el framework de estrategias.

El modelo anterior era un par `(payloads, evalua(cuerpo, estado, cab))`:
manda un payload, mira la respuesta, decide. Eso alcanza para lo que se
ve en la propia respuesta —un reflejo, un error de SQL— y no alcanza para
nada mas.

Las clases que faltan necesitan **mandar mas de una peticion y
comparar**: un booleano ciego compara `1=1` contra `1=2`, un time-based
compara contra una linea base de tiempos, un OOB pregunta a un canal
aparte si llego algo. Por eso una estrategia recibe un `Contexto` con el
que manda lo que necesite, en vez de recibir una respuesta ya hecha.

Lo que NO cambia: una estrategia devuelve un candidato, nunca un hallazgo
confirmado. Confirmar es de un humano.
"""
from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from ..models import Flow

# Cuanto se fia la estrategia de lo que vio. No es severidad: una clase
# critica detectada por un indicio debil sigue siendo un indicio debil, y
# mezclarlas es como un informe acaba diciendo que algo es seguro.
CONFIANZAS = ("baja", "media", "alta")


@dataclass(slots=True)
class Hallazgo:
    """Lo que devuelve una estrategia cuando ve algo. Candidato, no hallazgo."""
    motivo: str
    confianza: str = "media"
    payload: str = ""
    oob_id: str | None = None
    # el envio que lo delato. Si no se pone, se toma el ultimo
    flujo: Flow | None = None


class Abortado(Exception):
    """El analista paro el barrido.

    Es una excepcion y no un valor de retorno porque tiene que atravesar el
    bucle de la estrategia, que no sabe nada de abortos: sin ella una
    estrategia de ocho payloads seguiria mandando los ocho. Hereda de
    `Exception` para que ningun plugin tenga que conocerla, y por eso
    `Escaneo.correr` la captura ANTES del `except Exception` generico.
    """


class Contexto:
    """Lo que una estrategia usa para probar un punto.

    Manda a traves de `enviar`, que es quien respeta el ritmo y lleva la
    cuenta: una estrategia nunca abre un socket por su cuenta, porque
    entonces la correa dejaria de valer para ella.
    """

    def __init__(self, crudo: str | bytes, punto, enviar_fn: Callable[[str], Flow],
                 *, oob=None, cache_baseline: dict | None = None,
                 cache_lock: threading.Lock | None = None,
                 parado: Callable[[], bool] = lambda: False):
        # bytes desde que `Escaneo.crudo` los acepta: un plugin que haga
        # `ctx.crudo.replace(...)` u otra operacion propia de `str` revienta
        # en cuanto de verdad lleguen bytes por aqui, asi que no es un cambio
        # inocuo aunque hoy nada de este modulo lea `self.crudo`.
        self.crudo = crudo
        self.punto = punto
        self._enviar = enviar_fn
        self._parado = parado
        self.oob = oob
        # compartido entre todas las estrategias del MISMO punto: varias lo
        # necesitan y pedirlo una vez por estrategia multiplicaria el
        # trafico mandando la misma peticion una y otra vez
        self._cache = cache_baseline if cache_baseline is not None else {}
        # protege esa cache compartida: con concurrencia>1 dos estrategias
        # del mismo punto pueden entrar a `baseline()` casi juntas, y sin
        # candado las dos verian la cache vacia y las dos mandarian
        self._cache_lock = cache_lock if cache_lock is not None else threading.Lock()
        self.flujos: list[Flow] = []

    def enviar(self, payload: str) -> Flow:
        # se mira ANTES de mandar: asi una estrategia para en su siguiente
        # peticion y no al acabar su bucle
        if self._parado():
            raise Abortado()
        flujo = self._enviar(payload)
        self.flujos.append(flujo)
        return flujo

    def baseline(self) -> Flow:
        """La peticion con su valor original, cacheada.

        Se cachea porque casi toda comparacion la necesita y pedirla una
        vez por estrategia multiplicaria el trafico sin anadir nada.
        """
        with self._cache_lock:
            if "base" not in self._cache:
                self._cache["base"] = self.enviar(self.punto.valor)
            return self._cache["base"]


class Estrategia(Protocol):
    """Lo que el barrido espera de una estrategia.

    Hasta ahora el contrato era implicito: una clase con `nombre`, `titulo`,
    `wstg` y `probar` se registraba sin queja y reventaba despues, al armar
    el barrido, por no tener `peticiones`. Declararlo aqui es lo que permite
    exigirlo en el borde (`validar`) en vez de descubrirlo en la pantalla del
    analista.

    Sin `@runtime_checkable` a proposito: un `isinstance` contra un Protocol
    solo diria si cumple o no, y quien registra un plugin necesita saber QUE
    le falta.
    """
    nombre: str
    titulo: str
    wstg: list[str]
    severidad: str
    peticiones: int
    requiere: frozenset

    def probar(self, ctx: Contexto) -> Hallazgo | None: ...


def validar(obj) -> list[str]:
    """Lo que le falta o tiene mal a `obj` para ser una estrategia.

    Lista vacia si cumple. Solo exige lo que el barrido NO puede suplir:
    `severidad` y `requiere` se leen con `getattr` y valor por defecto, asi
    que su ausencia no rompe nada y rechazar por ella romperia plugins que
    hoy funcionan.
    """
    motivos: list[str] = []
    n = getattr(obj, "peticiones", None)
    # bool es subclase de int: `True` pasaria por 1 peticion y es un error
    if not isinstance(n, int) or isinstance(n, bool) or n < 1:
        motivos.append(
            f"'peticiones' tiene que ser un entero >= 1 (es {n!r}): es la "
            f"cota que se le ensena al analista antes de disparar")
    if not callable(getattr(obj, "probar", None)):
        motivos.append("'probar' tiene que ser invocable: probar(ctx)")
    return motivos


@dataclass(slots=True)
class EstrategiaPayloads:
    """La estrategia clasica: manda payloads y mira cada respuesta.

    Subsume el `Prueba` de siempre, asi que los plugins que registran uno
    siguen funcionando sin cambiar nada.
    """
    nombre: str
    titulo: str
    payloads: list[str]
    wstg: list[str]
    # (cuerpo, estado, cabeceras_en_minuscula) -> motivo, o None. Es la
    # firma que los plugins importan desde la primera version: gana default
    # `None` aqui para que `evalua_con_payload` pueda ser el ultimo campo,
    # pero la firma en si no cambia.
    evalua: Callable[[str, int, dict], str | None] | None = None
    severidad: str = "medium"
    confianza: str = "media"
    requiere: frozenset = field(default_factory=frozenset)
    # Si el payload convierte un recurso que funcionaba en un error, lo que
    # vuelve no es la aplicacion reflejando entrada: es la pagina de error
    # del SERVIDOR repitiendo la URL. Medido contra DVWA: fuzzear segmentos
    # de ruta da 404 de Apache que repiten lo pedido, y como fuzzear rutas
    # genera 404s por naturaleza, sin esto cada barrido saldria contaminado.
    ignorar_error_nuevo: bool = False
    # Si esta puesto, `probar()` lo usa en vez de `evalua` y le pasa
    # ademas el payload que acaba de mandar: es lo que le permite a una
    # estrategia decir «ese payload exacto volvio», en vez de mirar el
    # cuerpo entero sin saber cual de los que ya mando esta viendo. Campo
    # aparte y no un cambio de firma de `evalua`, que es la que los
    # plugins importan desde la primera version.
    evalua_con_payload: Callable[[str, int, dict, str], str | None] | None = None

    def __post_init__(self) -> None:
        # `evalua` perdio su obligatoriedad para que el otro campo pudiera
        # ser el ultimo; sin esta guarda una estrategia sin evaluador
        # construye bien, pasa `validar` y falla en su primer payload, donde
        # el barrido traga la excepcion: un falso negativo que se ve como
        # «probado y limpio». Mejor el error de siempre, al registrarla.
        if self.evalua is None and self.evalua_con_payload is None:
            raise TypeError(
                "una EstrategiaPayloads necesita evalua o evalua_con_payload")

    @property
    def peticiones(self) -> int:
        """Cota de peticiones por punto.

        Importa que sea una cota de PETICIONES y no de sondas: es el
        numero que se le ensena al analista antes de disparar contra el
        sistema de otro, y un numero que significara otra cosa seria un
        aviso que miente. Por eso cuenta el baseline que `probar()` puede
        pedir cuando `ignorar_error_nuevo` esta puesto: sin esto la cota
        se queda corta, que es peor que quedarse larga.
        """
        return len(self.payloads) + (1 if self.ignorar_error_nuevo else 0)

    def probar(self, ctx: Contexto) -> Hallazgo | None:
        for payload in self.payloads:
            flujo = ctx.enviar(payload)
            r = flujo.response
            if r is None:
                continue
            if self.ignorar_error_nuevo and r.status >= 400:
                base = ctx.baseline().response
                if base is not None and base.status < 400:
                    continue
            cab = {k.lower(): v for k, v in r.headers}
            cuerpo = r.text(limite=400_000)
            if self.evalua_con_payload is not None:
                motivo = self.evalua_con_payload(cuerpo, r.status, cab, payload)
            else:
                motivo = self.evalua(cuerpo, r.status, cab)
            if motivo is not None:
                return Hallazgo(motivo=motivo, confianza=self.confianza,
                                payload=payload, flujo=flujo)
        return None


# El nombre de siempre, para los plugins que ya existen.
Prueba = EstrategiaPayloads


# --------------------------------------------------- booleano ciego
# Pares (condicion verdadera, condicion falsa). Se generan a partir del
# valor original porque hay dos formas de inyectar y las dos son comunes:
# sustituir el valor entero (tipico en un login) y anadir al que habia
# (tipico en una busqueda o un filtro).
def pares_booleanos(valor: str) -> list[tuple[str, str]]:
    return [
        ("' OR 1=1-- ", "' OR 1=2-- "),
        (f"{valor}' OR '1'='1", f"{valor}' OR '1'='2"),
        (f"{valor} OR 1=1", f"{valor} OR 1=2"),
    ]


def firma(flujo: Flow) -> tuple[int, int]:
    """Lo que se compara de una respuesta: estado y tamano.

    No se compara el cuerpo entero a proposito: casi cualquier pagina
    real trae algo que cambia solo —una hora, un token, un id— y comparar
    texto daria distinto siempre. Estado y tamano son groseros, y por eso
    mismo estables.
    """
    r = flujo.response
    return (0, -1) if r is None else (r.status, len(r.body))


def _parecidas(a: tuple[int, int], b: tuple[int, int], tolerancia: int) -> bool:
    return a[0] == b[0] and abs(a[1] - b[1]) <= tolerancia


@dataclass(slots=True)
class EstrategiaBooleana:
    """SQLi ciega por diferencia: compara condicion verdadera contra falsa.

    Es la familia que caza lo que no deja rastro en la respuesta. El caso
    que la justifica esta medido: el login de OWASP Juice Shop ES
    inyectable y ninguna de las familias que miran la respuesta podia
    verlo, porque no hay reflejo ni cadena de error SQL. Lo unico que lo
    delata es que con la condicion verdadera la respuesta CAMBIA.

    El riesgo de esta familia es el falso positivo, y viene de las
    paginas que cambian solas (un token, una hora, un contador). Por eso
    el protocolo es:

      1. tomar el baseline DOS veces y medir cuanto varia por su cuenta;
      2. si varia, no concluir nada —una pagina asi no se puede medir por
         diferencia, y forzarlo seria inventar;
      3. exigir que la condicion FALSA se parezca al baseline (si ya
         cambia, lo que altero la respuesta fue inyectar algo raro, no la
         condicion);
      4. exigir que la VERDADERA no se parezca a la falsa.

    Los cuatro pasos juntos son lo que separa «esto es inyectable» de
    «esta pagina es inquieta».
    """
    nombre: str = "sqli_boolean"
    titulo: str = "SQLi ciega por diferencia booleana"
    wstg: list = field(default_factory=lambda: ["WSTG-INPV-05"])
    severidad: str = "high"
    requiere: frozenset = field(default_factory=frozenset)
    # margen minimo de tolerancia, para no llamar «cambio» a un byte
    piso_tolerancia: int = 16

    @property
    def peticiones(self) -> int:
        # 2 baselines + un par (verdadera, falsa) por cada forma de inyectar
        return 2 + 2 * len(pares_booleanos(""))

    def probar(self, ctx: Contexto) -> Hallazgo | None:
        flujo1, flujo2 = ctx.baseline(), ctx.enviar(ctx.punto.valor)
        if flujo1.response is None or flujo2.response is None:
            return None                 # sin respuesta no hay que comparar
        base1, base2 = firma(flujo1), firma(flujo2)
        if base1[0] != base2[0]:
            return None                 # ni el estado es estable
        ruido = abs(base1[1] - base2[1])
        tolerancia = max(self.piso_tolerancia, ruido * 3)
        if ruido > max(self.piso_tolerancia, base1[1] // 4):
            return None                 # la pagina cambia sola demasiado

        for verdadera, falsa in pares_booleanos(ctx.punto.valor):
            f_falsa = firma(ctx.enviar(falsa))
            if not _parecidas(f_falsa, base1, tolerancia):
                continue                # inyectar ya la altero: no concluye
            flujo = ctx.enviar(verdadera)
            if flujo.response is None:
                # un timeout tambien es «distinto de la falsa», y salia como
                # inyeccion de confianza alta
                continue
            f_verdadera = firma(flujo)
            if not _parecidas(f_verdadera, f_falsa, tolerancia):
                return Hallazgo(
                    motivo=(f"la condicion verdadera cambia la respuesta "
                            f"(falsa {f_falsa[0]}/{f_falsa[1]}B, "
                            f"verdadera {f_verdadera[0]}/{f_verdadera[1]}B) "
                            f"y la falsa se parece a la original"),
                    confianza="alta", payload=verdadera, flujo=flujo)
        return None
