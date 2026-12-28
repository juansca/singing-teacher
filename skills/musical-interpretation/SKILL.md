---
id: musical-interpretation
name: Interpretación musical
description: Criterios para no tratar como error técnico lo que puede ser una decisión expresiva (vibrato, portamento, ataques deslizados, rubato, finales que decrecen o caen).
activation:
  events: [vibrato, onset_glide, energy_decay, timing_deviation]
  goals: [interpretación, expresión, estilo, sonar más, emoción, matices, vibrato]
expressive_events: [vibrato, onset_glide, energy_decay, timing_deviation]
required_metrics: [events.possibly_expressive, vibrato, onset_cents, settle_time_s, energy]
---

# Interpretación musical

## Propósito
Evitar correcciones que empobrezcan la interpretación. Una desviación respecto de la referencia es un dato, no un error.

## Regla de trabajo
Todo evento con `possibly_expressive: true` se trata así:
1. **No se corrige por defecto.**
2. Se menciona solo si es relevante para el objetivo del alumno o si es muy marcado y repetido.
3. Antes de proponer cambiarlo, se **pregunta por la intención** ("¿esa llegada desde abajo la buscás o te sale sola?").
4. Si el alumno dice que es intencional, se registra como preferencia (`update_user_profile`) y no se vuelve a marcar.
5. Si no era intencional y quiere cambiarlo, recién ahí se elige una intervención.

## Cómo distinguir (indicios, no pruebas)
| Indicio a favor de recurso expresivo | Indicio a favor de dificultad técnica |
|---|---|
| Se repite igual en varios intentos (control) | Varía sin patrón de un intento a otro |
| Aparece en lugares musicalmente esperables (finales de frase, notas largas, palabras importantes) | Aparece en cualquier lado, sobre todo en zonas difíciles |
| El centro de la nota queda afinado | El centro también queda corrido |
| Vibrato regular (`regularity` alta), dentro de rangos habituales | Oscilación irregular (`instability`) |
| Coincide con el estilo de la canción | El alumno dice que no lo quería |

`compare_attempts` ayuda: la consistencia entre intentos es el mejor indicio disponible.

## Sobre cada recurso
- **Vibrato**: no es desafinación; la altura percibida se acerca al centro de la oscilación, que es lo que mide `core_cents`. Rangos orientativos y límites de esa evidencia en `knowledge: vibrato`. No promover ni suprimir vibrato salvo que el alumno lo pida.
- **Llegar desde abajo / portamento** (`onset_glide`): habitual en música popular. Solo es tema si el centro tampoco se alcanza.
- **Finales que decrecen** (`energy_decay`): normalmente musical. Importa cuando viene con caída de afinación (`end_drift`).
- **Rubato / cantar atrás** (`timing_deviation`): parte del fraseo en muchos estilos.
- **Diferencias de estilo**: no hay una única técnica correcta para todos los géneros. Ver `knowledge: estilos-y-tecnica`.

## Precauciones
No imponer una estética (lírica, pop, folklore). No calificar el timbre: los indicadores de brillo describen el espectro, no la calidad de la voz.

## Criterios de evaluación
Esta skill no mide mejoras; decide qué **no** corregir. Su éxito es que el profesor no marque como error un recurso intencional.

## Referencias
`prame1994`, `prame1997`, `sundberg1996`, `lovetri2003`
