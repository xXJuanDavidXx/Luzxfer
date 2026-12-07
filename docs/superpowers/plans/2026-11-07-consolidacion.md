# Consolidación — Plan de implementación

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Cerrar los cuatro defectos medidos de `v0.13.1` que afectan al alcance, a la fidelidad de lo que viaja, al control del barrido y a la API de plugins; sacar de `app.py` la decisión del barrido para que se pueda probar sin TUI; y dejar instalado el arné que mide la efectividad del DAST con un número reproducible.

**Architecture:** Todo el trabajo es en `core/` más un recorte en `app.py`. Tres piezas nuevas: el contrato `Estrategia` como `typing.Protocol` en `dast_estrategias.py`, la decisión del barrido en `core/tools/dast.py` (`preparar()`), y el arné en `validacion/` fuera de `src/`. La idea que ordena la tarea más invasiva es **separar el carril de máquina del carril de edición**: el barrido pasa bytes (lossless), el editor sigue pasando `str` (legible) y gana un aviso cuando el cuerpo no es texto.

**Tech Stack:** Python 3.10+, stdlib (`typing.Protocol`, `threading`, `http.server`, `json`, `statistics`), Textual. Sin dependencias nuevas, ni en el camino por defecto ni en extras.

**Spec:** `docs/superpowers/specs/2026-11-07-consolidacion-spec.md` — el plan copia de ahí los valores medidos y los criterios de aceptación. Léelo junto a este plan. Las tareas 8 y 9 **adelantan** E1 y E2 de `docs/superpowers/plans/2026-11-02-dast-10x.md` §FASE E, que es donde está su especificación original.

## Global Constraints

- `requires-python = ">=3.10"`. **Cero dependencias nuevas**, ni nativas ni puras. Nada de extras nuevos.
- **Nada en `core/` importa de `tui/`.** Los tests nuevos de `core/` no importan `textual`.
- **Nada activo sin alcance.** Toda petición originada pasa por `Alcance.dentro()` sobre la URL del destino real.
- **Candidato ≠ hallazgo.** Ninguna tarea escribe `confirmed=True`.
- **Lo que escribes es lo que viaja.** Solo se recalcula `Content-Length`.
- `ruff`: `line-length = 100`, reglas `E,F,I,UP,B`, `target-version = "py310"`. Aplica a `src/`, `tests/` y `validacion/`.
- Identificadores, docstrings y comentarios **en español sin tildes**. La prosa de `docs/` y del README sí lleva tildes.
- Tests **solo** con `./venv/bin/python -m pytest`. La suite base son **736 pasan, 1 saltado**; ninguna tarea la baja.
- Tras cada tarea: suite verde y `ruff check src tests validacion` limpio. TDD: test primero, comprobado en rojo.
- Rama `consolidacion`. Un commit por tarea, con el prefijo que indica cada paso 5.

## Review Focus

Cinco entradas que el spec implica y que ninguna tarea probaría si no se fijan aquí. Cada línea lleva su test a la tarea que posee el código.

1. **Un lab https en puerto no estándar** (`Host: objetivo:8443`, `tls=True`): el alcance tiene que evaluar `https://objetivo:8443`, no `http://`. Es el caso que ya reventó una vez en 0.9.3 por el mismo motivo. → test en **Task 1**.
2. **Abortar con una estrategia a mitad de su bucle de payloads**, no entre tareas: tiene que parar en la petición siguiente, no al acabar la estrategia. → test en **Task 2**.
3. **Un punto de inyección dentro del multipart binario** (no en la query): la parte señalada cambia y **todo lo demás queda byte a byte igual**, incluido el archivo adjunto de otra parte. → test en **Task 4**.
4. **Una `peticiones` que existe pero no es un entero positivo** (un plugin que devuelve `None`, `"3"` o `-1`): la cota no puede salir absurda ni reventar la suma. → test en **Task 3**.
5. **Dos estrategias del mismo punto pidiendo el baseline a la vez** con concurrencia 2: una sola petición de baseline, no dos. → test en **Task 6**.

