# Estado del proyecto

Bitácora de avance de **luzxfer 1.0.0rc1**. Última verificación: **2026-12-06**.

Este archivo dice en qué punto está la herramienta de verdad: qué está hecho y
comprobado, qué está a medias, y qué falta. No repite el README (qué es la
herramienta), `docs/direccion.md` (hacia dónde va y por qué) ni el historial de
git (cómo se llegó aquí).

---

## Verificado hoy

Todo esto se corrió en esta máquina, no es recuerdo de la última sesión:

| comprobación | resultado |
| --- | --- |
| `./venv/bin/python -m pytest` | **970 pasan**, 1 saltado, ~4 min |
| `./venv/bin/ruff check src tests validacion` | **limpio** |
| `luzxfer --version` | `luzxfer 1.0.0rc1` |
| `./venv/bin/python -m validacion.efectividad` | 100/100, sintético y solo GET |

Los 2 avisos de la suite son de `ldap3`, una dependencia de mitmproxy.

**Los tests solo corren desde `./venv/bin/python -m pytest`**: el `python3` del
sistema tiene pytest pero no textual, y el venv tiene las dos cosas.

---

## Comparación con Burp (2026-11-01)

Con el roadmap propio terminado, la pregunta pasó a ser qué tiene Burp
que esto no. De ahí salieron tres huecos reales, dos ya cerrados:

| Burp | aquí |
| --- | --- |
| búsqueda en el historial | `/` — y **descomprime**, porque un `LIKE` de SQL no ve dentro de un gzip |
| Decoder | `d` — y enseña qué *podría* ser el texto en vez de pedir el formato a ciegas |
| Comparer | `y` — sobre los dos flujos marcados |
| Sequencer | **no**, y a propósito: una medida de entropía mal hecha da falsa confianza, que en una herramienta de seguridad es peor que no tenerla |

## Prueba de conjunto (2026-11-01)

Contra OWASP Juice Shop, con la herramienta entera y no por piezas:

```
capturado: 5 flujos, 2 candidatos
codigos vistos: [200]        <- los validadores de cache fuera, sin 304
codificaciones: ['br']       <- y brotli leido, no recortado
JSON reorganizado: si
barrido: 10 peticiones, 1 hallazgo
   [WSTG-INPV-05] error de SQL al romper la comilla en 'q'
mapa: 1 host, 5 rutas distintas
informe: 198 lineas de Markdown
```

El informe encontró una SQLi real **y aun así la lista como candidato**,
con la cobertura en 0,0 %, porque nadie la ha confirmado. Esa es la
disciplina que el proyecto se propuso desde el principio.

## Qué cambió en la 0.3.0

- **Intruder completo**, cuatro modos, con ritmo prudente de fábrica y
  resultados en tablas aparte del historial. Ver `CHANGELOG.md`.
- **Presentación del cuerpo** según lo que es: JSON indentado, binarios
  resumidos, `p` para el crudo.
- **Cacería de bugs**, nueve sospechas: cuatro reales, tres descartadas con
  motivo por escrito, dos que eran agujeros de cobertura. La peor fue el
  charset ignorado, que hacía invisible cualquier reflejo con acentos.

El detalle versión por versión está en [CHANGELOG.md](CHANGELOG.md), que
hasta la 0.2.0 figuraba aquí como deuda.

## Qué cambió en la 0.2.0

La razón del salto de versión es un **cambio de comportamiento por defecto**: la
0.1.0 perdía el historial al salir y la 0.2.0 lo guarda.

### Sesiones (lo nuevo grande)

- El default deja de ser `:memory:`. Sin argumentos se retoma la última sesión;
  `-s NOMBRE` abre o crea una; `--sesiones` las lista y sale; `s` abre el
  selector dentro de la TUI.
- Los nombres pasan por una **lista blanca**, porque el nombre lo escribe el
  usuario y se vuelve una ruta de archivo. Sin eso, `-s ../otro` escribe fuera
  del directorio.
- El listado abre en **solo lectura**: asomarse no crea ni migra nada, y un
  `.db` corrupto sale marcado como ilegible en vez de tumbar el selector. Con
  el directorio de solo lectura —como se guarda evidencia— hay un respaldo con
  `immutable=1`, sin el cual toda sesión sana se reportaría como ilegible.
- **No se borra la sesión abierta**: el `Store` seguiría escribiendo en un
  archivo que ya no está.

### Los seis cabos sueltos de la 0.1.0, cerrados

1. ~~`Store.set_note()` sin forma de llamarse~~ → tecla `n`, con la nota
   precargada al reabrir y vacía para borrarla.
