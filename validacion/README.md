# Validacion del barrido

Mide cuanto acierta el DAST, no solo que no se rompa. Vive fuera de `src/`
a proposito: depende de la herramienta, nunca al reves. **Nada de
`luzxfer` puede importar de aqui.**

## Piezas

- `objetivo/app.py` + `objetivo/oraculo.json` — el **anillo 1**: un
  objetivo con verdad conocida. Cada `/<clase>/vuln` deja la firma que el
  detector de esa clase busca; cada `/<clase>/safe` recibe lo mismo y
  responde como el codigo bien escrito. El oraculo dice que debe salir en
  cada ruta (`tp` o `fp`) y donde inyectar (`param`, `valor`).
- `efectividad.py` — el instrumento: barre cada ruta del oraculo con
  `dast.Escaneo`, cruza los candidatos con la verdad conocida por
  `(clase, ruta)` y saca TPR y FPR por clase, el indice de Youden y un
  score.

## Correrlo

```
./venv/bin/python -m validacion.efectividad
```

Levanta el objetivo en un puerto libre de 127.0.0.1, puntua, imprime el
reporte en markdown y lo baja. No toca nada de fuera de la maquina.

## Como se lee el numero

J = TPR_medio - FPR_medio, y el score es J en centesimas. La media es por
**clase**, no por fila: si fuera por fila, la clase con mas rutas en el
oraculo pesaria mas, y el peso lo decidiria quien escribio el oraculo.

El score no se puede subir encontrando mas, porque lo que se encuentra de
mas lo baja. Eso es lo que la validacion a mano contra Juice Shop y DVWA
no daba: evidencia de verdad, pero sin control de falsos positivos y sin
un numero comparable entre versiones.

Una clase **sin filas `tp`** no tiene TPR 0: no tiene TPR. Una clase **sin
detector registrado** —o cuya estrategia se omitio o se rechazo durante la
corrida— no se puntua en absoluto. Si contase FPR 0, una familia que no
existe subiria el score del escaner. El reporte imprime `s/d` y dice por
que, clase por clase.

## Lo que el anillo 1 NO mide

- **Solo GET.** El objetivo no sirve POST, asi que lo medido son puntos de
  la query y de los segmentos de la ruta. Los puntos de tipo `cuerpo`
  (formulario), `json`, `cabecera`, `cookie` y `multipart` **no entran en
  el score**, y entre ellos esta el login POST que motivo la familia
  `sqli_boolean`. El reporte lo imprime junto al numero, no en una nota al
  pie.
- **Es sintetico.** Las rutas `vuln` no tienen sumidero detras: devuelven
  la firma que el detector busca. Un 100 aqui significa «ninguna de las
  cinco familias se perdio un caso de libro ni salto donde no debia», no
  «el escaner acierta el 100% en una aplicacion real».
- **Una familia sin estrategia no se mide.** `lento` esta en el oraculo
  solo como control de falso positivo de la familia temporal, que todavia
  no existe.

## Linea base (2026-11-07, `consolidacion`)

Score **100**/100, J = 1.000. Las cinco familias con detector —`reflejo`,
`sqli_error`, `redireccion`, `traversal`, `sqli_boolean`— dan TPR 1.000 y
FPR 0.000 sobre el anillo 1; `lento` queda sin medir. Ninguna estrategia
se omitio ni se rechazo, y ningun candidato cayo fuera del oraculo.

El umbral de >=90 del plan del DAST no es criterio de aceptacion de esta
pieza: lo que se entrega es el instrumento y la cifra que imprime.
