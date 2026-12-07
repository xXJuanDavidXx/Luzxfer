"""Piezas propias: la linea que se arrastra y el buscador de un panel."""
from __future__ import annotations

from rich.text import Text
from textual import events
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.message import Message
from textual.widget import Widget
from textual.widgets import Input, Static

from .paleta import P


class Divisor(Widget):
    """La linea entre dos paneles. Se arrastra con el raton.

    Avisa de donde esta el raton y no decide nada: el reparto es de quien
    tiene los dos paneles, que es tambien quien atiende al teclado.
    """

    class Arrastrado(Message):
        def __init__(self, divisor: Divisor, x: int, y: int):
            super().__init__()
            self.divisor, self.x, self.y = divisor, x, y

        @property
        def control(self) -> Divisor:
            return self.divisor

    class Soltado(Message):
        pass

    def __init__(self, *, vertical: bool = False, **kw):
        super().__init__(**kw)
        self.vertical = vertical
        self.add_class("-vertical" if vertical else "-horizontal")
        self._arrastrando = False

    def render(self) -> Text:
        if self.vertical:
            return Text("\n".join("│" * max(1, self.size.height)))
        # el tirador del centro es lo que dice que se puede agarrar
        ancho = self.size.width
        return Text("─" * ((ancho - 5) // 2) + " ═══ " + "─" * ancho, no_wrap=True)

    def on_mouse_down(self, ev: events.MouseDown) -> None:
        self._arrastrando = True
        self.capture_mouse()
        ev.stop()

    def on_mouse_move(self, ev: events.MouseMove) -> None:
        if self._arrastrando:
            self.post_message(self.Arrastrado(self, int(ev.screen_x), int(ev.screen_y)))

    def on_mouse_up(self, ev: events.MouseUp) -> None:
        if self._arrastrando:
            self._arrastrando = False
            self.release_mouse()
            self.post_message(self.Soltado())


class Buscador(Horizontal):
    """Busca dentro de los paneles que se estan viendo.

    `paneles` devuelve los Static donde buscar, en orden. Se guarda el texto
    sin marcar de cada uno para poder quitar las marcas al cerrar.
    """

    BINDINGS = [Binding("escape", "cerrar", "cerrar busqueda", priority=True)]

    def __init__(self, paneles, **kw):
        super().__init__(**kw)
        self._paneles = paneles
        self._limpios: dict[Static, Text] = {}
        self._hallados: list[tuple[Static, int]] = []
        self._i = -1
        self._volver: Widget | None = None
        self.display = False

    def compose(self) -> ComposeResult:
        yield Input(placeholder="buscar en lo que se ve…", classes="bus-texto")
        yield Static("", classes="bus-cuenta")

    def abrir(self) -> None:
        if not self.display:
            self._volver = self.screen.focused
        self.display = True
        self.query_one(Input).focus()
        self.buscar()

    def action_cerrar(self) -> None:
        self._limpiar()
        self.display = False
        if self._volver is not None and self._volver.is_attached:
            self._volver.focus()

    def olvidar(self) -> None:
        """El contenido cambio: lo guardado ya no vale."""
        self._limpios.clear()
        if self.display:
            self.call_after_refresh(self.buscar)

    def _limpiar(self) -> None:
        for panel, texto in self._limpios.items():
            panel.update(texto)
        self._limpios.clear()

    def buscar(self) -> None:
        self._limpiar()
        self._hallados, self._i = [], -1
        aguja = self.query_one(Input).value.lower()
        if aguja:
            for panel in self._paneles():
                texto = getattr(panel, "texto_rico", None)
                if texto is None:
                    continue
                self._limpios[panel] = texto
                plano, i = texto.plain.lower(), -1
                while (i := plano.find(aguja, i + 1)) != -1:
                    self._hallados.append((panel, i))
        self.siguiente()

    def siguiente(self) -> None:
        aguja = self.query_one(Input).value
        cuenta = self.query_one(".bus-cuenta", Static)
        if not self._hallados:
            cuenta.update(Text("sin resultados" if aguja else "", style=P.peligro))
            return
        self._i = (self._i + 1) % len(self._hallados)
        cuenta.update(Text(f"{self._i + 1} de {len(self._hallados)} · enter siguiente "
                           f"· esc cierra", style=P.secundario))
        for panel, limpio in self._limpios.items():
            marcado = limpio.copy()
            for n, (p, i) in enumerate(self._hallados):
                if p is panel:
                    marcado.stylize(
                        f"bold {P.fondo} on {P.acento if n == self._i else P.info}",
                        i, i + len(aguja))
            panel.update(marcado)
        panel, i = self._hallados[self._i]
        scroll = panel.parent
        if isinstance(scroll, VerticalScroll) and panel.content_size.width:
            # la fila real depende de donde parte las lineas el ancho actual
            antes = Text(panel.texto_rico.plain[:i + len(aguja)])
            fila = len(antes.wrap(self.app.console, panel.content_size.width)) - 1
            scroll.scroll_to(y=max(0, fila - scroll.size.height // 2), animate=False)

    def on_input_changed(self, ev: Input.Changed) -> None:
        ev.stop()
        self.buscar()

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        ev.stop()
        self.siguiente()


class Panel(Static):
    """Un Static que recuerda su texto, para poder buscar en el."""

    texto_rico: Text | None = None

    def poner(self, texto: Text) -> None:
        self.texto_rico = texto
        self.update(texto)
