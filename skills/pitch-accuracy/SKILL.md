---
id: pitch-accuracy
name: Afinación
description: Interpreta desvíos de altura por nota y por frase (cents respecto de la referencia), separa desafinación de nota equivocada y de recursos expresivos, y propone trabajo de entonación.
activation:
  events: [pitch_deviation, phrase_tendency, progressive_drift, onset_glide]
  goals: [afinación, afinar, desafino, entonación, tono, notas altas, notas bajas]
required_metrics: [core_cents, onset_cents, end_cents, confidence, reference.available, reference.transposition_semitones]
---

# Afinación

## Propósito
Ayudar a que el centro de cada nota quede cerca de la altura buscada, empezando por las notas donde el desvío es más claro y más confiable.

## Cuándo usarla
- Hay eventos `pitch_deviation`, `phrase_tendency` o `progressive_drift` con confianza ≥ 0,5.
- El alumno pide trabajar afinación.
- **No** usarla para `wrong_note` (eso es `melodic-memory`) ni para caídas solo al final de notas largas (eso es `sustained-notes`).

## Qué mirar antes de opinar
1. `reference.available`. Sin referencia, `core_cents` es la distancia al semitono más cercano: sirve para ver si una nota quedó "entre dos notas", pero **no** dice si es la nota correcta de la canción. Decilo.
2. `reference.transposition_semitones`. Cantar una octava abajo o arriba no es un error. Un transporte que no es de octava (p. ej. −2) suele indicar que la referencia está en otro tono que la pista: avisá en vez de corregir.
3. `quality.level` y `confidence` de cada nota. Con calidad baja, pedí repetir la toma (auriculares, menos ruido) antes de corregir nada.
4. Dónde está el desvío dentro de la nota: `onset_cents` (ataque), `core_cents` (centro) y `end_cents` (final) cuentan historias distintas.

## Patrones reconocibles
| Patrón medido | Qué describe |
|---|---|
| `core_cents` entre −25 y +25 | Dentro de lo que suele oírse afinado; no corregir. Ver `knowledge: afinacion-magnitudes`. |
| `core_cents` de ±25 a ±70 en una nota aislada | Desvío puntual de esa nota. |
| Varias notas seguidas con el mismo signo (`phrase_tendency`) | Tendencia de la frase, no de una nota. Trabajar la frase, no nota por nota. |
| `progressive_drift` | La afinación se va corriendo a lo largo de la frase. |
| Desvío solo en el ataque (`onset_glide`) y centro afinado | Llegada deslizada a la nota. Puede ser un recurso de estilo: consultar `musical-interpretation`. |
| Desvío solo en las notas más agudas o más graves de la frase | Posible relación con el registro; hipótesis, no dato. |
| Desvío en la nota de llegada de un salto grande | Posible dificultad con el intervalo; comparar con la nota anterior. |
| `core_cents` ≥ ±150 | No es desafinación fina: es otra nota (`melodic-memory`). |

## Hipótesis alternativas (siempre son hipótesis)
Ante una nota baja o alta, considerar al menos dos antes de elegir:
- **No se está oyendo bien a sí mismo o a la pista**: auriculares muy fuertes o cerrados. Ver `knowledge: feedback-auditivo`.
- **Coordinación entre lo que se imagina y lo que se emite**: es la explicación más frecuente de la desafinación en adultos sin trastorno perceptivo. Ver `knowledge: causas-desafinacion`.
- **La altura no está clara en la memoria** (sobre todo si cambia de un intento a otro): ver `melodic-memory`.
- **La nota queda en una zona incómoda del registro**.
- **Es intencional** (blue notes, llegar desde abajo, estilo).
- **La referencia está mal** (nota mal cargada, otro tono, desfase temporal). Si casi todas las notas dan el mismo desvío grande, sospechar primero de esto.

No atribuir el desvío a "mal oído", "falta de apoyo" ni a ninguna causa corporal: el audio no lo demuestra.

## Técnicas pedagógicas
- Priorizar **una** nota o **una** frase por intento.
- Consignas sobre el sonido buscado (foco externo) antes que sobre partes del cuerpo. Ver `knowledge: foco-atencional`.
- Antes de dar el dato, se puede preguntar "¿cómo la sentiste?" para que el alumno se evalúe. Ver `knowledge: frecuencia-de-feedback`.
- Las intervenciones concretas están en `interventions.yaml`; elegirlas con `select_practice_intervention`.

## Precauciones
- Nunca pedir "más fuerza", "empujar" o "apretar" para alcanzar una nota.
- Si la nota está fuera del rango cómodo, proponer cambiar de octava o de tono en vez de insistir.
- Dolor, ronquera o fatiga: parar. Ver `knowledge: cuidado-vocal`.

## Criterios de evaluación
- Nota: `core_cents` se acerca a 0 en al menos 8 cents (ruido de medición) → mejoró. Objetivo razonable: |core| ≤ 25.
- Frase: `mean_signed_cents` de la frase hacia 0 (≥ 6 cents).
- Revisar efectos colaterales: que no hayan empeorado otras notas ni la estabilidad.

## Referencias
`pfordresher2007`, `hutchins2012`, `dallabella2007`, `mauch2014`, `larrouy2013`, `sundberg1996`, `wulf2013`, `murbe2002`
