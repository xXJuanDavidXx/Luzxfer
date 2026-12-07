"""Las reglas de diseno, comprobadas.

Una regla que solo vive en un documento se rompe el primer dia con prisa.
"""
from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

import pytest

SRC = Path(__file__).parent.parent / "src" / "luzxfer"
TUI = sorted((SRC / "tui").rglob("*.py"))


def _ids(p):
    return str(p.relative_to(SRC))


def _importa(archivo: Path) -> set[str]:
    """Los modulos que importa, con los relativos resueltos."""
    paquete = ("luzxfer", *archivo.relative_to(SRC).parent.parts)
    salida = set()
    for n in ast.walk(ast.parse(archivo.read_text())):
        if isinstance(n, ast.Import):
            salida |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = ".".join(paquete[:len(paquete) - n.level + 1]) if n.level else ""
            modulo = ".".join(x for x in (base, n.module) if x)
            salida |= {modulo} | {f"{modulo}.{a.name}" for a in n.names}
    return salida


def test_el_nucleo_funciona_sin_interfaz():
    """Regla 2. Es lo que deja posible una corrida sin interfaz."""
    modulos = [".".join(("luzxfer", *p.relative_to(SRC).with_suffix("").parts))
               for p in (SRC / "core").rglob("*.py") if p.stem != "__init__"]
    codigo = (f"import importlib, sys\nfor m in {modulos!r}: importlib.import_module(m)\n"
              "assert 'textual' not in sys.modules and 'luzxfer.tui' not in sys.modules")
    subprocess.run([sys.executable, "-c", codigo], check=True)


@pytest.mark.parametrize("archivo", TUI, ids=_ids)
def test_solo_la_app_conoce_a_la_app(archivo):
    """Las piezas no importan la aplicacion: si no, no se pueden probar ni
    reutilizar sueltas."""
    if archivo.name != "app.py":
        assert not {m for m in _importa(archivo) if m.startswith("luzxfer.tui.app")}


@pytest.mark.parametrize("nombre", ["formato", "estado", "historial", "candidatos",
                                    "mesa", "widgets", "resaltado"])
def test_las_piezas_de_pantalla_no_tocan_el_almacen_ni_la_red(nombre):
    prohibido = ("luzxfer.core.store", "luzxfer.core.engine", "luzxfer.core.tools.repeater",
                 "luzxfer.core.tools.dast")
    assert not {m for m in _importa(SRC / "tui" / f"{nombre}.py")
                if m.startswith(prohibido)}


@pytest.mark.parametrize("archivo", TUI, ids=_ids)
def test_ningun_color_se_fija_al_importar(archivo):
    """El modulo se importa antes de leer el tema: un color en una constante
    es siempre el del tema oscuro."""
    fijos = []

    def mirar(nodo):
        for hijo in ast.iter_child_nodes(nodo):
            if isinstance(hijo, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
                # los valores por defecto si se evaluan al importar
                for d in (*hijo.args.defaults, *filter(None, hijo.args.kw_defaults)):
                    mirar(ast.Expression(d))
                continue
            if (isinstance(hijo, ast.Attribute) and isinstance(hijo.value, ast.Name)
                    and hijo.value.id == "P"):
                fijos.append(f"linea {hijo.lineno}: P.{hijo.attr}")
            mirar(hijo)

    mirar(ast.parse(archivo.read_text()))
    assert not fijos, fijos


def test_la_barra_de_estado_se_prueba_sin_aplicacion():
    from luzxfer.tui.estado import Resumen, texto
    linea = texto(Resumen(sesion="lab", flujos=1, candidatos=5, candidatos_visibles=2,
                          perdidos=2, interceptando=True, detenidas=3)).plain
    for trozo in ("luzxfer lab", "1 flujo ", "2 de 5 candidatos", "2 PERDIDOS",
                  "INTERCEPTA (3)", "detenido"):
        assert trozo in linea
