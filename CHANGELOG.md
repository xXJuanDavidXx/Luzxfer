# Historial de cambios

Formato según [Keep a Changelog](https://keepachangelog.com/es-ES/1.1.0/).
Versionado semántico, con una salvedad: en 0.x un cambio de comportamiento
por defecto sube la versión menor, porque es lo que de verdad cambia la
experiencia de quien ya usaba la herramienta.

## [1.0.0rc1] — 2026-12-06

Candidata a la 1.0. Desde aquí solo entran arreglos, hasta que aguante una o
dos semanas de uso real sin perder datos ni romperse.

### Cambiado
- El barrido activo queda marcado como experimental.

## [0.18.0] — 2026-12-06

Camino a la 1.0: estabilidad, sin funciones nuevas.

### Corregido
- **Con mucho tráfico, el filtro de alcance escondía flujos del objetivo.**
  El límite de la tabla se aplicaba antes que el alcance.
- **Las sesiones y los informes podían leerlos otros usuarios del equipo.**
  Ahora son privados, también los que ya tenías.
- `ctrl+f` en la ventana del alcance no respondía con algunas versiones de
  Textual.

### Cambiado
- Necesita Textual 3.0 o posterior. Comprobado con Python 3.10 y 3.14.

### Interno
- Tests automáticos en GitHub con varias versiones de Python.

## [0.17.2] — 2026-12-06

### Corregido
- **`c` borraba todo el historial sin preguntar**, y la ayuda decía «limpiar
  el filtro». Ahora pide confirmación, y conserva los flujos marcados, los que
  tienen nota y la petición de cada candidato.
- **Los candidatos parecían congelados.** Uno repetido se descartaba sin
  rastro. Ahora cuenta las veces que se ha visto y, si su petición se borró,
  toma la nueva.

## [0.17.1] — 2026-12-06

### Corregido
- **Laboratorios en localhost:** los navegadores no los mandan por el proxy.
  Al poner un alcance local, luzxfer explica cómo activarlo; está en el README.
- En el alcance, `localhost`, `127.0.0.1` y `::1` son el mismo host.
- Pedirle al motor integrado su propio puerto hacía un bucle. Ahora contesta
  508 y explica el modo inverso.
- Los temas claro y de alto contraste no se aplicaban al historial, los
  candidatos, la cobertura, el mapa ni el Intruder.

### Interno
- `app.py` baja de 1.319 a 891 líneas: historial, candidatos, mesa de trabajo,
  estado y formato tienen su módulo. Las reglas de diseño se comprueban en
  `tests/test_arquitectura.py`.

## [0.17.0] — 2026-12-06

### Añadido
- **Paneles a tu medida:** arrastra las líneas con el ratón, o usa `+` `-`
  para el alto y `<` `>` para el ancho. Se recuerda en cada sesión.
- `z` amplía el detalle, luego el historial, y vuelve.
- `f3` busca dentro de la respuesta, también en el repeater.
- `O` o un clic en la columna ordena el historial por código, tamaño o tiempo.
- JSON, HTML, XML, JavaScript y CSS con color, hasta 60.000 caracteres.

### Corregido
- **La interceptación paraba el tráfico ajeno a tu alcance**, como la
  telemetría del navegador.
- **Un cuerpo comprimido salía como basura.** Ahora se lee y se edita en
  claro, y se vuelve a comprimir al enviarlo. Un binario se anuncia en una
  línea y viaja intacto si no la tocas.
- Con el motor mitm, editar una cabecera comprimía dos veces un cuerpo gzip.
- Los avisos de la barra dejaban el filtro en dos letras.

### Cambiado
- Petición y respuesta van juntas por defecto a partir de 100 columnas.
- El estado ocupa la línea de arriba, en lugar del título y el reloj.

## [0.16.0] — 2026-12-06

Primera pasada de interfaz, medida a 80×24, 120×35 y 180×50.

### Añadido
- En una terminal ancha, el repeater pone petición y respuesta lado a lado.
- En una pequeña, las ventanas ocupan toda la pantalla y los botones del
  repeater y del Intruder ceden su sitio: todos tienen tecla.
- Sin tráfico, la pantalla principal explica cómo empezar.
- Las cabeceras HTTP se leen con nombre y valor en distinto color.

### Corregido
- **A 80×24 el editor del alcance no se veía** y el Intruder perdía los
  botones de lanzar y abortar.
- **Marcar posiciones en el Intruder no funcionaba en la mayoría de
  terminales:** `ctrl+m` es `Enter`. Ahora es `ctrl+t`, y hay un botón.
- Las ventanas salían pegadas arriba a la izquierda.
- La ayuda de teclas de las ventanas salía cortada.
- El foco, los cursores y las barras usaban el azul de Textual y no tu tema.

### Cambiado
- Necesita Textual 1.0 o posterior.
- La paleta de comandos ya no sale en el pie; `ctrl+p` la sigue abriendo.

## [0.15.0] — 2026-12-06

Todo sale de usar la herramienta contra un laboratorio real.

### Añadido
- `o` muestra solo el tráfico y los candidatos del alcance. Guardar el primer
  alcance lo activa.
- Cada candidato enseña su URL completa y la petición donde se vio. Las del
  barrido entran al historial, así que se pueden mandar al repeater.
- Renombrar pestañas del repeater (`f2`) y botones para renombrar y cerrar.

### Corregido
- **La respuesta del repeater se perdía al salir**, también si salías antes
  de que llegara.
- Salir del repeater solo guardaba lo editado en la pestaña visible.
- **Los candidatos crecían sin parar:** uno por ruta para la misma cookie,
  uno por id en la ruta y uno nuevo en cada barrido booleano.
- **El informe incluía candidatos de terceros**, como la telemetría del
  navegador. Con alcance, ya no.
- Al reabrir una sesión con el filtro activo, la tabla enseñaba todo.

## [0.14.0] — 2026-12-06

Consolidación: ninguna clase de vulnerabilidad nueva. Lo que ya había se
puede defender.

### Corregido
- **El alcance miraba un destino que no era el real.** En un flujo https sin
  puerto en el `Host`, una regla `+host:80` autorizaba un barrido que salía
  al 443, y `+host:443` lo rechazaba. Ahora el alcance usa la misma función
  que elige el socket, y la confirmación nombra ese destino.
- **Lo que no se pudo probar se veía como limpio.** Un servidor caído, una
  prueba que revienta o un payload que no se pudo colocar no dejaban rastro.
  Ahora salen en el aviso final y como `BARRIDO INCOMPLETO` en la barra.
- **Un timeout parecía una SQLi** de confianza alta en la prueba booleana.
- **Los cuerpos binarios se corrompían en el barrido.** Un adjunto llega
  intacto al probar otro punto, y probar un campo de formulario ya no altera
  los bytes de los demás. Límites: un JSON con bytes que no son UTF-8 sigue
  sin conservarlos, y el editor del repeater y del intruder tampoco puede.
- La línea base manda la petición original: `{"id":5}` salía `{"id":"5"}`.
- Un JSON que es un solo valor nunca recibía el payload.
- El número de peticiones anunciado es un techo de verdad.
- Un plugin de barrido incompleto tumbaba la interfaz; ahora se rechaza al
  cargar.
- El Intruder etiquetaba con otro host un `Host` de puerto ilegible.

### Añadido
- `b` aborta un barrido en marcha, y salir de luzxfer también.
- El repeater y la exportación en crudo avisan de un cuerpo binario.
- `validacion/`: mide aciertos y falsos positivos del barrido contra un
  objetivo local de respuestas conocidas (solo GET).

### Cambiado
- **Plugins:** `ctx.crudo` llega ahora en `bytes`.

## [0.13.1] — 2026-11-02

### Corregido
- **Un reflejo en una página de error del servidor ya no es un candidato.**
  Medido contra DVWA: fuzzear un segmento de ruta devuelve un 404 de Apache
  que **repite la URL pedida**, así que el marcador vuelve — pero no lo
  refleja la aplicación, lo refleja la página de error del servidor. Como
  fuzzear rutas genera 404 por naturaleza, cada barrido salía contaminado.
  Ahora, si el payload convierte un recurso que funcionaba en un error, no
  se concluye nada. Si el baseline **ya** era un error, sí cuenta: ahí el
  error no lo causó el payload.
  - Contra DVWA: de 5 candidatos a 3, y los tres sobre el parámetro
    realmente inyectable. Misma detección, 40 % menos ruido.

### Cambiado
- El **baseline se comparte** entre las estrategias del mismo punto. Varias
  lo necesitan, y pedirlo una vez por estrategia mandaba la misma petición
  repetida contra el objetivo.

## [0.13.0] — 2026-11-02

### Añadido
- **SQLi ciega por diferencia booleana** (FASE B3). Es la familia que caza
  lo que no deja rastro en la respuesta. El caso que la justifica está
  medido: el login de OWASP Juice Shop **es** inyectable y ninguna de las
  cuatro familias anteriores podía verlo —no hay reflejo ni cadena de error
  SQL—; lo único que lo delata es que con la condición verdadera la
  respuesta cambia (401/26 B → 200/784 B).
  - Protocolo anti-falso-positivo: se toma el baseline **dos veces** para
    medir cuánto varía la página sola; si varía demasiado no se concluye
    nada; la condición **falsa** debe parecerse al baseline (si ya cambia,
    lo que alteró la respuesta fue inyectar algo raro, no la condición); y
    la **verdadera** no puede parecerse a la falsa.
  - Se comparan estado y tamaño, no el cuerpo: casi cualquier página real
    trae algo que cambia solo y comparar texto daría distinto siempre.

### Corregido
- **El barrido fuzzeaba las cookies de sesión y anti-CSRF.** Medido contra
  DVWA: se llevaba **un tercio del tráfico** (36 de 108 peticiones) sin
  poder encontrar nada, y mutar la cookie `security` **cambiaba el nivel de
  dificultad a mitad del escaneo** — se probaba algo distinto de lo que el
  analista creía. Ahora se excluyen por nombre conocido. La exclusión es por
  nombre y no «todas las cookies»: una cookie de aplicación (idioma,
  carrito, tenant) es superficie legítima y de las más olvidadas.

### Medido contra objetivos reales
- OWASP Juice Shop: SQLi en `/rest/products/search` (error) y en
  `/rest/user/login` (booleana). **Cero candidatos** en dos endpoints
  benignos.
- DVWA `low` y `medium` vía POST: ambas detectadas, la `medium` por el par
  numérico. Tras excluir las cookies de sesión, **31 % menos peticiones con
  la misma detección** (88 → 61).

## [0.12.0] — 2026-11-02

### Añadido
- **FASE A del DAST: el modelo de puntos de inyección pasa de dos clases a
  seis.** Antes solo se inyectaba en la query y en un cuerpo de formulario;
  un cuerpo JSON se rechazaba entero. Ahora:
  - **JSON**: una hoja escalar por punto, con su ruta (`user.name`, `ids.0`).
    Al sustituir se re-serializa, así que un payload con comillas y llaves
    viaja *como valor* y no parte la estructura. `null` y booleanos no son
    puntos: meter una cadena donde había `true` es un cambio de tipo, no una
    inyección, y produce ruido sin señal.
  - **Cabeceras marcables** (`User-Agent`, `Referer`, `X-Forwarded-For`,
    `X-Forwarded-Host`). No todas, a propósito: inyectar en cada cabecera
    multiplica el tráfico sin añadir señal.
  - **Cookies**, **segmentos de ruta** (donde vive el parámetro en traversal
    y LFI) y **campos multipart**, troceados por su boundary.
  - Un payload que no sobrevive a latin-1 lanza `PayloadNoRepresentable` en
    vez de viajar mutado en silencio.

### Corregido
- Dos cabeceras `Cookie` se pisaban al sustituir: la segunda se perdía y la
  primera se duplicaba. Mandar la misma cabecera dos veces es una técnica de
  prueba, no un error.

### Decisiones
- **`Host` no es un punto de inyección genérico.** Toda petición lo lleva, así
  que incluirlo convertía «aquí no hay nada que inyectar» en «escanea
  siempre», multiplicando el tráfico contra el sistema de un cliente. La
  inyección por `Host` será su propia estrategia. Lo detectaron los tests
  existentes al ponerse en rojo.
- **El modo del OOB saldrá de la configuración, no de un menú**: sin
  configurar nada va contra el servidor público (opt-out); configurar un
  servidor *es* el acto de optar por entrar (opt-in).
- **FASE F (nuclei/nikto) cortada.** Eran ejemplos, y atar el diseño a dos
  binarios era el error. El caso de uso —aprovechar herramientas que el
  analista ya tenga— se replantea desde cero y por la API de plugins.

## [0.11.1] — 2026-11-01

### Corregido
- **El informe WSTG podía salir con tablas rotas si un hallazgo traía un
  `|` o un salto de línea.** La tabla de candidatos escapaba el `|` del
  detalle pero no el de la URL, y ninguna celda aplanaba saltos de línea;
  el encabezado y el «Dónde» de los confirmados tampoco. Un `|` en una
  query —válido— añadía una columna, y un `\n` de contenido reflejado o de
  un plugin partía la fila en dos. El informe va a un cliente, así que sale
  roto justo donde tenía que verse serio. Ahora todos los campos derivados
  del servidor pasan por un escape común (`|`, `\` y saltos de línea).

## [0.11.0] — 2026-11-01

### Añadido
- **Soporte de `zstd`**, la codificación que ya piden los navegadores
  (`Accept-Encoding: ... zstd`) y que sirven cada vez más servidores. Entró
  en la stdlib de Python en 3.14, así que se descomprime **sin compilar
  nada** —encaja en la regla de cero dependencias nativas, a diferencia de
  brotli—. Sin esto, contra un servidor que respondiera zstd el detector
  buscaba reflejos en bytes comprimidos y no veía nada: el mismo falso
  negativo silencioso que ya costó el brotli. Ahora el proxy conserva `zstd`
  en el `Accept-Encoding` (porque sabe leerlo) y los cuerpos zstd se
  descomprimen para mostrarlos y analizarlos. En Python anterior a 3.14 se
  degrada solo: se recorta como cualquier codificación ilegible.

## [0.10.0] — 2026-11-01

### Añadido
- **Aviso de HTTP/2 en el repeater y el Intruder.** Un navegador copia la
  petición como `HTTP/2.0`, pero ambos hablan HTTP/1.1 sobre socket crudo:
  esa versión viaja tal cual y el servidor contesta 400 o algo raro. Ahora
  se avisa al enviar (y al lanzar el ataque) para que ese 400 no parezca un
  misterio. No se reescribe sola —«lo que escribes es lo que viaja», bajar
  a HTTP/1.1 es decisión del analista— y el envío sigue adelante: la última
  palabra es suya.

## [0.9.3] — 2026-11-01

### Corregido
- **El repeater y el Intruder reventaban con `SSL: WRONG_VERSION_NUMBER`
  contra un objetivo https cuyo `Host` no llevaba puerto** (reportado por el
  usuario contra un lab de PortSwigger). El puerto por defecto se fijaba a
  80 cuando el `Host` no lo traia y luego se envolvia en TLS igual: un
  handshake TLS contra el puerto 80. Ahora el TLS decide el puerto por
  defecto —443 con TLS, 80 sin él—, y un puerto explicito en el `Host` se
  respeta. La decisión vive en `resolver_destino`, con tests que la fijan
  caso por caso y un servidor TLS de pruebas para el camino completo.

## [0.9.2] — 2026-11-01

### Corregido
- **El motor mitm corrompia un cuerpo binario al editar solo sus
  cabeceras**, el mismo fallo que ya se arreglo en el motor integrado en
  0.9.1. `_a_crudo` muestra el cuerpo con `decode(..., "replace")`; si el
  analista tocaba una cabecera pero no el cuerpo, `_editar` re-codificaba
  ese texto y una subida binaria salia como `EF BF BD`. Ahora, si el cuerpo
  no se toco, vuelven los bytes originales de `pet.raw_content`. Los dos
  motores vuelven a comportarse igual ante lo mismo, como manda la regla de
  diseño.

### Documentación
- **Guía paso a paso para interceptar HTTPS con el motor mitm**, incluido
  cómo confiar en la CA (`~/.mitmproxy/mitmproxy-ca-cert.pem`) en Firefox y
  en Chromium. Faltaba por completo: instalar `[mitm]` no basta, y sin
  confiar en la CA el navegador rechaza todo, asi que el motor que mas
  acerca la herramienta a Burp era inusable para quien no supiera ya el
  truco. Enlazada desde Instalación y referida desde Motores.

## [0.9.1] — 2026-11-01

### Corregido
- **Interceptar una petición con cuerpo binario y soltarla la corrompía.**
  El cuerpo se mostraba como texto con `decode(..., "replace")`, así que los
  bytes que no son UTF-8 se volvían U+FFFD y, al reenviar, salían como
  `EF BF BD`. Una subida de imagen o un zip que solo pasaba de largo llegaba
  hecho basura, en silencio. Arreglado en dos capas que se refuerzan:
  - en el núcleo (`_descomponer`), si el cuerpo editado coincide con el
    original pasado por la misma decodificación con pérdida, es que no se
    tocó y salen los bytes de verdad;
  - en la pantalla de interceptación, soltar sin editar manda la petición
    original byte a byte; si se editó un cuerpo que era binario, se avisa de
    que editarlo lo corrompe; y un cuerpo de texto con `\n` no se convierte
    a `\r\n` por el estilo de saltos del editor.

## [0.9.0] — 2026-11-01

### Añadido
- **Mandar un resultado del Intruder al repeater** (`ctrl+r` o botón, desde
  el detalle de una fila). Cierra el bucle que ya prometian el detalle y la
  documentacion: el Intruder enseña que salio en cada fila pero no retiene
  la respuesta por memoria, asi que para verla entera se manda esa peticion
  —con el payload ya puesto— al repeater, donde se afina y se mira. La
  pestaña hereda el TLS correcto: una peticion https reenviada en claro al
  443 falla raro en vez de fallar claro.

## [0.8.1] — 2026-11-01

### Corregido
- **El repeater y el intruder corrompian los saltos de linea del cuerpo.**
  `parse_raw` normalizaba `\r\n` a `\n` en TODO el texto, cuerpo incluido.
  Un `multipart/form-data` exige `\r\n` entre sus partes (RFC 2046), asi
  que al reenviar una subida capturada el servidor la rechazaba —y las
  pruebas de subida de archivos, de lo mas comun, quedaban rotas sin que
  nada lo dijera—. Ahora la cabecera se parsea aceptando cualquier salto,
  pero el cuerpo viaja byte a byte como se escribio. Hay un test de
  extremo a extremo que manda un multipart contra el servidor de eco y
  comprueba que llega intacto.

## [0.8.0] — 2026-11-01

Ergonomía de Repeater e Intruder, a partir del feedback del usuario.

### Añadido
- **`r` abre el repeater y `R` le manda el flujo seleccionado.** Antes `r`
  abría el banco metiendo dentro la petición marcada, que impedía mirarlo
  sin ensuciarlo. Abrir y enviar pasan a ser dos gestos. El Intruder no
  gana tecla gemela: ataca una sola petición y no tiene banco que abrir en
  vacío, así que `i` sigue abriendo sobre la marcada.
- **Formatear el cuerpo JSON en el repeater** con `ctrl+f` o un botón. Solo
  toca el cuerpo, nunca las cabeceras, y solo si es JSON válido; si no, lo
  dice y no toca nada. El `Content-Length` lo recalcula el envío, así que
  formatear no descuadra la petición.
- **El Intruder muestra la petición de cada resultado** al pulsar `enter`
  sobre su fila, reconstruida con la misma función que usó el ataque: es lo
  que viajó, no una aproximación. La respuesta no se guarda por fila a
  propósito (memoria acotada); para el cuerpo entero, se manda al repeater.
- **Cargar payloads desde la interfaz** (`ctrl+y` o botón «cargar»): un
  diccionario desde un archivo o un rango numérico de A a B, con paso y
  relleno de ceros. Lo cargado se añade a lo que ya haya. Los errores de
  ruta o de rango se avisan sin cerrar nada.

### Corregido
- **En el repeater «a veces no se veía la respuesta completa, se cortaba
  la parte de abajo»** (reportado por el usuario). No se cortaba: era
  inalcanzable. El foco arranca en el editor, `pagedown` y `end` van al
  editor, y al panel de respuesta solo se llega con `tab`, que no estaba
  documentado en ningún sitio.
  - Encima, los selectores de la hoja de estilos (`#rep-editor`,
    `#rep-scroll`, `#rep-salida`) apuntaban a ids que dejaron de existir
    cuando el repeater pasó a pestañas: los widgets reales se llaman
    `ed-1`, `scroll-1`, `out-1`. Las reglas no afectaban a nada, así que
    **ningún panel mostraba el foco** y no había manera de notar que se
    había movido ni de sospechar que la respuesta se podía desplazar.
  - Ahora los widgets llevan clases, las reglas enganchan, el panel con
    el foco se ve distinto y la pista del título empieza por
    `tab editor/respuesta`.
- **La barra de botones del repeater se dibujaba fuera del recuadro** (una
  fila por debajo del borde): los atajos funcionaban, pero los botones no
  se podían pulsar con el ratón. Faltaba acotar el alto de las pestañas.
- **La fila del rango del Intruder desbordaba a lo ancho** y empujaba su
  botón fuera de la pantalla. Los campos se estrechan; hay tests que
  comprueban que los botones de ambas pantallas caen dentro de su caja.

## [0.7.0] — 2026-11-01

### Corregido
- **El pie de la pantalla recortaba trece de veinte atajos sin avisar.**
  Textual solo pinta una fila y descarta en silencio lo que no cabe: a
  ochenta columnas —el ancho de cualquier terminal, y el único que hay en
  Termux— se veían siete. Interceptar, el barrido, la cobertura, el
  conversor, comparar, marcar, la nota y confirmar no aparecían nunca.
  Como no hay flecha ni puntos suspensivos, no había forma de notar que
  faltaban: las funciones que más costaron eran justo las invisibles.
  - El pie se queda con seis —`?`, `r`, `x`, `/`, `w`, `q`— y cabe entero
    a ochenta columnas. Hay un test que lo comprueba a 80, 100 y 140.
  - Apretar más teclas en el pie no era la solución: a ningún ancho caben
    las veinticuatro.
- El roadmap del README marcaba *Interceptar y editar en vuelo* como
  pendiente, con la función implementada y documentada doce secciones más
  arriba en el mismo archivo. Quien bajara al roadmap concluía que faltaba
  lo que más trabajo había costado.
- `-H/--host` no estaba documentado. Es la única bandera que saca el proxy
  de loopback, y la sección de seguridad advertía sobre ello sin nombrarla,
  así que no se podía saber qué no había que tocar.

- **Los dos motores descartaban en silencio los flujos que no lograban
  entregar al núcleo.** El `except Exception: pass` protegía lo correcto
  —que un consumidor roto no tumbe el proxy, porque entonces el navegador
  del analista deja de cargar a mitad de una prueba— pero pagaba el precio
  equivocado: con el almacén bloqueado o el disco lleno, el tráfico
  desaparecía, el historial se quedaba vacío y la conclusión natural era
  que el objetivo no habla. Un falso negativo fabricado por la herramienta,
  que es la peor clase porque no deja rastro.
  - Ahora se cuentan y se guarda el motivo del último. La barra de estado
    muestra `N PERDIDOS` en rojo mientras haya alguno, y la primera vez
    salta un aviso con el error exacto.
  - El proxy sigue sin caerse, que era lo que el código viejo hacía bien.
  - La cuenta usa un cerrojo: los dos motores entregan desde hilos
    distintos, y un contador de evidencia perdida que se queda corto bajo
    concurrencia subestima justo lo que hay que no subestimar.

### Añadido
- **Pantalla de ayuda (`?`)**: las veinticuatro teclas agrupadas por para
  qué sirven —moverse, herramientas, el flujo elegido, la sesión—. Se
  construye de los atajos **activos**, no de una lista escrita a mano: una
  ayuda mantenida aparte del código se desincroniza en el primer cambio y
  entonces es peor que no tenerla, porque manda a probar teclas muertas.
  Si remapeaste un atajo en tu `config.ini`, ahí sale el tuyo.
  - Traduce los nombres de Textual a los del teclado: `slash` sale como
    `/`, `escape` como `esc`.
  - Un atajo que nadie clasificó aparece igual, al final, bajo «otros»:
    perderlo ahí sería repetir el fallo del pie, solo que más escondido.
    Hay un test que falla si alguien añade una tecla y no la coloca.
- `ayuda` es una acción configurable más, como el resto.
- `esc` (devolver el foco al historial) está documentado por primera vez.
- **Exportar (`u`)**: el flujo como comando `curl`, como petición cruda o
  como respuesta cruda, recorriéndolas con `tab`, y `ctrl+y` al
  portapapeles. Era una brecha real contra Burp —«Copy as curl command» es
  de lo que más se usa— y además es lo que permite entregarle a un cliente
  algo que puede ejecutar él mismo: un hallazgo que solo existe dentro de
  tu pantalla cuesta de defender.
  - El `curl` reproduce lo que viajó. Todo va entre comillas aunque no haga
    falta, porque editar el comando es para lo que se exporta y un `&` en
    un argumento desnudo lo parte en dos.
  - Las cabeceras salen todas, `Content-Length` incluida, con un aviso de
    que hay que ajustarla si editas el cuerpo. Decidir por el analista que
    una cabecera sobra es como un export deja de ser evidencia.
  - Un cuerpo que no es texto viaja en base64 y se deshace en la tubería.
  - El portapapeles no promete haber funcionado: OSC 52 lo ignoran muchos
    terminales sin decir nada, y por eso el texto está en un editor
    seleccionable.

### Cambiado
- `_emitir` vive una sola vez, en la clase `Engine`. Estaba duplicado en
  los dos motores, que es como una corrección se queda a medias sin que
  nadie lo note. Hay un test que falla si un motor vuelve a traerse el suyo.

### Seguridad
- El exportador usa **`--data-raw` y no `--data-binary`**. Los dos últimos
  interpretan un `@` inicial como «lee este archivo del disco y mándalo»:
  un cuerpo capturado que empezara por `@/etc/passwd` habría convertido el
  comando exportado en una fuga de archivos de la máquina de quien lo
  pegara, hacia el objetivo. Lo encontró el test que ejecuta el comando de
  verdad contra el servidor de eco, mientras el código aún usaba
  `--data-binary`: el eco recibió el `/etc/passwd` de esta máquina. El test
  se queda como garantía, y se ha comprobado que falla si se revierte.

## [0.6.0] — 2026-11-01

### Añadido
- **Comparar dos flujos** (`y`, sobre los marcados con `m`): diferencia
  línea a línea de peticiones o respuestas, con `tab` para alternar.
  Compara los cuerpos descomprimidos, porque dos gzip distintos pueden
  tener el mismo contenido.
- **Conversor** (`d`): base64, url, hex, entidades HTML y JWT. Enseña qué
  podría ser el texto en vez de pedir el formato a ciegas, y se abre con
  el token más prometedor de la petición ya dentro.
  - Solo ofrece una interpretación si el resultado se puede leer y
    cambia algo; si no reconoce nada, lo dice.
  - Al abrir un JWT avisa de que la firma **no** se comprueba.
- **Buscar en todo el tráfico** (`/`): url, cabeceras y cuerpos, de la
  petición y de la respuesta. Descomprime para buscar, porque un `LIKE`
  de SQL no encuentra nada dentro de un gzip y parecería funcionar.
- **Atajos configurables** en `~/.config/luzxfer/config.ini`, sección
  `[teclas]`, por nombre de acción. El pie se regenera solo, así que la
  ayuda no se desincroniza.
  - Un conflicto entre dos acciones avisa y dice cuál se queda; la otra
    conserva su tecla en vez de quedarse muerta.
  - `salir` sigue funcionando pase lo que pase.

## [0.5.0] — 2026-11-01

### Corregido
- **El coste por flujo volvía a crecer con el historial.** `move_cursor`
  al seguir el tráfico costaba el 94 % del tiempo de ingerir un flujo y
  en proporción al tamaño de la tabla: 325/s con 500 flujos, 225/s con
  2500. Los saltos se agrupan por ciclo de refresco: **~2100/s, plano**.
- Un detector de plugin que reventaba se anotaba y **no lo veía nadie**.
- Un `RowHighlighted` rezagado consultaba el `Store` ya cerrado y
  reventaba al salir de la herramienta.

### Añadido
- **Temas y color** (`--tema claro|oscuro|contraste`, o
  `~/.config/luzxfer/config.ini`). Los 166 colores que estaban a pelo
  repartidos por nueve archivos son ahora una paleta con nombres
  semánticos, y la hoja de estilos los recibe como variables.
  - Tema `contraste` pensado para accesibilidad, no como adorno.
  - Un color mal escrito avisa y se ignora; el resto se aplica.
- **Pestañas en el repeater**, y persisten con la sesión: cierras, sigues
  navegando, vuelves y tu petición afinada sigue ahí. `ctrl+w` cierra una.
- **Seguir redirecciones en el repeater** (`ctrl+r`), hasta cinco y
  apagado por defecto. La salida dice por dónde pasó. No sigue a otro
  host: eso dejaría que el objetivo saque la herramienta de su alcance.
- **La interceptación en vuelo funciona también con el motor de
  mitmproxy**, sin bloquear su bucle: varias peticiones pueden estar
  detenidas a la vez sin que el proxy se atasque.
- **Motor de mitmproxy** (`--motor mitm`): HTTPS, HTTP/2 y WebSockets. El
  integrado sigue siendo el de por defecto, porque es el único que corre
  en Termux.
  - El extra `[mitm]` trae brotli, así que con él los cuerpos en brotli se
    decodifican y el proxy deja de recortar `br`.
- **API de plugins**: un `.py` en `~/.local/share/luzxfer/plugins/` que
  define `registrar(api)` puede añadir comprobaciones pasivas y pruebas
  activas del barrido. Con ejemplo funcionando en `ejemplos/plugins/`.
  - Suman a las de serie, nunca las reemplazan.
  - Un plugin roto no impide que carguen los demás ni corta el análisis.
  - Los IDs WSTG inventados se descartan antes de llegar a la matriz.
  - `--sin-plugins` los desactiva; la barra dice cuántos hay cargados.

## [0.4.0] — 2026-11-01

### Añadido
- **Alcance** (`a`): reglas de inclusión y exclusión escritas como texto,
  con comodín de subdominios, puerto y prefijo de ruta opcionales.
  - Filtra la vista del historial (`ctrl+f`) y lo que analiza el detector,
    **nunca la captura**: el tráfico fuera de alcance se guarda igual.
  - Excluir siempre gana; sin reglas, todo está dentro.
  - Propone el host del flujo que estés mirando cuando aún no hay alcance.
  - Una línea mal escrita se señala sin tumbar las demás.
- **Mapa del sitio** (`e`): árbol de hosts y rutas construido del
  tráfico ya capturado, sin pedirle nada al servidor. Marca los tramos
  `no pedido` —existen porque algo más abajo se pidió— que son los que
  vale la pena probar a mano. `enter` lleva al flujo en el historial.
  Respeta el alcance si está filtrando.
- **Interceptación en vuelo** (`x`): parar una petición antes de que salga,
  editarla y soltarla, o descartarla. Es lo que separa la herramienta de un
  visor de tráfico: el repeater manda una *segunda* petición, y contra un
  token de un solo uso eso no sirve.
  - Arranca apagada; una petición detenida es una pestaña que no carga.
  - Si nadie contesta en 120 s la petición sale sola, y al apagar o cerrar
    se suelta todo lo detenido: nunca queda nadie colgado.
  - Editar el `Host` no cambia el destino, para poder probar inyección por
    Host header. Descartar corta la conexión sin contestar.
  - Avisa antes de perder en silencio un payload con espacios en la línea
    de petición.
- **Barrido activo / DAST** (`b`): reflejo sin escapar, error de SQL,
  redirección abierta y traversal, sobre query y cuerpo de formulario.
  - Exige alcance configurado y se niega contra lo que no autorice.
  - Doble pulsación para lanzarlo: la primera dice cuántas peticiones.
  - 2 concurrentes, tope de 5/s del barrido entero.
  - Los hallazgos entran como candidatos sin confirmar.
- **Matriz de cobertura WSTG e informes** (`w`): las 97 pruebas de la v4.2
  con sus identificadores y títulos tomados del documento oficial.
  - `FALLA` y `con candidatos` salen de la evidencia; `pasa` y `no aplica`
    las pone una persona. La evidencia gana a la opinión.
  - Lo que no aplica sale del denominador del porcentaje, y un candidato
    sin dictaminar no cuenta como cobertura.
  - `ctrl+g` genera el informe en Markdown con alcance, resumen,
    hallazgos confirmados con sus flujos de evidencia, la matriz entera y
    los candidatos en un apéndice.

### Corregido
- **El detector reclamaba `WSTG-CONF-07` por cualquier cabecera de
  seguridad ausente**, y CONF-07 es «Test HTTP Strict Transport Security»:
  el informe habría dicho que se probó HSTS porque faltaba un CSP. Ahora
  `X-Frame-Options` va a `WSTG-CLNT-09`, HSTS a `WSTG-CONF-07` y solo
  sobre https, y las que no tienen prueba propia en la v4.2 se reportan
  **sin ID**. El detector gana además la comprobación de HSTS.

## [0.3.0] — 2026-11-01

### Añadido
- **Intruder** (`i`), con los cuatro modos de Burp: sniper, ariete,
  horquilla y racimo. Marcadores `§` compatibles con peticiones copiadas de
  Burp, insertados con `ctrl+m` porque `§` no está en la mayoría de
  teclados. Payloads escritos a mano, por rango numérico o desde archivo
  con `@ruta`; varios conjuntos separados por una línea `---`.
  - Ritmo prudente de fábrica: 4 concurrentes y tope de 10 peticiones por
    segundo. El tope es del ataque entero y no de cada hilo, así que subir
    la concurrencia no lo multiplica.
  - Por encima de 1000 peticiones, `ctrl+l` pide confirmarse otra vez.
  - `ctrl+o` ordena por largo de respuesta, que es lo que delata el acierto
    cuando todas las respuestas son 200.
  - Los resultados van a sus propias tablas en la sesión, **no al
    historial**: diez mil peticiones lo volverían inservible y el detector
    correría sobre las diez mil.
- **Presentación del cuerpo según lo que es** (`p` alterna con el crudo):
  JSON indentado, binarios resumidos con volcado hexadecimal, texto tal
  cual. Nunca se miente sobre lo que llegó: si se reorganizó, se recortó o
  no se pudo leer, queda dicho encima.
- README en español.

### Corregido
- **Los validadores de caché dejaban al detector sin nada que leer.** Un
  navegador con la página en caché manda `If-None-Match`, el servidor
  contesta `304` sin cuerpo, y el detector marcaba cero sin decir por qué.
  Ahora el proxy los quita; `--conservar-cache` los conserva para probar
  envenenamiento de caché.
- **El charset declarado se ignoraba.** Todo se decodificaba como utf-8, así
  que un servidor en `iso-8859-1` mostraba `contrase?a` y **un reflejo con
  acentos no se encontraba nunca**.
- **El Intruder confiaba en el flujo de origen y no en lo que editaste.** Al
  cambiar el `Host:` a un objetivo HTTPS, el ataque salía en claro contra un
  puerto TLS; y el ataque se archivaba contra el host equivocado.
- **Un error del almacén tumbaba la aplicación.** Con otra instancia
  escribiendo en la misma sesión, la excepción subía por el bucle de la
  interfaz. Ahora se avisa y la herramienta sigue sirviendo.
- **Trabajo no acotado al mostrar un cuerpo grande.** Se parseaba el JSON
  entero para enseñar 200.000 caracteres: 51 MB costaban 3 s de interfaz
  congelada y 215 MB de pico. Ahora 0,00 s y 1 MB.
- El aviso de limpiar el historial decía que se conservan los candidatos y
  callaba que también los ataques.

### Añadido (pruebas)
- Cacería de bugs de nueve sospechas concretas: cuatro reales, tres
  descartadas por escrito con su motivo, dos que eran agujeros de cobertura.
- Test del cableado real entre la aplicación y el motor. Hasta ahora todos
  los tests construían el motor a mano, así que probaban que *sabe* filtrar
  una cabecera, no que la aplicación se lo *pida*.

## [0.2.0] — 2026-10-31

### Añadido
- **Sesiones con nombre, persistentes por defecto.** `luzxfer` sin
  argumentos retoma la última; `-s NOMBRE` abre o crea; `--sesiones` lista;
  `s` abre el selector dentro de la interfaz. Los nombres pasan por una
  lista blanca, porque el nombre se convierte en una ruta de archivo.
- Notas por flujo (`n`) y confirmar un candidato como hallazgo (`v`).
- Vista combinada de petición y respuesta (`t`), al estilo Burp, con la
  preferencia guardada.
- Aviso cuando el historial no cabe entero en la tabla.

### Cambiado
- **El historial ya no se pierde al salir.** Es el cambio que justifica la
  versión: la 0.1.0 usaba `:memory:` por defecto. Para la sesión volátil de
  antes queda `-d :memory:`, ahora explícito.

### Corregido
- **Brotli dejaba ciego al detector.** No era que el cuerpo se viera feo:
  `decoded_body()` devolvía los bytes comprimidos y el detector buscaba
  reflejos en basura binaria. El motor recorta ahora el `Accept-Encoding`.
- Los cinco cabos sueltos restantes de la revisión de la 0.1.0.

## [0.1.0] — 2026-10-30

Primera versión: núcleo, almacén SQLite, interfaz de motor, motor HTTP
integrado (directo e inverso), historial con filtros, detector de
candidatos con IDs de la WSTG, y repeater por socket crudo.

Revisión posterior con siete fallos reales corregidos, cada uno con su test
de regresión escrito primero.

[0.6.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.6.0
[0.5.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.5.0
[0.4.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.4.0
[0.3.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.3.0
[0.2.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.2.0
[0.1.0]: https://github.com/xXJuanDavidXx/Luzxfer/releases/tag/v0.1.0