---

## Task 1: El alcance se evalúa sobre el destino real

**Files:**
- Modify: `src/luzxfer/core/tools/dast.py` (`_url_de`, y sus dos llamadas en `__post_init__` y `correr`)
- Modify: `src/luzxfer/core/tools/repeater.py` (`destino_de`)
- Modify: `src/luzxfer/core/tools/alcance.py` (`Regla.desde_texto`)
- Test: `tests/test_dast.py`, `tests/test_alcance.py`

**Interfaces:**
- Produces: `dast._url_de(crudo: str, *, tls: bool | None = None) -> str`. Deriva el destino con `repeater.resolver_destino(None, None, tls, cabeceras)` —la misma función que decide el socket— y arma `{esquema}://{autoridad}{ruta}`, omitiendo el puerto solo si es el de por defecto del esquema.
- Produces: `repeater.destino_de(cabeceras) -> tuple[str, int] | None` cae a `None` ante un puerto ilegible, igual que `_destino_y_puerto`, en vez de a 80.

- [ ] **Step 1: Write the failing tests**

En `tests/test_dast.py`:

```python
def test_el_alcance_mira_el_esquema_del_destino_real():
    crudo = "GET /buscar?q=1 HTTP/1.1\r\nHost: objetivo.test\r\n\r\n"
    assert _url_de(crudo, tls=True) == "https://objetivo.test/buscar?q=1"
    assert _url_de(crudo, tls=False) == "http://objetivo.test/buscar?q=1"

def test_un_barrido_tls_no_lo_autoriza_una_regla_del_puerto_80():
    crudo = "GET /buscar?q=1 HTTP/1.1\r\nHost: objetivo.test\r\n\r\n"
    with pytest.raises(FueraDeAlcance):
        Escaneo(crudo, Alcance.desde_texto("+objetivo.test:80"), tls=True)
    Escaneo(crudo, Alcance.desde_texto("+objetivo.test:443"), tls=True)

def test_un_lab_https_en_puerto_no_estandar_entra_por_su_puerto():   # Review Focus 1
    crudo = "GET /x?q=1 HTTP/1.1\r\nHost: objetivo.test:8443\r\n\r\n"
    assert _url_de(crudo, tls=True) == "https://objetivo.test:8443/x?q=1"
```

En `tests/test_alcance.py`: `test_un_puerto_fuera_de_rango_es_regla_invalida` — `Regla.desde_texto("+host:99999")` y `"+host:-1"` lanzan `ReglaInvalida`.

- [ ] **Step 2: Run red.** `./venv/bin/python -m pytest tests/test_dast.py tests/test_alcance.py -v`. Esperado: FAIL — `_url_de()` no acepta `tls`.

- [ ] **Step 3: Implementar.** `_url_de` con la firma nueva; `__post_init__` la llama con `tls=self.tls` y `correr()` también (la URL del `Finding` debe decir el esquema real). `destino_de` devuelve `None` ante `int()` que falla. `Regla.desde_texto` exige `1 <= puerto <= 65535`.

- [ ] **Step 4: Run green.** La suite completa, porque `destino_de` tiene otros clientes.

- [ ] **Step 5: Commit** — `fix(dast): el alcance se evaluaba con el esquema equivocado`.

---

## Task 2: El barrido se puede abortar

**Files:**
- Modify: `src/luzxfer/core/tools/dast_estrategias.py` (`Contexto`, excepción nueva)
- Modify: `src/luzxfer/core/tools/dast.py` (`correr`)
- Modify: `src/luzxfer/tui/app.py` (`action_barrido`, `actualizar_estado`)
- Test: `tests/test_dast.py`, `tests/test_tui.py`

