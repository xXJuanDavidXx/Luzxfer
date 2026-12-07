"""La linea de estado, a partir de datos y no de la aplicacion."""
from __future__ import annotations

from dataclasses import dataclass

from rich.text import Text

from .paleta import P


@dataclass(slots=True)
class Resumen:
    sesion: str = ""
    flujos: int = 0
    # los que caben en la tabla, de los que pasan el filtro
    mostrados: int = 0
    filtrados: int = 0
    candidatos: int = 0
    candidatos_visibles: int = 0
    # resultados de la busqueda en todo, o None si no se esta buscando
    buscados: int | None = None
    solo_alcance: bool = False
    recortado: bool = False             # la tabla llego a su limite
    barrido: str = ""
    barrido_incompleto: int = 0
    plugins: int = 0
    plugins_rotos: int = 0
    interceptando: bool = False
    detenidas: int = 0
    perdidos: int = 0
    motor: str = ""                     # vacio = detenido


def _plural(n: int, palabra: str) -> str:
    return f"{n} {palabra}{'' if n == 1 else 's'}"


def texto(r: Resumen) -> Text:
    piezas: list[tuple[str, str]] = [
        (f"luzxfer {r.sesion}".rstrip(), f"bold {P.acento}"),
        (_plural(r.flujos, "flujo"), P.texto),
        (f"{r.candidatos_visibles} de {r.candidatos} candidatos"
         if r.candidatos_visibles < r.candidatos else
         _plural(r.candidatos, "candidato"), P.acento),
    ]
    # se distinguen los motivos de ver menos de lo que hay: que no quepa y
    # que este fuera de alcance no son lo mismo
    if r.buscados is not None:
        piezas.append((f"buscando en todo: {r.mostrados} de {r.buscados}", P.especial))
    elif r.solo_alcance:
        piezas.append((f"solo alcance: {r.mostrados} de {r.filtrados}", P.info))
        if r.recortado:
            piezas.append(("solo los mas recientes", P.peligro))
    elif r.mostrados < r.filtrados:
        piezas.append((f"mostrando {r.mostrados} de {r.filtrados}", P.peligro))
    if r.barrido:
        piezas.append((r.barrido, P.acento))
    elif r.barrido_incompleto:
        # se queda hasta el siguiente barrido: «sin candidatos» sin esto se
        # lee como «limpio»
        piezas.append((f"BARRIDO INCOMPLETO ({r.barrido_incompleto})",
                       f"bold {P.peligro}"))
    if r.plugins:
        rotos = f" ({r.plugins_rotos} con fallos)" if r.plugins_rotos else ""
        piezas.append((_plural(r.plugins, "plugin") + rotos,
                       P.peligro if rotos else P.especial))
    if r.interceptando:
        # olvidarse de que esta encendida es quedarse mirando un navegador
        # que no carga
        piezas.append((f"INTERCEPTA{f' ({r.detenidas})' if r.detenidas else ''}",
                       f"bold {P.peligro}"))
    if r.perdidos:
        # capturado y no guardado: un historial al que le faltan flujos sin
        # decirlo es un falso negativo fabricado por la herramienta
        piezas.append((f"{r.perdidos} PERDIDO{'' if r.perdidos == 1 else 'S'}",
                       f"bold {P.peligro}"))
    piezas.append((r.motor or "detenido", P.bien if r.motor else P.peligro))
    return Text("  ·  ", style=P.separador).join(
        Text(t, style=estilo) for t, estilo in piezas)
