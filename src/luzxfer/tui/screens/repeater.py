"""Repeater con pestañas: peticiones crudas que sobreviven a cerrar.

Una peticion que has pasado veinte minutos afinando es exactamente lo
que no se puede perder al cerrar una pantalla. La ultima respuesta
tampoco: volver a pedirla es volver a disparar, y con un token de un solo
uso ya no sale lo mismo.
"""
from __future__ import annotations

from rich.text import Text
from textual import work
from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.screen import ModalScreen
from textual.widgets import Button, Static, TabbedContent, TabPane, TextArea

from ...core.models import Flow
from ...core.tools import cuerpo as fmt
from ...core.tools import repeater
from ...core.tools.cuerpo import es_texto
from ..paleta import P, cabeza
from ..resaltado import colorear
from ..widgets import Buscador, Panel
from .nota import NotaScreen

MAX_SALTOS = 5

AVISO_BINARIO = (
    "El cuerpo es binario y el editor solo muestra texto: los bytes que no lo "
    "son aparecen como \ufffd y se envian asi. Enviar no se bloquea, pero lo "
    "que viaje no sera el original."
)


def cuerpo_no_es_texto(crudo: str) -> bool:
    """Si el cuerpo del texto del editor ya no se puede tratar como texto.

    El editor recibe `str`, y un byte invalido se convirtio en U+FFFD al
    cargarlo: es la huella que queda. Un NUL tampoco es texto, aunque el
    editor lo conserve. Se mira lo que hay en el editor y no la peticion de
    origen porque una pestaña recuperada del disco ya no la tiene.
    """
    cuerpo = crudo.partition("\r\n\r\n")[2] or crudo.partition("\n\n")[2]
    return "\ufffd" in cuerpo or not es_texto(cuerpo.encode("utf-8", "replace"))


def titulo_de(crudo: str) -> str:
    """Un nombre corto para la pestaña: metodo y ruta."""
    primera = crudo.splitlines()[0] if crudo.strip() else "?"
    partes = primera.split()
    metodo = partes[0] if partes else "?"
    ruta = partes[1] if len(partes) > 1 else "/"
    if len(ruta) > 24:
        ruta = ruta[:23] + "…"
    return f"{metodo} {ruta}"


