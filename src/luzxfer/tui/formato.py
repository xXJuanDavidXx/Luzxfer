"""Como se pinta cada cosa. Funciones puras: entran datos, sale texto.

Los colores se piden a la paleta dentro de cada funcion y no en constantes
del modulo: una constante se queda con el tema que hubiera al importar, que
es siempre el oscuro.
"""
from __future__ import annotations

from rich.text import Text

from ..core.models import Finding, Flow, Request
from ..core.tools import cuerpo, intercepta
from .paleta import P, cabeza
from .resaltado import colorear


def color_estado(status: int) -> str:
    """El color de un codigo HTTP. Uno solo para historial, mapa e Intruder."""
    return {2: P.bien, 3: P.info, 4: P.acento, 5: P.peligro}.get(status // 100, P.texto)


def pinta_estado(status: int | None, error: str = "") -> Text:
    if status is None:
        return Text("ERR" if error else "—", style=P.peligro if error else P.tenue)
    return Text(str(status), style=f"bold {color_estado(status)}")


def pinta_metodo(metodo: str) -> Text:
    color = {"GET": P.info, "POST": P.acento, "PUT": P.especial,
             "DELETE": P.peligro, "PATCH": P.claro}.get(metodo, P.atenuado)
    return Text(metodo, style=f"bold {color}")


def pinta_tipo(tipo: str) -> Text:
    """El tipo de un candidato."""
    color = {"REFLEJO": P.peligro, "COOKIE": P.acento, "CABECERA": P.info,
             "FUGA": P.secundario, "ERROR": P.especial}.get(tipo, P.texto)
    return Text(tipo, style=f"bold {color}")


def tamano_legible(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f}K"
    return f"{n / 1048576:.1f}M"


def _partes_peticion(pet: Request) -> list[tuple[str, str]]:
    """La peticion para leerla: comprimida se ensena en claro."""
    cab = pet.raw().partition("\r\n\r\n")[0]
    visto = intercepta.cuerpo_visible(pet.headers, pet.body)
    return [*cabeza(cab), ("\n\n", P.cuerpo),
            *colorear(visto, pet.header("content-type") or "")]


def texto_peticion(f: Flow) -> Text:
    nota = [(f"✎ {f.note}\n\n", P.acento)] if f.note else []
    return Text.assemble(*nota, *_partes_peticion(f.request))


def texto_respuesta(f: Flow, *, bonito: bool) -> Text:
    if f.error:
        return Text(f"error de red\n\n{f.error}", style=P.peligro)
    r = f.response
    if r is None:
        return Text("sin respuesta", style=f"italic {P.tenue}")

    datos = r.decoded_body()
    texto, nota = cuerpo.presentar(datos, r.content_type, bonito=bonito)
    partes = [*cabeza(r.raw_headers()), ("\n\n", P.cuerpo)]
    if r.sin_decodificar():
        # callarlo hace parecer que el servidor contesto basura, y de
        # paso esconde que el detector no pudo leer este cuerpo
        partes.append((
            f"⚠ cuerpo en '{r.encoding}' sin decodificar: luzxfer no sabe\n"
            f"  deshacer esa compresion. Lo de abajo son los bytes crudos,\n"
            f"  y el detector tampoco pudo leerlos: aqui no busques\n"
            f"  candidatos, no los va a haber.\n"
            f"  Por el proxy no deberia pasar; si pasa, el servidor ignoro\n"
            f"  el Accept-Encoding. Solucion:  pip install 'luzxfer[br]'\n\n",
            P.acento))
    if nota:
        partes.append((f"— {nota}\n\n", P.info))
    return Text.assemble(*partes, *colorear(texto, r.content_type, datos))


def texto_candidato(h: Finding, flujo: Flow | None) -> Text:
    """Donde, por que y con que peticion se vio el candidato."""
    partes = [(f"{h.detail}\n", f"bold {P.texto}"), (f"{h.url}\n", P.info)]
    if h.extra.get("motivo"):
        partes.append((f"{h.extra['motivo']}\n", P.acento))
    if h.wstg:
        partes.append((f"{', '.join(h.wstg)}\n", P.bien))
    if flujo is not None:
        partes += [(f"\nflujo {flujo.id} · enter lo abre en el historial\n\n", P.tenue),
                   *_partes_peticion(flujo.request)]
    else:
        partes.append(("\nla peticion ya no esta en el historial" if h.flow_ids else
                       "\nno se guardo la peticion de este candidato", P.tenue))
    return Text.assemble(*partes)


def texto_inicio(hay_trafico: bool, proxy: str) -> Text:
    """Lo que se ve sin ningun flujo elegido."""
    if hay_trafico:
        return Text("Selecciona un flujo de la tabla.", style=f"italic {P.tenue}")
    return Text.assemble(
        ("Aun no hay trafico. Para empezar:\n\n", f"bold {P.texto}"),
        ("1  ", P.acento), ("pon el proxy del navegador en ", P.cuerpo),
        (f"{proxy}\n", f"bold {P.info}"),
        ("2  ", P.acento), ("navega por tu objetivo\n", P.cuerpo),
        ("3  ", P.acento), ("o", f"bold {P.acento}"),
        (" deja solo el trafico de ese objetivo\n\n", P.cuerpo),
        ("Para HTTPS, arranca con --motor mitm e instala el certificado "
         "desde http://mitm.it\n? muestra todas las teclas", P.secundario))
