"""La mesa de trabajo: historial arriba, detalle abajo, y el reparto.

Reune lo que tiene que ver con el espacio: que paneles se ven, cuanto ocupa
cada uno y buscar en ellos. Que se pinta lo decide la App.
"""
from __future__ import annotations

from collections.abc import Callable

from rich.text import Text
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.widgets import TabbedContent, TabPane

from .candidatos import Candidatos
from .historial import Historial
from .widgets import Buscador, Divisor, Panel

# % del detalle, del panel izquierdo y de la lista de candidatos
REPARTO = {"alto": 50, "ancho": 50, "candidatos": 60}
MINIMO, MAXIMO = 15, 85


class Mesa(Vertical):
    """`leer(clave, defecto)` y `guardar(clave, valor)` son los ajustes de
    la sesion; asi esto no depende del almacen."""

    def __init__(self, leer: Callable[[str, str], str],
                 guardar: Callable[[str, str], None], **kw):
        super().__init__(**kw)
        self._leer, self._guardar = leer, guardar
        self.reparto = dict(REPARTO)
        self.ampliado = ""              # "" | "detalle" | "historial"
        self.combinada = False

    def compose(self) -> ComposeResult:
        yield Historial(id="flujos")
        yield Divisor(id="div-alto")
        with TabbedContent(id="detalle"):
            with TabPane("peticion", id="tab-req"):
                with VerticalScroll(classes="panel"):
                    yield Panel("", id="panel-req")
            with TabPane("respuesta", id="tab-resp"):
                with VerticalScroll(classes="panel"):
                    yield Panel("", id="panel-resp")
            # las cuatro pestanas existen siempre y el modo solo cambia
            # cuales se ven: nada se reconstruye al alternar
            with TabPane("peticion + respuesta", id="tab-ambos"):
                with Horizontal(id="ambos"):
                    with VerticalScroll(classes="panel mitad"):
                        yield Panel("", id="ambos-req")
                    yield Divisor(vertical=True, id="div-ancho")
                    with VerticalScroll(classes="panel mitad"):
                        yield Panel("", id="ambos-resp")
            with TabPane("candidatos", id="tab-hall"):
                with Horizontal(id="hall-caja"):
                    yield Candidatos(id="hallazgos")
                    yield Divisor(vertical=True, id="div-candidatos")
                    with VerticalScroll(id="hall-panel"):
                        yield Panel("", id="hall-detalle")
        yield Buscador(self._paneles_visibles, id="buscador")

    @property
    def historial(self) -> Historial:
        return self.query_one("#flujos", Historial)

    @property
    def candidatos(self) -> Candidatos:
        return self.query_one("#hallazgos", Candidatos)

    @property
    def _pestanas(self) -> TabbedContent:
        return self.query_one("#detalle", TabbedContent)

    def preparar(self) -> None:
        self.historial.preparar()
        self.candidatos.preparar()
        # juntas si cabe: en una terminal estrecha, dos columnas de 40 se
        # leen peor que una pestaña
        defecto = "juntas" if self.app.size.width >= 100 else "separadas"
        self._aplicar_vista(self._leer("vista", defecto) == "juntas")
        for eje, valor in REPARTO.items():
            guardado = self._leer(f"reparto_{eje}", str(valor))
            self.reparto[eje] = int(guardado) if guardado.isdigit() else valor
        self._aplicar_reparto()

    # ----------------------------------------------------------- contenido
    def poner(self, lado: str, texto: Text) -> None:
        """Escribe en los dos modos a la vez. `lado` es "req" o "resp".

        Cuesta un update de mas y a cambio alternar es instantaneo y nunca
        muestra lo del flujo anterior.
        """
        self.query_one(f"#panel-{lado}", Panel).poner(texto)
        self.query_one(f"#ambos-{lado}", Panel).poner(texto)
        self.query_one("#buscador", Buscador).olvidar()

    def poner_candidato(self, texto: Text) -> None:
        self.query_one("#hall-detalle", Panel).poner(texto)

    # --------------------------------------------------------------- vista
    def alternar_vista(self) -> None:
        self._aplicar_vista(not self.combinada)
        self._guardar("vista", "juntas" if self.combinada else "separadas")

    def _aplicar_vista(self, combinada: bool) -> None:
        """Se activa la pestana destino ANTES de esconder las otras:
        esconder la activa deja a Textual eligiendo cual queda."""
        self.combinada = combinada
        ver, quitar = (["tab-ambos"], ["tab-req", "tab-resp"])
        if not combinada:
            ver, quitar = quitar, ver
        for t in ver:
            self._pestanas.show_tab(t)
        self._pestanas.active = ver[0]
        for t in quitar:
            self._pestanas.hide_tab(t)

    # ------------------------------------------------------------ busqueda
    def _paneles_visibles(self) -> list[Panel]:
        ids = {"tab-req": ["panel-req"], "tab-resp": ["panel-resp"],
               "tab-ambos": ["ambos-resp", "ambos-req"],
               "tab-hall": ["hall-detalle"]}[self._pestanas.active]
        return [self.query_one(f"#{i}", Panel) for i in ids]

    def buscar(self) -> None:
        self.query_one("#buscador", Buscador).abrir()

    # ------------------------------------------------------------- reparto
    def ampliar(self) -> None:
        """normal -> detalle -> historial -> normal"""
        self.ampliado = {"": "detalle", "detalle": "historial"}.get(self.ampliado, "")
        self._aplicar_reparto()

    def ajustar(self, eje: str, paso: int) -> None:
        eje = self._eje_ancho() if eje == "ancho" else eje
        self._fijar(eje, self.reparto[eje] + paso)
        self._guardar(f"reparto_{eje}", str(self.reparto[eje]))

    def _eje_ancho(self) -> str:
        return "candidatos" if self._pestanas.active == "tab-hall" else "ancho"

    def _fijar(self, eje: str, valor: float) -> None:
        self.reparto[eje] = round(min(MAXIMO, max(MINIMO, valor)))
        self._aplicar_reparto()

    def _aplicar_reparto(self) -> None:
        def repartir(uno, otro, eje: str, lado: str) -> None:
            setattr(uno.styles, lado, f"{self.reparto[eje]}fr")
            setattr(otro.styles, lado, f"{100 - self.reparto[eje]}fr")

        repartir(self._pestanas, self.historial, "alto", "height")
        repartir(*self.query("#ambos > .mitad"), "ancho", "width")
        repartir(self.candidatos, self.query_one("#hall-panel"), "candidatos", "width")
        self.historial.display = self.ampliado != "detalle"
        self._pestanas.display = self.ampliado != "historial"
        self.query_one("#div-alto").display = not self.ampliado

    def on_divisor_arrastrado(self, ev: Divisor.Arrastrado) -> None:
        ev.stop()
        if ev.divisor.vertical:
            caja = ev.divisor.parent.region
            self._fijar(self._eje_ancho(), 100 * (ev.x - caja.x) / max(1, caja.width))
        else:
            arriba, abajo = self.historial.region.y, self._pestanas.region.bottom
            self._fijar("alto", 100 * (abajo - ev.y) / max(1, abajo - arriba))

    def on_divisor_soltado(self, ev: Divisor.Soltado) -> None:
        # al soltar y no en cada paso: arrastrar escribiria cien veces en disco
        ev.stop()
        for eje, valor in self.reparto.items():
            self._guardar(f"reparto_{eje}", str(valor))
