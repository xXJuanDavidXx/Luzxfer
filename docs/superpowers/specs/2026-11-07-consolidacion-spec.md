# Spec — Consolidación: que lo que ya existe se pueda defender

> **Estado:** borrador para auditoría. No es un plan; es el documento del que el
> plan argumenta. Fecha: 2026-11-07. Autor: Juan David Jaramillo.
> El plan de implementación vive en
> `docs/superpowers/plans/2026-11-07-consolidacion.md` y copia de aquí los
> valores que cada tarea necesita.

---

## 1. Objetivo

Que luzxfer 0.13.1 pase de **funcionar** a **ser defendible**: que un analista
que la use en un pentest con contrato pueda confiar en que el alcance la
contiene, que lo que manda es lo que escribió, que puede pararla, y que cada
familia de detección que se añada a partir de ahora venga con un número que
diga si mejoró la salida o solo la ensució.

No añade ni una clase de vulnerabilidad nueva. Eso es deliberado: la FASE B del
DAST está en 2 de 9 tareas y la tentación es seguir por ahí, pero hoy **cada
familia nueva se añade sin forma reproducible de medir su efecto**, y hay
cuatro defectos abiertos en el carril que esas familias usarían.

## 2. Qué se arregla, y qué lo justifica

Los cuatro defectos se midieron en esta máquina el 2026-11-07, contra el
código de `v0.13.1`. No son sospechas de lectura.

### 2.1 El alcance se evalúa con el esquema equivocado

`dast.py::_url_de()` deduce el esquema del puerto del `Host:` (`https` solo si
es 443) e **ignora el `tls` con el que se construyó el `Escaneo`**.
`app.py::action_barrido()` lo pasa como `tls=url.startswith("https://")`.

Medido con `Host: objetivo.test` (sin puerto) en un flujo https:

```
_url_de  -> http://objetivo.test/buscar?q=1   (pero el barrido sale con tls=True)
  regla +objetivo.test:443  -> dentro=False   <- rechaza un barrido legítimo
  regla +objetivo.test:80   -> dentro=True    <- autoriza un barrido contra el 443
```

La segunda línea es la que importa: es la **regla 5 de `direccion.md`** (*nada
activo sin alcance*) fallando hacia el lado que en un contrato es un problema
legal y no un bug. `repeater.resolver_destino()` ya tiene el criterio correcto
—el TLS manda sobre el puerto, arreglado en 0.9.3— y `_url_de` no lo usa.

**Criterio de aceptación:** el alcance se evalúa sobre la URL a la que la
petición va *de verdad*, con el mismo criterio que decide el socket. Una sola
función decide el destino, y es la del repeater.

### 2.2 Un cuerpo binario se corrompe en el carril de la petición cruda

`models.Request.raw()` hace `body.decode("utf-8", "replace")`,
`dast_puntos.con_payload()` devuelve `str` y `repeater.parse_raw()` re-encodea.
Medido con un PNG dentro de un multipart, fuzzeando **otro** campo:

```
original : b'\x89PNG\r\n\x1a\n\xff\xfe\x00\x01gato'
reenviado: b'\xef\xbf\xbdPNG\r\n\x1a\n\xef\xbf\xbd\xef\xbf\xbd\x00\x01ga'
```

Afecta a repeater, intruder, barrido y exportación a `curl`. Es la **misma
clase de defecto que ya se arregló dos veces** en los motores (0.9.1
`intercepta`, 0.9.2 `mitm`), y la bitácora dejó escrita la lección —«cuando se
arregla algo en un motor, hay que ir a mirar el otro»— pero este carril no se
miró. Rompe la **regla 4** (*lo que escribes es lo que viaja*), y en el barrido
significa que fuzzear una subida prueba algo distinto de lo que el analista cree.

**La decisión de diseño, que es la parte no obvia.** Hay dos arreglos y uno es
una trampa:

- Pasar todo el carril a `latin-1` sería lossless (es biyectiva byte↔codepoint)
  **y rompería el editor**: un cuerpo UTF-8 con acentos se vería como mojibake,
  y un payload con «é» tecleado en el TextArea viajaría como `0xE9` en vez de
  `0xC3 0xA9`.
- Lo correcto es **separar el carril de máquina del carril de edición**. La
  cabecera es ASCII por naturaleza y se decodifica `latin-1` sin pérdida; el
  **cuerpo se conserva en bytes y no se toca salvo que el punto de inyección
  esté dentro de él**. Un punto en query, cabecera, cookie o ruta deja el
  cuerpo intacto byte a byte. Un punto en formulario o JSON es texto por
  definición y ahí `utf-8` es correcto. Un punto en multipart se reconstruye
  partiendo por el boundary **en bytes**.

**Criterio de aceptación:** fuzzear cualquier punto de una petición con un
cuerpo binario deja ese cuerpo byte a byte idéntico, salvo la parte que el
punto señala. Y el editor del repeater, que sí tiene que decodificar para
pintar, **avisa** cuando el cuerpo no es texto en vez de corromperlo en
silencio — la regla que este proyecto ha reaprendido cuatro veces: *lo que la
herramienta no pueda hacer tiene que decirlo*.

