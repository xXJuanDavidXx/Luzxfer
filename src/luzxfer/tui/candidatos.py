"""La tabla de candidatos."""
from __future__ import annotations

from rich.text import Text
from textual.widgets import DataTable

from ..core.models import Finding
from .formato import pinta_tipo
from .paleta import P


class Candidatos(DataTable):
    def __init__(self, **kw):
        super().__init__(cursor_type="row", **kw)

    def preparar(self) -> None:
        self._col_ok = self.add_column("ok", width=3)
        self.add_column("tipo", width=10)
        self._col_veces = self.add_column("veces", width=5)
        # sin ancho fijo: una URL recortada hace que avisos distintos
        # parezcan el mismo repetido
        self.add_column("donde")
        self.add_column("detalle")
        self.add_column("wstg")

    @staticmethod
    def _ok(confirmado: bool) -> Text:
        return Text("✓" if confirmado else "", style=f"bold {P.bien}")

    def agregar(self, h: Finding) -> None:
        self.add_row(
            self._ok(h.confirmed), pinta_tipo(h.kind), self._veces(h),
            Text(h.url, style=P.secundario), Text(h.detail, style=P.texto),
            Text(", ".join(h.wstg), style=P.bien),
            # la clave es el id: sin ella no se sabe cual se confirma
            key=str(h.id) if h.id is not None else None,
        )

    @staticmethod
    def _veces(h: Finding) -> Text:
        return Text(str(h.veces), style=P.secundario)

    def repetido(self, h: Finding) -> None:
        """Se volvio a ver. Puede no estar en la tabla, por el filtro."""
        if str(h.id) in self.rows:
            self.update_cell(str(h.id), self._col_veces, self._veces(h))

    def confirmar(self, hid: int, confirmado: bool) -> None:
        self.update_cell(str(hid), self._col_ok, self._ok(confirmado))

    @property
    def elegido(self) -> int | None:
        if not self.row_count:
            return None
        valor = self.coordinate_to_cell_key((self.cursor_row, 0)).row_key.value
        return int(valor) if valor else None