**Interfaces:**
- Produces: `dast_estrategias.Abortado(Exception)`, y `Contexto(..., parado: Callable[[], bool] = ...)`. `Contexto.enviar()` lanza `Abortado` **antes** de mandar si `parado()` es cierto, de modo que una estrategia para en su siguiente petición y no al terminar su bucle.
- Consumes: `Escaneo.abortar()` y `Escaneo._parar`, que ya existen.
- La interfaz reusa la tecla `b`: con un barrido corriendo, `b` aborta. No se añade atajo ni entrada a `teclas.ACCIONES`.

- [ ] **Step 1: Write the failing tests**

En `tests/test_dast.py`, contra un `http.server` local que cuenta peticiones:

```python
def test_abortar_para_dentro_del_bucle_de_payloads():   # Review Focus 2
    # el servidor llama a e.abortar() en la 3a peticion; al terminar,
    # las recibidas no pueden ser mas de 4 (la en vuelo mas margen de 1)
    assert recibidas <= 4
    assert recibidas < e.total

def test_abortar_antes_de_correr_no_manda_nada():
    e.abortar()
    assert e.correr(lambda h: None) == []
    assert recibidas == 0
```

En `tests/test_tui.py`: `test_b_con_un_barrido_corriendo_lo_aborta` — con `app._escaneo` puesto a un `Escaneo` sin terminar, pulsar `b` deja `_escaneo._parar` en `True` y no lanza uno nuevo.

- [ ] **Step 2: Run red.**

- [ ] **Step 3: Implementar.** `Abortado` y el `parado` del `Contexto`; `Escaneo.correr` pasa `parado=lambda: self._parar` al construir cada `Contexto` y captura `Abortado` aparte del `except Exception` genérico, para no confundir «abortado» con «estrategia rota». `action_barrido` aborta en vez de avisar «ya hay un barrido corriendo», y la barra de estado dice `b aborta` mientras corre.

- [ ] **Step 4: Run green.**

- [ ] **Step 5: Commit** — `feat(dast): abortar el barrido con b`.

---

## Task 3: El contrato de una estrategia, declarado y validado

**Files:**
- Modify: `src/luzxfer/core/tools/dast_estrategias.py` (Protocol + validador)
- Modify: `src/luzxfer/core/plugins.py` (`_Api.prueba`)
- Modify: `src/luzxfer/core/tools/dast.py` (`__post_init__`, campo nuevo)
- Test: `tests/test_dast_estrategias.py`, `tests/test_plugins.py`

**Interfaces:**
- Produces: `dast_estrategias.Estrategia(Protocol)` con `nombre: str`, `titulo: str`, `wstg: list[str]`, `severidad: str`, `peticiones: int`, `requiere: frozenset`, `probar(ctx: Contexto) -> Hallazgo | None`.
- Produces: `dast_estrategias.validar(obj) -> list[str]` — la lista de lo que le falta o tiene mal, vacía si cumple. Comprueba que `peticiones` sea un `int` ≥ 1 y que `probar` sea invocable.
- Produces: `Escaneo.rechazadas: list[str]`, con un motivo por estrategia descartada. **No** se mezcla con `omitidas`, que significa otra cosa (falta una capacidad, y eso se reporta como «no probada»).
- Consumes: `plugins._Api.prueba()` llama a `validar()` y lanza `ValueError` con los motivos, igual que ya hace con los IDs WSTG malos.

- [ ] **Step 1: Write the failing tests**

En `tests/test_plugins.py`:

```python
def test_una_prueba_sin_peticiones_se_rechaza_al_registrarla():
    class Incompleta:
        nombre, titulo, wstg = "mia", "mia", ["WSTG-INPV-01"]
        def probar(self, ctx): return None
    with pytest.raises(ValueError, match="peticiones"):
        api.prueba(Incompleta())
```

En `tests/test_dast_estrategias.py`:

