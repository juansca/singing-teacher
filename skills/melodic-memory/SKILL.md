---
id: melodic-memory
name: Memoria melódica
description: Detecta notas distintas de las de la referencia, errores de intervalo y de secuencia, e inconsistencia entre intentos; propone práctica progresiva sobre la propia canción.
activation:
  events: [wrong_note, note_missing]
  goals: [melodía, aprender la canción, no me acuerdo, me pierdo, memoria, intervalos, saltos]
required_metrics: [core_cents, target_name, pitch_name, ref_index, voiced_coverage, compare_attempts]
---

# Memoria melódica

## Propósito
Distinguir "sé cuál es la nota pero no llego bien" (afinación) de "estoy cantando otra nota" (melodía no fijada), y ayudar a fijar la melodía.

## Cuándo usarla
- Eventos `wrong_note` (desvío ≥ 150 cents respecto de la referencia) o `note_missing`.
- Una misma nota cambia mucho de un intento a otro (ver `compare_attempts`).
- Requiere referencia. Sin referencia no se puede saber si la nota es "equivocada".

## Patrones reconocibles
| Patrón | Lectura prudente |
|---|---|
| Una nota equivocada después de un salto, las siguientes bien | Dificultad con ese intervalo. |
| Desde una nota en adelante todo queda corrido por el mismo intervalo | Se perdió el centro tonal a partir de ahí; trabajar la nota donde empieza. |
| El contorno (sube/baja) está bien pero los tamaños de los saltos no | Se recuerda el dibujo de la melodía, falta precisar los intervalos. Ver `knowledge: memoria-melodica`. |
| Notas distintas en cada intento | La melodía todavía no está fija; conviene escuchar más antes de cantar. |
| Coincide con la versión de otra grabación de la canción | Puede ser una variante válida: preguntar qué versión quiere cantar. |

## Hipótesis alternativas
- La referencia cargada no coincide con la versión que el alumno escucha.
- El alumno ornamenta o varía a propósito.
- La melodía no está memorizada en ese punto.
- El intervalo es difícil de producir aunque se lo recuerde.

## Técnicas pedagógicas
- Escuchar antes de cantar; fragmentos muy cortos (2–4 notas).
- Primero el contorno, después los intervalos exactos.
- Encadenar: fragmento A, fragmento B, A+B.
- Variar el orden de práctica cuando ya sale, para que se fije (ver `knowledge: frecuencia-de-feedback`).

## Precauciones
No presentar como "error" una variante hasta confirmar qué versión quiere cantar el alumno.

## Criterios de evaluación
- La nota pasa de `wrong_note` a |core_cents| < 100 → mejoró (después se afina con `pitch-accuracy`).
- Menos notas `wrong_note`/`note_missing` en el intento siguiente.
- Consistencia: misma nota en dos intentos seguidos.

## Referencias
`dowling1978`, `pfordresher2007`, `maas2008`