### 2.3 El barrido no se puede abortar

`Escaneo.abortar()` existe y **nadie lo llama**: es código muerto, verificado
con `grep` sobre `src/` y `tests/`. El Intruder tiene `ctrl+x`; lo único de la
herramienta que origina tráfico por su cuenta, no. Con varios puntos × 5
estrategias a 5 req/s son minutos sin freno contra el sistema de un cliente.

`direccion.md` exige «tecla para abortar» para el Intruder, por el mismo motivo
que aplica aquí con más fuerza.

**Criterio de aceptación:** una tecla para el barrido, y para en la petición en
curso y no al final de la estrategia en curso.

### 2.4 Una estrategia de plugin incompleta tumba la interfaz

`plugins._Api.prueba()` solo valida los IDs WSTG. `Escaneo.__post_init__` hace
`sum(e.peticiones for e in self.aplicables)` sin guarda, y
`app.py::action_barrido()` solo captura `(FueraDeAlcance, SinPuntos)`. Medido
con una clase que define `nombre`, `wstg` y `probar`:

```
registrada sin queja: True
Escaneo revienta al construirse: AttributeError: 'PruebaDeTercero' object has no attribute 'peticiones'
```

`Escaneo.correr()` **sí** protege cada estrategia con `try/except`; el
constructor no. Contradice lo que el propio módulo declara: «un plugin roto es
un problema del plugin, no de la herramienta».

**La causa de fondo no es la guarda que falta: es que el contrato de una
estrategia no está declarado en ninguna parte.** Es duck-typing implícito, y
este defecto es su primer síntoma. Con la FASE B pendiente de siete familias y
una API de plugins publicada, declararlo es la inversión de mantenibilidad con
más retorno del documento: cada familia futura y cada plugin se valida en el
borde, una vez, en vez de reventar en el sitio donde se use.

**Criterio de aceptación:** el contrato de una estrategia existe como
`typing.Protocol`, se valida al registrar un plugin con un mensaje que dice qué
falta, y ningún plugin puede impedir que el barrido arranque.

### 2.5 Defectos menores, medidos, que viajan con los anteriores

Van agrupados en las tareas que tocan su código, no en tareas propias:

- `Escaneo.enviadas += 1` sin cerrojo desde los hilos trabajadores, mientras el
  `Acelerador` sí lo tiene: la cifra del aviso final puede quedarse corta.
- `bases.setdefault()` + `Contexto.baseline()` sin cerrojo: con concurrencia 2,
  dos estrategias del mismo punto pueden pedir el baseline dos veces, que es
  exactamente lo que 0.13.1 quiso evitar.
- `_eval_reflejo()` recorre los tres marcadores y puede **nombrar un payload
  distinto del que mandó** en el motivo del candidato.
- `repeater.destino_de()` cae a puerto 80 ante un puerto ilegible mientras
  `_destino_y_puerto()` cae a `None`: dos criterios en el mismo archivo.
- `alcance.Regla.desde_texto()` acepta `:99999` como puerto.

### 2.6 La cota de peticiones es un techo por accidente

`EstrategiaPayloads.peticiones` devuelve `len(payloads)`, pero `probar()` puede
mandar **una petición más** —el baseline de `ignorar_error_nuevo`—. Medido
contra un servidor local que responde 404 a todo: 36 anunciadas, 36 reales.

Cuadra **solo** porque `sqli_boolean` declara 8 y gasta 7 al recibir el
baseline cacheado, y una compensa a la otra. El docstring de `total` dice que
la cota «tiene que ser un techo de verdad —nunca quedarse corto— porque es el
número que se le enseña al analista antes de disparar contra un sistema
ajeno». Hoy lo es por accidente, y deja de serlo si alguien condiciona o quita
la booleana.

**Criterio de aceptación:** la cota incluye el baseline que cada estrategia
pueda pedir, y un test lo comprueba contra el servidor local **sin** depender
de que exista ninguna estrategia concreta.

## 3. Mantenibilidad: qué se extrae de `app.py`, y qué no

`app.py` está en 1.018 líneas, desde las 780 con las que el 2026-11-01 se
decidió **no** partirlo. Esa decisión sigue siendo correcta en lo que decía: un
mixin por subsistema no reduce el acoplamiento, porque todos seguirían llamando
a `self.query_one`, `self.store` y `self.notify`. En Textual la App *es* el
coordinador.

Lo que cambia es que hoy se ve **qué parte no es coordinación**:
`action_barrido()` mezcla tres cosas distintas —decidir el destino y el TLS,
construir el `Escaneo`, y el protocolo de confirmación de dos pulsaciones— y
solo la tercera es de la interfaz. Las dos primeras son reglas del dominio que
hoy no se pueden probar sin levantar una TUI.

**Criterio de aceptación:** `action_barrido()` queda como coordinación de
interfaz; la decisión de contra qué se dispara y con qué cota vive en `core/` y
tiene tests que no tocan Textual. No se mueve nada más de `app.py`: esto no es
una reorganización, es sacar de la interfaz lo que nunca fue de la interfaz.