```python
def test_una_estrategia_invalida_no_impide_arrancar_el_barrido():
    e = Escaneo(crudo, alcance, pruebas_extra=[Incompleta()])
    assert e.total > 0                      # arranca con las de serie
    assert any("peticiones" in m for m in e.rechazadas)

def test_peticiones_que_no_es_un_entero_positivo_se_rechaza():   # Review Focus 4
    for malo in (None, "3", 0, -1):
        assert validar(con_peticiones(malo)) != []
```

- [ ] **Step 2: Run red.**

- [ ] **Step 3: Implementar.** El `Protocol` **sin** `@runtime_checkable`: `validar()` comprueba atributo por atributo porque tiene que decir *qué* falta, y un `isinstance` contra un Protocol solo diría sí o no. En `__post_init__`, partir `todas_las_pruebas` en válidas y rechazadas **antes** de sumar `peticiones`, para que la suma no pueda reventar.

- [ ] **Step 4: Run green.**

- [ ] **Step 5: Commit** — `feat(dast): contrato de estrategia declarado y validado en el borde`.

---

## Task 4: Un cuerpo binario sobrevive al barrido

**Files:**
- Modify: `src/luzxfer/core/models.py` (`Request`)
- Modify: `src/luzxfer/core/tools/repeater.py` (`parse_raw`, `send_raw`, `_una_vez`)
- Modify: `src/luzxfer/core/tools/dast_puntos.py` (`_partes`, `puntos`, `con_payload`, `_multipart_con`)
- Modify: `src/luzxfer/core/tools/dast.py` (`Escaneo.crudo`)
- Test: `tests/test_cuerpo.py`, `tests/test_dast_puntos.py`

**Interfaces:**
- Produces: `models.Request.raw_bytes() -> bytes` — la petición exacta, sin decodificar el cuerpo. `raw()` se queda como está (carril de edición).
- Produces: `repeater.parse_raw(datos: str | bytes)`, misma tupla de retorno. Con `bytes`: la cabecera se decodifica `latin-1` (biyectiva, y es lo que `build_raw` ya usa para codificarla) y **el cuerpo se devuelve tal cual**. Con `str`: comportamiento de hoy, sin cambios.
- Produces: `repeater.send_raw(texto: str | bytes, ...)` y `dast_puntos.puntos(crudo: str | bytes)`.
- Produces: `dast_puntos.con_payload(crudo: str | bytes, punto, payload: str) -> str | bytes` — **devuelve el mismo tipo que recibió**. Con `bytes`, el cuerpo solo se toca si el punto está dentro de él: un punto en `query`, `cabecera`, `cookie` o `ruta` lo deja byte a byte igual. `multipart` se reconstruye partiendo por el boundary **en bytes**.
- `dast_puntos._partes` y `dast._url_de` se ensanchan a `str | bytes`, que les sale gratis en cuanto `parse_raw` acepta los dos.
- `Escaneo.crudo: str | bytes`; `app.py` le pasará `raw_bytes()` en la Task 7.

- [ ] **Step 1: Write the failing tests**

En `tests/test_dast_puntos.py`, con `PNG = b"\x89PNG\r\n\x1a\n\xff\xfe\x00\x01gato"` dentro de un multipart de dos partes:

```python
def test_fuzzear_la_query_no_toca_un_adjunto_binario():
    salida = con_payload(crudo_bytes, punto_query, "X")
    assert PNG in salida

def test_fuzzear_una_parte_del_multipart_deja_intactas_las_otras():   # Review Focus 3
    salida = con_payload(crudo_bytes, punto_nombre, "X")
    assert PNG in salida                    # el adjunto de la otra parte
    assert b'name="nombre"\r\n\r\nX\r\n' in salida

def test_con_payload_devuelve_el_tipo_que_recibio():
    assert isinstance(con_payload(crudo_bytes, punto_query, "X"), bytes)
    assert isinstance(con_payload(crudo_str, punto_query, "X"), str)
```

