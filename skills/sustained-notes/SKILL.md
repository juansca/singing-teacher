---
id: sustained-notes
name: Sostén de notas
description: Analiza notas largas (≥ 0,6 s) — duración, estabilidad, deriva de afinación y evolución de la intensidad — y propone cómo sostenerlas sin forzar.
activation:
  events: [end_drift, instability, energy_decay]
  goals: [sostener, notas largas, final de frase, finales, estabilidad, apoyo, aire, respiración, se me cae]
required_metrics: [duration_s, core_cents, end_cents, drift_total_cents, drift_cents_per_s, stability_cents, fast_variation_cents, vibrato, energy.end_drop_db, energy.slope_db_per_s]
---

# Sostén de notas

## Propósito
Que una nota larga mantenga su altura y su sonido hasta el corte, o que cambie solo cuando el cantante lo decide.

## Cuándo usarla
- Eventos `end_drift` o `instability` en notas de 0,6 s o más.
- El alumno (o su profesor humano) menciona sostén, finales, aire o apoyo.

## Qué se mide y qué no
- **Medido**: cuánto cambia la altura entre el centro y el final (`drift_total_cents`), con qué pendiente, cuánta variación lenta e irregular hay (`stability_cents`), si hay vibrato, y cómo evoluciona el nivel (`energy`).
- **No medido**: presión de aire, actividad muscular, "apoyo". Ninguna métrica de esta app observa la respiración. Ver `knowledge: apoyo-respiratorio`.

## Patrones reconocibles
| Patrón medido | Lectura prudente |
|---|---|
| Centro afinado y final que baja ≥ 20 cents | La nota se cae al final. Es el caso típico de esta skill. |
| Final que baja **y** `energy.end_drop_db` muy negativo | La altura y el nivel caen juntos. Compatible con que se esté "soltando" la nota o quedando sin aire, pero también con un final decreciente buscado. |
| Final que baja con nivel estable | La caída no viene acompañada de pérdida de volumen: pensar en atención/imagen de la altura o en la vocal del final. |
| Final que sube | Menos frecuente; a veces aparece al empujar el final o al cerrar la vocal. |
| `stability_cents` alto sin vibrato | Altura que deambula. |
| `vibrato.present` con `stability_cents` bajo | Nota estable con vibrato: **no es inestabilidad**. Ver `knowledge: vibrato`. |
| Vibrato que aparece solo al final | Frecuente y normalmente expresivo. |
| Nota mucho más corta que la referencia (`timing.duration_ratio` < 0,7) | Se cortó antes: preguntar si fue por aire o por decisión. |

## Hipótesis alternativas
Para una nota que baja al final (ninguna se puede confirmar solo con audio):
1. Se relaja la intención al final de la nota (se "suelta" antes del corte).
2. Baja el flujo o la presión de aire hacia el final; la presión es uno de los factores que influyen en la altura, no el único. Ver `knowledge: deriva-final-de-nota`.
3. La vocal o la consonante final cambia la emisión (diptongos, cierres).
4. Es una caída expresiva intencional (frecuente en muchos estilos).
5. La nota real de la canción también baja ahí y la referencia no lo refleja.

Decir "probemos X para ver si cambia" en lugar de "te falta apoyo".

## Técnicas pedagógicas
- Primero bajar la exigencia: más suave, más corto, vocal más simple. Después reconstruir.
- Consignas sobre el sonido: "que la nota siga igual hasta el último instante", "que el final tenga dirección".
- Ejercicios de tracto semiocluido como preparación, a volumen cómodo. Ver `knowledge: tracto-semiocluido`.
- Una sola nota por intento.

## Precauciones
- No pedir más volumen ni "empujar con la panza" para sostener.
- No encadenar muchas repeticiones de una nota aguda larga: alternar con descanso.
- Si aparece ronquera, dolor o ganas de toser, se termina el trabajo de esa nota. Ver `knowledge: cuidado-vocal`.

## Criterios de evaluación
- `drift_total_cents` hacia 0 en ≥ 8 cents → mejoró. Objetivo razonable: |deriva| < 20.
- `stability_cents` baja ≥ 5 cents → mejoró.
- Efectos colaterales a vigilar: que el centro de la nota no se haya corrido (`core_cents`) y que la nota no se haya acortado mucho (`duration_s`).
- Dos intentos seguidos sin el evento → dar por logrado y avanzar.

## Referencias
`titze1989`, `leanderson1988`, `prame1994`, `prame1997`, `titze2006`, `miller1986`, `wulf2013`