**Lo que explícitamente NO entra en este spec:** el modo headless. Es la
consecuencia natural de esta extracción y de la regla 2, y es lo bastante
grande para tener su propio spec. Se anota en `direccion.md` como lo siguiente,
no se construye aquí.

## 4. El arné de validación: por qué entra en un spec de consolidación

Las tareas E1 y E2 del plan del DAST 10/10 ya están especificadas en
`docs/superpowers/plans/2026-11-02-dast-10x.md` (§FASE E) y en
`docs/superpowers/specs/2026-11-02-dast-10x-spec.md` §10. **Este spec no las
redefine: las adelanta.**

El motivo es el de §1. El spec del DAST las puso «en paralelo a FASE B»; en la
práctica B1 y B3 se midieron a mano contra Juice Shop y DVWA. Esas mediciones
son evidencia excelente —mejor que cualquier test inventado, y el proyecto
tiene razón en presumir de ellas— pero **no son un umbral**: no corren en CI,
no dan un número comparable entre versiones, y no existe el control de falsos
positivos. Hoy no hay forma de responder «¿la familia que acabo de añadir
mejoró la salida?» salvo volviendo a levantar Juice Shop a mano.

Con el arné, cada una de las siete familias que faltan en FASE B entra con su
TPR y su FPR por clase. Sin el arné, entran con una anécdota.

**Criterio de aceptación:** `validacion/efectividad.py` imprime un score de
Youden 0–100 contra la app propia, con TPR y FPR **por clase** además del
agregado, y corre en la suite. El umbral de ≥90 del spec del DAST **no** es
criterio de aceptación de este plan: aquí el entregable es el instrumento y la
línea base que mida, no el número.

## 5. Restricciones heredadas (no se negocian — de `docs/direccion.md`)

Las mismas que el plan del DAST, sin excepciones nuevas:

1. **`core/` nunca importa de `tui/`.**
2. **Cero dependencias nativas en el camino por defecto.** stdlib + Textual.
3. **Nada activo sin alcance.**
4. **Lo que escribes es lo que viaja.** Solo se recalcula `Content-Length`.
5. **Candidato ≠ hallazgo.** Nada escribe `confirmed=True` salvo una persona.
6. **Cada incremento deja la herramienta funcionando**, con tests y `ruff`
   limpio. TDD: test primero, comprobado en rojo.
7. Identificadores, docstrings y comentarios **en español sin tildes**.
8. Tests **solo** con `./venv/bin/python -m pytest`.

## 6. Criterios de aceptación global

| # | Criterio | Cómo se comprueba |
| --- | --- | --- |
| 1 | El alcance se evalúa sobre el destino real | test con `tls=True` y `Host` sin puerto: `+host:443` autoriza, `+host:80` no |
| 2 | Un cuerpo binario sobrevive al fuzzing | test con PNG en multipart, fuzzeando query: bytes idénticos |
| 3 | El editor avisa de un cuerpo no textual | test de la pantalla del repeater |
| 4 | El barrido se aborta | test que cuenta peticiones recibidas tras abortar |
| 5 | Un plugin incompleto no impide arrancar | test con la clase mínima de §2.4 |
| 6 | La cota nunca se queda corta | test contra servidor local, independiente de las estrategias de serie |
| 7 | La decisión del barrido se prueba sin TUI | los tests nuevos de `core/` no importan `textual` |
| 8 | Hay un número de efectividad reproducible | `validacion/efectividad.py` da score, TPR y FPR por clase |
| 9 | La documentación no miente | README §barrido y `progress.md` dicen lo que el código hace |
| 10 | Sin regresión | los 736 tests siguen pasando; `ruff check src tests validacion` limpio |

## 7. Riesgos y cuestiones abiertas

1. **El cambio de §2.2 toca el carril más usado de la herramienta** (repeater e
   intruder). El riesgo real no es romperlo —hay 736 tests— sino cambiar en
   silencio cómo se ve un cuerpo con acentos. Mitigación: el carril de edición
   **no** cambia de charset; solo gana el aviso. Lo que cambia de charset es el
   carril de máquina, que no pinta nada.
2. **`con_payload` pasando a bytes rompería sus tests actuales**, que le pasan
   `str`. Mitigación: acepta `str | bytes` y devuelve el mismo tipo que recibió.
   Los tests existentes quedan como la prueba de que el carril viejo sigue
   funcionando.
3. **El arné puede dar un score bajo** la primera vez que corra. Eso es un
   resultado, no un fallo del plan: la línea base es el entregable. Si sale
   bajo, se anota en `progress.md` y se decide después si se ataca en FASE B.
4. **Cuestión abierta, para decidir al llegar a la tarea:** si el aviso de
   cuerpo no textual en el repeater debe además **bloquear** el envío. Mi
   posición es que no —la regla 4 dice que el analista manda, y un cuerpo
   binario editado a mano puede ser exactamente la prueba que quiere hacer—
   pero el aviso tiene que ser imposible de no ver.