En `tests/test_cuerpo.py`: `test_raw_bytes_no_decodifica_el_cuerpo` — `Request(body=PNG).raw_bytes()` contiene `PNG`; `raw()` no.

- [ ] **Step 2: Run red.**

- [ ] **Step 3: Implementar.** En `con_payload`, llevar el cuerpo como `bytes` de punta a punta y encodear a `str` solo al final y solo si la entrada era `str`. El `Content-Length` lo sigue recalculando `send_raw`; `_con_largo` se mantiene por los clientes que no pasan por ahí.

- [ ] **Step 4: Run green.** La suite entera: `parse_raw` es el centro del repeater y del intruder, y los 736 tests son la prueba de que el carril `str` no cambió.

- [ ] **Step 5: Commit** — `fix(dast): un cuerpo binario se corrompia al fuzzear`.

---

## Task 5: El editor avisa cuando el cuerpo no es texto

**Files:**
- Modify: `src/luzxfer/core/tools/cuerpo.py` (recibe el predicado)
- Modify: `src/luzxfer/core/tools/exportar.py:63` (lo cede), `:138` (`a_crudo`)
- Modify: `src/luzxfer/tui/screens/repeater.py`, `src/luzxfer/tui/styles.tcss`
- Test: `tests/test_cuerpo.py`, `tests/test_repeater_formato.py`, `tests/test_exportar.py`

**Interfaces:**
- Produces: `cuerpo.es_texto(datos: bytes) -> bool` — cierto si `datos` decodifica como UTF-8 sin pérdida. **No es una función nueva: es `exportar._es_texto`, que ya existe en `exportar.py:63`, movido a `cuerpo.py` y hecho público.** `exportar` lo importa de ahí. Dos predicados con el mismo criterio en dos archivos es exactamente la clase de duplicado que este proyecto ya pagó con el brotli (`CODIFICACIONES_LEGIBLES` existe por eso).
- Consumes: `Request.raw_bytes()` de la Task 4, que es lo que `a_crudo` usa para que el volcado de una subida binaria no salga mutilado.
- La pantalla del repeater gana un `Static(id="rep-aviso")` dentro de `#rep-caja`, bajo `#rep-titulo`, con su regla en `styles.tcss`. Muestra el aviso mientras el cuerpo cargado no sea texto —visible, no un `notify` que se va— y **no bloquea el envío** (regla 4: el analista manda; ver cuestión abierta 4 del spec).

- [ ] **Step 1: Write the failing tests**

```python
def test_es_texto_distingue_utf8_de_binario():
    assert cuerpo.es_texto("héllo".encode())
    assert not cuerpo.es_texto(b"\x89PNG\r\n\x1a\n\xff\xfe")

def test_exportar_sigue_usando_un_solo_predicado():
    assert exportar._es_texto is cuerpo.es_texto

def test_el_repeater_avisa_de_un_cuerpo_no_textual():
    # cargar un flujo con cuerpo binario deja el aviso visible en pantalla
    assert "binario" in pantalla.query_one("#rep-aviso", Static).renderable.plain

def test_a_crudo_no_mutila_un_cuerpo_binario():
    assert PNG in exportar.a_crudo(flujo_con_png).encode("latin-1", "replace")
```

- [ ] **Step 2: Run red.**

- [ ] **Step 3: Implementar.** Mover el predicado a `cuerpo.py` y dejar en `exportar` el alias `_es_texto = cuerpo.es_texto` para no tocar sus llamadas. El aviso en la pantalla del repeater, con el estilo de los avisos que ya existen. `a_crudo` pasa a `raw_bytes()`.

- [ ] **Step 4: Run green.**

- [ ] **Step 5: Commit** — `feat(repeater): avisar de un cuerpo que no es texto en vez de corromperlo`.

---

## Task 6: Contadores y cota fiables

