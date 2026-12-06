"""El instrumento que mide el barrido contra el oraculo del anillo 1.

Aqui se prueba el instrumento, no el escaner: que cuente bien, que no
invente una tasa que no midio y que diga en voz alta lo que se quedo
fuera. Que el escaner acierte lo mide el instrumento; que el instrumento
no mienta lo miden estos tests.

Los barridos son de verdad —`dast.Escaneo` contra la app de la Task 8—
porque un oraculo cruzado contra candidatos de mentira no mide nada.
"""
from __future__ import annotations

import math
import threading
from urllib.parse import urlsplit

import pytest

from luzxfer.core.tools import dast
from luzxfer.core.tools.alcance import Alcance
from validacion import efectividad
from validacion.objetivo import app

# Las clases del anillo 1 que tienen fila `tp`, fila `fp` y detector: las
# unicas que se pueden puntuar hoy. `lento` no esta, a proposito.
MEDIBLES = ("redireccion", "reflejo", "sqli_boolean", "sqli_error", "traversal")


@pytest.fixture(scope="module")
def objetivo():
    url, parar = app.arrancar()
    try:
        yield url
    finally:
        parar()


def _alcance(url: str) -> Alcance:
    return Alcance.desde_texto(f"+{urlsplit(url).netloc}")


@pytest.fixture(scope="module")
def anillo1(objetivo):
    """El reporte del anillo entero. Una sola vez: es la linea base."""
    return efectividad.puntuar(objetivo, _alcance(objetivo), app.ORACULO)


def _fila(ruta: str, clase: str, esperado: str) -> dict:
    """La fila del oraculo de verdad, reatribuida a otra clase."""
    return {**app.ORACULO[ruta], "clase": clase, "esperado": esperado}


def _detector_de(nombre: str, *marcas: str) -> dast.EstrategiaPayloads:
    """Un detector de mentira que salta cuando ve una de `marcas`.

    Sirve para fabricar un falso positivo sin etiquetar mal el oraculo: lo
    que se quiere medir es un detector que se pasa de listo, no una verdad
    conocida que se cambio para que el numero bajase.
    """
    return dast.EstrategiaPayloads(
        nombre=nombre, titulo=f"detector de prueba {nombre}",
        payloads=["x"], wstg=["WSTG-INPV-01"],
        evalua=lambda cuerpo, estado, cab: next(
            (f"vio {m!r}" for m in marcas if m in cuerpo), None),
    )


class _Rota:
    """No cumple el contrato: `peticiones` no es un entero >= 1."""
    nombre = "rota"
    titulo = "estrategia rota"
    wstg: list[str] = []
    severidad = "low"
    peticiones = 0
    requiere = frozenset()

    def probar(self, ctx):
        return None


def _necesita_oob(nombre: str) -> dast.EstrategiaPayloads:
    """Valida, pero pide un canal que el barrido no tiene: se omite."""
    return dast.EstrategiaPayloads(
        nombre=nombre, titulo=f"canal fuera de banda {nombre}",
        payloads=["x"], wstg=["WSTG-INPV-01"],
        requiere=frozenset({"oob"}),
        evalua=lambda cuerpo, estado, cab: "siempre",
    )


# ------------------------------------------------------------ el anillo 1
def test_youden_perfecto_da_100(anillo1):
    # el anillo 1 es sintetico: cada /vuln deja exactamente la huella que
    # su detector busca y cada /safe no la deja. Si una familia deja de
    # verla, o salta donde no debe, este numero baja.
    for clase in MEDIBLES:
        assert anillo1.por_clase[clase] == (1.0, 0.0, 2), clase
    assert anillo1.youden == pytest.approx(1.0)
    assert anillo1.score == 100


def test_el_reporte_lista_tpr_y_fpr_por_clase(anillo1):
    texto = anillo1.markdown()
    assert "TPR" in texto and "FPR" in texto
    for clase in MEDIBLES:
        assert f"| {clase} | 1.000 | 0.000 |" in texto
    assert "| lento | s/d | s/d |" in texto
    assert "100" in texto


def test_una_clase_sin_positivos_no_inventa_tpr(anillo1):
    # `lento` esta en el oraculo solo como control de falso positivo de una
    # familia temporal que todavia no existe: no hay fila `tp` que medir y
    # tampoco detector que la mida
    tpr, fpr, n = anillo1.por_clase["lento"]
    assert math.isnan(tpr) and math.isnan(fpr)
    assert n == 1
    assert "lento" in anillo1.no_medibles
    assert "lento" in anillo1.markdown()


def test_una_clase_sin_detector_no_entra_en_las_medias(anillo1):
    # si `lento` contase como FPR 0 por no tener detector, una familia que
    # no existe mejoraria el score del escaner
    assert anillo1.youden == pytest.approx(1.0)
    medidas = [c for c, (tpr, _f, _n) in anillo1.por_clase.items()
               if not math.isnan(tpr)]
    assert sorted(medidas) == sorted(MEDIBLES)