class RepeaterScreen(ModalScreen):
    BINDINGS = [
        Binding("escape", "cerrar", "cerrar"),
        Binding("ctrl+s", "enviar", "enviar", priority=True),
        Binding("ctrl+w", "cerrar_pestana", "cerrar pestaña", priority=True),
        Binding("f3", "buscar", "buscar en la respuesta", priority=True),
        Binding("f2", "renombrar", "renombrar pestaña", priority=True),
        Binding("ctrl+f", "formatear", "formatear JSON", priority=True),
        Binding("ctrl+r", "alternar_saltos", "seguir redirecciones",
                priority=True),
    ]

    def __init__(self, store, nuevo: Flow | None = None):
        super().__init__()
        self.store = store
        self.nuevo = nuevo
        self.seguir = 0
        self._enviando: set[int] = set()

    # ------------------------------------------------------------------
    def compose(self) -> ComposeResult:
        with Vertical(id="rep-caja"):
            yield Static("", id="rep-titulo")
            yield Static("", id="rep-aviso")
            yield TabbedContent(id="rep-tabs")
            yield Buscador(self._panel_activo, id="rep-buscador")
            with Horizontal(id="rep-barra"):
                yield Button("enviar", variant="primary", id="rep-enviar")
                yield Button("formatear JSON", id="rep-formatear")
                yield Button("renombrar", id="rep-renombrar")
                yield Button("cerrar pestaña", id="rep-cerrar-pestana")
                yield Button("salir", id="rep-cerrar")

    def on_mount(self) -> None:
        # guardada: si sales antes de que conteste el servidor, la pantalla
        # ya no esta montada cuando llega la respuesta
        self._la_app = self.app
        if self.nuevo is not None:
            crudo = self.nuevo.request.raw()
            self.store.add_repeticion(
                titulo_de(crudo), crudo,
                self.nuevo.request.url.startswith("https://"))
        for fila in self.store.list_repeticiones():
            self._anadir_pane(fila)
        self._pintar_titulo()
        self._pintar_aviso()
        ed = self.editor_actual()
        if ed is not None:
            ed.focus()

    def _pintar_aviso(self) -> None:
        """Visible mientras el editor tenga un cuerpo que no es texto.

        No es un `notify`: se va a los pocos segundos y el analista puede
        estar mirando otra cosa. Tampoco bloquea el envio (regla 4).
        """
        aviso = self.query_one("#rep-aviso", Static)
        ed = self.editor_actual()
        malo = ed is not None and cuerpo_no_es_texto(ed.text)
        aviso.update(Text(AVISO_BINARIO, style=P.peligro) if malo else "")
        aviso.display = malo

    def on_text_area_changed(self, _ev: TextArea.Changed) -> None:
        self._pintar_aviso()

    def on_tabbed_content_tab_activated(self, _ev: TabbedContent.TabActivated) -> None:
        self.query_one("#rep-buscador", Buscador).olvidar()
        self._pintar_aviso()

    def _anadir_pane(self, fila: dict) -> None:
        rid = fila["id"]
        tabs = self.query_one("#rep-tabs", TabbedContent)
        pane = TabPane(fila["titulo"] or f"#{rid}", id=f"rep-{rid}")
        tabs.add_pane(pane)
        # las clases son lo que engancha con la hoja de estilos: el id
        # lleva el numero de pestaña, asi que un selector por id solo
        # vale para una. Cuando el repeater paso a pestañas, el CSS se
        # quedo apuntando a #rep-editor y companiia y dejo de aplicarse
        # a nada, que es por lo que la respuesta salia cortada.
        pane.mount(TextArea(fila["crudo"], id=f"ed-{rid}", soft_wrap=True,
                            classes="rep-editor"))
        salida = Panel("", id=f"out-{rid}", classes="rep-salida")
        salida.poner(self._respuesta_guardada(fila))
        pane.mount(VerticalScroll(
            salida,
            id=f"scroll-{rid}", classes="rep-scroll"))
        tabs.active = f"rep-{rid}"

    def _respuesta_guardada(self, fila: dict) -> Text:
        if not fila["flujo_id"]:
            return Text("")
        flujo = self.store.get_flow(fila["flujo_id"])
        if flujo is None:
            return Text("la ultima respuesta ya no esta en el historial",
                        style=P.tenue)
        return self._texto_respuesta(flujo)

    def _pintar_titulo(self) -> None:
        n = len(self.pestanas())
        saltos = f"  ·  siguiendo {self.seguir} saltos" if self.seguir else ""
        self.query_one("#rep-titulo", Static).update(
            Text.assemble(
                ("repeater", f"bold {P.acento}"),
                (f"  ·  {n} pestaña{'' if n == 1 else 's'}", P.secundario),
                (saltos, P.info),
                # `tab` va primero a proposito: sin saberlo, una
                # respuesta mas alta que el panel parece cortada, porque
                # el foco se queda en el editor y no hay forma de
                # desplazarla
                ("   tab respuesta · ctrl+s enviar · f3 buscar · f2 renombrar · "
                 "ctrl+w cerrar pestaña · ctrl+f JSON · ctrl+r redirecciones · "
                 "esc salir", P.tenue),
            )
        )

    # ------------------------------------------------------- acceso
    def pestanas(self) -> list[int]:
        return [int(p.id.split("-")[1])
                for p in self.query(TabPane) if p.id and p.id.startswith("rep-")]

    def editores(self) -> list[TextArea]:
        return list(self.query(TextArea))

    def _activa(self) -> int | None:
        act = self.query_one("#rep-tabs", TabbedContent).active
        return int(act.split("-")[1]) if act else None

    def editor_actual(self) -> TextArea | None:
        rid = self._activa()
        return self.query_one(f"#ed-{rid}", TextArea) if rid else None

    def salida_actual(self) -> Static | None:
        rid = self._activa()
        return self.query_one(f"#out-{rid}", Static) if rid else None

    # ------------------------------------------------------- acciones
    def action_alternar_saltos(self) -> None:
        self.seguir = 0 if self.seguir else MAX_SALTOS
        self._pintar_titulo()

    def action_cerrar_pestana(self) -> None:
        rid = self._activa()
        if rid is None:
            return
        self.store.borrar_repeticion(rid)
        self.query_one("#rep-tabs", TabbedContent).remove_pane(f"rep-{rid}")
        if not self.store.list_repeticiones():
            # sin pestañas no hay repeater que enseñar
            self.dismiss()
            return
        self._pintar_titulo()

    def _panel_activo(self) -> list[Panel]:
        salida = self.salida_actual()
        return [salida] if salida is not None else []

    def action_buscar(self) -> None:
        self.query_one("#rep-buscador", Buscador).abrir()

    def action_renombrar(self) -> None:
        rid = self._activa()
        if rid is None:
            return
        actual = next(f["titulo"] for f in self.store.list_repeticiones()
                      if f["id"] == rid)

        def guardar(titulo: str | None) -> None:
            if titulo is None or not titulo.strip():
                return
            self.store.set_titulo_repeticion(rid, titulo.strip())
            self.query_one("#rep-tabs", TabbedContent).get_tab(
                f"rep-{rid}").label = Text(titulo.strip())

        self.app.push_screen(NotaScreen(actual, titulo="nombre de la pestaña",
                                        ejemplo="login admin…"), guardar)

    def action_enviar(self) -> None:
        rid = self._activa()
        ed = self.editor_actual()
        if rid is None or ed is None or rid in self._enviando:
            return
        crudo = ed.text
        salida = self.salida_actual()
        try:
            repeater.parse_raw(crudo)       # validar antes de lanzar el hilo
        except repeater.ErrorPeticion as e:
            salida.update(Text(f"peticion invalida\n\n{e}", style=P.peligro))
            return
        # avisar de HTTP/2 pero no bloquear: la ultima palabra es del
        # analista, y un 400 por la version no deberia parecer un misterio
        aviso = repeater.aviso_http2(crudo)
        if aviso:
            self.notify(aviso, severity="warning", timeout=6)
        # lo editado se guarda al enviar: si cierras despues, sigue ahi
        self.store.set_repeticion(rid, crudo)
        self._enviando.add(rid)
        salida.update(Text("enviando…", style=f"italic {P.acento}"))
        self._enviar_en_hilo(rid, crudo)

    @work(thread=True, exclusive=False)
    def _enviar_en_hilo(self, rid: int, crudo: str) -> None:
        """La red fuera del hilo de la interfaz: un objetivo lento no
        puede congelar la TUI hasta el timeout."""
        tls = None
        for fila in self.store.list_repeticiones():
            if fila["id"] == rid:
                tls = bool(fila["tls"])
                break
        try:
            flujo = repeater.send_raw(crudo, tls=tls, seguir=self.seguir)
        except repeater.ErrorPeticion as e:
            self._la_app.call_from_thread(self._mostrar_error, rid,
                                          f"peticion invalida\n\n{e}")
            return
        self._la_app.call_from_thread(self._mostrar, rid, flujo)

    def _mostrar_error(self, rid: int, texto: str) -> None:
        self._enviando.discard(rid)
        try:
            self.query_one(f"#out-{rid}", Static).update(
                Text(texto, style=P.peligro))
        except Exception:
            pass                        # la pestaña se cerro mientras tanto

    def _mostrar(self, rid: int, flujo: Flow) -> None:
        app = self._la_app
        self._enviando.discard(rid)
        # el flujo del repeater entra al historial y pasa por el detector:
        # es evidencia, igual que el trafico del proxy. Antes de pintar, para
        # que salir a mitad no la pierda
        if hasattr(app, "_ingresar"):
            app._ingresar(flujo)
        if flujo.id is not None:
            self.store.set_respuesta_repeticion(rid, flujo.id)
        texto = self._texto_respuesta(flujo)
        # se busca en todas las pantallas: pudo cerrarse y volver a abrirse
        # mientras el servidor contestaba
        for pantalla in app.screen_stack:
            for salida in pantalla.query(f"#out-{rid}").results(Panel):
                salida.poner(texto)
                pantalla.query_one("#rep-buscador", Buscador).olvidar()

    def _texto_respuesta(self, flujo: Flow) -> Text:
        if flujo.error or flujo.response is None:
            return Text(f"error de red\n\n{flujo.error}", style=P.peligro)

        r = flujo.response
        color = {2: P.bien, 3: P.info, 4: P.acento, 5: P.peligro}.get(
            r.status // 100, P.texto)
        texto, nota = fmt.presentar(r.decoded_body(), r.content_type,
                                    bonito=getattr(self._la_app, "cuerpo_bonito", True))
        enc = f"  ({r.encoding} sin decodificar)" if r.sin_decodificar() else ""
        partes = [
            (f"{r.status} {r.reason}", f"bold {color}"),
            (f"   {flujo.duration_ms}ms   {len(r.body)} bytes{enc}\n", P.secundario),
        ]
        if flujo.saltos:
            # por donde paso importa tanto como donde acabo
            partes.append((f"paso por: {' → '.join(flujo.saltos)}\n", P.info))
        partes += [("\n", P.cuerpo), *cabeza(r.raw_headers()), ("\n\n", P.cuerpo)]
        if nota:
            partes.append((f"— {nota}\n\n", P.info))
        partes += colorear(texto, r.content_type, r.decoded_body())
        return Text.assemble(*partes)

    def action_formatear(self) -> None:
        ed = self.editor_actual()
        if ed is None:
            return
        nuevo, nota = fmt.formatear_cuerpo_crudo(ed.text)
        if nuevo != ed.text:
            ed.text = nuevo
        self.notify(nota, timeout=4)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        if ev.button.id == "rep-enviar":
            self.action_enviar()
        elif ev.button.id == "rep-formatear":
            self.action_formatear()
        elif ev.button.id == "rep-renombrar":
            self.action_renombrar()
        elif ev.button.id == "rep-cerrar-pestana":
            self.action_cerrar_pestana()
        elif ev.button.id == "rep-cerrar":
            self.action_cerrar()

    def action_cerrar(self) -> None:
        for ed in self.editores():      # todas, no solo la que se ve
            self.store.set_repeticion(int(ed.id.split("-")[1]), ed.text)
        self.dismiss()