**Files:**
- Modify: `src/luzxfer/core/tools/dast.py` (`Escaneo.enviadas`, `correr`, `total`)
- Modify: `src/luzxfer/core/tools/dast_estrategias.py` (`EstrategiaPayloads.peticiones`, `Contexto.baseline`, `_eval_reflejo` en `dast.py`)
- Test: `tests/test_dast.py`, `tests/test_dast_estrategias.py`

**Interfaces:**
- Produces: `EstrategiaPayloads.peticiones` devuelve `len(payloads) + (1 if self.ignorar_error_nuevo else 0)`: la cota incluye el baseline que la estrategia puede pedir.
- Produces: `Contexto` protege `_cache` con un `threading.Lock` compartido por punto, de modo que el baseline se pide **una** vez aunque dos estrategias del mismo punto corran a la vez.
- Produces: `Escaneo.enviadas` se incrementa bajo cerrojo.
- Produces: `EstrategiaPayloads.evalua_con_payload: Callable[[str, int, dict, str], str | None] | None = None`. Si está puesto, `probar()` lo usa en lugar de `evalua` y le pasa además el payload que acaba de mandar. `reflejo` pasa a usarlo, y para eso `evalua` gana el default `None` (es el último campo sin default, así que el orden del dataclass aguanta). `probar()` usa `evalua_con_payload` si está, y `evalua` si no. **La firma de `evalua` no cambia**: es la que los plugins importan desde la primera versión, y romperla por un mensaje más exacto sería cambiar el contrato publicado para arreglar una etiqueta. `validar()` de la Task 3 no se entera: `evalua` es de `EstrategiaPayloads`, no del protocolo `Estrategia`.

- [ ] **Step 1: Write the failing tests**

```python
def test_la_cota_nunca_se_queda_corta_sin_la_booleana():
    # solo la familia reflejo, que pide baseline: 3 payloads + 1 base = 4
    e = Escaneo(crudo, alcance, ...)   # con ESTRATEGIAS recortado a reflejo
    e.correr(lambda h: None)
    assert recibidas <= e.total

def test_el_baseline_se_pide_una_vez_con_dos_estrategias_a_la_vez():   # Review Focus 5
    # concurrencia 2, dos estrategias del mismo punto
    assert peticiones_al_valor_original == 1

def test_el_motivo_nombra_el_payload_que_se_mando():
    # el servidor refleja solo el 3er marcador; el motivo cita ese
    assert "'lzx9q7z'" in hallazgo.detail
```

- [ ] **Step 2: Run red.** El primer test es el que demuestra §2.6 del spec: hoy pasa solo porque la booleana compensa.

- [ ] **Step 3: Implementar.** Los cuatro cambios. `_eval_reflejo` pasa a `(cuerpo, estado, cab, payload)` y se registra en `reflejo` como `evalua_con_payload`; devuelve el motivo solo si **ese** payload está en el cuerpo. Nada de `inspect.signature`: el campo aparte dice explícitamente qué contrato usa cada estrategia, y adivinar la firma de una función de plugin es la clase de magia que falla en silencio.

- [ ] **Step 4: Run green.**

- [ ] **Step 5: Commit** — `fix(dast): la cota de peticiones era un techo por accidente`.

---

## Task 7: La decisión del barrido sale de `app.py`

**Files:**
- Modify: `src/luzxfer/core/tools/dast.py` (`preparar`)
- Modify: `src/luzxfer/tui/app.py:805-848` (`action_barrido`, `_correr_barrido`)
- Test: `tests/test_dast.py`, `tests/test_tui.py`

**Interfaces:**
- Produces: `dast.preparar(flujo: Flow, alcance: Alcance, *, pruebas_extra: list = ()) -> Escaneo`. Decide el `crudo` (`flujo.request.raw_bytes()`) y el `tls` (del esquema de `flujo.request.url`), y construye el `Escaneo`. Lanza `FueraDeAlcance` o `SinPuntos` como hoy.
- `action_barrido` queda con lo que es de la interfaz: el guardia de «ya corre» (ahora aborta, Task 2), el protocolo de dos pulsaciones, el aviso con la cota y el arranque del worker. No vuelve a mirar `request.url` ni a construir un `Escaneo` a mano.

