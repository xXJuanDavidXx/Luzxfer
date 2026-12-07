"""Preguntar antes de algo que no se puede deshacer."""
from __future__ import annotations

from rich.text import Text
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical
from textual.screen import ModalScreen
from textual.widgets import Static

from ..paleta import P


class ConfirmarScreen(ModalScreen[bool]):
    BINDINGS = [Binding("enter", "responder(True)", "si"),
                Binding("escape", "responder(False)", "no")]

    def __init__(self, pregunta: str, accion: str):
        super().__init__()
        self.pregunta, self.accion = pregunta, accion

    def compose(self) -> ComposeResult:
        with Vertical(id="conf-caja"):
            yield Static(Text.assemble(
                (f"{self.pregunta}\n\n", P.texto),
                (f"enter {self.accion}", f"bold {P.peligro}"),
                ("   ·   esc cancela", P.secundario)))

    def action_responder(self, si: bool) -> None:
        self.dismiss(si)
