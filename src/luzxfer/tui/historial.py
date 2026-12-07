"""La tabla del historial: filas, orden y seguir el trafico.

No sabe de alcance, filtros ni almacen: la App decide que flujos entran y
esto se ocupa de ensenarlos sin que la seleccion salte.
"""
from __future__ import annotations

from rich.text import Text
from textual.widgets import DataTable

from ..core.models import Flow
from .formato import pinta_estado, pinta_metodo, tamano_legible
from .paleta import P

# columna -> (indice en los datos de orden, aviso). Siempre de mayor a menor:
# lo que se busca es el 500, lo grande o lo lento.
ORDENES = {
    "cod": (0, "por codigo, mayor primero"),
    "tam": (1, "por tamaño, mayor primero"),
    "ms": (2, "por tiempo, mas lento primero"),
}


class Historial(DataTable):
    def __init__(self, **kw):
        super().__init__(cursor_type="row", zebra_stripes=False, **kw)
        self.orden = ""                 # "" = orden de llegada
        self._datos: dict[int, tuple[int, int, int]] = {}
        self._reorden_pendiente = False
        self._siguiendo = True
        self._salto_pendiente = False

    def preparar(self) -> None:
        self._col_id = self.add_column("#", width=6)
        self.add_column("met", width=7)
        self._cols = {"cod": self.add_column("cod", width=5)}
        self.add_column("host", width=22)
        self.add_column("ruta")
        self._cols["tam"] = self.add_column("tam", width=8)
        self._cols["ms"] = self.add_column("ms", width=6)

    # --------------------------------------------------------------- filas
    @staticmethod
    def _marca(f: Flow) -> Text:
        return Text(f"{'●' if f.marked else ''}{f.id}",
                    style=P.acento if f.marked else P.secundario)

    def _fila(self, f: Flow) -> None:
        self._datos[f.id] = (f.status or 0, f.size, f.duration_ms)
        self.add_row(
            self._marca(f),
            pinta_metodo(f.request.method),
            pinta_estado(f.status, f.error),
            Text(f.request.host or "—", style=P.atenuado),
            Text(f.request.path, style=P.texto),
            Text(tamano_legible(f.size), style=P.secundario),
            Text(str(f.duration_ms), style=P.secundario),
            key=str(f.id),
        )

    def cargar(self, flujos: list[Flow], elegido: int | None) -> None:
        """Reconstruccion completa. Restaura la seleccion por id, no por
        indice; si quedo fuera del filtro, va al ultimo."""
        self.clear()
        self._datos.clear()
        for f in flujos:
            self._fila(f)
        if self.orden:
            self._reordenar()
        if self.row_count and not (elegido is not None and self.ir_a(elegido)):
            self.move_cursor(row=self.row_count - 1)

    def agregar(self, f: Flow) -> None:
        """Entra un flujo nuevo, sin reconstruir nada."""
        self._fila(f)
        if self.orden:
            # agrupado: reordenar en cada peticion haria que el coste
            # creciera con el historial
            if not self._reorden_pendiente:
                self._reorden_pendiente = True
                self.set_timer(0.5, self._reordenar)
        elif self._siguiendo:
            self._seguir_al_final()

    def remarcar(self, f: Flow) -> None:
        if str(f.id) in self.rows:      # puede no estar, por el filtro
            self.update_cell(str(f.id), self._col_id, self._marca(f))

    def ir_a(self, fid: int) -> bool:
        """Lleva el cursor a ese flujo. False si no esta en la tabla."""
        if str(fid) not in self.rows:
            return False
        self.move_cursor(row=self.get_row_index(str(fid)))
        return True

    # -------------------------------------------------- seguir el trafico
    def _seguir_al_final(self) -> None:
        """Lleva el cursor al ultimo flujo, agrupando los saltos.

        move_cursor cuesta en proporcion al tamanio de la tabla —medido,
        el 94 % del tiempo de ingerir un flujo con 2000 dentro—, asi que
        hacerlo en cada peticion hace que el coste por flujo crezca con
        el historial. A trescientos flujos por segundo nadie distingue
        veinte saltos de trescientos.

        Se agrupa por ciclo de refresco y no por reloj: con un umbral de
        milisegundos el comportamiento depende de lo rapido que vaya la
        maquina, y en los tests eso es un fallo intermitente.
        """
        if self._salto_pendiente:
            return                      # ya hay un salto encolado
        self._salto_pendiente = True
        self.call_after_refresh(self._saltar)

    def _saltar(self) -> None:
        # no se vuelve a mirar _siguiendo: la decision se tomo al encolar.
        # Durante una rafaga el cursor va por detras, asi que preguntarlo
        # aqui siempre diria que no
        self._salto_pendiente = False
        if self.row_count:
            self.move_cursor(row=self.row_count - 1)

    def on_data_table_row_highlighted(self, _ev: DataTable.RowHighlighted) -> None:
        # Con un salto encolado el cursor va por detras a proposito, y
        # anadir filas tambien dispara este evento: recalcular aqui apagaba
        # el seguimiento a mitad de rafaga, que es cuando mas falta hace
        if not self._salto_pendiente:
            self._siguiendo = not self.orden and self.cursor_row >= self.row_count - 1

    # --------------------------------------------------------------- orden
    def siguiente_orden(self) -> None:
        ordenes = ["", *ORDENES]
        self.ordenar_por(ordenes[(ordenes.index(self.orden) + 1) % len(ordenes)])

    def on_data_table_header_selected(self, ev: DataTable.HeaderSelected) -> None:
        col = next((n for n, k in self._cols.items() if k == ev.column_key), "")
        self.ordenar_por("" if col == self.orden else col)

    def ordenar_por(self, col: str) -> None:
        self.orden = col
        for nombre, clave in self._cols.items():
            self.columns[clave].label = Text(f"{nombre}▼" if nombre == col else nombre)
        self._reordenar()
        self.notify(ORDENES[col][1] if col else "en orden de llegada", timeout=2)

    def _reordenar(self) -> None:
        self._reorden_pendiente = False
        if not self.row_count:
            return
        elegido = int(self.coordinate_to_cell_key((self.cursor_row, 0)).row_key.value)
        i = ORDENES[self.orden][0] if self.orden else None

        def clave(celda: Text) -> tuple[int, int]:
            fid = int(celda.plain.lstrip("●"))
            return (0, fid) if i is None else (-self._datos[fid][i], fid)

        self.sort(self._col_id, key=clave)
        self.ir_a(elegido)