2. ~~`Finding` con cuatro campos que nada escribía~~ → `v` confirma un
   candidato. **`severity`, `cvss_vector` y `justification` siguen dormidos a
   propósito**, esperando al reporte: inventarles interfaz ahora sería
   construir contra un formato de entregable que no está decidido.
3. ~~Truncado silencioso a 1000 flujos~~ → límite explícito de 5000 y la barra
   dice `mostrando 5000 de 12431`, respetando el filtro activo.
4. ~~`tui/widgets/` vacío~~ → borrado.
5. ~~Brotli sin avisar~~ → ver abajo, resultó ser mucho más grave.
6. ~~README prometiendo PyPI y un GitHub inexistentes~~ → instalación desde
   fuente y URLs reales.

### Brotli: estaba mal clasificado

Lo tenía anotado como cosmético. El daño real era que `decoded_body()` devolvía
los bytes comprimidos, así que **el detector buscaba reflejos en basura binaria
y devolvía lista vacía** — falso negativo silencioso, el mismo fallo ya
corregido para gzip, y hoy el caso común porque brotli es el default de nginx,
Cloudflare y Express.

Tres respuestas: el motor recorta el `Accept-Encoding` (cero dependencias,
funciona en Termux), el extra `[br]` descomprime de verdad, y si ni lo uno ni
lo otro la interfaz lo dice **y avisa de que el detector tampoco pudo leer ese
cuerpo**.

### Otras

- Vista combinada de petición y respuesta con `t` o con el botón, al estilo
  Burp, con la preferencia guardada. Estrena la tabla `meta`, que llevaba en el
  esquema sin usarse desde la primera versión.
- `Store` acepta un `timeout`: `add_flow()` se llama desde el bucle de la
  interfaz, y cinco segundos esperando un bloqueo son cinco de TUI congelada.
- `count_flows()` acepta los mismos filtros que `list_flows()` y comparten un
  único `_where()`.
- El aviso de «truncado» medía el cuerpo comprimido: mentía con cualquier gzip.

---

## Lo que falta

**En candidata a 1.0 (desde el 2026-12-06): solo arreglos.** Sale la 1.0 si
aguanta una o dos semanas de uso real sin perder datos ni romperse. Antes de
publicarla conviene: instalación con `pipx`, probar en Termux, avisar en el
Intruder de los cuerpos binarios y un README más corto con capturas.

**Ahora manda la interfaz** (decisión del 2026-12-06). El DAST queda
congelado: arreglos sí, familias nuevas no, hasta que demuestre que ahorra
tiempo. Para más adelante, un inventario pasivo de tecnologías y versiones.

El roadmap original está completo. Queda el plan del DAST
(`docs/superpowers/plans/2026-11-02-dast-10x.md`):

1. **Confirmación por tiempo (B2)**, y con ella SQLi por tiempo e inyección
   de comandos.
2. SSTI, XSS por contexto, LDAP/NoSQL, CRLF y host-header (B5 a B8).
3. Canal fuera de banda (C) y crawler con correa (D).
4. **Validación:** servir POST en el objetivo local y medir contra labs
   reales. Hoy el 100/100 solo detecta regresiones.
5. Modo sin interfaz, con su propio spec.

**IA: aplazada sin fecha**, y no por razones técnicas. Ver la decisión 3 de
`docs/direccion.md`.

---

## Pedido por el usuario, pendiente

Detectado probando la 0.2.0 contra OWASP Juice Shop el **2026-10-31**. Se
atiende cuando mejor encaje con el desarrollo, no de inmediato.

**Dos de los tres se resolvieron** en la 0.3.0: el `.woff` (ahora los
binarios se resumen con volcado hexadecimal) y las redirecciones, que
resultaron ser 304 de caché y no redirecciones. Queda:

**Los tres se resolvieron** (2026-11-01): pestañas del repeater que
persisten, seguir redirecciones con `ctrl+r`, y los binarios resumidos con
volcado hexadecimal. También la interceptación sobre mitmproxy.

Lo que queda de aquella lista, por si hace falta el contexto:

3. ~~**Mostrar los binarios como binarios.**~~ Una respuesta `font/woff` de 40 KB
   se pinta como 40 KB de basura. **No es un fallo de decodificación** —el
   usuario ya sospechó que era un falso positivo y acertó—, es un archivo
   binario mostrado como texto. Debería decir `40.904 bytes de font/woff
   (binario)` y ofrecer un volcado hexadecimal, en vez de llenar el panel.
   Mismo principio que el aviso de brotli: si no se puede leer, decirlo.

## Auditoría del 2026-11-01

Pasada sobre el conjunto, con el núcleo ya completo. Tres hallazgos
reales y una decisión de no hacer algo.