- [ ] **Step 1: Write the failing tests**

En `tests/test_dast.py` — **sin importar `textual`**, que es el punto de la tarea:

```python
def test_preparar_saca_el_tls_del_esquema_del_flujo():
    e = preparar(flujo_https, Alcance.desde_texto("+objetivo.test:443"))
    assert e.tls is True and e.puntos

def test_preparar_pasa_el_cuerpo_en_bytes():
    assert isinstance(preparar(flujo_con_png, alcance).crudo, bytes)

def test_preparar_fuera_de_alcance_lanza_antes_de_mandar_nada():
    with pytest.raises(FueraDeAlcance):
        preparar(flujo_https, Alcance.desde_texto("+otro.test"))
```

En `tests/test_tui.py`, el test que ya existe de las dos pulsaciones de `b` sigue pasando sin cambios.

- [ ] **Step 2: Run red.**

- [ ] **Step 3: Implementar** `preparar` en `dast.py` y recortar `action_barrido` para que la llame.

- [ ] **Step 4: Run green.** Comprobar además la restricción que esta tarea existe para servir —que `core/` no arrastre `tui/`— con:

```bash
./venv/bin/python -c "import sys, luzxfer.core.tools.dast; assert 'textual' not in sys.modules"
```

No se usa un `grep` de textual sobre `tests/test_dast.py`: ese archivo ya importa Textual en dos tests viejos de integración (líneas 275 y 307) y eso no es deuda de esta tarea. Los tres tests nuevos de `preparar` son de núcleo puro por construcción.

- [ ] **Step 5: Commit** — `refactor(dast): la decision del barrido sale de la interfaz`.

---

## Task 8: App vulnerable propia (adelanta E1)

Especificación original: `docs/superpowers/plans/2026-11-02-dast-10x.md` §FASE E, Task E1. Se ejecuta **tal como está escrita ahí**, con una sola acotación: las clases del oráculo son las cinco familias que hoy existen (`reflejo`, `sqli_error`, `redireccion`, `traversal`, `sqli_boolean`), no las 16 de la matriz. Las demás se añaden cuando su familia exista.

**Files:**
- Create: `validacion/objetivo/app.py`, `validacion/objetivo/oraculo.json`, `validacion/__init__.py`
- Test: `tests/test_validacion_objetivo.py`

**Interfaces:**
- Produces: `arrancar(puerto=0) -> tuple[str, Callable[[], None]]` (url, parar), sobre `http.server` de la stdlib.
- Produces endpoints emparejados `/<clase>/vuln` y `/<clase>/safe` por cada clase de arriba, más `/lento/safe`, que tarda ~fijo y existe para el control de falsos positivos temporales de B2 cuando llegue.
- Produces `oraculo.json`: `ruta -> {clase, esperado: "tp" | "fp"}`.

- [ ] **Step 1: Write the failing tests** — `test_la_app_responde_vuln_y_safe_por_clase` (cada clase del oráculo tiene sus dos rutas y responden) y `test_el_endpoint_sqli_vuln_es_inyectable` (romper la comilla da una cadena de error SQL simulada; `safe` no).
- [ ] **Step 2: Run red.**
- [ ] **Step 3: Implementar** el handler por rutas y el `oraculo.json`.
- [ ] **Step 4: Run green.**
- [ ] **Step 5: Commit** — `test(validacion): app vulnerable propia con oraculo TP/FP`.

---

## Task 9: Runner de efectividad y score de Youden (adelanta E2)

