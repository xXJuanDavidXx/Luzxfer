"""La aplicacion. Historial, detalle, filtros y repeater."""
from __future__ import annotations

import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from rich.markup import escape
from rich.text import Text
from textual import work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.events import Resize
from textual.widgets import (
    Button,
    DataTable,
    Footer,
    Input,
    Static,
    TabbedContent,
    TabPane,
)

from ..core import plugins as plug
from ..core import sesiones
from ..core.engine import Builtin, mitm, puerto_libre
from ..core.models import Flow
from ..core.store import Store
from ..core.tools import alcance as alc
from ..core.tools import cuerpo, dast, detector, intercepta, sitemap
from . import paleta, resaltado, teclas
from .paleta import P
from .screens.alcance import AlcanceScreen, sugerencia_desde
from .screens.ayuda import AyudaScreen
from .screens.cobertura import CoberturaScreen
from .screens.codec import ConversorScreen
from .screens.comparar import CompararScreen
from .screens.exportar import ExportarScreen
from .screens.intercepta import InterceptaScreen
from .screens.intruder import IntruderScreen
from .screens.nota import NotaScreen
from .screens.repeater import RepeaterScreen
from .screens.sesiones import SesionesScreen
from .screens.sitemap import SitemapScreen
from .widgets import Buscador, Divisor, Panel

# Cuantos flujos se pintan en la tabla al reconstruirla. No es un limite
# del almacen: el historial completo sigue en la sesion y se puede filtrar
# para llegar a el. Existe porque pintar decenas de miles de filas de golpe
# cuesta, y cuando recorta se dice en la barra de estado.
LIMITE_TABLA = 5000

COLOR_ESTADO = {2: P.bien, 3: P.info, 4: P.acento, 5: P.peligro}
COLOR_METODO = {
    "GET": P.info, "POST": P.acento, "PUT": P.especial,
    "DELETE": P.peligro, "PATCH": P.claro,
}


def pinta_estado(status: int | None, error: str = "") -> Text:
    if status is None:
        return Text("ERR" if error else "—", style=P.peligro if error else P.tenue)
    return Text(str(status), style=f"bold {COLOR_ESTADO.get(status // 100, '{P.texto}')}")


def pinta_metodo(metodo: str) -> Text:
    return Text(metodo, style=f"bold {COLOR_METODO.get(metodo, '{P.atenuado}')}")


def tamano_legible(n: int) -> str:
    if n < 1024:
        return f"{n}B"
    if n < 1024 * 1024:
        return f"{n / 1024:.1f}K"
    return f"{n / 1048576:.1f}M"


# Comprobado con los dos navegadores: sin esto, lo local no llega al proxy y
# parece que la interceptacion no funciona.
AVISO_LOOPBACK = (
    "los navegadores no mandan localhost por el proxy.\n"
    "Firefox: about:config, network.proxy.allow_hijacking_localhost = true\n"
    "Chrome o Brave: arrancalo con --proxy-bypass-list='<-loopback>'")