1. **El coste por flujo crecía con el historial, otra vez.** Medido: 325
   flujos/s con 500 en la tabla, 225/s con 2500. La causa no eran los
   `COUNT(*)` —cuestan 0,03 ms— sino `move_cursor`, que cuesta en
   proporción al tamaño de la tabla: **el 94 % del tiempo de ingerir un
   flujo**. Los saltos se agrupan ahora por ciclo de refresco. Resultado:
   **~2100 flujos/s, plano hasta 6500 de historial**.
2. **Un detector de plugin que reventaba se anotaba y no lo leía nadie.**
   `Registro.fallos` solo se tocaba en un test. El mismo fallo silencioso
   de brotli y de los 304. Ahora se avisa una vez por fallo distinto y la
   barra lo marca.
3. **Un evento rezagado reventaba al salir.** `on_unmount` cierra el
   `Store`, pero un `RowHighlighted` que llegue después seguía
   consultándolo: `sqlite3` lanzaba «Cannot operate on a closed database»
   y el usuario veía un traceback justo al cerrar.

**Lo que decidí NO hacer: dividir `app.py`** (780 líneas, el archivo más
grande con diferencia). Un *mixin* por subsistema no reduciría el
acoplamiento —todos seguirían llamando a `self.query_one`, `self.store` y
`self.notify`—, solo lo repartiría entre más archivos y haría más difícil
saber dónde vive cada método. En Textual la App *es* el coordinador y ese
acoplamiento es inherente. Partirlo sería cosmético.

Dos detalles del método, por si sirven de lección:

- La primera versión del arreglo de rendimiento usaba un umbral de 50 ms
  de reloj. Funcionaba y **rompía un test de la 0.1.0 de forma
  intermitente**: un comportamiento que depende de lo rápido que vaya la
  máquina es un fallo esperando. Se cambió por agrupar un salto por ciclo
  de refresco, que agrupa igual y siempre hace lo mismo.
- Añadir filas a un `DataTable` dispara `RowHighlighted`. Recalcular ahí
  «¿estoy siguiendo el tráfico?» lo apagaba a mitad de ráfaga, que es
  cuando más falta hace. La decisión se toma al encolar el salto, no al
  ejecutarlo.

## Deuda conocida que sigue abierta

1. **Cambiar de sesión en caliente no está implementado.** Elegir otra en el
   selector te dice qué comando la abre. Reemplazar el `Store` vivo con el
   motor corriendo y flujos entrando es un problema distinto del de no perder
   el historial.
2. **`severity`, `cvss_vector` y `justification` siguen sin escribirse.**
   Esperan al reporte, a propósito.
3. **La preferencia de vista es por sesión, no global.** Cuando aparezca la
   segunda preferencia global —el límite de peticiones del DAST, o si la
   interceptación arranca encendida— esto gradúa a `dir_datos()/config`.
4. **`listar()` deja `-shm` y `-wal` detrás.** Leer una base WAL necesita el
   índice de memoria compartida aunque solo se lea, y una conexión de solo
   lectura no puede borrarlo. Basura inofensiva que limpia la siguiente
   conexión de escritura; documentada en el docstring de `resumen()`.
5. **El detector lee el cuerpo entero sin límite.** 50 MB cuestan 0,07 s pero
   131 MB de pico. **Se deja así a propósito:** recortar crearía falsos
   negativos —un reflejo más allá del corte dejaría de verse—, que es la
   clase de fallo contra la que pelea medio proyecto. Documentado, no
   arreglado.

---

## Reglas de diseño que no se negocian

Las siete están en `docs/direccion.md` con su razonamiento. En corto: nadie
habla con un motor concreto, `core/` no importa de `tui/`, cero dependencias
nativas en el camino por defecto, lo que escribes es lo que viaja, nada activo
sin alcance, candidato no es hallazgo, y cada incremento deja la herramienta
funcionando con sus tests y `ruff` limpio.

---

## Cómo trabajar en esto

```bash
cd /home/davy/HERRAMIENTAS/luzxfer

./venv/bin/python -m pytest -q          # 970 tests, ~4 min
./venv/bin/ruff check src tests validacion   # linter
./venv/bin/luzxfer --sesiones           # que hay guardado
./venv/bin/luzxfer -s lab -u http://127.0.0.1:8099   # modo inverso
```

Para probar contra un lab local hay que usar **modo inverso**, porque los
navegadores basados en Chromium nunca mandan `localhost` ni `127.0.0.1` por un
proxy configurado. Y el motor integrado **no intercepta HTTPS**: un `CONNECT`
contesta 501 explicando por qué.