Especificación original: `docs/superpowers/plans/2026-11-02-dast-10x.md` §FASE E, Task E2. Acotación: el umbral de ≥90 del spec del DAST **no** es criterio de aceptación aquí. El entregable es el instrumento y la línea base que imprima.

**Files:**
- Create: `validacion/efectividad.py`, `validacion/README.md`
- Test: `tests/test_efectividad.py`

**Interfaces:**
- Consumes: `dast.Escaneo` / `dast.preparar` (Task 7), `validacion.objetivo.app` y `oraculo.json` (Task 8).
- Produces: `puntuar(url, alcance, oraculo, *, estrategias) -> Reporte`. `Reporte` con `por_clase: dict[str, tuple[float, float, int]]` (tpr, fpr, n), `youden: float`, `score: int` (`round((tpr_medio + (1 - fpr_medio) - 1) * 100)`) y `markdown() -> str`. Cruza los candidatos del `Escaneo` con el oráculo por `(clase, ruta)`.

- [ ] **Step 1: Write the failing tests** — `test_youden_perfecto_da_100` (oráculo donde todo TP se detecta y ningún FP dispara), `test_un_fp_baja_la_especificidad`, `test_el_reporte_lista_tpr_y_fpr_por_clase`. Con un `Escaneo` real contra la app de la Task 8.
- [ ] **Step 2: Run red.**
- [ ] **Step 3: Implementar** `puntuar`, `Reporte` y `markdown`.
- [ ] **Step 4: Run green**, y correr el runner una vez para dejar el score actual anotado: es la línea base del proyecto.
- [ ] **Step 5: Commit** — `feat(validacion): runner de efectividad con indice de Youden`.

---

## Task 10: La documentación deja de mentir

**Files:**
- Modify: `README.md` §«Barrido activo (DAST)»
- Modify: `progress.md` (encabezado, «Verificado hoy», «Deuda conocida»)
- Modify: `docs/direccion.md` (bitácora)
- Modify: `CHANGELOG.md`, `pyproject.toml` (version)

**Interfaces:** ninguna. Es la tarea que cierra el criterio 9 del spec.

- [ ] **Step 1: Corregir el README.** Hoy dice literalmente «JSON todavía no se inyecta» (falso desde 0.12.0) y lista 4 familias «sobre los parámetros de la query y de un cuerpo de formulario». Son 5 familias sobre query, cuerpo, JSON, cabeceras, cookies, ruta y multipart. Añadir que `b` aborta y que las cookies de sesión no se fuzzean.
- [ ] **Step 2: Poner `progress.md` al día.** Hoy encabeza «luzxfer 0.6.0» con 550 tests y última verificación 2026-11-01: siete versiones menores por detrás. Rehacer «Verificado hoy» con los números reales de esta rama y mover a «hecho» las deudas que este plan cierra.
- [ ] **Step 3: Anotar en la bitácora de `direccion.md`** la entrada de esta consolidación, y que **el modo headless es lo siguiente** y tendrá su propio spec (es la consecuencia de la Task 7 y de la regla 2).
- [ ] **Step 4: Verificar.** `./venv/bin/python -m pytest` verde, `ruff check src tests validacion` limpio, y `./venv/bin/luzxfer --version` concuerda con `pyproject.toml`. Subir a `0.14.0`: cambia el comportamiento por defecto del barrido (abortable, alcance distinto), que es el criterio de versionado que el CHANGELOG declara.
- [ ] **Step 5: Commit** — `docs: README, progress y bitacora al dia (v0.14.0)`.

---

## Orden de ejecución

1→2→3 son independientes entre sí y pequeñas; en ese orden porque 1 es la de más riesgo si se queda sin arreglar. **4 antes de 5** (5 consume `raw_bytes()`). **6 después de 2** (toca `correr`). **7 después de 4** (pasa bytes) y **de 2** (el guardia cambia). **8 antes de 9**. **10 al final**, porque documenta lo que las nueve hicieron.