class LuzxferApp(App):
    """Proxy de interceptacion y banco de trabajo, en la terminal."""

    CSS_PATH = Path(__file__).parent / "styles.tcss"

    def get_css_variables(self) -> dict[str, str]:
        """Expone la paleta a la hoja de estilos como $lx-nombre.

        Sin esto el tema cambiaria los colores del codigo pero no los de
        la hoja, y quedaria un claro con el fondo negro: peor que no
        tener temas."""
        from dataclasses import fields
        propias = {f"lx-{f.name}": getattr(P, f.name)
                   for f in fields(paleta.Paleta)}
        return {**super().get_css_variables(), **propias}
    TITLE = "luzxfer"

    # El pie solo puede pintar una fila, y Textual descarta en silencio
    # lo que no cabe: con veinte atajos a ochenta columnas se veian
    # siete, y las funciones que mas costaron eran las invisibles. Asi
    # que en el pie se queda lo que se usa a diario, y `?` abre la lista
    # completa. Todos siguen activos y todos siguen siendo
    # configurables: `show` decide que se pinta, no que funciona.
    BINDINGS = [
        Binding("question_mark", "ayuda", "teclas", id="ayuda"),
        Binding("r", "repeater", "repeater", id="repeater"),
        Binding("R", "repeater_enviar", "enviar al repeater",
                show=False, id="repeater_enviar"),
        Binding("x", "interceptar", "interceptar", id="interceptar"),
        Binding("slash", "buscar", "buscar", id="buscar"),
        Binding("w", "cobertura", "cobertura", id="cobertura"),
        Binding("q", "quit", "salir", id="salir"),

        # activos, pero fuera del pie: se descubren con `?`
        Binding("s", "sesiones", "cambiar de sesion",
                show=False, id="sesiones"),
        Binding("i", "intruder", "intruder", show=False, id="intruder"),
        Binding("a", "alcance", "alcance", show=False, id="alcance"),
        Binding("o", "solo_alcance", "ver solo el alcance / todo",
                show=False, id="solo_alcance"),
        Binding("e", "mapa", "mapa del sitio", show=False, id="mapa"),
        Binding("b", "barrido", "barrido activo (DAST)",
                show=False, id="barrido"),
        Binding("f", "foco_filtro", "filtrar el historial",
                show=False, id="foco_filtro"),
        Binding("d", "conversor", "conversor", show=False, id="conversor"),
        Binding("y", "comparar", "comparar los dos marcados",
                show=False, id="comparar"),
        Binding("u", "exportar", "exportar: curl o crudo",
                show=False, id="exportar"),
        Binding("m", "marcar", "marcar", show=False, id="marcar"),
        Binding("n", "nota", "nota", show=False, id="nota"),
        Binding("v", "confirmar", "confirmar un candidato",
                show=False, id="confirmar"),
        Binding("t", "vista", "cambiar de vista", show=False, id="vista"),
        Binding("p", "cuerpo", "crudo / bonito", show=False, id="cuerpo"),
        Binding("c", "limpiar", "limpiar el filtro", show=False, id="limpiar"),
        Binding("f3", "buscar_panel", "buscar en la respuesta",
                show=False, id="buscar_panel"),
        Binding("z", "ampliar", "ampliar detalle / historial / normal",
                show=False, id="ampliar"),
        Binding("plus", "reparto('alto', 5)", "detalle mas alto",
                show=False, id="mas_alto"),
        Binding("minus", "reparto('alto', -5)", "detalle mas bajo",
                show=False, id="menos_alto"),
        Binding("greater_than_sign", "reparto('ancho', 5)",
                "panel izquierdo mas ancho", show=False, id="mas_ancho"),
        Binding("less_than_sign", "reparto('ancho', -5)",
                "panel izquierdo mas estrecho", show=False, id="menos_ancho"),
        Binding("O", "ordenar", "ordenar el historial", show=False, id="ordenar"),
        Binding("g", "arriba", "al principio", show=False, id="arriba"),
        Binding("G", "abajo", "al final", show=False, id="abajo"),
        Binding("j", "cursor_abajo", "bajar", show=False, id="cursor_abajo"),
        Binding("k", "cursor_arriba", "subir", show=False, id="cursor_arriba"),
        Binding("escape", "quitar_foco", "quitar el foco",
                show=False, id="quitar_foco"),
    ]

    def __init__(
        self,
        *,
        db: str = ":memory:",
        sesion: str = "",
        host: str = "127.0.0.1",
        port: int = 8080,
        upstream: str | None = None,
        arrancar_motor: bool = True,
        motor: str = "integrado",
        cargar_plugins: bool = True,
        filtrar_encoding: bool = True,
        filtrar_cache: bool = True,
    ):
        super().__init__()
        self.register_theme(paleta.tema())
        self.theme = "luzxfer"
        self.filtrar_encoding = filtrar_encoding
        self.filtrar_cache = filtrar_cache
        self.store = Store(db)
        self.sesion = sesion
        if sesion:
            # en el encabezado, para no confundir dos sesiones abiertas a la vez
            self.sub_title = sesion
        self.host_proxy = host
        self.port_proxy = port
        self.upstream = upstream
        self.arrancar_motor = arrancar_motor
        self.motor = motor
        # un plugin es codigo de terceros corriendo con tus
        # privilegios: se carga, pero se ve que se cargo
        self.plugins = plug.Registro()
        self._errores_plugins: list[str] = []
        self._fallos_avisados = 0
        self._avisos_teclas: list[str] = []
        self._siguiendo = True
        self._pendiente_final = False
        if cargar_plugins:
            self.plugins, self._errores_plugins = plug.cargar(
                sesiones.dir_datos() / "plugins")
        self.engine: Builtin | None = None
        self._flujo_actual: Flow | None = None
        self._filtro = ""
        # el filtro mira solo la URL y es barato; la busqueda
        # mira dentro de todo y cuesta, asi que se pide aparte
        self.busqueda_profunda = False
        self.vista_combinada = False
        self.cuerpo_bonito = True

        # Los atajos se remapean con el mecanismo de Textual, que
        # regenera el pie solo: asi la ayuda no puede quedarse diciendo
        # la tecla de antes. Lo que no se entiende se ignora y se avisa,
        # porque quedarse sin poder salir del programa por un dedazo en
        # un archivo de texto seria el peor resultado posible.
        mapa, self._avisos_teclas = teclas.leer()
        if mapa:
            self.set_keymap(mapa)
        self.alcance = alc.Alcance([])
        self.solo_alcance = False
        # apagada de salida: encenderla sola seria colgarle el
        # navegador a alguien que no lo pidio
        self.interceptor = intercepta.Interceptor(
            self._detenida_desde_hilo,
            # con alcance, lo demas pasa de largo: si no, la telemetria del
            # navegador llena la cola y tapa la peticion que esperas
            interesa=lambda url: (not self.alcance.configurado
                                  or self.alcance.dentro(url)))
        # reparto de la pantalla, en % del panel de detalle y del izquierdo
        self._reparto = {"alto": 50, "ancho": 50, "candidatos": 60}
        self._ampliado = ""
        self._orden = ""
        self._orden_datos: dict[int, tuple[int, int, int]] = {}
        self._orden_pendiente = False
        self._escaneo: dast.Escaneo | None = None
        self._barrido_avisado = False
        # cuantos flujos perdidos se han avisado ya: el contador de la
        # barra se queda, pero el aviso con el motivo no puede repetirse
        # en cada refresco o tapa la pantalla
        self._perdidos_avisados = 0

    # ------------------------------------------------------------------
    def on_resize(self, ev: Resize) -> None:
        # las clases van en la App para que valgan en cualquier ventana
        self.set_class(ev.size.width < 100 or ev.size.height < 30, "-compacta")
        self.set_class(ev.size.width >= 110, "-ancha")

    def compose(self) -> ComposeResult:
        # el estado en su propia linea: compartiendola con el filtro lo
        # dejaba en dos letras en cuanto habia algo que avisar
        yield Static("", id="estado")
        with Horizontal(id="barra"):
            yield Input(placeholder="filtrar por url…  (f)", id="filtro")
            yield Button("vista: separadas", id="btn-vista")
        yield DataTable(id="flujos", cursor_type="row", zebra_stripes=False)
        yield Divisor(id="div-alto")
        with TabbedContent(id="detalle"):
            with TabPane("peticion", id="tab-req"):
                with VerticalScroll(classes="panel"):
                    yield Panel("", id="panel-req")
            with TabPane("respuesta", id="tab-resp"):
                with VerticalScroll(classes="panel"):
                    yield Panel("", id="panel-resp")
            # las cuatro pestanas existen siempre y el modo solo cambia
            # cuales se ven: nada se reconstruye al alternar, y candidatos
            # sigue alcanzable en los dos modos
            with TabPane("peticion + respuesta", id="tab-ambos"):
                with Horizontal(id="ambos"):
                    with VerticalScroll(classes="panel mitad"):
                        yield Panel("", id="ambos-req")
                    yield Divisor(vertical=True, id="div-ancho")
                    with VerticalScroll(classes="panel mitad"):
                        yield Panel("", id="ambos-resp")
            with TabPane("candidatos", id="tab-hall"):
                with Horizontal(id="hall-caja"):
                    yield DataTable(id="hallazgos", cursor_type="row")
                    yield Divisor(vertical=True, id="div-candidatos")
                    with VerticalScroll(id="hall-panel"):
                        yield Static("", id="hall-detalle")
        yield Buscador(self._paneles_visibles, id="buscador")
        yield Footer(show_command_palette=False)

    # ------------------------------------------------------------------
    def on_mount(self) -> None:
        tabla = self.query_one("#flujos", DataTable)
        self._col_id = tabla.add_column("#", width=6)
        tabla.add_column("met", width=7)
        self._cols = {"cod": tabla.add_column("cod", width=5)}
        tabla.add_column("host", width=22)
        tabla.add_column("ruta")
        self._cols["tam"] = tabla.add_column("tam", width=8)
        self._cols["ms"] = tabla.add_column("ms", width=6)
        tabla.focus()

        hall = self.query_one("#hallazgos", DataTable)
        self._col_ok = hall.add_column("ok", width=3)
        hall.add_column("tipo", width=10)
        # sin ancho fijo: una URL recortada hace que avisos distintos
        # parezcan el mismo repetido
        hall.add_column("donde")
        hall.add_column("detalle")
        hall.add_column("wstg")

        self._mostrar_vacio()
        # el alcance antes que la tabla: al reves, una sesion reabierta
        # decia «solo alcance» en la barra y ensenaba todo
        self.alcance, _ = alc.Alcance.desde_texto_tolerante(
            self.store.get_meta("alcance"))
        self.solo_alcance = self.store.get_meta("solo_alcance") == "si"
        self.refrescar_tabla()
        # la vista se lee aqui y no en __init__: ahi los widgets no existen
        # juntas si cabe; en una terminal estrecha, dos columnas de 40 se
        # leen peor que una pestaña
        vista = self.store.get_meta("vista") or (
            "juntas" if self.size.width >= 100 else "separadas")
        self._aplicar_vista(vista == "juntas")
        for eje, defecto in list(self._reparto.items()):
            guardado = self.store.get_meta(f"reparto_{eje}", str(defecto))
            self._reparto[eje] = int(guardado) if guardado.isdigit() else defecto
        self._aplicar_reparto()
        self.cuerpo_bonito = self.store.get_meta("cuerpo", "bonito") != "crudo"

        for aviso in self._avisos_teclas:
            self.notify(aviso, title="atajos",
                        severity="warning", timeout=12)
        for err in self._errores_plugins:
            self.notify(err, title="plugin con problemas",
                        severity="error", timeout=12)

        if self.arrancar_motor:
            self.arrancar()
        self.actualizar_estado()

    def _mostrar_vacio(self) -> None:
        if self.store.count_flows():
            vacio = Text("Selecciona un flujo de la tabla.", style=f"italic {P.tenue}")
        else:
            vacio = Text.assemble(
                ("Aun no hay trafico. Para empezar:\n\n", f"bold {P.texto}"),
                ("1  ", P.acento), ("pon el proxy del navegador en ", P.cuerpo),
                (f"{self.host_proxy}:{self.port_proxy}\n", f"bold {P.info}"),
                ("2  ", P.acento), ("navega por tu objetivo\n", P.cuerpo),
                ("3  ", P.acento), ("o", f"bold {P.acento}"),
                (" deja solo el trafico de ese objetivo\n\n", P.cuerpo),
                ("Para HTTPS, arranca con --motor mitm e instala el certificado "
                 "desde http://mitm.it\n? muestra todas las teclas", P.secundario))
        for wid in ("#panel-req", "#panel-resp", "#ambos-req", "#ambos-resp"):
            self.query_one(wid, Panel).poner(vacio)

    # ------------------------------------------------------------------
    def _aplicar_vista(self, combinada: bool) -> None:
        """Alterna entre pestanas separadas y las dos a la vez.

        Se muestra la pestana destino y se activa ANTES de esconder las
        otras: esconder la activa deja a Textual eligiendo cual queda, y
        no siempre la que uno quiere.
        """
        self.vista_combinada = combinada
        det = self.query_one("#detalle", TabbedContent)
        if combinada:
            det.show_tab("tab-ambos")
            det.active = "tab-ambos"
            det.hide_tab("tab-req")
            det.hide_tab("tab-resp")
        else:
            det.show_tab("tab-req")
            det.show_tab("tab-resp")
            det.active = "tab-req"
            det.hide_tab("tab-ambos")
        self.query_one("#btn-vista", Button).label = (
            "vista: juntas" if combinada else "vista: separadas")

    def action_cuerpo(self) -> None:
        """Alterna entre el cuerpo reorganizado y los bytes tal como
        llegaron. Un JSON indentado se lee; el crudo es la evidencia,
        y a veces el espaciado o una clave repetida son el hallazgo."""
        self.cuerpo_bonito = not self.cuerpo_bonito
        self.store.set_meta("cuerpo",
                            "bonito" if self.cuerpo_bonito else "crudo")
        if self._flujo_actual is not None:
            self._pintar_detalle(self._flujo_actual)

    def action_vista(self) -> None:
        self._aplicar_vista(not self.vista_combinada)
        self.store.set_meta("vista", "juntas" if self.vista_combinada else "separadas")
        if self._flujo_actual is not None:
            self._pintar_detalle(self._flujo_actual)

    def on_button_pressed(self, ev: Button.Pressed) -> None:
        if ev.button.id == "btn-vista":
            self.action_vista()

    # ------------------------------------------------------------------
    def arrancar(self) -> None:
        if not puerto_libre(self.host_proxy, self.port_proxy):
            self.notify(
                f"el puerto {self.port_proxy} ya esta ocupado",
                title="no se pudo arrancar el motor", severity="error", timeout=8)
            return
        # La promesa del primer commit: cambiar de motor es cambiar una
        # clase. Aqui es literalmente eso, y nada mas abajo se entera.
        clase = mitm.Mitm if self.motor == "mitm" else Builtin
        if clase is mitm.Mitm and not mitm.disponible():
            self.notify("el motor de mitmproxy no esta instalado: "
                        "pip install 'luzxfer[mitm]'",
                        title="no se pudo arrancar el motor",
                        severity="error", timeout=10)
            return
        self.engine = clase(
            self._flujo_desde_hilo,
            host=self.host_proxy, port=self.port_proxy, upstream=self.upstream,
            filtrar_encoding=self.filtrar_encoding,
            filtrar_cache=self.filtrar_cache,
            interceptor=self.interceptor,
        )
        try:
            self.engine.start()
        except RuntimeError as e:
            self.notify(str(e), title="no se pudo arrancar el motor",
                        severity="error", timeout=10)
            self.engine = None
            return
        destino = f" → {self.upstream}" if self.upstream else ""
        info = clase.info()
        self.notify(
            f"escuchando en {self.host_proxy}:{self.port_proxy}{destino}",
            title=f"motor {info.name}", timeout=4)

    def _flujo_desde_hilo(self, flujo: Flow) -> None:
        """Llamado DESDE el hilo del motor: hay que saltar al bucle de la TUI."""
        self.call_from_thread(self._ingresar, flujo)

    def _ingresar(self, flujo: Flow) -> None:
        """Entra un flujo nuevo. Incremental: no reconstruye la tabla.

        El historial va en orden ascendente, como el de Burp. Asi un flujo
        nuevo se agrega al final sin mover los indices de los anteriores, y
        lo que el analista tiene seleccionado no salta mientras llega trafico.
        """
        try:
            self.store.add_flow(flujo)
            # el flujo se guarda SIEMPRE; lo que el alcance decide es si
            # vale la pena analizarlo. Los candidatos de un CDN o de
            # analitica son ruido que entierra lo que si importa, y
            # ademas no son del cliente.
            nuevos = []
            if not self.solo_analizar_alcance or self.alcance.dentro(flujo.request.url):
                # los plugins SUMAN a los detectores de serie, no los
                # reemplazan: instalar uno no puede dejarte con menos
                candidatos = detector.analizar(flujo) + self.plugins.analizar(flujo)
                nuevos = [h for h in candidatos if self.store.add_finding(h)]
                self._avisar_fallos_de_plugins()
        except sqlite3.Error as e:
            # otra instancia con la sesion tomada, disco lleno, archivo
            # borrado bajo los pies… Perder un flujo es malo; que la
            # excepcion suba al bucle de la interfaz y se lleve la sesion
            # entera por delante es mucho peor.
            self.notify(f"no se pudo guardar el flujo: {e}",
                        title="error de la sesion", severity="error", timeout=10)
            return

        tabla = self.query_one("#flujos", DataTable)
        if self._coincide(flujo):
            self._agregar_fila(tabla, flujo)
            if self._orden:
                # agrupado: reordenar en cada peticion haria que el coste
                # creciera con el historial
                if not self._orden_pendiente:
                    self._orden_pendiente = True
                    self.set_timer(0.5, self._reordenar)
            elif self._siguiendo:
                self._seguir_al_final(tabla)

        hall = self.query_one("#hallazgos", DataTable)
        for h in nuevos:
            if self._hallazgo_visible(h):
                self._agregar_hallazgo(hall, h)
        self.actualizar_estado()

    def _seguir_al_final(self, tabla: DataTable) -> None:
        """Lleva el cursor al ultimo flujo, agrupando los saltos.

        move_cursor cuesta en proporcion al tamanio de la tabla —medido,
        el 94 % del tiempo de ingerir un flujo con 2000 dentro—, asi que
        hacerlo en cada peticion hace que el coste por flujo crezca con
        el historial. A trescientos flujos por segundo nadie distingue
        veinte saltos de trescientos.

        Se agrupa por ciclo de refresco y no por reloj. Con un umbral
        de milisegundos el comportamiento depende de lo rapido que vaya
        la maquina, y eso en los tests es un fallo intermitente: la
        primera version de esto rompia un test de la 0.1.0 una de cada
        tantas veces. Encolar un solo salto hasta el siguiente refresco
        agrupa igual de bien y siempre hace lo mismo.
        """
        if self._pendiente_final:
            return                      # ya hay un salto encolado
        self._pendiente_final = True
        self.call_after_refresh(self._saltar_si_quedo_pendiente)

    def _saltar_si_quedo_pendiente(self) -> None:
        """El salto final de una rafaga, para no quedarse a medio camino."""
        # no se vuelve a mirar _siguiendo: la decision se tomo al
        # encolar. Durante una rafaga el cursor va por detras, asi que
        # preguntarlo aqui siempre diria que no.
        if not self._pendiente_final:
            return
        self._pendiente_final = False
        tabla = self.query_one("#flujos", DataTable)
        if tabla.row_count:
            tabla.move_cursor(row=tabla.row_count - 1)

    def _avisar_fallos_de_plugins(self) -> None:
        """Un detector de plugin que revienta tiene que verse.

        Registro.analizar los anota y deduplica; aqui solo se cuentan
        los que todavia no se han dicho. Avisar una vez es informar;
        avisar en cada peticion es inutilizar la pantalla.
        """
        nuevos = self.plugins.fallos[self._fallos_avisados:]
        self._fallos_avisados = len(self.plugins.fallos)
        for f in nuevos:
            self.notify(f, title="un detector de plugin fallo",
                        severity="error", timeout=12)

    def _coincide(self, f: Flow) -> bool:
        if self.solo_alcance and not self.alcance.dentro(f.request.url):
            return False
        if not self._filtro:
            return True
        if self.busqueda_profunda:
            # en vivo se mira solo la URL: descomprimir el cuerpo de cada
            # peticion que entra convertiria el proxy en un cuello de
            # botella. La busqueda completa se rehace al teclear.
            return self._filtro.lower() in f.request.url.lower()
        return self._filtro.lower() in f.request.url.lower()

    def _agregar_fila(self, tabla: DataTable, f: Flow) -> None:
        self._orden_datos[f.id] = (f.status or 0, f.size, f.duration_ms)
        tabla.add_row(
            Text(f"{'●' if f.marked else ''}{f.id}",
                 style=P.acento if f.marked else P.secundario),
            pinta_metodo(f.request.method),
            pinta_estado(f.status, f.error),
            Text(f.request.host or "—", style=P.atenuado),
            Text(f.request.path, style=P.texto),
            Text(tamano_legible(f.size), style=P.secundario),
            Text(str(f.duration_ms), style=P.secundario),
            key=str(f.id),
        )

    COLOR_HALLAZGO = {"REFLEJO": P.peligro, "COOKIE": P.acento,
                      "CABECERA": P.info, "FUGA": P.secundario, "ERROR": P.especial}

    @staticmethod
    def _marca_ok(confirmado: bool) -> Text:
        return Text("✓" if confirmado else "", style=f"bold {P.bien}")

    def _en_alcance(self, h) -> bool:
        return (self.alcance.dentro(h.url) if "://" in h.url
                else self.alcance.dentro_host(h.url))

    def _hallazgo_visible(self, h) -> bool:
        return not self.solo_alcance or self._en_alcance(h)

    def hallazgos_del_alcance(self) -> list:
        """Para la cobertura y el informe: con alcance puesto, solo lo suyo.

        No depende del filtro de la vista. Lo que el navegador hablo con
        otros no puede acabar en el entregable de un cliente.
        """
        return [h for h in self.store.list_findings()
                if not self.alcance.configurado or self._en_alcance(h)]

    def _pintar_candidato(self, hid: int) -> None:
        """Donde, por que y con que peticion se vio el candidato."""
        h = self.store.get_finding(hid)
        if h is None:
            return
        partes = [(f"{h.detail}\n", f"bold {P.texto}"), (f"{h.url}\n", P.info)]
        if h.extra.get("motivo"):
            partes.append((f"{h.extra['motivo']}\n", P.acento))
        if h.wstg:
            partes.append((f"{', '.join(h.wstg)}\n", P.bien))
        flujo = self.store.get_flow(h.flow_ids[0]) if h.flow_ids else None
        if flujo is not None:
            partes += [(f"\nflujo {flujo.id} · enter lo abre en el historial\n\n",
                        P.tenue), *self._texto_peticion(flujo.request)]
        else:
            partes.append(("\nla peticion ya no esta en el historial"
                           if h.flow_ids else
                           "\nno se guardo la peticion de este candidato", P.tenue))
        self.query_one("#hall-detalle", Static).update(Text.assemble(*partes))

    def _agregar_hallazgo(self, hall: DataTable, h) -> None:
        hall.add_row(
            self._marca_ok(h.confirmed),
            Text(h.kind, style=f"bold {self.COLOR_HALLAZGO.get(h.kind, '{P.texto}')}"),
            Text(h.url, style=P.secundario),
            Text(h.detail, style=P.texto),
            Text(", ".join(h.wstg), style=P.bien),
            # la clave es el id del hallazgo: sin ella no hay forma de saber
            # cual se esta confirmando
            key=str(h.id) if h.id is not None else None,
        )

    # ------------------------------------------------------------------
    def refrescar_tabla(self) -> None:
        """Reconstruccion completa: solo al filtrar, limpiar o arrancar.
        Restaura la seleccion por id de flujo, no por indice."""
        tabla = self.query_one("#flujos", DataTable)
        elegido = self._flujo_actual.id if self._flujo_actual else None
        tabla.clear()
        if self.busqueda_profunda and self._filtro:
            flujos = self.store.buscar(self._filtro, ascendente=True,
                                       limite=LIMITE_TABLA)
        else:
            flujos = self.store.list_flows(texto=self._filtro, ascendente=True,
                                           limite=LIMITE_TABLA)
        if self.solo_alcance:
            flujos = [f for f in flujos if self.alcance.dentro(f.request.url)]
        self._orden_datos.clear()
        for f in flujos:
            self._agregar_fila(tabla, f)
        if self._orden:
            self._reordenar()
        if tabla.row_count:
            fila = tabla.row_count - 1
            if elegido is not None:
                try:
                    fila = tabla.get_row_index(str(elegido))
                except Exception:
                    pass                        # el elegido quedo fuera del filtro
            tabla.move_cursor(row=fila)

        hall = self.query_one("#hallazgos", DataTable)
        hall.clear()
        self.query_one("#hall-detalle", Static).update("")
        for h in reversed(self.store.list_findings()):
            if self._hallazgo_visible(h):
                self._agregar_hallazgo(hall, h)

    def actualizar_estado(self) -> None:
        motor = "detenido"
        if self.engine and self.engine.running:
            motor = f"{self.host_proxy}:{self.port_proxy}"
        n = self.store.count_flows()
        c = self.store.count_findings()
        visibles = self.query_one("#hallazgos", DataTable).row_count
        piezas = [
            ("luzxfer", f"bold {P.acento}"),
            (f" {self.sesion}" if self.sesion else "", P.secundario),
            ("  ·  ", P.separador),
            (f"{n} flujo{'' if n == 1 else 's'}", P.texto), ("  ·  ", P.separador),
            (f"{visibles} de {c} candidatos" if visibles < c else
             f"{c} candidato{'' if c == 1 else 's'}", P.acento),
            ("  ·  ", P.separador),
        ]

        # si la tabla no alcanza a mostrar todo lo que hay, decirlo. Callarlo
        # es hacerle creer al analista que ya vio el historial entero.
        mostrados = self.query_one("#flujos", DataTable).row_count
        total = self.store.count_flows(texto=self._filtro) if self._filtro else n
        # se distinguen los dos motivos de ver menos de lo que hay: que
        # no quepa y que este fuera de alcance no son lo mismo, y un solo
        # mensaje para ambos haria pensar en el que no es
        if self.busqueda_profunda and self._filtro:
            hay = self.store.contar_busqueda(self._filtro)
            piezas += [(f"buscando en todo: {mostrados} de {hay}", P.especial),
                       ("  ·  ", P.separador)]
        elif self.solo_alcance:
            piezas += [(f"solo alcance: {mostrados} de {total}", P.info),
                       ("  ·  ", P.separador)]
        elif mostrados < total:
            piezas += [(f"mostrando {mostrados} de {total}", P.peligro),
                       ("  ·  ", P.separador)]

        if self._escaneo is not None and not self._escaneo.terminado:
            fase = "abortando" if self._escaneo.abortado else "b aborta"
            piezas += [(f"barriendo {self._escaneo.enviadas}/"
                        f"{self._escaneo.total} · {fase}", P.acento),
                       ("  ·  ", P.separador)]
        elif self._escaneo is not None and self._escaneo.incidencias:
            # se queda hasta el siguiente barrido: el aviso emergente se va,
            # y «sin candidatos» sin esto se lee como «limpio»
            piezas += [(f"BARRIDO INCOMPLETO ({len(self._escaneo.incidencias)})",
                        f"bold {P.peligro}"),
                       ("  ·  ", P.separador)]
        if self.plugins.cargados:
            n = len(self.plugins.cargados)
            rotos = len(self.plugins.fallos)
            etiqueta = f"{n} plugin{'' if n == 1 else 's'}"
            if rotos:
                etiqueta += f" ({rotos} con fallos)"
            piezas += [(etiqueta, P.peligro if rotos else P.especial),
                       ("  ·  ", P.separador)]
        if self.interceptor.activa:
            # tiene que verse: olvidarse de que esta encendida es
            # quedarse mirando un navegador que no carga
            n = len(self.interceptor.pendientes())
            piezas += [(f"INTERCEPTA{f' ({n})' if n else ''}", f"bold {P.peligro}"),
                       ("  ·  ", P.separador)]
        # Trafico que el proxy capturo y que no llego al almacen. Tiene
        # que verse SIEMPRE y en rojo: un historial al que le faltan
        # flujos sin decirlo lleva a concluir que el objetivo no habla,
        # que es un falso negativo fabricado por la herramienta.
        perdidos = self.engine.perdidos if self.engine else 0
        if perdidos:
            piezas += [(f"{perdidos} PERDIDO{'' if perdidos == 1 else 'S'}",
                        f"bold {P.peligro}"), ("  ·  ", P.separador)]
            # el contador dice cuantos; el motivo hace falta para saber si
            # fue el disco, el almacen o un cierre a medias
            if perdidos > self._perdidos_avisados:
                self._perdidos_avisados = perdidos
                self.notify(
                    f"{perdidos} flujo(s) capturados no llegaron al "
                    f"historial: {self.engine.ultimo_fallo}",
                    title="trafico perdido", severity="error", timeout=10)

        piezas.append(
            (motor, P.bien if self.engine and self.engine.running else P.peligro))
        self.query_one("#estado", Static).update(Text.assemble(*piezas))

    # ------------------------------------------------------------------
    def on_data_table_row_highlighted(self, ev: DataTable.RowHighlighted) -> None:
        if ev.row_key is None:
            return
        if ev.data_table.id == "hallazgos":
            try:
                self._pintar_candidato(int(ev.row_key.value))
            except (TypeError, ValueError, sqlite3.Error):
                pass                    # sin clave, o la sesion ya se cerro
            return
        if ev.data_table.id != "flujos":
            return
        tabla = ev.data_table
        # Con un salto encolado el cursor va por detras a proposito, y
        # anadir filas tambien dispara este evento: recalcular aqui
        # apagaba el seguimiento a mitad de rafaga, que es justo cuando
        # mas falta hace.
        if not self._pendiente_final:
            self._siguiendo = (not self._orden
                               and tabla.cursor_row >= tabla.row_count - 1)
        try:
            fid = int(ev.row_key.value)
        except (TypeError, ValueError):
            return
        self._barrido_avisado = False     # otro flujo, otra confirmacion
        try:
            flujo = self.store.get_flow(fid)
        except sqlite3.Error:
            # un evento rezagado despues de que on_unmount cerrara la
            # sesion. Al salir de la aplicacion es el peor momento para
            # enseñar un traceback, y ya no hay nada que pintar.
            return
        if flujo:
            self._flujo_actual = flujo
            self._pintar_detalle(flujo)

    def on_data_table_row_selected(self, ev: DataTable.RowSelected) -> None:
        if ev.data_table.id != "hallazgos" or ev.row_key.value is None:
            return
        h = self.store.get_finding(int(ev.row_key.value))
        if h is not None and h.flow_ids:
            self._ir_al_flujo(h.flow_ids[0])

    def _pintar_detalle(self, f: Flow) -> None:
        partes_req = []
        if f.note:
            partes_req.append((f"✎ {f.note}\n\n", P.acento))
        partes_req += self._texto_peticion(f.request)
        self._poner("req", Text.assemble(*partes_req))

        if f.error:
            self._poner("resp", Text(f"error de red\n\n{f.error}", style=P.peligro))
            return
        if f.response is None:
            self._poner("resp", Text("sin respuesta", style=f"italic {P.tenue}"))
            return

        r = f.response
        texto, nota = cuerpo.presentar(r.decoded_body(), r.content_type,
                                       bonito=self.cuerpo_bonito)

        partes = [*paleta.cabeza(r.raw_headers()), ("\n\n", P.cuerpo)]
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
        partes += resaltado.colorear(texto, r.content_type, r.decoded_body())
        self._poner("resp", Text.assemble(*partes))

    @staticmethod
    def _texto_peticion(pet) -> list[tuple[str, str]]:
        """La peticion para leerla: comprimida se ensena en claro."""
        cab = pet.raw().partition("\r\n\r\n")[0]
        visto = intercepta.cuerpo_visible(pet.headers, pet.body)
        return [*paleta.cabeza(cab), ("\n\n", P.cuerpo),
                *resaltado.colorear(visto, pet.header("content-type") or "")]

    # ------------------------------------------------- reparto y busqueda
    def _paneles_visibles(self) -> list[Panel]:
        activa = self.query_one("#detalle", TabbedContent).active
        ids = {"tab-req": ["panel-req"], "tab-resp": ["panel-resp"],
               "tab-ambos": ["ambos-resp", "ambos-req"]}.get(activa, [])
        return [self.query_one(f"#{i}", Panel) for i in ids]

    def action_buscar_panel(self) -> None:
        if not self._paneles_visibles():
            self.notify("abre una peticion o una respuesta para buscar en ella")
            return
        self.query_one("#buscador", Buscador).abrir()

    def _aplicar_reparto(self) -> None:
        r = self._reparto
        self.query_one("#flujos").styles.height = f"{100 - r['alto']}fr"
        self.query_one("#detalle").styles.height = f"{r['alto']}fr"
        izq, der = self.query("#ambos > .mitad")
        izq.styles.width, der.styles.width = f"{r['ancho']}fr", f"{100 - r['ancho']}fr"
        self.query_one("#hallazgos").styles.width = f"{r['candidatos']}fr"
        self.query_one("#hall-panel").styles.width = f"{100 - r['candidatos']}fr"
        self.query_one("#flujos").display = self._ampliado != "detalle"
        self.query_one("#detalle").display = self._ampliado != "historial"
        self.query_one("#div-alto").display = not self._ampliado

    def _fijar_reparto(self, eje: str, valor: float, *, guardar: bool = True) -> None:
        self._reparto[eje] = round(min(85, max(15, valor)))
        self._aplicar_reparto()
        if guardar:
            self.store.set_meta(f"reparto_{eje}", str(self._reparto[eje]))

    def _eje_ancho(self) -> str:
        return ("candidatos" if self.query_one("#detalle", TabbedContent).active
                == "tab-hall" else "ancho")

    def action_reparto(self, eje: str, paso: int) -> None:
        eje = self._eje_ancho() if eje == "ancho" else eje
        self._fijar_reparto(eje, self._reparto[eje] + paso)

    def action_ampliar(self) -> None:
        self._ampliado = {"": "detalle", "detalle": "historial"}.get(self._ampliado, "")
        self._aplicar_reparto()

    def on_divisor_arrastrado(self, ev: Divisor.Arrastrado) -> None:
        if ev.divisor.id == "div-alto":
            arriba = self.query_one("#flujos").region.y
            abajo = self.query_one("#detalle").region.bottom
            self._fijar_reparto("alto", 100 * (abajo - ev.y) / max(1, abajo - arriba),
                                guardar=False)
        else:
            caja = ev.divisor.parent.region
            self._fijar_reparto(self._eje_ancho(),
                                100 * (ev.x - caja.x) / max(1, caja.width),
                                guardar=False)

    def on_divisor_soltado(self) -> None:
        # al soltar y no en cada paso: arrastrar escribiria cien veces en disco
        for eje, valor in self._reparto.items():
            self.store.set_meta(f"reparto_{eje}", str(valor))

    # --------------------------------------------------------------- orden
    def action_ordenar(self) -> None:
        ordenes = ("", "cod", "tam", "ms")
        self._ordenar_por(ordenes[(ordenes.index(self._orden) + 1) % 4])

    def on_data_table_header_selected(self, ev: DataTable.HeaderSelected) -> None:
        if ev.data_table.id != "flujos":
            return
        col = next((n for n, k in self._cols.items() if k == ev.column_key), "")
        self._ordenar_por("" if col == self._orden else col)

    def _ordenar_por(self, col: str) -> None:
        """De mayor a menor: lo que se busca es el 500, lo grande o lo lento."""
        self._orden = col
        tabla = self.query_one("#flujos", DataTable)
        for nombre, clave in self._cols.items():
            tabla.columns[clave].label = Text(f"{nombre}▼" if nombre == col else nombre)
        self._reordenar()
        self.notify({"": "en orden de llegada", "cod": "por codigo, mayor primero",
                     "tam": "por tamaño, mayor primero",
                     "ms": "por tiempo, mas lento primero"}[col], timeout=2)

    def _reordenar(self) -> None:
        self._orden_pendiente = False
        tabla = self.query_one("#flujos", DataTable)
        elegido = self._flujo_actual.id if self._flujo_actual else None
        i = ("cod", "tam", "ms").index(self._orden) if self._orden else None

        def clave(celda: Text) -> tuple:
            fid = int(celda.plain.lstrip("●"))
            return (0, fid) if i is None else (-self._orden_datos[fid][i], fid)

        tabla.sort(self._col_id, key=clave)
        if elegido is not None and str(elegido) in tabla.rows:
            tabla.move_cursor(row=tabla.get_row_index(str(elegido)))

    def _poner(self, lado: str, texto: Text) -> None:
        """Escribe en el panel de los DOS modos a la vez.

        Pintar siempre los dos cuesta un update de mas y a cambio alternar
        es instantaneo y nunca muestra lo del flujo anterior. El cuerpo ya
        viene recortado a 200.000 caracteres, asi que no es medible.
        """
        self.query_one(f"#panel-{lado}", Panel).poner(texto)
        self.query_one(f"#ambos-{lado}", Panel).poner(texto)
        self.query_one("#buscador", Buscador).olvidar()

    def on_input_changed(self, ev: Input.Changed) -> None:
        if ev.input.id == "filtro":
            self._filtro = ev.value.strip()
            self.refrescar_tabla()
            self.actualizar_estado()       # el aviso de truncado depende del filtro

    def on_input_submitted(self, ev: Input.Submitted) -> None:
        if ev.input.id == "filtro":
            self.query_one("#flujos", DataTable).focus()

    # ------------------------------------------------------------------ acciones
    def action_foco_filtro(self) -> None:
        self._modo_filtro(profunda=False)

    def action_buscar(self) -> None:
        """Busca el texto en TODO: URL, cabeceras y cuerpos.

        Va en una tecla aparte y no en el mismo filtro porque cuesta
        distinto: filtrar por URL es una consulta SQL, y buscar dentro
        de los cuerpos obliga a descomprimirlos uno a uno. Mezclarlos
        haria que teclear en el filtro se volviera lento sin que se
        entienda por que.
        """
        self._modo_filtro(profunda=True)

    def _modo_filtro(self, *, profunda: bool) -> None:
        campo = self.query_one("#filtro", Input)
        if self.busqueda_profunda != profunda:
            self.busqueda_profunda = profunda
            campo.placeholder = ("buscar en url, cabeceras y cuerpos…  (/)"
                                 if profunda else "filtrar por url…  (f)")
            self.refrescar_tabla()
            self.actualizar_estado()
        campo.focus()

    def action_quitar_foco(self) -> None:
        self.query_one("#flujos", DataTable).focus()

    def atajos(self) -> list[tuple[str, str, str]]:
        """(id, tecla, descripcion) de los atajos de esta pantalla.

        Sale de los atajos activos, no de la lista escrita en BINDINGS,
        porque son cosas distintas en cuanto alguien remapea una tecla
        en su `config.ini`: lo que hay que ensenarle es la suya.
        """
        salida: list[tuple[str, str, str]] = []
        vistos: set[str] = set()
        for activo in self.active_bindings.values():
            b = activo.binding
            if not b.id or b.id in vistos or not b.description:
                continue
            vistos.add(b.id)
            salida.append((b.id, b.key, b.description))
        return salida

    def action_ayuda(self) -> None:
        self.push_screen(AyudaScreen(self.atajos()))

    def action_repeater(self) -> None:
        # abrir el banco de trabajo tal como esta. Meter aqui el flujo
        # marcado mezclaba abrir con enviar: no se podia mirar el banco
        # sin ensuciarlo con la peticion que estuviera debajo del cursor.
        self.push_screen(RepeaterScreen(self.store))

    def action_repeater_enviar(self) -> None:
        if self._flujo_actual is None:
            self.notify("selecciona un flujo primero", severity="warning")
            return
        self.push_screen(RepeaterScreen(self.store, self._flujo_actual))

    def action_intruder(self) -> None:
        if self._flujo_actual is None:
            self.notify("selecciona un flujo primero", severity="warning")
            return
        self.push_screen(IntruderScreen(self._flujo_actual))

    def action_sesiones(self) -> None:
        self.push_screen(SesionesScreen(self.sesion), self._tras_elegir_sesion)

    def _tras_elegir_sesion(self, nombre: str | None) -> None:
        """Cambiar de sesion en caliente no esta implementado a proposito.

        Reemplazar el Store vivo con el motor corriendo y flujos entrando
        es un problema distinto del de no perder el historial, y mezclarlo
        aqui habria arrastrado los dos. Por ahora se dice que comando abre
        la que se eligio.
        """
        if not nombre or nombre == self.sesion:
            return
        self.notify(f"luzxfer -s {nombre}", title="para abrir esa sesion",
                    timeout=10)

    @property
    def solo_analizar_alcance(self) -> bool:
        """Sin alcance puesto no se filtra nada: una sesion recien abierta
        no puede dejar de analizar por descuido."""
        return self.alcance.configurado

    def poner_alcance(self, texto: str) -> list[str]:
        """Cambia el alcance y lo guarda. Devuelve las lineas que no se
        pudieron leer, para poder enseniarlas sin perder las buenas."""
        nuevo, errores = alc.Alcance.desde_texto_tolerante(texto)
        self.alcance = nuevo
        self.store.set_meta("alcance", nuevo.texto())
        if nuevo.toca_loopback and not self.upstream:
            self.notify(AVISO_LOOPBACK, title="objetivo en esta maquina", timeout=20)
        self.refrescar_tabla()
        self.actualizar_estado()
        return errores

    def action_exportar(self) -> None:
        if self._flujo_actual is None:
            self.notify("selecciona un flujo primero", severity="warning")
            return
        self.push_screen(ExportarScreen(self._flujo_actual))

    def action_comparar(self) -> None:
        """Compara los dos flujos marcados.

        Se eligen con m, que ya existia: inventar otra forma de elegir
        dos flujos cuando la herramienta ya tiene una seria dar dos
        maneras de hacer lo mismo.
        """
        marcados = self.store.list_flows(solo_marcados=True, limite=3,
                                         ascendente=True)
        if len(marcados) != 2:
            self.notify(
                f"hacen falta exactamente dos flujos marcados con m, "
                f"y hay {len(marcados)}",
                title="comparar", severity="warning", timeout=8)
            return
        self.push_screen(CompararScreen(marcados[0], marcados[1]))

    def action_conversor(self) -> None:
        """Abre el conversor con lo mas prometedor del flujo ya dentro."""
        from ..core.tools import codec as _codec
        texto = origen = ""
        if self._flujo_actual is not None:
            texto, origen = _codec.candidato(self._flujo_actual)
        self.push_screen(ConversorScreen(texto, origen))

    def action_cobertura(self) -> None:
        self.push_screen(CoberturaScreen())

    def action_barrido(self) -> None:
        """Barrido activo sobre el flujo elegido. Lleva correa.

        Es lo unico de la herramienta que manda peticiones por su cuenta,
        asi que se pide confirmacion: no puede salir de un roce de tecla.
        """
        if self._escaneo is not None and not self._escaneo.terminado:
            # b con un barrido en marcha es «paralo», no «avisa»: lo unico que
            # manda trafico solo no puede ser lo unico sin freno. Se reusa la
            # tecla que lo lanza para no sumar un atajo que descubrir
            self._escaneo.abortar()
            self.notify("barrido abortado: no saldran mas peticiones",
                        severity="warning")
            self.actualizar_estado()
            return
        if self._flujo_actual is None:
            self.notify("selecciona un flujo primero", severity="warning")
            return

        try:
            # el destino, el TLS y el carril del cuerpo los decide el nucleo:
            # son reglas del dominio, no de la interfaz. Aqui queda solo lo
            # que si es de la interfaz, que es pedir la confirmacion
            e = dast.preparar(self._flujo_actual, self.alcance,
                              pruebas_extra=self.plugins.pruebas)
        except (dast.FueraDeAlcance, dast.SinPuntos) as err:
            self.notify(str(err), title="no se lanza el barrido",
                        severity="error", timeout=12)
            return

        if not self._barrido_avisado:
            self._barrido_avisado = True
            self.query_one("#estado", Static).update(Text(
                # «hasta»: el total es una cota, porque una estrategia para
                # en cuanto encuentra. Decir una cifra exacta que luego no
                # se alcanza seria un aviso que no se corresponde
                f"barrido: hasta {e.total} peticiones contra "
                # el destino real, no el de la URL: un Host editado manda
                f"{urlsplit(e.url).netloc} · b otra vez para lanzarlo",
                style=P.peligro))
            return

        self._barrido_avisado = False
        self._escaneo = e
        self._correr_barrido(e)

    @work(thread=True, exclusive=True)
    def _correr_barrido(self, e: dast.Escaneo) -> None:
        """Fuera del hilo de la interfaz, como todo lo que toca la red."""
        e.correr(lambda h: self.call_from_thread(
            self._hallazgo_dast, h, e.evidencias.get(id(h))))
        self.call_from_thread(self._fin_barrido, e)

    def _hallazgo_dast(self, hallazgo, flujo: Flow | None = None) -> None:
        """Los hallazgos del DAST entran como CANDIDATOS, sin confirmar.

        La raya entre candidato y hallazgo la cruza una persona con v,
        tambien aqui: un escaner que se da la razon a si mismo es lo que
        hace que nadie se fie de la salida de un escaner.
        """
        if self.store.add_finding(hallazgo):
            if flujo is not None:
                # la prueba entra al historial para poder mandarla al
                # repeater, pero no pasa por el detector: seria marcar como
                # candidato lo que pusimos nosotros
                flujo.source = "dast"
                self.store.set_evidencia(hallazgo.id, [self.store.add_flow(flujo)])
                if self._coincide(flujo):
                    self._agregar_fila(self.query_one("#flujos", DataTable), flujo)
            self._agregar_hallazgo(self.query_one("#hallazgos", DataTable),
                                   hallazgo)
        self.actualizar_estado()

    def _fin_barrido(self, e: dast.Escaneo) -> None:
        # un barrido parado no «termino»: decirlo asi haria creer que se
        # probo todo lo previsto
        estado = "abortado" if e.abortado else "terminado"
        texto = f"barrido {estado}: {e.enviadas} peticiones"
        pendientes = e.incidencias
        if pendientes:
            texto += "\nNO quedo todo probado:\n" + "\n".join(
                f"· {i}" for i in pendientes[:5])
            if len(pendientes) > 5:
                texto += f"\n· y {len(pendientes) - 5} mas"
        # escapado: el motivo lo escribe un error, y un corchete dentro
        # romperia el aviso
        self.notify(escape(texto), title="revisa la pestaña de candidatos",
                    severity="warning" if pendientes else "information",
                    timeout=20 if pendientes else 8)
        self.actualizar_estado()

    def action_interceptar(self) -> None:
        if self.interceptor.activa and self.interceptor.pendientes():
            # con cosas esperando, x es «enseñamelas» y no «apaga»:
            # apagar por error soltaria lo que ibas a editar
            self._mostrar_detenida()
            return
        self.interceptor.activa = not self.interceptor.activa
        if not self.interceptor.activa:
            self.interceptor.soltar_todas()
        else:
            self.notify("interceptacion encendida: el navegador se para "
                        "en cada peticion", title="x la apaga", timeout=6)
        self.actualizar_estado()

    def _detenida_desde_hilo(self, d) -> None:
        """Llamado DESDE el hilo del motor: hay que saltar al bucle."""
        self.call_from_thread(self._mostrar_detenida)

    def _mostrar_detenida(self) -> None:
        pantalla = self.screen
        if isinstance(pantalla, InterceptaScreen):
            pantalla.refrescar()
            return
        if pantalla is self.screen_stack[0]:
            self.push_screen(InterceptaScreen(self.interceptor))
        else:
            # hay otra pantalla encima; avisar es mejor que arrancarle al
            # analista lo que estuviera haciendo
            self.notify("hay una peticion detenida; x para verla",
                        severity="warning")

    def action_mapa(self) -> None:
        """El mapa se arma de lo que ya se capturo, sin pedirle nada al
        servidor: esto ordena, no rastrea."""
        flujos = self.store.list_flows(limite=LIMITE_TABLA)
        if self.solo_alcance:
            flujos = [f for f in flujos if self.alcance.dentro(f.request.url)]
        self.push_screen(SitemapScreen(sitemap.construir(flujos)),
                         self._ir_al_flujo)

    def _ir_al_flujo(self, fid: int | None) -> None:
        """Lleva el cursor del historial al flujo elegido en el mapa.

        Si esta fuera de la tabla —filtro de texto o de alcance— se dice,
        en vez de no hacer nada y parecer que la tecla no funciona.
        """
        if fid is None:
            return
        tabla = self.query_one("#flujos", DataTable)
        try:
            tabla.move_cursor(row=tabla.get_row_index(str(fid)))
        except Exception:
            self.notify(f"el flujo {fid} no esta en la tabla; quita el filtro "
                        f"o el alcance para verlo", severity="warning")
            return
        tabla.focus()

    def action_alcance(self) -> None:
        sug = (sugerencia_desde(self._flujo_actual.request.url)
               if self._flujo_actual is not None else "")
        self.push_screen(AlcanceScreen(self.alcance.texto(),
                                       self.solo_alcance, sug))

    def action_solo_alcance(self) -> None:
        if not self.alcance.configurado:
            self.notify("primero di cual es tu objetivo; al guardar con ctrl+s "
                        "veras solo su trafico", timeout=8)
            self.action_alcance()
            return
        self.poner_solo_alcance(not self.solo_alcance)
        self.notify("viendo solo el alcance" if self.solo_alcance
                    else "viendo todo el trafico", timeout=3)

    def poner_solo_alcance(self, valor: bool) -> None:
        self.solo_alcance = valor
        self.store.set_meta("solo_alcance", "si" if valor else "no")
        self.refrescar_tabla()
        self.actualizar_estado()

    def action_nota(self) -> None:
        if self._flujo_actual is None or self._flujo_actual.id is None:
            self.notify("selecciona un flujo primero", severity="warning")
            return
        self.push_screen(NotaScreen(self._flujo_actual.note), self._guardar_nota)

    def _guardar_nota(self, nota: str | None) -> None:
        f = self._flujo_actual
        if nota is None or f is None or f.id is None:
            return                              # se cerro con esc: no se toca
        f.note = nota
        self.store.set_note(f.id, nota)
        self._pintar_detalle(f)

    def action_confirmar(self) -> None:
        """Convierte un candidato en hallazgo validado, o lo devuelve.

        Solo esto despierta la columna `confirmed`. La severidad, el vector
        CVSS y la justificacion siguen esperando al reporte a proposito:
        inventarles interfaz ahora seria construir contra un formato de
        entregable que todavia no esta decidido.
        """
        hall = self.query_one("#hallazgos", DataTable)
        if not hall.row_count:
            return
        try:
            clave = hall.coordinate_to_cell_key((hall.cursor_row, 0)).row_key
            hid = int(clave.value)
        except (TypeError, ValueError, AttributeError):
            return
        actual = self.store.get_finding(hid)
        if actual is None:
            return
        nuevo = not actual.confirmed
        self.store.set_confirmed(hid, nuevo)
        hall.update_cell(clave.value, self._col_ok, self._marca_ok(nuevo))

    def action_marcar(self) -> None:
        if self._flujo_actual is None or self._flujo_actual.id is None:
            return
        f = self._flujo_actual
        f.marked = not f.marked
        self.store.set_mark(f.id, f.marked)
        try:
            self.query_one("#flujos", DataTable).update_cell(
                str(f.id), self._col_id,
                Text(f"{'●' if f.marked else ''}{f.id}",
                     style=P.acento if f.marked else P.secundario))
        except Exception:
            pass                                # la fila no esta visible con el filtro

    def action_limpiar(self) -> None:
        self.store.clear_flows()
        self._flujo_actual = None
        self._mostrar_vacio()
        self.refrescar_tabla()
        self.actualizar_estado()
        self.notify("historial limpiado · candidatos y ataques se conservan")

    def action_cursor_abajo(self) -> None:
        self.query_one("#flujos", DataTable).action_cursor_down()

    def action_cursor_arriba(self) -> None:
        self.query_one("#flujos", DataTable).action_cursor_up()

    def action_arriba(self) -> None:
        t = self.query_one("#flujos", DataTable)
        if t.row_count:
            t.move_cursor(row=0)

    def action_abajo(self) -> None:
        t = self.query_one("#flujos", DataTable)
        if t.row_count:
            t.move_cursor(row=t.row_count - 1)

    # ------------------------------------------------------------------
    def on_unmount(self) -> None:
        # lo primero: salir no puede dejar trafico saliendo hacia el objetivo
        if self._escaneo is not None:
            self._escaneo.abortar()
        # primero el interceptor: si quedara algo detenido, el hilo del
        # motor seguiria esperando una decision que ya nadie va a tomar
        self.interceptor.cerrar()
        if self.engine:
            self.engine.stop()
        self.store.close()
