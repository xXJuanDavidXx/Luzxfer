# luzxfer

Proxy de interceptación y banco de trabajo de pentesting web que vive en tu
terminal.

Construido alrededor de la [OWASP WSTG](https://owasp.org/www-project-web-security-testing-guide/)
y no alrededor de las peticiones: lleva la cuenta de qué pruebas has hecho
contra qué endpoints, ata los hallazgos al tráfico que los demuestra, y
conserva ese estado entre sesiones.

> **Estado: alfa.** Funcionan el núcleo, las sesiones con nombre, el
> historial, el repeater, el Intruder, el alcance, el mapa del sitio y la
> interceptación en vuelo, el barrido activo y la matriz de cobertura WSTG
> con generación de informes. Ver el roadmap,
> y [CHANGELOG.md](CHANGELOG.md) para lo que cambió en cada versión.

---

## Por qué otro más

Burp es excelente y esto no pretende reemplazarlo. Existe por tres huecos:

- **Corre donde Burp no puede.** Una aplicación de terminal sin dependencias
  nativas funciona por SSH y en Android bajo Termux, donde ninguna
  herramienta con JVM va a funcionar.
- **Está organizado por metodología, no por herramienta.** Burp conoce tus
  peticiones; no sabe qué pruebas de la WSTG le debes todavía al cliente. Esa
  contabilidad suele acabar en una hoja de cálculo aparte.
- **La evidencia va pegada al hallazgo.** Un hallazgo guarda los flujos
  exactos que lo demuestran, así que la PoC no se reconstruye a mano a la
  hora del informe.

## Instalación

Todavía no está en PyPI. Desde las fuentes:

```bash
git clone https://github.com/xXJuanDavidXx/Luzxfer
cd Luzxfer
pip install -e .
```

Python 3.10+. La única dependencia de ejecución es
[Textual](https://textual.textualize.io/). Todo lo demás es librería estándar,
a propósito: eso es lo que lo mantiene instalable en Termux, donde no hay
*wheels* precompilados y cualquier extensión en C o Rust se compila en el
teléfono.

Hay dos extras opcionales. Los dos compilan y por eso ninguno funciona en
Termux — justamente por eso son extras y no dependencias:

```bash
pip install -e '.[mitm]'   # interceptación HTTPS (ver «Interceptar HTTPS»)
pip install -e '.[br]'     # leer cuerpos en brotli (ver Compresión)
```

Para interceptar sitios `https://` con el navegador no basta con instalar
`[mitm]`: hay que confiar en la CA. El paso a paso está en
[Interceptar HTTPS, paso a paso](#interceptar-https-paso-a-paso).

## Uso

```bash
luzxfer                              # retoma tu última sesión, proxy en :8080
luzxfer -s acme-corp                 # abre o crea una sesión con nombre
luzxfer --sesiones                   # lista lo guardado y sale
luzxfer -p 9090                      # otro puerto
luzxfer -u http://127.0.0.1:8099     # modo inverso, para un lab local
luzxfer -s acme-corp --no-engine     # revisar una sesión sin levantar el proxy
luzxfer -d ~/trabajo/objetivo.db     # archivo de sesión en una ruta tuya
luzxfer -d :memory:                  # efímera, se pierde al salir
luzxfer -H 0.0.0.0                   # escuchar en toda la red — lee «Seguridad»
luzxfer --version                    # la versión y salir
```

`-H/--host` es la única bandera que saca el proxy de `127.0.0.1`. Por
omisión escucha solo en loopback, que es lo correcto en casi todos los
casos; cambiarlo abre tu proxy a quien comparta la red. La sección
[Seguridad](#seguridad) explica por qué eso importa más de lo que parece.

### Sesiones

**Cerrar luzxfer no pierde tu historial.** Las sesiones viven en
`~/.local/share/luzxfer/sesiones/` (o bajo `$XDG_DATA_HOME`), un archivo
SQLite cada una, con el tráfico, los candidatos, tus notas y tus marcas.
Arrancar sin argumentos reabre la última que usaste.

`s` abre el selector: qué hay guardado, cuánto tiene cada sesión, cuál está
abierta. Lee en solo lectura, así que asomarse no toca nada. No borra la
sesión que tienes abierta: el `Store` seguiría escribiendo en un archivo que
ya no está y perderías el trabajo del día.

Los nombres pasan por una lista blanca (letras, dígitos, `.`, `_`, `-`,
empezando por alfanumérico, 64 como máximo). El nombre se convierte en un
nombre de archivo, y una herramienta que reenvía peticiones arbitrarias no
tiene por qué escribir además rutas arbitrarias.

### Laboratorios en localhost

**Los navegadores no mandan `localhost` ni `127.0.0.1` por el proxy.** La
página carga, pero luzxfer no ve nada y parece que la interceptación falla.
Hay tres salidas:

- **Firefox:** en `about:config`, pon
  `network.proxy.allow_hijacking_localhost` en `true`.
- **Chrome, Chromium o Brave:** arráncalo con
  `--proxy-bypass-list="<-loopback>"`.
- **Sin tocar el navegador:** `luzxfer -u http://localhost:3000` y abre
  `http://127.0.0.1:8080`. luzxfer reenvía a tu aplicación.

Si tu aplicación ya usa el 8080, cambia el de luzxfer con `-p 8081`. En el
alcance, `localhost`, `127.0.0.1` y `::1` cuentan como el mismo host.

### Teclas

**`?` abre la lista completa**, agrupada por para qué sirve cada tecla y
construida a partir de tus atajos reales: si remapeaste alguno, ahí sale el
tuyo.

El pie de la pantalla solo muestra seis —`?`, `r`, `x`, `/`, `w`, `q`—
porque solo cabe una fila y a ochenta columnas no entran más. Las otras
dieciocho funcionan igual; lo que decide `show` es qué se pinta, no qué
responde.

| tecla | hace |
| --- | --- |
| `?` | **todas las teclas, agrupadas** |
| `j` / `k` o flechas | moverse por el historial |
| `f` | filtrar por url |
| `/` | buscar en url, cabeceras y cuerpos |
| `d` | conversor: base64, url, hex, html, JWT |
| `r` | abrir el repeater (el banco de trabajo, con sus pestañas) |
| `R` | mandar el flujo seleccionado al repeater, en pestaña nueva |
| `i` | abrir el Intruder sobre el flujo seleccionado |
| `t` | petición y respuesta lado a lado, y volver |
| `p` | alternar entre el cuerpo reorganizado y el crudo |
| `n` | escribir una nota en el flujo |
| `m` | marcar un flujo |
| `y` | comparar los dos flujos marcados |
| `u` | exportar: `curl`, petición cruda, respuesta cruda |
| `v` | confirmar el candidato seleccionado como hallazgo |
| `a` | alcance: qué entra en el contrato |
| `o` | ver solo el alcance, o todo el tráfico |
| `O` | ordenar el historial por código, tamaño o tiempo (o clic en la columna) |
| `f3` | buscar dentro de la respuesta; también en el repeater |
| `z` | ampliar el detalle, luego el historial, y volver |
| `+` `-` | alto del detalle (o arrastra la línea con el ratón) |
| `>` `<` | ancho del panel izquierdo del detalle (o arrastra la línea) |
| `e` | mapa del sitio |
| `x` | interceptar: parar las peticiones antes de que salgan |
| `b` | barrido activo sobre el flujo seleccionado |
| `w` | matriz de cobertura WSTG e informe |
| `s` | sesiones |
| `c` | borrar el historial, con confirmación; se quedan los flujos marcados, con nota y la petición de cada candidato |
| `g` / `G` | primer / último flujo |
| `esc` | devolver el foco al historial |
| `q` | salir |

`t` y el botón que está junto al filtro hacen lo mismo: petición y respuesta
en dos columnas en vez de dos pestañas, como Burp deja distribuirlas. La
pestaña de candidatos sigue alcanzable en los dos modos, y la elección se
recuerda con la sesión.

### Exportar

`u` saca el flujo de la herramienta en tres formas —`curl`, petición cruda y
respuesta cruda— que se recorren con `tab`. `ctrl+y` lo manda al
portapapeles; el texto está en un editor seleccionable porque el
portapapeles viaja por una secuencia de escape que muchos terminales
ignoran, y prometer que funcionó sería la manera de acabar pegando una
cadena vieja en un informe.

El `curl` reproduce lo que viajó, no algo parecido. De ahí tres decisiones
que parecen quisquillosas:

- **Todo va entre comillas**, aunque no haga falta. Editar el cuerpo del
  comando es justo para lo que se exporta, y un `&otro=1` añadido a mano a
  un argumento desnudo parte el comando en dos y manda el proceso al fondo.
- **`--data-raw`, nunca `-d` ni `--data-binary`.** Esto no es estilo: `-d` y
  `--data-binary` interpretan un `@` inicial como «lee este archivo del
  disco y mándalo». Un cuerpo capturado que empiece por `@/etc/passwd`
  convertiría el comando exportado en una fuga de archivos de la máquina de
  quien lo pegue. Hay un test que ejecuta el comando de verdad para
  comprobarlo — **y encontró este fallo** cuando el código usaba
  `--data-binary`.
- **Las cabeceras salen todas, `Content-Length` incluida.** curl calcularía
  la suya, pero quitarla haría que el comando mandase algo distinto de lo
  capturado. Si editas el cuerpo, ajústala o bórrala: sale un aviso
  recordándotelo.

Un cuerpo que no es texto —con un NUL, o que no decodifica— viaja en base64
y se deshace en la tubería con `base64 -d`. El comando queda más largo, pero
manda los mismos bytes, que es el único criterio que cuenta.

### Comparar

Marca dos flujos con `m` y pulsa `y`. «¿Qué cambió entre estas dos
respuestas?» es la pregunta que sigue a casi todo lo que hace el
Intruder: la misma petición con otro payload, o con otra sesión, y la
diferencia es el hallazgo.

```
comparar · flujos 1 y 2 · respuesta · −1 +1   tab cambia de lado

  HTTP/1.1 200 OK
  Content-Type: application/json

  {
    "usuario": "admin",
-   "rol": "administrador",
+   "rol": "invitado",
    "saldo": 1000
  }
```

`tab` alterna entre comparar las peticiones y las respuestas.

Se eligen con `m` porque ya existía: inventar otra forma de elegir dos
flujos cuando la herramienta ya tiene una sería dar dos maneras de hacer
lo mismo.

Se comparan los cuerpos **descomprimidos**. Dos respuestas con el mismo
contenido pueden tener bytes gzip distintos —basta con que el servidor
ponga otra marca de tiempo—, y comparar lo guardado diría que difieren
cuando son idénticas: te invitaría a buscar una diferencia que no existe.

### Conversor

`d` abre el conversor, y **no vacío**: busca en la petición el valor más
prometedor —un JWT en `Authorization`, una cookie, un parámetro que
parezca codificado— y lo trae ya dentro, diciendo de dónde salió.
Abrirlo vacío obliga a copiar a mano justo lo que la herramienta tiene
delante.

En vez de pedirte que elijas un formato a ciegas, enseña **qué podría
ser** el texto:

```
conversor  ·  de Authorization   ctrl+e codifica (base64) · esc cierra

── jwt ──
--- cabecera ---          --- cuerpo ---
{                         {
  "alg": "HS256",           "sub": "admin",
  "typ": "JWT"              "rol": "administrador"
}                         }

La firma NO se comprueba: esto solo abre el token.
```

Una interpretación solo se ofrece si el resultado **se puede leer** y
**cambia algo**. Decir que algo es base64 cuando al abrirlo sale basura
binaria manda a perseguir un fantasma, y una lista que siempre tiene
opciones no informa: si no se reconoce nada, lo dice.

`ctrl+e` codifica, recorriendo base64, url, hex y html.

### Buscar

`f` filtra por URL: es una consulta SQL y va en vivo mientras tecleas.

`/` busca el texto **en todo** — URL, cabeceras y cuerpos, de la petición
y de la respuesta, sin distinguir mayúsculas. Es la respuesta a «¿dónde
aparece este token?».

Van en teclas distintas porque cuestan distinto, y mezclarlas haría que
teclear en el filtro se volviera lento sin que se entienda por qué.

**Lo que no se puede hacer con un `LIKE` de SQL**, y esa es la razón de
que exista: el cuerpo guardado son los bytes tal como llegaron, así que
dentro de un gzip la aguja no está en claro. Un `LIKE` parecería
funcionar y se dejaría fuera casi todo el HTML de un objetivo real, en
silencio. Medido: buscar en 4001 respuestas comprimidas cuesta 0,07 s, y
el `LIKE` habría encontrado cero.

### Cómo se muestra un cuerpo

Un JSON minificado de dos mil caracteres en una línea no se puede leer, así
que se indenta. Un `.woff` de cuarenta kilobytes volcado como texto es peor
que inútil, así que se resume y se vuelca en hexadecimal. `p` alterna entre
eso y los bytes tal como llegaron.

**El crudo importa:** a veces el espaciado, una clave repetida o un escape
raro *son* el hallazgo, y eso solo se ve sin reorganizar. Y nunca se miente
sobre lo que llegó: si el cuerpo se reorganizó, si se recortó, o si el
servidor dijo JSON y mandó algo que no lo es, queda dicho encima.

### Repeater

**`r` abre el banco de trabajo; `R` le manda el flujo seleccionado** en una
pestaña nueva. Son dos gestos distintos a propósito: abrir el repeater para
mirar lo que ya tienes no debería ensuciarlo con la petición que estuviera
bajo el cursor. La combinación sirve igual que seleccionar y pulsar.

```
tab editor/respuesta · ctrl+s enviar · ctrl+w cerrar pestaña · f2 renombrar · ctrl+f formatear JSON · ctrl+r seguir redirecciones · esc cerrar
```

**Las pestañas sobreviven a cerrar la pantalla y a cerrar la herramienta.**
Una petición que has pasado veinte minutos afinando es justo lo que no se
puede perder. Se guarda la petición y no la respuesta: lo que cuesta es lo
que escribiste tú, y la respuesta se vuelve a pedir en un segundo.

`tab` mueve el foco entre el editor y el panel de respuesta: una respuesta
más alta que el panel se desplaza desde ahí. `ctrl+f` (o el botón «formatear
JSON») reorganiza el cuerpo JSON de la petición para leerlo — solo el
cuerpo, nunca las cabeceras, y solo si de verdad es JSON válido; si no, te
lo dice y no toca nada.

`ctrl+r` alterna seguir redirecciones, hasta cinco. Por defecto **no las
sigue**, igual que el proxy: un `30x` se enseña tal como lo mandó el
servidor, y seguirlo sin pedirlo escondería la respuesta que viniste a
mirar. Cuando las sigue, la salida dice por dónde pasó — el camino importa
tanto como el destino. Una redirección a **otro host** no se sigue nunca:
eso sería dejar que el objetivo saque la herramienta de su alcance.

El `Content-Length` se recalcula al enviar, porque editar una petición
cruda a mano y olvidarlo es el error más común que existe.

**Lo que escribes es lo que viaja.** El repeater escribe a un socket crudo en
vez de pasar por una librería HTTP, así que las cabeceras duplicadas siguen
duplicadas, no se añade ninguna a tus espaldas, y los métodos no estándar
salen tal como los escribiste. Un repeater que ordena tu petición no sirve
para probar qué hace el servidor con la desordenada. Además habla TLS por su
cuenta, así que llega a objetivos HTTPS aunque el motor integrado no los
intercepte. El envío va fuera del hilo de la interfaz: un objetivo lento
nunca congela la pantalla.

## Intruder

`i` abre el Intruder sobre el flujo seleccionado.

```
ctrl+t   envolver la selección (o la palabra bajo el cursor) en §
ctrl+y   cargar payloads     ctrl+l   lanzar     ctrl+x   abortar
ctrl+o   ordenar por largo   enter    ver la petición de una fila
```

Los marcadores son `§`, como en Burp, para que una petición copiada de allí
se pegue y funcione. Como `§` no está en la mayoría de teclados, `ctrl+t` lo
inserta y nunca hace falta escribirlo.

**Los cuatro modos:**

| modo | conjuntos | qué hace |
| --- | --- | --- |
| `sniper` | 1 | una posición a la vez; las demás conservan su valor |
| `ariete` | 1 | el mismo payload en todas las posiciones a la vez |
| `horquilla` | uno por posición | los conjuntos en paralelo, en el mismo paso |
| `racimo` | uno por posición | producto cartesiano de todos |

En el cuadro de payloads, una línea con `---` separa un conjunto del
siguiente, y una línea que empieza por `@` es la ruta de un archivo de
payloads: pegar una lista entera a mano no es viable.

**`ctrl+y` (o el botón «cargar») trae los payloads sin teclearlos:** un
diccionario desde un archivo, o un rango numérico de A a B con paso y
relleno de ceros opcional — para IDs tipo `00042`. Lo cargado se añade a lo
que ya haya en el cuadro. Una ruta que no existe o un rango al revés se
avisan y dejan corregir, sin cerrar nada.

**Cada fila de resultados abre su petición con `enter`.** Ver que una mide
distinto no basta: hay que poder mirar qué se mandó. La petición se
reconstruye con la misma función que usó el ataque, así que es lo que
viajó, no una aproximación. La respuesta no se guarda por fila a propósito —
un ataque de un millón no puede retener un millón de cuerpos en memoria —;
para ver el cuerpo entero de un caso, **`ctrl+r` (o el botón) manda esa
petición al repeater**, que hereda el TLS correcto, y allí se afina y se
mira la respuesta completa.

**Ordenar por largo (`ctrl+o`) es el gesto central**, no un adorno. En un
fuzzing de credenciales o de IDOR lo que delata el acierto casi nunca es el
código de estado — suelen ser todos 200 — sino que una respuesta mida
distinto a las demás:

```
#   payload                      cod     largo     ms  grep
4   juice                        200     20367    248  apple, Juice
0   apple                        200      1617     13  apple, Juice
2   <script>alert(1)</script>    200        30    431
3   xyzzy                        200        30    335
1   ' OR 1=1--                   400         0    502
```

**El ritmo viene prudente de fábrica:** 4 peticiones concurrentes y un tope
de 10 por segundo, con el ritmo a la vista y `ctrl+x` para abortar. El tope
es del ataque entero y no de cada hilo, así que subir la concurrencia no lo
multiplica. Por encima de mil peticiones, `ctrl+l` pide confirmarse otra vez.
Esto se dispara contra sistemas de otros: un Intruder que de fábrica tumba el
entorno de un cliente es una llamada telefónica, no un hallazgo.

Los resultados **no entran al historial**: van a su propia tabla dentro de la
sesión. Diez mil peticiones volverían el historial inservible para lo que es,
y el detector correría sobre las diez mil generando miles de candidatos
basura.

## Interceptación

`x` la enciende y la apaga. **Arranca apagada**: encenderla sola sería
colgarte el navegador sin que lo hubieras pedido, porque una petición
detenida es una pestaña que no carga.

Con ella encendida, cada petición se para **después** de los retoques del
proxy y **antes** de salir, así que lo que ves es exactamente lo que va a
viajar:

```
[ INTERCEPTACION: ON ]   cola: 3

POST /api/login HTTP/1.1
Host: objetivo.com
Content-Type: application/json

{"user":"admin","pass":"x"}

ctrl+f soltar · ctrl+d descartar · ctrl+x apagar · esc cerrar
```

Los atajos llevan `ctrl` aunque sean más largos de teclear: esto es un
editor, y una `f` suelta escribiría una `f`.

Esto es lo que separa luzxfer de un visor de tráfico. El repeater manda
una **segunda** petición; contra un token de un solo uso, un CSRF que se
quema o un pago irrepetible, eso no sirve. Aquí el servidor nunca ve la
original.

**Editar el `Host` no cambia a dónde va la petición.** Es deliberado: así
se prueba inyección por Host header. **Descartar corta la conexión sin
contestar**, que es lo que descartar significa — inventar una respuesta
falsearía lo que el cliente cree que pasó.

Dos salvaguardas, porque una petición detenida es tráfico tuyo retenido:

- Si nadie contesta en 120 segundos, **la petición sale sola**. Dejarte el
  navegador colgado para siempre es peor que dejar pasar algo.
- Al apagar la interceptación o cerrar la herramienta, todo lo detenido
  sale. Nunca queda nada esperando una decisión que ya no va a llegar.

Una línea de petición HTTP son tres partes separadas por espacios, así que
un payload con espacios se corta al reenviar. Se avisa antes de mandarlo y
se puede insistir: la última palabra es tuya, puede que estés probando
justo eso.

## Mapa del sitio

`e` abre el árbol. El historial responde «qué pasó y en qué orden»; el
mapa responde «qué forma tiene el objetivo». Mirando tres mil filas no se
ve que existe un `/admin/` con tres rutas dentro, y eso es lo que uno vino
a buscar.

```
objetivo.com  ×9
  /  200
  admin  no pedido
    panel  302
  api  no pedido  ×4
    v1  no pedido  ×3
      basket  200
      users  200
        7  403
  login  200  401  ×2
```

**`no pedido` es la pista más barata que da el mapa:** `/admin` existe en
el árbol solo porque alguien pidió `/admin/panel`. Nadie ha tocado
`/admin` todavía, y a lo mejor contesta algo.

El contador dice cosas distintas según la fila, y por eso se elige uno
solo: en una ruta visitada, cuántas veces se pidió **esa** ruta; en un
tramo no pedido, cuánto hay debajo. `login ×2` significa que se pidió dos
veces, no que tenga dos hijos.

`enter` sobre una rama lleva al flujo que la produjo, en el historial. Ver
la forma no sirve de nada si volver al detalle cuesta.

El mapa se arma del tráfico que ya se capturó, sin pedirle nada al
servidor: esto ordena, no rastrea. Y respeta el alcance si lo tienes
filtrando.

## Alcance

`a` abre el alcance. Se edita como texto, una regla por línea, porque un
alcance se copia del correo donde el cliente lo definió, se pega, se
retoca y a veces acaba en el informe: como texto eso funciona, y como
formulario no.

```
+objetivo.com          incluir ese host, cualquier puerto
+*.objetivo.com        y sus subdominios, con la raíz dentro
+objetivo.com:8080     solo ese puerto
+objetivo.com/api/     solo bajo esa ruta
-admin.objetivo.com    excluir; excluir siempre gana
```

Si todavía no hay alcance, se propone el host del flujo que estés mirando
—el «Add to scope» de Burp—, sin el puerto: una aplicación suele repartirse
entre el 80 y el 443, y un alcance atado a un puerto deja la mitad fuera
sin avisar.

**El alcance filtra la vista y lo que la herramienta origina, nunca la
captura.** Descartar tráfico al capturarlo lo pierde para siempre, y en un
pentest el tráfico que tiraste es justo el que no puedes recuperar. El
proxy sigue guardándolo todo; lo que el alcance decide es qué se enseña
(`ctrl+f` dentro de la pantalla), qué analiza el detector, y contra qué
puede disparar el barrido activo.

Al guardar tu primer alcance, el historial y los candidatos pasan a mostrar
solo ese objetivo; `o` alterna con todo el tráfico. La cobertura y el informe
solo cuentan candidatos del alcance, si hay uno, y la interceptación solo
para peticiones de tu objetivo.

Dos reglas, una por cada forma de equivocarse:

- **Excluir siempre gana.** Dejar dentro algo ajeno es, en un contrato, un
  problema legal y no un bug.
- **Sin reglas, todo está dentro.** Dejar fuera algo que sí estaba dentro es
  trabajo perdido. El alcance se estrecha a propósito, nunca por descuido.

El host no distingue mayúsculas y la ruta sí: en un servidor real `/API` y
`/api` pueden ser cosas distintas.

## Cobertura WSTG e informe

`w` abre la matriz. **Esto es la razón de ser del proyecto:** Burp conoce
tus peticiones, no sabe qué pruebas de la metodología le debes todavía al
cliente. Esa contabilidad suele acabar en una hoja de cálculo aparte.

Las 97 pruebas de la WSTG v4.2, con sus identificadores y títulos tomados
del documento oficial. Cada una tiene un estado:

| estado | de dónde sale |
| --- | --- |
| `no probado` | nadie la ha mirado — lo que falta por hacer |
| `con candidatos` | hay evidencia automática, nadie ha dictaminado |
| `pasa` | la pones tú, con espacio |
| `FALLA` | hay un hallazgo **confirmado** con ese ID |
| `no aplica` | la pones tú; sale del denominador |

**La evidencia gana a la opinión.** Si marcas una prueba como que pasa y
luego confirmas un hallazgo con ese ID, la matriz dice `FALLA` y el
espacio no la cambia. Un informe que diga que una prueba pasó teniendo
una vulnerabilidad confirmada debajo no se puede entregar.

**No haber mirado y no aplicar no son lo mismo.** Se cuentan aparte, y lo
que no aplica sale del porcentaje: si una prueba no tiene sentido en este
objetivo no es trabajo pendiente, y meterla en el denominador haría
parecer que falta algo que no falta. Un candidato sin dictaminar tampoco
cuenta como cobertura.

`ctrl+g` escribe el informe en Markdown a
`~/.local/share/luzxfer/informes/`: alcance, resumen por estado, hallazgos
confirmados con sus flujos de evidencia, la matriz entera y los candidatos
sin confirmar en un apéndice que dice en voz alta que **no son hallazgos**.

Un detalle que importa: hay cabeceras de seguridad —CSP,
`X-Content-Type-Options`, `Referrer-Policy`— que **no tienen prueba propia
en la v4.2**, y se reportan sin ID en vez de tomar prestado uno ajeno para
que la matriz parezca más completa.

## Barrido activo (DAST) — experimental

> **Experimental.** Es una primera pasada rápida sobre una petición que tú
> eliges. Que no encuentre nada no significa que el sitio sea seguro. Se
> mantiene y se corrige, pero no forma parte de lo que la 1.0 garantiza.

`b` lanza un barrido sobre el flujo que tengas seleccionado. **Es lo único
de luzxfer que manda peticiones por su cuenta**, así que lleva correa:

1. **Exige alcance.** Sin alcance configurado no corre, y no corre contra
   nada que el alcance no autorice. Mirar de más es ruido; disparar de más
   puede ser el contrato.
2. **Se dispara a mano**, sobre una petición que elegiste. No rastrea, no
   descubre, no se lanza solo. La primera `b` dice cuántas peticiones
   saldrían como mucho y a qué destino; la segunda las manda. Con un
   barrido en marcha, `b` lo aborta, y salir de luzxfer también.
3. **Ritmo prudente:** 2 concurrentes y tope de 5 por segundo, del barrido
   entero y no por hilo.
4. **No confirma nada.** Lo que encuentra entra como candidato, con sus IDs
   WSTG. La raya la cruzas tú con `v`.

Prueba reflejo sin escapar, error de SQL, SQLi ciega por diferencia
booleana, redirección abierta y traversal de ruta. Inyecta en la query, los
segmentos de la ruta, el cuerpo de formulario, JSON y multipart, las cookies
y cuatro cabeceras (`User-Agent`, `Referer`, `X-Forwarded-For` y
`X-Forwarded-Host`). Las cookies de sesión y anti-CSRF conocidas no se
tocan: mutarlas rompe la sesión sin probar nada.

**«Sin candidatos» solo significa algo si se probó todo.** Si el servidor no
responde, una prueba falla o se omite, el aviso final lo enumera y la barra
muestra `BARRIDO INCOMPLETO` hasta el siguiente barrido.

Todavía no hay pruebas por tiempo, inyección de comandos, SSTI, XSS por
contexto ni canal fuera de banda (OOB).

**Lo que aporta frente al detector pasivo** es la diferencia entre ver que
un valor vuelve y saber si vuelve *entero*. El activo manda un marcador
propio: si vuelve escapado, no hay nada que explotar ahí, y decir que sí
lo hay es el falso positivo que hace inservible la salida de un escáner.

Un cuerpo de un tipo que no se entiende no se trocea: mandaría basura al
servidor y daría resultados que no significan nada. Un archivo adjunto
llega intacto al probar cualquier otro punto de la petición.

## Candidatos, no hallazgos

Mientras navegas, luzxfer señala cosas que vale la pena mirar: entrada
reflejada, cookies sin `HttpOnly` / `Secure` / `SameSite`, cabeceras de
seguridad ausentes, fugas de versión, errores de servidor. Cada una trae los
IDs de la WSTG que le aplican.

**No es un escáner y no confirma nada.** Un reflejo puede estar perfectamente
escapado en el contexto donde cae. Lo que es del servidor se registra una vez
por host y no una por URL: repetir el mismo hallazgo en cada ruta es el ruido
que hace inútil la salida de un escáner.

A la derecha de la lista se ve la URL completa y la petición donde se
detectó; `enter` la abre en el historial.

Confirmas tú, con `v`. Esa es la línea entre un candidato y un hallazgo, y no
la cruza nada que no sea una persona.

## Lo que el proxy reescribe

Dos cabeceras, las dos activas por defecto y las dos por el mismo motivo: sin
ellas llegan cuerpos que no se pueden leer, y **un cuerpo que el detector no
puede leer es un detector que no encuentra nada y no dice por qué.** Cada una
tiene su interruptor, porque las razones para quererlas de vuelta son
independientes.

### Validadores de caché

Un navegador que ya tiene la página manda `If-None-Match` o
`If-Modified-Since`, el servidor contesta `304 Not Modified`, y el cuerpo
llega vacío. Contra un objetivo real eso pasa en cada recarga, así que buena
parte de tu historial acaba siendo 304 sin nada dentro — y el detector marca
cero en todos.

Por eso el proxy quita esas dos cabeceras. Medido contra OWASP Juice Shop:

```
con el validador:     304 Not Modified      0 bytes    0 candidatos
validador quitado:    200 OK             9984 bytes    1 candidato
```

`--conservar-cache` las deja pasar, que es lo que quieres cuando lo que estás
probando es envenenamiento de caché o *cache deception*: ahí esas cabeceras
son el experimento, no un estorbo.

**El proxy no sigue redirecciones, y es deliberado.** Un `30x` se muestra tal
como lo mandó el servidor; seguirlo escondería la respuesta que viniste a
mirar. El navegador ya las sigue por su cuenta.

### Compresión

El detector lee el cuerpo *decodificado*, porque buscar un reflejo en bytes
gzip no encuentra nada. gzip y deflate están en la librería estándar. Brotli
no — y brotli es lo que ponen por defecto nginx, Cloudflare y el middleware
de compresión de Express, así que en un objetivo moderno es el caso común y
no el raro.

Por eso el proxy recorta `br` (y cualquier otra cosa que no sepa deshacer)
del `Accept-Encoding` del cliente antes de reenviar. Lo recorta en vez de
reemplazarlo, conservando el orden y los valores `q=` que mandó el cliente.
Sin esto el detector se queda ciego en silencio: busca en bytes comprimidos,
no encuentra nada, y no reporta nada — un falso negativo que no deja rastro.

`zstd` —la codificación nueva que ya piden los navegadores— se descomprime
sin instalar nada en **Python 3.14 o posterior**, porque ahí entró en la
librería estándar; encaja en la regla de cero dependencias nativas, al
contrario que brotli. En Python anterior se trata como cualquier cosa
ilegible: se recorta. El proxy conserva en el `Accept-Encoding` exactamente
lo que sabe deshacer en tu instalación —ni más ni menos—, porque esa lista
es una sola fuente de verdad compartida con el decodificador.

`--conservar-encoding` apaga el recorte, para cuando lo que pruebas es cómo
responde el servidor a cada codificación. `pip install '.[br]'` decodifica
brotli de verdad. Y si aun así llega un cuerpo en algo ilegible, el panel de
respuesta lo dice y avisa de que el detector tampoco pudo leerlo, en vez de
mostrarte binario y callarse.

## Temas y color

```bash
luzxfer --tema claro        # oscuro (por defecto) · claro · contraste
```

O de forma permanente en `~/.config/luzxfer/config.ini`:

```ini
[tema]
nombre = claro

[colores]
peligro = #cc0000       # cualquier color suelto, por encima del tema
```

Los nombres de color son **semánticos, no de color**: `peligro` sigue
significando peligro aunque en otro tema no sea el mismo rojo. `rojo`
dejaría de significar nada el día que alguien ponga un tema donde el
peligro sea naranja. Son `texto`, `cuerpo`, `atenuado`, `secundario`,
`tenue`, `separador`, `acento`, `acento_suave`, `bien`, `info`,
`peligro`, `especial`, `claro`, y las superficies `fondo`, `panel`,
`modal`, `elevado`, `superficie`, `borde`.

El tema `contraste` existe para quien lo necesita de verdad, no como
adorno: los grises intermedios se colapsan —seis niveles de gris no
sirven de nada si no se distinguen— y el verde y el rojo se separan todo
lo posible.

Un color mal escrito **avisa y se ignora**; el resto del archivo se
aplica igual. Un dedazo en un archivo de texto no es razón para no poder
arrancar una herramienta de trabajo.

### Atajos

En el mismo archivo, por nombre de acción:

```ini
[teclas]
intruder = ctrl+i
barrido  = ctrl+b
```

Las acciones son las de la pantalla principal: `salir`, `ayuda`,
`repeater`, `intruder`, `sesiones`, `alcance`, `mapa`, `interceptar`,
`barrido`, `cobertura`, `foco_filtro`, `buscar`, `conversor`, `comparar`,
`marcar`, `nota`, `confirmar`, `vista`, `cuerpo`, `limpiar`, `arriba`,
`abajo`, `cursor_arriba`, `cursor_abajo`, `quitar_foco`. **El pie y la
pantalla de `?` se generan solos**, a partir de los atajos activos, así que
ninguno de los dos se queda diciendo la tecla de antes.

Si dos acciones piden la misma tecla, se avisa y se dice **cuál se
queda**; la otra conserva la suya en vez de quedarse muerta. Una acción
que no existe se ignora con la lista de las que sí. Nada de esto impide
arrancar, y `salir` sigue funcionando pase lo que pase: quedarte
encerrado en el programa por un error de tecleo sería el peor resultado
posible.

## Plugins

Un plugin es un `.py` en `~/.local/share/luzxfer/plugins/` que define
`registrar(api)`:

```python
NOMBRE = "mi detector"

def registrar(api):
    api.detector(busca_algo)      # comprobación pasiva
    api.prueba(Prueba(...))       # comprobación activa del barrido

def busca_algo(flujo):
    return [Finding(...)]         # o [] si no hay nada
```

Hay un ejemplo que funciona en [`ejemplos/plugins/jwt_debil.py`](ejemplos/plugins/jwt_debil.py):
busca tokens JWT con `alg=none` o firmados con HMAC. Cópialo a la carpeta
de plugins y se carga.

> **Un plugin es código que corre con tus privilegios dentro de la
> herramienta.** No hay caja de arena y no va a haberla: en Python no sale
> ni barata ni honesta. Instala solo los que hayas leído, igual que harías
> con cualquier cosa que metes en tu `~/.bashrc`. `--sin-plugins` los
> desactiva, y la barra de estado dice siempre cuántos hay cargados.

Lo que sí se hace es contener los accidentes, que es distinto de contener
a un atacante: un plugin que revienta al cargar no impide que carguen los
demás, un detector que revienta no te deja sin los otros detectores, y lo
que un plugin devuelve se valida. **Un ID de la WSTG que no existe se
descarta**: la matriz alimenta un informe que va a un cliente, y el
cliente va a buscar ese ID.

Una estrategia propia necesita `nombre`, `titulo`, `wstg`, `peticiones`
(entero, el máximo por punto) y `probar(ctx)`. Si falta `peticiones` o
`probar`, se rechaza al cargar y se dice por qué. **Desde la 0.14.0
`ctx.crudo` llega en `bytes`**, no en `str`: un plugin que lo trate como
texto tiene que decodificarlo.

Los plugins **suman** a las comprobaciones de serie, nunca las
reemplazan: instalar uno no puede dejarte con menos de lo que tenías.

## Motores

El núcleo nunca habla con un proxy directamente. Habla con una interfaz de
motor, así que cambiar de motor es cambiar una clase.

| motor | TLS | HTTP/2 | WebSockets | necesita |
| --- | --- | --- | --- | --- |
| `integrado` (por defecto) | no | no | no | nada, solo stdlib |
| `mitm` | sí | sí | sí | `pip install 'luzxfer[mitm]'` |

```bash
luzxfer --motor mitm        # HTTPS, HTTP/2 y WebSockets
```

### Interceptar HTTPS, paso a paso

Para que el navegador pase por luzxfer contra un sitio `https://` —un lab de
PortSwigger, una aplicación real— hace falta el motor `mitm` y confiar en su
CA. Una vez:

**1. Instala el extra y arranca el motor mitm:**

```bash
pip install 'luzxfer[mitm]'
luzxfer --motor mitm                 # escucha en 127.0.0.1:8080
```

La primera vez, mitmproxy genera su autoridad de certificación en
`~/.mitmproxy/`. No hay que crearla a mano: se crea sola al arrancar.

**2. Apunta el navegador al proxy** `127.0.0.1:8080` (HTTP y HTTPS). En
Firefox: *Ajustes → Red → Configuración → Configuración manual*. Firefox
trae su propio almacén de certificados, que es el más cómodo para esto
porque no toca el del sistema.

**3. Instala la CA en el navegador.** El certificado está en:

```
~/.mitmproxy/mitmproxy-ca-cert.pem
```

- **Firefox:** *Ajustes → Privacidad y seguridad → Certificados → Ver
  certificados → Autoridades → Importar*, elige ese `.pem` y marca
  **«Confiar para identificar sitios web»**.
- **Chromium/Chrome:** usa el almacén del sistema; es más cómodo tener el
  proxy activo e ir a `http://mitm.it`, que detecta el navegador y da el
  instalador. (Ese atajo solo funciona con el tráfico pasando por el
  proxy.)

**4. Comprueba** que navegas con TLS y el tráfico aparece en el historial.
Si el navegador avisa de certificado inválido, la CA no quedó confiada:
repite el paso 3.

> **Esto es tu CA, en tu máquina.** Confiar en ella hace que tu navegador
> acepte los certificados que genera luzxfer para cada host: es lo que
> permite ver el tráfico en claro. No instales una CA de mitm que no sea la
> tuya, y si dejas de usar esto, bórrala del navegador.

Para un **lab local** sin TLS no hace falta nada de esto: sirve el motor
integrado en modo inverso (ver [Sesiones](#sesiones)). Y si solo quieres
mandar peticiones sueltas a un objetivo HTTPS sin montar el proxy, el
**repeater y el Intruder hablan TLS por su cuenta** (ver [Repeater](#repeater)).

### Flujos perdidos

Si el almacén está bloqueado, el disco lleno o la aplicación cerrándose, la
entrega de un flujo al núcleo puede fallar. El proxy **no se cae por eso**:
si se cayera, el navegador dejaría de cargar a mitad de una prueba y se
perdería mucho más que un flujo.

Pero tampoco se pierde en silencio. La barra de estado muestra `N PERDIDOS`
en rojo mientras haya alguno, y la primera vez salta un aviso con el motivo
exacto. Esto importa más de lo que parece: un historial al que le faltan
flujos sin decirlo lleva a concluir que el objetivo no responde, y eso es un
falso negativo **fabricado por la herramienta**. La peor clase, porque no
deja rastro y nadie lo va a buscar.

Si ves ese contador, el historial está incompleto y lo que sea que estés
mirando no es la sesión entera.

El motor integrado contesta `CONNECT` con un 501 que explica el motivo, en
vez de fallar en silencio. Interceptar TLS necesita una CA propia y generar
certificados por host, que es justo la dependencia pesada que el motor
integrado evita — y por eso **el integrado sigue siendo el de por defecto**:
la razón de ser de esto frente a Burp es correr donde Burp no corre.

El extra `[mitm]` trae brotli de regalo, así que con él instalado los
cuerpos en brotli se leen de verdad y el proxy deja de recortar `br` del
`Accept-Encoding`: lo que se recorta es lo que no se puede leer, no una
lista fija.

La interceptación en vuelo (`x`) funciona con los dos motores. Con
mitmproxy va por otro camino: su hook de petición corre en su propio
bucle y bloquearlo pararía **todos** los flujos a la vez, así que la
petición se marca con `flow.intercept()`, la espera ocurre en un hilo
aparte y se reanuda desde el bucle. Puedes tener varias detenidas a la
vez sin que el proxy se atasque.

## Seguridad

Esta herramienta reenvía peticiones arbitrarias. **Mantenla en loopback.**
Atarla a una interfaz enrutable —que es lo que hace `-H/--host`— es
regalarle un proxy abierto a cualquiera de tu red: quien lo encuentre puede
navegar a través de tu máquina, con tu IP, y llegar a lo que tú alcanzas.
Por omisión escucha en `127.0.0.1` justamente por eso. Si necesitas llegar
desde otra máquina, haz un túnel por SSH en vez de cambiar el host.

## Roadmap

- [x] Núcleo, almacén SQLite, interfaz de motor
- [x] Motor HTTP integrado (directo e inverso)
- [x] Historial con filtros, paneles de detalle, candidatos
- [x] Repeater
- [x] Sesiones con nombre, persistentes por defecto, con selector
- [x] Notas, hallazgos confirmados, petición y respuesta lado a lado
- [x] Intruder, cuatro modos, con grep-match sobre los resultados
- [x] Alcance: reglas de inclusión y exclusión, filtro del historial
- [x] Árbol de sitemap
- [x] Interceptar y editar en vuelo — era la brecha real contra Burp
- [x] DAST con correa: exige alcance, disparo manual, ritmo limitado
- [x] Matriz de cobertura WSTG y generación de informes
- [x] Adaptador de motor mitmproxy
- [x] API de plugins
- [x] Personalización: temas, colores y atajos configurables
- [x] Exportar a `curl` y en crudo
- [x] Intruder: cargar diccionario y rango, ver el detalle de cada resultado

`docs/direccion.md` tiene el razonamiento detrás de ese orden, y por qué la
IA está aplazada en vez de planificada.

## Contribuir

Issues y pull requests bienvenidos. La regla de diseño que conviene conocer
antes de empezar: **ninguna interfaz habla con un motor directamente, y nada
en `core/` importa de `tui/`.** Esa separación es lo que mantiene posible un
segundo front end, o una ejecución sin interfaz.

## Licencia

Apache-2.0. Ver [LICENSE](LICENSE).