def test_el_reporte_avisa_de_que_solo_midio_la_query(anillo1):
    texto = anillo1.markdown()
    assert anillo1.puntos_medidos == ("query", "ruta")
    for sin_medir in ("cuerpo", "json"):
        assert sin_medir in anillo1.puntos_sin_medir
        assert sin_medir in texto
    assert "GET" in texto


# -------------------------------------------------------- lo que cuenta mal
def test_un_fp_baja_la_especificidad(objetivo):
    alcance = _alcance(objetivo)
    estrategias = {**dast.ESTRATEGIAS,
                   "paranoico": _detector_de("paranoico",
                                             "ayuda del sistema", "listo")}
    limpio = {
        "/reflejo/vuln": _fila("/reflejo/vuln", "reflejo", "tp"),
        "/reflejo/safe": _fila("/reflejo/safe", "reflejo", "fp"),
        "/traversal/safe": _fila("/traversal/safe", "paranoico", "tp"),
    }
    sin_fp = efectividad.puntuar(objetivo, alcance, limpio,
                                 estrategias=estrategias)
    assert sin_fp.score == 100

    # la misma corrida con un negativo mas para `paranoico`, que su
    # detector tampoco sabe dejar en paz
    con_fp = {**limpio, "/lento/safe": _fila("/lento/safe", "paranoico", "fp")}
    peor = efectividad.puntuar(objetivo, alcance, con_fp,
                               estrategias=estrategias)
    assert peor.por_clase["paranoico"][:2] == (1.0, 1.0)
    assert peor.por_clase["reflejo"][:2] == (1.0, 0.0)
    assert peor.youden == pytest.approx(0.5)
    assert peor.score == 50


def test_un_candidato_fuera_del_oraculo_no_se_puntua_pero_se_lista(objetivo):
    # `paranoico` salta en /traversal/safe, que el oraculo atribuye a
    # `traversal`: ese par (clase, ruta) no esta en la verdad conocida, asi
    # que no puede contarse ni como acierto ni como fallo. Callarlo seria
    # perder de vista un falso positivo.
    estrategias = {**dast.ESTRATEGIAS,
                   "paranoico": _detector_de("paranoico", "ayuda del sistema")}
    oraculo = {r: app.ORACULO[r]
               for r in ("/traversal/vuln", "/traversal/safe")}
    r = efectividad.puntuar(objetivo, _alcance(objetivo), oraculo,
                            estrategias=estrategias)
    assert r.por_clase["traversal"][:2] == (1.0, 0.0)
    assert "paranoico /traversal/safe" in r.fuera_de_oraculo
    assert "paranoico /traversal/safe" in r.markdown()


def test_una_estrategia_que_no_corrio_no_se_puntua_como_si_lo_hubiera(objetivo):
    # una omitida que puntuase FPR 0 haria que no tener el canal pareciera
    # una virtud del escaner
    estrategias = {**dast.ESTRATEGIAS, "rota": _Rota(),
                   "sin_canal": _necesita_oob("sin_canal")}
    oraculo = {
        "/reflejo/vuln": _fila("/reflejo/vuln", "reflejo", "tp"),
        "/reflejo/safe": _fila("/reflejo/safe", "reflejo", "fp"),
        "/lento/safe": _fila("/lento/safe", "sin_canal", "fp"),
    }
    r = efectividad.puntuar(objetivo, _alcance(objetivo), oraculo,
                            estrategias=estrategias)
    assert math.isnan(r.por_clase["sin_canal"][1])
    assert "sin_canal" in r.no_medibles
    assert r.score == 100

    texto = r.markdown()
    assert "sin_canal" in r.omitidas and "sin_canal" in texto
    assert any(s.startswith("rota:") for s in r.rechazadas)
    assert "rota" in texto


def test_un_oraculo_sin_nada_medible_no_da_score(objetivo):
    # y se sabe ANTES de mandar la primera peticion, igual que el alcance
    solo_lento = {"/lento/safe": app.ORACULO["/lento/safe"]}
    with pytest.raises(efectividad.OraculoInsuficiente):
        efectividad.puntuar(objetivo, _alcance(objetivo), solo_lento)


def test_puntuar_no_deja_hilos(objetivo):
    oraculo = {r: app.ORACULO[r] for r in ("/reflejo/vuln", "/reflejo/safe")}
    efectividad.puntuar(objetivo, _alcance(objetivo), oraculo)
    # solo los del barrido: los que atienden conexiones son del objetivo y
    # pueden tardar un instante en morir, asi que mirarlos todos haria
    # depender el test de lo rapida que vaya la maquina
    assert not [t.name for t in threading.enumerate()
                if t.name.startswith("luzxfer-dast")]
