"""Cuanto acierta el barrido: TPR y FPR por clase, e indice de Youden.

Las cinco familias de deteccion se validaron a mano contra Juice Shop y
DVWA. Eso es evidencia de verdad, y no es un umbral: no corre en CI, no
da un numero comparable entre versiones y no mide falsos positivos. Faltan
siete familias; sin instrumento, cada una llegaria con una anecdota.

Lo que mide, y por que asi:

  - **TPR por clase** (sensibilidad): de las filas `tp` del oraculo, en
    cuantas salto el detector de esa clase. Un escaner que no encuentra
    no sirve.
  - **FPR por clase** (1 - especificidad): de las filas `fp`, en cuantas
    salto igual. Un escaner que encuentra de todo tampoco sirve, y esta
    es la mitad que la validacion a mano no tenia.
  - **Indice de Youden** J = TPR_medio - FPR_medio, y el score es ese J
    en centesimas. Una sola cifra que no se puede subir solo encontrando
    mas, porque lo que se encuentra de mas la baja.

La media es por CLASE y no por fila: si no, la clase con mas rutas en el
oraculo pesaria mas que las demas, y el peso lo decidiria quien escribio
el oraculo en vez de la realidad.

Lo que NO hace: confirmar. Lee candidatos (`Finding` sin `confirmed`),
que es lo unico que el barrido produce. La raya entre candidato y
hallazgo la cruza una persona.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field
from statistics import fmean
from urllib.parse import quote, urlsplit

from luzxfer.core.models import Request
from luzxfer.core.tools import dast
from luzxfer.core.tools.alcance import Alcance

# La correa del DAST esta calibrada para el sistema de un cliente; esto
# dispara contra un fixture en loopback que nace y muere con el proceso,
# asi que el ritmo se suelta a proposito: con los 5/s de serie puntuar el
# anillo entero pasaria de los dos minutos y nadie lo correria.
CONCURRENCIA = 4
POR_SEGUNDO = 200.0
# Generoso a proposito: con un timeout corto, una maquina cargada se
# convierte en un falso negativo, y un falso negativo por reloj es justo
# lo que no le puede pasar a un instrumento de medida.
TIMEOUT = 10.0

# Los tipos de punto que `dast_puntos.puntos` sabe sacar. Se repite aqui
# porque el modulo no los publica como lista, y hace falta saber que NO se
# midio: un score sin ese contexto se lee como si cubriera todo.
PUNTOS_POSIBLES = ("cabecera", "cookie", "cuerpo", "json", "multipart",
                   "query", "ruta")

# Lo que se imprime donde no hay dato. No es un 0: un 0 se promedia.
SIN_DATO = "s/d"


class OraculoInsuficiente(ValueError):
    """Con ese oraculo no sale un score, y fingir uno seria peor.

    Youden necesita sensibilidad y especificidad: hace falta al menos una
    clase con filas `tp` y al menos una con filas `fp`, y que sus
    detectores existan. Se comprueba antes de la primera peticion, igual
    que el alcance: descubrirlo al final seria trafico tirado.
    """


@dataclass(slots=True)
class Reporte:
    """Las cifras y, sobre todo, lo que se quedo sin medir.

    La mitad de los campos existen para que ningun silencio pase por un
    cero. Una clase sin filas `tp` no tiene TPR 0: no tiene TPR, y la
    diferencia es la que separa medir de inventar.
    """
    por_clase: dict[str, tuple[float, float, int]]
    youden: float
    score: int
    # clase -> por que no se puntua. Sin esto, una familia que no existe
    # aportaria un FPR 0 gratis y subiria el score del escaner.
    no_medibles: dict[str, str] = field(default_factory=dict)
    sin_positivos: tuple[str, ...] = ()
    sin_negativos: tuple[str, ...] = ()
    puntos_medidos: tuple[str, ...] = ()
    omitidas: tuple[str, ...] = ()
    rechazadas: tuple[str, ...] = ()
    # reventaron a mitad o se quedaron sin respuesta: esa parte no se midio
    fallidas: tuple[str, ...] = ()
    sin_respuesta: int = 0
    # "clase ruta" de cada candidato que cayo en un par que el oraculo no
    # describe. No se puntua —no hay verdad conocida contra la que
    # cruzarlo— pero se lista: un detector que salta en la ruta de otra
    # clase es un falso positivo, y callarlo seria perderlo de vista.
    fuera_de_oraculo: tuple[str, ...] = ()

    @property
    def puntos_sin_medir(self) -> tuple[str, ...]:
        return tuple(p for p in PUNTOS_POSIBLES if p not in self.puntos_medidos)

    def markdown(self) -> str:
        filas = [(c, t, f, n) for c, (t, f, n) in sorted(self.por_clase.items())]
        tprs = [t for _c, t, _f, _n in filas if not math.isnan(t)]
        fprs = [f for _c, _t, f, _n in filas if not math.isnan(f)]
        lineas = [
            "# Efectividad del barrido",
            "",
            f"Score **{self.score}**/100 — indice de Youden J = {self.youden:.3f} "
            f"(TPR medio {_tasa(tprs)} sobre {len(tprs)} clases, "
            f"FPR medio {_tasa(fprs)} sobre {len(fprs)}).",
            "",
            self._aviso_puntos(),
            "",
            "| clase | TPR | FPR | n |",
            "| --- | --- | --- | --- |",
        ]
        for clase, tpr, fpr, n in filas:
            lineas.append(f"| {clase} | {_cifra(tpr)} | {_cifra(fpr)} | {n} |")
        lineas += [
            "",
            f"`{SIN_DATO}` = sin dato: el oraculo no trae filas con las que "
            "medir esa tasa, o la estrategia no corrio. No es un cero y no "
            "entra en las medias.",
            "",
            _lista("Clases no puntuadas",
                   [f"{c} ({motivo})" for c, motivo in sorted(self.no_medibles.items())]),
            _lista("Clases sin fila `tp` (no hay TPR)", self.sin_positivos),
            _lista("Clases sin fila `fp` (no hay FPR)", self.sin_negativos),
            _lista("Estrategias rechazadas por contrato", self.rechazadas),
            _lista("Estrategias omitidas por falta de capacidad", self.omitidas),
            _lista("Pruebas que fallaron durante la corrida", self.fallidas),
            f"- Peticiones sin respuesta: {self.sin_respuesta}.",
            _lista("Candidatos fuera del oraculo (no puntuados)",
                   self.fuera_de_oraculo, vacio="ninguno"),
        ]
        return "\n".join(lineas) + "\n"

    def _aviso_puntos(self) -> str:
        """El limite que va junto al score, no en una nota al pie.

        Un score sin esto se lee como si cubriera toda la superficie de
        inyeccion, y es la clase de exceso que vuelve inutil la salida de
        un escaner. Se saca de los puntos que el barrido toco de verdad y
        no de una frase fija, para que no se quede vieja el dia que el
        objetivo crezca.
        """
        medidos = ", ".join(self.puntos_medidos) or "ninguno"
        sin_medir = self.puntos_sin_medir
        if not sin_medir:
            return f"> Medido sobre puntos de tipo: {medidos}."
        # mientras el cuerpo y el json se queden fuera, lo que falta no es
        # un tipo de punto cualquiera: es el caso que motivo `sqli_boolean`
        porque = (" El objetivo solo responde GET: ni el cuerpo de "
                  "formulario ni el json se miden aqui, y tampoco el login "
                  "POST que motivo la familia `sqli_boolean`."
                  if {"cuerpo", "json"} <= set(sin_medir) else "")
        return (f"> **Medido solo sobre puntos de tipo: {medidos}.** Estas "
                f"cifras no dicen nada de los puntos de tipo "
                f"{', '.join(sin_medir)}.{porque}")


def _cifra(valor: float) -> str:
    return SIN_DATO if math.isnan(valor) else f"{valor:.3f}"


def _tasa(valores: list[float]) -> str:
    return f"{fmean(valores):.3f}" if valores else SIN_DATO


def _lista(titulo: str, valores, vacio: str = "ninguna") -> str:
    items = ", ".join(f"`{v}`" for v in valores)
    return f"- {titulo}: {items or vacio}."


def puntuar(url: str, alcance: Alcance, oraculo: dict[str, dict], *,
            estrategias: dict | None = None) -> Reporte:
    """Barre cada ruta del oraculo y cruza los candidatos con la verdad conocida.

    `url` es la base del objetivo y `oraculo` el mapa ruta -> fila, con la
    clase, lo esperado (`tp` o `fp`) y donde inyectar (`param`, `valor`).
    El cruce es por `(clase, ruta)`: un candidato cuenta como acierto o
    como falso positivo solo si el oraculo tiene una fila para ese par.

    `estrategias` es el catalogo por nombre, y se UNE a las de serie en vez
    de reemplazarlas: `Escaneo` siempre lanza las de serie, asi que esto
    puede sumar y no puede quitar. Fingir que quita dejaria al reporte
    diciendo «esta clase no tiene detector» de una que si corrio. Las que
    no son de serie entran como `pruebas_extra`. El nombre importa doble:
    es la clase del oraculo y es `Finding.extra["prueba"]`.

    Un barrido por ruta, y no uno por todas: `Escaneo` se prepara sobre
    una peticion concreta, que es como lo dispara el analista.
    """
    catalogo = {**dast.ESTRATEGIAS, **(estrategias or {})}
    positivos, negativos = _filas_por_clase(oraculo)
    clases = set(positivos) | set(negativos)

    no_medibles = {c: "sin estrategia registrada"
                   for c in clases if c not in catalogo}
    _exigir_medida(positivos, negativos, no_medibles)

    extra = [e for n, e in catalogo.items() if n not in dast.ESTRATEGIAS]
    detectados: set[tuple[str, str]] = set()
    corrieron: set[str] = set()
    omitidas: set[str] = set()
    rechazadas: set[str] = set()
    fallidas: set[str] = set()
    sin_respuesta = 0
    donde: set[str] = set()

    for ruta, fila in oraculo.items():
        escaneo = _escaneo_de(url, ruta, fila, alcance, extra)
        candidatos = escaneo.correr(lambda _c: None)
        donde.update(p.donde for p in escaneo.puntos)
        corrieron.update(_nombre(e) for e in escaneo.aplicables)
        omitidas.update(_nombre(e) for e in escaneo.omitidas)
        rechazadas.update(escaneo.rechazadas)
        fallidas.update(f"{ruta} {f}" for f in escaneo.fallidas)
        sin_respuesta += escaneo.sin_respuesta
        for f in escaneo.fallidas:
            if f.prueba == fila["clase"]:
                no_medibles[f.prueba] = "la estrategia fallo durante la corrida"
        detectados.update((c.extra["prueba"], ruta) for c in candidatos)

    # una estrategia que no corrio no midio nada: si su clase puntuase 0,
    # un barrido incompleto se leeria como un escaner limpio
    for clase in clases - no_medibles.keys() - corrieron:
        no_medibles[clase] = ("estrategia omitida por falta de capacidad"
                              if clase in omitidas else
                              "estrategia rechazada por contrato")
    _exigir_medida(positivos, negativos, no_medibles)

    por_clase = {}
    for clase in clases:
        tp, fp = positivos.get(clase, ()), negativos.get(clase, ())
        ciega = clase in no_medibles
        por_clase[clase] = (
            _razon(sum((clase, r) in detectados for r in tp), len(tp), ciega),
            _razon(sum((clase, r) in detectados for r in fp), len(fp), ciega),
            len(tp) + len(fp),
        )

    tprs = [t for t, _f, _n in por_clase.values() if not math.isnan(t)]
    fprs = [f for _t, f, _n in por_clase.values() if not math.isnan(f)]
    youden = fmean(tprs) + (1 - fmean(fprs)) - 1
    return Reporte(
        por_clase=por_clase,
        youden=youden,
        score=round(youden * 100),
        no_medibles=dict(sorted(no_medibles.items())),
        sin_positivos=tuple(sorted(c for c in clases
                                   if c not in no_medibles and not positivos.get(c))),
        sin_negativos=tuple(sorted(c for c in clases
                                   if c not in no_medibles and not negativos.get(c))),
        puntos_medidos=tuple(sorted(donde)),
        omitidas=tuple(sorted(omitidas)),
        rechazadas=tuple(sorted(rechazadas)),
        fallidas=tuple(sorted(fallidas)),
        sin_respuesta=sin_respuesta,
        fuera_de_oraculo=tuple(sorted(
            f"{clase} {ruta}" for clase, ruta in detectados
            if oraculo[ruta]["clase"] != clase)),
    )


def _filas_por_clase(oraculo: dict[str, dict]):
    """(rutas `tp`, rutas `fp`) por clase."""
    positivos: dict[str, list[str]] = {}
    negativos: dict[str, list[str]] = {}
    for ruta, fila in oraculo.items():
        destino = positivos if fila["esperado"] == "tp" else negativos
        destino.setdefault(fila["clase"], []).append(ruta)
    return positivos, negativos


def _exigir_medida(positivos, negativos, no_medibles) -> None:
    con_tp = [c for c in positivos if c not in no_medibles]
    con_fp = [c for c in negativos if c not in no_medibles]
    if con_tp and con_fp:
        return
    raise OraculoInsuficiente(
        f"no hay con que calcular Youden: clases medibles con filas 'tp': "
        f"{sorted(con_tp)}, con filas 'fp': {sorted(con_fp)}. Hacen falta "
        f"las dos, y con detector registrado."
    )


def _razon(aciertos: int, total: int, ciega: bool) -> float:
    """La tasa, o NaN si no hay nada que dividir.

    NaN y no 0.0: una tasa que no se midio no es una tasa mala. Un 0.0 se
    promediaria como «perfecto en especificidad» y un 1.0 como «perfecto
    en sensibilidad», y las dos lecturas serian inventadas. NaN obliga a
    filtrarlo, y filtrarlo es lo correcto.
    """
    return math.nan if ciega or total == 0 else aciertos / total


def _escaneo_de(url: str, ruta: str, fila: dict, alcance, extra: list):
    """El `Escaneo` de esa ruta del oraculo, sin mandar nada todavia.

    Se construye `Escaneo` y no `preparar` porque hace falta tocar la
    correa (ritmo y timeout), que `preparar` no expone: ahi vive la regla
    para un objetivo ajeno, y esto mide un fixture local.
    """
    neto = urlsplit(url).netloc
    valor = quote(fila["valor"], safe="")
    peticion = Request(method="GET", url=f"{url}{ruta}?{fila['param']}={valor}",
                       headers=[("Host", neto)])
    return dast.Escaneo(peticion.raw_bytes(), alcance, concurrencia=CONCURRENCIA,
                        por_segundo=POR_SEGUNDO, tls=False, timeout=TIMEOUT,
                        pruebas_extra=list(extra))


def _nombre(estrategia) -> str:
    return getattr(estrategia, "nombre", type(estrategia).__name__)


def main() -> None:
    """Levanta el anillo 1, lo puntua e imprime el reporte.

    `python -m validacion.efectividad` desde la raiz del repo.
    """
    # el fixture se importa aqui y no arriba: quien puntue otro oraculo no
    # tiene por que arrastrar el objetivo de pruebas
    from .objetivo import app

    url, parar = app.arrancar()
    try:
        alcance = Alcance.desde_texto(f"+{urlsplit(url).netloc}")
        print(puntuar(url, alcance, app.ORACULO).markdown(), end="")
    finally:
        parar()


if __name__ == "__main__":
    main()
